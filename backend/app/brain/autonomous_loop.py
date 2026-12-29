"""Plan -> Execute -> Verify -> Retry autonomous task loop for JOHN AI.

Handles novel multi-step goals safely using ONLY read-only specialist checks and
verified tools; flags any state-changing/OS action as `needs_approval` instead of
executing silently. Never claims AGI or unverified actions.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.agents.base import AgentContext
from app.agents.orchestrator import agent_coordinator
from app.ai_providers.base import ProviderError, ProviderMessage
from app.ai_providers.registry import get_provider
from app.api.knowledge_graph import recall_kg_facts
from app.config import get_settings
from app.database.models import AutonomousRun
from app.language.bilingual import detect_language
from app.tools.registry import tool_registry

MAX_RETRIES_PER_STEP = 1
_RISKY_ACTION_RE = re.compile(
    r"\b(?:delete|remove|erase|uninstall|format|kill|terminate|shutdown|restart|reboot|send\s+email|deploy|push|install|purchase|pay|open\s+\w+|launch\s+\w+)\b",
    re.I,
)


def _build_plan(goal: str) -> list[dict[str, Any]]:
    lower = goal.lower()
    steps: list[dict[str, Any]] = [
        {"index": 1, "phase": "security", "title": "Screen goal for prompt-injection & policy risks", "kind": "agent", "target": "security"},
        {"index": 2, "phase": "recall", "title": "Recall Knowledge Graph & memory context", "kind": "kg_recall", "target": "knowledge_graph"},
    ]
    if any(k in lower for k in ("telugu", "తెలుగు", "translate", "grammar", "roman")):
        steps.append({"index": len(steps) + 1, "phase": "language", "title": "Analyze bilingual Telugu/English intent", "kind": "agent", "target": "language"})
    if any(k in lower for k in ("cpu", "ram", "gpu", "battery", "disk", "system", "hardware", "pc", "status", "health")):
        steps.append({"index": len(steps) + 1, "phase": "telemetry", "title": "Inspect live system & GPU telemetry", "kind": "tool", "target": "system.status"})
    if any(k in lower for k in ("csv", "json", "average", "mean", "median", "stats", "dataset", "analyze", "numbers")):
        steps.append({"index": len(steps) + 1, "phase": "data", "title": "Profile structured data safely", "kind": "agent", "target": "data_analysis"})
    if any(k in lower for k in ("code", "python", "typescript", "api", "bug", "test", "refactor", "build", "debug")):
        steps.append({"index": len(steps) + 1, "phase": "engineering", "title": "Prepare safe coding & review strategy", "kind": "agent", "target": "coding"})
    if any(k in lower for k in ("research", "source", "docs", "paper", "compare", "find", "fact")):
        steps.append({"index": len(steps) + 1, "phase": "research", "title": "Gather local grounded references", "kind": "agent", "target": "research"})

    steps.append({"index": len(steps) + 1, "phase": "plan", "title": "Decompose goal into concrete execution plan", "kind": "agent", "target": "planning"})

    if _RISKY_ACTION_RE.search(goal):
        steps.append({
            "index": len(steps) + 1,
            "phase": "approval_gate",
            "title": "State-changing action detected — hold for human approval",
            "kind": "approval_gate",
            "target": "human_approval",
        })

    steps.append({"index": len(steps) + 1, "phase": "verify", "title": "Verify honesty & evidence completeness", "kind": "agent", "target": "verification"})
    return steps


async def _synthesize_summary(goal: str, evidence_lines: list[str], use_llm: bool) -> str:
    compact = "\n".join(f"- {ln}" for ln in evidence_lines)
    if not use_llm:
        return f"Completed verified multi-step analysis for goal:\n{compact}"

    settings = get_settings()
    if settings.john_strict_local_only:
        return f"Completed 100% local verified analysis (cloud disabled by JOHN_STRICT_LOCAL_ONLY):\n{compact}"

    lang_code = detect_language(goal)["language"]
    for pid in (settings.default_ai_provider.lower().strip(), "gemini", "openrouter"):
        if pid in ("", "local_status"):
            continue
        prov = get_provider(pid)
        if prov is None:
            continue
        fmt_ok, _ = prov.key_format_status()
        if not (fmt_ok and prov.is_configured()):
            continue
        try:
            text = await prov.generate(
                [
                    ProviderMessage(
                        role="system",
                        content=(
                            "You are JOHN AI synthesizing the verified output of a Plan-Execute-Verify loop. "
                            "Be concise, practical, and strictly grounded in the provided evidence. "
                            "Never claim an unapproved action was executed. "
                            f"Respond in language code: {lang_code}."
                        ),
                    ),
                    ProviderMessage(
                        role="user",
                        content=f"Goal: {goal}\n\nVerified Step Evidence:\n{compact}",
                    ),
                ],
                temperature=0.3,
            )
            if text.strip():
                return text.strip()
        except ProviderError:
            continue

    return f"Completed verified multi-step analysis (no live cloud LLM available):\n{compact}"


async def run_autonomous_loop(
    db: Session,
    *,
    user_id: int,
    goal: str,
    use_llm: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    run_id = uuid.uuid4().hex[:16]
    plan = _build_plan(goal)
    executed_steps: list[dict[str, Any]] = []
    evidence_lines: list[str] = []
    final_status = "completed"
    blocked = False

    for step in plan:
        step_start = time.perf_counter()
        attempts = 0
        outcome = "ok"
        output_summary = ""
        verified = False
        evidence: dict[str, Any] = {}

        if blocked:
            executed_steps.append({
                **step,
                "status": "skipped",
                "attempts": 0,
                "verified": False,
                "summary": "Skipped after security halt.",
                "duration_ms": 0,
            })
            continue

        if step["kind"] == "approval_gate":
            outcome = "needs_approval"
            verified = True
            output_summary = "Held for explicit human approval — no state-changing command was executed."
            final_status = "needs_approval"
            evidence = {"policy": "human_in_the_loop"}
        else:
            while attempts <= MAX_RETRIES_PER_STEP:
                attempts += 1
                try:
                    if step["kind"] == "kg_recall":
                        facts = recall_kg_facts(db, user_id, goal, limit=6)
                        output_summary = f"Recalled {len(facts)} Knowledge Graph fact(s)."
                        evidence = {"facts": facts}
                        verified = True
                        outcome = "ok"
                    elif step["kind"] == "tool":
                        res = tool_registry.execute(step["target"], {})
                        gpu = res.get("gpu") or {}
                        output_summary = (
                            f"CPU {res.get('cpu_percent', '?')}%, RAM {res.get('ram_percent', '?')}%"
                            + (
                                f", GPU {gpu.get('utilization_gpu_percent', '?')}% ({gpu.get('memory_used_mb', '?')}/{gpu.get('memory_total_mb', '?')} MiB)"
                                if gpu.get("available")
                                else ""
                            )
                        )
                        evidence = res
                        verified = "cpu_count" in res
                        outcome = "ok" if verified else "warning"
                    else:
                        meta: dict[str, Any] = {}
                        if step["target"] == "verification":
                            meta["tool_evidence"] = evidence_lines
                            meta["candidate_response"] = "\n".join(evidence_lines)
                        out, agent_run_id = await agent_coordinator.run_agent(
                            step["target"],
                            AgentContext(user_id=user_id, message=goal, db=db, metadata=meta),
                            allow_duplicate=True,
                        )
                        output_summary = out.summary
                        evidence = {"agent_run_id": agent_run_id, "data": out.data}
                        if out.status == "blocked":
                            outcome = "blocked"
                            verified = True
                            if step["target"] == "security":
                                blocked = True
                                final_status = "blocked"
                        elif out.status == "ok":
                            outcome = "ok"
                            verified = True
                        else:
                            outcome = "error"
                            verified = False
                    break
                except Exception as exc:
                    output_summary = f"Attempt {attempts} failed: {str(exc)[:160]}"
                    outcome = "error"
                    verified = False

        elapsed = int((time.perf_counter() - step_start) * 1000)
        evidence_lines.append(f"[{step['phase']}:{outcome}] {output_summary}")
        executed_steps.append({
            **step,
            "status": outcome,
            "attempts": attempts,
            "verified": verified,
            "summary": output_summary,
            "duration_ms": elapsed,
            "evidence": evidence,
        })

    final_summary = (
        f"Halted safely by Security Agent: {evidence_lines[0]}"
        if blocked and evidence_lines
        else await _synthesize_summary(goal, evidence_lines, use_llm=use_llm)
    )
    total_ms = int((time.perf_counter() - started) * 1000)

    row = AutonomousRun(
        run_id=run_id,
        user_id=user_id,
        goal=goal,
        status=final_status,
        steps_json=json.dumps(executed_steps, ensure_ascii=False),
        summary=final_summary,
        duration_ms=total_ms,
    )
    db.add(row)
    db.commit()

    return {
        "run_id": run_id,
        "goal": goal,
        "status": final_status,
        "step_count": len(executed_steps),
        "verified_steps": sum(1 for s in executed_steps if s.get("verified")),
        "duration_ms": total_ms,
        "summary": final_summary,
        "steps": executed_steps,
    }
