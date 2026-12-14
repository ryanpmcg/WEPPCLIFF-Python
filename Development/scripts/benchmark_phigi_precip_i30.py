"""Ablation benchmark of 8 targeted PHIGI L4/L5 precip mass & I30 variants across US stations."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.special import expit  # noqa: E402

import Source.phigi.l4_precip_hurdle as l4_mod  # noqa: E402
import Source.phigi.l5_storm_generator as l5_mod  # noqa: E402
import Source.phigi.pipeline as pipe_mod  # noqa: E402
import Source.weppcliff_impute.overlap as ov_mod  # noqa: E402
from Source.config import WeppcliffConfig, set_config  # noqa: E402
from Source.phigi.dates import as_yyyymmdd_strings  # noqa: E402
from Source.phigi.fair_compare import (  # noqa: E402
    CompareScenario,
    _group_precip_by_day,
    apply_holdout_plan,
    build_holdout_plan,
    build_pre_gapfill_data,
    capture_truth_snapshot,
    deep_copy_data,
    run_gapfill_engine,
    score_engine,
)
from Source.weppcliff_impute.ei_validate import i30_proxy  # noqa: E402
from Source.weppcliff_impute.storm_template import (  # noqa: E402
    DayTemplate,
    apply_template_to_day,
)

ALL_VARIANTS = (
    "v0_phigi_base",
    "v1_mice_base",
    "v2_season_pool",
    "v3_exact_donor_link",
    "v4_stratified_q",
    "v5_markov_cal",
    "v6_strat_noreplace",
    "v7_mass_eb_scale",
    "v8_clean_no_eb",
    "v8_clean_with_eb",
)
KOPPEN_GROUPS = ("A", "B", "C", "D")
_RUN_STATE: dict[str, Any] = {}


def _doy_from_ymd(ymd: str) -> int:
    try:
        return datetime.strptime(str(ymd)[:8], "%Y%m%d").timetuple().tm_yday
    except ValueError:
        return 180


def _doy_dist(d1: int, d2: int) -> int:
    diff = abs(d1 - d2)
    return min(diff, 365 - diff)


def _select_stratified_stations(manifest_path: Path, max_stations: int) -> list[dict[str, Any]]:
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_group: dict[str, list[dict[str, Any]]] = {g: [] for g in KOPPEN_GROUPS}
    for entry in raw:
        g = str(entry.get("koppen_group", ""))
        if g in by_group:
            by_group[g].append(entry)
    for g in by_group:
        by_group[g].sort(key=lambda s: str(s.get("station_key", "")))

    quotas = {"A": 6, "B": 10, "C": 12, "D": 12}
    if max_stations != 40:
        scale = max_stations / 40.0
        quotas = {g: max(1, int(round(q * scale))) for g, q in quotas.items()}
    picked: list[dict[str, Any]] = []
    for g in KOPPEN_GROUPS:
        pool = by_group[g]
        want = min(len(pool), quotas[g])
        if want <= 0:
            continue
        idxs = np.linspace(0, len(pool) - 1, want, dtype=int)
        picked.extend(pool[int(i)] for i in sorted(set(idxs.tolist())))

    if len(picked) < max_stations:
        seen = {str(s["station_key"]) for s in picked}
        for g in ("C", "D", "B", "A"):
            for s in by_group[g]:
                if len(picked) >= max_stations:
                    break
                if str(s["station_key"]) not in seen:
                    picked.append(s)
                    seen.add(str(s["station_key"]))
    return picked[:max_stations]


def _make_cfg(csv_path: Path, gf: str) -> WeppcliffConfig:
    return WeppcliffConfig.from_args(
        ["-d", str(csv_path.parent), "-f", csv_path.name, "-la", "y", "-u", "m", "-id", "-pm", "-st", "-gf", gf]
    )


def _build_doy_pool(
    complete_idxs: np.ndarray,
    doys: np.ndarray,
    seasons: np.ndarray,
    target_doy: int,
    target_season: int,
    window: int = 45,
) -> np.ndarray:
    if len(complete_idxs) == 0:
        return complete_idxs
    dists = np.array([_doy_dist(int(doys[i]), target_doy) for i in complete_idxs], dtype=int)
    in_win = complete_idxs[dists <= window]
    if len(in_win) >= 5:
        return in_win
    in_seas = complete_idxs[seasons[complete_idxs] == target_season]
    if len(in_seas) >= 3:
        return in_seas
    return complete_idxs


def _patched_resolve_day_endstamped(day_df: pd.DataFrame, *, min_gap_min: float = 0.5) -> pd.DataFrame:
    """End-stamped WEPPCLIFF overlap resolution: require DT_1[i] - DT_1[i-1] >= DUR[i]."""
    del min_gap_min
    if len(day_df) <= 1:
        return day_df
    out = day_df.sort_values("DT_1").reset_index(drop=True).copy()
    starts = pd.to_datetime(out["DT_1"])
    durs = np.nan_to_num(out["DUR"].astype(float).to_numpy(), nan=15.0)
    day_start = starts.iloc[0].normalize()
    day_end = day_start + pd.Timedelta(hours=23, minutes=59, seconds=59)

    new_starts = [starts.iloc[0].round("s")]
    for i in range(1, len(out)):
        sep_min = max(float(durs[i]), 1.0 / 60.0)
        min_next = new_starts[-1] + pd.Timedelta(minutes=sep_min)
        desired = starts.iloc[i].round("s")
        if desired < min_next:
            desired = min_next.ceil("s")
        new_starts.append(desired)

    new_starts, trimmed_durs = ov_mod._fit_starts_within_day(new_starts, durs, day_start, day_end)
    if trimmed_durs is not None:
        out["DUR"] = trimmed_durs
    out["DT_1"] = new_starts
    if "HOUR" in out.columns:
        out["HOUR"] = out["DT_1"].dt.hour
        out["MINUTE"] = out["DT_1"].dt.minute
        out["SECOND"] = out["DT_1"].dt.second
    return out


def _make_wet_sampler(
    *,
    link_donor: bool,
    stratified_q: bool,
    no_replace: bool,
    eb_mass_scale: bool,
):
    def _sample_joint(
        out: pd.DataFrame,
        *,
        clusters: np.ndarray,
        seasons: np.ndarray,
        gen: np.random.Generator,
    ) -> int:
        del clusters
        cols = [c for c in ("PRECIP", "BPS", "ELEN") if c in out.columns]
        if "PRECIP" not in cols:
            return 0
        dates = as_yyyymmdd_strings(out["YYYYMMDD"])
        doys = np.array([_doy_from_ymd(str(d)) for d in dates], dtype=int)
        orig = {c: pd.to_numeric(out[c], errors="coerce").to_numpy(dtype=np.float64, copy=True) for c in cols}
        vals = {c: arr.copy() for c, arr in orig.items()}
        complete = np.isfinite(orig["PRECIP"]) & (orig["PRECIP"] > 0)
        if "BPS" in orig:
            complete &= np.isfinite(orig["BPS"]) & (orig["BPS"] > 0)
        if "ELEN" in orig:
            complete &= np.isfinite(orig["ELEN"]) & (orig["ELEN"] > 0)
        complete_idxs = np.where(complete)[0]
        if len(complete_idxs) == 0:
            return 0

        need = ~np.isfinite(orig["PRECIP"])
        if "BPS" in orig:
            need |= (~np.isfinite(orig["BPS"])) | (orig["BPS"] <= 0)
        if "ELEN" in orig:
            need |= ~np.isfinite(orig["ELEN"])
        need_idxs = np.where(need)[0]
        if len(need_idxs) == 0:
            return 0

        donor_map: dict[str, str] = _RUN_STATE.setdefault("donor_ymd", {})
        n_filled = 0

        def _assign(idx: int, donor: int) -> None:
            nonlocal n_filled
            for c in cols:
                if not np.isfinite(orig[c][idx]) or (c == "BPS" and orig[c][idx] <= 0):
                    vals[c][idx] = orig[c][donor]
                    n_filled += 1
            if link_donor:
                donor_map[str(dates[idx])] = str(dates[donor])

        if not stratified_q:
            for idx in need_idxs:
                pool = _build_doy_pool(complete_idxs, doys, seasons, int(doys[idx]), int(seasons[idx]))
                if len(pool) == 0:
                    continue
                _assign(int(idx), int(gen.choice(pool)))
        else:
            for seas in np.unique(seasons[need_idxs]):
                s_need = need_idxs[seasons[need_idxs] == seas]
                s_pool = complete_idxs[seasons[complete_idxs] == seas]
                if len(s_pool) < 3:
                    s_pool = complete_idxs

                m = len(s_need)
                q_targets = (np.arange(m, dtype=float) + gen.random(m)) / float(m)
                gen.shuffle(q_targets)
                used_donors: set[int] = set()
                for idx, qk in zip(s_need, q_targets, strict=True):
                    pool = _build_doy_pool(complete_idxs, doys, seasons, int(doys[idx]), int(seas))
                    if no_replace and len(used_donors) < len(pool):
                        avail = np.array([j for j in pool if int(j) not in used_donors], dtype=int)
                        if len(avail) >= 3:
                            pool = avail
                    pool_sorted = pool[np.argsort(orig["PRECIP"][pool])]
                    pick = int(pool_sorted[min(len(pool_sorted) - 1, int(qk * len(pool_sorted)))])
                    used_donors.add(pick)
                    _assign(int(idx), pick)

                if eb_mass_scale and len(s_need) >= 4 and len(s_pool) >= 5:
                    obs_mean = float(np.mean(orig["PRECIP"][s_pool]))
                    imp_vals = vals["PRECIP"][s_need]
                    imp_mean = float(np.mean(imp_vals))
                    if np.isfinite(obs_mean) and imp_mean > 1e-6:
                        scale = float(np.clip(obs_mean / imp_mean, 0.85, 1.18))
                        vals["PRECIP"][s_need] = imp_vals * scale

        for c in cols:
            out[c] = vals[c]
        return n_filled

    return _sample_joint


def _patched_sample_missing_events_markov(
    event: np.ndarray,
    *,
    need: np.ndarray,
    months: np.ndarray,
    tau: np.ndarray,
    prev_wet_arr: np.ndarray,
    cons: Any,
    logistic_coeffs: np.ndarray | None,
    gen: np.random.Generator,
) -> int:
    """Sequential Markov EVENT sampling with full monthly calibration & stratified counts."""
    del prev_wet_arr
    n = len(event)
    obs_mask = np.isfinite(event)
    raw_p = np.full(n, np.nan, dtype=np.float64)
    n_filled = 0

    # Pass 1: propagate running expected wet probability for prev_wet across multi-day gaps.
    run_p = np.zeros(n, dtype=np.float64)
    for i in range(n):
        if obs_mask[i]:
            run_p[i] = float(event[i] == 1.0)
            continue
        if i < len(cons.force_dry) and cons.force_dry[i]:
            event[i] = 0.0
            run_p[i] = 0.0
            n_filled += 1
            continue
        prev_p = run_p[i - 1] if i > 0 else 0.0
        mo = int(months[i])
        if logistic_coeffs is not None:
            p0 = l4_mod._logistic_wet_probability(coeffs=logistic_coeffs, tau=float(tau[i]), month=mo, prev_wet=False)
            p1 = l4_mod._logistic_wet_probability(coeffs=logistic_coeffs, tau=float(tau[i]), month=mo, prev_wet=True)
            p = (1.0 - prev_p) * p0 + prev_p * p1
        else:
            base = l4_mod._month_wet_rate(event, months, month=mo)
            p0 = l4_mod._wet_probability(base_rate=base, tau=float(tau[i]), prev_wet=False)
            p1 = l4_mod._wet_probability(base_rate=base, tau=float(tau[i]), prev_wet=True)
            p = (1.0 - prev_p) * p0 + prev_p * p1
        raw_p[i] = float(np.clip(p, 0.01, 0.99))
        run_p[i] = raw_p[i]

    # Calibrate monthly log-odds shift even on small gaps (>= 2 days), using seasonal target if month sparse.
    cal_p = raw_p.copy()
    for mo in np.unique(months[np.isfinite(raw_p)]):
        idxs = np.where(np.isfinite(raw_p) & (months == mo))[0]
        obs_mo = obs_mask & (months == mo)
        if int(obs_mo.sum()) >= 10:
            target = float(np.mean(event[obs_mo] == 1.0))
        else:
            target = l4_mod._month_wet_rate(event, months, month=int(mo))
        if len(idxs) >= 2 and 0.005 < target < 0.995:
            logits = np.log(np.clip(raw_p[idxs], 0.005, 0.995) / (1.0 - np.clip(raw_p[idxs], 0.005, 0.995)))
            lo, hi = -8.0, 8.0
            for _ in range(25):
                mid = 0.5 * (lo + hi)
                if float(np.mean(expit(logits + mid))) < target:
                    lo = mid
                else:
                    hi = mid
            cal_p[idxs] = np.clip(expit(logits + 0.5 * (lo + hi)), 0.005, 0.98)
        elif len(idxs) == 1:
            cal_p[idxs[0]] = float(np.clip(target, 0.005, 0.98))

    # Pass 2: sample chronologically with Markov prev_wet boost + monthly expected-count stratification.
    beta_prev = float(logistic_coeffs[2]) if logistic_coeffs is not None and len(logistic_coeffs) > 2 else 0.5
    beta_prev = float(np.clip(beta_prev, -1.0, 1.5))

    for mo in np.unique(months[np.isfinite(cal_p)]):
        idxs = np.where(np.isfinite(cal_p) & (months == mo))[0]
        m = len(idxs)
        u_vals = (np.arange(m, dtype=float) + gen.random(m)) / float(m)
        gen.shuffle(u_vals)
        for idx, u in zip(idxs, u_vals, strict=True):
            p_base = float(np.clip(cal_p[idx], 0.005, 0.98))
            if idx > 0 and np.isfinite(event[idx - 1]):
                # Zero-centered Markov nudge around running expectation so monthly mean stays calibrated.
                delta = (float(event[idx - 1] == 1.0) - run_p[idx - 1]) * beta_prev
                logit_adj = math.log(p_base / (1.0 - p_base)) + delta
                p_eff = float(np.clip(expit(logit_adj), 0.005, 0.98))
            else:
                p_eff = p_base
            event[idx] = 1.0 if u < p_eff else 0.0
            n_filled += 1
    return n_filled


def _patched_sample_missing_events_clean(
    event: np.ndarray,
    *,
    need: np.ndarray,
    months: np.ndarray,
    tau: np.ndarray,
    prev_wet_arr: np.ndarray,
    cons: Any,
    logistic_coeffs: np.ndarray | None,
    gen: np.random.Generator,
) -> int:
    """Propagate running expected prev_wet + monthly calibration down to len>=2 (no Jensen drift)."""
    del need, prev_wet_arr
    n = len(event)
    obs_mask = np.isfinite(event)
    raw_p = np.full(n, np.nan, dtype=np.float64)
    run_p = np.zeros(n, dtype=np.float64)
    n_filled = 0
    for i in range(n):
        if obs_mask[i]:
            run_p[i] = float(event[i] == 1.0)
            continue
        if i < len(cons.force_dry) and cons.force_dry[i]:
            event[i] = 0.0
            run_p[i] = 0.0
            n_filled += 1
            continue
        prev_p = run_p[i - 1] if i > 0 else 0.0
        mo = int(months[i])
        if logistic_coeffs is not None:
            p0 = l4_mod._logistic_wet_probability(coeffs=logistic_coeffs, tau=float(tau[i]), month=mo, prev_wet=False)
            p1 = l4_mod._logistic_wet_probability(coeffs=logistic_coeffs, tau=float(tau[i]), month=mo, prev_wet=True)
            p = (1.0 - prev_p) * p0 + prev_p * p1
        else:
            base = l4_mod._month_wet_rate(event, months, month=mo)
            p0 = l4_mod._wet_probability(base_rate=base, tau=float(tau[i]), prev_wet=False)
            p1 = l4_mod._wet_probability(base_rate=base, tau=float(tau[i]), prev_wet=True)
            p = (1.0 - prev_p) * p0 + prev_p * p1
        raw_p[i] = float(np.clip(p, 0.01, 0.99))
        run_p[i] = raw_p[i]

    for mo in np.unique(months[np.isfinite(raw_p)]):
        idxs = np.where(np.isfinite(raw_p) & (months == mo))[0]
        target = l4_mod._month_wet_rate(event, months, month=int(mo))
        if len(idxs) >= 2 and 0.005 < target < 0.995:
            lp = np.clip(raw_p[idxs], 0.005, 0.995)
            logits = np.log(lp / (1.0 - lp))
            lo, hi = -8.0, 8.0
            for _ in range(25):
                mid = 0.5 * (lo + hi)
                if float(np.mean(expit(logits + mid))) < target:
                    lo = mid
                else:
                    hi = mid
            cal = np.clip(expit(logits + 0.5 * (lo + hi)), 0.005, 0.98)
        elif len(idxs) == 1:
            cal = np.array([float(np.clip(target, 0.005, 0.98))])
        else:
            cal = np.clip(raw_p[idxs], 0.005, 0.98)
        for idx, prob in zip(idxs, cal, strict=True):
            event[idx] = 1.0 if gen.random() < float(prob) else 0.0
            n_filled += 1
    return n_filled


@contextlib.contextmanager
def _variant_patches(variant: str):
    """Apply variant monkey-patches and restore originals cleanly on exit."""
    _RUN_STATE.clear()
    saved: list[tuple[Any, str, Any]] = []

    def _patch(mod: Any, name: str, value: Any) -> None:
        saved.append((mod, name, getattr(mod, name)))
        setattr(mod, name, value)

    try:
        if variant in ("v0_phigi_base", "v1_mice_base"):
            yield
            return

        link_donor = variant in (
            "v3_exact_donor_link", "v4_stratified_q", "v5_markov_cal",
            "v6_strat_noreplace", "v7_mass_eb_scale", "v8_clean_no_eb", "v8_clean_with_eb",
        )
        stratified_q = variant in (
            "v4_stratified_q", "v5_markov_cal", "v6_strat_noreplace",
            "v7_mass_eb_scale", "v8_clean_no_eb", "v8_clean_with_eb",
        )
        markov_cal = variant in ("v5_markov_cal", "v6_strat_noreplace", "v7_mass_eb_scale")
        clean_cal = variant in ("v8_clean_no_eb", "v8_clean_with_eb")
        no_replace = variant in ("v6_strat_noreplace", "v7_mass_eb_scale", "v8_clean_no_eb", "v8_clean_with_eb")
        eb_scale = variant in ("v7_mass_eb_scale", "v8_clean_with_eb")

        _patch(
            l4_mod,
            "_sample_joint_wet_donors",
            _make_wet_sampler(
                link_donor=link_donor,
                stratified_q=stratified_q,
                no_replace=no_replace,
                eb_mass_scale=eb_scale,
            ),
        )

        # Pool L5 templates by season instead of single mild L2 cluster.
        def _season_pool_templates(templates: list, *, cluster: int, kg_zone: str | None = None) -> list:
            del kg_zone
            season = int(cluster) // 10
            seas_pool = [t for t in templates if isinstance(t, DayTemplate) and int(t.cluster) // 10 == season]
            return seas_pool if len(seas_pool) >= 5 else templates

        _patch(l5_mod, "_pool_templates_for_cluster", _season_pool_templates)

        if link_donor:
            _patch(ov_mod, "_resolve_day_intervals", _patched_resolve_day_endstamped)

            orig_subdaily = l5_mod.impute_phigi_subdaily

            def _wrap_subdaily(imp_df, *, observed_ts, daily_events, config, imp_method="midastouch", report=None):
                from Source.weppcliff_impute.storm_template import extract_day_templates

                _RUN_STATE["tpl_by_ymd"] = {t.yyyymmdd: t for t in extract_day_templates(observed_ts)}
                return orig_subdaily(
                    imp_df,
                    observed_ts=observed_ts,
                    daily_events=daily_events,
                    config=config,
                    imp_method=imp_method,
                    report=report,
                )

            _patch(l5_mod, "impute_phigi_subdaily", _wrap_subdaily)
            _patch(pipe_mod, "impute_phigi_subdaily", _wrap_subdaily)

            def _select_exact_donor_day(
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
                rep: Any,
            ) -> tuple[pd.DataFrame | None, str]:
                del observed_ts, donor_medians, rep
                donor_map: dict[str, str] = _RUN_STATE.get("donor_ymd", {})
                tpl_by_ymd: dict[str, DayTemplate] = _RUN_STATE.get("tpl_by_ymd", {})
                linked = donor_map.get(str(ymd))
                if linked and linked in tpl_by_ymd:
                    tpl = tpl_by_ymd[linked]
                    synth = apply_template_to_day(
                        tpl,
                        yyyymmdd=ymd,
                        daily_precip=daily_p,
                        bps=bps,
                        cluster=cluster,
                        start_minute=tpl.start_minute,
                    )
                    strategies.append(f"i30_pass_{ymd}")
                    return synth, f"exact_donor_{ymd}"

                # Fallback: prefer exact-BPS match in pooled_templates closest in log1p(precip).
                pool = pooled_templates or list(tpl_by_ymd.values())
                if not pool:
                    return None, ""
                exact_bps = [t for t in pool if t.bps == bps]
                cand_pool = exact_bps if exact_bps else pool
                dists = np.array(
                    [abs(math.log1p(max(t.daily_precip, 0.0)) - math.log1p(max(daily_p, 0.0))) for t in cand_pool],
                    dtype=float,
                )
                order = np.argsort(dists)
                k_eff = min(5, len(order))
                chosen = cand_pool[int(rng.choice(order[:k_eff]))]
                synth = apply_template_to_day(
                    chosen,
                    yyyymmdd=ymd,
                    daily_precip=daily_p,
                    bps=bps,
                    cluster=cluster,
                    start_minute=chosen.start_minute,
                )
                strategies.append(f"i30_pass_{ymd}")
                return synth, f"storm_template_{ymd}"

            _patch(l5_mod, "_select_template_candidate_day", _select_exact_donor_day)

        if markov_cal:
            _patch(l4_mod, "_sample_missing_events", _patched_sample_missing_events_markov)
        elif clean_cal:
            _patch(l4_mod, "_sample_missing_events", _patched_sample_missing_events_clean)

        yield
    finally:
        for mod, name, orig in reversed(saved):
            setattr(mod, name, orig)
        _RUN_STATE.clear()


def _rel(pred: float, true: float) -> float:
    if not (math.isfinite(pred) and math.isfinite(true)) or abs(true) <= 1e-9:
        return float("nan")
    return (pred - true) / true


def _score_variant(filled: Any, truth: Any, plan: Any, elapsed_s: float, gf: str) -> dict[str, float]:
    sc = score_engine(truth, filled, plan, engine=gf)
    hold_dates = sorted(str(d) for d in plan.holdout_ymd)
    t_daily = truth.daily[truth.daily["YYYYMMDD"].astype(str).isin(hold_dates)]
    p_daily = filled.slot_df(18)
    p_daily = p_daily[p_daily["YYYYMMDD"].astype(str).isin(hold_dates)]
    t_mass = float(pd.to_numeric(t_daily["PRECIP"], errors="coerce").fillna(0.0).sum())
    p_mass = float(pd.to_numeric(p_daily["PRECIP"], errors="coerce").fillna(0.0).sum())

    t_by = _group_precip_by_day(truth.precip)
    p_by = _group_precip_by_day(filled.slot_df(15))
    t_i30, p_i30, t_dep, p_dep = [], [], [], []
    for ymd in hold_dates:
        tg = t_by.get(ymd)
        if tg is not None and not tg.empty and float(tg["PRECIP"].sum()) > 1e-9:
            t_i30.append(i30_proxy(tg))
            t_dep.append(float(tg["PRECIP"].sum()))
        pg = p_by.get(ymd)
        if pg is not None and not pg.empty and float(pg["PRECIP"].sum()) > 1e-9:
            p_i30.append(i30_proxy(pg))
            p_dep.append(float(pg["PRECIP"].sum()))

    m_ratio = (p_mass / t_mass) if t_mass > 1e-9 else float("nan")
    wet_ratio = (len(p_dep) / len(t_dep)) if len(t_dep) > 0 else float("nan")
    mean_dep_t = float(np.mean(t_dep)) if t_dep else float("nan")
    mean_dep_p = float(np.mean(p_dep)) if p_dep else float("nan")
    mean_i30_t = float(np.mean(t_i30)) if t_i30 else float("nan")
    mean_i30_p = float(np.mean(p_i30)) if p_i30 else float("nan")
    p90_i30_t = float(np.percentile(t_i30, 90)) if t_i30 else float("nan")
    p90_i30_p = float(np.percentile(p_i30, 90)) if p_i30 else float("nan")

    out = {
        "elapsed_s": float(elapsed_s),
        "rmse_min": float(sc.daily_rmse.get("MIN_TEMP", float("nan"))),
        "rmse_max": float(sc.daily_rmse.get("MAX_TEMP", float("nan"))),
        "rmse_sorad": float(sc.daily_rmse.get("SO_RAD", float("nan"))),
        "rmse_wvel": float(sc.daily_rmse.get("W_VEL", float("nan"))),
        "rmse_wdir": float(sc.daily_rmse.get("W_DIR", float("nan"))),
        "rmse_dp": float(sc.daily_rmse.get("DP_TEMP", float("nan"))),
        "event_acc": float(sc.precip.get("event_accuracy", float("nan"))),
        "wet_true": float(len(t_dep)),
        "wet_pred": float(len(p_dep)),
        "wet_ratio": wet_ratio,
        "mass_ratio": m_ratio,
        "mass_abs_err": abs(m_ratio - 1.0) if math.isfinite(m_ratio) else float("nan"),
        "dep_rel_bias": _rel(mean_dep_p, mean_dep_t),
        "mean_i30_true": mean_i30_t,
        "mean_i30_pred": mean_i30_p,
        "i30_rel_bias": _rel(mean_i30_p, mean_i30_t),
        "p90_i30_true": p90_i30_t,
        "p90_i30_pred": p90_i30_p,
        "p90_i30_rel_bias": _rel(p90_i30_p, p90_i30_t),
        "temp_order_violations": float(sc.temp_order_violations),
    }
    return {k: v for k, v in out.items() if math.isfinite(v)}


def _bench_station(
    entry: dict[str, Any],
    scenarios: list[str],
    variants: list[str],
    seed: int,
) -> dict[str, Any]:
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    csv_path = Path(str(entry["csv_path"]))
    cfg0 = _make_cfg(csv_path, "legacy")
    set_config(cfg0)
    with contextlib.redirect_stdout(io.StringIO()):
        base = build_pre_gapfill_data(csv_path, cfg0)
        truth = capture_truth_snapshot(base)

    scen_out: dict[str, dict[str, Any]] = {}
    for scen in scenarios:
        plan = build_holdout_plan(truth, CompareScenario(scen), fraction=0.10, seed=seed)
        v_out: dict[str, Any] = {}
        for var in variants:
            gf = "legacy" if var == "v1_mice_base" else "phigi"
            try:
                work = deep_copy_data(base)
                apply_holdout_plan(work, plan)
                cfg = _make_cfg(csv_path, gf)
                set_config(cfg)
                started = time.perf_counter()
                with _variant_patches(var), contextlib.redirect_stdout(io.StringIO()):
                    ret = run_gapfill_engine(work, gf=gf, st="t", seed=seed)
                elapsed = time.perf_counter() - started
                filled = work if ret is None else ret
                with contextlib.redirect_stdout(io.StringIO()):
                    v_out[var] = {"status": "ok", **_score_variant(filled, truth, plan, elapsed, gf)}
            except Exception as exc:
                v_out[var] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
        scen_out[scen] = v_out

    return {
        "station_key": entry["station_key"],
        "stid": entry["stid"],
        "state": entry["state"],
        "koppen_group": entry["koppen_group"],
        "koppen_zone": entry["koppen_zone"],
        "wall_s": round(time.perf_counter() - t0, 1),
        "scenarios": scen_out,
    }


def _vals(records: list[dict[str, Any]], scen: str, var: str, key: str) -> list[float]:
    out: list[float] = []
    for r in records:
        d = r.get("scenarios", {}).get(scen, {}).get(var, {})
        if d.get("status") == "ok" and key in d and math.isfinite(float(d[key])):
            out.append(float(d[key]))
    return out


def _med(xs: list[float]) -> float:
    return float(statistics.median(xs)) if xs else float("nan")


def _mean(xs: list[float]) -> float:
    return float(statistics.fmean(xs)) if xs else float("nan")


def _fmt(v: float, digits: int = 3) -> str:
    return f"{v:.{digits}f}" if math.isfinite(v) else "na"


def _summarize_markdown(
    records: list[dict[str, Any]],
    scenarios: list[str],
    variants: list[str],
) -> tuple[str, dict[str, Any]]:
    lines = [
        f"# PHIGI L4/L5 Precipitation Mass & I30 Variant Ablation (N={len(records)} stations)",
        "",
    ]
    summary_obj: dict[str, Any] = {"n_stations": len(records), "scenarios": {}}

    for scen in scenarios:
        lines.append(f"## {scen} — Overall (N={len(records)})")
        lines.append("")
        lines.append(
            "| Variant | mass_med | |mass-1|_med | %mass[0.8,1.2] | dep_bias_med | i30_bias_med | p90_i30_med | wet_ratio_med | event_acc | rmse_min | rmse_sorad | elapsed_s | errs |"
        )
        lines.append(
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
        )
        scen_sum: dict[str, Any] = {}
        for var in variants:
            errs = sum(1 for r in records if r["scenarios"][scen][var].get("status") != "ok")
            mr = _vals(records, scen, var, "mass_ratio")
            mae = _vals(records, scen, var, "mass_abs_err")
            in_band = 100.0 * sum(1 for x in mr if 0.8 <= x <= 1.2) / len(mr) if mr else float("nan")
            dep = _vals(records, scen, var, "dep_rel_bias")
            i30 = _vals(records, scen, var, "i30_rel_bias")
            p90 = _vals(records, scen, var, "p90_i30_rel_bias")
            wr = _vals(records, scen, var, "wet_ratio")
            acc = _vals(records, scen, var, "event_acc")
            rmin = _vals(records, scen, var, "rmse_min")
            srad = _vals(records, scen, var, "rmse_sorad")
            elap = _vals(records, scen, var, "elapsed_s")
            scen_sum[var] = {
                "mass_med": _med(mr),
                "mass_mean": _mean(mr),
                "mass_abs_err_med": _med(mae),
                "mass_in_08_12_pct": in_band,
                "dep_bias_med": _med(dep),
                "i30_bias_med": _med(i30),
                "p90_i30_bias_med": _med(p90),
                "wet_ratio_med": _med(wr),
                "event_acc_med": _med(acc),
                "rmse_min_med": _med(rmin),
                "rmse_sorad_med": _med(srad),
                "elapsed_med": _med(elap),
                "errors": errs,
            }
            lines.append(
                f"| `{var}` | {_fmt(_med(mr))} | {_fmt(_med(mae))} | {_fmt(in_band, 1)}% "
                f"| {_fmt(_med(dep))} | {_fmt(_med(i30))} | {_fmt(_med(p90))} | {_fmt(_med(wr))} "
                f"| {_fmt(_med(acc))} | {_fmt(_med(rmin), 2)} | {_fmt(_med(srad), 1)} | {_fmt(_med(elap), 2)} | {errs} |"
            )
        lines.append("")

        # Köppen breakdown for baselines + top 2 variants by |mass_med - 1| + |i30_bias_med|
        ranked = sorted(
            [v for v in variants if v not in ("v0_phigi_base", "v1_mice_base")],
            key=lambda v: abs(scen_sum[v]["mass_med"] - 1.0) + abs(scen_sum[v]["i30_bias_med"]),
        )
        focus = [v for v in ("v0_phigi_base", "v1_mice_base", *ranked[:2]) if v in variants]
        lines.append(f"### {scen} — By Köppen Group (`{'`, `'.join(focus)}`)")
        lines.append("")
        lines.append("| Group (N) | Variant | mass_med | |mass-1|_med | dep_bias_med | i30_bias_med | p90_i30_med | wet_ratio_med |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for g in KOPPEN_GROUPS:
            sub = [r for r in records if r.get("koppen_group") == g]
            if not sub:
                continue
            for var in focus:
                mr = _vals(sub, scen, var, "mass_ratio")
                mae = _vals(sub, scen, var, "mass_abs_err")
                dep = _vals(sub, scen, var, "dep_rel_bias")
                i30 = _vals(sub, scen, var, "i30_rel_bias")
                p90 = _vals(sub, scen, var, "p90_i30_rel_bias")
                wr = _vals(sub, scen, var, "wet_ratio")
                lines.append(
                    f"| {g} ({len(sub)}) | `{var}` | {_fmt(_med(mr))} | {_fmt(_med(mae))} "
                    f"| {_fmt(_med(dep))} | {_fmt(_med(i30))} | {_fmt(_med(p90))} | {_fmt(_med(wr))} |"
                )
        lines.append("")
        summary_obj["scenarios"][scen] = scen_sum

    return "\n".join(lines) + "\n", summary_obj


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark 8 PHIGI L4/L5 mass & I30 variants.")
    parser.add_argument("--max-stations", type=int, default=40)
    parser.add_argument("--workers", type=int, default=20)
    parser.add_argument("--scenarios", default="holdout_random,seasonal_gap")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--variants", default=",".join(ALL_VARIANTS))
    args = parser.parse_args()

    manifest = REPO_ROOT / "Data" / "benchmark_stations_200" / "manifest.json"
    stations = _select_stratified_stations(manifest, args.max_stations)
    scenarios = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    print(f"Running {len(variants)} variants x {len(scenarios)} scenarios across {len(stations)} stations (workers={args.workers})", flush=True)

    t_all = time.perf_counter()
    records: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(_bench_station, st, scenarios, variants, args.seed): st for st in stations}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            records.append(rec)
            print(f"[{idx}/{len(stations)}] {rec['stid']} ({rec['koppen_group']}) done in {rec['wall_s']}s", flush=True)

    records.sort(key=lambda r: str(r["station_key"]))
    md_text, summary_obj = _summarize_markdown(records, scenarios, variants)
    out_dir = REPO_ROOT / "Development" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "phigi_precip_i30_variants.md").write_text(md_text, encoding="utf-8")
    (out_dir / "phigi_precip_i30_variants.json").write_text(
        json.dumps({"wall_total_s": round(time.perf_counter() - t_all, 1), "summary": summary_obj, "stations": records}, indent=2),
        encoding="utf-8",
    )
    print(f"\nCompleted in {time.perf_counter() - t_all:.1f}s\n", flush=True)
    print(md_text, flush=True)


if __name__ == "__main__":
    main()
