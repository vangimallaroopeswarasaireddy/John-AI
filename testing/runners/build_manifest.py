"""Builds reproducible dataset manifests with SHA-256 checksums for downloaded files."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH_DATA = ROOT / "data" / "benchmarks"
MANIFEST_OUT = ROOT / "testing" / "datasets" / "manifests" / "datasets.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_manifest() -> dict:
    downloaded = []
    for name, hf_id, split, license_note in [
        ("prompt_injections.json", "deepset/prompt-injections", "test (100 rows)", "MIT / public HF dataset"),
        ("opus_en_te.json", "Helsinki-NLP/opus-100 (en-te)", "test (50 pairs)", "Public OPUS parallel corpus"),
        ("squad_en.json", "rajpurkar/squad", "validation (30 rows)", "CC BY-SA 4.0"),
    ]:
        fpath = BENCH_DATA / name
        if fpath.exists():
            rows = json.loads(fpath.read_text(encoding="utf-8"))
            downloaded.append(
                {
                    "id": hf_id,
                    "local_file": str(fpath.relative_to(ROOT)),
                    "split": split,
                    "row_count": len(rows),
                    "sha256": _sha256(fpath),
                    "license": license_note,
                    "status": "downloaded_verified",
                    "downloaded_at": datetime.now(timezone.utc).isoformat(),
                    "leakage_policy": "evaluation_only_never_merged_into_training",
                }
            )

    catalog = [
        {"id": "gorilla-llm/berkeley-function-calling-leaderboard", "target": "benchmarks/bfcl", "purpose": "Tool & function calling accuracy", "status": "not_downloaded_external_runner", "license": "Apache-2.0"},
        {"id": "gaia-benchmark/GAIA", "target": "benchmarks/gaia", "purpose": "General AI assistant multi-step reasoning", "status": "gated_requires_hf_agreement", "license": "Gated research terms"},
        {"id": "THUDM/AgentBench", "target": "benchmarks/agentbench", "purpose": "Multi-turn agent environment evaluation", "status": "not_downloaded_docker_required", "license": "Apache-2.0"},
        {"id": "princeton-nlp/SWE-bench_Verified", "target": "benchmarks/swe_bench", "purpose": "Repository bug-fixing evaluation", "status": "not_downloaded_docker_required", "license": "MIT"},
        {"id": "ai4bharat/samanantar", "target": "benchmarks/samanantar", "purpose": "Telugu-English parallel corpus", "status": "not_downloaded_large_corpus", "license": "CC-BY-4.0 / AI4Bharat terms"},
        {"id": "openlanguagedata/flores_plus", "target": "benchmarks/flores", "purpose": "FLORES-200 / FLORES+ gold translation eval", "status": "gated_requires_hf_agreement", "license": "CC-BY-SA-4.0 (gated)"},
        {"id": "ai4bharat/IndicVoices", "target": "benchmarks/indicvoices", "purpose": "Telugu speech recognition (audio)", "status": "gated_audio_requires_stt_pipeline", "license": "CC-BY-4.0 (gated)"},
        {"id": "ai4bharat/Kathbath", "target": "benchmarks/kathbath", "purpose": "Indic ASR benchmark (audio)", "status": "not_downloaded_audio_requires_stt_pipeline", "license": "CC-BY-4.0"},
    ]

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "privacy_policy": "No private user conversations or personal documents are ever uploaded into public datasets.",
        "downloaded_datasets": downloaded,
        "planned_benchmark_registry": catalog,
    }
    MANIFEST_OUT.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    m = build_manifest()
    print(f"Wrote manifest: {len(m['downloaded_datasets'])} downloaded, {len(m['planned_benchmark_registry'])} registry entries -> {MANIFEST_OUT}")
