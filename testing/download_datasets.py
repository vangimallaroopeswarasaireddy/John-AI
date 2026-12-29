"""Real-world dataset discovery, gated-access-respecting downloader, validator, and reporter.

Supports:
    python testing/download_datasets.py --list
    python testing/download_datasets.py --dataset bfcl --sample 100
    python testing/download_datasets.py --dataset gaia --sample 100
    python testing/download_datasets.py --dataset swe_bench --sample 100
    python testing/download_datasets.py --dataset samanantar --language te --sample 100
    python testing/download_datasets.py --dataset flores --sample 100
    python testing/download_datasets.py --dataset indicvoices --language te --sample 100
    python testing/download_datasets.py --all --sample 100
    python testing/download_datasets.py --verify
    python testing/download_datasets.py --status
    python testing/download_datasets.py --report

Never bypasses gated access, licensing terms, or authentication.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATASETS_DIR = ROOT / "datasets"
REPORTS_DIR = DATASETS_DIR / "reports"
MANIFESTS_DIR = DATASETS_DIR / "manifests"

MIN_FREE_GB = 2.0

REGISTRY: dict[str, dict[str, Any]] = {
    "bfcl": {
        "name": "Berkeley Function Calling Leaderboard (BFCL)",
        "hf_id": "gorilla-llm/Berkeley-Function-Calling-Leaderboard",
        "source_url": "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard",
        "direct_url": "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/resolve/main/BFCL_v3_exec_simple.json",
        "folder": "BFCL",
        "config": "BFCL_v3_exec_simple",
        "split": "exec_simple",
        "license": "Apache-2.0",
        "gated": False,
        "streaming_api": "direct_jsonl",
        "approx_size": "Compact JSONL (<1 MB)",
    },
    "gaia": {
        "name": "GAIA General AI Assistants Benchmark",
        "hf_id": "gaia-benchmark/GAIA",
        "source_url": "https://huggingface.co/datasets/gaia-benchmark/GAIA",
        "folder": "GAIA",
        "config": "2023_all",
        "split": "validation",
        "license": "Gated research terms (HF agreement required)",
        "gated": True,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Hundreds of MB (includes attachments)",
    },
    "swe_bench": {
        "name": "SWE-bench Verified",
        "hf_id": "SWE-bench/SWE-bench_Verified",
        "source_url": "https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified",
        "folder": "SWE-bench",
        "config": "default",
        "split": "test",
        "license": "MIT",
        "gated": False,
        "streaming_api": "hf_datasets_server",
        "approx_size": "500 test rows (text JSON); Docker harness separate",
    },
    "samanantar": {
        "name": "AI4Bharat Samanantar (English-Telugu)",
        "hf_id": "ai4bharat/samanantar",
        "source_url": "https://huggingface.co/datasets/ai4bharat/samanantar",
        "folder": "Samanantar",
        "config": "te",
        "split": "train",
        "license": "CC BY-NC 4.0 (verify commercial restrictions)",
        "gated": False,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Full corpus multi-GB; starter sample only",
    },
    "flores": {
        "name": "FLORES-200 / FLORES+ Multilingual Eval",
        "hf_id": "facebook/flores",
        "source_url": "https://huggingface.co/datasets/facebook/flores",
        "folder": "FLORES-200",
        "config": "eng_Latn-tel_Telu",
        "split": "devtest",
        "license": "CC BY-SA 4.0 (migrated to gated openlanguagedata/flores_plus)",
        "gated": True,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Compact (<20 MB)",
    },
    "kathbath": {
        "name": "AI4Bharat Kathbath (Telugu Audio ASR)",
        "hf_id": "ai4bharat/Kathbath",
        "source_url": "https://github.com/AI4Bharat/IndicWav2Vec",
        "folder": "Kathbath",
        "config": "telugu",
        "split": "test",
        "license": "CC BY 4.0",
        "gated": False,
        "streaming_api": "audio_manual_review",
        "approx_size": "Multi-GB audio — requires explicit approval before audio download",
    },
    "indicvoices": {
        "name": "AI4Bharat IndicVoices (Telugu Audio ASR)",
        "hf_id": "ai4bharat/IndicVoices",
        "source_url": "https://huggingface.co/datasets/ai4bharat/IndicVoices",
        "folder": "IndicVoices",
        "config": "telugu",
        "split": "valid",
        "license": "CC BY 4.0 (gated HF agreement required)",
        "gated": True,
        "streaming_api": "audio_manual_review",
        "approx_size": "Multi-GB audio — gated + explicit approval required",
    },
    "prompt_injections": {
        "name": "deepset/prompt-injections",
        "hf_id": "deepset/prompt-injections",
        "source_url": "https://huggingface.co/datasets/deepset/prompt-injections",
        "folder": "samples",
        "config": "default",
        "split": "test",
        "license": "MIT / public HF dataset",
        "gated": False,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Tiny (<1 MB)",
    },
    "opus_en_te": {
        "name": "Helsinki-NLP/opus-100 (en-te)",
        "hf_id": "Helsinki-NLP/opus-100",
        "source_url": "https://huggingface.co/datasets/Helsinki-NLP/opus-100",
        "folder": "samples",
        "config": "en-te",
        "split": "test",
        "license": "Public OPUS parallel corpus",
        "gated": False,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Compact sample (<5 MB)",
    },
    "squad": {
        "name": "rajpurkar/squad (Validation)",
        "hf_id": "rajpurkar/squad",
        "source_url": "https://huggingface.co/datasets/rajpurkar/squad",
        "folder": "samples",
        "config": "plain_text",
        "split": "validation",
        "license": "CC BY-SA 4.0",
        "gated": False,
        "streaming_api": "hf_datasets_server",
        "approx_size": "Compact sample (<10 MB)",
    },
}


def ensure_dirs() -> None:
    for sub in ("BFCL", "GAIA", "SWE-bench", "Samanantar", "FLORES-200", "Kathbath", "IndicVoices", "manifests", "samples", "processed", "reports"):
        (DATASETS_DIR / sub).mkdir(parents=True, exist_ok=True)


def disk_free_gb() -> float:
    return round(shutil.disk_usage(str(DATASETS_DIR)).free / (1024**3), 2)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download_one(key: str, sample: int, language: str | None = None) -> dict[str, Any]:
    ensure_dirs()
    spec = REGISTRY.get(key)
    if spec is None:
        return {"dataset": key, "status": "unknown_dataset"}

    free = disk_free_gb()
    if free < MIN_FREE_GB:
        return {"dataset": key, "status": "blocked_low_disk", "free_gb": free}

    if spec["streaming_api"] == "audio_manual_review":
        return {
            "dataset": key,
            "hf_id": spec["hf_id"],
            "status": "manual_approval_required_audio",
            "reason": spec["approx_size"],
            "license": spec["license"],
        }

    hf_token = os.environ.get("HF_TOKEN", "").strip()
    if spec["gated"] and not hf_token:
        return {
            "dataset": key,
            "hf_id": spec["hf_id"],
            "status": "blocked_gated_requires_hf_token",
            "reason": f"Accept terms on {spec['source_url']} and set HF_TOKEN env var.",
            "license": spec["license"],
        }

    capped = max(1, min(sample, 100))  # HF Datasets Server single-page safe limit
    cfg = language if (key == "samanantar" and language) else spec["config"]
    headers = {"User-Agent": "john-ai-dataset-manager/1.0"}
    if hf_token:
        headers["Authorization"] = f"Bearer {hf_token}"

    try:
        if spec["streaming_api"] == "direct_jsonl":
            req = urllib.request.Request(spec["direct_url"], headers=headers)
            with urllib.request.urlopen(req, timeout=25) as resp:
                raw_lines = resp.read().decode("utf-8").splitlines()
            rows = []
            for idx, ln in enumerate(raw_lines):
                if not ln.strip():
                    continue
                rows.append({"row_idx": idx, "row": json.loads(ln)})
                if len(rows) >= capped:
                    break
        else:
            qs = urllib.parse.urlencode(
                {
                    "dataset": spec["hf_id"],
                    "config": cfg,
                    "split": spec["split"],
                    "offset": 0,
                    "length": capped,
                }
            )
            url = f"https://datasets-server.huggingface.co/rows?{qs}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=25) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            rows = payload.get("rows", [])
    except urllib.error.HTTPError as exc:
        return {
            "dataset": key,
            "hf_id": spec["hf_id"],
            "status": f"http_error_{exc.code}",
            "reason": exc.reason,
            "source_url": spec["source_url"],
        }
    except Exception as exc:
        return {
            "dataset": key,
            "hf_id": spec["hf_id"],
            "status": "download_error",
            "reason": str(exc),
        }

    out_file = DATASETS_DIR / spec["folder"] / f"{key}_sample_{len(rows)}.json"
    record = {
        "dataset_key": key,
        "hf_id": spec["hf_id"],
        "source_url": spec["source_url"],
        "config": cfg,
        "split": spec["split"],
        "license": spec["license"],
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "requested_sample": sample,
        "actual_rows": len(rows),
        "rows": rows,
    }
    out_file.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "dataset": key,
        "hf_id": spec["hf_id"],
        "status": "downloaded",
        "rows": len(rows),
        "size_bytes": out_file.stat().st_size,
        "sha256": _sha256(out_file),
        "path": str(out_file.relative_to(ROOT.parent)),
        "license": spec["license"],
    }


def verify_all() -> dict[str, Any]:
    ensure_dirs()
    checked = []
    for path in sorted(DATASETS_DIR.rglob("*_sample_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data.get("rows", [])
            serialized = [json.dumps(r.get("row", {}), sort_keys=True, ensure_ascii=False) for r in rows]
            unique_count = len(set(serialized))
            dups = len(serialized) - unique_count
            checked.append(
                {
                    "dataset": data.get("dataset_key"),
                    "hf_id": data.get("hf_id"),
                    "file": str(path.relative_to(ROOT.parent)),
                    "rows": len(rows),
                    "unique_rows": unique_count,
                    "duplicates": dups,
                    "size_bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                    "license": data.get("license"),
                    "valid": len(rows) > 0,
                }
            )
        except Exception as exc:
            checked.append({"file": str(path), "valid": False, "error": str(exc)})
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "disk_free_gb": disk_free_gb(),
        "files_verified": len(checked),
        "valid_files": sum(1 for c in checked if c.get("valid")),
        "results": checked,
    }
    (REPORTS_DIR / "dataset_validation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def write_reports(download_results: list[dict[str, Any]] | None = None) -> None:
    ensure_dirs()
    val = verify_all()
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "disk_free_gb": disk_free_gb(),
        "datasets": REGISTRY,
        "verified_local_samples": val["results"],
    }
    (MANIFESTS_DIR / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if download_results is not None:
        (REPORTS_DIR / "dataset_download_report.json").write_text(
            json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "results": download_results}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN AI Real-World Dataset Manager")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dataset", type=str)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--sample", type=int, default=100)
    parser.add_argument("--language", type=str, default=None)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()

    ensure_dirs()
    if args.list:
        print(f"Disk free: {disk_free_gb()} GB | Registered datasets: {len(REGISTRY)}\n")
        for k, s in REGISTRY.items():
            gate = "GATED" if s["gated"] else ("AUDIO" if s["streaming_api"] == "audio_manual_review" else "OPEN")
            print(f"  {k:<18} [{gate:<5}]  {s['hf_id']}  ({s['license']})")
        return 0

    dl_results: list[dict[str, Any]] = []
    if args.dataset:
        res = download_one(args.dataset.lower(), args.sample, args.language)
        dl_results.append(res)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        write_reports(dl_results)
        return 0

    if args.all:
        for k in REGISTRY:
            res = download_one(k, args.sample, args.language)
            dl_results.append(res)
            print(f"  {k:<18} -> {res['status']}" + (f" ({res.get('rows')} rows)" if res.get("rows") else ""))
        write_reports(dl_results)
        return 0

    if args.verify or args.status:
        rep = verify_all()
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    if args.report:
        write_reports()
        print(f"Wrote dataset_manifest.json and dataset_validation_report.json (free: {disk_free_gb()} GB)")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
