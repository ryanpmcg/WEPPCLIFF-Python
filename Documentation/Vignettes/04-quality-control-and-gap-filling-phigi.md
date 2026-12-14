# Vignette 4: Quality Control & Physics-Informed Gap-Filling (PHIGI)

> **Goal:** Understand how WEPPCLIFF cleans sensor errors (`-qc`), choose the right gap-filling engine, and interpret `Imputation-Report.json`.

## Part 1: Automated Quality Control (`-qc`)

Passing `-qc` runs a two-stage quality-control filter before gap-filling:

1. **Physical Limits (`-qcop p` or default `-qcop b`)**:
   - Rejects impossible values (e.g., `PRECIP < 0` or `> 2000 mm`, `SO_RAD < 0`, `W_VEL < 0`, out-of-range temperatures) and replaces them with `NA` for downstream gap-filling.
   - Enforces rate-of-change limits between consecutive observations.
2. **Statistical Anomaly Checks (`-qcop e` or default `-qcop b`)**:
   - **Streak check (`-strth`)**: flags flatlined/stuck sensors repeating identical values.
   - **Spike check (`-chkth`, `-spkth`)**: flags sudden single-step unphysical jumps.
   - **Stick check (`-stkth`)**: flags repeated QC failures.

---

## Part 2: Choosing a Gap-Filling Engine (`-id`)

When `-id` is enabled, WEPPCLIFF offers four tiers of gap-filling sophistication:

| Engine | CLI Flags | How It Works | When to Use |
| --- | --- | --- | --- |
| **Cluster Mean (Fallback)** | `-id` *(without `-pm`)* | Replaces NAs with calendar-cluster means | Quick legacy baseline only; smooths extremes |
| **Staged PyMICE FCS** | `-id -pm` | Multivariate MICE (`midastouch`) within seasonal/monthly clusters | Closest match to original R WEPPCLIFF |
| **PyMICE + Storm Templates** | `-id -pm -st` | Adds sub-daily storm donor resampling to protect $I_{30}$ / $EI_{30}$ | Legacy MICE workflows needing accurate erosivity |
| **PHIGI** | `-id -pm -st -gf phigi -ir` | **Physics-Informed Hierarchical Generative Imputation (L0–L6)** | **Recommended for production (opt-in via -gf phigi)** |

---

## Part 3: How PHIGI Works (Plain-English Guide to L0–L6)

Standard MICE treats solar radiation, temperature, wind direction, and precipitation as generic continuous columns. PHIGI fixes four structural failure modes:

| Layer | Name | What It Does |
| --- | --- | --- |
| **L0** | Astronomical Clear-Sky | Computes exact top-of-atmosphere / clear-sky radiation $R^{cs}(\text{lat}, \text{doy})$ from orbital geometry — never invents impossible sunlight. |
| **L1** | Köppen-Geiger Priors | Auto-detects climate zone (`-kg AUTO`) and loads calibrated regional priors for resilience when local observations are sparse (or 100% missing, like `SO_RAD` in GHCNd!). |
| **L2** | Weather-Type Mixtures | Fits seasonal synoptic weather regimes (e.g., clear/warm vs. overcast/wet days) so imputed variables stay mutually consistent. |
| **L3** | Directed Daily Posterior | Imputes cloud transmittance $\tau = \text{SO\_RAD} / R^{cs}$ (with `-tauqc`) and reconstructs `SO_RAD`, then imputes `Tmax`/`Tmin`, `Tdew`, and wind. Imputed `Tmax`, `Tmin`, `Tdew`, and `W_VEL` are blended toward the nearest observed neighbors with AR(1) temporal weights. Observed values stay unchanged, and $T_{\min} \le T_{\max}$ and $T_{\text{dew}} \le T_{\max}$ still hold. |
| **L4** | Precipitation Hurdle | Two-stage wet/dry Bernoulli occurrence, then wet-event `PRECIP`, `BPS`, and `ELEN` from ±45-day day-of-year, season-stratified quantile donors drawn without replacement, with a soft seasonal empirical-Bayes scale toward the observed seasonal wet-day mean. |
| **L5** | Storm-Template Generator | Uses the exact L4 donor day's observed storm template (fallback: a seasonal donor with the same breakpoint count). End-stamped overlap is preserved (`DUR <= ANT`) and breakpoint times stay inside the calendar day, so $I_{30}$ and $EI_{30}$ stay realistic. |
| **L6** | Validation & Audit | Enforces Rules 1–7 on `.cli` output and writes `Imputation-Report.json`. |

---

## 230-Station Multi-Climate Benchmark

PHIGI was scored against legacy MICE on **N = 230** US ASOS stations spanning Köppen A/B/C/D (A = 8, B = 36, C = 95, D = 91). The matrix is **920 runs** (230 stations × `holdout_random` and `seasonal_gap` × both engines) with **0 errors**.

On `holdout_random` (overall medians), PHIGI `mass_ratio` is **0.998**, `dep_rel_bias` is **+1.0%**, `i30_rel_bias` is **+1.2%**, and `p90_i30` is **+0.9%**. `SO_RAD` RMSE is **118.2 vs 179.8 Ly/d** (PHIGI vs MICE), and PHIGI is **1.73×** faster (median 8.888 s vs 15.4 s). Class-level tables for both protocols are in [multistation_200_summary.md](../../Development/reports/multistation_200_summary.md).

---

## Part 4: Reproducibility & Reading `Imputation-Report.json`

Always pass `--seed <int>` (default `42`) and `-ir` in production runs:

```bash
weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ir --seed 42 -la y
```

Two runs with `--seed 42` produce **byte-for-byte identical `.cli` SHA-256 hashes**.

Open `Export/Imputation-Report.json` to inspect what PHIGI did:

```json
{
  "engine": "phigi",
  "layers_used": ["L0", "L1", "L2", "L3_tau", "L4", "L5", "L6"],
  "confidence_tier": "high",
  "koppen_zone": "Dfb",
  "n_sorad_imputed": 195,
  "n_temp_imputed": 192,
  "n_moisture_wind_imputed": 398,
  "n_event_imputed": 0,
  "n_dry_days_enforced": 4376,
  "provenance": {
    "weppcliff_version": "2.1.0",
    "seed": 42,
    "input_file": "ASOS_BPT_KMQE.csv",
    "input_sha256": "fff8f87809b21cc8..."
  }
}
```

### How to Interpret `confidence_tier`
- **`high`**: Filled primarily from local weather-type donors and local storm templates.
- **`medium`**: Partially relied on Köppen regional priors (e.g., 100% missing solar radiation) or global fallbacks — review monthly averages carefully.
- **`low`**: Severe data gaps required parametric or FCS fallback — consider multi-station spatial donor gap-filling (`weppcliff-pro spatial-fill`, see Vignette 6).

---

**Previous:** [← Vignette 3: Preparing Your Own Data](03-preparing-your-own-weather-data.md) | **Next:** [Vignette 5: Erosivity, Batch Runs & TOML Configs →](05-erosivity-exports-and-reproducible-jobs.md)
