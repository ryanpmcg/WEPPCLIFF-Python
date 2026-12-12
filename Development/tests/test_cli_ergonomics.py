"""Tests for commercial CLI ergonomics: --help, --version, --quiet, --config, --seed, --log-file, provenance."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Source import __version__  # noqa: E402
from Source.args import early_license_agreement, parse_args  # noqa: E402
from Source.config import WeppcliffConfig  # noqa: E402
from Source.phigi.pipeline import build_run_provenance  # noqa: E402

VENV_PYTHON = next(
    (p for p in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python") if p.exists()),
    None,
)
PYTHON = VENV_PYTHON if VENV_PYTHON is not None else Path(sys.executable)


def test_cli_version_exits_zero() -> None:
    res = subprocess.run(
        [str(PYTHON), str(ROOT / "weppcliff.py"), "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert res.stdout.strip() == f"WEPPCLIFF {__version__}"


def test_cli_help_exits_zero() -> None:
    res = subprocess.run(
        [str(PYTHON), str(ROOT / "weppcliff.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "Usage:" in res.stdout
    assert "--config" in res.stdout
    assert "--seed" in res.stdout
    assert "Exit Codes:" in res.stdout


def test_toml_config_defaults_and_cli_override(tmp_path: Path) -> None:
    cfg = tmp_path / "job.toml"
    cfg.write_text(
        '[weppcliff]\n'
        'f = "ASOS_BPT_KMQE.csv"\n'
        'qc = true\n'
        'gf = "phigi"\n'
        'seed = 99\n'
        'no_banner = true\n'
        'accept_license = true\n',
        encoding="utf-8",
    )
    parsed = parse_args(["--config", str(cfg), "-gf", "legacy", "--seed", "7"])
    assert parsed.f == "ASOS_BPT_KMQE.csv"
    assert parsed.is_true("qc")
    assert parsed.gf == "legacy"
    assert parsed.seed == 7
    assert parsed.no_banner is True
    assert parsed.la == "y"


def test_toml_unknown_key_exits_two(tmp_path: Path) -> None:
    cfg = tmp_path / "bad.toml"
    cfg.write_text('not_a_real_flag = "abc"\n', encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        parse_args(["--config", str(cfg)])
    assert exc.value.code == 2


def test_env_var_accepts_license(monkeypatch) -> None:
    monkeypatch.setenv("WEPPCLIFF_ACCEPT_LICENSE", "1")
    cfg = parse_args(["-f", "x.csv"])
    early_license_agreement(cfg, cfg.args)
    assert cfg.la == "y"


def test_quiet_and_log_file_end_to_end(tmp_path: Path) -> None:
    log_path = tmp_path / "run.log"
    res = subprocess.run(
        [
            str(PYTHON),
            str(ROOT / "weppcliff.py"),
            "--quiet",
            "--log-file",
            str(log_path),
            "-f",
            "ASOS_BPT_KMQE.csv",
            "-o",
            str(tmp_path),
            "-e",
            str(tmp_path),
            "-p",
            str(tmp_path),
            "-fn",
            "quiet_test",
        ],
        cwd=ROOT,
        env={**os.environ, "WEPPCLIFF_ACCEPT_LICENSE": "1"},
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == ""
    assert (tmp_path / "quiet_test.cli").exists()
    assert log_path.exists()
    assert "Program executed successfully" in log_path.read_text(encoding="utf-8")


def test_build_run_provenance_hashes_input(tmp_path: Path) -> None:
    sample = tmp_path / "station.csv"
    sample.write_text("DT_1,PRECIP\n2020-01-01 00:00:00,1.0\n", encoding="utf-8")
    cfg = WeppcliffConfig(seed=123, args=["-f", "station.csv", "--seed", "123"])
    cfg.current_input_file = str(sample)
    prov = build_run_provenance(cfg)
    assert prov["weppcliff_version"] == __version__
    assert prov["seed"] == 123
    assert prov["input_file"] == "station.csv"
    assert isinstance(prov["input_sha256"], str) and len(prov["input_sha256"]) == 64
    assert "pandas" in prov["dependencies"]
    # JSON serializable check
    json.dumps(prov)
