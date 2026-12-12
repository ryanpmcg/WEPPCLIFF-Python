"""CLI argument parsing and validation — port of WEPPCLIFF.R argument functions."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from Source import __version__
from Source.config import BOOLEAN_FLAGS, FLAG_NAMES, WeppcliffConfig
from Source.paths import find_this_file

# Human-readable names from WEPPCLIFF.R lines 2760-2770.
FLAG_DISPLAY_NAMES: tuple[str, ...] = (
    "First Run",
    "License Agreement",
    "Input Directory",
    "Output Directory",
    "Export Directory",
    "Plot Directory",
    "Input Filename",
    "Output Filename",
    "File Delimiter",
    "File Search Pattern",
    "Ignore Search Case",
    "Recursive Search",
    "Unit Conversion",
    "Quality Check",
    "Impute Missing Data",
    "Plot Data",
    "Export Data",
    "Export Format",
    "Use Alternative Data",
    "Preserve Missing Data",
    "Cumulative Precipitation",
    "Precipitation Interval",
    "Aggregation Interval",
    "Calculate Erosion Indices",
    "Energy Equation(s)",
    "Storm Identifier",
    "Storm Separation Time Threshhold",
    "Storm Separation Depth Threshhold",
    "Omit Storms",
    "Storm Omission Depth",
    "Quality Checking Option",
    "Checking Threshold",
    "Spiking Threshold",
    "Streaking Threshold",
    "Sticking Threshold",
    "Return Period",
    "Impute Method",
    "Iteration Override",
    "Quick Impute",
    "Impute Verbosity",
    "PyMICE Imputation",
    "Nonstationary Imputation",
    "Koppen-Geiger Zone",
    "Storm Template Sub-Daily",
    "JOMO Multivariate Block",
    "Gap-Fill Engine",
    "Tau QC Threshold",
    "Imputation Report",
    "Time Zone",
    "Start Datetime",
    "End Datetime",
    "Round Time Bounds",
    "Ignore Precipitation Bounds",
    "Precipitation Datetime Format",
    "Alternative Data Datetime Format",
    "Non-Precipitation Datetime Format",
    "CLIGEN Version",
    "Simulation Mode",
    "Breakpoint Format",
    "Wind Information",
    "CLI Trust Groups",
    "CLI Overwrite Groups",
    "Multiprocessing",
    "Profile Code",
    "Profile Interval",
    "Profile Memory",
    "Profile Garbage Collection",
    "Profile Lines",
    "Show Warnings",
    "Verbosity",
    "Fill Climatology Start Year",
    "Fill Climatology End Year",
)

FLAG_TYPES: tuple[str, ...] = (
    "INSTALLATION ARGUMENTS",
    "INPUT/OUTPUT ARGUMENTS",
    "FUNCTIONALITY ARGUMENTS",
    "PRECIPITATION ARGUMENTS",
    "STORM CONTROL ARGUMENTS",
    "QUALITY CONTROL ARGUMENTS",
    "IMPUTE CONTROL ARGUMENTS",
    "DATETIME CONTROL ARGUMENTS",
    "CLIGEN FILE FORMAT ARGUMENTS",
    "OPTIMIZATION ARGUMENTS",
    "DEVELOPER ARGUMENTS",
)

# 1-based flag indices that begin a new section (WEPPCLIFF.R lines 2784-2794).
FLAG_SECTION_STARTS: tuple[int, ...] = (1, 3, 13, 20, 26, 31, 37, 49, 57, 63, 64)


_CONFIG_EXTRA_KEYS: frozenset[str] = frozenset(
    {"seed", "quiet", "no_banner", "log_file", "accept_license"}
)


def format_version() -> str:
    """Return single-line version string for ``--version`` / ``-V``."""
    return f"WEPPCLIFF {__version__}"


def format_help() -> str:
    """Return formatted CLI usage and flag reference for ``--help`` / ``-h``."""
    lines = [
        f"WEPPCLIFF {__version__} — WEPP Climate File Formatter",
        "",
        "Usage:",
        "  weppcliff [OPTIONS] [-flag [value] ...]",
        "  python weppcliff.py [OPTIONS] [-flag [value] ...]",
        "",
        "Standard Options:",
        "  -h, --help             Show this help message and exit (code 0)",
        "  -V, --version          Show version string and exit (code 0)",
        "  -q, --quiet            Suppress banner, argument table, and status output",
        "      --no-banner        Suppress ASCII logo and license banner",
        "      --config <file>    Load defaults from a TOML config file (CLI flags override)",
        "      --seed <int>       Set random seed for reproducible gap filling (default: 42)",
        "      --log-file <path>  Mirror console output to a log file",
        "",
        "Environment Variables:",
        "  WEPPCLIFF_ACCEPT_LICENSE=1   Accept license agreement non-interactively (same as -la y)",
        "",
        "Pipeline Flags (boolean flags take no value; omit for false):",
    ]
    section_idx = 0
    for counter, (flag, display_name) in enumerate(
        zip(FLAG_NAMES, FLAG_DISPLAY_NAMES), start=1
    ):
        if counter in FLAG_SECTION_STARTS:
            lines.append("")
            lines.append(f"  {FLAG_TYPES[section_idx]}:")
            section_idx += 1
        arg_hint = "" if flag in BOOLEAN_FLAGS else " <val>"
        lines.append(f"    -{flag:<8}{arg_hint:<7} {display_name}")
    lines.extend(
        [
            "",
            "Exit Codes:",
            "  0  Success (or --help / --version)",
            "  1  Runtime or validation error",
            "  2  Invalid CLI option or configuration file",
            "",
            "Full documentation: Documentation/Manual.md",
        ]
    )
    return "\n".join(lines)


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        import tomllib  # Python 3.11+
    except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ModuleNotFoundError as exc:
            raise ValueError(
                "--config requires Python 3.11+ (stdlib tomllib) or `pip install tomli` on Python 3.10."
            ) from exc
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a TOML table: {path}")
    return data


def load_toml_config(path: str | Path) -> dict[str, Any]:
    """Load WEPPCLIFF settings from a TOML file (top-level or ``[weppcliff]`` table)."""
    cfg_path = Path(path)
    if not cfg_path.is_file():
        raise ValueError(f"Config file not found: {cfg_path}")
    raw = _read_toml(cfg_path)
    section = raw.get("weppcliff") if isinstance(raw.get("weppcliff"), dict) else raw
    allowed = set(FLAG_NAMES) | _CONFIG_EXTRA_KEYS
    unknown = sorted(k for k in section if k not in allowed)
    if unknown:
        raise ValueError(f"Unknown key(s) in {cfg_path}: {', '.join(unknown)}")
    return dict(section)


def _apply_toml_defaults(config: WeppcliffConfig, table: dict[str, Any]) -> None:
    for key, val in table.items():
        if key == "seed":
            try:
                config.seed = int(val)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid seed in config file: {val!r}") from exc
        elif key == "quiet":
            config.quiet = bool(val)
        elif key == "no_banner":
            config.no_banner = bool(val)
        elif key == "log_file":
            config.log_file = str(val) if val else None
        elif key == "accept_license":
            if bool(val):
                config.la = "y"
        elif key in FLAG_NAMES:
            if isinstance(val, bool):
                config.set_flag(key, "t" if val else "f")
            else:
                config.set_flag(key, str(val))


def _cli_usage_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)
    raise SystemExit(2)


def parse_args(argv: Optional[list[str]] = None) -> WeppcliffConfig:
    """
    Parse CLI tokens from *argv* (defaults to ``sys.argv[1:]``).

    Supports standard options (``--help``/``-h``, ``--version``/``-V``,
    ``--quiet``/``-q``, ``--no-banner``, ``--config <file.toml>``,
    ``--seed <int>``, ``--log-file <path>``) alongside legacy WEPPCLIFF
    ``-flag [value]`` pairs. Pure boolean flags (``BOOLEAN_FLAGS``) are
    presence-based: presence is true, absence is false.
    """
    if argv is None:
        argv = sys.argv[1:]

    # Immediate exit for --help / --version before loading config or files.
    for token in argv:
        if token in ("-h", "--help"):
            print(format_help())
            raise SystemExit(0)
        if token in ("-V", "--version"):
            print(format_version())
            raise SystemExit(0)

    config = WeppcliffConfig()

    # First pass: locate --config so TOML defaults load before CLI overrides.
    config_path: Optional[str] = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--config":
            if i + 1 >= len(argv):
                _cli_usage_error("--config requires a path to a TOML file.")
            config_path = argv[i + 1]
            i += 2
            continue
        if tok.startswith("--config="):
            config_path = tok.split("=", 1)[1]
            if not config_path:
                _cli_usage_error("--config= requires a non-empty file path.")
        i += 1

    if config_path is not None:
        try:
            table = load_toml_config(config_path)
            _apply_toml_defaults(config, table)
            config.config_file = str(Path(config_path).resolve())
        except Exception as exc:
            _cli_usage_error(str(exc))

    raw: dict[str, str] = {}
    i = 0
    while i < len(argv):
        token = argv[i]
        if token in ("--quiet", "-q"):
            config.quiet = True
            i += 1
            continue
        if token == "--no-banner":
            config.no_banner = True
            i += 1
            continue
        if token == "--config":
            i += 2
            continue
        if token.startswith("--config="):
            i += 1
            continue
        if token == "--seed" or token.startswith("--seed="):
            val_str = token.split("=", 1)[1] if "=" in token else (argv[i + 1] if i + 1 < len(argv) else "")
            if not val_str:
                _cli_usage_error("--seed requires an integer value.")
            try:
                config.seed = int(val_str)
            except ValueError:
                _cli_usage_error(f"Invalid integer for --seed: {val_str!r}")
            i += 1 if "=" in token else 2
            continue
        if token == "--log-file" or token.startswith("--log-file="):
            val_str = token.split("=", 1)[1] if "=" in token else (argv[i + 1] if i + 1 < len(argv) else "")
            if not val_str:
                _cli_usage_error("--log-file requires a file path.")
            config.log_file = val_str
            i += 1 if "=" in token else 2
            continue
        if token.startswith("-") and len(token) > 1:
            flag = token[1:]
            if flag in FLAG_NAMES:
                if flag in BOOLEAN_FLAGS:
                    # Presence => true; do not consume a following value.
                    raw[flag] = "t"
                    # Skip a legacy bare t/f token so it is not mistaken for another arg.
                    if (
                        i + 1 < len(argv)
                        and not argv[i + 1].startswith("-")
                        and argv[i + 1].lower() in ("t", "f", "true", "false")
                    ):
                        i += 2
                        continue
                    i += 1
                    continue
                if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                    raw[flag] = argv[i + 1]
                    i += 2
                    continue
                raw[flag] = ""
        i += 1

    config.args = list(argv)
    for flag, value in raw.items():
        config.set_flag(flag, value)
    locations = parse_arg_locations(argv)
    config.arg_locations = locations
    if "u" in locations:
        config.u_loc = locations["u"]
    return config


def parse_arg_locations(argv: Optional[list[str]] = None) -> dict[str, int]:
    """
    Locate each flag's position in *argv*.

    Returns a mapping of ``flag -> index`` (0-based) for parity with R ``*.loc`` globals.
    """
    if argv is None:
        argv = sys.argv[1:]

    locations: dict[str, int] = {}
    for i, token in enumerate(argv):
        if token.startswith("-") and len(token) > 1:
            flag = token[1:]
            if flag in FLAG_NAMES:
                locations[flag] = i
    return locations


def early_license_agreement(config: WeppcliffConfig, argv: Optional[list[str]] = None) -> None:
    """
    Assign an early license-agreement value before full argument processing.

    Checks ``-la`` on the CLI first, then ``WEPPCLIFF_ACCEPT_LICENSE`` env var.
    """
    if argv is None:
        argv = sys.argv[1:]

    locations = config.arg_locations if config.arg_locations is not None else parse_arg_locations(argv)
    if "la" in locations:
        idx = locations["la"] + 1
        if idx < len(argv):
            config.la = argv[idx]
    if not config.la:
        env_accept = os.environ.get("WEPPCLIFF_ACCEPT_LICENSE", "").strip().lower()
        if env_accept in ("1", "y", "yes", "true", "t"):
            config.la = "y"


def _format_leader(display_name: str, flag: str) -> str:
    """Build the dashed leader used in ``assign_args_to_vars`` output."""
    dashes = max(1, 40 - len(display_name) - len(flag))
    return "-" * dashes


def _display_value(config: WeppcliffConfig, flag: str) -> str:
    """Effective value shown in the argument summary (defaults included)."""
    value = config.get_flag(flag)
    if value is None:
        return ""
    return str(value)


def assign_args_to_vars(
    config: WeppcliffConfig,
    argv: Optional[list[str]] = None,
) -> WeppcliffConfig:
    """
    Print formatted argument summary and ensure flag values are on *config*.

    Mirrors ``assign_args_to_vars`` in WEPPCLIFF.R (lines 140-179).
    """
    if argv is None:
        argv = sys.argv[1:]

    locations = config.arg_locations or parse_arg_locations(argv)

    specified = sum(1 for token in argv if token.startswith("-"))
    if specified > 0:
        specified -= 1  # R subtracts one from grep("-", args) count

    print()
    print("*" * 80)
    print(
        f" User Specified Arguments: {specified} of {len(FLAG_NAMES)} possible arguments.",
    )
    print("*" * 80)
    print()

    section_idx = 0
    for counter, (flag, display_name) in enumerate(zip(FLAG_NAMES, FLAG_DISPLAY_NAMES), start=1):
        if counter in FLAG_SECTION_STARTS:
            if counter != 1:
                print()
                print(" ", "*" * 44, sep="")
                print()
            spaces = (45 - len(FLAG_TYPES[section_idx])) // 2
            print(f"{' ' * spaces}{FLAG_TYPES[section_idx]}")
            print()
            section_idx += 1

        value = _display_value(config, flag)
        leader = _format_leader(display_name, flag)
        print(f" {display_name} {leader} {flag}:\t{value}")

    print()
    print("*" * 80)
    print()
    return config


def assign_empty_args(config: WeppcliffConfig) -> WeppcliffConfig:
    """
    Fill unspecified arguments with defaults.

    Mirrors ``assign_empty_args`` in WEPPCLIFF.R (lines 183-243).
    Uses ``Input``, ``Output``, ``Export``, ``Plots`` (not ALL CAPS).
    """
    if config.home_dir is None:
        config.home_dir = str(find_this_file().parent)

    home = Path(config.home_dir)

    if not config.d:
        config.d = str(home / "Input")
    if not config.o:
        config.o = str(home / "Output")
    if not config.e:
        config.e = str(home / "Export")
    if not config.p:
        config.p = str(home / "Plots")

    if not config.u:
        config.u = "m"
    if not config.fn:
        config.fn = "station"
    if not config.fr:
        config.fr = "f"
    if config.la is None:
        config.la = None
    if not config.mp:
        config.mp = "t"
    if not config.qc:
        config.qc = "f"
    if config.rp in (None, ""):
        config.rp = 1000
    if not config.id:
        config.id = "f"
    if not config.pd:
        config.pd = "f"
    if config.ed in (None, ""):
        config.ed = 0
    if not config.ef:
        config.ef = "npz"
    if not config.cp:
        config.cp = "f"
    if not config.pi:
        config.pi = "f"
    if not config.ai:
        config.ai = "f"
    if not config.cv:
        config.cv = "0.0"
    if config.sm in (None, ""):
        config.sm = 1
    if config.bf in (None, ""):
        config.bf = 1
    if config.wi in (None, ""):
        config.wi = 1
    if not config.ctr:
        config.ctr = "all"
    if not config.cow:
        config.cow = "none"
    if not config.ei:
        config.ei = "f"
    if not config.ee:
        config.ee = "R2"
    if not config.im:
        config.im = "DEFAULT"
    if config.io in (None, ""):
        config.io = 100
    if not config.qi:
        config.qi = "f"
    if not config.iv:
        config.iv = "f"
    if not config.tz:
        config.tz = "GMT"
    if not config.rs:
        config.rs = "f"
    if config.fsp is None:
        config.fsp = None
    if not config.isc:
        config.isc = "f"
    if not config.alt:
        config.alt = "f"
    if not config.pmd:
        config.pmd = "f"
    if config.sid in (None, ""):
        config.sid = 1
    if not config.sdt:
        config.sdt = "start"
    if not config.edt:
        config.edt = "end"
    if not config.ipb:
        config.ipb = "f"
    if not config.rtb:
        config.rtb = "m"
    if config.tth in (None, ""):
        config.tth = 6.0
    if config.dth in (None, ""):
        config.dth = 1.27
    if not config.os:
        config.os = "f"
    if config.sod in (None, ""):
        config.sod = 0.5
    if not config.qcop:
        config.qcop = "b"
    if not config.dtf1:
        config.dtf1 = "%Y-%m-%d %H:%M:%S"
    if not config.dtf2:
        config.dtf2 = config.dtf1
    if not config.dtf3:
        config.dtf3 = config.dtf1
    if not config.prof:
        config.prof = "f"
    if config.pint in (None, ""):
        config.pint = 0.02
    if not config.mepr:
        config.mepr = "f"
    if not config.gcpr:
        config.gcpr = "f"
    if not config.lnpr:
        config.lnpr = "f"
    if not config.warn:
        config.warn = "f"
    if not config.verb:
        config.verb = "f"
    if config.chkth in (None, ""):
        config.chkth = 0.9
    if config.spkth in (None, ""):
        config.spkth = 0.9
    if config.strth in (None, ""):
        config.strth = 2.0
    if config.stkth in (None, ""):
        config.stkth = 4.0
    if not config.delim:
        config.delim = " "
    if not config.pm:
        config.pm = "f"
    if not config.ns:
        config.ns = "f"
    if not config.kg:
        config.kg = "AUTO"
    if not config.st:
        config.st = "f"
    if not config.jm:
        config.jm = "f"
    if not config.gf:
        config.gf = "legacy"
    if not config.tauqc:
        config.tauqc = "auto"
    if not config.ir:
        config.ir = "f"

    return config


_ED = re.compile(r"^(?:1[01]|[0-9])$")
_SM = re.compile(r"^[12]$")
_BF = re.compile(r"^[01]$")
_WI = re.compile(r"^[01]$")
_MP = re.compile(r"^(?:t|f|\d{1,5})$", re.IGNORECASE)
_PI = re.compile(r"^(?:f|\d{1,4})$", re.IGNORECASE)
_CV = re.compile(r"^(?:f|0\.0|4\.3|5\.3)$", re.IGNORECASE)
_RTB = re.compile(r"^[mdhf]$", re.IGNORECASE)
_U = re.compile(r"^[me].*", re.IGNORECASE)
_SOD = re.compile(r"^\d+(?:\.\d+)?$")
_GF = re.compile(r"^(?:legacy|phigi)$", re.IGNORECASE)
_EF = re.compile(r"^(?:npz|parquet)$", re.IGNORECASE)
_TAUQC = re.compile(r"^(?:auto|\d+(?:\.\d+)?)$", re.IGNORECASE)

_ARG_CHECKS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("u", _U, "Invalid Argument: [-u] must be specified as 'm' (metric) or 'e' (english) followed by any exceptions."),
    ("mp", _MP, "Invalid Argument: [-mp] must be specified as 't' (true), 'f' (false), or an integer number of cores."),
    (
        "ed",
        _ED,
        "Invalid Argument: [-ed] must be specified as '0' (off), '1' (all), '2' (binary), "
        "'3-6' (precip, storm, breakpoint, daily csv), or '7-11' "
        "(monthly timeseries, annual timeseries, biweekly averages, monthly averages, "
        "annual average csv).",
    ),
    (
        "ef",
        _EF,
        "Invalid Argument: [-ef] must be 'npz' (compressed numpy archive, default) "
        "or 'parquet' (zip of parquet slot tables; requires PyArrow).",
    ),
    ("pi", _PI, "Invalid Argument: [-pi] must be specified as 'f' (false) or an integer up to 1440 (in minutes)."),
    ("ai", _PI, "Invalid Argument: [-ai] must be specified as 'f' (false) or an integer up to 1440 (in minutes)."),
    ("sm", _SM, "Invalid Argument: [-sm] must be specified as '1' (continuous) or '2' (event)."),
    ("bf", _BF, "Invalid Argument: [-bf] must be specified as '0' (daily) or '1' (breakpoint)."),
    ("wi", _WI, "Invalid Argument: [-wi] must be specified as '0' (exclude) or '1' (include)."),
    ("cv", _CV, "Invalid Argument: [-cv] must be specified as 'f' (false) or one of the supported CLIGEN version control numbers (0.0, 4.3, or 5.3)."),
    ("rtb", _RTB, "Invalid Argument: [-rtb] must be specified as 'm' (month), 'd' (day), 'h' (hour), or 'f' (false)."),
    (
        "sod",
        _SOD,
        "Invalid Argument: [-sod] must be specified as a non-negative number of inches.",
    ),
    (
        "gf",
        _GF,
        "Invalid Argument: [-gf] must be 'legacy' (staged MICE) or 'phigi' (physics-informed gap fill).",
    ),
    (
        "tauqc",
        _TAUQC,
        "Invalid Argument: [-tauqc] must be 'auto' or a positive transmittance upper bound.",
    ),
)


def check_args(config: WeppcliffConfig) -> None:
    """
    Halt execution for invalid arguments.

    Mirrors ``check_args`` in WEPPCLIFF.R (lines 247-283).
    """
    for attr, pattern, message in _ARG_CHECKS:
        if pattern.fullmatch(str(getattr(config, attr))) is None:
            raise SystemExit(message)

    if str(config.ai).upper() != "F":
        ai_val = int(config.ai)
        if 1440 % ai_val != 0:
            raise SystemExit(
                "Invalid Argument: [-ai]; 1440 must be perfectly divisible by the specified integer."
            )

    from Source.cli_input import parse_cli_trust_groups

    try:
        parse_cli_trust_groups(config.ctr, default_all=True)
        parse_cli_trust_groups(config.cow, default_all=False)
    except SystemExit as exc:
        raise SystemExit(str(exc).replace("CLI group", "[-ctr/-cow] CLI group")) from exc


def assign_final_args(config: WeppcliffConfig) -> WeppcliffConfig:
    """
    Assign final normalized values to arguments.

    Mirrors ``assign_final_args`` in WEPPCLIFF.R (lines 287-291).
    """
    if str(config.pmd).upper() == "T":
        config.pmd = True
    elif str(config.pmd).upper() == "F":
        config.pmd = False

    config.ed = int(config.ed)
    config.ef = str(config.ef).lower()
    config.sm = int(config.sm)
    config.bf = int(config.bf)
    config.wi = int(config.wi)
    config.io = int(config.io)
    config.rp = int(config.rp)
    config.sid = int(config.sid)
    config.tth = float(config.tth)
    config.dth = float(config.dth)
    config.sod = float(config.sod)
    config.chkth = float(config.chkth)
    config.spkth = float(config.spkth)
    config.strth = float(config.strth)
    config.stkth = float(config.stkth)
    config.pint = float(config.pint)
    config.apply_runtime_flags()

    return config