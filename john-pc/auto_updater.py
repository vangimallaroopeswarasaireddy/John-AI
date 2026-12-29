"""Phase 4 scheduled background updater for JOHN PC Assistant (Dell G15 5530 Edition).

Updates local Ollama models (digest diff), runs web_learner.run_learning_cycle() with
pythonw-safe log capture, audits outdated pip packages read-only (never installs unattended),
persists update_status.json, and fires non-blocking Windows 11 toast notifications via win11toast.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
STATUS_FILE = BASE_DIR / "update_status.json"
LOG_FILE = BASE_DIR / "update.log"

SKIP_MODELS: set[str] = set()
MIN_FREE_GB = 10.0
ENABLE_WEB_LEARNER = True
SILENT_NOTIFICATIONS = False
AUTO_START_OLLAMA = True
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
INTERNET_CHECK_URL = "https://ollama.com"

try:
    from win11toast import notify as _toast_notify  # type: ignore[import-not-found]
except ImportError:
    _toast_notify = None

WEB_LEARNER_IMPORT_ERROR: str | None = None
try:
    import web_learner
except Exception as _wl_exc:  # pragma: no cover - defensive import guard
    web_learner = None  # type: ignore[assignment]
    WEB_LEARNER_IMPORT_ERROR = str(_wl_exc)


def _safe_print(text: str) -> None:
    """Print only when sys.stdout exists (pythonw.exe sets sys.stdout to None)."""
    if sys.stdout is not None:
        try:
            print(text, flush=True)
        except Exception:
            pass


def _log(message: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{stamp}] {message}"
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    _safe_print(line)


def _truncate(text: str, max_len: int = 70) -> str:
    clean = " ".join(str(text).split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 3].rstrip() + "..."


def _summarize_list(items: list[str], max_show: int = 3) -> str:
    if len(items) <= max_show:
        return ", ".join(items)
    shown = ", ".join(items[:max_show])
    return f"{shown} (+{len(items) - max_show} more)"


def has_internet(url: str = INTERNET_CHECK_URL, timeout: float = 5.0) -> bool:
    """Return True if a HEAD request to url succeeds within timeout seconds."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "JohnAutoUpdater/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        # Any HTTP status code proves network connectivity reached the server
        return True
    except Exception:
        return False


def get_free_disk_gb(drive: str = "C:\\") -> float:
    usage = shutil.disk_usage(drive)
    return round(usage.free / (1024**3), 2)


def _ollama_is_reachable(timeout: float = 2.0) -> bool:
    """Return True if local Ollama HTTP API responds on 127.0.0.1:11434 (bypassing proxies)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(OLLAMA_TAGS_URL, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 400
    except Exception:
        return False


def _find_ollama_exe() -> Path | None:
    on_path = shutil.which("ollama")
    if on_path:
        return Path(on_path)
    local_app_data = os.getenv("LOCALAPPDATA", "")
    if local_app_data:
        candidate = Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.exists():
            return candidate
    return None


def _ensure_ollama_running(wait_seconds: float = 25.0) -> subprocess.Popen[bytes] | None:
    """Start Ollama silently only if it is not already running. Returns spawned Popen or None."""
    if not AUTO_START_OLLAMA or _ollama_is_reachable():
        return None
    ollama_exe = _find_ollama_exe()
    if ollama_exe is None:
        _log("Ollama executable not found; cannot auto-start daemon.")
        return None

    env = os.environ.copy()
    env.setdefault("OLLAMA_FLASH_ATTENTION", "1")
    env.setdefault("OLLAMA_KV_CACHE_TYPE", "q8_0")
    env.setdefault("OLLAMA_CONTEXT_LENGTH", "16384")
    env.setdefault("OLLAMA_NUM_PARALLEL", "1")
    env.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        _log(f"Ollama not running; auto-starting silently from {ollama_exe}...")
        proc = subprocess.Popen(
            [str(ollama_exe), "serve"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except Exception as exc:
        _log(f"Failed to auto-start Ollama: {exc}")
        return None

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            _log(f"Auto-started Ollama exited early with code {proc.returncode}.")
            return None
        if _ollama_is_reachable(timeout=1.5):
            _log("Auto-started Ollama daemon is ready.")
            return proc
        time.sleep(0.5)

    _log(f"Auto-started Ollama did not respond within {int(wait_seconds)}s; stopping it.")
    _stop_spawned_ollama(proc)
    return None


def _stop_spawned_ollama(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
        _log("Stopped temporary auto-started Ollama daemon.")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _extract_model_map(list_response: Any) -> dict[str, str]:
    """Read {model_tag: digest} from ollama.list() SDK response objects or dicts."""
    models = getattr(list_response, "models", None)
    if models is None and isinstance(list_response, dict):
        models = list_response.get("models", [])
    result: dict[str, str] = {}
    for item in models or []:
        tag = getattr(item, "model", None) or (item.get("model") if isinstance(item, dict) else None)
        digest = getattr(item, "digest", None) or (item.get("digest") if isinstance(item, dict) else None)
        if tag:
            result[str(tag)] = str(digest or "")
    return result


def _is_daemon_unreachable(exc: Exception) -> bool:
    lower = str(exc).lower()
    return any(tok in lower for tok in ("connection", "refused", "unreachable", "failed to connect"))


def _check_and_update_models() -> tuple[dict[str, Any], bool, dict[str, str]]:
    """Snapshot digests, pull non-skipped local Ollama models, classify outcomes.

    Returns (models_report, ollama_reachable, final_model_map).
    """
    report: dict[str, Any] = {
        "updated": [],
        "up_to_date": [],
        "skipped": [],
        "failed": [],
    }
    try:
        import ollama  # type: ignore[import-not-found]
    except ImportError as exc:
        report["failed"].append({"model": "ollama-sdk", "error": f"ollama package missing: {exc}"})
        return report, False, {}

    try:
        before = _extract_model_map(ollama.list())
    except Exception as exc:
        _log(f"Ollama daemon unreachable: {exc}")
        report["failed"].append({"model": "ollama-daemon", "error": _truncate(str(exc), 120)})
        return report, False, {}

    current = dict(before)
    for tag, old_digest in sorted(before.items()):
        if tag in SKIP_MODELS or ":cloud" in tag.lower():
            report["skipped"].append(tag)
            _log(f"Skipped model: {tag}")
            continue
        _log(f"Checking Ollama model: {tag}")
        try:
            ollama.pull(tag)
            after_map = _extract_model_map(ollama.list())
            current = after_map
            new_digest = after_map.get(tag, "")
            if old_digest and new_digest and old_digest != new_digest:
                report["updated"].append(tag)
                _log(f"Updated model: {tag}")
            else:
                report["up_to_date"].append(tag)
                _log(f"Model up to date: {tag}")
        except Exception as exc:
            err_msg = _truncate(str(exc), 120)
            report["failed"].append({"model": tag, "error": err_msg})
            _log(f"Failed model pull ({tag}): {err_msg}")
            if _is_daemon_unreachable(exc):
                _log("Ollama daemon stopped responding; aborting remaining model pulls.")
                return report, False, current

    return report, True, current


def _has_embed_model(model_map: dict[str, str]) -> bool:
    base = EMBED_MODEL.split(":", 1)[0].lower()
    for tag in model_map:
        if tag.lower() in {EMBED_MODEL.lower(), f"{base}:latest", base}:
            return True
    return False


def _run_web_learning(
    *,
    include_web: bool,
    ollama_reachable: bool,
    model_map: dict[str, str],
) -> tuple[dict[str, Any], bool, bool]:
    """Run web_learner.run_learning_cycle() capturing stdout to update.log.

    Returns (web_report, has_hard_error, has_warning).
    """
    if not include_web or not ENABLE_WEB_LEARNER:
        return {"status": "skipped", "reason": "disabled_or_flag"}, False, False

    if web_learner is None:
        err = WEB_LEARNER_IMPORT_ERROR or "web_learner import failed"
        _log(f"Web learner import error: {err}")
        return {"status": "error", "error": err}, True, False

    if not ollama_reachable:
        _log("Skipped web learning: Ollama daemon unreachable.")
        return {"status": "skipped", "reason": "ollama_unreachable"}, False, True

    if not _has_embed_model(model_map):
        msg = f"Embedding model '{EMBED_MODEL}' is not installed in Ollama."
        _log(f"Web learner error: {msg}")
        return {"status": "error", "error": msg}, True, False

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            summary = web_learner.run_learning_cycle()
    except Exception as exc:
        err = _truncate(str(exc), 180)
        _log(f"[web_learner] Runtime error: {err}")
        return {"status": "error", "error": err}, True, False
    finally:
        for line in buf.getvalue().splitlines():
            _log(f"[web_learner] {line}")

    added = int(summary.get("added", 0))
    updated = int(summary.get("updated", 0))
    unchanged = int(summary.get("unchanged", 0))
    failed = int(summary.get("skipped_or_failed", 0))
    succeeded_total = added + updated + unchanged

    auto_approved = bool(getattr(web_learner, "AUTO_APPROVE_TRUSTED", False))
    report = {
        "status": "ok",
        "added": added,
        "updated": updated,
        "unchanged": unchanged,
        "skipped_or_failed": failed,
        "auto_approve_trusted": auto_approved,
    }
    if failed > 0 and succeeded_total == 0:
        report["status"] = "error"
        return report, True, False
    if failed > 0:
        report["status"] = "warning"
        return report, False, True
    return report, False, False


def _resolve_pip_python() -> str:
    """Prefer python.exe over pythonw.exe for clean subprocess stdout pipes."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        console_exe = exe.with_name("python.exe")
        if console_exe.exists():
            return str(console_exe)
    return str(exe)


def audit_outdated_pip_packages(timeout: int = 120) -> list[dict[str, str]]:
    """Read-only pip outdated check. NEVER installs or upgrades packages unattended."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [
                _resolve_pip_python(),
                "-m",
                "pip",
                "list",
                "--outdated",
                "--format=json",
                "--disable-pip-version-check",
                "--no-input",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=creationflags,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
        outdated = [
            {
                "name": str(item.get("name", "")),
                "version": str(item.get("version", "")),
                "latest_version": str(item.get("latest_version", "")),
            }
            for item in data
            if isinstance(item, dict)
        ]
        if outdated:
            _log(
                f"Outdated pip packages ({len(outdated)}, manual review only): "
                + _summarize_list([p["name"] for p in outdated], max_show=5)
            )
        return outdated
    except Exception as exc:
        _log(f"Pip outdated audit skipped: {exc}")
        return []


def build_toast_payload(report: dict[str, Any]) -> tuple[str, str, str] | None:
    """Return (title, body, duration) for a report, or None if the run should stay silent."""
    models = report.get("models") or {}
    web = report.get("web_learning") or {}

    updated_models: list[str] = list(models.get("updated") or [])
    failed_models: list[dict[str, Any]] = list(models.get("failed") or [])
    learned_count = int(web.get("added", 0)) + int(web.get("updated", 0))
    web_error = web.get("status") == "error"
    auto_approved = bool(web.get("auto_approve_trusted", False))

    has_updates = bool(updated_models) or learned_count > 0
    has_errors = bool(failed_models) or web_error

    if not has_updates and not has_errors:
        return None

    parts: list[str] = []
    if updated_models:
        parts.append(f"Updated models: {_summarize_list(updated_models)}")
    if learned_count > 0:
        review_tag = "(approved)" if auto_approved else "(pending review)"
        parts.append(f"Learned {learned_count} article(s) {review_tag}")
    if failed_models:
        first_err = failed_models[0]
        err_detail = f"{first_err.get('model', 'model')}: {_truncate(str(first_err.get('error', 'error')), 70)}"
        parts.append(
            f"Model errors ({len(failed_models)}): {err_detail}"
        )
    if web_error:
        parts.append(f"Web learning error: {_truncate(str(web.get('error', 'all items failed')), 70)}")

    body = " | ".join(parts)

    if has_updates and has_errors:
        return "JOHN Updater: Partial Success", body, "long"
    if has_errors:
        if failed_models and web_error:
            return "JOHN Updater: Models & Web Failed", body, "long"
        if failed_models:
            return f"JOHN Updater: {len(failed_models)} Model(s) Failed", body, "long"
        return "JOHN Updater: Web Learning Failed", body, "long"

    # Updates only
    if updated_models and learned_count > 0:
        return f"JOHN: {len(updated_models)} Model(s), {learned_count} Article(s)", body, "short"
    if updated_models:
        return f"JOHN Updater: {len(updated_models)} Model(s) Updated", body, "short"
    return f"JOHN Updater: {learned_count} Article(s) Learned", body, "short"


def notify_from_report(report: dict[str, Any]) -> bool:
    """Fire a non-blocking Windows 11 toast notification on updates or hard errors only."""
    if SILENT_NOTIFICATIONS:
        return False
    payload = build_toast_payload(report)
    if payload is None:
        return False
    if _toast_notify is None:
        _log("win11toast is not installed; skipping toast notification.")
        return False

    title, body, duration = payload
    log_uri = LOG_FILE.as_uri()
    try:
        _toast_notify(
            title,
            body,
            duration=duration,
            button={"activationType": "protocol", "arguments": log_uri, "content": "Open log"},
        )
        return True
    except Exception as exc:
        _log(f"Toast notification failed: {exc}")
        return False


def _write_status(report: dict[str, Any]) -> None:
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


def run_full_update(include_web: bool = True) -> dict[str, Any]:
    """Run full scheduled update cycle (signature kept backward-compatible)."""
    now_utc = datetime.now(timezone.utc).isoformat()
    free_gb = get_free_disk_gb("C:\\")
    _log(f"=== JohnAutoUpdater started (include_web={include_web}, free_c_gb={free_gb}) ===")

    if not has_internet():
        report: dict[str, Any] = {
            "last_run_utc": now_utc,
            "status": "skipped_offline",
            "free_disk_gb": free_gb,
            "models": {"updated": [], "up_to_date": [], "skipped": [], "failed": []},
            "web_learning": {"status": "skipped", "reason": "offline"},
            "outdated_python_packages": [],
            "notes": "No internet connectivity detected; skipped cleanly.",
        }
        _write_status(report)
        _log("Skipped offline.")
        return report

    if free_gb < MIN_FREE_GB:
        report = {
            "last_run_utc": now_utc,
            "status": "skipped_low_disk",
            "free_disk_gb": free_gb,
            "models": {"updated": [], "up_to_date": [], "skipped": [], "failed": []},
            "web_learning": {"status": "skipped", "reason": "low_disk"},
            "outdated_python_packages": [],
            "notes": f"Free disk {free_gb} GB is below MIN_FREE_GB={MIN_FREE_GB}.",
        }
        _write_status(report)
        _log(f"Skipped low disk ({free_gb} GB < {MIN_FREE_GB} GB).")
        return report

    spawned_ollama = _ensure_ollama_running()
    try:
        models_report, ollama_ok, model_map = _check_and_update_models()
        web_report, web_hard_err, web_warn = _run_web_learning(
            include_web=include_web,
            ollama_reachable=ollama_ok,
            model_map=model_map,
        )
    finally:
        _stop_spawned_ollama(spawned_ollama)
    outdated_pkgs = audit_outdated_pip_packages()

    has_model_err = bool(models_report.get("failed"))
    if has_model_err or web_hard_err:
        status = "completed_with_errors"
    elif web_warn:
        status = "completed_with_warnings"
    else:
        status = "ok"

    report = {
        "last_run_utc": now_utc,
        "status": status,
        "free_disk_gb": free_gb,
        "models": models_report,
        "web_learning": web_report,
        "outdated_python_packages": outdated_pkgs,
        "notes": "Outdated Python packages are logged for manual review only (never upgraded unattended).",
    }
    _write_status(report)
    _log(f"=== JohnAutoUpdater finished with status={status} ===")
    notify_from_report(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 4 automated updater & toast notifier.")
    parser.add_argument("--skip-web", action="store_true", help="Skip web_learner cycle.")
    parser.add_argument("--test-toast", action="store_true", help="Send a combined test toast and exit.")
    args = parser.parse_args()

    if args.test_toast:
        _log("Sending combined test toast notification.")
        sample_report = {
            "status": "ok",
            "models": {"updated": ["qwen3.5:4b"], "failed": []},
            "web_learning": {"status": "ok", "added": 2, "updated": 0, "auto_approve_trusted": False},
        }
        sent = notify_from_report(sample_report)
        _safe_print(f"Test toast dispatched: {sent}")
        return 0

    report = run_full_update(include_web=not args.skip_web)
    return 1 if report.get("status") == "completed_with_errors" else 0


if __name__ == "__main__":
    raise SystemExit(main())
