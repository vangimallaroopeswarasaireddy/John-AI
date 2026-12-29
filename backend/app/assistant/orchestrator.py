"""Core AI orchestrator integrating 10 AI Modes, Telugu/English intelligence, memory, and providers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ai_providers.base import ProviderError, ProviderMessage
from app.ai_providers.registry import get_provider
from app.api.knowledge_graph import recall_kg_facts
from app.assistant.pc_router import classify_pc_intent, query_pc_agent
from app.audit import record_audit_event
from app.brain.modes import AIModeSpec, resolve_mode
from app.config import get_settings
from app.database.models import (
    Conversation,
    LanguageCorrection,
    LanguageTerm,
    MemoryEntry,
    Message,
    UserPreference,
)
from app.language.bilingual import bilingual_system_instruction, resolve_language

JOHN_SYSTEM_PROMPT = """You are JOHN, a calm, precise, helpful personal AI assistant.
Core operating rules:
- Provide clear, concise, actionable answers without unnecessary fluff.
- Never claim you executed a computer action, file change, email, or external command unless verified by a tool result.
- If a capability or integration is unavailable, explain clearly what is needed.
- Always prioritize user safety, privacy, and explicit confirmation before sensitive actions."""


class AssistantOrchestrator:
    def _resolve_provider(self, requested_provider: str | None, *, force_offline: bool = False):
        if force_offline:
            offline = get_provider("local_status")
            if offline is None:
                raise ProviderError("Offline local provider is unavailable.")
            return offline

        settings = get_settings()
        target = (requested_provider or settings.default_ai_provider).lower().strip()
        provider = get_provider(target)
        if provider is None:
            raise ProviderError(f"Unknown AI provider: '{target}'.")
        return provider

    def _get_user_pref(self, db: Session, user_id: int, key: str, default: str) -> str:
        row = (
            db.query(UserPreference)
            .filter(UserPreference.user_id == user_id, UserPreference.key == key)
            .first()
        )
        return row.value if row else default

    def _build_context(
        self,
        db: Session,
        user_id: int,
        conversation: Conversation,
        user_message: str,
        mode_spec: AIModeSpec,
        lang_info: dict[str, Any],
        include_memories: bool = True,
    ) -> list[ProviderMessage]:
        system_parts = [JOHN_SYSTEM_PROMPT]
        if mode_spec.system_instruction:
            system_parts.append(mode_spec.system_instruction)
        system_parts.append(bilingual_system_instruction(lang_info["response_language"]))

        messages: list[ProviderMessage] = [
            ProviderMessage(role="system", content="\n\n".join(system_parts))
        ]

        # Inject matching user-approved bilingual glossary terms & corrections
        lower_msg = user_message.lower()
        terms = (
            db.query(LanguageTerm)
            .filter(LanguageTerm.user_id == user_id)
            .order_by(LanguageTerm.id.desc())
            .limit(40)
            .all()
        )
        matched_terms = [
            t
            for t in terms
            if t.term.lower() in lower_msg or t.translation.lower() in lower_msg
        ][:8]
        if matched_terms:
            lines = "\n".join(
                f"- {t.term} ({t.source_lang}) -> {t.translation} ({t.target_lang})"
                for t in matched_terms
            )
            messages.append(
                ProviderMessage(role="system", content=f"User bilingual glossary:\n{lines}")
            )

        corrections = (
            db.query(LanguageCorrection)
            .filter(
                LanguageCorrection.user_id == user_id,
                LanguageCorrection.approved.is_(True),
                LanguageCorrection.language == lang_info["response_language"],
            )
            .order_by(LanguageCorrection.id.desc())
            .limit(5)
            .all()
        )
        if corrections:
            corr_lines = "\n".join(
                f"- Prefer '{c.corrected_text}' over '{c.original_text}'" for c in corrections
            )
            messages.append(
                ProviderMessage(
                    role="system",
                    content=f"User-approved phrasing preferences:\n{corr_lines}",
                )
            )

        if include_memories:
            memories = (
                db.query(MemoryEntry)
                .filter(MemoryEntry.user_id == user_id)
                .order_by(MemoryEntry.updated_at.desc())
                .limit(12)
                .all()
            )
            if memories:
                memory_lines = "\n".join(
                    f"- [{m.category}] {m.title}: {m.content}" for m in memories
                )
                messages.append(
                    ProviderMessage(
                        role="system",
                        content=f"User-approved persistent memory:\n{memory_lines}",
                    )
                )

            kg_facts = recall_kg_facts(db, user_id, user_message, limit=6)
            if kg_facts:
                kg_lines = "\n".join(f"- {fact}" for fact in kg_facts)
                messages.append(
                    ProviderMessage(
                        role="system",
                        content=f"Local Knowledge Graph facts:\n{kg_lines}",
                    )
                )

        history = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.id.asc())
            .all()
        )
        for h in history[-24:]:
            if h.role in ("user", "assistant"):
                messages.append(ProviderMessage(role=h.role, content=h.content))

        messages.append(ProviderMessage(role="user", content=user_message))
        return messages

    def _prepare(
        self,
        db: Session,
        user_id: int,
        conversation: Conversation,
        user_message: str,
        provider_id: str | None,
        model: str | None,
        mode: str | None,
        language: str | None,
    ):
        pref_lang = language or self._get_user_pref(db, user_id, "preferred_language", "auto")
        pref_mode = mode or self._get_user_pref(db, user_id, "default_mode", "auto")
        try:
            mode_spec = resolve_mode(pref_mode, user_message)
        except ValueError as exc:
            raise ProviderError(str(exc)) from exc

        lang_info = resolve_language(user_message, pref_lang)
        provider = self._resolve_provider(
            provider_id or conversation.provider,
            force_offline=mode_spec.prefer_offline,
        )

        # Enforce independent user provider activation / deactivation
        if not mode_spec.prefer_offline and provider.provider_id != "local_status":
            import json as _json

            raw_disabled = self._get_user_pref(db, user_id, "disabled_providers", "[]")
            try:
                disabled_set = {str(x).lower().strip() for x in _json.loads(raw_disabled)}
            except Exception:
                disabled_set = set()
            if provider.provider_id in disabled_set:
                raise ProviderError(
                    f"Provider '{provider.display_name}' is deactivated. Re-enable it in Settings."
                )

        if mode_spec.prefer_offline:
            target_model = provider.default_model()
        else:
            target_model = model or conversation.model or provider.default_model()

        fmt_ok, fmt_issue = provider.key_format_status()
        if not fmt_ok:
            raise ProviderError(fmt_issue)

        if not provider.is_configured():
            raise ProviderError(
                f"Provider '{provider.display_name}' is not configured. "
                f"Add {provider.env_var_name} to .env or switch to Offline Mode / Local Diagnostics."
            )

        context = self._build_context(db, user_id, conversation, user_message, mode_spec, lang_info)
        return provider, target_model, context, mode_spec, lang_info

    async def _try_pc_agent_route(
        self,
        db: Session,
        user_id: int,
        user_message: str,
        mode: str | None,
        language: str | None,
    ) -> tuple[str, str, str, str, str] | None:
        should_route, is_explicit = classify_pc_intent(user_message)
        if not should_route:
            return None

        pref_lang = language or self._get_user_pref(db, user_id, "preferred_language", "auto")
        pref_mode = mode or self._get_user_pref(db, user_id, "default_mode", "auto")
        try:
            mode_spec = resolve_mode(pref_mode, user_message)
        except ValueError:
            mode_spec = resolve_mode("auto", user_message)
        lang_info = resolve_language(user_message, pref_lang)

        try:
            reply_text, provider_label, model_label = await query_pc_agent(user_message)
        except HTTPException as exc:
            record_audit_event(
                db,
                user_id=user_id,
                event_type="pc_agent",
                resource="command_chat_route",
                action="chat",
                status="error",
                details=f"explicit={is_explicit} status={exc.status_code}",
            )
            if is_explicit:
                raise ProviderError(
                    "JOHN PC Agent (:8787) is offline or unavailable. "
                    "Run .\\scripts\\start_all.ps1 to start Ollama and the PC Bridge."
                ) from exc
            return None

        record_audit_event(
            db,
            user_id=user_id,
            event_type="pc_agent",
            resource="command_chat_route",
            action="chat",
            status="success",
            details=f"model={model_label} explicit={is_explicit}",
        )
        return (
            reply_text,
            provider_label,
            model_label,
            mode_spec.id,
            lang_info["response_language"],
        )

    async def reply(
        self,
        db: Session,
        user_id: int,
        conversation: Conversation,
        user_message: str,
        provider_id: str | None = None,
        model: str | None = None,
        mode: str | None = None,
        language: str | None = None,
    ) -> tuple[str, str, str, str, str]:
        pc_result = await self._try_pc_agent_route(db, user_id, user_message, mode, language)
        if pc_result is not None:
            return pc_result

        provider, target_model, context, mode_spec, lang_info = self._prepare(
            db, user_id, conversation, user_message, provider_id, model, mode, language
        )
        assistant_text = await provider.generate(
            context,
            model=target_model,
            temperature=mode_spec.temperature,
        )
        return (
            assistant_text,
            provider.provider_id,
            target_model,
            mode_spec.id,
            lang_info["response_language"],
        )

    async def stream_reply(
        self,
        db: Session,
        user_id: int,
        conversation: Conversation,
        user_message: str,
        provider_id: str | None = None,
        model: str | None = None,
        mode: str | None = None,
        language: str | None = None,
    ) -> tuple[AsyncIterator[str], str, str, str, str]:
        pc_result = await self._try_pc_agent_route(db, user_id, user_message, mode, language)
        if pc_result is not None:
            reply_text, provider_label, model_label, mode_id, resp_lang = pc_result

            async def _single_chunk() -> AsyncIterator[str]:
                yield reply_text

            return _single_chunk(), provider_label, model_label, mode_id, resp_lang

        provider, target_model, context, mode_spec, lang_info = self._prepare(
            db, user_id, conversation, user_message, provider_id, model, mode, language
        )
        return (
            provider.stream(
                context,
                model=target_model,
                temperature=mode_spec.temperature,
            ),
            provider.provider_id,
            target_model,
            mode_spec.id,
            lang_info["response_language"],
        )


orchestrator = AssistantOrchestrator()
