---
title: 'WEPPCLIFF 2.1 (Python): Physics-informed hierarchical gap filling and multi-climate validation for soil-erosion climate inputs'
tags:
  - Python
  - WEPP
  - CLIGEN
  - gap filling
  - PHIGI
  - PyMICE
  - erosivity
  - soil erosion
  - USLE
authors:
  - name: Ryan P. McGehee
    orcid: 0000-0003-0464-9774
    affiliation: "1"
affiliations:
  - name: Department of Agricultural and Biosystems Engineering, Iowa State University
    index: 1
date: 13 December 2026
bibliography: paper.bib
---

# Summary

Process-based soil-erosion models such as the Water Erosion Prediction Project [WEPP, @USDA:1995] and the USLE/RUSLE2 erosivity family [@Wischmeier:1978; @Renard:1997; @USDA:2013] depend directly on realistic daily meteorology and high-resolution sub-daily rainfall intensity. The original **WEPPCLIFF** software [@McGehee:2020] provided an R command-line workflow to quality-check station observations, gap-fill missing periods via multivariate chained equations [@vanBuuren:2011], separate storms, compute kinetic energy and erosion indices ($EI_{30}$), and write WEPP climate (`.cli`) files—preserving observed **breakpoint** precipitation rather than collapsing storms into synthetic CLIGEN summaries [@Nicks:1995; @USDA:2019].

**WEPPCLIFF 2.1 (Python)** is the open-source (AGPL-3.0) Python successor to R WEPPCLIFF. Beyond full functional parity with the R pipeline, version 2.1 introduces a modular, rigorously tested architecture (`<= 50` lines per production function), a three-state daily precipitation event model distinguishing observed dry days from gauge outages, seven-rule `.cli` structural and physical validation with cryptographic run provenance, an upgraded adaptive **PyMICE** staged engine (`-gf legacy`) [@PyMICE:2026], and **PHIGI** (*Physics-Informed Hierarchical Generative Imputation*, `-gf phigi`)—a directed seven-layer (`L0`–`L6`) gap-filling pipeline combining clear-sky solar astronomy [@Allen:1998], Köppen-Geiger priors [@Beck:2018], seasonal weather-type mixtures, AR(1) temporal neighbor blending, day-of-year stratified quantile wet-event resampling, and exact whole-day storm-template linkage. Validated across **230 US ASOS stations** (50 states plus Puerto Rico; 920 engine runs across Köppen groups A–D with zero errors), PHIGI outperforms legacy MICE on 82%–100% of stations across daily weather variables, eliminates rainfall mass collapse (`0.998` median mass ratio vs. `0.793`), reduces sub-daily $I_{30}$ peak-intensity bias from `-37.0%` to `+1.2%`, and runs `1.73×` faster.

# Statement of need

Continuous soil-erosion simulations routinely rely on outdated climate normals or synthetic weather-generator parameters because preparing clean, gap-free breakpoint climate files from real station networks is slow and error-prone [@Srivastava:2019; @McGehee:2018]. Operational experience with R WEPPCLIFF revealed four structural failure modes when all meteorological fields are imputed as generic continuous targets inside standard MICE:

1. **Unphysical solar radiation:** Imputing raw solar irradiance with linear or donor regression ignores latitude, day of year, and clear-sky physics, yielding values that exceed top-of-atmosphere limits or corrupt downstream evapotranspiration.
2. **Temporal discontinuity and circular distortion:** Cluster-only resampling ignores adjacent observed weather fronts across short 1–5 day gaps, while linear imputation of circular wind direction distorts prevailing wind sectors.
3. **Rainfall mass collapse:** Applying inverse-distance matching (`midastouch`) to right-skewed wet-day depths pulls imputed precipitation toward the mode of light events, systematically under-predicting cumulative water balance by 20%–50%.
4. **Sub-daily $I_{30}$ peak attenuation:** Even when daily totals are preserved, linearly resampling mismatched donor breakpoint templates or over-spacing consecutive intervals smears convective storm cores and severely under-predicts $I_{30}$ and $EI_{30}$—the primary drivers of sheet, rill, and interrill soil loss.

WEPPCLIFF 2.1 resolves each failure mode by enforcing physical laws where atmospheric physics is known, preserving empirical storm covariance and convective extremes where weather is stochastic, and evaluating performance with climate- and erosivity-aware metrics across hundreds of stations.

# Software architecture and innovations

## Core pipeline, three-state precipitation, and `.cli` safety

WEPPCLIFF 2.1 retains complete parity with R WEPPCLIFF—ingesting `.csv`, `.tsv`, delimited `.txt`, and existing `.cli` inputs; converting English or metric units (automatically converting default daily mean `SO_RAD` in $\text{W m}^{-2}$ to $\text{Langleys day}^{-1}$ via $\times 2.0650$ unless `SO_RAD` is explicitly exempted via `-u m SO_RAD`); running physical and empirical quality control (`-qc`: spikes, streaks, sticking, return-period filters); separating storms (`-tth 6.0` h, `-dth 1.27` mm); computing kinetic energy and $EI_{30}$ across six USDA equations (`R2`, `BF`, `MM`, `AH282`, `AH537`, `AH703`) plus user-defined expressions (`USER`); and exporting validated `.cli` files, CSV tables, and compressed `.npz` archives.

Version 2.1 adds three foundational engineering upgrades:

- **Three-state daily `EVENT` classification:** Before zero-precipitation rows are filtered, WEPPCLIFF snapshots observed dates on regular-interval gauges (e.g., 15-minute loggers) to distinguish wet (`1.0`), observed dry (`0.0`), and missing outage (`NA`) days, while automatically falling back to legacy `0`/`1` coding with calendar-month Poisson-Gamma outage detection on breakpoint-only records.
- **Rule 1–7 `.cli` validation:** Every generated `.cli` file is verified before atomic write for declared-vs-actual breakpoint counts (Rule 1), zero starter depth (Rule 2), monotonic timestamps with midnight-wrap handling (Rule 3), non-decreasing cumulative depth (Rule 4), $t \le 24.00\text{ h}$ (Rule 5), non-negative time (Rule 6), and 12 finite monthly header values within physical bounds (Rule 7). Failing files are diverted to `.cli.invalid`.
- **Reproducible CLI ergonomics:** Declarative `--config job.toml` files, `--seed` determinism (default `42`), `--quiet`, `--no-banner`, `--log-file`, and non-interactive `WEPPCLIFF_ACCEPT_LICENSE=1`.

## PHIGI hierarchical gap-filling engine (`L0`–`L6`)

When invoked with `-id -pm -st -gf phigi`, PHIGI executes seven auditable layers:

- **L0 (Clear-sky astronomy):** Computes FAO-56 extraterrestrial ($R_a$) and clear-sky surface radiation ($R^{cs}$) in Langleys/day [@Allen:1998], transforms observed solar radiation to dimensionless cloud transmittance $\tau = \text{SO\_RAD}/R^{cs}$, screens outliers outside `[0.05, 1.15]` (`-tauqc auto`), and models persistence with AR(1) $\rho = 0.45$.
- **L1 (Köppen-Geiger priors):** Resolves the station climate zone (`-kg AUTO` via 2° grid lookup [@Beck:2018]) to supply calibrated zone $\times$ season shrinkage priors when local observations are sparse.
- **L2 (Seasonal weather-type mixtures):** Fits per-season full-covariance Gaussian Mixture Models ($k \in [1, 4]$ selected by minimum BIC) over standardized `TAU`, `MIN_TEMP`, `MAX_TEMP`, `W_VEL`, and `DP_TEMP` strictly from local station observations.
- **L3 (Directed daily posterior + AR(1) temporal blend):** Imputes daily temperature, moisture, and circular wind conditionally within weather types (with optional PyMICE refinement when `-pm` is active), then blends imputed `MIN_TEMP`, `MAX_TEMP`, `DP_TEMP`, and `W_VEL` toward nearest observed neighbors with geometric AR(1) weights ($\phi = 0.65$, $\alpha_{\max} = 0.75$) and enforces hard physical bounds (`MIN_TEMP <= MAX_TEMP`, `DP_TEMP <= MAX_TEMP`, `W_VEL >= 0`).
- **L4 (Hurdle precipitation + DOY-stratified donors):** Separates occurrence from amount. `EVENT` is sampled from a running-persistence logistic MLE (`[1, τ, prev_wet, month dummies]`) calibrated per calendar month via bisection on the log-odds shift. Wet-day `(PRECIP, BPS, ELEN)` tuples are drawn from complete observed wet days within a $\pm 45$-day circular day-of-year window using **season-stratified jittered-quantile resampling without replacement** (avoiding L2 mild-cluster variance shrinkage), softly aligned to seasonal mean depth via empirical-Bayes clamping (`clip(0.85, 1.18)`, bounded to observed `[min, max]`), and linked by exact donor date.
- **L5 (Direct whole-day storm-template linkage):** Applies the exact observed donor `DayTemplate` linked from L4 (`bps == donor.bps`), eliminating linear-interpolation peak smearing and median-$I_{30}$ shrinkage, then enforces WEPPCLIFF's end-stamped non-overlap invariant (`DUR[i] <= ANT[i]`) without artificially stretching convective bursts.
- **L6 (Provenance & confidence):** Writes `Export/Imputation-Report.json` (`-ir`) recording layers executed, strategy tags, imputed counts, confidence tier (`high`/`medium`/`low`), environment versions, and the SHA-256 digest of the input file.

The staged **PyMICE** path (`-gf legacy`) remains available for backwards compatibility and comparison, upgraded in v2.1 with an adaptive Gibbs iteration cap (`-io 20`, using `maxit = 1` for single-column missingness and scaling `5..io` on multi-column gaps), predictive mean matching (`pmm`) on right-skewed wet-event attributes, and the shared AR(1) temporal neighbor blend.

# Multi-climate validation across 230 US stations

To test generalization across hydroclimates rather than relying on a single benchmark station, we evaluated upgraded **PHIGI** against upgraded **legacy MICE** across **230 complete 5-year (2019–2023) US ASOS stations** spanning all 50 states and Puerto Rico, pairing sub-daily precipitation from the Iowa Environmental Mesonet [@IEM:ASOS] with daily meteorology from NASA POWER [@NASA:POWER]. Stations span Köppen-Geiger climate groups **A** (tropical, $n = 8$), **B** (arid, $n = 36$), **C** (temperate, $n = 95$), and **D** (continental, $n = 91$). Each station was evaluated under two holdout scenarios: a **10% random holdout** (`holdout_random`) and a **60-day continuous summer block** (`seasonal_gap`), totaling **920 engine runs** with zero execution errors and zero temperature-order violations.

Consistent with erosion-modeling use, daily continuous meteorology is scored by holdout RMSE while precipitation is scored by wet/dry occurrence accuracy, holdout total mass ratio (`pred / true`, ideal `1.0`), wet-day depth relative bias, mean sub-daily $I_{30}$ relative bias, and 90th-percentile convective $I_{30}$ (`p90_i30`) relative bias.

| Metric (`N = 230` stations) | `holdout_random` MICE / PHIGI (med) | PHIGI win % (*p*) | `seasonal_gap` MICE / PHIGI (med) | PHIGI win % (*p*) |
| --- | ---: | ---: | ---: | ---: |
| `MIN_TEMP` RMSE (°C) | 3.48 / **3.12** | **97.4%** (`5.2e-39`) | 3.89 / **2.73** | **97.8%** (`5.0e-39`) |
| `MAX_TEMP` RMSE (°C) | 3.87 / **3.50** | **96.5%** (`6.2e-39`) | 4.24 / **2.87** | **96.5%** (`8.1e-39`) |
| `SO_RAD` RMSE (Ly/d) | 179.8 / **118.2** | **99.6%** (`1.8e-39`) | 176.9 / **122.4** | **99.1%** (`4.0e-39`) |
| `DP_TEMP` RMSE (°C) | 3.85 / **3.48** | **95.7%** (`4.5e-38`) | 4.40 / **3.34** | **91.7%** (`1.1e-34`) |
| `W_VEL` RMSE (m/s) | 1.24 / **1.16** | **97.0%** (`1.1e-38`) | 1.29 / **0.87** | **100.0%** (`1.7e-39`) |
| `W_DIR` RMSE (°) | 134.8 / **114.2** | **82.2%** (`1.8e-28`) | 118.0 / **92.9** | **90.0%** (`8.5e-29`) |
| Rainfall `mass_ratio` (ideal `1.0`) | 0.793 / **0.998** | **65.2%** (`4.7e-05`) | 0.805 / **1.039** | **59.8%** (`4.9e-04`) |
| Wet-day depth bias (ideal `0%`) | -20.4% / **+1.0%** | **67.0%** (`1.8e-05`) | -16.3% / **+5.3%** | **62.7%** (`1.6e-04`) |
| Mean $I_{30}$ bias (ideal `0%`) | -37.0% / **+1.2%** | **67.0%** (`2.3e-05`) | -38.5% / **-6.9%** | **63.6%** (`1.6e-03`) |
| 90th-pct $I_{30}$ bias (ideal `0%`) | -34.3% / **+0.9%** | **60.9%** (`0.090`) | -38.8% / **-5.3%** | **60.5%** (`0.041`) |
| Wet/dry `event_acc` | 0.572 / **0.611** | **70.4%** (`5.1e-16`) | **0.567** / 0.542 | 44.8% (`0.472`) |
| Runtime per station (s) | 15.40 / **8.89** | **95.7%** (`1.0e-38`) | 10.71 / **7.52** | **86.1%** (`3.3e-33`) |

Across both regimes, PHIGI delivers decisive, highly significant improvements in solar radiation (`-34%` and `-31%` RMSE), temperature, dewpoint, wind speed, wind direction, and runtime (`1.73×` faster on random gaps, `1.42×` faster on 60-day blocks), while eliminating the rainfall mass and $I_{30}$ under-prediction observed in legacy MICE (`mean_i30` median `7.87` vs. true `7.96` mm/30 min, `p90_i30` median `19.44` vs. true `18.46` mm/30 min). Two regime-specific nuances are transparently documented in the full per-climate tables (`Development/reports/multistation_200_summary.md`): hyper-arid stations with near-zero summer truth rain produce extreme ratio means for both engines (making medians essential), and on `seasonal_gap` PHIGI is slightly slower in arid class `B` (`4.65 s` vs. `4.26 s`, $p = 0.232$) and slightly lower in day-to-day summer occurrence accuracy in continental class `D` (`0.517` vs. `0.550`, $p = 0.049$) while still matching true wet-day counts (`25` vs. `25`) and slashing $I_{30}$ bias (`-14.0%` vs. `-41.0%`).

![Daily meteorological RMSE and runtime comparison across 230 US ASOS stations stratified by Köppen-Geiger climate groups A–D (`holdout_random` and `seasonal_gap`).](figures/fig_multistation_weather_runtime.png)

![Rainfall mass-ratio conservation and sub-daily peak intensity ($I_{30}$ and 90th-percentile $I_{30}$) fidelity across 230 US stations for PHIGI versus legacy MICE.](figures/fig_multistation_precip_i30.png)

# Usage and availability

```bash
# Quality control, PHIGI hierarchical gap filling, erosivity, exports, and audit JSON
weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y

# Declarative reproducible run via TOML configuration
WEPPCLIFF_ACCEPT_LICENSE=1 weppcliff --config job.toml --quiet --log-file run.log

# Reproduce the 230-station multi-climate benchmark
python Development/scripts/run_multistation_benchmark.py \
  --fetch --run --summarize --workers 20 --max-stations 230 \
  --scenarios holdout_random,seasonal_gap --seed 42
```

WEPPCLIFF-Python 2.1.0 is publicly archived under the GNU Affero General Public License v3.0 at [https://github.com/ryanpmcg/WEPPCLIFF-Python](https://github.com/ryanpmcg/WEPPCLIFF-Python) (release `v2.1.0`), with online Installer, User, Technical, and Tutorial guides plus downloadable PDFs at [https://ryanpmcg.github.io/WEPPCLIFF-Python/](https://ryanpmcg.github.io/WEPPCLIFF-Python/). The archival R v1.7.1 repository remains at [https://github.com/ryanpmcg/WEPPCLIFF](https://github.com/ryanpmcg/WEPPCLIFF) (tag `v1.7.1`), and the companion `PyMICE` library is maintained at [https://github.com/ryanpmcg/PyMICE](https://github.com/ryanpmcg/PyMICE).

# Acknowledgements

This work builds directly on the original R WEPPCLIFF design and erosion-modeling validation culture developed with colleagues at Purdue University and the USDA-ARS National Soil Erosion Research Laboratory [@McGehee:2020]. Multi-climate validation used public meteorological archives from the Iowa Environmental Mesonet [@IEM:ASOS] and NASA Langley Research Center POWER Project [@NASA:POWER].

# References
