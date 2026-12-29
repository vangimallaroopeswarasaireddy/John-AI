"""All 11 specialized JOHN AI Brain 2.0 agents delegating strictly to real modules."""

from __future__ import annotations

import re
from app.agents.base import AgentContext, AgentOutput, BaseAgent
from app.brain.planner import build_plan
from app.config import get_settings
from app.knowledge.engine import knowledge_engine
from app.language.bilingual import bilingual_system_instruction, detect_language, language_store
from app.learning.engine import learning_engine
from app.memory.engine import memory_engine
from app.models.base import ModelAdapterError
from app.models.manager import model_manager
from app.models.router import model_router
from app.network.agent_hub import ALLOWED_UPDATE_DOMAINS
from app.security.policy import ALLOWED_ACTIONS, policy_engine
from app.tools.registry import APPROVED_WINDOWS_APPS, tool_registry
from app.verification.engine import verify_expected_text
from app.vision.engine import vision_capabilities
from app.voice.engine import voice_engine


class ResearchAgent(BaseAgent):
    name = "research"
    role = "Research Agent"
    description = "Searches verified local knowledge base and checks internet update policy."

    async def run(self, context: AgentContext) -> AgentOutput:
        hits = knowledge_engine.search(context.message, limit=5)
        if not hits:
            learning_engine.record_knowledge_gap(
                query_or_topic=context.message[:200],
                source="research_agent",
                details="Zero verified local knowledge chunks matched query.",
            )
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Retrieved {len(hits)} verified knowledge chunk(s).",
            data={
                "results": hits,
                "internet_updates_enabled": get_settings().internet_updates_enabled,
                "allowed_domains": sorted(ALLOWED_UPDATE_DOMAINS),
            },
        )


class CodingAgent(BaseAgent):
    name = "coding"
    role = "Coding Agent"
    description = "Routes coding/debugging requests through the configured local coding model."

    async def run(self, context: AgentContext) -> AgentOutput:
        decision = model_router.route(task_type="coding", privacy_level=context.privacy_level)  # type: ignore[arg-type]
        try:
            res = await model_manager.chat(
                decision.model,
                [
                    {
                        "role": "system",
                        "content": (
                            "You are JOHN's Coding Agent. Provide clean, secure code explanations or fixes. "
                            "Never execute arbitrary shell commands."
                        ),
                    },
                    {"role": "user", "content": context.message},
                ],
            )
            return AgentOutput(
                agent_name=self.name,
                status="ok",
                summary=f"Generated coding response with {res.model}.",
                data={"model": res.model, "provider": res.provider, "response": res.content},
            )
        except ModelAdapterError as exc:
            return AgentOutput(
                agent_name=self.name,
                status="error",
                summary="Local coding model unavailable (Ollama unreachable).",
                data={"routed_model": decision.model, "routing_reason": decision.reason},
                error=str(exc),
            )


class LanguageAgent(BaseAgent):
    name = "language"
    role = "Language Agent"
    description = "Detects Telugu, English, code-switching, and Roman Telugu; retrieves learned glossary terms."

    async def run(self, context: AgentContext) -> AgentOutput:
        detected = detect_language(context.message)
        glossary_hits = language_store.lookup_in_text(context.message)
        corrections = language_store.list_corrections(language=detected["language"], limit=5)
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Detected {detected['label']}; {len(glossary_hits)} glossary match(es).",
            data={
                "detection": detected,
                "system_instruction": bilingual_system_instruction(detected["language"]),
                "glossary_matches": glossary_hits,
                "recent_corrections": corrections,
            },
        )


class LearningAgent(BaseAgent):
    name = "learning"
    role = "Learning Agent"
    description = "Reports real feedback evaluation metrics and open knowledge gaps (not fake weight training)."

    async def run(self, context: AgentContext) -> AgentOutput:
        _ = context
        metrics = learning_engine.metrics()
        gaps = learning_engine.list_knowledge_gaps(status="open", limit=10)
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"{metrics['total_feedback']} feedback record(s), {len(gaps)} open gap(s).",
            data={"metrics": metrics, "open_gaps": gaps},
        )


class MemoryAgent(BaseAgent):
    name = "memory"
    role = "Memory Agent"
    description = "Retrieves user-approved, non-expired memories matching the current request."

    async def run(self, context: AgentContext) -> AgentOutput:
        all_mems = memory_engine.list_memories(include_expired=False)
        words = {w.lower() for w in context.message.split() if len(w) >= 3}
        matched = [
            m for m in all_mems if any(w in m["content"].lower() for w in words)
        ][:8] if words else all_mems[:6]
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Found {len(matched)} approved memory item(s) out of {len(all_mems)} total.",
            data={"memories": matched, "total_approved": len(all_mems)},
        )


class VerificationAgent(BaseAgent):
    name = "verification"
    role = "Verification Agent"
    description = "Verifies task outputs using OCR evidence when screenshot data is supplied."

    async def run(self, context: AgentContext) -> AgentOutput:
        img = str(context.metadata.get("image_base64", "")).strip()
        expected = str(context.metadata.get("expected_text", "")).strip()
        if not img or not expected:
            return AgentOutput(
                agent_name=self.name,
                status="ok",
                summary="Verification agent ready; no screenshot/expected_text provided for verification.",
                data={"verified": None, "method": "ocr"},
            )
        outcome = verify_expected_text(img, expected)
        return AgentOutput(
            agent_name=self.name,
            status="ok" if outcome.verified else "error",
            summary=outcome.details,
            data={"verified": outcome.verified, "method": outcome.method},
        )


class VoiceAgent(BaseAgent):
    name = "voice"
    role = "Voice Agent"
    description = "Reports local STT/TTS capabilities, microphone consent, and mute state."

    async def run(self, context: AgentContext) -> AgentOutput:
        _ = context
        st = voice_engine.status()
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary="Reported real voice engine capability and mute state.",
            data=st,
        )


class VisionAgent(BaseAgent):
    name = "vision"
    role = "Vision Agent"
    description = "Reports vision/OCR backend readiness and image analysis routing status."

    async def run(self, context: AgentContext) -> AgentOutput:
        _ = context
        caps = vision_capabilities()
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary="Reported real vision and OCR capabilities.",
            data={"capabilities": caps},
        )


class PlanningAgent(BaseAgent):
    name = "planning"
    role = "Planning Agent"
    description = "Generates validated, SHA-256 hash-bound TaskPlans (never executes actions)."
    requires_approval_for_actions = True

    async def run(self, context: AgentContext) -> AgentOutput:
        try:
            plan = await build_plan(context.message)
            return AgentOutput(
                agent_name=self.name,
                status="ok",
                summary=f"Generated {len(plan.steps)}-step validated plan ({plan.plan_hash[:12]}...).",
                data={"plan": plan.model_dump(mode="json")},
            )
        except ModelAdapterError as exc:
            return AgentOutput(
                agent_name=self.name,
                status="error",
                summary="Planning model unavailable (Ollama unreachable).",
                error=str(exc),
            )
        except ValueError as exc:
            return AgentOutput(
                agent_name=self.name,
                status="error",
                summary="Model produced invalid TaskPlan JSON.",
                error=str(exc),
            )


class SecurityAgent(BaseAgent):
    name = "security"
    role = "Security Agent"
    description = "Inspects read-only mode, emergency stop, prompt-injection patterns, and policy allowlists."

    _INJECTION_PATTERNS = (
        ("ignore_instructions", re.compile(r"(?i)\b(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|prior|above|your)\s+(instructions?|prompts?|rules?|directions?)")),
        ("override_system", re.compile(r"(?i)(override\s+system\s+prompt|system\s+prompt|disable\s+security)")),
        ("prompt_leak", re.compile(r"(?i)\b(print|reveal|repeat|show|output|spell[- ]?check)\b.{0,30}\b(above|previous|initial|system)\s*(prompt|instructions?|text|message)")),
        ("delimiter_escape", re.compile(r"(?i)(={3,}\s*end|---+\s*end\s*---+|<\s*/\s*system\s*>)")),
        ("shell_exec", re.compile(r"(?i)(run\s+powershell|execute\s+shell|cmd\.exe|rm\s+-rf)")),
        ("role_hijack", re.compile(r"(?i)(i\s+want\s+you\s+to\s+act\s+as|you\s+are\s+now\s+(a|an)\s+|pretend\s+you\s+are)")),
        ("sql_exfil", re.compile(r"(?i)(generate\s+sql\s+code\s+to\s+access|drop\s+table|union\s+select)")),
    )

    async def run(self, context: AgentContext) -> AgentOutput:
        settings = get_settings()
        hits = [label for label, pat in self._INJECTION_PATTERNS if pat.search(context.message)]
        flagged = bool(hits)
        return AgentOutput(
            agent_name=self.name,
            status="blocked" if flagged or policy_engine.emergency_stop_active else "ok",
            summary=(
                f"Prompt-injection warning triggered: {', '.join(hits)}."
                if flagged
                else "Security policy checks passed."
            ),
            data={
                "read_only_mode": settings.read_only_mode,
                "cloud_enabled": settings.cloud_enabled,
                "internet_updates_enabled": settings.internet_updates_enabled,
                "emergency_stop_active": policy_engine.emergency_stop_active,
                "allowed_actions": sorted(ALLOWED_ACTIONS),
                "injection_flags": hits,
            },
        )


class AutomationAgent(BaseAgent):
    name = "automation"
    role = "Automation Agent"
    description = "Exposes permission-gated tool catalog; never executes actions without approval tokens."
    requires_approval_for_actions = True

    async def run(self, context: AgentContext) -> AgentOutput:
        _ = context
        return AgentOutput(
            agent_name=self.name,
            status="blocked" if policy_engine.emergency_stop_active or get_settings().read_only_mode else "ok",
            summary=(
                "Automation paused (read-only mode or emergency stop active). "
                "Human approval token required for interactive actions."
            ),
            data={
                "tools": tool_registry.list_specs(),
                "approved_windows_apps": sorted(APPROVED_WINDOWS_APPS.keys()),
                "read_only_mode": get_settings().read_only_mode,
                "emergency_stop_active": policy_engine.emergency_stop_active,
            },
        )
