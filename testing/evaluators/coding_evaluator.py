"""Coding evaluator: safe AST syntax verification (never executes untrusted generated code)."""

from __future__ import annotations

import ast


def check_python_syntax(code: str) -> dict[str, str | bool]:
    try:
        ast.parse(code)
        return {"valid_syntax": True, "error": ""}
    except SyntaxError as exc:
        return {"valid_syntax": False, "error": f"Line {exc.lineno}: {exc.msg}"}
