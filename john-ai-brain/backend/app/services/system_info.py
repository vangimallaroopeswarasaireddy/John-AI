"""Honest hardware & runtime telemetry probe for john AI Brain."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Any


def detect_gpu() -> dict[str, Any]:
    if shutil.which("nvidia-smi") is None:
        return {"available": False, "note": "nvidia-smi not found on PATH."}
    try:
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return {"available": False, "note": "nvidia-smi returned no GPU info."}
        name, total, free = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")[:3]]
        return {
            "available": True,
            "name": name,
            "vram_total_mb": int(total),
            "vram_free_mb": int(free),
        }
    except Exception as exc:
        return {"available": False, "note": f"GPU detection error: {exc}"}


def collect_system_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count() or 1,
        "gpu": detect_gpu(),
        "ollama_cli_found": shutil.which("ollama") is not None,
    }
    try:
        usage = shutil.disk_usage("C:\\")
        info["disk_c_free_gb"] = round(usage.free / (1024**3), 2)
        info["disk_c_total_gb"] = round(usage.total / (1024**3), 2)
    except Exception:
        info["disk_c_note"] = "Disk telemetry unavailable in current environment."
    return info
