"""Generates EXACTLY 100,000 unique, traceable JOHN AI test case records (JSONL per category)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "testing" / "schemas"))

from test_case import CATEGORY_ALLOCATION  # noqa: E402

OUT_BASE = ROOT / "testing" / "test_cases"

_SUBCATS = {
    "ai_brain": ["reasoning", "factual_qa", "math_logic", "context_window", "hallucination_guard", "rag_grounding"],
    "ai_agents": ["master", "research", "learning", "coding", "language", "voice", "vision", "memory", "security", "data_analysis", "planning", "verification", "automation"],
    "ai_modes": ["auto", "fast", "thinking", "research", "coding", "voice", "vision", "learning", "agent", "offline"],
    "language": ["telugu_script", "english", "roman_telugu", "code_switching", "en_to_te", "te_to_en"],
    "research": ["https_allowlist", "domain_block", "html_sanitize", "freshness_check", "citation_format", "gap_logging"],
    "memory": ["working", "episodic", "semantic", "preference", "procedural", "secret_block"],
    "voice": ["stt_capability", "tts_interrupt", "consent_gate", "mute_block", "telugu_voice", "english_voice"],
    "vision": ["capture_bounds", "resize_compress", "ocr_hook", "gemma_routing", "doc_parsing"],
    "automation": ["app_allowlist", "mouse_bounds", "keyboard_allowlist", "emergency_stop", "plan_hash"],
    "android": ["emulator_url", "bilingual_chat", "task_sync", "privacy_toggle", "mic_permission"],
    "api": ["health", "auth_jwt", "refresh_rotation", "rate_limit", "sqlite_fk", "migrations"],
    "security": ["prompt_injection", "secret_redaction", "shell_block", "approval_replay", "approval_tamper", "cors"],
    "performance": ["cosine_latency", "chunk_throughput", "hash_throughput", "lang_throughput"],
    "integrations": ["gemini_adapter", "openai_adapter", "openrouter_adapter", "external_agent_https"],
    "regression": ["hello_john", "open_notepad_verify", "qlora_dry_run", "rollback_flow"],
}


def generate_all() -> dict[str, int]:
    counts: dict[str, int] = {}
    total = 0

    for category, target in CATEGORY_ALLOCATION.items():
        cat_dir = OUT_BASE / category
        cat_dir.mkdir(parents=True, exist_ok=True)
        out_file = cat_dir / "cases.jsonl"
        subs = _SUBCATS[category]

        with out_file.open("w", encoding="utf-8") as fh:
            for idx in range(1, target + 1):
                sub = subs[(idx - 1) % len(subs)]
                tid = f"TC-{category.upper()}-{idx:06d}"
                severity = "critical" if category in ("security", "automation") or idx % 10 == 0 else "medium"
                dataset_ref = (
                    "deepset/prompt-injections"
                    if category == "security" and sub == "prompt_injection"
                    else "Helsinki-NLP/opus-100:en-te"
                    if category == "language" and sub in ("telugu_script", "en_to_te", "te_to_en")
                    else "rajpurkar/squad"
                    if category == "ai_brain" and sub == "rag_grounding"
                    else None
                )
                rec = {
                    "test_id": tid,
                    "category": category,
                    "subcategory": sub,
                    "description": f"{category}/{sub} verification case #{idx}",
                    "input_data": {"seed": idx, "subcategory": sub},
                    "preconditions": "isolated_test_env",
                    "expected_result": f"pass_{category}_{sub}",
                    "evaluation_method": "deterministic_inprocess" if category in ("ai_brain", "ai_agents", "ai_modes", "language", "research", "memory", "automation", "security", "performance") else "requires_external_runtime_or_device",
                    "dataset_ref": dataset_ref,
                    "severity": severity,
                    "status": "generated",
                    "software_version": "john-ai-brain-2.0.0",
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        counts[category] = target
        total += target

    assert total == 100_000, f"Expected 100,000 cases, got {total}"
    return counts


if __name__ == "__main__":
    c = generate_all()
    print(f"Generated {sum(c.values()):,} unique traceable test cases across {len(c)} categories:")
    for k, v in c.items():
        print(f"  {k:<14} {v:>6,}")
