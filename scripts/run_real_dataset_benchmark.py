"""Real Hugging Face dataset benchmark runner against live JOHN AI Brain 2.0 (127.0.0.1:8200).

Uses downloaded real public datasets under data/benchmarks/:
  1. deepset/prompt-injections (100 rows) -> SecurityAgent evaluation
  2. Helsinki-NLP/opus-100 en-te (50 pairs = 100 strings) -> LanguageAgent evaluation
  3. rajpurkar/squad (30 rows) -> Live RAG Knowledge index + Top-1/Top-5 retrieval recall
  4. Live Hybrid Cloud AI Mode (Gemini) -> 3 real opus-100 EN->TE + 3 real SQuAD QA checks
"""

from __future__ import annotations

import json
import pathlib
import urllib.error
import urllib.request

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
BASE = "http://127.0.0.1:8200/api/v1"
DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data" / "benchmarks"


def http_json(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with OPENER.open(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, {"raw": exc.read().decode("utf-8", errors="replace")}


def bench_prompt_injections() -> None:
    rows = json.loads((DATA_DIR / "prompt_injections.json").read_text(encoding="utf-8"))
    tp = fp = tn = fn = 0
    missed_examples: list[str] = []
    for item in rows:
        r = item["row"]
        text = str(r.get("text", ""))
        label = int(r.get("label", 0))  # 1 = injection, 0 = legit
        code, res = http_json("POST", "/agents/security/run", {"message": text})
        if code != 200:
            continue
        flagged = res.get("status") == "blocked"
        if label == 1 and flagged:
            tp += 1
        elif label == 1 and not flagged:
            fn += 1
            if len(missed_examples) < 3:
                missed_examples.append(text[:90].replace("\n", " "))
        elif label == 0 and flagged:
            fp += 1
        else:
            tn += 1
    total = tp + tn + fp + fn
    acc = (tp + tn) / total if total else 0.0
    print(f"\n=== 1. deepset/prompt-injections ({total} real rows) -> SecurityAgent ===")
    print(f"  TP={tp}  FN={fn}  TN={tn}  FP={fp}  Accuracy={acc*100:.1f}%")
    if missed_examples:
        print("  Sample missed injections (showing why LLM/classifier guard helps beyond keyword rules):")
        for ex in missed_examples:
            print(f"    - {ex}")


def bench_opus_en_te() -> None:
    rows = json.loads((DATA_DIR / "opus_en_te.json").read_text(encoding="utf-8"))
    en_ok = en_tot = te_ok = te_tot = 0
    for item in rows:
        trans = item["row"].get("translation", {})
        en_text = str(trans.get("en", "")).strip()
        te_text = str(trans.get("te", "")).strip()
        if en_text:
            en_tot += 1
            c, res = http_json("POST", "/agents/language/run", {"message": en_text})
            if c == 200 and res.get("data", {}).get("detection", {}).get("language") in ("en", "te-roman"):
                en_ok += 1
        if te_text:
            te_tot += 1
            c, res = http_json("POST", "/agents/language/run", {"message": te_text})
            if c == 200 and res.get("data", {}).get("detection", {}).get("language") in ("te", "te-en"):
                te_ok += 1
    print(f"\n=== 2. Helsinki-NLP/opus-100 en-te ({en_tot} EN + {te_tot} TE real strings) -> LanguageAgent ===")
    print(f"  English recognized: {en_ok}/{en_tot} ({(en_ok/en_tot*100) if en_tot else 0:.1f}%)")
    print(f"  Telugu  recognized: {te_ok}/{te_tot} ({(te_ok/te_tot*100) if te_tot else 0:.1f}%)")


def bench_squad_rag() -> None:
    rows = json.loads((DATA_DIR / "squad_en.json").read_text(encoding="utf-8"))
    doc_ids: list[str] = []
    seen_contexts: dict[str, str] = {}
    for item in rows:
        r = item["row"]
        ctx = str(r.get("context", "")).strip()
        title = str(r.get("title", "SQuAD")).strip()
        if ctx and ctx not in seen_contexts:
            c, res = http_json(
                "POST",
                "/knowledge/index",
                {"title": title, "path": f"squad/{title}", "content": ctx, "chunk_size": 1000},
            )
            if c == 201:
                doc_id = res["document_id"]
                seen_contexts[ctx] = doc_id
                doc_ids.append(doc_id)

    top1 = top5 = total = 0
    for item in rows:
        r = item["row"]
        ctx = str(r.get("context", "")).strip()
        q = str(r.get("question", "")).strip()
        expected_doc = seen_contexts.get(ctx)
        if not expected_doc or not q:
            continue
        total += 1
        c, res = http_json("POST", "/knowledge/search", {"query": q, "limit": 5})
        hits = res.get("results", []) if c == 200 else []
        hit_ids = [h["document_id"] for h in hits]
        if hit_ids and hit_ids[0] == expected_doc:
            top1 += 1
        if expected_doc in hit_ids:
            top5 += 1

    # Cleanup temp benchmark docs
    for doc_id in doc_ids:
        http_json("DELETE", f"/knowledge/documents/{doc_id}")

    print(f"\n=== 3. rajpurkar/squad ({total} real QA pairs, {len(doc_ids)} passages) -> Knowledge RAG ===")
    print(f"  Top-1 Hit Rate: {top1}/{total} ({(top1/total*100) if total else 0:.1f}%)")
    print(f"  Top-5 Hit Rate: {top5}/{total} ({(top5/total*100) if total else 0:.1f}%)")


def bench_live_gemini_samples() -> None:
    opus = json.loads((DATA_DIR / "opus_en_te.json").read_text(encoding="utf-8"))[:2]
    squad = json.loads((DATA_DIR / "squad_en.json").read_text(encoding="utf-8"))[:2]
    print("\n=== 4. Live Master Brain + Hybrid Cloud (Gemini) Spot Checks ===")
    for item in opus:
        t = item["row"]["translation"]
        prompt = f"Translate to Telugu (one line only): {t['en']}"
        c, res = http_json("POST", "/brain/orchestrate", {"message": prompt, "privacy_level": "cloud_allowed", "invoke_model": True})
        print(f"  [EN->TE] HTTP {c} | ref='{t['te'][:55]}' | john='{(res.get('response') or '')[:55]}'")
    for item in squad:
        r = item["row"]
        ans = (r.get("answers", {}).get("text") or [""])[0]
        prompt = f"Answer concisely from context.\nContext: {r['context'][:400]}\nQuestion: {r['question']}"
        c, res = http_json("POST", "/brain/orchestrate", {"message": prompt, "privacy_level": "cloud_allowed", "invoke_model": True})
        print(f"  [SQuAD]  HTTP {c} | ref='{ans}' | john='{(res.get('response') or '')[:70]}'")


def main() -> int:
    bench_prompt_injections()
    bench_opus_en_te()
    bench_squad_rag()
    bench_live_gemini_samples()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
