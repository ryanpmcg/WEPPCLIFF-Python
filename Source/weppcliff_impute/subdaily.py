"""Sub-daily precipitation imputation via storm templates."""

from __future__ import annotations

import numpy as np
import pandas as pd

from Source.cli_breakpoint_time import effective_precip_dates
from Source.weppcliff_impute.adapter import ImputeConfig, _config_from_any, _run_mice_on_frame
from Source.weppcliff_impute.diagnostics import ImputationReport
from Source.weppcliff_impute.ei_validate import (
    EIValidationResult,
    validate_i30_against_donors,
)
from Source.weppcliff_impute.overlap import resolve_overlaps, trim_overlap_durations
from Source.weppcliff_impute.storm_template import (
    apply_template_to_day,
    cluster_median_start,
    extract_day_templates,
    select_donor_template,
)


def _fcs_fill_columns(
    df: pd.DataFrame,
    value_cols: list[str],
    *,
    imp_method: str,
    config: ImputeConfig,
) -> pd.DataFrame:
    filled = _run_mice_on_frame(df[value_cols], imp_method=imp_method, config=config)
    for col in value_cols:
        df[col] = filled[col].to_numpy()
    return df


def _apply_synth_day(
    day_rows: pd.DataFrame,
    needs_fill: pd.Series,
    synth: pd.DataFrame,
    value_cols: list[str],
) -> None:
    fill_locs = day_rows.index[needs_fill]
    n_fill = min(len(fill_locs), len(synth))
    for i in range(n_fill):
        loc = fill_locs[i]
        for col in value_cols:
            if col in synth.columns:
                day_rows.loc[loc, col] = synth.iloc[i][col]
    if "DT_1" in day_rows.columns:
        for i in range(n_fill):
            day_rows.loc[fill_locs[i], "DT_1"] = synth.iloc[i]["DT_1"]


def _validate_day_ei(
    day_rows: pd.DataFrame,
    needs_fill: pd.Series,
    observed_ts: pd.DataFrame,
    cluster: int,
    ymd: str,
    rep: ImputationReport,
    ei_results: list[EIValidationResult],
) -> None:
    if "DT_1" not in day_rows.columns:
        return
    cluster_donors = [observed_ts.loc[observed_ts["CLUSTER"] == cluster].copy()]
    ei = validate_i30_against_donors(
        day_rows[needs_fill][["DT_1", "DUR", "PRECIP"]].dropna(subset=["DT_1"]),
        cluster_donors,
    )
    ei_results.append(ei)
    if not ei.passed:
        rep.strategies.append(f"i30_warn_{ymd}")


def _impute_subdaily_day(
    ymd: str,
    day_idx: pd.DataFrame,
    *,
    dates: pd.DataFrame,
    templates,
    observed_ts: pd.DataFrame,
    value_cols: list[str],
    rng: np.random.Generator,
    config: ImputeConfig,
    imp_method: str,
    rep: ImputationReport,
    ei_results: list[EIValidationResult],
) -> pd.DataFrame:
    day_rows = day_idx.copy()
    needs_fill = day_rows[value_cols].isna().any(axis=1)
    if not needs_fill.any():
        return day_rows

    meta = dates.loc[dates["YYYYMMDD"] == str(ymd)]
    if meta.empty:
        return day_rows
    meta_row = meta.iloc[0]
    cluster = int(meta_row.get("CLUSTER", day_rows["CLUSTER"].iloc[0]))
    bps = int(meta_row.get("BPS", needs_fill.sum()) or needs_fill.sum())
    daily_p = float(meta_row.get("PRECIP", day_rows["PRECIP"].sum(skipna=True)) or 0.0)

    donor = select_donor_template(
        templates, cluster=cluster, bps=bps, daily_precip=daily_p, rng=rng
    )
    if donor is None:
        rep.strategies.append(f"fcs_fallback_{ymd}")
        return _fcs_fill_columns(day_rows, value_cols, imp_method=imp_method, config=config)

    start_min = cluster_median_start(templates, cluster)
    synth = apply_template_to_day(
        donor, yyyymmdd=str(ymd), daily_precip=daily_p, bps=bps, cluster=cluster, start_minute=start_min
    )
    rep.strategies.append(f"template_{ymd}")
    _apply_synth_day(day_rows, needs_fill, synth, value_cols)
    _validate_day_ei(day_rows, needs_fill, observed_ts, cluster, ymd, rep, ei_results)
    return day_rows


def _finalize_subdaily_result(
    out_parts: list[pd.DataFrame],
    work: pd.DataFrame,
    value_cols: list[str],
    rep: ImputationReport,
) -> pd.DataFrame:
    result = pd.concat(out_parts, ignore_index=True) if out_parts else work
    if "DT_1" in result.columns:
        result = resolve_overlaps(result)
        result = trim_overlap_durations(result)
    rep.n_imputed_cells = int(result[value_cols].notna().sum().sum())
    return result


def impute_subdaily_timeseries(
    imp_df: pd.DataFrame,
    *,
    observed_ts: pd.DataFrame,
    daily_events: pd.DataFrame,
    config: ImputeConfig,
    imp_method: str = "midastouch",
) -> tuple[pd.DataFrame, ImputationReport, list[EIValidationResult]]:
    """Impute sub-daily ``DUR``/``PRECIP``/time fields using storm-template donors."""
    config = _config_from_any(config)
    rep = ImputationReport(strategies=["storm_template"])
    ei_results: list[EIValidationResult] = []

    work = imp_df.copy()
    value_cols = [c for c in ("DUR", "PRECIP", "HOUR", "MINUTE", "SECOND") if c in work.columns]
    if not value_cols:
        return work, rep, ei_results

    templates = extract_day_templates(observed_ts)
    if not templates:
        rep.strategies.append("storm_template_no_donors")
        if work[value_cols].isna().any().any():
            work = _fcs_fill_columns(work, value_cols, imp_method=imp_method, config=config)
        return work, rep, ei_results

    if "YYYYMMDD" not in daily_events.columns:
        raise ValueError("daily_events must contain YYYYMMDD")
    dates = daily_events.copy()
    dates["YYYYMMDD"] = dates["YYYYMMDD"].astype(str)
    if "YYYYMMDD" not in work.columns and "DT_1" in work.columns:
        work["YYYYMMDD"] = effective_precip_dates(work["DT_1"])

    rng = np.random.default_rng(config.seed)
    out_parts = [
        _impute_subdaily_day(
            str(ymd), day_idx, dates=dates, templates=templates, observed_ts=observed_ts,
            value_cols=value_cols, rng=rng, config=config, imp_method=imp_method,
            rep=rep, ei_results=ei_results,
        )
        for ymd, day_idx in work.groupby(work["YYYYMMDD"].astype(str), sort=False)
    ]
    result = _finalize_subdaily_result(out_parts, work, value_cols, rep)
    return result, rep, ei_results
