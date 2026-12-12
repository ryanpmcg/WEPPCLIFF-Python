"""Path and working-directory helpers — port of WEPPCLIFF.R lines 84-114."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from Source.config import WeppcliffConfig


def find_this_file() -> Path:
    """
    Locate the WEPPCLIFF entry script path.

    Credit: Katie Barnhart @kbarnhart — R equivalent uses ``commandArgs`` /
    ``sys.frames``; Python uses ``sys.argv[0]`` with a module fallback.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()

    if sys.argv and sys.argv[0]:
        candidate = Path(sys.argv[0]).resolve()
        # Only accept an explicit Python script (e.g. weppcliff.py), not a
        # console-script launcher inside .venv/Scripts or .venv/bin.
        if (
            candidate.is_file()
            and candidate.suffix.lower() == ".py"
            and candidate.parent.is_dir()
            and candidate.parent.name.lower() not in ("scripts", "bin")
        ):
            return candidate

    # A pip console-script launcher (weppcliff.exe) runs __main__.py from a zip
    # appended to the .exe, so __main__.__file__ is "...\weppcliff.exe\__main__.py".
    # Its parent is the .exe itself, and mkdir under it fails (WinError 183).
    # On POSIX, __main__.__file__ is ".../.venv/bin/weppcliff" (no .py suffix).
    main_mod = sys.modules.get("__main__")
    main_file = getattr(main_mod, "__file__", None) if main_mod else None
    if isinstance(main_file, str) and main_file:
        candidate = Path(main_file).resolve()
        if (
            candidate.is_file()
            and candidate.suffix.lower() == ".py"
            and candidate.name != "__main__.py"
            and candidate.parent.is_dir()
            and candidate.parent.name.lower() not in ("scripts", "bin")
        ):
            return candidate

    # Console script: use the source checkout's entry script when there is one
    # (editable install), otherwise the current directory.
    entry = Path(__file__).resolve().parents[1] / "weppcliff.py"
    if entry.exists():
        return entry
    return Path.cwd() / "weppcliff.py"


def set_wds(config: WeppcliffConfig) -> None:
    """Set home and runtime directory paths on *config*."""
    config.home_dir = str(find_this_file().parent)

    config.in_dir = config.d or config.in_dir
    config.out_dir = config.o or config.out_dir
    config.ex_dir = config.e or config.ex_dir
    config.plot_dir = config.p or config.plot_dir


def create_directory(path: str | os.PathLike[str]) -> None:
    """Create *path* if it does not already exist."""
    Path(path).mkdir(parents=True, exist_ok=True)


def create_base_directory(config: WeppcliffConfig) -> None:
    """Create input, output, export, and plot directories."""
    for directory in (config.d, config.o, config.e, config.p):
        if directory:
            create_directory(directory)
