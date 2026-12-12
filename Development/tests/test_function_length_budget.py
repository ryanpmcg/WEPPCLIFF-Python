"""AST budget test enforcing <= 50 physical lines per function across Source/."""

from __future__ import annotations

import ast
from pathlib import Path

MAX_FUNCTION_LINES = 50
SOURCE_ROOT = Path(__file__).resolve().parents[2] / "Source"


def test_all_source_functions_within_50_line_budget() -> None:
    """Every function/method in Source/ must be <= 50 physical lines."""
    violations: list[str] = []
    for py_file in sorted(SOURCE_ROOT.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                if span > MAX_FUNCTION_LINES:
                    rel = py_file.relative_to(SOURCE_ROOT)
                    violations.append(f"{rel}:{node.lineno} {node.name} ({span} lines)")
    assert violations == [], (
        f"Functions exceeding {MAX_FUNCTION_LINES}-line budget:\n"
        + "\n".join(violations)
    )
