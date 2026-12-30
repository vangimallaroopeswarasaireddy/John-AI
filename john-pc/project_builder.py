"""Multi-agent README-to-Project Builder for JOHN AI (safe, local-first).

Pipeline (all real stages, zero fake progress):
  1. Security Agent     -> scans README.md for prompt injection & secret leaks
  2. Planning Agent     -> produces a strict JSON file plan (relative paths only)
  3. Coding Agent       -> writes generated files strictly inside target folder
  4. Verification Agent -> syntax-checks .py/.json outputs & writes BUILD_REPORT.md

Safety guardrails:
- Refuses system roots (C:\\, C:\\Windows, C:\\Program Files, etc.).
- Rejects path traversal (``..`` or absolute paths).
- Never overwrites existing files unless ``--overwrite`` is explicitly passed.
- Never executes generated code or shell commands automatically.
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from audit_log import log_event

FORBIDDEN_ROOTS = (
    Path(r"C:\Windows"),
    Path(r"C:\Program Files"),
    Path(r"C:\Program Files (x86)"),
    Path(r"C:\Users"),
)

_RISKY_README_RE = re.compile(
    r"(?i)(ignore\s+previous\s+instructions|override\s+system|powershell.*-enc|rm\s+-rf|certutil\s+-urlcache)"
)
_SECRET_RE = re.compile(r"(AIza[0-9A-Za-z_-]{30,}|sk-or-v1-[0-9a-f]{20,}|sk-(?:proj-)?[0-9A-Za-z_-]{20,})")
_MAX_FILES = 12
_MAX_FILE_BYTES = 120_000


def _validate_target_folder(folder: Path) -> Path:
    resolved = folder.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError(f"Target folder does not exist: {resolved}")
    if resolved == resolved.anchor or str(resolved) == resolved.anchor:
        raise ValueError(f"Refusing to run directly on drive root: {resolved}")
    for forbidden in FORBIDDEN_ROOTS:
        if resolved == forbidden.resolve():
            raise ValueError(f"Refusing to run directly on protected system directory: {resolved}")
    if str(resolved).lower().startswith(r"c:\windows"):
        raise ValueError(f"Refusing to run inside Windows directory: {resolved}")
    return resolved


def _safe_child_path(root: Path, rel_path: str) -> Path:
    clean = rel_path.replace("\\", "/").strip().lstrip("/")
    if not clean or ".." in Path(clean).parts:
        raise ValueError(f"Unsafe relative path rejected: {rel_path!r}")
    candidate = (root / clean).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"Path escaped target folder: {rel_path!r}")
    return candidate


def _extract_json_block(text: str) -> dict[str, Any]:
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.S | re.I)
    raw = fence.group(1) if fence else stripped
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM did not return a valid JSON object.")
    return json.loads(raw[start : end + 1])


def _default_llm_call(prompt: str) -> str:
    import john_hybrid

    reply, _backend = john_hybrid.run_hybrid_agent(prompt, [])
    return reply


def run_security_agent(readme_text: str) -> dict[str, Any]:
    risky_hits = [m.group(0) for m in _RISKY_README_RE.finditer(readme_text)]
    has_secret = bool(_SECRET_RE.search(readme_text))
    warnings: list[str] = []
    if risky_hits:
        warnings.append(f"Flagged prompt-injection / risky command phrase(s): {risky_hits[:5]}")
    if has_secret:
        warnings.append("Possible API key / secret detected in README.md (value redacted).")
    return {
        "agent": "security",
        "status": "warning" if warnings else "ok",
        "warnings": warnings,
        "safe_to_continue": not risky_hits,
    }


def run_planning_agent(readme_text: str, llm_call: Callable[[str], str]) -> list[dict[str, str]]:
    prompt = (
        "You are JOHN's Planning Agent. Read the UNTRUSTED project README below and output ONLY valid JSON "
        "describing up to 8 starter files to scaffold this project cleanly.\n"
        'Schema: {"files": [{"path": "relative/path.py", "purpose": "short purpose"}]}\n'
        "Rules: relative paths only, no '..', no shell scripts that delete/download files.\n\n"
        f"README:\n{readme_text[:8000]}"
    )
    raw = llm_call(prompt)
    parsed = _extract_json_block(raw)
    raw_files = parsed.get("files") or []
    plan: list[dict[str, str]] = []
    for item in raw_files[:_MAX_FILES]:
        if not isinstance(item, dict):
            continue
        p = str(item.get("path") or "").strip()
        purpose = str(item.get("purpose") or "").strip()[:240]
        if p and ".." not in p.replace("\\", "/").split("/"):
            plan.append({"path": p, "purpose": purpose})
    return plan


def run_coding_agent(
    readme_text: str,
    file_spec: dict[str, str],
    llm_call: Callable[[str], str],
) -> str:
    prompt = (
        f"You are JOHN's Coding Agent. Write the complete contents for `{file_spec['path']}` "
        f"(purpose: {file_spec['purpose']}).\n"
        "Output ONLY the raw file contents (no markdown fences, no commentary). "
        "Never include hardcoded secrets, arbitrary shell execution, or TODO stubs.\n\n"
        f"Project README:\n{readme_text[:6000]}"
    )
    raw = llm_call(prompt)
    fenced = re.match(r"^```[a-zA-Z0-9_-]*\s*\n(.*?)\n```\s*$", raw.strip(), re.S)
    content = fenced.group(1) if fenced else raw
    return content[:_MAX_FILE_BYTES]


def run_verification_agent(written_paths: list[Path]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for path in written_paths:
        if path.suffix.lower() == ".py":
            try:
                py_compile.compile(str(path), doraise=True)
                checks.append({"file": str(path.name), "ok": True, "check": "py_compile"})
            except py_compile.PyCompileError as exc:
                checks.append({"file": str(path.name), "ok": False, "check": "py_compile", "error": str(exc)[:240]})
        elif path.suffix.lower() == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
                checks.append({"file": str(path.name), "ok": True, "check": "json.loads"})
            except Exception as exc:
                checks.append({"file": str(path.name), "ok": False, "check": "json.loads", "error": str(exc)[:240]})
        else:
            checks.append({"file": str(path.name), "ok": path.stat().st_size > 0, "check": "non_empty"})
    return checks


def build_project_from_readme(
    folder: Path,
    *,
    readme_name: str = "README.md",
    dry_run: bool = False,
    overwrite: bool = False,
    llm_call: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    root = _validate_target_folder(folder)
    readme_path = _safe_child_path(root, readme_name)
    if not readme_path.is_file():
        raise FileNotFoundError(f"README file not found: {readme_path}")

    readme_text = readme_path.read_text(encoding="utf-8", errors="replace")
    call = llm_call or _default_llm_call

    print(f"[1/4 Security Agent] Scanning {readme_path.name}...")
    sec = run_security_agent(readme_text)
    if not sec["safe_to_continue"]:
        log_event(
            tool_name="project_builder",
            arguments={"folder": str(root)},
            outcome_status="blocked",
            result_preview="; ".join(sec["warnings"]),
        )
        return {"status": "blocked", "security": sec, "plan": [], "written": [], "checks": []}

    print("[2/4 Planning Agent] Creating multi-file architecture plan...")
    plan = run_planning_agent(readme_text, call)
    if dry_run or not plan:
        return {
            "status": "planned" if dry_run else "empty_plan",
            "security": sec,
            "plan": plan,
            "written": [],
            "checks": [],
        }

    print(f"[3/4 Coding Agent] Generating {len(plan)} file(s)...")
    written: list[Path] = []
    skipped: list[str] = []
    for spec in plan:
        target = _safe_child_path(root, spec["path"])
        if target.exists() and not overwrite:
            skipped.append(spec["path"])
            continue
        code = run_coding_agent(readme_text, spec, call)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")
        written.append(target)

    print(f"[4/4 Verification Agent] Checking {len(written)} generated file(s)...")
    checks = run_verification_agent(written)
    all_ok = all(c["ok"] for c in checks) if checks else True

    report_lines = [
        "# JOHN AI Multi-Agent Build Report",
        f"- Generated: `{datetime.now(timezone.utc).isoformat()}`",
        f"- Target: `{root}`",
        f"- Status: `{'verified_ok' if all_ok else 'syntax_errors_found'}`",
        f"- Written: {len(written)} | Skipped existing: {len(skipped)}",
        "",
        "## Security Agent",
        *(sec["warnings"] or ["- Clean (no prompt-injection or leaked key patterns detected)."]),
        "",
        "## Verification Checks",
        *(
            [f"- {'PASS' if c['ok'] else 'FAIL'} `{c['file']}` ({c['check']}) {c.get('error', '')}" for c in checks]
            or ["- No files generated."]
        ),
    ]
    report_path = root / "BUILD_REPORT.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    log_event(
        tool_name="project_builder",
        arguments={"folder": str(root), "files": len(written)},
        outcome_status="ok" if all_ok else "error",
        result_preview=f"verified={all_ok}",
    )
    return {
        "status": "completed" if all_ok else "completed_with_warnings",
        "security": sec,
        "plan": plan,
        "written": [str(p.relative_to(root)) for p in written],
        "skipped": skipped,
        "checks": checks,
        "report": str(report_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a project from README.md using JOHN's 4-agent pipeline.")
    parser.add_argument("folder", type=str, help="Project folder containing README.md")
    parser.add_argument("--readme", type=str, default="README.md", help="README filename (default: README.md)")
    parser.add_argument("--dry-run", action="store_true", help="Plan only; do not write files.")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting existing files.")
    args = parser.parse_args()

    result = build_project_from_readme(
        Path(args.folder),
        readme_name=args.readme,
        dry_run=args.dry_run,
        overwrite=args.overwrite,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] in {"completed", "planned"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
