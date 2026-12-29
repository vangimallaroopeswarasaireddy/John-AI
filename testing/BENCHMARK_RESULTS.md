# BENCHMARK_RESULTS.md — Measured Live Baselines

Recorded strictly from real executed runs (no fabricated numbers):

- **Pytest Suites:** `77 / 77` passed (`john-ai`: 10, `john-desktop-ai`: 30, `john-ai-brain`: 37)
- **100,000-Case Evaluation Catalog:** `100,000` generated | `71,000` executed | `71,000` passed | `0` failed | `9,000` skipped | `20,000` blocked
- **Multi-Doc SQuAD RAG (20 distinct passages):** Top-1 `100.0%` | Top-3 `100.0%` | Top-5 `100.0%` | MRR `1.0000`
- **Live Concurrency Load Test (`100` reqs, `10` workers on `127.0.0.1:8200`):** `0` errors | `97.06 req/s` | P50 `23.38ms` | P95 `386.50ms` | P99 `630.30ms`
- **`deepset/prompt-injections` (100 real rows) → `SecurityAgent`:** Before `56.0%` (`TP=0, FN=44, TN=56, FP=0`) → After regex upgrade `62.0%` (`TP=6, FN=38, TN=56, FP=0`)
- **`Helsinki-NLP/opus-100 en-te` (100 real strings) → `LanguageAgent`:** EN `50/50 (100.0%)` | TE `49/50 (98.0%)`
- **Live E2E HTTP Suite (`8000`, `8200`, `5173`, `5175`):** `28 / 28` passed (including live Gemini EN, Telugu, Roman-Telugu)

See `testing/datasets/reports/` for generated dataset download and validation JSON reports.
