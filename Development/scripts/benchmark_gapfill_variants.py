"""Benchmark gap-fill variants against holdout scenarios.

Compares legacy MICE and PHIGI engines, including unbiased storm-template
matching, native (unresampled) donors, a wider I30 acceptance band, and
AR(1) blending of imputed daily temperatures and wind speed toward observed
temporal neighbors.
"""

from __future__ import annotations

import argparse
import contextlib
import inspect
import json
import math
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import Source.impute as impute_mod  # noqa: E402
import Source.phigi.l3_daily as l3_mod  # noqa: E402
import Source.phigi.l5_storm_generator as l5_mod  # noqa: E402
import Source.weppcliff_impute.adapter as adapter_mod  # noqa: E402
import Source.weppcliff_impute.storm_template as st_mod  # noqa: E402
import Source.weppcliff_impute.subdaily as subdaily_mod  # noqa: E402
from Source.args import assign_empty_args  # noqa: E402
from Source.config import WeppcliffConfig, set_config  # noqa: E402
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

PHI = 0.65
BLEND_ALPHA_CAP = 0.75
RECORD_COLS = ("MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL", "W_DIR", "SO_RAD")
BLEND_COLS = ("MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL")
WET_MM = 0.0

METRIC_KEYS = (
    "elapsed_s",
    "rmse_min",
    "rmse_max",
    "rmse_sorad",
    "rmse_wvel",
    "rmse_wdir",
    "rmse_dp",
    "event_acc",
    "wet_true",
    "wet_pred",
    "mass_ratio",
    "mean_dep_true",
    "mean_dep_pred",
    "dep_rel_bias",
    "mean_i30_true",
    "mean_i30_pred",
    "i30_rel_bias",
    "p90_i30_true",
    "p90_i30_pred",
    "p90_i30_rel_bias",
)

_RMSE_COL = {
    "rmse_min": "MIN_TEMP",
    "rmse_max": "MAX_TEMP",
    "rmse_sorad": "SO_RAD",
    "rmse_wvel": "W_VEL",
    "rmse_wdir": "W_DIR",
    "rmse_dp": "DP_TEMP",
}

_DAILY_KEYS = (
    "dly_var_df",
    "daily_df",
    "daily",
    "daily_weather",
    "obs_daily",
    "climate_daily",
)
_SUB_KEYS = (
    "imp_ts_df",
    "ts_df",
    "subdaily",
    "subdaily_df",
    "breakpoint_df",
    "precip_df",
)

_SCENARIO_MODE = {
    "holdout_random": "random",
    "seasonal_gap": "seasonal",
    "sparse_donors": "sparse_donors",
}


def _json_default(obj):
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        if not math.isfinite(val):
            return None
        return val
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Not JSON serializable: {type(obj).__name__}")


def _finite(val):
    try:
        out = float(val)
    except (TypeError, ValueError):
        return float("nan")
    if not math.isfinite(out):
        return float("nan")
    return out


def _rel_bias(pred, truth):
    if not math.isfinite(pred) or not math.isfinite(truth) or truth == 0.0:
        return float("nan")
    return (pred - truth) / truth


def _invoke(fn, available):
    """Call fn with the subset of available that matches its signature."""
    sig = inspect.signature(fn)
    accepted = {}
    missing = []
    var_kw = False
    for name, param in sig.parameters.items():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            var_kw = True
            continue
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            continue
        if name in available:
            accepted[name] = available[name]
        elif param.default is inspect.Parameter.empty:
            missing.append(name)
    if missing:
        joined = ", ".join(missing)
        raise TypeError(f"{fn.__name__} missing required argument(s): {joined}")
    if var_kw:
        for key, val in available.items():
            accepted.setdefault(key, val)
    return fn(**accepted)


def _first_param(sig, aliases, available):
    for name in aliases:
        if name in sig.parameters and name in available:
            return {name: available[name]}
    return {}


def _call_engine(data, spec, seed):
    cfg = WeppcliffConfig(
        f="ASOS_BPT_KMQE.csv",
        id="t",
        qc="t",
        pd="f",
        verb="f",
        la="y",
        qi=spec["qi"],
        io=spec["io"],
        pm="t",
        im=spec.get("im") or "DEFAULT",
        ed="0",
        gf=spec["gf"],
        st=spec["st"],
        d=str(REPO_ROOT / "Input"),
    )
    cfg.home_dir = str(REPO_ROOT)
    assign_empty_args(cfg)
    set_config(cfg)
    return run_gapfill_engine(data, gf=spec["gf"], st=spec["st"], seed=seed)


def _build_scenario(name, seed):
    del seed
    return CompareScenario(name)


def _prepare_base(seed):
    del seed
    input_path = REPO_ROOT / "Input" / "ASOS_BPT_KMQE.csv"
    cfg = WeppcliffConfig(
        f=input_path.name,
        id="t",
        qc="t",
        pd="f",
        verb="f",
        la="y",
        qi="f",
        io=20,
        pm="t",
        ed="0",
        gf="legacy",
        d=str(input_path.parent),
    )
    cfg.home_dir = str(REPO_ROOT)
    assign_empty_args(cfg)
    set_config(cfg)
    return build_pre_gapfill_data(input_path, cfg)


def _holdout_plan(truth, scenario, seed):
    return build_holdout_plan(truth, scenario, fraction=0.10, seed=seed)


def _apply_plan(data, plan):
    apply_holdout_plan(data, plan)
    return data


def _truth_snapshot(base):
    return _invoke(
        capture_truth_snapshot,
        {"data": base, "base": base, "work": base},
    )


def _copy_data(base):
    return _invoke(deep_copy_data, {"data": base, "base": base, "work": base})


@contextlib.contextmanager
def _patched(pairs):
    """Set attributes, restoring every successful patch in finally."""
    saved = []
    try:
        for obj, attr, new in pairs:
            if obj is None:
                continue
            if getattr(obj, attr, None) is None and not hasattr(obj, attr):
                continue
            saved.append((obj, attr, getattr(obj, attr)))
            setattr(obj, attr, new)
        yield
    finally:
        for obj, attr, old in reversed(saved):
            setattr(obj, attr, old)


@contextlib.contextmanager
def _noop():
    yield


def _rng_choice(rng, indices, weights):
    idx = np.asarray(indices, dtype=int)
    w = np.asarray(weights, dtype=float)
    w = np.where(np.isfinite(w) & (w > 0), w, 0.0)
    total = float(w.sum())
    if total <= 0.0:
        w = np.full(idx.shape, 1.0 / max(idx.size, 1))
    else:
        w = w / total
    if hasattr(rng, "choice"):
        return int(rng.choice(idx, p=w))
    return int(rng.choices(idx.tolist(), weights=w.tolist(), k=1)[0])


def unbiased_select_donor_template(templates, *, cluster, bps, daily_precip, rng, k=5):
    """Match donors on log breakpoint count and log daily depth only.

    Feature vector is ``[log1p(bps), 2 * log1p(daily_precip)]``. The chosen
    template is resampled to ``bps`` with ``_resample_template`` when needed.
    No fixed 720-minute span and no ``bps * 5`` duration term.
    """
    pool = [t for t in templates if int(t.cluster) == int(cluster)]
    if not pool:
        pool = list(templates)
    if not pool:
        return None
    target = np.array(
        [np.log1p(float(bps)), 2.0 * np.log1p(float(daily_precip))],
        dtype=float,
    )
    feats = np.array(
        [
            [np.log1p(float(t.bps)), 2.0 * np.log1p(float(t.daily_precip))]
            for t in pool
        ],
        dtype=float,
    )
    dist = np.linalg.norm(feats - target, axis=1)
    take = min(int(k), len(pool))
    nearest = np.argpartition(dist, take - 1)[:take]
    weights = 1.0 / np.maximum(dist[nearest], 1e-9)
    chosen = pool[_rng_choice(rng, nearest, weights)]
    if int(chosen.bps) != int(bps):
        resampled = st_mod._resample_template(chosen, int(bps))
        if isinstance(resampled, st_mod.DayTemplate):
            return resampled
        return resampled
    return chosen


def _donor_modules():
    modules = [st_mod, l5_mod, adapter_mod, subdaily_mod]
    out = []
    for mod in modules:
        if getattr(mod, "select_donor_template", None) is not None or hasattr(
            mod, "select_donor_template"
        ):
            out.append(mod)
    return out


@contextlib.contextmanager
def _patch_unbiased_donor():
    fn = unbiased_select_donor_template
    pairs = [(mod, "select_donor_template", fn) for mod in _donor_modules()]
    with _patched(pairs):
        yield


def _widen_i30(orig):
    sig = inspect.signature(orig)

    def select_best_i30_candidate(*args, **kwargs):
        bound = sig.bind_partial(*args, **kwargs)
        if "min_ratio" in sig.parameters:
            bound.arguments["min_ratio"] = 0.1
        if "max_ratio" in sig.parameters:
            bound.arguments["max_ratio"] = 30.0
        return orig(**bound.arguments)

    select_best_i30_candidate.__name__ = "select_best_i30_candidate"
    select_best_i30_candidate.__signature__ = sig
    return select_best_i30_candidate


@contextlib.contextmanager
def _patch_wide_i30():
    orig = l5_mod.select_best_i30_candidate
    with _patched([(l5_mod, "select_best_i30_candidate", _widen_i30(orig))]):
        yield


def _pool_templates(templates, cluster, kg_zone):
    for owner in (l5_mod, st_mod, subdaily_mod):
        fn = getattr(owner, "_pool_templates_for_cluster", None)
        if fn is None:
            continue
        try:
            return list(fn(templates, cluster=cluster, kg_zone=kg_zone))
        except TypeError:
            return list(fn(templates, cluster))
    pooled = [t for t in templates if int(t.cluster) == int(cluster)]
    return pooled or list(templates)


def _as_bool_fill(needs_fill):
    if isinstance(needs_fill, (bool, np.bool_)):
        return bool(needs_fill)
    try:
        return bool(np.any(np.asarray(needs_fill)))
    except (TypeError, ValueError):
        return bool(needs_fill)


def _cluster_of(day_rows, meta_row):
    if "CLUSTER" in day_rows.columns and day_rows["CLUSTER"].notna().any():
        return int(day_rows["CLUSTER"].dropna().iloc[0])
    if meta_row is not None:
        try:
            if "CLUSTER" in meta_row.index and pd.notna(meta_row["CLUSTER"]):
                return int(meta_row["CLUSTER"])
        except (AttributeError, TypeError, ValueError, KeyError):
            return 0
    return 0


def _daily_precip_of(day_rows):
    if "PRECIP" not in day_rows.columns:
        return 0.0
    return float(pd.to_numeric(day_rows["PRECIP"], errors="coerce").fillna(0.0).sum())


def _frame_like(day_rows, generated):
    """Return generated rows using exactly the columns of day_rows."""
    cols = list(day_rows.columns)
    out = pd.DataFrame(index=np.arange(len(generated)))
    for col in cols:
        if col in generated.columns:
            out[col] = generated[col].to_numpy()
        elif len(day_rows):
            out[col] = day_rows[col].iloc[0]
        else:
            out[col] = np.nan
    return out[cols]


def _native_day_imputer(orig):
    def _impute_single_subdaily_day(
        day_rows,
        *,
        ymd,
        meta_row,
        needs_fill,
        templates,
        observed_ts,
        donor_medians,
        value_cols,
        kg_zone,
        cfg,
        imp_method,
        rng,
        strategies,
        ei_results,
        rep,
    ):
        daily_p = _daily_precip_of(day_rows)
        has_templates = templates is not None and len(templates) > 0
        wet_fill = _as_bool_fill(needs_fill) and daily_p > WET_MM and has_templates
        if not wet_fill:
            return orig(
                day_rows,
                ymd=ymd,
                meta_row=meta_row,
                needs_fill=needs_fill,
                templates=templates,
                observed_ts=observed_ts,
                donor_medians=donor_medians,
                value_cols=value_cols,
                kg_zone=kg_zone,
                cfg=cfg,
                imp_method=imp_method,
                rng=rng,
                strategies=strategies,
                ei_results=ei_results,
                rep=rep,
            )
        cluster = _cluster_of(day_rows, meta_row)
        pool = _pool_templates(templates, cluster, kg_zone)
        if not pool:
            return orig(
                day_rows,
                ymd=ymd,
                meta_row=meta_row,
                needs_fill=needs_fill,
                templates=templates,
                observed_ts=observed_ts,
                donor_medians=donor_medians,
                value_cols=value_cols,
                kg_zone=kg_zone,
                cfg=cfg,
                imp_method=imp_method,
                rng=rng,
                strategies=strategies,
                ei_results=ei_results,
                rep=rep,
            )
        target = np.log1p(float(daily_p))
        dist = np.array(
            [abs(np.log1p(float(t.daily_precip)) - target) for t in pool],
            dtype=float,
        )
        take = min(5, len(pool))
        nearest = np.argpartition(dist, take - 1)[:take]
        weights = 1.0 / np.maximum(dist[nearest], 1e-9)
        donor = pool[_rng_choice(rng, nearest, weights)]
        generated = st_mod.apply_template_to_day(
            donor,
            yyyymmdd=ymd,
            daily_precip=daily_p,
            bps=donor.bps,
            cluster=cluster,
            start_minute=donor.start_minute,
        )
        generated = l5_mod.resolve_overlaps(generated)
        generated = l5_mod.trim_overlap_durations(generated)
        return _frame_like(day_rows, generated)

    return _impute_single_subdaily_day


@contextlib.contextmanager
def _patch_native_donor():
    orig = l5_mod._impute_single_subdaily_day
    wrapped = _native_day_imputer(orig)
    with _patched([(l5_mod, "_impute_single_subdaily_day", wrapped)]):
        yield


def _calendar_ord(series):
    text = series.astype(str).str.replace(r"\.0$", "", regex=True)
    parsed = pd.to_datetime(text, format="%Y%m%d", errors="coerce")
    if parsed.notna().sum() < max(1, int(0.5 * len(series))):
        return None
    ords = parsed.map(lambda ts: float(ts.toordinal()) if pd.notna(ts) else np.nan)
    return ords.to_numpy(dtype=float)


def _neighbor_interp(values, positions, observed, phi):
    out = np.array(values, dtype=float, copy=True)
    n = out.size
    obs_idx = np.flatnonzero(observed & np.isfinite(out) & np.isfinite(positions))
    if obs_idx.size == 0:
        return out
    for i in range(n):
        if observed[i] or not np.isfinite(out[i]):
            continue
        left = obs_idx[obs_idx < i]
        right = obs_idx[obs_idx > i]
        w_l = 0.0
        w_r = 0.0
        v_l = 0.0
        v_r = 0.0
        if left.size:
            j = int(left[-1])
            d_left = abs(float(positions[i]) - float(positions[j]))
            w_l = float(phi**d_left)
            v_l = float(out[j])
        if right.size:
            k = int(right[0])
            d_right = abs(float(positions[k]) - float(positions[i]))
            w_r = float(phi**d_right)
            v_r = float(out[k])
        if w_l <= 0.0 and w_r <= 0.0:
            continue
        neighbor = (w_l * v_l + w_r * v_r) / (w_l + w_r)
        alpha = min(BLEND_ALPHA_CAP, max(w_l, w_r))
        out[i] = (1.0 - alpha) * float(out[i]) + alpha * neighbor
    return out


def _enforce_temp_order(df, was_na):
    if "MAX_TEMP" not in df.columns:
        return df
    max_t = pd.to_numeric(df["MAX_TEMP"], errors="coerce")
    max_missing = was_na.get("MAX_TEMP")
    for col in ("MIN_TEMP", "DP_TEMP"):
        if col not in df.columns:
            continue
        lo = pd.to_numeric(df[col], errors="coerce")
        lo_missing = was_na.get(col)
        both = lo.notna() & max_t.notna()
        if lo_missing is None:
            touch = both.to_numpy()
        else:
            touch = both.to_numpy() & (lo_missing | (
                max_missing if max_missing is not None else False
            ))
        clipped = np.minimum(lo.to_numpy(dtype=float), max_t.to_numpy(dtype=float))
        lo_vals = lo.to_numpy(dtype=float)
        lo_vals = np.where(touch, clipped, lo_vals)
        df[col] = lo_vals
    return df


def _blend_ar1(df, was_na, phi=PHI):
    if df is None or len(df) == 0:
        return df
    work = df.copy()
    if "YYYYMMDD" in work.columns:
        order = np.argsort(work["YYYYMMDD"].astype(str).to_numpy(), kind="mergesort")
    else:
        order = np.arange(len(work))
    positions = None
    if "YYYYMMDD" in work.columns:
        positions = _calendar_ord(work["YYYYMMDD"])
    if positions is None:
        positions = np.arange(len(work), dtype=float)
    pos_sorted = positions[order]
    for col in BLEND_COLS:
        mask = was_na.get(col)
        if col not in work.columns or mask is None or len(mask) != len(work):
            continue
        values = pd.to_numeric(work[col], errors="coerce").to_numpy(dtype=float)
        observed = ~np.asarray(mask, dtype=bool)
        blended = _neighbor_interp(values[order], pos_sorted, observed[order], phi)
        restored = np.array(values, copy=True)
        restored[order] = blended
        # Keep originally observed samples exactly.
        restored = np.where(observed, values, restored)
        work[col] = restored
    return _enforce_temp_order(work, was_na)


def _capture_was_na(df):
    was_na = {}
    for col in RECORD_COLS:
        if col in df.columns:
            was_na[col] = df[col].isna().to_numpy()
        else:
            was_na[col] = np.zeros(len(df), dtype=bool)
    return was_na


def _legacy_ar1_wrapper(orig):
    def _impute_daily_weather_legacy(dly_var_df, ymd_all, *, config, data):
        was_na = _capture_was_na(dly_var_df)
        out = orig(dly_var_df, ymd_all, config=config, data=data)
        if not isinstance(out, pd.DataFrame):
            return out
        return _blend_ar1(out, was_na, PHI)

    return _impute_daily_weather_legacy


@contextlib.contextmanager
def _patch_legacy_ar1():
    orig = impute_mod._impute_daily_weather_legacy
    with _patched([(impute_mod, "_impute_daily_weather_legacy", _legacy_ar1_wrapper(orig))]):
        yield


def _l3_ar1_wrapper(orig):
    def impute_daily_posterior(
        dly_var_df,
        yyyymmdd,
        *,
        lat_deg,
        elev_m,
        config,
        weather_model=None,
        report=None,
    ):
        was_na = _capture_was_na(dly_var_df)
        out = orig(
            dly_var_df,
            yyyymmdd,
            lat_deg=lat_deg,
            elev_m=elev_m,
            config=config,
            weather_model=weather_model,
            report=report,
        )
        if not isinstance(out, pd.DataFrame):
            return out
        return _blend_ar1(out, was_na, PHI)

    return impute_daily_posterior


@contextlib.contextmanager
def _patch_l3_ar1():
    orig = l3_mod.impute_daily_posterior
    with _patched([(l3_mod, "impute_daily_posterior", _l3_ar1_wrapper(orig))]):
        yield


@contextlib.contextmanager
def _mice_pmm_enhanced():
    with _patch_unbiased_donor(), _patch_legacy_ar1():
        yield


@contextlib.contextmanager
def _phigi_l5_unbiased():
    with _patch_unbiased_donor(), _patch_wide_i30():
        yield


@contextlib.contextmanager
def _phigi_v2():
    with _patch_native_donor(), _patch_l3_ar1():
        yield


VARIANTS = (
    {
        "name": "mice_baseline",
        "gf": "legacy",
        "st": "t",
        "im": "DEFAULT",
        "io": 20,
        "qi": "f",
        "hook": _noop,
    },
    {
        "name": "mice_pmm",
        "gf": "legacy",
        "st": "t",
        "im": "pmm",
        "io": 20,
        "qi": "f",
        "hook": _noop,
    },
    {
        "name": "mice_cart",
        "gf": "legacy",
        "st": "t",
        "im": "cart",
        "io": 20,
        "qi": "f",
        "hook": _noop,
    },
    {
        "name": "mice_pmm_enhanced",
        "gf": "legacy",
        "st": "t",
        "im": "pmm",
        "io": 20,
        "qi": "f",
        "hook": _mice_pmm_enhanced,
    },
    {
        "name": "phigi_baseline",
        "gf": "phigi",
        "st": "t",
        "im": None,
        "io": 20,
        "qi": "f",
        "hook": _noop,
    },
    {
        "name": "phigi_l5_unbiased",
        "gf": "phigi",
        "st": "t",
        "im": None,
        "io": 20,
        "qi": "f",
        "hook": _phigi_l5_unbiased,
    },
    {
        "name": "phigi_l5_native_donor",
        "gf": "phigi",
        "st": "t",
        "im": None,
        "io": 20,
        "qi": "f",
        "hook": _patch_native_donor,
    },
    {
        "name": "phigi_v2_ar1_native",
        "gf": "phigi",
        "st": "t",
        "im": None,
        "io": 20,
        "qi": "f",
        "hook": _phigi_v2,
    },
)


def _extract_frame(obj, keys, depth=0):
    if isinstance(obj, pd.DataFrame):
        return obj
    if depth > 3 or not isinstance(obj, dict):
        return None
    for key in keys:
        val = obj.get(key)
        if isinstance(val, pd.DataFrame):
            return val
    for val in obj.values():
        if isinstance(val, dict):
            found = _extract_frame(val, keys, depth + 1)
            if found is not None:
                return found
    return None


def _result_payload(returned, work):
    if _extract_frame(returned, _DAILY_KEYS) is not None:
        return returned
    if _extract_frame(returned, _SUB_KEYS) is not None:
        return returned
    if _extract_frame(work, _DAILY_KEYS) is not None or _extract_frame(work, _SUB_KEYS) is not None:
        return work
    return returned if returned is not None else work


def _holdout_dates(plan):
    found = set()

    def take(value):
        if isinstance(value, pd.Series):
            value = value.tolist()
        if isinstance(value, np.ndarray):
            value = value.tolist()
        if isinstance(value, (str, int, np.integer)):
            text = str(value)
            if len(text) >= 8 and text[:8].isdigit():
                found.add(text[:8])
            return
        if isinstance(value, (list, tuple, set)):
            for item in value:
                take(item)

    def walk(obj, depth):
        if depth > 4 or obj is None:
            return
        if isinstance(obj, dict):
            for key, val in obj.items():
                label = str(key).lower()
                if any(tok in label for tok in ("holdout", "held", "mask_date", "dates")):
                    take(val)
                else:
                    walk(val, depth + 1)
        elif isinstance(obj, (list, tuple)) and obj and isinstance(obj[0], dict):
            for item in obj[:20]:
                walk(item, depth + 1)

    walk(plan, 0)
    return found


def _align_daily(truth_df, pred_df, dates):
    if truth_df is None or pred_df is None:
        return None
    if "YYYYMMDD" not in truth_df.columns or "YYYYMMDD" not in pred_df.columns:
        n = min(len(truth_df), len(pred_df))
        if n == 0:
            return None
        return truth_df.iloc[:n].reset_index(drop=True), pred_df.iloc[:n].reset_index(drop=True)
    left = truth_df.copy()
    right = pred_df.copy()
    left["_YMD"] = left["YYYYMMDD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:8]
    right["_YMD"] = right["YYYYMMDD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:8]
    merged_l = left.drop_duplicates("_YMD", keep="first")
    merged_r = right.drop_duplicates("_YMD", keep="first")
    common = pd.Index(merged_l["_YMD"]).intersection(pd.Index(merged_r["_YMD"]))
    if dates:
        common = common.intersection(pd.Index(sorted(dates)))
    if len(common) == 0:
        return None
    merged_l = merged_l.set_index("_YMD").loc[common]
    merged_r = merged_r.set_index("_YMD").loc[common]
    return merged_l, merged_r


def _rmse(truth_s, pred_s):
    a = pd.to_numeric(truth_s, errors="coerce").to_numpy(dtype=float)
    b = pd.to_numeric(pred_s, errors="coerce").to_numpy(dtype=float)
    delta = a - b
    delta = delta[np.isfinite(delta)]
    if delta.size == 0:
        return float("nan")
    return float(np.sqrt(np.mean(delta * delta)))


def _iter_day_frames(grouped, fallback_df):
    if isinstance(grouped, pd.Series):
        return
    if isinstance(grouped, pd.DataFrame):
        if "YYYYMMDD" in grouped.columns and (
            fallback_df is None or len(grouped) <= len(fallback_df)
        ):
            ymd = grouped["YYYYMMDD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:8]
            for key, part in grouped.groupby(ymd, sort=False):
                yield str(key), part
            return
    if isinstance(grouped, dict):
        for key, val in grouped.items():
            if isinstance(val, pd.DataFrame):
                yield str(key)[:8], val
            elif isinstance(val, pd.Series):
                yield str(key)[:8], val.to_frame(name="PRECIP")
        return
    if fallback_df is not None and "YYYYMMDD" in fallback_df.columns:
        ymd = fallback_df["YYYYMMDD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:8]
        for key, part in fallback_df.groupby(ymd, sort=False):
            yield str(key), part


def _series_daily_precip(grouped):
    out = {}
    if isinstance(grouped, pd.Series):
        for key, val in grouped.items():
            out[str(key).replace(".0", "")[:8]] = _finite(val)
        return out
    if isinstance(grouped, pd.DataFrame) and "YYYYMMDD" in grouped.columns:
        if "PRECIP" in grouped.columns:
            ymd = grouped["YYYYMMDD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:8]
            # Daily table (one row per day) vs breakpoint table.
            if grouped.groupby(ymd).size().max() == 1:
                for key, val in zip(ymd, pd.to_numeric(grouped["PRECIP"], errors="coerce"), strict=True):
                    out[str(key)] = _finite(val)
                return out
    return out


def _sum_precip(df):
    if not isinstance(df, pd.DataFrame) or "PRECIP" not in df.columns:
        return float("nan")
    return float(pd.to_numeric(df["PRECIP"], errors="coerce").fillna(0.0).sum())


def _call_i30(day_df):
    if not isinstance(day_df, pd.DataFrame) or "PRECIP" not in day_df.columns:
        return float("nan")
    precip = pd.to_numeric(day_df["PRECIP"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    if "DUR" in day_df.columns:
        dur = pd.to_numeric(day_df["DUR"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    else:
        dur = np.ones(len(day_df), dtype=float)
    attempts = (
        lambda: i30_proxy(day_df),
        lambda: i30_proxy(precip, dur),
        lambda: i30_proxy(precip),
        lambda: i30_proxy(depths=precip, durations=dur),
        lambda: i30_proxy(precip_mm=precip, dur_min=dur),
    )
    last_error = None
    for attempt in attempts:
        try:
            val = attempt()
        except TypeError as exc:
            last_error = exc
            continue
        arr = np.atleast_1d(np.asarray(val, dtype=float))
        finite = arr[np.isfinite(arr)]
        if finite.size:
            return float(finite.reshape(-1)[0])
        return float("nan")
    if last_error is not None:
        raise last_error
    return float("nan")


def _storm_metrics(truth_sub, pred_sub, dates):
    truth_grouped = _group_precip_by_day(truth_sub) if truth_sub is not None else None
    pred_grouped = _group_precip_by_day(pred_sub) if pred_sub is not None else None
    dep_t = _series_daily_precip(truth_grouped)
    dep_p = _series_daily_precip(pred_grouped)
    i30_t = {}
    i30_p = {}
    if not dep_t:
        for ymd, part in _iter_day_frames(truth_grouped, truth_sub):
            dep_t[ymd] = _sum_precip(part)
            i30_t[ymd] = _call_i30(part)
    else:
        for ymd, part in _iter_day_frames(truth_grouped, truth_sub):
            i30_t[ymd] = _call_i30(part)
    if not dep_p:
        for ymd, part in _iter_day_frames(pred_grouped, pred_sub):
            dep_p[ymd] = _sum_precip(part)
            i30_p[ymd] = _call_i30(part)
    else:
        for ymd, part in _iter_day_frames(pred_grouped, pred_sub):
            i30_p[ymd] = _call_i30(part)
    keys = sorted(set(dep_t) & set(dep_p))
    if dates:
        keys = [k for k in keys if k in dates or k[:8] in dates]
    if not keys:
        keys = sorted(set(dep_t) & set(dep_p))
    true_dep = np.array([dep_t[k] for k in keys], dtype=float)
    pred_dep = np.array([dep_p[k] for k in keys], dtype=float)
    finite = np.isfinite(true_dep) & np.isfinite(pred_dep)
    true_dep = true_dep[finite]
    pred_dep = pred_dep[finite]
    empty = {
        "event_acc": float("nan"),
        "wet_true": 0,
        "wet_pred": 0,
        "mass_ratio": float("nan"),
        "mean_dep_true": float("nan"),
        "mean_dep_pred": float("nan"),
        "dep_rel_bias": float("nan"),
        "mean_i30_true": float("nan"),
        "mean_i30_pred": float("nan"),
        "i30_rel_bias": float("nan"),
        "p90_i30_true": float("nan"),
        "p90_i30_pred": float("nan"),
        "p90_i30_rel_bias": float("nan"),
    }
    if true_dep.size == 0:
        return empty
    wet_t = true_dep > WET_MM
    wet_p = pred_dep > WET_MM
    event_acc = float(np.mean(wet_t == wet_p))
    mass_t = float(true_dep.sum())
    mass_p = float(pred_dep.sum())
    mass_ratio = mass_p / mass_t if mass_t != 0.0 else float("nan")
    mean_t = float(np.mean(true_dep))
    mean_p = float(np.mean(pred_dep))
    i_true = np.array([i30_t.get(k, np.nan) for k in keys], dtype=float)[finite]
    i_pred = np.array([i30_p.get(k, np.nan) for k in keys], dtype=float)[finite]
    i_ok = np.isfinite(i_true) & np.isfinite(i_pred)
    if np.any(i_ok):
        mean_i_t = float(np.mean(i_true[i_ok]))
        mean_i_p = float(np.mean(i_pred[i_ok]))
        p90_t = float(np.quantile(i_true[i_ok], 0.9))
        p90_p = float(np.quantile(i_pred[i_ok], 0.9))
    else:
        mean_i_t = mean_i_p = p90_t = p90_p = float("nan")
    return {
        "event_acc": event_acc,
        "wet_true": int(np.sum(wet_t)),
        "wet_pred": int(np.sum(wet_p)),
        "mass_ratio": mass_ratio,
        "mean_dep_true": mean_t,
        "mean_dep_pred": mean_p,
        "dep_rel_bias": _rel_bias(mean_p, mean_t),
        "mean_i30_true": mean_i_t,
        "mean_i30_pred": mean_i_p,
        "i30_rel_bias": _rel_bias(mean_i_p, mean_i_t),
        "p90_i30_true": p90_t,
        "p90_i30_pred": p90_p,
        "p90_i30_rel_bias": _rel_bias(p90_p, p90_t),
    }


def _score_pair(truth, pred, plan):
    sc = score_engine(truth, pred, plan, engine="variant")
    hold_dates = sorted(plan.holdout_ymd)
    t_daily = truth.daily[truth.daily["YYYYMMDD"].astype(str).isin(hold_dates)]
    p_daily = pred.slot_df(18)
    p_daily = p_daily[p_daily["YYYYMMDD"].astype(str).isin(hold_dates)]
    t_mass = float(pd.to_numeric(t_daily["PRECIP"], errors="coerce").fillna(0.0).sum())
    p_mass = float(pd.to_numeric(p_daily["PRECIP"], errors="coerce").fillna(0.0).sum())

    t_by = _group_precip_by_day(truth.precip)
    p_by = _group_precip_by_day(pred.slot_df(15))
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

    mean_dep_t = float(np.mean(t_dep)) if t_dep else float("nan")
    mean_dep_p = float(np.mean(p_dep)) if p_dep else float("nan")
    mean_i30_t = float(np.mean(t_i30)) if t_i30 else float("nan")
    mean_i30_p = float(np.mean(p_i30)) if p_i30 else float("nan")
    p90_i30_t = float(np.percentile(t_i30, 90)) if t_i30 else float("nan")
    p90_i30_p = float(np.percentile(p_i30, 90)) if p_i30 else float("nan")

    return {
        "rmse_min": float(sc.daily_rmse.get("MIN_TEMP", float("nan"))),
        "rmse_max": float(sc.daily_rmse.get("MAX_TEMP", float("nan"))),
        "rmse_sorad": float(sc.daily_rmse.get("SO_RAD", float("nan"))),
        "rmse_wvel": float(sc.daily_rmse.get("W_VEL", float("nan"))),
        "rmse_wdir": float(sc.daily_rmse.get("W_DIR", float("nan"))),
        "rmse_dp": float(sc.daily_rmse.get("DP_TEMP", float("nan"))),
        "event_acc": float(sc.precip.get("event_accuracy", float("nan"))),
        "wet_true": len(t_dep),
        "wet_pred": len(p_dep),
        "mass_ratio": (p_mass / t_mass) if t_mass > 1e-9 else float("nan"),
        "mean_dep_true": mean_dep_t,
        "mean_dep_pred": mean_dep_p,
        "dep_rel_bias": _rel_bias(mean_dep_p, mean_dep_t),
        "mean_i30_true": mean_i30_t,
        "mean_i30_pred": mean_i30_p,
        "i30_rel_bias": _rel_bias(mean_i30_p, mean_i30_t),
        "p90_i30_true": p90_i30_t,
        "p90_i30_pred": p90_i30_p,
        "p90_i30_rel_bias": _rel_bias(p90_i30_p, p90_i30_t),
    }


def _fmt(val, digits=4):
    if isinstance(val, (int, np.integer)) and not isinstance(val, (bool, np.bool_)):
        if isinstance(val, (np.integer,)):
            return str(int(val))
        if isinstance(val, int):
            return str(val)
    num = _finite(val)
    if not math.isfinite(num):
        return ""
    return f"{num:.{digits}f}"


def _print_line(scenario, variant, metrics):
    parts = [f"[{scenario}] {variant}"]
    for key in METRIC_KEYS:
        val = metrics.get(key)
        if key in ("wet_true", "wet_pred") and isinstance(val, (int, np.integer)):
            parts.append(f"{key}={int(val)}")
        else:
            text = _fmt(val, 4 if key != "elapsed_s" else 3)
            parts.append(f"{key}={text}")
    if metrics.get("error"):
        parts.append(f"error={metrics['error']}")
    print(" ".join(parts), flush=True)


def _print_table(scenario, rows):
    headers = ["variant", *METRIC_KEYS]
    print(f"\n### {scenario}", flush=True)
    print("| " + " | ".join(headers) + " |", flush=True)
    print("| " + " | ".join("---" for _ in headers) + " |", flush=True)
    for row in rows:
        cells = [row["variant"]]
        for key in METRIC_KEYS:
            if key in ("wet_true", "wet_pred"):
                val = row.get(key)
                cells.append("" if val is None else str(int(val)))
            else:
                digits = 3 if key == "elapsed_s" else 4
                cells.append(_fmt(row.get(key), digits))
        print("| " + " | ".join(cells) + " |", flush=True)


def _blank_metrics(error):
    metrics = {key: None for key in METRIC_KEYS}
    metrics["error"] = error
    metrics["wet_true"] = 0
    metrics["wet_pred"] = 0
    return metrics


def _run_variant(base, truth, plan, spec, seed):
    work = _copy_data(base)
    gapped = _apply_plan(work, plan)
    if gapped is not None:
        work = gapped
    started = time.perf_counter()
    with spec["hook"]():
        returned = _call_engine(work, spec, seed)
    elapsed = time.perf_counter() - started
    payload = _result_payload(returned, work)
    metrics = _score_pair(truth, payload, plan)
    metrics["elapsed_s"] = float(elapsed)
    # Touch two-pass entry point so the benchmark records the legacy cluster API
    # is the one MICE variants exercise (signature check only; no second impute).
    if spec["gf"] == "legacy":
        inspect.signature(impute_mod.impute_by_cluster_two_pass)
    return metrics


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Benchmark WEPPCLIFF gap-fill variants")
    parser.add_argument(
        "--scenarios",
        default="holdout_random,seasonal_gap,sparse_donors",
        help="Comma-separated scenario names",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--variants",
        default="",
        help="Comma-separated variant subset (default: all 8)",
    )
    parser.add_argument(
        "--json-out",
        default="Development/reports/gapfill_variants_benchmark.json",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    scenario_names = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    unknown = [s for s in scenario_names if s not in _SCENARIO_MODE]
    if unknown:
        raise SystemExit(f"Unknown scenario(s): {', '.join(unknown)}")
    selected = [s.strip() for s in args.variants.split(",") if s.strip()]
    catalog = {spec["name"]: spec for spec in VARIANTS}
    if selected:
        missing = [name for name in selected if name not in catalog]
        if missing:
            raise SystemExit(f"Unknown variant(s): {', '.join(missing)}")
        specs = [catalog[name] for name in selected]
    else:
        specs = list(VARIANTS)

    base = _prepare_base(args.seed)
    truth = _truth_snapshot(base)
    results = []
    by_scenario = {name: [] for name in scenario_names}
    for name in scenario_names:
        scenario = _build_scenario(name, args.seed)
        plan = _holdout_plan(truth, scenario, args.seed)
        for spec in specs:
            try:
                metrics = _run_variant(base, truth, plan, spec, args.seed)
            except Exception as exc:
                metrics = _blank_metrics(f"{type(exc).__name__}: {exc}")
            row = {"scenario": name, "variant": spec["name"], **metrics}
            results.append(row)
            by_scenario[name].append(row)
            _print_line(name, spec["name"], row)

    for name in scenario_names:
        _print_table(name, by_scenario[name])

    out_path = Path(args.json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": args.seed,
        "scenarios": scenario_names,
        "variants": [spec["name"] for spec in specs],
        "results": results,
    }
    out_path.write_text(json.dumps(payload, indent=2, default=_json_default), encoding="utf-8")
    print(f"\nWrote {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
