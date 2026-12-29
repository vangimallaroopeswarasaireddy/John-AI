"""Multi-agent workspace API (channels, DMs, threads, @mentions, smart router, budgets & approval cards).

Original JOHN AI implementation (Apache-2.0) inspired by team-plus-agents workspace workflows.
All endpoints are JWT-authenticated, user-scoped, budgeted, and security-screened.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.base import AgentContext
from app.agents.orchestrator import agent_coordinator
from app.ai_providers.base import ProviderError, ProviderMessage
from app.ai_providers.registry import get_provider
from app.assistant.pc_router import query_pc_agent
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.config import get_settings
from app.database.models import (
    AgentChatApproval,
    AgentChatMessage,
    AgentChatProfile,
    AgentWorkspaceChannel,
    User,
    UserPreference,
)
from app.database.session import get_db
from app.language.bilingual import bilingual_system_instruction, detect_language
from app.tools.registry import tool_registry

router = APIRouter(prefix="/agent-chat", tags=["agent-chat"])

MAX_ROUTED_AGENTS = 4
_MENTION_RE = re.compile(r"@([a-z][a-z0-9_]{1,32})", re.I)

_DEFAULT_CHANNELS: tuple[dict[str, Any], ...] = (
    {
        "slug": "general",
        "name": "general",
        "description": "Shared workspace with JOHN's core team. @mention any agent or let the router pick.",
        "members": ["master", "planning", "research", "language", "memory", "verification", "security"],
    },
    {
        "slug": "engineering",
        "name": "engineering",
        "description": "Code architecture, debugging, CSV/JSON profiling, and safety reviews.",
        "members": ["coding", "data_analysis", "planning", "verification", "security"],
    },
    {
        "slug": "pc-ops",
        "name": "pc-ops",
        "description": "Dell G15 PC Agent telemetry, allowlisted app approvals, voice & vision ops.",
        "members": ["automation", "security", "verification", "voice", "vision"],
    },
)

_AGENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "master": ("help", "overview", "coordinate", "team", "everything", "hello", "hi", "hey", "john"),
    "coding": ("code", "python", "typescript", "react", "bug", "error", "api", "function", "refactor", "test", "pytest", "build", "sql", "script"),
    "data_analysis": ("csv", "json", "dataset", "average", "mean", "median", "stats", "metrics", "table", "chart", "numbers", "analyze"),
    "research": ("research", "source", "verify", "docs", "paper", "search", "find", "compare", "fact", "latest"),
    "language": ("telugu", "తెలుగు", "translate", "translation", "roman", "grammar", "meaning", "english", "bilingual"),
    "memory": ("remember", "memory", "saved", "note", "preference", "history", "recall", "forgot"),
    "planning": ("plan", "steps", "roadmap", "task", "schedule", "break down", "checklist", "milestone", "todo"),
    "verification": ("verify", "check", "honest", "evidence", "claim", "confirm", "audit", "double check"),
    "security": ("security", "safe", "injection", "secret", "key", "token", "password", "auth", "permission", "risk", "threat"),
    "automation": ("open", "launch", "app", "calculator", "notepad", "explorer", "chrome", "edge", "vscode", "terminal", "cpu", "ram", "battery", "disk", "window"),
    "voice": ("voice", "mic", "microphone", "speak", "tts", "stt", "whisper", "kokoro", "audio", "wake"),
    "vision": ("image", "screenshot", "camera", "ocr", "photo", "picture", "visual", "document", "pdf"),
}

_APPROVED_APP_NAMES = (
    "calculator",
    "chrome",
    "edge",
    "explorer",
    "notepad",
    "terminal",
    "vscode",
)
_OPEN_APP_RE = re.compile(
    r"\b(?:open|launch|start)\s+(?:the\s+)?(" + "|".join(_APPROVED_APP_NAMES) + r")\b",
    re.I,
)
_BLOCKED_APP_RE = re.compile(
    r"\b(?:open|launch|start|run)\s+(?:the\s+)?(powershell|cmd|cmd\.exe|regedit|bash|shell)\b",
    re.I,
)

# Conservative per-1K-token rough estimates (clearly labeled as estimated USD).
_EST_COST_PER_1K_CHARS = {
    "local_status": 0.0,
    "john-pc": 0.0,
    "gemini": 0.00018,
    "openrouter": 0.00035,
    "openai": 0.00045,
}


class ChannelCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=300)
    members: list[str] = Field(default_factory=list, max_length=12)


class MessageCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=6000)
    parent_message_id: int | None = None
    use_llm: bool = True


class ProfileUpdateRequest(BaseModel):
    role_title: str | None = Field(default=None, min_length=2, max_length=120)
    instructions: str | None = Field(default=None, max_length=2000)
    preferred_provider: str | None = Field(default=None, max_length=40)
    preferred_model: str | None = Field(default=None, max_length=120)
    monthly_budget_usd: float | None = Field(default=None, ge=0.0, le=500.0)
    enabled: bool | None = None


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    note: str = Field(default="", max_length=240)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return (slug or "channel")[:60]


def _agent_names_set() -> set[str]:
    return {a["name"] for a in agent_coordinator.list_agents()}


def _load_json_list(raw: str) -> list[Any]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _get_disabled_providers(db: Session, user_id: int) -> set[str]:
    row = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user_id, UserPreference.key == "disabled_providers")
        .first()
    )
    if not row:
        return set()
    return {str(x).lower().strip() for x in _load_json_list(row.value) if isinstance(x, str)}


def _ensure_seeded(db: Session, user_id: int) -> None:
    """Idempotently seed the 12 agent profiles and 3 default channels for a user."""
    existing_profiles = {
        p.agent_name: p
        for p in db.query(AgentChatProfile).filter(AgentChatProfile.user_id == user_id).all()
    }
    changed = False
    for desc in agent_coordinator.list_agents():
        name = desc["name"]
        if name not in existing_profiles:
            db.add(
                AgentChatProfile(
                    user_id=user_id,
                    agent_name=name,
                    display_name=name.replace("_", " ").title(),
                    role_title=desc["role"],
                    instructions=desc["description"],
                    preferred_provider="auto",
                    preferred_model="",
                    monthly_budget_usd=5.0,
                    spent_usd=0.0,
                    enabled=True,
                )
            )
            changed = True

    existing_channels = (
        db.query(AgentWorkspaceChannel)
        .filter(
            AgentWorkspaceChannel.user_id == user_id,
            AgentWorkspaceChannel.kind == "channel",
        )
        .count()
    )
    if existing_channels == 0:
        for ch_def in _DEFAULT_CHANNELS:
            ch = AgentWorkspaceChannel(
                user_id=user_id,
                slug=ch_def["slug"],
                name=ch_def["name"],
                description=ch_def["description"],
                kind="channel",
                members_json=json.dumps(ch_def["members"]),
            )
            db.add(ch)
            db.flush()
            if ch_def["slug"] == "general":
                db.add(
                    AgentChatMessage(
                        channel_id=ch.id,
                        author_type="agent",
                        author_name="master",
                        content=(
                            "Welcome to **JOHN Agent Chat**. All 12 specialist agents are online in this workspace.\n"
                            "• Use `@coding`, `@research`, `@security`, `@automation`, etc. to call specific agents.\n"
                            "• Send a normal message and the **smart-router** picks the best 1–3 agents automatically.\n"
                            "• Sensitive actions (like opening desktop apps) pause as **Approval Cards** right here in the chat."
                        ),
                        routed_by="system-welcome",
                        provider="coordinator",
                        model="john-12-agent",
                        trace_json=json.dumps([{"step": "workspace_seeded", "agents": 12}]),
                    )
                )
        changed = True

    if changed:
        db.commit()


def _serialize_profile(p: AgentChatProfile) -> dict[str, Any]:
    return {
        "agent_name": p.agent_name,
        "display_name": p.display_name,
        "role_title": p.role_title,
        "instructions": p.instructions,
        "preferred_provider": p.preferred_provider,
        "preferred_model": p.preferred_model,
        "monthly_budget_usd": round(p.monthly_budget_usd, 4),
        "spent_usd": round(p.spent_usd, 6),
        "budget_exceeded": p.monthly_budget_usd > 0 and p.spent_usd >= p.monthly_budget_usd,
        "enabled": p.enabled,
    }


def _serialize_channel(ch: AgentWorkspaceChannel, msg_count: int = 0) -> dict[str, Any]:
    return {
        "id": ch.id,
        "slug": ch.slug,
        "name": ch.name,
        "description": ch.description,
        "kind": ch.kind,
        "dm_agent_name": ch.dm_agent_name,
        "members": [str(m) for m in _load_json_list(ch.members_json)],
        "message_count": msg_count,
        "created_at": ch.created_at.isoformat(),
    }


def _serialize_approval(a: AgentChatApproval) -> dict[str, Any]:
    return {
        "id": a.id,
        "channel_id": a.channel_id,
        "agent_name": a.agent_name,
        "action_title": a.action_title,
        "action_details": a.action_details,
        "tool_name": a.tool_name,
        "status": a.status,
        "decision_note": a.decision_note,
        "execution_result": a.execution_result,
        "created_at": a.created_at.isoformat(),
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
    }


def _serialize_message(
    m: AgentChatMessage,
    approval_map: dict[int, AgentChatApproval],
    reply_counts: dict[int, int] | None = None,
) -> dict[str, Any]:
    approval_obj = approval_map.get(m.approval_id) if m.approval_id else None
    return {
        "id": m.id,
        "channel_id": m.channel_id,
        "parent_message_id": m.parent_message_id,
        "author_type": m.author_type,
        "author_name": m.author_name,
        "content": m.content,
        "routed_by": m.routed_by,
        "provider": m.provider,
        "model": m.model,
        "estimated_cost_usd": round(m.estimated_cost_usd, 6),
        "approval": _serialize_approval(approval_obj) if approval_obj else None,
        "trace": _load_json_list(m.trace_json),
        "thread_reply_count": (reply_counts or {}).get(m.id, 0),
        "created_at": m.created_at.isoformat(),
    }


def route_channel_agents(
    content: str,
    channel: AgentWorkspaceChannel,
    profiles: dict[str, AgentChatProfile],
) -> tuple[list[str], str, str]:
    """Return (selected_agent_names, routed_by, rationale) — max 4 agents."""
    valid_names = _agent_names_set()

    if channel.kind == "dm" and channel.dm_agent_name:
        target = channel.dm_agent_name
        return [target], "dm", f"Direct message to @{target}"

    mentioned: list[str] = []
    for match in _MENTION_RE.findall(content):
        cand = match.lower()
        if cand in valid_names and cand not in mentioned:
            mentioned.append(cand)
    if mentioned:
        selected = mentioned[:MAX_ROUTED_AGENTS]
        return selected, "@mention", f"Explicitly mentioned: {', '.join('@' + s for s in selected)}"

    # Smart auto-router scores channel members by keyword affinity
    members = [m for m in _load_json_list(channel.members_json) if m in valid_names]
    enabled_members = [m for m in members if profiles.get(m) and profiles[m].enabled]
    pool = enabled_members or members or ["master"]

    lower = content.lower()
    scores: list[tuple[int, str]] = []
    for agent_name in pool:
        if agent_name == "security":
            # Security screens silently first unless explicitly mentioned
            continue
        score = sum(1 for kw in _AGENT_KEYWORDS.get(agent_name, ()) if kw in lower)
        if score > 0:
            scores.append((score, agent_name))

    scores.sort(key=lambda pair: (-pair[0], pair[1]))
    if scores:
        picked = [name for _, name in scores[:3]]
        return picked, "smart-router", f"Keyword/intent match in #{channel.slug}: {', '.join(picked)}"

    # Default fallback inside channel
    fallback = "master" if "master" in pool else pool[0]
    return [fallback], "smart-router", f"Default responder for #{channel.slug}: {fallback}"


def _pick_llm_provider(profile: AgentChatProfile, disabled_ids: set[str]) -> tuple[str, str]:
    """Select the effective provider & model for an agent, respecting disabled toggles."""
    settings = get_settings()
    pref = (profile.preferred_provider or "auto").lower().strip()

    if pref == "john-pc":
        return "john-pc", profile.preferred_model or "pc-agent/local"
    if pref == "local_status":
        return "local_status", "john-diagnostics-v1"
    if settings.john_strict_local_only:
        return "local_status", "john-diagnostics-v1"

    candidates = (
        [pref]
        if pref in ("gemini", "openrouter", "openai")
        else [settings.default_ai_provider.lower().strip(), "gemini", "openrouter", "openai"]
    )
    seen: set[str] = set()
    for pid in candidates:
        if not pid or pid in seen or pid in disabled_ids:
            continue
        seen.add(pid)
        prov = get_provider(pid)
        if prov is None or pid == "local_status":
            continue
        fmt_ok, _ = prov.key_format_status()
        if fmt_ok and prov.is_configured():
            return pid, profile.preferred_model or prov.default_model()

    return "local_status", "john-diagnostics-v1"


async def _generate_agent_reply(
    *,
    profile: AgentChatProfile,
    channel: AgentWorkspaceChannel,
    user_message: str,
    specialist_summary: str,
    specialist_data: dict[str, Any],
    recent_turns: list[tuple[str, str]],
    lang_code: str,
    disabled_ids: set[str],
    use_llm: bool,
) -> tuple[str, str, str, float]:
    """Generate a collaborative reply using the configured provider, with honest fallback."""
    if not use_llm:
        return specialist_summary, "coordinator", f"specialist/{profile.agent_name}", 0.0

    provider_id, model = _pick_llm_provider(profile, disabled_ids)
    if provider_id == "local_status":
        return (
            f"{specialist_summary}\n_(No external LLM key enabled for @{profile.agent_name}; showing verified specialist trace.)_",
            "local_status",
            model,
            0.0,
        )

    if provider_id == "john-pc":
        try:
            prompt = (
                f"You are @{profile.agent_name} ({profile.role_title}) in #{channel.name}.\n"
                f"Verified tool context: {specialist_summary}\n"
                f"User message: {user_message}\nReply concisely in 2-4 lines."
            )
            text, _prov_lbl, pc_model = await query_pc_agent(prompt)
            return text, "john-pc", pc_model, 0.0
        except HTTPException:
            return (
                f"{specialist_summary}\n_(Local PC Agent :8787 is offline; showing verified specialist trace.)_",
                "local_status",
                "john-diagnostics-v1",
                0.0,
            )

    provider = get_provider(provider_id)
    if provider is None:
        return specialist_summary, "coordinator", f"specialist/{profile.agent_name}", 0.0

    system_prompt = (
        f"You are @{profile.agent_name} ({profile.role_title}) inside JOHN AI's multi-agent workspace "
        f"channel #{channel.name}.\n"
        f"Role instructions: {profile.instructions}\n"
        f"{bilingual_system_instruction(lang_code)}\n"
        f"Speak directly in your own voice as @{profile.agent_name} (do NOT prefix your reply with '@name:' or repeat another teammate's point). "
        "Collaborate concisely with teammates (2–4 sentences, actionable markdown when helpful). "
        "Never claim you executed an action, modified files, or opened an app unless confirmed by an approval result. "
        f"Verified specialist check for this turn: {specialist_summary}"
    )

    msgs: list[ProviderMessage] = [ProviderMessage(role="system", content=system_prompt)]
    for author, body in recent_turns[-8:]:
        if author == "user":
            msgs.append(ProviderMessage(role="user", content=body[:600]))
        elif author == profile.agent_name:
            msgs.append(ProviderMessage(role="assistant", content=body[:600]))
        else:
            # Frame peer agent turns as context so the model does not impersonate teammates
            msgs.append(ProviderMessage(role="user", content=f"[Teammate @{author} previously said]: {body[:600]}"))

    compact_data = json.dumps(specialist_data, ensure_ascii=False)[:600]
    msgs.append(
        ProviderMessage(
            role="user",
            content=f"{user_message}\n\n[Internal verified context: {compact_data}]",
        )
    )

    try:
        reply_text = await provider.generate(msgs, model=model, temperature=0.4)
        cleaned = re.sub(r"^\s*(?:\*{0,2}\[?@[a-z0-9_]+\]?\*{0,2}\s*:)\s*", "", reply_text.strip(), flags=re.I)
        reply_text = cleaned or reply_text.strip()
        total_chars = sum(len(m.content) for m in msgs) + len(reply_text)
        est_cost = (total_chars / 1000.0) * _EST_COST_PER_1K_CHARS.get(provider_id, 0.0003)
        return reply_text, provider_id, model, round(est_cost, 6)
    except ProviderError as exc:
        return (
            f"{specialist_summary}\n_(Provider {provider_id} unavailable: {str(exc)[:120]})_",
            "coordinator",
            f"fallback/{provider_id}",
            0.0,
        )


def _get_channel_or_404(db: Session, user_id: int, channel_id: int) -> AgentWorkspaceChannel:
    ch = (
        db.query(AgentWorkspaceChannel)
        .filter(
            AgentWorkspaceChannel.id == channel_id,
            AgentWorkspaceChannel.user_id == user_id,
        )
        .first()
    )
    if ch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found.")
    return ch


@router.get("/bootstrap")
def bootstrap_workspace(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)

    channels = (
        db.query(AgentWorkspaceChannel)
        .filter(AgentWorkspaceChannel.user_id == current_user.id)
        .order_by(AgentWorkspaceChannel.kind.asc(), AgentWorkspaceChannel.id.asc())
        .all()
    )
    counts_rows = (
        db.query(AgentChatMessage.channel_id, func.count(AgentChatMessage.id))
        .filter(AgentChatMessage.parent_message_id.is_(None))
        .group_by(AgentChatMessage.channel_id)
        .all()
    )
    count_map = {cid: int(cnt) for cid, cnt in counts_rows}

    profiles = (
        db.query(AgentChatProfile)
        .filter(AgentChatProfile.user_id == current_user.id)
        .order_by(AgentChatProfile.id.asc())
        .all()
    )
    pending_count = (
        db.query(AgentChatApproval)
        .filter(
            AgentChatApproval.user_id == current_user.id,
            AgentChatApproval.status == "pending",
        )
        .count()
    )

    return {
        "channels": [_serialize_channel(c, count_map.get(c.id, 0)) for c in channels if c.kind == "channel"],
        "dms": [_serialize_channel(c, count_map.get(c.id, 0)) for c in channels if c.kind == "dm"],
        "agents": [_serialize_profile(p) for p in profiles],
        "pending_approvals_count": pending_count,
    }


@router.post("/channels", status_code=status.HTTP_201_CREATED)
def create_channel(
    payload: ChannelCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    slug = _slugify(payload.name)
    exists = (
        db.query(AgentWorkspaceChannel)
        .filter(
            AgentWorkspaceChannel.user_id == current_user.id,
            AgentWorkspaceChannel.kind == "channel",
            AgentWorkspaceChannel.slug == slug,
        )
        .first()
    )
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Channel '#{slug}' already exists.",
        )

    valid_names = _agent_names_set()
    members = [m.lower().strip() for m in payload.members if m.lower().strip() in valid_names]
    if not members:
        members = ["master", "planning", "security"]

    ch = AgentWorkspaceChannel(
        user_id=current_user.id,
        slug=slug,
        name=slug,
        description=payload.description.strip(),
        kind="channel",
        members_json=json.dumps(list(dict.fromkeys(members))),
    )
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return _serialize_channel(ch, 0)


@router.delete("/channels/{channel_id}")
def delete_channel(
    channel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ch = _get_channel_or_404(db, current_user.id, channel_id)
    if ch.kind == "channel" and ch.slug == "general":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete #general.")
    db.delete(ch)
    db.commit()
    return {"deleted": True, "id": channel_id}


@router.post("/dm/{agent_name}")
def open_dm(
    agent_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    key = agent_name.strip().lower()
    if key not in _agent_names_set():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown agent '{key}'.")

    existing = (
        db.query(AgentWorkspaceChannel)
        .filter(
            AgentWorkspaceChannel.user_id == current_user.id,
            AgentWorkspaceChannel.kind == "dm",
            AgentWorkspaceChannel.dm_agent_name == key,
        )
        .first()
    )
    if existing is not None:
        return _serialize_channel(existing, 0)

    profile = (
        db.query(AgentChatProfile)
        .filter(
            AgentChatProfile.user_id == current_user.id,
            AgentChatProfile.agent_name == key,
        )
        .first()
    )
    ch = AgentWorkspaceChannel(
        user_id=current_user.id,
        slug=f"dm-{key}",
        name=profile.role_title if profile else key.title(),
        description=f"Direct conversation with @{key}.",
        kind="dm",
        dm_agent_name=key,
        members_json=json.dumps([key]),
    )
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return _serialize_channel(ch, 0)


@router.get("/channels/{channel_id}/messages")
def list_channel_messages(
    channel_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ch = _get_channel_or_404(db, current_user.id, channel_id)
    rows = (
        db.query(AgentChatMessage)
        .filter(
            AgentChatMessage.channel_id == ch.id,
            AgentChatMessage.parent_message_id.is_(None),
        )
        .order_by(AgentChatMessage.id.asc())
        .limit(limit)
        .all()
    )
    msg_ids = [r.id for r in rows]
    reply_counts: dict[int, int] = {}
    if msg_ids:
        cnt_rows = (
            db.query(AgentChatMessage.parent_message_id, func.count(AgentChatMessage.id))
            .filter(AgentChatMessage.parent_message_id.in_(msg_ids))
            .group_by(AgentChatMessage.parent_message_id)
            .all()
        )
        reply_counts = {int(pid): int(cnt) for pid, cnt in cnt_rows if pid is not None}

    approval_ids = [r.approval_id for r in rows if r.approval_id is not None]
    approval_map: dict[int, AgentChatApproval] = {}
    if approval_ids:
        for a in db.query(AgentChatApproval).filter(AgentChatApproval.id.in_(approval_ids)).all():
            approval_map[a.id] = a

    return {
        "channel": _serialize_channel(ch, len(rows)),
        "messages": [_serialize_message(r, approval_map, reply_counts) for r in rows],
    }


@router.get("/messages/{message_id}/thread")
def get_thread(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    parent = db.get(AgentChatMessage, message_id)
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    _get_channel_or_404(db, current_user.id, parent.channel_id)

    replies = (
        db.query(AgentChatMessage)
        .filter(AgentChatMessage.parent_message_id == parent.id)
        .order_by(AgentChatMessage.id.asc())
        .all()
    )
    all_msgs = [parent] + replies
    approval_ids = [m.approval_id for m in all_msgs if m.approval_id is not None]
    approval_map: dict[int, AgentChatApproval] = {}
    if approval_ids:
        for a in db.query(AgentChatApproval).filter(AgentChatApproval.id.in_(approval_ids)).all():
            approval_map[a.id] = a

    return {
        "parent": _serialize_message(parent, approval_map),
        "replies": [_serialize_message(r, approval_map) for r in replies],
    }


@router.post("/channels/{channel_id}/messages")
async def send_channel_message(
    channel_id: int,
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    ch = _get_channel_or_404(db, current_user.id, channel_id)
    if payload.parent_message_id is not None:
        parent_msg = db.get(AgentChatMessage, payload.parent_message_id)
        if parent_msg is None or parent_msg.channel_id != ch.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent thread message not found.")

    text = payload.content.strip()
    user_msg = AgentChatMessage(
        channel_id=ch.id,
        parent_message_id=payload.parent_message_id,
        author_type="user",
        author_name=current_user.full_name,
        content=text,
    )
    db.add(user_msg)
    ch.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)

    profiles = {
        p.agent_name: p
        for p in db.query(AgentChatProfile).filter(AgentChatProfile.user_id == current_user.id).all()
    }
    disabled_ids = _get_disabled_providers(db, current_user.id)
    lang_code = detect_language(text)["language"]

    # Always run Security Agent screen first (zero bypass)
    sec_out, sec_run_id = await agent_coordinator.run_agent(
        "security",
        AgentContext(user_id=current_user.id, message=text, db=db),
        allow_duplicate=True,
    )
    if sec_out.status == "blocked":
        blocked_msg = AgentChatMessage(
            channel_id=ch.id,
            parent_message_id=payload.parent_message_id,
            author_type="agent",
            author_name="security",
            content=f"**Blocked by Security Gate.** {sec_out.summary}",
            routed_by="security-screen",
            provider="coordinator",
            model="security-guard",
            trace_json=json.dumps([{"agent": "security", "run_id": sec_run_id, "status": "blocked"}]),
        )
        db.add(blocked_msg)
        db.commit()
        db.refresh(blocked_msg)
        return {
            "router": {"routed_by": "security-screen", "selected_agents": ["security"], "rationale": sec_out.summary},
            "user_message": _serialize_message(user_msg, {}),
            "agent_messages": [_serialize_message(blocked_msg, {})],
            "approvals_created": [],
        }

    selected_agents, routed_by, rationale = route_channel_agents(text, ch, profiles)
    recent_rows = (
        db.query(AgentChatMessage)
        .filter(
            AgentChatMessage.channel_id == ch.id,
            AgentChatMessage.parent_message_id == payload.parent_message_id,
            AgentChatMessage.id != user_msg.id,
        )
        .order_by(AgentChatMessage.id.desc())
        .limit(8)
        .all()
    )
    recent_turns: list[tuple[str, str]] = [
        ("user" if r.author_type == "user" else r.author_name, r.content) for r in reversed(recent_rows)
    ]

    agent_messages: list[AgentChatMessage] = []
    approvals_created: list[AgentChatApproval] = []
    approval_map: dict[int, AgentChatApproval] = {}

    # Check if user requested a blocked/unapproved shell tool
    blocked_app_match = _BLOCKED_APP_RE.search(text)
    if blocked_app_match:
        bad_app = blocked_app_match.group(1)
        refuse_msg = AgentChatMessage(
            channel_id=ch.id,
            parent_message_id=payload.parent_message_id,
            author_type="agent",
            author_name="security",
            content=(
                f"**Refused by policy:** `{bad_app}` is not in the approved app allowlist "
                f"({', '.join(_APPROVED_APP_NAMES)}). Approval cards cannot unlock unrestricted shells."
            ),
            routed_by="policy-guard",
            provider="coordinator",
            model="allowlist",
            trace_json=json.dumps([{"agent": "security", "blocked_app": bad_app}]),
        )
        db.add(refuse_msg)
        db.commit()
        db.refresh(refuse_msg)
        return {
            "router": {"routed_by": "policy-guard", "selected_agents": ["security"], "rationale": f"Blocked unapproved app '{bad_app}'."},
            "user_message": _serialize_message(user_msg, {}),
            "agent_messages": [_serialize_message(refuse_msg, {})],
            "approvals_created": [],
        }

    open_app_match = _OPEN_APP_RE.search(text) if not blocked_app_match else None

    for agent_name in selected_agents:
        profile = profiles.get(agent_name)
        if profile is None:
            continue
        if not profile.enabled:
            disabled_notice = AgentChatMessage(
                channel_id=ch.id,
                parent_message_id=payload.parent_message_id,
                author_type="system",
                author_name=agent_name,
                content=f"@{agent_name} is currently disabled in Agent Settings.",
                routed_by=routed_by,
            )
            db.add(disabled_notice)
            db.commit()
            db.refresh(disabled_notice)
            agent_messages.append(disabled_notice)
            continue

        if profile.monthly_budget_usd > 0 and profile.spent_usd >= profile.monthly_budget_usd:
            budget_notice = AgentChatMessage(
                channel_id=ch.id,
                parent_message_id=payload.parent_message_id,
                author_type="system",
                author_name=agent_name,
                content=(
                    f"@{agent_name} paused: monthly budget reached "
                    f"(${profile.spent_usd:.4f} / ${profile.monthly_budget_usd:.2f})."
                ),
                routed_by="budget-guard",
            )
            db.add(budget_notice)
            db.commit()
            db.refresh(budget_notice)
            agent_messages.append(budget_notice)
            continue

        # Run grounded specialist agent first
        spec_out, spec_run_id = await agent_coordinator.run_agent(
            agent_name,
            AgentContext(user_id=current_user.id, message=text, db=db),
            allow_duplicate=True,
        )

        # Create an in-chat Approval Card if user requested launching an allowlisted desktop app
        approval_obj: AgentChatApproval | None = None
        if open_app_match and (agent_name in ("automation", "master") or agent_name == selected_agents[0]):
            target_app = open_app_match.group(1).lower()
            open_app_match = None  # Create only one approval card per message
            approval_obj = AgentChatApproval(
                user_id=current_user.id,
                channel_id=ch.id,
                agent_name=agent_name,
                action_title=f"Launch allowlisted app: {target_app}",
                action_details=f"Requested by @{agent_name} in #{ch.name}. Runs via tool_registry apps.open_approved.",
                tool_name="apps.open_approved",
                tool_params_json=json.dumps({"app": target_app}),
                status="pending",
            )
            db.add(approval_obj)
            db.commit()
            db.refresh(approval_obj)
            approvals_created.append(approval_obj)
            approval_map[approval_obj.id] = approval_obj

        reply_text, used_prov, used_model, est_cost = await _generate_agent_reply(
            profile=profile,
            channel=ch,
            user_message=text,
            specialist_summary=spec_out.summary,
            specialist_data=spec_out.data,
            recent_turns=recent_turns,
            lang_code=lang_code,
            disabled_ids=disabled_ids,
            use_llm=payload.use_llm,
        )
        if approval_obj is not None:
            reply_text = (
                f"I prepared an **approval card** below to launch `{json.loads(approval_obj.tool_params_json)['app']}`. "
                "Click **Approve** to execute or **Decline** to cancel.\n\n" + reply_text
            )

        if est_cost > 0:
            profile.spent_usd = round(profile.spent_usd + est_cost, 6)

        trace = [
            {"agent": "security", "run_id": sec_run_id, "status": "ok"},
            {"agent": agent_name, "run_id": spec_run_id, "status": spec_out.status},
        ]
        msg = AgentChatMessage(
            channel_id=ch.id,
            parent_message_id=payload.parent_message_id,
            author_type="agent",
            author_name=agent_name,
            content=reply_text,
            routed_by=routed_by,
            provider=used_prov,
            model=used_model,
            estimated_cost_usd=est_cost,
            approval_id=approval_obj.id if approval_obj else None,
            trace_json=json.dumps(trace),
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        agent_messages.append(msg)
        recent_turns.append((agent_name, reply_text))

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="agent_chat",
        resource=f"channel:{ch.slug}",
        action="message",
        status="success",
        details=f"routed_by={routed_by} agents={','.join(selected_agents)}",
    )

    return {
        "router": {"routed_by": routed_by, "selected_agents": selected_agents, "rationale": rationale},
        "user_message": _serialize_message(user_msg, approval_map),
        "agent_messages": [_serialize_message(m, approval_map) for m in agent_messages],
        "approvals_created": [_serialize_approval(a) for a in approvals_created],
    }


@router.patch("/agents/{agent_name}/profile")
def update_agent_profile(
    agent_name: str,
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    key = agent_name.strip().lower()
    profile = (
        db.query(AgentChatProfile)
        .filter(
            AgentChatProfile.user_id == current_user.id,
            AgentChatProfile.agent_name == key,
        )
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{key}' not found.")

    if payload.role_title is not None:
        profile.role_title = payload.role_title.strip()
    if payload.instructions is not None:
        profile.instructions = payload.instructions.strip()
    if payload.preferred_provider is not None:
        allowed_provs = {"auto", "gemini", "openrouter", "openai", "local_status", "john-pc"}
        pv = payload.preferred_provider.strip().lower()
        if pv not in allowed_provs:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported provider '{pv}'.")
        profile.preferred_provider = pv
    if payload.preferred_model is not None:
        profile.preferred_model = payload.preferred_model.strip()
    if payload.monthly_budget_usd is not None:
        profile.monthly_budget_usd = payload.monthly_budget_usd
    if payload.enabled is not None:
        profile.enabled = payload.enabled
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile)


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    approval = (
        db.query(AgentChatApproval)
        .filter(
            AgentChatApproval.id == approval_id,
            AgentChatApproval.user_id == current_user.id,
        )
        .first()
    )
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval card not found.")
    if approval.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval already decided ({approval.status}).",
        )

    approval.status = "approved" if payload.approved else "declined"
    approval.decision_note = payload.note.strip()
    approval.decided_at = datetime.now(timezone.utc)

    exec_summary = "Declined by operator — no action executed."
    if payload.approved and approval.tool_name:
        params = {}
        try:
            params = json.loads(approval.tool_params_json)
        except Exception:
            params = {}
        try:
            res = tool_registry.execute(approval.tool_name, params, confirmed=True)
            exec_summary = f"Executed `{approval.tool_name}`: {json.dumps(res, ensure_ascii=False)[:300]}"
        except Exception as exc:
            exec_summary = f"Execution blocked/failed: {exc}"
    elif payload.approved:
        exec_summary = "Approved by operator."

    approval.execution_result = exec_summary
    db.add(
        AgentChatMessage(
            channel_id=approval.channel_id,
            author_type="system",
            author_name=approval.agent_name,
            content=f"**Approval {approval.status.upper()}:** {approval.action_title} — {exec_summary}",
            routed_by="approval-card",
            provider="tool_registry",
            model=approval.tool_name or "manual",
        )
    )
    db.commit()
    db.refresh(approval)

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="agent_chat_approval",
        resource=approval.tool_name or f"approval:{approval.id}",
        action=approval.status,
        status="success" if payload.approved else "denied",
        details=exec_summary[:300],
    )
    return _serialize_approval(approval)


@router.get("/inbox")
def get_inbox(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    pending = (
        db.query(AgentChatApproval)
        .filter(
            AgentChatApproval.user_id == current_user.id,
            AgentChatApproval.status == "pending",
        )
        .order_by(AgentChatApproval.id.desc())
        .all()
    )
    recent_alerts = (
        db.query(AgentChatMessage)
        .join(AgentWorkspaceChannel, AgentChatMessage.channel_id == AgentWorkspaceChannel.id)
        .filter(
            AgentWorkspaceChannel.user_id == current_user.id,
            AgentChatMessage.routed_by.in_(("security-screen", "policy-guard", "budget-guard")),
        )
        .order_by(AgentChatMessage.id.desc())
        .limit(15)
        .all()
    )
    return {
        "pending_approvals": [_serialize_approval(a) for a in pending],
        "security_alerts": [_serialize_message(m, {}) for m in recent_alerts],
    }
