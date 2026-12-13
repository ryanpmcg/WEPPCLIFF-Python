"""Drop-in replacements for WEPPCLIFF ``impute_by_cluster`` / ``impute_by_df``."""

from __future__ import annotations

import contextlib
import warnings
import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from pymice import complete, mice
from pymice.imputation_setup import make_blocks
from Source.weppcliff_impute.setup import build_mice_plan
from pymice.quickpred import quickpred
from pymice.types import VariableKind, VariableSpec


@dataclass
class ImputeConfig:
    """WEPPCLIFF imputation flags (subset of ``WeppcliffConfig``)."""

    im: str = "DEFAULT"
    io: int = 20
    qi: str = "f"
    iv: str = "f"
    pm: str = "t"
    ns: str = "f"
    kg: str = "AUTO"
    jm: str = "f"
    lat: float = 45.0
    lon: float = 0.0
    seed: int = 42
    granularity: str = "seasonal"
    verb: str = "f"
    st: str = "t"


_SKIP_NUMERIC_COERCE = {
    "CLUSTER",
    "_YEAR_BLOCK_",
    "YYYYMMDD",
    "YYYYMM",
    "DT_1",
    "COUNT",
}


def coerce_numeric_impute_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Cast object-NA value columns to float so they are eligible for mice."""
    out = df.copy()
    for col in out.columns:
        if col in _SKIP_NUMERIC_COERCE:
            continue
        if pd.api.types.is_numeric_dtype(out[col]):
            continue
        if str(out[col].dtype) == "category":
            continue
        coerced = pd.to_numeric(out[col], errors="coerce")
        if coerced.notna().any() or out[col].isna().all():
            out[col] = coerced
    return out


def _numeric_value_cols(df: pd.DataFrame, cols: list[str]) -> list[str]:
    return [c for c in cols if c in df.columns and pd.api.types.is_numeric_dtype(df[c])]


def _mean_fill(
    df: pd.DataFrame, value_cols: list[str], cluster: pd.Series | None = None
) -> pd.DataFrame:
    out = df.copy()
    value_cols = _numeric_value_cols(out, value_cols)
    if cluster is not None:
        for cid in cluster.dropna().unique():
            locs = out.index[cluster == cid]
            subset = out.loc[locs, value_cols]
            for col in value_cols:
                mean = subset[col].mean()
                if pd.isna(mean):
                    mean = out[col].mean()
                if pd.isna(mean):
                    mean = 0
                out.loc[locs, col] = subset[col].fillna(mean)
    for col in value_cols:
        mean = out[col].mean()
        if pd.isna(mean):
            mean = 0
        out[col] = out[col].fillna(mean)
    return out


def _matrix_to_frame(
    matrix: NDArray[np.float64],
    column_names: list[str],
    specs: list[VariableSpec],
    template: pd.DataFrame,
) -> pd.DataFrame:
    out = template.copy()
    for j, name in enumerate(column_names):
        col = matrix[:, j]
        spec = specs[j]
        if spec.kind in (VariableKind.BINARY, VariableKind.UNORDERED) and spec.levels:
            rounded = np.round(col).astype(int)
            out[name] = rounded
        else:
            out[name] = col
    return out


@contextlib.contextmanager
def _suppress_zero_variance_corr_warnings():
    """Silence benign NumPy divide warnings when constant columns enter corrcoef."""
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"invalid value encountered in divide",
            category=RuntimeWarning,
            module=r"numpy\.lib\._function_base_impl",
        )
        yield


def _run_mice_on_frame(
    df: pd.DataFrame,
    *,
    imp_method: str,
    config: ImputeConfig,
    partition: str = "scatter",
) -> pd.DataFrame:
    if df.empty or not df.columns.any():
        return df
    if not df.isna().any().any():
        return df

    with _suppress_zero_variance_corr_warnings():
        plan = build_mice_plan(
            df,
            imp_method=imp_method,
            io_cap=config.io,
            quick_impute=str(config.qi).upper() == "T",
            im_override=config.im,
            partition=partition,
            seed=config.seed,
        )
        mids = mice(
            **plan,
            print=str(config.iv).upper() == "T",
        )
    completed = complete(mids, 1)
    if not isinstance(completed, np.ndarray):
        raise TypeError("expected numpy array from complete()")
    return _matrix_to_frame(
        completed,
        plan["column_names"],
        plan["variable_specs"],
        df,
    )


def _cluster_complete_counts(fil_df: pd.DataFrame, value_cols: list[str]) -> dict[Any, int]:
    counts: dict[Any, int] = {}
    for cid in fil_df["CLUSTER"].dropna().unique():
        sub = fil_df.loc[fil_df["CLUSTER"] == cid, value_cols]
        numeric = sub.copy()
        for col in value_cols:
            if str(numeric[col].dtype) == "category":
                numeric[col] = numeric[col].astype(str)
        complete = numeric.notna().all(axis=1).sum()
        counts[cid] = int(complete)
    return counts


def _needs_unified_2l(fil_df: pd.DataFrame, value_cols: list[str], n_vars: int) -> bool:
    n_min = max(30, 5 * n_vars)
    counts = _cluster_complete_counts(fil_df, value_cols)
    if not counts:
        return True
    return min(counts.values()) < n_min


def _jomo_multivariate_method(imp_method: str, *, im_override: str, quick_impute: bool) -> str:
    """Map WEPPCLIFF method override to ``jomoImpute`` or ``panImpute``."""
    from Source.weppcliff_impute.setup import resolve_imp_method

    method_str, _ = resolve_imp_method(
        imp_method,
        im_override=im_override,
        quick_impute=quick_impute,
    )
    if method_str in ("2l.pan", "panimpute", "pan"):
        return "panImpute"
    return "jomoImpute"


def _encode_cluster_frame(
    fil_df: pd.DataFrame,
    value_cols: list[str],
    extra_fixed: list[str] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    extra = extra_fixed or []
    work = fil_df[["CLUSTER", *value_cols, *extra]].copy()
    clusters = pd.to_numeric(work["CLUSTER"], errors="coerce")
    codes, _ = pd.factorize(clusters)
    work["_CLUSTER_CODE_"] = codes.astype(float)
    names = ["_CLUSTER_CODE_", *value_cols, *extra]
    return work[names].copy(), names


def _finish_multilevel_mice(
    mids: Any,
    names: list[str],
    specs: list[VariableSpec],
    sub: pd.DataFrame,
    fil_df: pd.DataFrame,
    value_cols: list[str],
) -> pd.DataFrame:
    completed = complete(mids, 1)
    if not isinstance(completed, np.ndarray):
        raise TypeError("expected numpy array from complete()")
    filled = _matrix_to_frame(completed, names, specs, sub)
    out = fil_df.copy()
    out[value_cols] = filled[value_cols]
    return out


def _jomo_block_spec(
    names: list[str],
    value_cols: list[str],
    extra_fixed: list[str],
    *,
    imp_method: str,
    config: ImputeConfig,
) -> tuple[Any, dict[str, Any], dict[str, str], dict[str, Any]]:
    from Source.weppcliff_impute.constraints import non_negative_posts, temperature_posts
    from pymice.methods.jomo_formula import type_row_from_roles

    mv_method = _jomo_multivariate_method(
        imp_method,
        im_override=config.im,
        quick_impute=str(config.qi).upper() == "T",
    )
    blocks = make_blocks(value_cols, partition="collect")
    block_name = next(iter(blocks))
    type_row = type_row_from_roles(
        names,
        targets=value_cols,
        fixed=extra_fixed or None,
        cluster="_CLUSTER_CODE_",
    )
    block_pred = {block_name: type_row}
    methods = {block_name: mv_method}
    post = {**temperature_posts(names), **non_negative_posts(names)}
    return blocks, block_pred, methods, post


def _prepare_jomo_matrix(
    fil_df: pd.DataFrame,
    value_cols: list[str],
    extra_fixed: list[str],
    *,
    imp_method: str,
    config: ImputeConfig,
):
    from Source.weppcliff_impute.setup import (
        adaptive_maxit,
        dataframe_to_matrix,
        resolve_imp_method,
    )

    sub, names = _encode_cluster_frame(fil_df, value_cols, extra_fixed)
    matrix, specs = dataframe_to_matrix(sub, names)
    where = np.isnan(matrix)
    where[:, 0] = False
    for col in extra_fixed:
        where[:, names.index(col)] = False

    n_complete = int(np.sum(np.all(~np.isnan(matrix), axis=1)))
    n_missing_cols = int(np.sum(np.any(where, axis=0)))
    maxit = adaptive_maxit(
        n_complete, matrix.shape[0], config.io, n_missing_cols=n_missing_cols
    )
    _, maxit_cap = resolve_imp_method(
        imp_method,
        im_override=config.im,
        quick_impute=str(config.qi).upper() == "T",
    )
    if maxit_cap is not None:
        maxit = min(maxit, maxit_cap)
    return sub, names, matrix, specs, where, maxit


def _run_jomo_block(
    fil_df: pd.DataFrame,
    value_cols: list[str],
    *,
    imp_method: str,
    config: ImputeConfig,
) -> pd.DataFrame:
    """Multivariate JOMO/PAN block with CLUSTER as level-2 indicator."""
    extra_fixed = ["_YEAR_BLOCK_"] if "_YEAR_BLOCK_" in fil_df.columns else []
    sub, names, matrix, specs, where, maxit = _prepare_jomo_matrix(
        fil_df, value_cols, extra_fixed, imp_method=imp_method, config=config
    )
    blocks, block_pred, methods, post = _jomo_block_spec(
        names, value_cols, extra_fixed, imp_method=imp_method, config=config
    )
    with _suppress_zero_variance_corr_warnings():
        mids = mice(
            matrix,
            column_names=names,
            variable_specs=specs,
            m=1,
            maxit=maxit,
            method=methods,
            blocks=blocks,
            block_predictor_matrix=block_pred,
            where=where,
            post=post,
            seed=config.seed,
            print=str(config.iv).upper() == "T",
            n_burn=min(50, max(20, maxit)),
            n_iter=min(10, max(2, maxit // 5)),
        )
    return _finish_multilevel_mice(mids, names, specs, sub, fil_df, value_cols)


def _run_2l_norm(
    fil_df: pd.DataFrame,
    value_cols: list[str],
    *,
    imp_method: str,
    config: ImputeConfig,
) -> pd.DataFrame:
    """Unified multilevel imputation with CLUSTER as level-2 indicator."""
    from Source.weppcliff_impute.setup import adaptive_maxit, dataframe_to_matrix, resolve_imp_method

    sub, names = _encode_cluster_frame(fil_df, value_cols)
    n_complete = int(sub.notna().all(axis=1).sum())
    n_missing_cols = int(sub[value_cols].isna().any(axis=0).sum())
    maxit = adaptive_maxit(n_complete, len(sub), config.io, n_missing_cols=n_missing_cols)

    matrix, specs = dataframe_to_matrix(sub, names)
    method_str, maxit_cap = resolve_imp_method(
        imp_method,
        im_override=config.im,
        quick_impute=str(config.qi).upper() == "T",
    )
    if maxit_cap is not None:
        maxit = min(maxit, maxit_cap)

    with _suppress_zero_variance_corr_warnings():
        pred = quickpred(matrix, mincor=0.2, minpuc=0.05, column_names=names)
    blocks = make_blocks(names, partition="scatter")
    methods = {name: "2l.norm" if name in value_cols else "" for name in names}
    methods["_CLUSTER_CODE_"] = ""
    for name in value_cols:
        methods[name] = "2l.norm" if method_str in ("2l.norm", "2l.pan") else method_str

    type_row = np.array([0, -2] + [2] * (len(names) - 2), dtype=np.int_)
    block_pred = {name: type_row.copy() for name in names if name in value_cols}

    with _suppress_zero_variance_corr_warnings():
        mids = mice(
            matrix,
            column_names=names,
            variable_specs=specs,
            m=1,
            maxit=maxit,
            method=methods,
            predictor_matrix=pred,
            blocks=blocks,
            block_predictor_matrix=block_pred,
            seed=config.seed,
            print=str(config.iv).upper() == "T",
        )
    return _finish_multilevel_mice(mids, names, specs, sub, fil_df, value_cols)


def _config_from_any(config: ImputeConfig | Any | None) -> ImputeConfig:
    if config is None:
        return ImputeConfig()
    if isinstance(config, ImputeConfig):
        return config
    return ImputeConfig(
        im=getattr(config, "im", "DEFAULT"),
        io=int(getattr(config, "io", 20)),
        qi=str(getattr(config, "qi", "f")),
        iv=str(getattr(config, "iv", "f")),
        pm=str(getattr(config, "pm", "t")),
        ns=str(getattr(config, "ns", "f")),
        kg=str(getattr(config, "kg", "AUTO")),
        lat=float(getattr(config, "lat", 45.0)),
        lon=float(getattr(config, "lon", 0.0)),
        verb=str(getattr(config, "verb", "f")),
        granularity=str(getattr(config, "impute_granularity", "seasonal")),
        st=str(getattr(config, "st", "t")),
        jm=str(getattr(config, "jm", "f")),
        seed=int(getattr(config, "seed", 42)),
    )


def _run_resilient_with_report(
    fil_df: pd.DataFrame,
    imp_method: str,
    config: ImputeConfig,
    *,
    date_index: pd.Index | None,
    dates_yyyymmdd: list[str] | None,
) -> pd.DataFrame:
    from Source.weppcliff_impute.diagnostics import format_report
    from Source.weppcliff_impute.resilience import resilient_impute_by_cluster

    out, report = resilient_impute_by_cluster(
        fil_df,
        imp_method,
        config,
        granularity=config.granularity,
        date_index=date_index,
        dates_yyyymmdd=dates_yyyymmdd,
    )
    if str(config.verb).upper() == "T" or str(config.iv).upper() == "T":
        print(format_report(report))
    return out


def impute_by_cluster(
    fil_df: pd.DataFrame,
    imp_method: str,
    config: ImputeConfig | Any | None = None,
    *,
    fallback_mean: bool = True,
    date_index: pd.Index | None = None,
    dates_yyyymmdd: list[str] | None = None,
) -> pd.DataFrame:
    """
    Impute missing values within each CLUSTER group using PyMICE FCS.

    Falls back to cluster means when ``config.pm`` is ``f`` or on failure.
    """
    config = _config_from_any(config)
    if "CLUSTER" not in fil_df.columns:
        raise ValueError("fil_df must contain a CLUSTER column")

    fil_df = coerce_numeric_impute_frame(fil_df)
    value_cols = _numeric_value_cols(
        fil_df,
        [c for c in fil_df.columns if c not in _SKIP_NUMERIC_COERCE],
    )
    if not value_cols:
        return fil_df
    if str(config.pm).upper() != "T":
        return _mean_fill(fil_df, value_cols, fil_df["CLUSTER"])

    try:
        return _run_resilient_with_report(
            fil_df,
            imp_method,
            config,
            date_index=date_index,
            dates_yyyymmdd=dates_yyyymmdd,
        )
    except Exception as exc:
        if fallback_mean:
            logging.getLogger(__name__).warning("Cluster PyMICE failed (%s); falling back to cluster mean.", exc)
            return _mean_fill(fil_df, value_cols, fil_df["CLUSTER"])
        raise


def impute_by_df(
    fil_df: pd.DataFrame,
    imp_method: str,
    config: ImputeConfig | Any | None = None,
    *,
    fallback_mean: bool = True,
) -> pd.DataFrame:
    """Impute across the full dataframe (no cluster split)."""
    config = _config_from_any(config)

    fil_df = coerce_numeric_impute_frame(fil_df)
    value_cols = [
        c
        for c in fil_df.columns
        if c != "_YEAR_BLOCK_" and pd.api.types.is_numeric_dtype(fil_df[c])
    ]
    if str(config.pm).upper() != "T":
        return _mean_fill(fil_df, value_cols)

    try:
        if fil_df.isna().any().any():
            return _run_mice_on_frame(
                fil_df,
                imp_method=imp_method,
                config=config,
                partition="collect",
            )
        return fil_df
    except Exception as exc:
        if fallback_mean:
            logging.getLogger(__name__).warning("Full-frame PyMICE failed (%s); falling back to mean.", exc)
            return _mean_fill(fil_df, value_cols)
        raise
