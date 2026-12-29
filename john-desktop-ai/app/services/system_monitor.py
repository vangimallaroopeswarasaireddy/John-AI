"""Real hardware and GPU telemetry (never fabricates metrics)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Any


def get_gpu_telemetry() -> dict[str, Any]:
    """Query NVIDIA GPU VRAM/utilization using nvidia-smi when available."""
    if shutil.which("nvidia-smi") is None:
        return {"available": False, "note": "nvidia-smi not found on PATH."}
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if completed.returncode != 0 or not completed.stdout.strip():
            return {"available": False, "note": "nvidia-smi returned no GPU data."}
        line = completed.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            return {"available": False, "note": "Unexpected nvidia-smi output format."}
        return {
            "available": True,
            "name": parts[0],
            "vram_total_mb": int(parts[1]),
            "vram_used_mb": int(parts[2]),
            "vram_free_mb": int(parts[3]),
            "gpu_utilization_percent": int(parts[4]),
        }
    except Exception as exc:
        return {"available": False, "note": f"GPU query unavailable: {exc}"}


def get_system_snapshot() -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "hostname": platform.node(),
        "cpu_count": os.cpu_count() or 1,
        "gpu": get_gpu_telemetry(),
    }
    try:
        import psutil  # type: ignore[import-untyped]

        vm = psutil.virtual_memory()
        snapshot["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        snapshot["ram_total_gb"] = round(vm.total / (1024**3), 2)
        snapshot["ram_available_gb"] = round(vm.available / (1024**3), 2)
        snapshot["ram_percent"] = vm.percent
    except ImportError:
        snapshot["ram_note"] = "Install psutil for detailed RAM/CPU percentages."
    return snapshot
