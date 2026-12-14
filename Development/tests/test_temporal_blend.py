"""Unit tests for AR(1) temporal observed-neighbor blending."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Source.weppcliff_impute.temporal import apply_temporal_neighbor_blend  # noqa: E402


def test_temporal_blend_anchors_short_gap_and_decays_on_long_gap() -> None:
    n = 60
    orig = pd.DataFrame(
        {
            "MIN_TEMP": np.full(n, 10.0),
            "MAX_TEMP": np.full(n, 20.0),
            "DP_TEMP": np.full(n, 8.0),
            "W_VEL": np.full(n, 3.0),
        }
    )
    # 1-day gap at index 5; 30-day gap at indices 20..49
    orig.loc[5, ["MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL"]] = np.nan
    orig.loc[20:49, ["MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL"]] = np.nan

    filled = orig.copy()
    filled.loc[5, ["MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL"]] = [0.0, 30.0, 0.0, 10.0]
    filled.loc[20:49, ["MIN_TEMP", "MAX_TEMP", "DP_TEMP", "W_VEL"]] = [0.0, 30.0, 0.0, 10.0]

    out = apply_temporal_neighbor_blend(orig, filled, phi=0.65, max_alpha=0.75)

    # Observed rows stay identical
    assert float(out.loc[4, "MIN_TEMP"]) == 10.0
    # 1-day gap blends strongly (alpha=0.65) toward observed neighbor 10.0
    assert abs(float(out.loc[5, "MIN_TEMP"]) - 6.5) < 1e-6
    # Center of 30-day gap decays nearly completely back to cross-sectional fill 0.0
    assert abs(float(out.loc[35, "MIN_TEMP"]) - 0.0) < 0.05


def test_temporal_blend_enforces_physical_bounds_on_pandas3_views() -> None:
    orig = pd.DataFrame(
        {
            "MIN_TEMP": [5.0, np.nan, 5.0],
            "MAX_TEMP": [15.0, np.nan, 15.0],
            "DP_TEMP": [4.0, np.nan, 4.0],
            "W_VEL": [2.0, np.nan, 2.0],
        }
    )
    filled = pd.DataFrame(
        {
            "MIN_TEMP": [5.0, 25.0, 5.0],
            "MAX_TEMP": [15.0, 10.0, 15.0],
            "DP_TEMP": [4.0, 20.0, 4.0],
            "W_VEL": [2.0, -5.0, 2.0],
        }
    )
    out = apply_temporal_neighbor_blend(orig, filled)
    assert (out["MIN_TEMP"] <= out["MAX_TEMP"]).all()
    assert (out["DP_TEMP"] <= out["MAX_TEMP"]).all()
    assert (out["W_VEL"] >= 0.0).all()
