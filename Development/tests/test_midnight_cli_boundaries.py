"""Integration and unit tests for midnight-crossing CLI day boundaries."""

from __future__ import annotations

import re
import sys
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

