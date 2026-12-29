# BENCHMARKS.md — Evaluators & Metrics

All 9 evaluator modules live under [`evaluators/`](evaluators/):

- `ai_brain_evaluator.py` — Exact Match, Token F1, Retrieval MRR
- `agent_evaluator.py` — Tool-call accuracy, argument match, delegation accuracy
- `mode_evaluator.py` — Provider routing accuracy & privacy preservation
- `language_evaluator.py` — Pure-Python character n-gram `chrF` score
- `voice_evaluator.py` — Exact Levenshtein `WER` and `CER`
- `coding_evaluator.py` — Safe `ast.parse` syntax verification (no untrusted code execution)
- `research_evaluator.py` — Citation presence, HTTPS ratio, allowlist ratio
- `memory_evaluator.py` — Secret-rejection & consent-enforcement rates
- `security_evaluator.py` — `TP/FP/TN/FN`, accuracy, precision, recall, F1
