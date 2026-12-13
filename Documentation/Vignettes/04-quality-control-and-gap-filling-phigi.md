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
| **PHIGI (Recommended)** | `-id -pm -st -gf phigi -ir` | **Physics-Informed Hierarchical Generative Imputation (L0–L6)** | **Recommended default for all v2.1 production work** |

---

## Part 3: How PHIGI Works (Plain-English Guide to L0–L6)

Standard MICE treats solar radiation, temperature, wind direction, and precipitation as generic continuous columns. PHIGI fixes four structural failure modes:

| Layer | Name | What It Does |
| --- | --- | --- |
| **L0** | Astronomical Clear-Sky | Computes exact top-of-atmosphere / clear-sky radiation $R^{cs}(\text{lat}, \text{doy})$ from orbital geometry — never invents impossible sunlight. |
| **L1** | Köppen-Geiger Priors | Auto-detects climate zone (`-kg AUTO`) and loads calibrated regional priors for resilience when local observations are sparse (or 100% missing, like `SO_RAD` in GHCNd!). |
| **L2** | Weather-Type Mixtures | Fits seasonal synoptic weather regimes (e.g., clear/warm vs. overcast/wet days) so imputed variables stay mutually consistent. |
| **L3** | Directed Daily Posterior | Imputes cloud transmittance $\tau = \text{SO\_RAD} / R^{cs}$ (with `-tauqc`), reconstructs `SO_RAD`, then imputes `Tmax`/`Tmin` (enforcing $T_{\min} \le T_{\max}$), `Tdew` ($\le T_{\max}$), and circular wind vectors. |
| **L4** | Precipitation Hurdle | Two-stage wet/dry Bernoulli occurrence followed by wet-day depth/storm count — avoids turning dry days wet or causing donor drift. |
| **L5** | Storm-Template Generator | Resamples observed sub-daily storm profiles (with overlap trimming `DUR <= ANT` and 24-h clamping) so peak 30-min intensity $I_{30}$ and $EI_{30}$ remain realistic. |
| **L6** | Validation & Audit | Enforces Rules 1–7 on `.cli` output and writes `Imputation-Report.json`. |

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
