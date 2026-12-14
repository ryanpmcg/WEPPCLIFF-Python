"""L4 hurdle precipitation: EVENT occurrence, wet amounts, dry-day enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from scipy.optimize import minimize
from scipy.special import expit

from Source.missing_precip import detect_missing_precip_months
from Source.phigi.dates import as_yyyymmdd_strings
from Source.phigi.holdout_metrics import event_brier_score, monthly_precip_mass_bias
from Source.phigi.l0_astronomy import clear_sky_series_langleys
from Source.phigi.l3_tau import compute_tau, meteorological_season

if TYPE_CHECKING:
    from Source.config import WeppcliffConfig
    from Source.phigi.report import ImputationReport

_DEFAULT_WET_RATE = 0.15
_MIN_DONORS = 3


@dataclass
class PrecipConstraints:
    """Dry-month constraints from calendar-month gap detection."""

    force_dry: NDArray[np.bool_]
    dry_clusters: set[float]
    missing_months: list[int]
    dry_calendar_months: set[int] | None = None
    expected_dry_run: int = 0


def _seasons_for_dates(dates: NDArray[np.str_], lat_deg: float) -> NDArray[np.int_]:
    ymd = as_yyyymmdd_strings(dates)
    months = np.array([int(d[4:6]) if len(d) >= 6 else 1 for d in ymd], dtype=int)
    return np.array([meteorological_season(m, lat_deg) for m in months], dtype=int)


def compute_precip_constraints(
    yyyymmdd: NDArray[np.str_],
    cluster: NDArray[np.float64],
    event: NDArray[np.float64],
) -> PrecipConstraints:
    """Calendar-month gap vs dry detection; CLUSTER is not used as a cutoff."""
    del cluster
    dates = as_yyyymmdd_strings(yyyymmdd)
    evt = np.asarray(event, dtype=np.float64)
    scan = detect_missing_precip_months(dates, evt)
    yyyymm = np.zeros(len(dates), dtype=np.int64)
    for i, d in enumerate(dates):
        if isinstance(d, str) and len(d) >= 6 and d[:6].isdigit():
            yyyymm[i] = int(d[:6])
    force_dry = np.isin(yyyymm, scan.force_dry_months) if scan.force_dry_months else np.zeros(
        len(dates), dtype=bool
    )
    return PrecipConstraints(
        force_dry=force_dry,
        dry_clusters=set(),
        missing_months=list(scan.missing_months),
        dry_calendar_months=set(scan.dry_calendar_months),
        expected_dry_run=int(scan.expected_dry_run),
    )


def _month_wet_rate(
    event: NDArray[np.float64],
    months: NDArray[np.int_],
    *,
    month: int,
) -> float:
    loc = np.isfinite(event) & (months == month)
    if int(loc.sum()) < _MIN_DONORS:
        loc = np.isfinite(event)
    if not loc.any():
        return _DEFAULT_WET_RATE
    return float(np.mean(event[loc] == 1))


def _months_from_dates(dates: NDArray[np.str_]) -> NDArray[np.int_]:
    out = np.ones(len(dates), dtype=int)
    for i, d in enumerate(dates):
        if isinstance(d, str) and len(d) >= 6 and d[4:6].isdigit():
            moy = int(d[4:6])
            if 1 <= moy <= 12:
                out[i] = moy
    return out


def _wet_probability(
    *,
    base_rate: float,
    tau: float,
    prev_wet: bool,
) -> float:
    """P(wet): empirical rate scaled by cloudiness (low τ) and persistence."""
    tau_adj = float(np.clip(1.15 - tau, 0.55, 1.45)) if np.isfinite(tau) else 1.0
    p = base_rate * tau_adj
    if prev_wet:
        p *= 1.2
    return float(np.clip(p, 0.02, 0.95))


def _fit_logistic_wet_coeffs(
    event: NDArray[np.float64],
    tau: NDArray[np.float64],
    months: NDArray[np.int_],
    prev_wet: NDArray[np.bool_],
) -> NDArray[np.float64] | None:
    """Fit intercept + τ + persistence + month intercepts for EVENT occurrence."""
    y = np.asarray(event, dtype=np.float64)
    m = np.isfinite(y) & np.isfinite(tau)
    if int(m.sum()) < 30:
        return None

    month_dummies = np.column_stack([(months == mo).astype(float) for mo in range(2, 13)])
    x = np.column_stack(
        [
            np.ones(int(m.sum())),
            tau[m],
            prev_wet[m].astype(float),
            month_dummies[m],
        ]
    )
    target = y[m]

    def nll(beta: NDArray[np.float64]) -> float:
        p = expit(x @ beta)
        p = np.clip(p, 1e-6, 1.0 - 1e-6)
        return float(-np.sum(target * np.log(p) + (1.0 - target) * np.log(1.0 - p)))

    beta0 = np.zeros(x.shape[1], dtype=np.float64)
    result = minimize(nll, beta0, method="L-BFGS-B")
    if not result.success:
        return None
    return np.asarray(result.x, dtype=np.float64)


def _logistic_wet_probability(
    *,
    coeffs: NDArray[np.float64],
    tau: float,
    month: int,
    prev_wet: bool,
) -> float:
    month_vec = np.array([float(month == mo) for mo in range(2, 13)], dtype=np.float64)
    x = np.array(
        [1.0, float(tau) if np.isfinite(tau) else 0.5, float(prev_wet), *month_vec]
    )
    return float(np.clip(expit(coeffs @ x), 0.02, 0.95))


def _lognormal_mean(values: NDArray[np.float64]) -> float:
    """Mean of a lognormal fit to positive donor amounts."""
    pos = values[np.isfinite(values) & (values > 0)]
    if len(pos) < 3:
        return float("nan")
    logv = np.log(pos)
    mu = float(np.mean(logv))
    sigma = float(max(np.std(logv), 1e-3))
    exponent = mu + 0.5 * sigma * sigma
    if exponent > 700.0:
        return float(np.mean(pos))
    est = float(np.exp(exponent))
    max_obs = float(np.max(pos))
    if not np.isfinite(est) or est > max_obs:
        return float(np.mean(pos))
    return est


def _gamma_mean(values: NDArray[np.float64]) -> float:
    """Method-of-moments gamma mean for positive donor amounts."""
    pos = values[np.isfinite(values) & (values > 0)]
    if len(pos) < 3:
        return float("nan")
    mean = float(np.mean(pos))
    var = float(np.var(pos))
    if var <= 1e-9:
        return mean
    shape = (mean * mean) / var
    scale = var / mean
    return float(shape * scale)


def _prepare_event_inputs(
    out: pd.DataFrame,
    yyyymmdd: pd.Series | NDArray[np.str_],
    *,
    lat_deg: float,
    elev_m: float,
) -> tuple[
    NDArray[np.str_],
    NDArray[np.float64],
    NDArray[np.int_],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.bool_],
]:
    """Extract aligned dates, clusters, months, EVENT, τ, and prev-day wet flags."""
    dates = as_yyyymmdd_strings(yyyymmdd)
    clusters = pd.to_numeric(out["CLUSTER"], errors="coerce").to_numpy(dtype=np.float64)
    months = _months_from_dates(dates)
    event = pd.to_numeric(out["EVENT"], errors="coerce").to_numpy(dtype=np.float64, copy=True)
    r_cs = clear_sky_series_langleys(dates.tolist(), lat_deg=lat_deg, elev_m=elev_m)
    so_rad = pd.to_numeric(out.get("SO_RAD"), errors="coerce").to_numpy(dtype=np.float64)
    tau = compute_tau(so_rad, r_cs)
    prev_wet_arr = np.zeros(len(event), dtype=bool)
    prev_wet_arr[1:] = event[:-1] == 1
    return dates, clusters, months, event, tau, prev_wet_arr


def _calibrate_month_probs(
    probs: NDArray[np.float64],
    target_rate: float,
) -> NDArray[np.float64]:
    """Shift log-odds by a constant so mean predicted probability matches ``target_rate``."""
    p = np.clip(probs, 0.005, 0.995)
    if len(p) == 1 and 0.005 < target_rate < 0.995:
        return np.array([float(np.clip(target_rate, 0.005, 0.98))], dtype=np.float64)
    if len(p) < 2 or not (0.005 < target_rate < 0.995):
        return np.clip(p, 0.005, 0.98)
    logits = np.log(p / (1.0 - p))
    lo, hi = -8.0, 8.0
    for _ in range(25):
        mid = 0.5 * (lo + hi)
        if float(np.mean(expit(logits + mid))) < target_rate:
            lo = mid
        else:
            hi = mid
    return np.clip(expit(logits + 0.5 * (lo + hi)), 0.005, 0.98)


def _expected_wet_prob_day(
    *,
    event: NDArray[np.float64],
    months: NDArray[np.int_],
    month: int,
    tau_val: float,
    prev_p: float,
    logistic_coeffs: NDArray[np.float64] | None,
) -> float:
    """Compute marginal P(wet) mixing prev_wet=0 and prev_wet=1 by running ``prev_p``."""
    if logistic_coeffs is not None:
        p0 = _logistic_wet_probability(coeffs=logistic_coeffs, tau=tau_val, month=month, prev_wet=False)
        p1 = _logistic_wet_probability(coeffs=logistic_coeffs, tau=tau_val, month=month, prev_wet=True)
    else:
        base = _month_wet_rate(event, months, month=month)
        p0 = _wet_probability(base_rate=base, tau=tau_val, prev_wet=False)
        p1 = _wet_probability(base_rate=base, tau=tau_val, prev_wet=True)
    return float(np.clip((1.0 - prev_p) * p0 + prev_p * p1, 0.01, 0.99))


def _sample_missing_events(
    event: NDArray[np.float64],
    *,
    need: NDArray[np.bool_],
    months: NDArray[np.int_],
    tau: NDArray[np.float64],
    prev_wet_arr: NDArray[np.bool_],
    cons: PrecipConstraints,
    logistic_coeffs: NDArray[np.float64] | None,
    gen: np.random.Generator,
) -> int:
    """Fill missing EVENT indicators via running-persistence expectation & month calibration."""
    del prev_wet_arr
    n = len(event)
    raw_p = np.full(n, np.nan, dtype=np.float64)
    run_p = np.zeros(n, dtype=np.float64)
    n_filled = 0
    for idx in range(n):
        if not need[idx]:
            run_p[idx] = float(event[idx] == 1.0)
            continue
        if idx < len(cons.force_dry) and cons.force_dry[idx]:
            event[idx] = 0.0
            run_p[idx] = 0.0
            n_filled += 1
            continue
        prev_p = run_p[idx - 1] if idx > 0 else 0.0
        raw_p[idx] = _expected_wet_prob_day(
            event=event, months=months, month=int(months[idx]),
            tau_val=float(tau[idx]), prev_p=prev_p, logistic_coeffs=logistic_coeffs,
        )
        run_p[idx] = raw_p[idx]

    for mo in np.unique(months[np.isfinite(raw_p)]):
        idxs = np.where(np.isfinite(raw_p) & (months == mo))[0]
        target_rate = _month_wet_rate(event, months, month=int(mo))
        cal_p = _calibrate_month_probs(raw_p[idxs], target_rate)
        for idx, prob in zip(idxs, cal_p, strict=True):
            event[idx] = 1.0 if gen.random() < float(prob) else 0.0
            n_filled += 1
    return n_filled


def impute_event_occurrence(
    dly_var_df: pd.DataFrame,
    yyyymmdd: pd.Series | NDArray[np.str_],
    *,
    lat_deg: float,
    elev_m: float,
    constraints: PrecipConstraints | None = None,
    report: ImputationReport | None = None,
    rng: np.random.Generator | None = None,
) -> pd.DataFrame:
    """L4.1/4.2: logistic EVENT imputation with month intercepts; dry months stay 0."""
    from Source.phigi.report import ImputationReport

    rep = report or ImputationReport()
    if "L4" not in rep.layers_used:
        rep.layers_used.append("L4")

    out = dly_var_df.copy()
    gen = rng or np.random.default_rng(42)
    dates, clusters, months, event, tau, prev_wet_arr = _prepare_event_inputs(
        out, yyyymmdd, lat_deg=lat_deg, elev_m=elev_m
    )
    cons = constraints or compute_precip_constraints(dates, clusters, event)
    logistic_coeffs = _fit_logistic_wet_coeffs(event, tau, months, prev_wet_arr)
    if logistic_coeffs is not None and "logistic_event" not in rep.strategies:
        rep.strategies.append("logistic_event")

    n_filled = _sample_missing_events(
        event,
        need=~np.isfinite(event),
        months=months,
        tau=tau,
        prev_wet_arr=prev_wet_arr,
        cons=cons,
        logistic_coeffs=logistic_coeffs,
        gen=gen,
    )
    out["EVENT"] = event
    rep.n_event_imputed += n_filled
    if n_filled and "hurdle_event" not in rep.strategies:
        rep.strategies.append("hurdle_event")
    if cons.missing_months:
        rep.notes.append(f"L4 month-of-year gap months: {len(cons.missing_months)}")
    if cons.dry_calendar_months:
        rep.notes.append(
            f"L4 climatological dry months: {sorted(cons.dry_calendar_months)}"
        )
    return out


def enforce_dry_days(
    dly_var_df: pd.DataFrame,
    dly_pcp_df: pd.DataFrame,
    *,
    report: ImputationReport | None = None,
) -> pd.DataFrame:
    """L4.5: zero BPS/ELEN/PRECIP on dry days (EVENT=0)."""
    from Source.phigi.report import ImputationReport

    rep = report or ImputationReport()
    out = dly_pcp_df.copy()
    event = pd.to_numeric(dly_var_df["EVENT"], errors="coerce").to_numpy(dtype=np.float64)
    dry = event == 0
    if not dry.any():
        return out

    n_enforced = 0
    for col in ("BPS", "ELEN", "PRECIP"):
        if col not in out.columns:
            continue
        orig = pd.to_numeric(out[col], errors="coerce").to_numpy(dtype=np.float64, copy=True)
        observed_positive = orig > 0
        to_zero = dry & ~observed_positive
        n_enforced = max(n_enforced, int(to_zero.sum()))
        orig[to_zero] = 0.0
        out[col] = orig

    rep.n_dry_days_enforced += n_enforced
    if "dry_day_enforcement" not in rep.strategies:
        rep.strategies.append("dry_day_enforcement")
    return out


def _cluster_donor_stat(
    values: NDArray[np.float64],
    clusters: NDArray[np.float64],
    seasons: NDArray[np.int_],
    *,
    cid: float,
    season: int,
    positive_only: bool = False,
    use_median: bool = False,
) -> float:
    loc = np.isfinite(values) & (clusters == cid) & (seasons == season)
    if positive_only:
        loc &= values > 0
    if int(loc.sum()) < _MIN_DONORS:
        loc = np.isfinite(values) & (seasons == season)
        if positive_only:
            loc &= values > 0
    if not loc.any():
        return float("nan")
    subset = values[loc]
    return float(np.median(subset) if use_median else np.mean(subset))


def _fill_wet_precip_value(
    orig: NDArray[np.float64],
    clusters: NDArray[np.float64],
    seasons: NDArray[np.int_],
    *,
    idx: int,
) -> float:
    """Estimate positive wet-day PRECIP from cluster×season or season donors."""
    season = int(seasons[idx])
    loc = np.isfinite(orig) & (clusters == clusters[idx]) & (seasons == season) & (orig > 0)
    if int(loc.sum()) < _MIN_DONORS:
        loc = np.isfinite(orig) & (seasons == season) & (orig > 0)
    if not loc.any():
        return float("nan")
    fill = _lognormal_mean(orig[loc])
    if not np.isfinite(fill):
        fill = _gamma_mean(orig[loc])
    return max(fill, 0.01) if np.isfinite(fill) else float("nan")


def _impute_wet_column(
    out: pd.DataFrame,
    col: str,
    *,
    clusters: NDArray[np.float64],
    seasons: NDArray[np.int_],
    positive: bool,
    median: bool,
    rep: ImputationReport,
) -> int:
    """Impute missing entries of one wet-event column (PRECIP, BPS, or ELEN)."""
    orig = pd.to_numeric(out[col], errors="coerce").to_numpy(dtype=np.float64, copy=True)
    vals = orig.copy()
    need = ~np.isfinite(orig)
    if col == "BPS":
        need |= orig <= 0
    n_filled = 0
    for idx in np.where(need)[0]:
        if col == "PRECIP":
            fill = _fill_wet_precip_value(orig, clusters, seasons, idx=int(idx))
        else:
            fill = _cluster_donor_stat(
                orig,
                clusters,
                seasons,
                cid=clusters[idx],
                season=int(seasons[idx]),
                positive_only=positive,
                use_median=median,
            )
        if not np.isfinite(fill):
            fill = 1.0 if col in ("BPS", "ELEN") else 0.1
            rep.mark_low_confidence(f"L4 default fallback for {col}")
        vals[idx] = fill
        n_filled += 1
    out[col] = vals
    return n_filled


def _doys_from_dates(dates: NDArray[np.str_]) -> NDArray[np.int_]:
    """Convert YYYYMMDD strings to 1..366 day-of-year integers."""
    parsed = pd.to_datetime(pd.Series(dates), format="%Y%m%d", errors="coerce")
    return parsed.dt.day_of_year.fillna(180).to_numpy(dtype=int)


def _doy_window_pool(
    complete_idxs: NDArray[np.int_],
    doys: NDArray[np.int_],
    seasons: NDArray[np.int_],
    *,
    target_doy: int,
    target_season: int,
    used: set[int],
    window: int = 45,
) -> NDArray[np.int_]:
    """Select observed wet donors within ±window circular DOY (fallback: season → all)."""
    diff = np.abs(doys[complete_idxs] - target_doy)
    circ = np.minimum(diff, 365 - diff)
    pool = complete_idxs[circ <= window]
    if len(pool) < 5:
        seas_pool = complete_idxs[seasons[complete_idxs] == target_season]
        pool = seas_pool if len(seas_pool) >= _MIN_DONORS else complete_idxs
    if used and len(used) < len(pool):
        avail = np.array([int(j) for j in pool if int(j) not in used], dtype=int)
        if len(avail) >= _MIN_DONORS:
            pool = avail
    return pool


def _apply_seasonal_eb_scale(
    vals_precip: NDArray[np.float64],
    orig_precip: NDArray[np.float64],
    s_need: NDArray[np.int_],
    s_pool: NDArray[np.int_],
) -> None:
    """Softly align imputed seasonal wet-day mean toward observed seasonal mean."""
    if len(s_need) < 4 or len(s_pool) < 5:
        return
    obs_mean = float(np.mean(orig_precip[s_pool]))
    imp_vals = vals_precip[s_need]
    imp_mean = float(np.mean(imp_vals))
    if np.isfinite(obs_mean) and imp_mean > 1e-6:
        scale = float(np.clip(obs_mean / imp_mean, 0.85, 1.18))
        lo = float(np.min(orig_precip[s_pool]))
        hi = float(np.max(orig_precip[s_pool]))
        vals_precip[s_need] = np.clip(imp_vals * scale, lo, hi)


def _complete_and_needed_wet_masks(
    orig: dict[str, NDArray[np.float64]],
) -> tuple[NDArray[np.int_], NDArray[np.int_]]:
    """Return index arrays of complete wet donors and rows needing wet-event imputation."""
    complete = np.isfinite(orig["PRECIP"]) & (orig["PRECIP"] > 0)
    need = ~np.isfinite(orig["PRECIP"])
    if "BPS" in orig:
        complete &= np.isfinite(orig["BPS"]) & (orig["BPS"] > 0)
        need |= (~np.isfinite(orig["BPS"])) | (orig["BPS"] <= 0)
    if "ELEN" in orig:
        complete &= np.isfinite(orig["ELEN"]) & (orig["ELEN"] > 0)
        need |= ~np.isfinite(orig["ELEN"])
    return np.where(complete)[0], np.where(need)[0]


def _sample_joint_wet_donors(
    out: pd.DataFrame,
    *,
    clusters: NDArray[np.float64],
    seasons: NDArray[np.int_],
    gen: np.random.Generator,
    donor_ymd_out: dict[str, str] | None = None,
) -> int:
    """Season-stratified quantile resampling of (PRECIP, BPS, ELEN) from DOY-window donors."""
    del clusters
    cols = [c for c in ("PRECIP", "BPS", "ELEN") if c in out.columns]
    if "PRECIP" not in cols:
        return 0
    orig = {c: pd.to_numeric(out[c], errors="coerce").to_numpy(dtype=np.float64, copy=True) for c in cols}
    vals = {c: arr.copy() for c, arr in orig.items()}
    complete_idxs, need_idxs = _complete_and_needed_wet_masks(orig)
    if len(complete_idxs) < _MIN_DONORS or len(need_idxs) == 0:
        return 0

    dates = as_yyyymmdd_strings(out["YYYYMMDD"])
    doys = _doys_from_dates(dates)
    n_filled = 0
    for seas in np.unique(seasons[need_idxs]):
        s_need = need_idxs[seasons[need_idxs] == seas]
        s_pool = complete_idxs[seasons[complete_idxs] == seas]
        if len(s_pool) < _MIN_DONORS:
            s_pool = complete_idxs
        q_targets = (np.arange(len(s_need), dtype=float) + gen.random(len(s_need))) / float(len(s_need))
        gen.shuffle(q_targets)
        used: set[int] = set()
        for idx, qk in zip(s_need, q_targets, strict=True):
            pool = _doy_window_pool(
                complete_idxs, doys, seasons, target_doy=int(doys[idx]), target_season=int(seas), used=used,
            )
            ordered = pool[np.argsort(orig["PRECIP"][pool])]
            donor = int(ordered[min(len(ordered) - 1, int(qk * len(ordered)))])
            used.add(donor)
            for c in cols:
                if not np.isfinite(orig[c][idx]) or (c == "BPS" and orig[c][idx] <= 0):
                    vals[c][idx] = orig[c][donor]
                    n_filled += 1
            if donor_ymd_out is not None:
                donor_ymd_out[str(dates[idx])] = str(dates[donor])
        _apply_seasonal_eb_scale(vals["PRECIP"], orig["PRECIP"], s_need, s_pool)

    for c in cols:
        out[c] = vals[c]
    return n_filled


def impute_wet_event_characteristics(
    dly_eve_df: pd.DataFrame,
    *,
    lat_deg: float,
    report: ImputationReport | None = None,
    rng: np.random.Generator | None = None,
    donor_ymd_out: dict[str, str] | None = None,
) -> pd.DataFrame:
    """
    L4.3/4.4: fill BPS, ELEN, PRECIP on wet-event rows from DOY-window/seasonal donors.

    Uses season-stratified quantile resampling without replacement (avoiding L2 cluster
    variance shrinkage) with soft seasonal empirical-Bayes mass calibration, and records
    exact donor dates in ``donor_ymd_out`` for direct L4→L5 storm-template linkage.
    """
    from Source.phigi.report import ImputationReport

    rep = report or ImputationReport()
    if "L4" not in rep.layers_used:
        rep.layers_used.append("L4")

    out = dly_eve_df.copy()
    if "YYYYMMDD" not in out.columns or "CLUSTER" not in out.columns:
        return out

    dates = as_yyyymmdd_strings(out["YYYYMMDD"])
    seasons = _seasons_for_dates(dates, lat_deg)
    clusters = pd.to_numeric(out["CLUSTER"], errors="coerce").to_numpy(dtype=np.float64)
    gen = rng or np.random.default_rng(42)
    n_filled = _sample_joint_wet_donors(
        out, clusters=clusters, seasons=seasons, gen=gen, donor_ymd_out=donor_ymd_out,
    )

    for col, positive, median in (
        ("PRECIP", True, False),
        ("BPS", False, True),
        ("ELEN", False, True),
    ):
        if col not in out.columns:
            continue
        n_filled += _impute_wet_column(
            out, col, clusters=clusters, seasons=seasons, positive=positive, median=median, rep=rep
        )

    rep.n_wet_event_imputed += n_filled
    if n_filled and "hurdle_wet_amount" not in rep.strategies:
        rep.strategies.append("hurdle_wet_amount")
    if n_filled and "joint_wet_donor" not in rep.strategies:
        rep.strategies.append("joint_wet_donor")
    return out


def score_precip_holdout(
    *,
    dates: NDArray[np.str_],
    actual_event: NDArray[np.float64],
    predicted_event: NDArray[np.float64],
    predicted_prob: NDArray[np.float64],
    actual_precip: NDArray[np.float64],
    predicted_precip: NDArray[np.float64],
    holdout_mask: NDArray[np.bool_],
) -> dict[str, float]:
    """L4 verification gate metrics on a masked hold-out set."""
    mask = np.asarray(holdout_mask, dtype=bool)
    return {
        "event_brier": event_brier_score(actual_event, predicted_prob, mask=mask),
        "monthly_precip_mass_bias": monthly_precip_mass_bias(
            dates, actual_precip, predicted_precip, mask=mask
        ),
        "event_accuracy": float(
            np.mean(
                np.asarray(predicted_event)[mask] == np.asarray(actual_event)[mask]
            )
        )
        if mask.any()
        else float("nan"),
    }


def impute_precip_hurdle(
    dly_var_df: pd.DataFrame,
    dly_pcp_df: pd.DataFrame,
    yyyymmdd: pd.Series | NDArray[np.str_],
    *,
    lat_deg: float,
    elev_m: float,
    config: WeppcliffConfig,
    constraints: PrecipConstraints | None = None,
    report: ImputationReport | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    L4 orchestrator: EVENT hurdle → dry-day enforcement on daily precip columns.

    Wet-event BPS/ELEN/PRECIP are filled later via :func:`impute_wet_event_characteristics`.
    """
    from Source.phigi.report import ImputationReport

    rep = report or ImputationReport(gf=str(config.gf))
    dates = as_yyyymmdd_strings(yyyymmdd)
    clusters = pd.to_numeric(dly_var_df["CLUSTER"], errors="coerce").to_numpy(dtype=np.float64)
    event = pd.to_numeric(dly_var_df["EVENT"], errors="coerce").to_numpy(dtype=np.float64)
    cons = constraints or compute_precip_constraints(dates, clusters, event)

    var_out = impute_event_occurrence(
        dly_var_df,
        yyyymmdd,
        lat_deg=lat_deg,
        elev_m=elev_m,
        constraints=cons,
        report=rep,
        rng=np.random.default_rng(int(getattr(config, "seed", 42)) + 2),
    )
    pcp_out = enforce_dry_days(var_out, dly_pcp_df, report=rep)
    rep.notes.append("L4 precip hurdle: EVENT → dry-day enforcement")
    return var_out, pcp_out
