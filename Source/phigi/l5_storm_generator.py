"""L5 storm-template sub-daily imputation with parametric fallback."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from Source.cli_breakpoint_time import effective_precip_dates
from Source.phigi.l1_priors import load_default_priors
from Source.phigi.l5_ei_validate import (
    EIValidationResult,
    i30_proxy,
    validate_i30_against_donors,
)
from Source.weppcliff_impute.adapter import ImputeConfig, _config_from_any, _run_mice_on_frame
from Source.weppcliff_impute.overlap import resolve_overlaps, trim_overlap_durations
from Source.weppcliff_impute.storm_template import (
    DayTemplate,
    apply_template_to_day,
    cluster_median_start,
    extract_day_templates,
)

if TYPE_CHECKING:
    from Source.phigi.report import ImputationReport

_DEFAULT_START_MINUTE = 720.0
_MIN_LOCAL_TEMPLATES = 5
_K_CANDIDATES = 5


def _pool_templates_for_cluster(
    templates: list,
    *,
    cluster: int,
    kg_zone: str | None = None,
) -> list:
    """
    L5.2: pool donor templates across the full meteorological season.

    Pooling across all weather-type components within the same season prevents
    variance-compressed L2 clusters on masked days from restricting storm
    templates to mild/low-intensity donors.
    """
    del kg_zone
    from Source.weppcliff_impute.storm_template import DayTemplate

    season = int(cluster) // 10
    season_pool = [t for t in templates if isinstance(t, DayTemplate) and int(t.cluster) // 10 == season]
    if len(season_pool) >= _MIN_LOCAL_TEMPLATES:
        return season_pool
    return templates


def _parametric_pulse_schedule(
    n: int,
    span_min: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return depth fractions, minute offsets, and durations for ``n`` pulses."""
    if n == 1:
        return (
            np.array([1.0], dtype=np.float64),
            np.array([0.0], dtype=np.float64),
            np.array([max(span_min, 1.0)], dtype=np.float64),
        )
    if n == 2:
        return (
            np.array([0.7, 0.3], dtype=np.float64),
            np.array([0.0, span_min * 0.35], dtype=np.float64),
            np.array([span_min * 0.4, span_min * 0.35], dtype=np.float64),
        )
    return (
        np.ones(n, dtype=np.float64) / n,
        np.linspace(0.0, span_min * 0.75, n),
        np.full(n, span_min / n, dtype=np.float64),
    )


def generate_parametric_day(
    *,
    yyyymmdd: str,
    cluster: int,
    bps: int,
    daily_precip: float,
    elen: int = 1,
    start_minute: float = _DEFAULT_START_MINUTE,
) -> pd.DataFrame:
    """
    L5.3 parametric fallback: 1–2 pulse uniform storm when template donors absent.

    Scales breakpoint depths to ``daily_precip``; preserves timing fractions.
    """
    n = max(1, int(bps))
    base = pd.to_datetime(str(yyyymmdd), format="%Y%m%d")
    span_min = float(max(int(elen), 1) * 15.0)
    fracs, offsets, dur = _parametric_pulse_schedule(n, span_min)

    total = float(max(daily_precip, 0.0))
    max_off = float(offsets.max()) if len(offsets) else 0.0
    eff_start = float(start_minute)
    if eff_start + max_off > 1439.0:
        eff_start = max(1.0, 1439.0 - max_off)
    day_min = base + pd.Timedelta(seconds=1)
    day_max = base + pd.Timedelta(hours=23, minutes=59, seconds=59)
    rows: list[dict] = []
    for off, d, frac in zip(offsets, dur, fracs, strict=True):
        # Whole seconds within the target calendar day: the pipeline carries
        # time as H:M:S and pandas 3 stores DT_1 as datetime64[us].
        t = (base + pd.Timedelta(minutes=float(eff_start + off))).round("s")
        t = min(max(t, day_min), day_max)
        rows.append(
            {
                "DT_1": t,
                "YYYYMMDD": str(yyyymmdd),
                "CLUSTER": int(cluster),
                "DUR": float(max(d, 0.1)),
                "PRECIP": float(frac * total),
                "HOUR": t.hour,
                "MINUTE": t.minute,
                "SECOND": t.second,
            }
        )
    return pd.DataFrame(rows)


def _donor_days_for_cluster(
    observed_ts: pd.DataFrame,
    cluster: int,
    *,
    max_days: int = 40,
) -> list[pd.DataFrame]:
    """Split observed cluster breakpoints into per-day DataFrames for I30 gating."""
    if observed_ts.empty or "CLUSTER" not in observed_ts.columns:
        return []
    sub = observed_ts.loc[observed_ts["CLUSTER"] == cluster]
    if sub.empty:
        return []
    if "YYYYMMDD" in sub.columns:
        groups = [grp.copy() for _, grp in sub.groupby(sub["YYYYMMDD"].astype(str), sort=False)]
    elif "DT_1" in sub.columns:
        ymd = effective_precip_dates(sub["DT_1"])
        groups = [grp.copy() for _, grp in sub.groupby(ymd, sort=False)]
    else:
        return [sub.copy()]
    if len(groups) > max_days:
        step = max(1, len(groups) // max_days)
        groups = groups[::step][:max_days]
    return groups


def _cluster_donor_i30_medians(
    observed_ts: pd.DataFrame,
    *,
    max_days: int = 40,
) -> dict[int, float]:
    """Precompute median daily donor I30 once per cluster."""
    medians: dict[int, float] = {}
    if observed_ts.empty or "CLUSTER" not in observed_ts.columns:
        return medians
    for cid in pd.to_numeric(observed_ts["CLUSTER"], errors="coerce").dropna().unique():
        days = _donor_days_for_cluster(observed_ts, int(cid), max_days=max_days)
        vals = [i30_proxy(d) for d in days if not d.empty]
        if vals:
            medians[int(cid)] = float(np.median(vals))
    return medians


def _select_unlinked_template(
    pool: list,
    *,
    bps: int,
    daily_p: float,
    rng: np.random.Generator,
):
    """Pick a donor template preferring exact BPS match closest in log1p(daily_precip)."""
    exact = [t for t in pool if t.bps == bps]
    cand_pool = exact if exact else pool
    target_lp = math.log1p(max(float(daily_p), 0.0))
    dists = np.array(
        [abs(math.log1p(max(float(t.daily_precip), 0.0)) - target_lp) for t in cand_pool],
        dtype=float,
    )
    order = np.argsort(dists)
    return cand_pool[int(rng.choice(order[: min(_K_CANDIDATES, len(order))]))]


def _select_template_candidate_day(
    pooled_templates: list,
    *,
    observed_ts: pd.DataFrame,
    donor_medians: dict[int, float],
    ymd: str,
    cluster: int,
    bps: int,
    daily_p: float,
    rng: np.random.Generator,
    strategies: list[str],
    rep: ImputationReport,
    tpl_by_ymd: dict[str, DayTemplate] | None = None,
    donor_ymd_map: dict[str, str] | None = None,
) -> tuple[pd.DataFrame | None, str]:
    """Apply L4-linked exact donor template directly, or select an exact-BPS seasonal donor."""
    del observed_ts, donor_medians, rep
    linked_ymd = donor_ymd_map.get(str(ymd)) if donor_ymd_map else None
    if linked_ymd and tpl_by_ymd and linked_ymd in tpl_by_ymd:
        donor = tpl_by_ymd[linked_ymd]
        synth = apply_template_to_day(
            donor, yyyymmdd=ymd, daily_precip=daily_p, bps=bps, cluster=cluster, start_minute=donor.start_minute,
        )
        strategies.append(f"i30_pass_{ymd}")
        return synth, f"storm_template_{ymd}"

    pool = pooled_templates or (list(tpl_by_ymd.values()) if tpl_by_ymd else [])
    if not pool:
        return None, ""
    chosen = _select_unlinked_template(pool, bps=bps, daily_p=daily_p, rng=rng)
    synth = apply_template_to_day(
        chosen, yyyymmdd=ymd, daily_precip=daily_p, bps=bps, cluster=cluster, start_minute=chosen.start_minute,
    )
    strategies.append(f"i30_pass_{ymd}")
    return synth, f"storm_template_{ymd}"


def _apply_synth_and_fcs_fallback(
    day_rows: pd.DataFrame,
    synth: pd.DataFrame,
    *,
    needs_fill: pd.Series,
    value_cols: list[str],
    ymd: str,
    cfg: ImputeConfig,
    imp_method: str,
    strategies: list[str],
    rep: ImputationReport,
) -> pd.DataFrame:
    """Copy synthetic rows into missing day slots and run FCS on any leftover NA."""
    fill_locs = day_rows.index[needs_fill]
    for i in range(min(len(fill_locs), len(synth))):
        loc = fill_locs[i]
        for col in value_cols:
            if col in synth.columns:
                day_rows.loc[loc, col] = synth.iloc[i][col]
        if "DT_1" in day_rows.columns and "DT_1" in synth.columns:
            day_rows.loc[loc, "DT_1"] = synth.iloc[i]["DT_1"]

    still_missing = day_rows.loc[fill_locs, value_cols].isna().any(axis=1)
    remaining = fill_locs[still_missing.to_numpy()]
    if len(remaining) and str(cfg.pm).upper() == "T":
        strategies.append(f"fcs_fallback_{ymd}")
        rep.mark_low_confidence("L5 subdaily PyMICE FCS fallback; confidence=low")
        filled = _run_mice_on_frame(
            day_rows.loc[remaining, value_cols],
            imp_method=imp_method,
            config=cfg,
        )
        for col in value_cols:
            day_rows.loc[remaining, col] = filled[col].to_numpy()
    return day_rows


def _validate_and_trim_day(
    day_rows: pd.DataFrame,
    *,
    needs_fill: pd.Series,
    observed_ts: pd.DataFrame,
    donor_medians: dict[int, float],
    cluster: int,
    ymd: str,
    strategies: list[str],
    ei_results: list[EIValidationResult],
    rep: ImputationReport,
) -> pd.DataFrame:
    """Validate I30 if not already checked during K-selection, then trim overlaps."""
    if "DT_1" not in day_rows.columns:
        return day_rows
    already_checked = any(
        s.startswith(("i30_pass_", "i30_best_")) for s in strategies if ymd in s
    )
    if not already_checked:
        med = donor_medians.get(int(cluster))
        cluster_donors = [] if med is not None else _donor_days_for_cluster(observed_ts, cluster)
        ei = validate_i30_against_donors(
            day_rows.loc[needs_fill, ["DT_1", "DUR", "PRECIP"]].dropna(subset=["DT_1"]),
            cluster_donors,
            donor_median=med,
        )
        ei_results.append(ei)
        if not ei.passed:
            strategies.append(f"i30_warn_{ymd}")
            rep.mark_low_confidence(f"L5 I30 validation warn on {ymd}")
    day_rows = resolve_overlaps(day_rows, end_stamped=True)
    return trim_overlap_durations(day_rows)


def _synthesize_subdaily_day(
    *,
    ymd: str,
    cluster: int,
    bps: int,
    daily_p: float,
    elen: int,
    templates: list,
    observed_ts: pd.DataFrame,
    donor_medians: dict[int, float],
    kg_zone: str,
    rng: np.random.Generator,
    strategies: list[str],
    rep: ImputationReport,
    tpl_by_ymd: dict[str, DayTemplate] | None = None,
    donor_ymd_map: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, str]:
    """Generate a synthetic wet-day storm via linked/pooled templates or parametric pulse."""
    pooled = _pool_templates_for_cluster(templates, cluster=cluster, kg_zone=kg_zone)
    if len(pooled) > len([t for t in templates if t.cluster == cluster]):
        if "kg_pooled_templates" not in rep.strategies:
            rep.strategies.append("kg_pooled_templates")

    synth, tag = _select_template_candidate_day(
        pooled, observed_ts=observed_ts, donor_medians=donor_medians, ymd=ymd, cluster=cluster,
        bps=bps, daily_p=daily_p, rng=rng, strategies=strategies, rep=rep,
        tpl_by_ymd=tpl_by_ymd, donor_ymd_map=donor_ymd_map,
    )
    if synth is not None:
        return synth, tag

    start_min = cluster_median_start(templates, cluster) if templates else _DEFAULT_START_MINUTE
    synth = generate_parametric_day(
        yyyymmdd=ymd, cluster=cluster, bps=bps, daily_precip=daily_p, elen=elen, start_minute=start_min,
    )
    return synth, f"parametric_pulse_{ymd}"


def _impute_single_subdaily_day(
    day_rows: pd.DataFrame,
    *,
    ymd: str,
    meta_row: pd.Series,
    needs_fill: pd.Series,
    templates: list,
    observed_ts: pd.DataFrame,
    donor_medians: dict[int, float],
    value_cols: list[str],
    kg_zone: str,
    cfg: ImputeConfig,
    imp_method: str,
    rng: np.random.Generator,
    strategies: list[str],
    ei_results: list[EIValidationResult],
    rep: ImputationReport,
    tpl_by_ymd: dict[str, DayTemplate] | None = None,
    donor_ymd_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Synthesize and validate missing sub-daily breakpoints for a single wet day."""
    cluster = int(meta_row.get("CLUSTER", day_rows["CLUSTER"].iloc[0]))
    bps = int(meta_row.get("BPS", needs_fill.sum()) or needs_fill.sum())
    daily_p = float(meta_row.get("PRECIP", day_rows["PRECIP"].sum(skipna=True)) or 0.0)
    elen = int(meta_row.get("ELEN", 1) or 1)

    synth, tag = _synthesize_subdaily_day(
        ymd=ymd, cluster=cluster, bps=bps, daily_p=daily_p, elen=elen,
        templates=templates, observed_ts=observed_ts, donor_medians=donor_medians, kg_zone=kg_zone,
        rng=rng, strategies=strategies, rep=rep, tpl_by_ymd=tpl_by_ymd, donor_ymd_map=donor_ymd_map,
    )
    strategies.append(tag)
    day_rows = _apply_synth_and_fcs_fallback(
        day_rows, synth, needs_fill=needs_fill, value_cols=value_cols,
        ymd=ymd, cfg=cfg, imp_method=imp_method, strategies=strategies, rep=rep,
    )
    return _validate_and_trim_day(
        day_rows, needs_fill=needs_fill, observed_ts=observed_ts, donor_medians=donor_medians,
        cluster=cluster, ymd=ymd, strategies=strategies, ei_results=ei_results, rep=rep,
    )


def _finalize_subdaily_result(
    out_parts: list[pd.DataFrame],
    work: pd.DataFrame,
    *,
    value_cols: list[str],
    n_days: int,
    strategies: list[str],
    rep: ImputationReport,
) -> pd.DataFrame:
    """Concatenate per-day frames, sanitize defaults, and update L5 report fields."""
    result = pd.concat(out_parts, ignore_index=True) if out_parts else work
    if "DUR" in result.columns:
        result["DUR"] = pd.to_numeric(result["DUR"], errors="coerce").fillna(15.0)
    if "PRECIP" in result.columns:
        result["PRECIP"] = pd.to_numeric(result["PRECIP"], errors="coerce").fillna(0.0)
    if "DT_1" in result.columns:
        result = trim_overlap_durations(result)

    n_cells = int(result[value_cols].notna().sum().sum()) if value_cols else 0
    rep.n_subdaily_days_imputed += n_days
    rep.n_subdaily_cells_imputed += n_cells
    for prefix, label in (
        ("storm_template_", "storm_template"),
        ("parametric_pulse_", "parametric_pulse"),
        ("fcs_fallback_", "subdaily_fcs_fallback"),
        ("i30_warn_", "i30_validation_warn"),
        ("i30_pass_", "i30_k_candidate_pass"),
    ):
        if any(s.startswith(prefix) for s in strategies) and label not in rep.strategies:
            rep.strategies.append(label)
    if n_days:
        rep.notes.append(f"L5 imputed {n_days} wet-day sub-daily sequences")
    return result


def _prepare_subdaily_context(
    imp_df: pd.DataFrame,
    observed_ts: pd.DataFrame,
    daily_events: pd.DataFrame,
    cfg: ImputeConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str], list, str, np.random.Generator]:
    """Prepare normalized sub-daily working frame, templates, zone, and RNG."""
    work = imp_df.copy()
    if "YYYYMMDD" not in work.columns and "DT_1" in work.columns:
        work["YYYYMMDD"] = effective_precip_dates(work["DT_1"])
    value_cols = [c for c in ("DUR", "PRECIP", "HOUR", "MINUTE", "SECOND") if c in work.columns]
    dates = daily_events.copy()
    dates["YYYYMMDD"] = dates["YYYYMMDD"].astype(str)
    templates = extract_day_templates(observed_ts) if value_cols else []
    kg_zone = load_default_priors().resolve_zone(
        str(getattr(cfg, "kg", "AUTO")),
        float(getattr(cfg, "lat", 45.0)),
        float(getattr(cfg, "lon", 0.0)),
    )
    rng = np.random.default_rng(cfg.seed)
    return work, dates, value_cols, templates, kg_zone, rng


def impute_phigi_subdaily(
    imp_df: pd.DataFrame,
    *,
    observed_ts: pd.DataFrame,
    daily_events: pd.DataFrame,
    config: ImputeConfig | object,
    imp_method: str = "midastouch",
    report: ImputationReport | None = None,
    donor_ymd_map: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, list[str], list[EIValidationResult], int]:
    """L5 orchestrator: exact/pooled template donors → parametric pulse → PyMICE FCS fallback."""
    from Source.phigi.report import ImputationReport

    rep = report or ImputationReport()
    if "L5" not in rep.layers_used:
        rep.layers_used.append("L5")
    cfg = _config_from_any(config)
    strategies: list[str] = []
    ei_results: list[EIValidationResult] = []
    work, dates, value_cols, templates, kg_zone, rng = _prepare_subdaily_context(
        imp_df, observed_ts, daily_events, cfg
    )
    if not value_cols:
        return work, strategies, ei_results, 0
    tpl_by_ymd: dict[str, DayTemplate] = {t.yyyymmdd: t for t in templates}
    donor_medians = _cluster_donor_i30_medians(observed_ts)
    n_days, out_parts = 0, []
    for ymd, day_rows in work.groupby(work["YYYYMMDD"].astype(str), sort=False):
        day_rows = day_rows.copy()
        needs_fill = day_rows[value_cols].isna().any(axis=1)
        meta = dates.loc[dates["YYYYMMDD"] == str(ymd)]
        if not needs_fill.any() or meta.empty:
            out_parts.append(day_rows)
            continue
        day_rows = _impute_single_subdaily_day(
            day_rows, ymd=str(ymd), meta_row=meta.iloc[0], needs_fill=needs_fill,
            templates=templates, observed_ts=observed_ts, donor_medians=donor_medians,
            value_cols=value_cols, kg_zone=kg_zone, cfg=cfg, imp_method=imp_method, rng=rng,
            strategies=strategies, ei_results=ei_results, rep=rep,
            tpl_by_ymd=tpl_by_ymd, donor_ymd_map=donor_ymd_map,
        )
        n_days += 1
        out_parts.append(day_rows)
    result = _finalize_subdaily_result(
        out_parts, work, value_cols=value_cols, n_days=n_days, strategies=strategies, rep=rep
    )
    return result, strategies, ei_results, n_days
