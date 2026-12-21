"""Integration and unit tests for midnight-crossing CLI day boundaries."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Development.tests.test_cli_validate import _ensure_autotest1_cli  # noqa: E402
from Source.cli_emission import emit_day_breakpoints  # noqa: E402
from Source.cli_output import (  # noqa: E402
    _compute_adjusted_bps,
    _filter_pcp_to_daily_window,
    _fmt_depth,
    _fmt_time,
    _prepare_pcp_emit_context,
)
from Source.cli_validate import parse_cli_days, validate_cli_file, validate_day_emission  # noqa: E402

VENV_PYTHON = next(
    (p for p in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python") if p.exists()),
    None,
)
PYTHON = VENV_PYTHON if VENV_PYTHON is not None else Path(sys.executable)
from Source.duration import modify_midnight_breakpoints  # noqa: E402

NUM = r"(-?\d+\.\d+|NA)"
DAILY_RE = re.compile(
    rf"^\s*(\d+)\s+(\d+)\s+(\d{{4}})\s+(\d+)\s+"
    rf"{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s*$"
)
BP_RE = re.compile(r"^\s*(-?\d+\.\d+)\s+(\d+\.\d+)\s*$")


def _day_breakpoints(cli_lines: list[str], day: int, month: int, year: int) -> list[tuple[float, float]]:
    for i, line in enumerate(cli_lines):
        m = DAILY_RE.match(line)
        if not m or int(m.group(1)) != day or int(m.group(2)) != month or int(m.group(3)) != year:
            continue
        bps: list[tuple[float, float]] = []
        j = i + 1
        while j < len(cli_lines):
            bm = BP_RE.match(cli_lines[j])
            if bm:
                bps.append((float(bm.group(1)), float(bm.group(2))))
                j += 1
                continue
            if DAILY_RE.match(cli_lines[j]):
                break
            j += 1
        return bps
    return []


def _emit_all_days(daily_df: pd.DataFrame, pcp_df: pd.DataFrame) -> dict[str, tuple[int, list[tuple[float, float]]]]:
    nbrkpt, header = _compute_adjusted_bps(daily_df, pcp_df)
    filtered = _filter_pcp_to_daily_window(pcp_df, daily_df)
    filtered["DT_1"] = pd.to_datetime(filtered["DT_1"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    ctx = _prepare_pcp_emit_context(filtered)
    out: dict[str, tuple[int, list[tuple[float, float]]]] = {}
    cur = 1
    for i in range(len(daily_df)):
        ymd = str(daily_df.iloc[i]["YYYYMMDD"])
        loop_bps = int(nbrkpt[i])
        hdr_bps = int(header[i])
        if loop_bps > 0:
            bps, _lines, last_pcp = emit_day_breakpoints(
                loop_bps, cur, ctx, fmt_time=_fmt_time, fmt_depth=_fmt_depth, zero_depth_str="  0.00"
            )
            vs = validate_day_emission(bps, date_key=ymd, header_bps=hdr_bps)
            assert vs == [], f"{ymd} violations: {vs}"
            out[ymd] = (hdr_bps, [(b.time_h, b.depth_mm) for b in bps])
            cur = last_pcp + 1
        else:
            out[ymd] = (hdr_bps, [])
    return out


def test_midnight_crossing_jan_4_5_2000_monotonic_and_mass_conserved() -> None:
    """Exact-midnight 00:00 interval belongs to Jan 4 (24.000), and Jan 5 starts at 0.000."""
    cli = _ensure_autotest1_cli()
    lines = cli.read_text().splitlines()
    jan4 = _day_breakpoints(lines, 4, 1, 2000)
    jan5 = _day_breakpoints(lines, 5, 1, 2000)
    assert jan4, "expected breakpoints on 2000-01-04"
    assert jan5, "expected breakpoints on 2000-01-05"
    # Pre-midnight split ends cleanly at 24.000 on Jan 4 (24.83 + 0.30 = 25.13).
    assert jan4[-1][0] == pytest.approx(24.0, abs=1e-3)
    assert jan4[-1][1] == pytest.approx(25.13, abs=0.02)
    # Post-midnight continuation starts cleanly at 0.000 on Jan 5, never 23.933 -> 24.0 -> 0.033.
    assert jan5[0][0] == pytest.approx(0.0, abs=1e-3)
    assert jan5[0][1] == pytest.approx(0.0, abs=1e-3)
    assert jan5[1][0] == pytest.approx(0.033, abs=1e-3)
    # Every day in AutoTest.1 must be strictly non-decreasing in time with zero errors.
    for day in parse_cli_days(cli):
        times = [bp.time_h for bp in day.breakpoints]
        assert times == sorted(times), f"{day.date_key} has non-monotonic times: {times[:5]}"
    assert validate_cli_file(cli, errors_only=True) == []


def test_kbos_2021_08_09_10_midnight_split_emission() -> None:
    """Regression for KBOS 2021-08-09/10: no 23.9 -> 24.0 -> 0.383 wrap on Aug 10."""
    raw = pd.DataFrame({
        "DT_1": ["2021-08-09 23:41:00", "2021-08-09 23:54:00", "2021-08-10 00:23:00", "2021-08-10 00:54:00"],
        "PRECIP": [1.52, 2.29, 6.60, 12.70],
        "DUR": [41.0, 13.0, 29.0, 31.0],
    })
    pcp = modify_midnight_breakpoints(raw, "%Y-%m-%d %H:%M:%S", SimpleNamespace())
    pcp["BTW"] = [0.0] * len(pcp)
    daily = pd.DataFrame({"YYYYMMDD": ["20210809", "20210810"], "BPS": [2.0, 3.0]})

    emitted = _emit_all_days(daily, pcp)
    hdr9, bps9 = emitted["20210809"]
    hdr10, bps10 = emitted["20210810"]

    assert hdr9 == len(bps9) == 4
    assert bps9[-1][0] == pytest.approx(24.0, abs=1e-6)
    assert bps9[-1][1] == pytest.approx(1.52 + 2.29 + 6.60 * (6.0 / 29.0), abs=1e-4)

    assert hdr10 == len(bps10) == 3
    assert bps10[0] == (pytest.approx(0.0, abs=1e-6), pytest.approx(0.0, abs=1e-6))
    assert bps10[1][0] == pytest.approx(23.0 / 60.0, abs=1e-6)
    assert bps10[-1][1] == pytest.approx(6.60 * (23.0 / 29.0) + 12.70, abs=1e-4)


def test_midnight_rain_gap_and_dry_prev_day_and_leading_day0_midnight() -> None:
    """Gap before 00:00, dry D-1, and pre-record Day-0 00:00 all keep declared == actual."""
    pcp = pd.DataFrame({
        "DT_1": pd.to_datetime([
            "2021-05-01 00:00:00",  # belongs to 2021-04-30 (outside daily window)
            "2021-05-02 09:54:00",
            "2021-05-03 00:00:00",  # gap on 2021-05-02 (BTW=840)
            "2021-05-03 00:54:00",
            "2021-05-05 00:00:00",  # dry 2021-05-04 gets 23.900 -> 24.000
            "2021-05-05 00:54:00",
        ]),
        "PRECIP": [1.0, 0.25, 0.10, 0.90, 0.20, 0.80],
        "DUR": [6.0, 60.0, 6.0, 54.0, 6.0, 54.0],
        "BTW": [0.0, 1000.0, 840.0, 0.0, 2000.0, 0.0],
    })
    daily = pd.DataFrame({
        "YYYYMMDD": ["20210501", "20210502", "20210503", "20210504", "20210505"],
        "BPS": [0.0, 0.0, 0.0, 0.0, 0.0],
    })

    emitted = _emit_all_days(daily, pcp)
    assert emitted["20210501"] == (0, [])
    # May 2: starter 8.9, 9.9, gap 23.9, 24.0 -> 4 lines.
    assert emitted["20210502"][0] == 4
    assert [t for t, _ in emitted["20210502"][1]] == pytest.approx([8.9, 9.9, 23.9, 24.0])
    # May 3: starter 0.0, 0.9 -> 2 lines.
    assert emitted["20210503"][0] == 2
    assert [t for t, _ in emitted["20210503"][1]] == pytest.approx([0.0, 0.9])
    # May 4 (previously dry): starter 23.9, 24.0 -> 2 lines (no spurious gap).
    assert emitted["20210504"][0] == 2
    assert [t for t, _ in emitted["20210504"][1]] == pytest.approx([23.9, 24.0])
    # May 5: starter 0.0, 0.9 -> 2 lines.
    assert emitted["20210505"][0] == 2
    assert [t for t, _ in emitted["20210505"][1]] == pytest.approx([0.0, 0.9])


def _write_issue2_1994_csv(path: Path) -> None:
    """Full-year 1994 end-of-interval gauge file from GitHub issue #2."""
    rows = ["DT_1,PRECIP,DT_3,MAX_TEMP,MIN_TEMP,SO_RAD,W_VEL,W_DIR,DP_TEMP,STATION,LAT,LON,ELEV"]
    special = {
        date(1994, 1, 16): [
            "1994-01-16 00:00:00,0.00,1994-01-16 00:00:00,35.1,18.8,298.6,5.99,19,14.7,{meta}",
            "1994-01-16 18:00:00,0.00,,,,,,,,,,",
            "1994-01-16 19:00:00,0.59,,,,,,,,,,",
            "1994-01-16 21:00:00,0.00,,,,,,,,,,",
            "1994-01-16 22:00:00,0.39,,,,,,,,,,",
            "1994-01-16 23:00:00,2.35,,,,,,,,,,",
        ],
        date(1994, 1, 17): [
            "1994-01-17 00:00:00,0.39,1994-01-17 00:00:00,30.8,19.4,264.9,3.20,230,16.5,{meta}",
        ],
        date(1994, 1, 31): [
            "1994-01-31 00:00:00,0.00,1994-01-31 00:00:00,35.4,21.5,319.4,4.73,48,12.6,{meta}",
            "1994-01-31 23:00:00,0.00,,,,,,,,,,",
        ],
        date(1994, 2, 1): [
            "1994-02-01 00:00:00,0.59,1994-02-01 00:00:00,34.6,21.1,240.7,5.58,351,15.6,{meta}",
            "1994-02-01 15:00:00,0.00,,,,,,,,,,",
            "1994-02-01 16:00:00,3.13,,,,,,,,,,",
            "1994-02-01 21:00:00,0.00,,,,,,,,,,",
            "1994-02-01 22:00:00,0.20,,,,,,,,,,",
            "1994-02-01 23:00:00,0.20,,,,,,,,,,",
        ],
    }
    day = date(1994, 1, 1)
    first = True
    while day <= date(1994, 12, 31):
        meta = "MIDNIGHT-REPRO,-32.74309,146.58223,185" if first else ",,,"
        if day in special:
            rows.extend(line.format(meta=meta) for line in special[day])
        else:
            stamp = day.isoformat()
            rows.append(
                f"{stamp} 00:00:00,0.00,{stamp} 00:00:00,25.0,12.0,250.0,3.00,180,10.0,{meta}"
            )
        first = False
        day += timedelta(days=1)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def _pairs(day) -> list[tuple[float, float]]:
    return [(bp.time_h, bp.depth_mm) for bp in day.breakpoints]


def test_issue2_1994_midnight_end_of_interval(tmp_path: Path) -> None:
    """Issue #2: exact-midnight rain belongs on the previous hydrological day.

    Flags match the report (`-u m -sm 1 -ipb -bf 1 -pi f`). `-cp` is omitted:
    it is a presence flag, so `-cp f` would enable cumulative differencing.
    The issue states the default (`f`), which keeps interval depths.
    """
    src = tmp_path / "in"
    out = tmp_path / "out"
    exp = tmp_path / "exp"
    plots = tmp_path / "plots"
    src.mkdir()
    _write_issue2_1994_csv(src / "midnight-end-interval.csv")

    result = subprocess.run(
        [
            str(PYTHON),
            str(ROOT / "weppcliff.py"),
            "--quiet",
            "--no-banner",
            "-la",
            "y",
            "-d",
            str(src),
            "-f",
            "midnight-end-interval.csv",
            "-o",
            str(out),
            "-e",
            str(exp),
            "-p",
            str(plots),
            "-fn",
            "midnight-end-interval",
            "-u",
            "m",
            "-sm",
            "1",
            "-ipb",
            "-bf",
            "1",
            "-pi",
            "f",
        ],
        cwd=ROOT,
        env={**os.environ, "WEPPCLIFF_ACCEPT_LICENSE": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    cli = out / "midnight-end-interval.cli"
    text = cli.read_text(encoding="utf-8")
    by_date = {d.date_key: d for d in parse_cli_days(cli)}

    jan16 = by_date["1994-01-16"]
    assert jan16.breaks_declared == 6
    assert _pairs(jan16) == [
        (pytest.approx(18.0), pytest.approx(0.0)),
        (pytest.approx(19.0), pytest.approx(0.59)),
        (pytest.approx(21.0), pytest.approx(0.59)),
        (pytest.approx(22.0), pytest.approx(0.98)),
        (pytest.approx(23.0), pytest.approx(3.33)),
        (pytest.approx(24.0), pytest.approx(3.72)),
    ]
    jan17 = by_date["1994-01-17"]
    assert jan17.breaks_declared == 0
    assert jan17.breakpoints == []

    jan31 = by_date["1994-01-31"]
    assert jan31.breaks_declared == 2
    assert _pairs(jan31) == [
        (pytest.approx(23.0), pytest.approx(0.0)),
        (pytest.approx(24.0), pytest.approx(0.59)),
    ]
    feb1 = by_date["1994-02-01"]
    assert feb1.breaks_declared == 5
    assert _pairs(feb1) == [
        (pytest.approx(15.0), pytest.approx(0.0)),
        (pytest.approx(16.0), pytest.approx(3.13)),
        (pytest.approx(21.0), pytest.approx(3.13)),
        (pytest.approx(22.0), pytest.approx(3.33)),
        (pytest.approx(23.0), pytest.approx(3.53)),
    ]

    header_at = next(
        i for i, line in enumerate(text.splitlines()) if "observed monthly ave precipitation" in line.lower()
    )
    months = text.splitlines()[header_at + 1].split()
    assert months[0] == "4.3"
    assert months[1] == "3.5"
    assert validate_cli_file(cli, errors_only=False) == []


def test_hour24_drop_and_break_count_mismatch_are_errors(tmp_path: Path) -> None:
    """Rule 3 and Rule 1 both fail a WEPP-unreadable midnight wrap."""
    cli = tmp_path / "broken.cli"
    cli.write_text(
        "\n".join(
            [
                "  Day Month Year  Breaks  T-Max  T-Min   Rad   W-Vel  W-Dir  T-Dew",
                "   1    2  1994      6    34.6   21.1  497.0    5.6  351.0   15.6",
                "23.000   0.00",
                "24.000   0.59",
                "15.000   0.59",
                "16.000   3.72",
                "21.000   3.72",
                "22.000   3.92",
                "23.000   4.12",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    violations = validate_cli_file(cli, errors_only=False)
    assert any(v.rule == 3 and v.severity == "error" for v in violations)
    assert any(v.rule == 1 and v.severity == "error" for v in violations)

