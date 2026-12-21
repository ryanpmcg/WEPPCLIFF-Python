"""WEPPCLIFF Python source package — public API exports."""

from __future__ import annotations

from typing import Any

from .config import WeppcliffConfig
from .data_model import WeppcliffData

__version__ = "2.1.1"

__all__ = [
    "__version__",
    "WeppcliffConfig",
    "WeppcliffData",
    "parse_args",
    "main",
    "core_workflow",
    "parse_cligen_file",
    "validate_cli_file",
]


def __getattr__(name: str) -> Any:
    if name == "parse_args":
        from .args import parse_args
        return parse_args
    if name == "main":
        from .main import main
        return main
    if name == "core_workflow":
        from .workflow import core_workflow
        return core_workflow
    if name == "parse_cligen_file":
        from .cli_input import parse_cligen_file
        return parse_cligen_file
    if name == "validate_cli_file":
        from .cli_validate import validate_cli_file
        return validate_cli_file
    raise AttributeError(f"module 'Source' has no attribute {name!r}")
