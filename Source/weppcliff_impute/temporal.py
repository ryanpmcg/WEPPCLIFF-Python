"""Temporal AR(1) observed-neighbor blending for imputed daily weather series."""

from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.typing import NDArray

_TEMPORAL_BLEND_COLS = ("MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL")


def _nearest_observed_indices(obs: NDArray[np.bool_]) -> tuple[NDArray[np.int_], NDArray[np.int_]]:
    """Return arrays of nearest observed left and right indices (-1 if none)."""
    n = len(obs)
    left = np.full(n, -1, dtype=int)
    right = np.full(n, -1, dtype=int)
    last = -1
    for i in range(n):
        if obs[i]:
            last = i
        left[i] = last
    nxt = -1
    for i in range(n - 1, -1, -1):
        if obs[i]:
            nxt = i
        right[i] = nxt
    return left, right


def _blend_series_ar1(
    orig: NDArray[np.float64],
    filled: NDArray[np.float64],
    *,
    phi: float,
    max_alpha: float,
) -> NDArray[np.float64]:
    """Blend imputed values toward nearest observed temporal neighbors via AR(1) decay."""
    obs = np.isfinite(orig)
    miss = ~obs & np.isfinite(filled)
    if not miss.any() or not obs.any():
        return filled
    left, right = _nearest_observed_indices(obs)
    out = filled.copy()
    for i in np.where(miss)[0]:
        li, ri = int(left[i]), int(right[i])
        wl = phi ** (i - li) if li >= 0 else 0.0
        wr = phi ** (ri - i) if ri >= 0 else 0.0
        w_sum = wl + wr
        if w_sum <= 1e-9:
            continue
        interp = (
            (wl * orig[li] + wr * orig[ri]) / w_sum
            if li >= 0 and ri >= 0
            else (orig[li] if li >= 0 else orig[ri])
        )
        alpha = min(max_alpha, max(wl, wr))
        out[i] = (1.0 - alpha) * filled[i] + alpha * interp
    return out


def apply_temporal_neighbor_blend(
    orig_df: pd.DataFrame,
    filled_df: pd.DataFrame,
    *,
    phi: float = 0.65,
    max_alpha: float = 0.75,
) -> pd.DataFrame:
    """Blend imputed daily temperature/dewpoint/wind speed toward observed neighbors.

    Preserves observed values untouched, decays smoothly to pure cross-sectional
    imputation inside long multi-week gaps, and enforces ``MIN_TEMP <= MAX_TEMP``,
    ``DP_TEMP <= MAX_TEMP``, and ``W_VEL >= 0``.
    """
    out = filled_df.copy()
    for col in _TEMPORAL_BLEND_COLS:
        if col not in orig_df.columns or col not in out.columns:
            continue
        orig = pd.to_numeric(orig_df[col], errors="coerce").to_numpy(dtype=np.float64)
        filled = pd.to_numeric(out[col], errors="coerce").to_numpy(dtype=np.float64)
        if len(orig) != len(filled):
            continue
        out[col] = _blend_series_ar1(orig, filled, phi=phi, max_alpha=max_alpha)

    if "MIN_TEMP" in out.columns and "MAX_TEMP" in out.columns:
        tmin = pd.to_numeric(out["MIN_TEMP"], errors="coerce").to_numpy(dtype=np.float64, copy=True)
        tmax = pd.to_numeric(out["MAX_TEMP"], errors="coerce").to_numpy(dtype=np.float64, copy=True)
        bad = np.isfinite(tmin) & np.isfinite(tmax) & (tmin > tmax)
        if bad.any():
            tmin[bad] = tmax[bad]
            out["MIN_TEMP"] = tmin
    if "DP_TEMP" in out.columns and "MAX_TEMP" in out.columns:
        dp = pd.to_numeric(out["DP_TEMP"], errors="coerce").to_numpy(dtype=np.float64, copy=True)
        tmax = pd.to_numeric(out["MAX_TEMP"], errors="coerce").to_numpy(dtype=np.float64, copy=True)
        bad = np.isfinite(dp) & np.isfinite(tmax) & (dp > tmax)
        if bad.any():
            dp[bad] = tmax[bad]
            out["DP_TEMP"] = dp
    if "W_VEL" in out.columns:
        out["W_VEL"] = pd.to_numeric(out["W_VEL"], errors="coerce").clip(lower=0.0)
    return out
