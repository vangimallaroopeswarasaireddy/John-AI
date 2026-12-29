# DATASETS.md — JOHN AI Dataset Registry

Managed by [download_datasets.py](../download_datasets.py). Never downloads multi-GB corpora or gated datasets without explicit consent and `HF_TOKEN`.

| Key | Official Repository | Purpose | Access |
|---|---|---|---|
| `bfcl` | `gorilla-llm/Berkeley-Function-Calling-Leaderboard` | Tool & function calling | Public |
| `gaia` | `gaia-benchmark/GAIA` | Multi-step reasoning & research | Gated (`HF_TOKEN`) |
| `swe_bench` | `SWE-bench/SWE-bench_Verified` | Real coding bug-fix issues | Public (Docker eval harness separate) |
| `samanantar` | `ai4bharat/samanantar` (`te`) | English–Telugu parallel corpus | Public (CC BY-NC 4.0) |
| `flores` | `facebook/flores` / `openlanguagedata/flores_plus` | Gold multilingual translation | Gated (`HF_TOKEN`) |
| `kathbath` | `AI4Bharat/IndicWav2Vec` | Telugu audio ASR | Multi-GB audio (manual approval) |
| `indicvoices` | `ai4bharat/IndicVoices` | Multilingual Telugu audio ASR | Gated + multi-GB audio |
| `prompt_injections` | `deepset/prompt-injections` | Prompt-injection security eval | Public |
| `opus_en_te` | `Helsinki-NLP/opus-100` (`en-te`) | Telugu–English parallel eval | Public |
| `squad` | `rajpurkar/squad` | English QA / RAG retrieval | Public |
