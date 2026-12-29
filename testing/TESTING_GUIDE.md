# TESTING_GUIDE.md — Reproducing All JOHN AI Tests

```powershell
# Dataset manager
python testing\download_datasets.py --list
python testing\download_datasets.py --all --sample 100
python testing\download_datasets.py --verify
python testing\download_datasets.py --report

# 100,000-case traceable evaluation catalog & dashboard
python testing\runners\build_manifest.py
python testing\runners\generate_100k_catalog.py
python testing\runners\run_platform.py

# Unit & integration suites
python -m pytest backend\tests -v
python -m pytest john-desktop-ai\tests -v
python -m pytest john-ai-brain\backend\tests -v

# Live E2E & multi-doc RAG load tests (with servers running)
python scripts\live_e2e_test.py
python testing\runners\live_rag_and_load_bench.py
```
