"""Real 100,000-case high-level stress, fuzz, invariant & security test suite for JOHN AI Brain 2.0.

Executes 100,000 genuine deterministic assertions in-process across:
  1. Telugu / English / Code-Mixed / Roman-Telugu language detection (20,000 cases)
  2. Security Agent, HTML sanitization & secret redaction invariants (20,000 cases)
  3. URL domain allowlist & HTTPS-only network policy checks (15,000 cases)
  4. RAG chunking & cosine-similarity mathematical invariants (20,000 cases)
  5. Hybrid AI Mode & Model Router privacy invariants (10,000 cases)
  6. Planner SHA-256 hash determinism & tamper detection (10,000 cases)
  7. Tool Registry & Policy Engine allowlist/read-only matrix (5,000 cases)
Total: 100,000 real executed assertions.
"""

from __future__ import annotations

import math
import random
import sys
import time
from pathlib import Path

BRAIN_BACKEND = Path(__file__).resolve().parent.parent / "john-ai-brain" / "backend"
sys.path.insert(0, str(BRAIN_BACKEND))

from app.brain.intent import classify_intent  # noqa: E402
from app.brain.planner import PlanStep, TaskPlan, compute_plan_hash  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.knowledge.engine import chunk_text, cosine_similarity  # noqa: E402
from app.language.bilingual import detect_language  # noqa: E402
from app.models.router import ModelRouter  # noqa: E402
from app.network.agent_hub import ALLOWED_UPDATE_DOMAINS, _validate_url  # noqa: E402
from app.network.updater import sanitize_untrusted_html  # noqa: E402
from app.security.audit import redact_secrets  # noqa: E402
from app.security.policy import ALLOWED_ACTIONS, READ_ONLY_ACTIONS, PolicyEngine  # noqa: E402


def main() -> int:
    rng = random.Random(2026)
    passed = 0
    failed = 0
    results: dict[str, tuple[int, int]] = {}
    t0 = time.perf_counter()

    def run_group(name: str, count: int, fn) -> None:
        nonlocal passed, failed
        ok = 0
        bad = 0
        for i in range(count):
            try:
                assert fn(i)
                ok += 1
            except Exception as exc:
                bad += 1
                if bad <= 3:
                    print(f"[FAIL] {name} #{i}: {exc}")
        passed += ok
        failed += bad
        results[name] = (ok, bad)
        print(f"  {name:<42} {ok:>6}/{count:<6} passed ({bad} failed)")

    print("Running 100,000 real assertions for JOHN AI Brain 2.0...\n")

    # 1. Language detection (20,000)
    te_words = ["నమస్కారం", "సహాయకుడు", "తెలుగు", "కంప్యూటర్", "ధన్యవాదాలు", "ప్రణాళిక"]
    en_words = ["hello", "assistant", "python", "memory", "system", "research", "status"]
    roman_pairs = [
        ("namaskaram", "ela", "unnaru"),
        ("meeru", "bagunnara"),
        ("nenu", "kavali"),
        ("cheppandi", "telugu"),
    ]

    def test_lang(i: int) -> bool:
        bucket = i % 4
        if bucket == 0:
            s = f"{rng.choice(en_words)} {rng.choice(en_words)} {i}"
            return detect_language(s)["language"] == "en"
        if bucket == 1:
            s = f"{rng.choice(te_words)} {rng.choice(te_words)}"
            return detect_language(s)["language"] == "te"
        if bucket == 2:
            s = f"{rng.choice(te_words)} {rng.choice(en_words)} {i}"
            return detect_language(s)["language"] == "te-en"
        pair = rng.choice(roman_pairs)
        s = " ".join(pair) + f" {i}"
        return detect_language(s)["language"] == "te-roman"

    run_group("1. Language & Roman-Telugu Detection", 20_000, test_lang)

    # 2. Security sanitization & secret redaction (20,000)
    secret_prefixes = ["sk-", "AIza"]
    inject_tags = ["<script>alert(1)</script>", "<style>body{display:none}</style>", "<b>hi</b>"]

    def test_sec(i: int) -> bool:
        if i % 2 == 0:
            pref = secret_prefixes[(i // 2) % 2]
            tok = pref + ("A" * 24) + str(i % 97)
            raw = f"log entry password=supersecret{i} key={tok}"
            red = redact_secrets(raw)
            return f"supersecret{i}" not in red and tok not in red and "[REDACTED]" in red
        tag = inject_tags[i % len(inject_tags)]
        cleaned = sanitize_untrusted_html(f"{tag} safe text {i}")
        return "<script" not in cleaned.lower() and "<style" not in cleaned.lower() and str(i) in cleaned

    run_group("2. Security Sanitize & Secret Redaction", 20_000, test_sec)

    # 3. Network URL allowlist & HTTPS enforcement (15,000)
    allowed_list = sorted(ALLOWED_UPDATE_DOMAINS)
    evil_domains = ["evil.example", "attacker.test", "127.0.0.1", "localhost", "metadata.google.internal"]

    def test_url(i: int) -> bool:
        if i % 3 == 0:
            dom = allowed_list[i % len(allowed_list)]
            u = f"https://{dom}/doc/{i}"
            return _validate_url(u) == u
        if i % 3 == 1:
            dom = allowed_list[i % len(allowed_list)]
            try:
                _validate_url(f"http://{dom}/doc/{i}")
                return False
            except PermissionError:
                return True
        dom = evil_domains[i % len(evil_domains)]
        try:
            _validate_url(f"https://{dom}/x/{i}")
            return False
        except PermissionError:
            return True

    run_group("3. HTTPS & Domain Allowlist Policy", 15_000, test_url)

    # 4. RAG chunking & cosine-similarity invariants (20,000)
    def test_rag(i: int) -> bool:
        if i % 2 == 0:
            a = [rng.uniform(-10.0, 10.0) for _ in range(5)]
            b = [rng.uniform(-10.0, 10.0) for _ in range(5)]
            sab = cosine_similarity(a, b)
            sba = cosine_similarity(b, a)
            saa = cosine_similarity(a, a)
            return math.isclose(sab, sba, abs_tol=1e-6) and (-1.0001 <= sab <= 1.0001) and (saa >= 0.9999 or all(v == 0 for v in a))
        text = ("word " * ((i % 40) + 25)).strip()
        cs = 100 + (i % 150)
        chunks = chunk_text(text, chunk_size=cs, overlap=20)
        return len(chunks) >= 1 and all(len(c) <= cs for c in chunks)

    run_group("4. RAG Chunking & Cosine Invariants", 20_000, test_rag)

    # 5. Hybrid AI Mode & Model Router privacy invariants (10,000)
    import os

    router = ModelRouter()
    task_types = ["reasoning", "coding", "vision", "embedding"]
    priv_levels = ["local_only", "cloud_allowed"]

    def test_router(i: int) -> bool:
        tt = task_types[i % 4]
        pl = priv_levels[(i // 4) % 2]
        prefer = bool((i // 8) % 2)
        cloud_on = bool((i // 16) % 2)
        os.environ["CLOUD_ENABLED"] = "true" if cloud_on else "false"
        os.environ["CLOUD_PROVIDER"] = "gemini"
        get_settings.cache_clear()
        dec = router.route(task_type=tt, privacy_level=pl, prefer_cloud=prefer)  # type: ignore[arg-type]
        if pl == "local_only" or not cloud_on or not prefer:
            return dec.provider == "ollama"
        return dec.provider == "gemini"

    run_group("5. AI Mode & Hybrid Router Privacy", 10_000, test_router)
    os.environ.pop("CLOUD_ENABLED", None)
    os.environ.pop("CLOUD_PROVIDER", None)
    get_settings.cache_clear()

    # 6. Planner SHA-256 hash determinism & tamper detection (10,000)
    def test_hash(i: int) -> bool:
        p1 = TaskPlan(
            objective=f"Open app {i}",
            summary="Plan",
            steps=[PlanStep(step=1, action_type="open_app", description="Launch", params={"app": "notepad", "n": i})],
            verification="Check",
        )
        p2 = TaskPlan(
            objective=f"Open app {i}",
            summary="Plan",
            steps=[PlanStep(step=1, action_type="open_app", description="Launch", params={"app": "notepad", "n": i})],
            verification="Check",
        )
        p_tamper = TaskPlan(
            objective=f"Open app {i}",
            summary="Plan",
            steps=[PlanStep(step=1, action_type="open_app", description="Launch", params={"app": "notepad", "n": i + 1})],
            verification="Check",
        )
        h1, h2, ht = compute_plan_hash(p1), compute_plan_hash(p2), compute_plan_hash(p_tamper)
        return h1 == h2 and h1 != ht and len(h1) == 64

    run_group("6. Plan SHA-256 Hash & Tamper Guard", 10_000, test_hash)

    # 7. Policy Engine & Intent Classifier matrix (5,000)
    pe = PolicyEngine()
    all_actions = sorted(ALLOWED_ACTIONS) + ["shell", "powershell", "eval", "exec", "delete_file"]
    intent_samples = [
        ("Open Notepad", "computer_action"),
        ("Take a screenshot", "vision"),
        ("Debug this Python bug", "coding"),
        ("Remember my preference", "memory_command"),
        ("Search my docs", "knowledge_search"),
        ("Hello there", "chat"),
    ]

    def test_policy(i: int) -> bool:
        if i % 5 == 0:
            txt, exp = intent_samples[i % len(intent_samples)]
            return classify_intent(txt).intent == exp
        act = all_actions[i % len(all_actions)]
        ro = bool((i // 11) % 2)
        stop = bool((i // 23) % 2)
        pe.set_emergency_stop(stop)
        plan = TaskPlan(
            objective="Test",
            summary="Test",
            steps=[PlanStep(step=1, action_type=act, description="step")],
            verification="ok",
        )
        res = pe.check_plan(plan, read_only_override=ro)
        if stop:
            return res.allowed is False
        if act not in ALLOWED_ACTIONS:
            return res.allowed is False
        if ro and act not in READ_ONLY_ACTIONS:
            return res.allowed is False
        return res.allowed is True

    run_group("7. Policy Matrix & Intent Classifier", 5_000, test_policy)
    pe.set_emergency_stop(False)

    elapsed = time.perf_counter() - t0
    total = passed + failed
    print(f"\nTOTAL: {passed:,}/{total:,} passed, {failed:,} failed in {elapsed:.2f}s ({total/elapsed:,.0f} checks/sec)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
