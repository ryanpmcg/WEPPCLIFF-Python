"""Interval-aware overlap resolution for sub-daily precipitation breakpoints."""

from __future__ import annotations

import pandas as pd

from Source.cli_breakpoint_time import effective_precip_dates


def _merge_duplicate_times(df: pd.DataFrame) -> pd.DataFrame:
    out = df.sort_values("DT_1").reset_index(drop=True)
    if out.empty:
        return out
    keep_rows: list[dict] = []
    for _dt, grp in out.groupby("DT_1", sort=True):
        row = grp.iloc[0].to_dict()
        row["PRECIP"] = float(grp["PRECIP"].sum())
        row["DUR"] = float(grp["DUR"].max())
        keep_rows.append(row)
    return pd.DataFrame(keep_rows).sort_values("DT_1").reset_index(drop=True)


def _fit_starts_within_day(
    new_starts: list[pd.Timestamp],
    durs,
    day_start: pd.Timestamp,
    day_end: pd.Timestamp,
):
    """Shift or evenly spread retimed starts so all remain within the calendar day."""
    import numpy as np

    if new_starts[-1] > day_end:
        excess = new_starts[-1] - day_end
        earliest_start = day_start + pd.Timedelta(seconds=60)
        shift = min(excess, max(pd.Timedelta(0), new_starts[0] - earliest_start))
        if shift > pd.Timedelta(0):
            new_starts = [(t - shift).floor("s") for t in new_starts]

    if new_starts[-1] <= day_end:
        return new_starts, None

    # Total retimed span still exceeds 24 h: distribute evenly across the
    # day on whole seconds and trim DUR so intervals stay non-overlapping.
    n = len(new_starts)
    secs = np.linspace(60, 86399, n, dtype=int)
    for i in range(1, n):
        if secs[i] <= secs[i - 1]:
            secs[i] = min(86399, secs[i - 1] + 1)
    new_starts = [day_start + pd.Timedelta(seconds=int(s)) for s in secs]
    trimmed_durs = durs.copy()
    trimmed_durs[0] = min(trimmed_durs[0], max(1.0 / 60.0, secs[0] / 60.0))
    for i in range(1, n):
        gap_min = max(1.0 / 60.0, (secs[i] - secs[i - 1]) / 60.0)
        trimmed_durs[i] = min(trimmed_durs[i], gap_min)
    return new_starts, trimmed_durs


def _resolve_day_intervals(
    day_df: pd.DataFrame,
    *,
    min_gap_min: float = 0.5,
    end_stamped: bool = False,
) -> pd.DataFrame:
    """Retime breakpoints within a day to remove duration-interval overlap."""
    if len(day_df) <= 1:
        return day_df

    import numpy as np

    out = day_df.sort_values("DT_1").reset_index(drop=True).copy()
    starts = pd.to_datetime(out["DT_1"])
    durs = np.nan_to_num(out["DUR"].astype(float).to_numpy(), nan=15.0)
    day_start = starts.iloc[0].normalize()
    day_end = day_start + pd.Timedelta(hours=23, minutes=59, seconds=59)

    new_starts = [starts.iloc[0].round("s")]
    for i in range(1, len(out)):
        if end_stamped:
            # WEPPCLIFF end-stamped invariant: DT_1[i] - DUR[i] >= DT_1[i-1].
            sep_min = max(float(durs[i]), 1.0 / 60.0)
        else:
            # Satisfy both forward (DT_1[i-1] + DUR[i-1] <= DT_1[i]) and end-time invariants.
            sep_min = max(float(durs[i - 1]), float(durs[i])) + min_gap_min
        min_next = new_starts[-1] + pd.Timedelta(minutes=sep_min)
        desired = starts.iloc[i].round("s")
        if desired < min_next:
            desired = min_next.ceil("s")
        new_starts.append(desired)

    new_starts, trimmed_durs = _fit_starts_within_day(new_starts, durs, day_start, day_end)
    if trimmed_durs is not None:
        out["DUR"] = trimmed_durs

    out["DT_1"] = new_starts
    if "HOUR" in out.columns:
        out["HOUR"] = out["DT_1"].dt.hour
        out["MINUTE"] = out["DT_1"].dt.minute
        out["SECOND"] = out["DT_1"].dt.second
    return out


def resolve_overlaps(
    df: pd.DataFrame,
    *,
    date_col: str = "YYYYMMDD",
    min_gap_min: float = 0.5,
    end_stamped: bool = False,
) -> pd.DataFrame:
    """
    Replace duplicate-merge + DUR-trim loop with explicit interval scheduling.

    Preserves daily ``PRECIP`` totals; retimes within day when intervals overlap.
    """
    if df.empty or "DT_1" not in df.columns:
        return df

    work = df.copy()
    work["DT_1"] = pd.to_datetime(work["DT_1"])
    work = _merge_duplicate_times(work)

    if date_col not in work.columns:
        work[date_col] = effective_precip_dates(work["DT_1"])

    parts = [
        _resolve_day_intervals(grp, min_gap_min=min_gap_min, end_stamped=end_stamped)
        for _, grp in work.groupby(work[date_col].astype(str), sort=False)
    ]
    return pd.concat(parts, ignore_index=True).sort_values("DT_1").reset_index(drop=True)


def trim_overlap_durations(df: pd.DataFrame) -> pd.DataFrame:
    """Trim DUR so each end-stamped interval fits after the previous breakpoint."""
    out = df.sort_values("DT_1").reset_index(drop=True).copy()
    if len(out) < 2:
        return out
    # WEPPCLIFF intervals are end-stamped: interval i spans [DT_1[i] - DUR[i], DT_1[i]].
    # Non-overlap requires DUR[i] <= ANT[i] = DT_1[i] - DT_1[i-1]. Assign the gap
    # directly (no DUR - (DUR - gap) float noise) and floor at 1 s (1/60 min).
    prev_gap = (out["DT_1"] - out["DT_1"].shift(1)).dt.total_seconds() / 60.0
    locs = out.index[(out["DUR"] > prev_gap).to_numpy(dtype=bool)]
    if len(locs):
        out.loc[locs, "DUR"] = prev_gap.loc[locs]
        out["DUR"] = out["DUR"].clip(lower=1.0 / 60.0)
    return out
