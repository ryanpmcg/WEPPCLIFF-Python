"""Main orchestration — port of WEPPCLIFF.R main() and program entry."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import time
from pathlib import Path

from Source.args import (
    assign_args_to_vars,
    assign_empty_args,
    check_args,
    early_license_agreement,
    parse_args,
)
from Source.branding import print_license_agreement, print_weppcliff_logo, prompt_license_agreement
from Source.config import WeppcliffConfig, set_config
from Source.io import load_input_directory
from Source.paths import create_base_directory, find_this_file, set_wds
from Source.utils import stop_quietly
from Source.workflow import parallel_execution, series_execution


class _TeeStream:
    """Mirror writes to primary stream and an open log file."""

    def __init__(self, primary, log_fh) -> None:
        self._primary = primary
        self._log_fh = log_fh

    def write(self, text: str) -> int:
        if self._primary is not None:
            self._primary.write(text)
        self._log_fh.write(text)
        return len(text)

    def flush(self) -> None:
        if self._primary is not None:
            self._primary.flush()
        self._log_fh.flush()


@contextlib.contextmanager
def _managed_streams(config: WeppcliffConfig):
    """Redirect stdout/stderr to --log-file and/or silence stdout when --quiet."""
    log_fh = None
    orig_out, orig_err = sys.stdout, sys.stderr
    try:
        if config.log_file:
            log_path = Path(config.log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_fh = log_path.open("w", encoding="utf-8")
            primary_out = None if config.quiet else orig_out
            sys.stdout = _TeeStream(primary_out, log_fh)
            sys.stderr = _TeeStream(orig_err, log_fh)
        elif config.quiet:
            sys.stdout = io.StringIO()
        yield
    finally:
        sys.stdout = orig_out
        sys.stderr = orig_err
        if log_fh is not None:
            log_fh.close()


def install_dependencies() -> None:
    root = str(find_this_file().parent)
    req = os.path.join(root, "requirements.txt")
    print("Installing Python package dependencies...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", req])
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--no-deps", "-e", root])
    print("\nDone.")


def load_packages() -> None:
    """No-op in Python (R loads CRAN packages here)."""
    print("Loading Python package dependencies... Completed in 0.00 seconds.")


def _ensure_license_accepted(config: WeppcliffConfig) -> bool:
    """Enforce license acceptance before running the workflow."""
    accepted = str(config.la or "").upper() == "Y"
    if accepted:
        return True
    if config.quiet or config.no_banner:
        raise SystemExit(
            "License agreement required. Pass '-la y' or set WEPPCLIFF_ACCEPT_LICENSE=1."
        )
    print_weppcliff_logo()
    prompt_license_agreement()
    return False


def _resolve_input_files(config: WeppcliffConfig) -> list[str]:
    """Resolve single-file (-f) or input-directory station files."""
    if not config.f:
        return load_input_directory(config)
    fpath = config.f
    if not os.path.isabs(fpath):
        fpath = os.path.abspath(os.path.join(config.in_dir or config.d or "Input", fpath))
    return [fpath]


def _dispatch_execution(files: list[str], config: WeppcliffConfig) -> None:
    """Run stations sequentially or across worker processes."""
    s = len(files)
    mp_val = str(config.mp or "").strip()
    use_parallel = s > 1 and (config.is_true("mp") or mp_val.isdigit())
    if use_parallel:
        parallel_execution(files, s, config)
    else:
        series_execution(files, s, config)


def _setup_workspace(config: WeppcliffConfig, accepted: bool) -> None:
    """Apply defaults, print optional banner, configure workspace & handle first-run."""
    if accepted and not config.no_banner and not config.quiet:
        print_weppcliff_logo()
        print_license_agreement()
    assign_empty_args(config)
    if not config.quiet:
        assign_args_to_vars(config, config.args)
    create_base_directory(config)
    set_wds(config)
    if config.tz:
        os.environ.setdefault("TZ", str(config.tz))
    if config.is_true("fr"):
        install_dependencies()
        load_packages()
        print("Installation successful. WEPPCLIFF is now ready to run.")
        stop_quietly()


def main(config: WeppcliffConfig | None = None) -> None:
    """Port of WEPPCLIFF.R main() lines 2689-2734."""
    if config is None:
        config = parse_args()
    early_license_agreement(config, config.args)
    set_config(config)
    accepted = _ensure_license_accepted(config)

    with _managed_streams(config):
        _setup_workspace(config, accepted)
        t0 = time.perf_counter()
        check_args(config)
        if not config.is_true("fr"):
            load_packages()
        files = _resolve_input_files(config)
        _dispatch_execution(files, config)
        elapsed = time.perf_counter() - t0
        print(f"Program executed successfully in {elapsed:.2f} seconds... now exiting WEPPCLIFF script.")
        print()
        print("*" * 80)
        print()


def cli_entry() -> None:
    """CLI entry point invoked by weppcliff.py and the weppcliff console script."""
    try:
        main(parse_args())
    except SystemExit:
        raise
    except Exception as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
