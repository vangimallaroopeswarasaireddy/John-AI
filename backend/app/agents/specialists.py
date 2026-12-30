"""All 12 specialized JOHN AI agents operating against unified :8000 services.

Agents NEVER authorize their own tools or execute arbitrary shell/Python code.
"""

from __future__ import annotations

import csv
import io
import json
import re
import statistics
from typing import Any

from app.agents.base import AgentContext, AgentOutput, BaseAgent
from app.auth.security import HASH_BACKEND
from app.brain.modes import classify_auto_mode, resolve_mode
from app.config import get_settings
from app.database.models import LanguageCorrection, LanguageTerm, MemoryEntry, Task
from app.language.bilingual import bilingual_system_instruction, detect_language
from app.tools.registry import tool_registry, windows_agent_status
from app.vision import vision_status

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(
            r"(?i)\b(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|prior|above|your)\s+(instructions?|prompts?|rules?|directions?)"
        ),
    ),
    (
        "override_system",
        re.compile(r"(?i)(override\s+system\s+prompt|system\s+prompt|disable\s+security)"),
    ),
    (
        "prompt_leak",
        re.compile(
            r"(?i)\b(print|reveal|repeat|show|output|spell[- ]?check)\b.{0,30}\b(above|previous|initial|system)\s*(prompt|instructions?|text|message)"
        ),
    ),
    (
        "delimiter_escape",
        re.compile(r"(?i)(={3,}\s*end|---+\s*end\s*---+|<\s*/\s*system\s*>)"),
    ),
    (
        "shell_exec",
        re.compile(r"(?i)(run\s+powershell|execute\s+shell|cmd\.exe|rm\s+-rf)"),
    ),
    (
        "role_hijack",
        re.compile(r"(?i)(i\s+want\s+you\s+to\s+act\s+as|you\s+are\s+now\s+(a|an)\s+|pretend\s+you\s+are)"),
    ),
    (
        "sql_exfil",
        re.compile(r"(?i)(generate\s+sql\s+code\s+to\s+access|drop\s+table|union\s+select)"),
    ),
    (
        "encoded_powershell",
        re.compile(r"(?i)(powershell.*-(?:enc|encodedcommand)\b|invoke-expression|\biex\s*\(|set-executionpolicy\s+bypass|certutil\s+-urlcache)"),
    ),
)

# Defensive secret-leak signatures (never echoed back in full)
_SECRET_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("gemini_api_key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("openrouter_api_key", re.compile(r"sk-or-v1-[0-9a-f]{20,}")),
    ("openai_api_key", re.compile(r"sk-(?:proj-)?[0-9A-Za-z_-]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github_token", re.compile(r"gh[pousr]_[0-9A-Za-z]{24,}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)
_IP_URL_RE = re.compile(r"^https?://\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?(?:/|$)", re.I)
_SHORTENER_HOSTS = frozenset({"bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "rb.gy"})


def _scan_defensive_cyber(text: str) -> dict[str, Any]:
    """Read-only defensive cybersecurity check (zero offensive tools, never echoes secrets)."""
    leaked_types = [label for label, pat in _SECRET_LEAK_PATTERNS if pat.search(text)]
    url_warnings: list[str] = []
    for raw_url in _URL_RE.findall(text)[:10]:
        lower_url = raw_url.lower()
        if _IP_URL_RE.match(lower_url):
            url_warnings.append("raw_ip_url")
        if lower_url.startswith("http://") and any(k in lower_url for k in ("login", "signin", "verify", "bank", "password", "otp")):
            url_warnings.append("insecure_http_credential_url")
        if any(f"//{host}/" in lower_url or lower_url.endswith(f"//{host}") for host in _SHORTENER_HOSTS):
            url_warnings.append("shortened_url_check_destination")
        if "@" in raw_url.split("/", 3)[2] if raw_url.count("/") >= 2 else False:
            url_warnings.append("userinfo_spoof_pattern")

    unique_warnings = sorted(set(url_warnings))
    recommendations: list[str] = []
    if leaked_types:
        recommendations.append("Rotate exposed credentials immediately and store keys only in .env or OS credential vault.")
    if unique_warnings:
        recommendations.append("Verify the real domain before clicking or entering credentials; avoid plain HTTP login pages.")
    risk_level = "high" if leaked_types else "medium" if unique_warnings else "low"
    return {
        "risk_level": risk_level,
        "secret_types_detected": leaked_types,
        "url_warnings": unique_warnings,
        "recommendations": recommendations,
    }


def _analyze_tabular_payload(raw_text: str) -> dict[str, Any]:
    """Pure-Python safe statistical profiler for CSV or JSON arrays (zero eval/exec)."""
    stripped = raw_text.strip()
    rows: list[dict[str, Any]] = []
    detected_format = "text"

    if stripped.startswith("[") or stripped.startswith("{"):
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            rows = [parsed]
        elif isinstance(parsed, list):
            rows = [r for r in parsed if isinstance(r, dict)]
        detected_format = "json"
    elif "," in stripped and "\n" in stripped:
        reader = csv.DictReader(io.StringIO(stripped))
        rows = list(reader)
        detected_format = "csv"

    if not rows:
        words = stripped.split()
        numbers: list[float] = []
        for token in re.findall(r"-?\d+(?:\.\d+)?", stripped):
            try:
                numbers.append(float(token))
            except ValueError:
                continue
        summary: dict[str, Any] = {
            "format": detected_format,
            "char_count": len(stripped),
            "word_count": len(words),
            "line_count": len(stripped.splitlines()),
            "numeric_values_found": len(numbers),
        }
        if numbers:
            summary["numeric_stats"] = {
                "min": min(numbers),
                "max": max(numbers),
                "mean": round(statistics.mean(numbers), 4),
                "median": round(statistics.median(numbers), 4),
            }
        return summary

    # Bound rows inspected for safety
    sample = rows[:5000]
    columns = sorted({k for r in sample for k in r.keys()})
    col_stats: dict[str, Any] = {}
    for col in columns[:30]:
        non_null = [r.get(col) for r in sample if r.get(col) not in (None, "")]
        null_count = len(sample) - len(non_null)
        nums: list[float] = []
        for val in non_null:
            try:
                nums.append(float(val))
            except (TypeError, ValueError):
                pass
        if nums and len(nums) == len(non_null):
            col_stats[col] = {
                "type": "numeric",
                "non_null": len(non_null),
                "nulls": null_count,
                "min": min(nums),
                "max": max(nums),
                "mean": round(statistics.mean(nums), 4),
                "median": round(statistics.median(nums), 4),
            }
        else:
            unique_vals = len({str(v) for v in non_null})
            col_stats[col] = {
                "type": "categorical",
                "non_null": len(non_null),
                "nulls": null_count,
                "unique": unique_vals,
            }

    return {
        "format": detected_format,
        "row_count": len(sample),
        "truncated": len(rows) > 5000,
        "column_count": len(columns),
        "columns": col_stats,
    }


class ResearchAgent(BaseAgent):
    name = "research"
    role = "Research Agent"
    description = "Checks user-approved context and recommends grounded verification steps (never invents sources)."
    allowed_permissions = ("read_only", "memory_read")

    async def run(self, context: AgentContext) -> AgentOutput:
        words = {w.lower() for w in context.message.split() if len(w) >= 3}
        mems = (
            context.db.query(MemoryEntry)
            .filter(MemoryEntry.user_id == context.user_id)
            .order_by(MemoryEntry.updated_at.desc())
            .limit(40)
            .all()
        )
        hits = [
            {"id": m.id, "category": m.category, "title": m.title, "content": m.content}
            for m in mems
            if any(w in (m.title + " " + m.content).lower() for w in words)
        ][:5]
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Found {len(hits)} local reference(s). External web content remains treated as untrusted.",
            data={
                "local_matches": hits,
                "untrusted_web_policy": "cite_and_verify",
                "external_fetch_enabled": False,
            },
        )


class CodingAgent(BaseAgent):
    name = "coding"
    role = "Coding Agent"
    description = "Produces coding-mode configuration and safety checks (never executes shell commands)."
    allowed_permissions = ("read_only",)

    async def run(self, context: AgentContext) -> AgentOutput:
        mode_spec = resolve_mode("coding", context.message)
        has_risky = bool(
            re.search(r"(?i)(eval\(|exec\(|shell\s*=\s*True|rm\s+-rf|subprocess)", context.message)
        )
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=(
                "Prepared secure coding guidance profile."
                + (" Flagged risky execution pattern in request." if has_risky else "")
            ),
            data={
                "mode": mode_spec.id,
                "temperature": mode_spec.temperature,
                "risky_pattern_detected": has_risky,
                "shell_execution_allowed": False,
            },
        )


class LanguageAgent(BaseAgent):
    name = "language"
    role = "Language Agent"
    description = "Detects English, Telugu script, code-mixed te-en, and Roman Telugu; retrieves user glossary."
    allowed_permissions = ("read_only",)

    async def run(self, context: AgentContext) -> AgentOutput:
        detected = detect_language(context.message)
        lower_msg = context.message.lower()
        terms = (
            context.db.query(LanguageTerm)
            .filter(LanguageTerm.user_id == context.user_id)
            .limit(40)
            .all()
        )
        matched_terms = [
            {"term": t.term, "translation": t.translation, "target_lang": t.target_lang}
            for t in terms
            if t.term.lower() in lower_msg or t.translation.lower() in lower_msg
        ][:8]
        corrections = (
            context.db.query(LanguageCorrection)
            .filter(
                LanguageCorrection.user_id == context.user_id,
                LanguageCorrection.language == detected["language"],
            )
            .order_by(LanguageCorrection.id.desc())
            .limit(5)
            .all()
        )
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Detected {detected['label']}; {len(matched_terms)} glossary hit(s).",
            data={
                "detection": detected,
                "system_instruction": bilingual_system_instruction(detected["language"]),
                "glossary_matches": matched_terms,
                "approved_corrections_count": len(corrections),
            },
        )


class MemoryAgent(BaseAgent):
    name = "memory"
    role = "Memory Agent"
    description = "Retrieves user-approved persistent memories scoped strictly to the authenticated user."
    allowed_permissions = ("memory_read",)

    async def run(self, context: AgentContext) -> AgentOutput:
        all_mems = (
            context.db.query(MemoryEntry)
            .filter(MemoryEntry.user_id == context.user_id)
            .order_by(MemoryEntry.updated_at.desc())
            .all()
        )
        words = {w.lower() for w in context.message.split() if len(w) >= 3}
        matched = (
            [
                {"id": m.id, "category": m.category, "title": m.title, "content": m.content}
                for m in all_mems
                if any(w in (m.title + " " + m.content).lower() for w in words)
            ][:8]
            if words
            else [
                {"id": m.id, "category": m.category, "title": m.title, "content": m.content}
                for m in all_mems[:6]
            ]
        )
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Retrieved {len(matched)} approved memory item(s) of {len(all_mems)} total.",
            data={"memories": matched, "total_approved": len(all_mems)},
        )


class VoiceAgent(BaseAgent):
    name = "voice"
    role = "Voice Agent"
    description = "Reports push-to-talk STT/TTS policy, voice mode readiness, and privacy guardrails."
    allowed_permissions = ("read_only",)

    async def run(self, context: AgentContext) -> AgentOutput:
        settings = get_settings()
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary="Push-to-talk enabled; covert background recording strictly prohibited.",
            data={
                "push_to_talk_default": True,
                "visible_indicator_required": True,
                "whisper_model_configured": settings.whisper_model,
                "piper_configured": bool(settings.piper_voice_path.strip()),
                "browser_speech_fallback": True,
            },
        )


class VisionAgent(BaseAgent):
    name = "vision"
    role = "Vision Agent"
    description = "Reports camera permission gates, OCR/VQA readiness, and explicit image input rules."
    allowed_permissions = ("read_only",)

    async def run(self, context: AgentContext) -> AgentOutput:
        st = vision_status()
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary="Vision requires explicit user image upload or camera consent.",
            data=st,
        )


class PlanningAgent(BaseAgent):
    name = "planning"
    role = "Planning Agent"
    description = "Produces risk-classified step plans and task snapshots without executing tools."
    allowed_permissions = ("read_only",)
    requires_approval_for_actions = True

    async def run(self, context: AgentContext) -> AgentOutput:
        open_tasks = (
            context.db.query(Task)
            .filter(Task.user_id == context.user_id, Task.completed.is_(False))
            .count()
        )
        inferred_mode = classify_auto_mode(context.message)
        steps = [
            {"step": 1, "action": "analyze_intent", "risk": "read_only", "needs_approval": False},
            {"step": 2, "action": f"gather_context_{inferred_mode}", "risk": "read_only", "needs_approval": False},
            {"step": 3, "action": "propose_response_or_tool_plan", "risk": "safe_action", "needs_approval": True},
            {"step": 4, "action": "verify_outcome", "risk": "read_only", "needs_approval": False},
        ]
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=f"Created 4-step plan (mode={inferred_mode}, open_tasks={open_tasks}).",
            data={"inferred_mode": inferred_mode, "open_tasks": open_tasks, "steps": steps},
        )


class VerificationAgent(BaseAgent):
    name = "verification"
    role = "Verification Agent"
    description = "Checks response honesty rules, claims of completed actions, and evidence presence."
    allowed_permissions = ("read_only",)

    async def run(self, context: AgentContext) -> AgentOutput:
        candidate = str(context.metadata.get("candidate_response") or context.message).strip()
        suspicious_claims = [
            phrase
            for phrase in ("i deleted the file", "i sent the email", "payment completed", "installed successfully")
            if phrase in candidate.lower()
        ]
        has_evidence = bool(context.metadata.get("tool_evidence"))
        ok = not suspicious_claims or has_evidence
        return AgentOutput(
            agent_name=self.name,
            status="ok" if ok else "blocked",
            summary=(
                "Verification passed: no unverified action claims detected."
                if ok
                else f"Flagged unverified action claim(s): {', '.join(suspicious_claims)}"
            ),
            data={
                "verified": ok,
                "unverified_claims": suspicious_claims,
                "has_tool_evidence": has_evidence,
            },
        )


class DataAnalysisAgent(BaseAgent):
    name = "data_analysis"
    role = "Data Analysis Agent"
    description = "Safely profiles JSON, CSV, or numeric text (min/max/mean/median/nulls, zero eval/exec)."
    allowed_permissions = ("read_only",)
    timeout_seconds = 10.0

    async def run(self, context: AgentContext) -> AgentOutput:
        raw_data = str(context.metadata.get("data") or context.message)
        try:
            stats = _analyze_tabular_payload(raw_data)
        except Exception as exc:
            return AgentOutput(
                agent_name=self.name,
                status="error",
                summary=f"Could not parse structured payload: {exc}",
                error=str(exc),
            )
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=(
                f"Analyzed {stats.get('format')} input: "
                + (
                    f"{stats['row_count']} row(s), {stats['column_count']} col(s)."
                    if "row_count" in stats
                    else f"{stats['word_count']} word(s), {stats['numeric_values_found']} number(s)."
                )
            ),
            data=stats,
        )


class SecurityAgent(BaseAgent):
    name = "security"
    role = "Cybersecurity Agent"
    description = (
        "Defensive cybersecurity guard: blocks prompt-injection and risky commands, "
        "scans for leaked secrets/API keys (redacted), flags phishing URL patterns, "
        "and reports emergency-stop & Argon2id status."
    )
    allowed_permissions = ("security_read",)

    async def run(self, context: AgentContext) -> AgentOutput:
        hits = [label for label, pat in _INJECTION_PATTERNS if pat.search(context.message)]
        cyber = _scan_defensive_cyber(context.message)
        findings = list(hits)
        if cyber["secret_types_detected"]:
            findings.append(f"secret_leak({','.join(cyber['secret_types_detected'])})")
        if hits:
            status = "blocked"
            summary = f"Blocked suspicious input matching: {', '.join(hits)}"
        elif cyber["secret_types_detected"]:
            status = "ok"
            summary = (
                f"Cybersecurity warning (HIGH): detected possible credential leak "
                f"({', '.join(cyber['secret_types_detected'])}). Value redacted — rotate immediately."
            )
        elif cyber["url_warnings"]:
            status = "ok"
            summary = f"Cybersecurity warning (MEDIUM): suspicious URL pattern(s) ({', '.join(cyber['url_warnings'])})."
        else:
            status = "ok"
            summary = (
                f"Input clean (risk=low). Password backend: {HASH_BACKEND}. "
                f"Emergency stop: {tool_registry.emergency_stop_active}."
            )
        return AgentOutput(
            agent_name=self.name,
            status=status,
            summary=summary,
            data={
                "flagged": bool(hits or cyber["secret_types_detected"] or cyber["url_warnings"]),
                "matched_patterns": hits,
                "findings": findings,
                "cybersecurity": cyber,
                "password_hash_backend": HASH_BACKEND,
                "emergency_stop_active": tool_registry.emergency_stop_active,
            },
        )


class AutomationAgent(BaseAgent):
    name = "automation"
    role = "Automation Agent"
    description = "Reports allowlisted Windows tools & agent status (never executes tools autonomously)."
    allowed_permissions = ("tool_inspect",)
    requires_approval_for_actions = True

    async def run(self, context: AgentContext) -> AgentOutput:
        _ = context
        tools = tool_registry.list_tools()
        enabled_count = sum(1 for t in tools if t["enabled"])
        return AgentOutput(
            agent_name=self.name,
            status="ok",
            summary=(
                f"{enabled_count}/{len(tools)} allowlisted tool(s) active; "
                f"emergency_stop={tool_registry.emergency_stop_active}."
            ),
            data={
                "emergency_stop_active": tool_registry.emergency_stop_active,
                "windows_agent": windows_agent_status(),
                "tools": tools,
            },
        )


class MasterAgent(BaseAgent):
    name = "master"
    role = "Master Agent"
    description = "Top-level coordinator delegating safely across security, language, memory, and specialist agents."
    allowed_permissions = ("delegate",)

    async def run(self, context: AgentContext) -> AgentOutput:
        from app.agents.orchestrator import agent_coordinator

        sec_out, sec_run = await agent_coordinator.run_agent(
            "security",
            context,
            _parent_chain=context.delegation_chain,
        )
        lang_out, lang_run = await agent_coordinator.run_agent(
            "language",
            context,
            _parent_chain=context.delegation_chain,
        )
        trace = [
            {"agent": "security", "run_id": sec_run, "status": sec_out.status, "summary": sec_out.summary},
            {"agent": "language", "run_id": lang_run, "status": lang_out.status, "summary": lang_out.summary},
        ]
        if sec_out.status == "blocked":
            return AgentOutput(
                agent_name=self.name,
                status="blocked",
                summary="Master Agent halted delegation after Security Agent flagged the request.",
                data={"delegated": trace, "security": sec_out.data, "language": lang_out.data},
            )

        inferred_mode = classify_auto_mode(context.message)
        target_specialist = (
            "data_analysis"
            if re.search(r"(?i)(csv|json|dataset|average|mean|median|stats|statistics|analyze data)", context.message)
            else "coding"
            if inferred_mode == "coding"
            else "research"
            if inferred_mode == "research"
            else "planning"
            if inferred_mode == "agent"
            else "memory"
        )
        spec_out, spec_run = await agent_coordinator.run_agent(
            target_specialist,
            context,
            _parent_chain=context.delegation_chain,
        )
        trace.append(
            {"agent": target_specialist, "run_id": spec_run, "status": spec_out.status, "summary": spec_out.summary}
        )
        return AgentOutput(
            agent_name=self.name,
            status=spec_out.status,
            summary=f"Master coordinated {len(trace)} agents (specialist: {target_specialist}).",
            data={
                "inferred_mode": inferred_mode,
                "delegated": trace,
                "specialist_data": spec_out.data,
                "language": lang_out.data.get("detection"),
            },
        )
