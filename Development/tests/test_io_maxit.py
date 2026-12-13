"""Tests for adaptive MICE iteration cap (-io) and single-column maxit=1 fast path."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Source.args import assign_empty_args  # noqa: E402
from Source.config import WeppcliffConfig  # noqa: E402
from Source.weppcliff_impute.adapter import ImputeConfig  # noqa: E402
from Source.weppcliff_impute.setup import adaptive_maxit, build_mice_plan  # noqa: E402


def test_default_io_is_20() -> None:
    cfg = WeppcliffConfig()
    assert cfg.io == 20
    assign_empty_args(cfg)
    assert cfg.io == 20
    assert ImputeConfig().io == 20


def test_single_missing_column_always_uses_maxit_1() -> None:
    assert adaptive_maxit(50, 100, io_cap=100, n_missing_cols=1) == 1
    assert adaptive_maxit(95, 100, io_cap=20, n_missing_cols=0) == 1

    df = pd.DataFrame(
        {
            "A": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            "B": [10.0, np.nan, 30.0, np.nan, 50.0, 60.0],
            "C": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        }
    )
    plan = build_mice_plan(df, imp_method="midastouch", io_cap=100)
    assert plan["maxit"] == 1


def test_multi_missing_columns_scale_with_missingness_and_respect_io_cap() -> None:
    assert adaptive_maxit(95, 100, io_cap=20, n_missing_cols=2) == 5
    assert adaptive_maxit(80, 100, io_cap=20, n_missing_cols=2) == 10
    assert adaptive_maxit(50, 100, io_cap=20, n_missing_cols=2) == 20
    assert adaptive_maxit(20, 100, io_cap=50, n_missing_cols=2) == 40
    assert adaptive_maxit(50, 100, io_cap=1, n_missing_cols=2) == 1

    df = pd.DataFrame(
        {
            "A": [1.0, np.nan, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0],
            "B": [10.0, 20.0, np.nan, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0],
            "C": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        }
    )
    plan = build_mice_plan(df, imp_method="midastouch", io_cap=20)
    assert plan["maxit"] == 10
