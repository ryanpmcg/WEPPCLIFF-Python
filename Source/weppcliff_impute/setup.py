"""Build PyMICE inputs from WEPPCLIFF imputation DataFrames."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from pymice.imputation_setup import make_blocks, make_method, make_predictor_matrix
from Source.weppcliff_impute.constraints import non_negative_posts, temperature_posts
from pymice.quickpred import quickpred
from pymice.types import VariableKind, VariableSpec


def resolve_imp_method(
    imp_method: str,
    *,
    im_override: str = "DEFAULT",
    quick_impute: bool = False,
) -> tuple[str, int | None]:
    """Map WEPPCLIFF config to PyMICE method and optional maxit cap."""
    method = str(imp_method).lower()
    if str(im_override).upper() != "DEFAULT":
        method = str(im_override).lower()
    maxit_cap: int | None = None
    if quick_impute:
        method = "cart"
        maxit_cap = 10
    return method, maxit_cap


def adaptive_maxit(
    n_complete: int,
    n_total: int,
    io_cap: int,
    *,
    n_missing_cols: int | None = None,
) -> int:
    """Choose MICE Gibbs iterations from missingness, capped by ``io_cap``.

    Single-column missingness needs only 1 iteration (fixed predictors do not
    change across Gibbs sweeps). Multi-column missingness scales from 5 to
    ``io_cap`` (default 20) as incomplete-row fraction grows.
    """
    cap = max(1, int(io_cap))
    if n_missing_cols is not None and n_missing_cols <= 1:
        return 1
    if n_total <= 0:
        return min(cap, 20)
    frac = n_complete / n_total
    return min(cap, max(5, int(np.ceil(50.0 - 50.0 * frac))))


def _encode_column(series: pd.Series, name: str) -> tuple[NDArray[np.float64], VariableSpec]:
    if str(series.dtype) == "category" or series.dtype == object:
        codes, uniques = pd.factorize(series, sort=True)
        codes = codes.astype(np.float64)
        codes[codes < 0] = np.nan
        if len(uniques) <= 2:
            return codes, VariableSpec(name=name, kind=VariableKind.BINARY, levels=(0.0, 1.0))
        levels = tuple(float(i) for i in range(len(uniques)))
        return codes, VariableSpec(name=name, kind=VariableKind.UNORDERED, levels=levels)
    vals = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    return vals, VariableSpec(name=name, kind=VariableKind.NUMERIC)


def dataframe_to_matrix(
    df: pd.DataFrame,
    column_names: list[str],
) -> tuple[NDArray[np.float64], list[VariableSpec]]:
    cols: list[NDArray[np.float64]] = []
    specs: list[VariableSpec] = []
    for name in column_names:
        col, spec = _encode_column(df[name], name)
        cols.append(col)
        specs.append(spec)
    return np.column_stack(cols), specs


def _build_predictor_matrix(
    matrix: NDArray[np.float64],
    names: list[str],
    *,
    use_quickpred: bool,
    mincor: float,
    minpuc: float,
) -> Any:
    if use_quickpred and matrix.shape[1] > 1:
        with np.errstate(divide="ignore", invalid="ignore"):
            return quickpred(
                matrix,
                mincor=mincor,
                minpuc=minpuc,
                column_names=names,
            )
    return make_predictor_matrix(names)


def _build_block_methods(
    names: list[str],
    specs: list[VariableSpec],
    where: NDArray[np.bool_],
    *,
    partition: str,
    method_str: str,
    skip_impute_columns: tuple[str, ...],
) -> tuple[Any, dict[str, str]]:
    blocks = make_blocks(names, partition=partition)
    methods = make_method(
        names,
        specs,
        where,
        blocks=blocks,
        method=method_str,
    )
    for skip in skip_impute_columns:
        if skip in methods:
            methods[skip] = ""
        j = names.index(skip) if skip in names else -1
        if j >= 0:
            where[:, j] = False
    return blocks, methods


def _resolve_plan_method_and_maxit(
    matrix: NDArray[np.float64],
    *,
    where: NDArray[np.bool_],
    imp_method: str,
    io_cap: int,
    quick_impute: bool,
    im_override: str,
) -> tuple[str, int]:
    n_complete = int(np.sum(np.all(~np.isnan(matrix), axis=1)))
    n_missing_cols = int(np.sum(np.any(where, axis=0)))
    method_str, maxit_cap = resolve_imp_method(
        imp_method,
        im_override=im_override,
        quick_impute=quick_impute,
    )
    maxit = adaptive_maxit(
        n_complete, matrix.shape[0], io_cap, n_missing_cols=n_missing_cols
    )
    if maxit_cap is not None:
        maxit = min(maxit, maxit_cap)
    return method_str, maxit


def build_mice_plan(
    df: pd.DataFrame,
    *,
    imp_method: str,
    io_cap: int = 20,
    quick_impute: bool = False,
    im_override: str = "DEFAULT",
    use_quickpred: bool = True,
    mincor: float = 0.2,
    minpuc: float = 0.05,
    partition: str = "scatter",
    seed: int = 42,
    skip_impute_columns: tuple[str, ...] = ("_YEAR_BLOCK_",),
) -> dict[str, Any]:
    """Assemble kwargs for ``pymice.mice()`` from a value-only DataFrame."""
    names = list(df.columns)
    matrix, specs = dataframe_to_matrix(df, names)
    where = np.isnan(matrix)
    pred = _build_predictor_matrix(
        matrix, names, use_quickpred=use_quickpred, mincor=mincor, minpuc=minpuc
    )
    for skip in skip_impute_columns:
        j = names.index(skip) if skip in names else -1
        if j >= 0:
            where[:, j] = False
    method_str, maxit = _resolve_plan_method_and_maxit(
        matrix, where=where, imp_method=imp_method, io_cap=io_cap,
        quick_impute=quick_impute, im_override=im_override,
    )
    blocks, methods = _build_block_methods(
        names, specs, where,
        partition=partition, method_str=method_str, skip_impute_columns=skip_impute_columns,
    )
    post = {**temperature_posts(names), **non_negative_posts(names)}
    return {
        "data": matrix,
        "column_names": names,
        "variable_specs": specs,
        "m": 1,
        "maxit": maxit,
        "method": methods,
        "predictor_matrix": pred,
        "blocks": blocks,
        "post": post,
        "seed": seed,
    }
