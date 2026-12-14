"""L5 erosivity validation gates (I30 proxy) with K-candidate selection."""

from __future__ import annotations

import math
from typing import Callable

import pandas as pd

from Source.weppcliff_impute.ei_validate import (
    EIValidationResult,
    i30_proxy,
    validate_i30_against_donors,
)

__all__ = [
    "EIValidationResult",
    "i30_proxy",
    "validate_i30_against_donors",
    "select_best_i30_candidate",
]

_DEFAULT_K = 5


def select_best_i30_candidate(
    candidates: list[pd.DataFrame],
    donor_days: list[pd.DataFrame],
    *,
    min_ratio: float = 0.10,
    max_ratio: float = 25.0,
    donor_median: float | None = None,
) -> tuple[pd.DataFrame | None, EIValidationResult | None, int]:
    """
    L5.6: evaluate up to K imputed day sequences; return the first physically
    plausible candidate (ratio within [min_ratio, max_ratio]).

    Falls back to the candidate whose I30 ratio is closest to 1.0 in log-space
    so light storms are never cherry-picked upward toward extreme peaks.
    """
    if not candidates:
        return None, None, -1

    best_idx = 0
    best_dist = float("inf")
    best_result: EIValidationResult | None = None

    for idx, candidate in enumerate(candidates):
        if candidate.empty:
            continue
        result = validate_i30_against_donors(
            candidate, donor_days, min_ratio=min_ratio, donor_median=donor_median
        )
        if result.passed and result.ratio <= max_ratio:
            return candidate, result, idx
        dist = abs(math.log(max(result.ratio, 1e-6)))
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
            best_result = result

    return candidates[best_idx], best_result, best_idx


def generate_k_candidates(
    builder: Callable[[int], pd.DataFrame | None],
    *,
    k: int = _DEFAULT_K,
) -> list[pd.DataFrame]:
    """Build K candidate day sequences from a seeded builder callback."""
    out: list[pd.DataFrame] = []
    for seed in range(k):
        frame = builder(seed)
        if frame is not None and not frame.empty:
            out.append(frame)
    return out
