"""Real multi-document RAG benchmark (MRR / Top-1/3/5) + controlled live concurrency load test."""

from __future__ import annotations

import concurrent.futures
import json
import pathlib
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
BASE = "http://127.0.0.1:8200/api/v1"
DATA_PATH = ROOT / "data" / "benchmarks" / "squad_diverse.json"
OUT_PATH = ROOT / "testing" / "reports" / "live_benchmark.json"


def http_json(method: str, path: str, payload: dict | None = None) -> tuple[int, dict, float]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    t0 = time.perf_counter()
    try:
        with OPENER.open(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body, (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as exc:
        return exc.code, {}, (time.perf_counter() - t0) * 1000.0


def pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1))))], 2)


def run_multi_doc_rag() -> dict:
    rows = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    doc_ids: list[str] = []
    pairs: list[tuple[str, str]] = []
    for item in rows:
        r = item["row"]
        c, res, _ = http_json(
            "POST",
            "/knowledge/index",
            {"title": r["title"], "path": f"squad/{r['id']}", "content": r["context"], "chunk_size": 1200},
        )
        if c == 201:
            did = res["document_id"]
            doc_ids.append(did)
            pairs.append((did, r["question"]))

    top1 = top3 = top5 = 0
    rr_sum = 0.0
    for expected_did, question in pairs:
        c, res, _ = http_json("POST", "/knowledge/search", {"query": question, "limit": 5})
        hits = [h["document_id"] for h in res.get("results", [])] if c == 200 else []
        if expected_did in hits:
            rank = hits.index(expected_did) + 1
            rr_sum += 1.0 / rank
            if rank == 1:
                top1 += 1
            if rank <= 3:
                top3 += 1
            if rank <= 5:
                top5 += 1

    # Cleanup temp benchmark docs
    for did in doc_ids:
        http_json("DELETE", f"/knowledge/documents/{did}")

    n = len(pairs) or 1
    return {
        "distinct_documents": len(doc_ids),
        "queries": len(pairs),
        "top1_hit_rate": round(top1 / n, 4),
        "top3_hit_rate": round(top3 / n, 4),
        "top5_hit_rate": round(top5 / n, 4),
        "mrr": round(rr_sum / n, 4),
    }


def run_load_test(total_requests: int = 100, workers: int = 10) -> dict:
    endpoints = [
        ("GET", "/health", None),
        ("GET", "/brain/status", None),
        ("GET", "/agents", None),
        ("POST", "/language/detect", {"text": "namaskaram john ela unnaru తెలుగు"}),
    ]

    def one(i: int) -> tuple[bool, float]:
        m, p, body = endpoints[i % len(endpoints)]
        code, _, ms = http_json(m, p, body)
        return code == 200, ms

    t0 = time.perf_counter()
    latencies: list[float] = []
    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for ok, ms in ex.map(one, range(total_requests)):
            latencies.append(ms)
            if not ok:
                errors += 1
    elapsed = time.perf_counter() - t0
    return {
        "total_requests": total_requests,
        "concurrency": workers,
        "errors": errors,
        "error_rate": round(errors / total_requests, 4),
        "throughput_rps": round(total_requests / elapsed, 2),
        "duration_seconds": round(elapsed, 2),
        "latency_ms": {
            "p50": pct(latencies, 50),
            "p95": pct(latencies, 95),
            "p99": pct(latencies, 99),
        },
    }


def main() -> int:
    rag = run_multi_doc_rag()
    load = run_load_test(total_requests=100, workers=10)
    out = {"multi_doc_rag": rag, "live_load_test": load}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if load["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
