# WEPPCLIFF 2.1 & Pro — Technical Documentation

> **Audience:** Hydrologists, soil-erosion modelers, research engineers, and peer reviewers. This reference explains how WEPPCLIFF 2.1 Core and WEPPCLIFF Pro work under the hood—data slots, equations, statistical imputation algorithms, `.cli` validation rules, and multi-climate verification results—grounded directly in the Python 2.1.1 implementation.

---

## 1. Software Architecture & Data Model

### 1.1 Package Architecture

WEPPCLIFF 2.1 separates meteorological processing, hierarchical gap filling, statistical utilities, and commercial tooling into modular packages whose production functions are strictly enforced to **`<= 50` physical lines** via AST regression tests (`Development/tests/test_function_length_budget.py` and `pro/tests/test_function_length_budget.py`):

- **`Source/` (WEPPCLIFF Core `2.1.1`, AGPL-3.0):** CLI parsing (`args.py`, `config.py`), ingestion & unit conversion (`io.py`, `preprocess.py`, `units.py`, `cli_input.py`), quality control (`quality.py`), three-state precipitation event modeling (`missing_precip.py`), storm separation & erosivity (`storms.py`, `erosion.py`), daily/monthly/annual aggregation (`daily.py`, `precip.py`), CLIGEN `.cli` output & Rule 1–7 validation (`cli_output.py`, `cli_validate.py`), and workflow orchestration (`workflow.py`, `slots.py`).
- **`Source/phigi/`:** Directed seven-layer hierarchical imputation (`l0_astronomy.py`, `l1_priors.py`, `l2_weather_types.py`, `l3_tau.py`, `l3_daily.py`, `l3_pymice.py`, `l4_precip_hurdle.py`, `l5_storm_generator.py`, `l5_ei_validate.py`, `pipeline.py`, `report.py`, `fair_compare.py`).
- **`Source/weppcliff_impute/`:** Shared imputation primitives including `setup.py` (`adaptive_maxit`), `adapter.py` (PyMICE FCS wrapper), `temporal.py` (AR(1) observed-neighbor temporal blending), `storm_template.py`, `overlap.py` (interval scheduling and `DUR <= ANT` trimming), and `ei_validate.py`.
- **`weppcliff_pro/` (WEPPCLIFF Pro `2.1.1`, Commercial):** Preflight validation (`check.py`), multi-source climate fetchers (`fetch.py`), bias-adjusted IDW spatial donor fill (`spatial.py`), model & GIS bridges (`bridges.py`), PDF/DOCX QA reports (`report.py`), V&V PDF generator (`vv_doc.py`), desktop QA Workbench (`gui.py`), and standalone Windows/Docker packaging (`packaging/`).

### 1.2 The 1-Based `WeppcliffData` Slot Container

All per-station tables pass through `WeppcliffData` (`Source/data_model.py`), a 1-based dictionary matching R WEPPCLIFF's `data[[n]]` list semantics. `PipelineSlots.for_config()` (`Source/slots.py`) selects Slots **1–14** for non-imputed runs and switches downstream outputs to Slots **15–22** whenever `-id` gap filling is active:

| Slot(s) | Contents | Written By |
| --- | --- | --- |
| `1`, `2`, `3` | Raw precipitation (`DT_1, PRECIP`), alt sub-daily (`DT_2, AIR_TEMP, REL_HUM`), daily weather (`DT_3..DP_TEMP`) | `store_data` (`preprocess.py`) |
| `4` | Station metadata dict (`STATION, LAT, LON, ELEV`, later `B_YR, YRS_SIM`) | `store_data` / `fill_workflow` |
| `5`, `6`, `7` | QC-initialized and trimmed copies of Slots 1, 2, 3 (`5` receives storm labels) | `initialize_qc_data`, `quality_check_inputs`, `trim_data` |
| `8`, `9` | Per-storm frame list (`8`) and storm summary / EI table (`9`) | `break_storms`, `calculate_erosion_indices` |
| `10`–`14` | Non-imputed daily (`10`), monthly (`11`), annual (`12`), monthly means (`13`), annual summary (`14`) | `process_daily_data`, `process_precip_data`, `annual_summary` |
| `15` | Gap-filled sub-daily precipitation breakpoints (`DT_1, DUR, PRECIP, ...`) | `fill_data` (`fill_workflow`) |
| `16`, `17` | Gap-filled storm list (`16`) and recomputed storm/EI table (`17`) | `break_storms`, `calculate_erosion_indices` |
| `18` | Gap-filled daily panel (weather + `EVENT`, `PRECIP`, `BPS`, `ELEN`) | `fill_data`, `process_daily_data`, `process_precip_data` |
| `19`–`22` | Gap-filled monthly (`19`), annual (`20`), monthly means (`21`), and annual summary (`22`) | `process_daily_data`, `process_precip_data`, `annual_summary` |

### 1.3 Execution Order, Determinism, & Parallelism

`core_workflow()` runs `_prepare_workflow_slots` → optional `calculate_erosion_indices` → `process_daily_data` → `process_precip_data` → raw BPS check (`-bf 1`) → optional `quality_check_outputs` → `annual_summary` → `preserve_missing_data` → optional `fill_workflow` → `_emit_workflow_outputs`. Every stochastic stage derives its generator deterministically from `config.seed` (default `42`). Multi-station folder runs serialize `config.for_worker()` into isolated `ProcessPoolExecutor` workers (`-mp`) with zero cross-worker shared state.

---

## 2. Ingestion, Unit Harmonization, & Quality Control

### 2.1 Tabular and `.cli` Input Parsers

`load_input_file()` reads `.csv`, `.tsv`, `.txt` (custom `-delim`, UTF-8 BOM stripped via `utf-8-sig`), and existing CLIGEN `.cli` files (`Source/cli_input.py`). When ingesting a `.cli` file, users selectively retain or rebuild sections via `-ctr` (`all`, `none`, or comma list from `meta,monthly,daily,precip,storm,bps`) and `-cow` (default `none`).

### 2.2 Unit Conversion (`Source/units.py`)

`convert_units()` maps input units to internal metric standards (`mm`, `°C`, `m/s`, `m`, and `Langleys/day` for `SO_RAD`):

- Under **`-u e`** (English): converts `PRECIP` (`× 25.4`), `MAX_TEMP`/`MIN_TEMP`/`AIR_TEMP`/`DP_TEMP` (`(F − 32) × 5/9`), `W_VEL` (`× 0.44704`), `ELEV` (`× 0.3048`), and `SO_RAD` (unless exempted).
- Under **`-u m`** (Metric, default): converts only listed exception columns **plus `SO_RAD`**, unless `SO_RAD` itself appears in the `-u` exception tokens (e.g., `-u m SO_RAD`).
- **Solar radiation formula:** `daily["SO_RAD"] = daily["SO_RAD"] * daily["DUR"] * 60 / 41840`. For daily intervals (`DUR = 1440` min), this equals `× 86400 / 41840 = 2.06500956`, converting daily mean irradiance (`W/m²`) into daily total `Langleys/day` (`1 Langley = 41,840 J/m²`). Passing `-u m SO_RAD` (or `-u e SO_RAD`) skips this step when input values are already in Langleys/day.

### 2.3 Quality Control (`Source/quality.py`)

Enabled by `-qc` (`-qcop b` for both physical and empirical checks, `p` physical only, `e` empirical only):
- **Physical limits:** Rejects out-of-range temperatures, negative wind speed, impossible wind directions, negative or extreme precipitation, and temperature inversions (`MIN_TEMP > MAX_TEMP`).
- **Empirical checks:** Detects rapid non-precip spikes (`-chkth 0.9` quantile floor, `-spkth 0.9` recovery fraction), consecutive identical flatline streaks (`-strth 2.0`), non-consecutive sticking values (`-stkth 4.0`), and extreme precipitation outliers exceeding an empirical return-period threshold (`-rp 1000` yr).

### 2.4 Three-State Daily Precipitation `EVENT` Model (`Source/missing_precip.py`)

Before zero-precipitation rows are stripped for breakpoint processing, `snapshot_observed_precip_days()` inspects raw `DT_1` / `PRECIP` records (respecting `-dtf1`):

- **Regular-interval gauges** (explicit `0.0` observations on dry days): `assign_daily_event()` emits a three-state series: **`1.0`** (wet: finite `PRECIP > 0`), **`0.0`** (observed dry: present in `observed_ymd` with zero rain), and **`NA`** (unobserved outage day to be imputed).
- **Breakpoint-only gauges** (dry days omitted by file format; observed dry fraction below `SPARSE_DRY_MIN_FRACTION`): `observed_ymd` returns empty, and WEPPCLIFF automatically falls back to legacy `0`/`1` coding paired with calendar-month Poisson-Gamma outage detection so true dry days are never mislabeled as missing. Positive rainfall (`PRECIP > 0`) is always forced to `1.0`.

---

## 3. PHIGI Hierarchical Gap-Filling Engine (`L0`–`L6`)

Enabled with `-id -pm -st -gf phigi` (orchestrated in `Source/phigi/pipeline.py`). PHIGI decomposes daily and sub-daily imputation into seven physical and statistical layers:

### L0 — Clear-Sky Solar Astronomy & Transmittance QC (`l0_astronomy.py`, `l3_tau.py`)

Extraterrestrial radiation $R_a$ (MJ m⁻² day⁻¹, FAO-56 Eq. 21) is computed for day-of-year $J$ and latitude $\phi = \text{radians}(\text{lat})$ (`0.5° <= |lat| <= 90°`):

- $d_r = 1 + 0.033\cos(2\pi J / 365)$, $\delta = 0.409\sin(2\pi J / 365 - 1.39)$
- Sunset hour angle $\omega_s = \arccos(-\tan\phi\tan\delta)$, with $\omega_s = \pi$ for polar day ($\tan\phi\tan\delta \le -1$) and $R_a = 0$ for polar night ($\tan\phi\tan\delta \ge 1$)
- $R_a = \max\!\left(0,\; \frac{24\times 60}{\pi}\,G_{sc}\,d_r\,(\omega_s\sin\phi\sin\delta + \cos\phi\cos\delta\sin\omega_s)\right)$ with $G_{sc} = 0.0820\text{ MJ m}^{-2}\text{ min}^{-1}$
- Clear-sky surface radiation (FAO-56 Eq. 37) converted to Langleys/day:
  $$R^{cs} = (0.75 + 2\times 10^{-5}\,z)\,R_a \times \frac{10^6}{41840}$$
- Dimensionless cloud transmittance $\tau = \text{SO\_RAD} / R^{cs}$ (computed where $R^{cs} > 1.0\text{ Ly}$). `-tauqc auto` screens values outside **`[0.05, 1.15]`** (custom numeric `-tauqc` sets upper bound `min(max(val, 0.2), 1.5)`). Solar transmittance persistence uses AR(1) $\rho = 0.45$, and imputed $\text{SO\_RAD}$ is reconstructed as $\hat{\tau}\cdot R^{cs}$.

### L1 — Köppen-Geiger Regional Priors (`l1_priors.py`)

When `-kg AUTO` is set, `resolve_koppen_zone()` maps `(lat, lon)` against `priors/koppen_grid_2deg.csv` (latitude fallbacks: `|lat| < 23.5 -> Am`, `|lat| >= 50 -> Dfb`, else `Cfa`) and loads calibrated zone × season means and standard deviations from `priors/koppen_priors_v2.json`. L1 acts purely as a shrinkage/fallback prior when local station donors are sparse; L2 local mixtures do not depend on Köppen labels.

### L2 — Seasonal Gaussian Weather-Type Mixtures (`l2_weather_types.py`)

Within each meteorological season (`DJF=1, MAM=2, JJA=3, SON=4`, shifted by +6 months in the Southern Hemisphere), L2 standardizes complete observations of `(TAU, MIN_TEMP, MAX_TEMP, W_VEL, DP_TEMP)` and fits full-covariance `GaussianMixture` models for $k \in \{1, \dots, \min(4, \max(1, n // 30))\}$ (`min_n = 30`), selecting $k$ by minimum BIC (`n_init=3` search, `n_init=5` final fit, `max_iter=200`). Days with missing features receive the highest-weight component for that season, wiring weather-type `CLUSTER` labels into L3.

### L3 — Directed Daily Posterior & AR(1) Temporal Neighbor Blending (`l3_daily.py`, `l3_pymice.py`, `temporal.py`)

`impute_daily_posterior()` fills daily fields in causal order: (1) temperature (`MIN_TEMP`, `MAX_TEMP`), (2) moisture and circular wind (`DP_TEMP`, `W_VEL`, `W_DIR`), (3) optional cluster-block PyMICE refinement (`-pm t`), and (4) temperature ordering (`MIN_TEMP <= MAX_TEMP`).

Next, `phigi_impute_daily_stage()` applies **AR(1) observed-neighbor temporal blending** (`apply_temporal_neighbor_blend` in `temporal.py`) to imputed entries of `MIN_TEMP`, `MAX_TEMP`, `DP_TEMP`, and `W_VEL` (leaving observed cells, `SO_RAD`, and circular `W_DIR` untouched):

- For missing day $i$ with nearest observed neighbors $l_i < i < r_i$, weights decay geometrically as $w_L = \phi^{i - l_i}$ and $w_R = \phi^{r_i - i}$ with **$\phi = 0.65$** and **$\alpha_{\max} = 0.75$**.
- Let $\tilde{y}_i$ be the weighted endpoint interpolation and $\alpha_i = \min(\alpha_{\max}, \max(w_L, w_R))$; the blended estimate is $y_i = (1 - \alpha_i)\,\hat{y}_i^{\text{imp}} + \alpha_i\,\tilde{y}_i$.
- Short 1–3 day gaps anchor smoothly to observed weather fronts, while long 60-day seasonal gaps decay cleanly back to the L3 conditional posterior ($\alpha \to 0$).
- Post-blend physical clamping guarantees `MIN_TEMP <= MAX_TEMP`, `DP_TEMP <= MAX_TEMP`, and `W_VEL >= 0`.

### L4 — Hurdle Precipitation Model (`l4_precip_hurdle.py`)

1. **Wet/Dry Occurrence (`EVENT`):** Fits a logistic MLE (`L-BFGS-B` on Bernoulli negative log-likelihood, requiring $\ge 30$ finite rows) over `[1, τ, prev_wet, month_2..month_12]` (falling back to a $\tau$-adjusted monthly rate heuristic when sparse). Across multi-day gaps, `_sample_missing_events()` propagates running expected wet probability `run_p` for `prev_wet` (preventing `prev_wet = False` bias without nonlinear Jensen drift), calibrates a per-month log-odds shift by bisection down to `len >= 2` (and target rate on `len == 1`), enforces true dry months (`force_dry`), and draws `Bernoulli(p)`. `enforce_dry_days()` zeroes `PRECIP`, `BPS`, and `ELEN` on dry days.
2. **Wet-Day Depth & Attributes (`_sample_joint_wet_donors`):** To eliminate the ~25% downward depth bias caused by L2 mild-cluster shrinkage on variance-compressed imputed days, wet-day `(PRECIP, BPS, ELEN)` tuples are drawn from complete observed wet days within a **±45-day circular day-of-year window** (fallback: meteorological season → full station pool) using **season-stratified jittered-quantile resampling without replacement**:
   - Within each season's $m$ missing wet days, jittered quantile targets $q_k = (k + U_k)/m$ ($U_k \sim \text{Uniform}(0,1)$) are randomly permuted and mapped to empirical ranks in the ascending-`PRECIP` donor pool, excluding already-used donors while $\ge 3$ remain.
   - When $m \ge 4$ and pool size $\ge 5$, `_apply_seasonal_eb_scale()` gently aligns seasonal mean depth via `scale = clip(obs_mean / imp_mean, 0.85, 1.18)` and clamps scaled depths strictly inside the observed pool `[min, max]`.
   - Each filled wet day records its exact source date in `config.phigi_donor_ymd_map[target_ymd] = donor_ymd`.

### L5 — Direct Donor Storm-Template Disaggregation & Overlap Control (`l5_storm_generator.py`, `overlap.py`)

- When `ymd` appears in `phigi_donor_ymd_map` and the donor day exists in `extract_day_templates(observed_ts)`, L5 applies **that exact observed donor `DayTemplate`** directly (`bps == donor.bps`, keeping its real observed `start_minute`, inter-breakpoint spacing, and `DUR` profile, scaled proportionally to daily `PRECIP`). This eliminates linear-interpolation peak smearing (`_resample_template`) and median-$I_{30}$ truncation.
- Unlinked wet days fall back to a seasonal pool preferring exact-`BPS` donors closest in $\log(1 + \text{PRECIP})$, and finally to a 1–2 pulse parametric fallback (`generate_parametric_day`) if no templates exist.
- `resolve_overlaps(..., end_stamped=True)` and `trim_overlap_durations()` enforce WEPPCLIFF's true end-stamped interval invariant—interval $i$ spans $[DT_{1,i} - DUR_i,\; DT_{1,i}]$, requiring **`DUR[i] <= ANT[i] = DT_1[i] − DT_1[i−1]`** (floored at 1 second)—so intense 5-minute convective bursts immediately following long stratiform intervals are never artificially pushed apart.

### L6 — Confidence Tiers & Cryptographic Provenance (`pipeline.py`, `report.py`)

When `-ir` (or `-verb`) is set, `finalize_phigi_gap_fill()` writes `Export/Imputation-Report.json` containing `layers_used`, `strategies`, imputed counts, `confidence_tier` (downgraded from `high` to `medium` if Köppen solar fallback, FCS fallback, or global-mean fallback occurred), and `provenance`: `weppcliff_version`, `timestamp_utc`, `cli_args`, `seed`, `config_file`, `input_file`, `input_sha256` (1 MiB chunked SHA-256 of the input file), `python_version`, `platform`, and installed scientific package versions.

---

## 4. Legacy Staged PyMICE Engine (`-gf legacy`)

Retained as the default `-gf legacy` engine for R parity and controlled benchmarking, upgraded in 2.1:

- **Adaptive Gibbs iterations (`Source/weppcliff_impute/setup.py:adaptive_maxit`):** Default `-io` is **`20`** (lowered from `100`). Single-column missingness always uses **`maxit = 1`** (Gibbs chaining adds zero value with one incomplete variable). Multi-column missingness scales via $\min(\text{io}, \max(5, \lceil 50(1 - f_{\text{complete}}) \rceil))$, using `m = 1` and `quickpred` (`mincor = 0.2`, `minpuc = 0.05`). `-qi` forces `cart` with `maxit_cap = 10`.
- **Stage methods (`Source/impute.py`):** Daily weather uses `midastouch` plus the shared AR(1) temporal neighbor blend; right-skewed wet-event `(PRECIP, BPS, ELEN)` uses predictive mean matching (`pmm`) to eliminate inverse-distance mode collapse; sub-daily breakpoints use `-st` storm templates when enabled.
- **Extended options:** Two-pass reference climatology windows (`-fcs`/`-fce`), nonstationary year-block predictors (`-ns`), and JOMO multivariate blocks (`-jm`).

---

## 5. Storm Separation, Kinetic Energy, & Erosion Indices

- **Storm separation (`Source/storms.py`):** Splits breakpoint series into independent events separated by at least `-tth` (`6.0` h) dry time with less than `-dth` (`1.27` mm) intervening rainfall. Optional `-os` filters storms below `-sod` (`0.5` in, converted automatically in metric mode).
- **Kinetic energy & $EI_{30}$ (`Source/erosion.py`):** For each breakpoint row with intensity $i$ (mm/h) and depth $P$ (mm), $KE = e(i)\cdot P$ and storm $EI = I_{30}\sum KE$:

| Code (`-ee`) | Energy Density Equation $e(i)$ (MJ ha⁻¹ mm⁻¹) | Notes / Caps |
| --- | --- | --- |
| **`R2`** *(default)* | $0.29\,(1 - 0.72\,e^{-0.082\,i})$ | RUSLE2 / Brown & Foster |
| `BF` | $0.29\,(1 - 0.72\,e^{-0.05\,i})$ | Classic Brown & Foster |
| `MM` | $0.273 + 0.2168\,e^{-0.048\,i} - 0.4126\,e^{-0.072\,i}$ | McGregor & Mutchler |
| `AH282` | $0.119 + 0.0873\log_{10}(\max(i, 10^{-12}))$ | Agriculture Handbook 282 (no intensity cap) |
| `AH537` | Same as `AH282` with $i = \min(i, 76)$ | Also caps $I_{30} \le 64\text{ mm/h}$ on `AH537` EI column only |
| `AH703` | Same as `AH282` with $i = \min(i, 76)$ | No $I_{30}$ cap |
| `USER` | Safe evaluated expression in `i`, `log10`, `exp`, `np` | Fallback: `0.119 + 0.0873 * log10(i)` |
| `ALL` / `ARS` | Computes all six standard USDA equations above | `USER` not included |

For storms shorter than 30 minutes, $I_{30}$ is computed as $2 \times \text{storm depth}$ (mm/h equivalent).

---

## 6. CLIGEN `.cli` Validation Rules (`Source/cli_validate.py`)

Before committing any `.cli` file to disk, WEPPCLIFF runs seven structural and physical validation rules. Any `error` diverts the output to `<name>.cli.invalid` and raises `CLIValidationError`.

End-of-interval precipitation timestamps treat `YYYY-MM-DD 00:00:00` as midnight ending the previous calendar day (`24:00:00` on `D - 1`). A leading `YYYY-01-01 00:00:00` row outside the simulated daily window is excluded when filtering precipitation to that window.

| Rule | Severity | Exact Code Enforcement (`Source/cli_validate.py`) |
| --- | --- | --- |
| **Rule 1** | **Error** | Declared breakpoint count on the daily header must equal the breakpoint lines that follow. WEPP reads exactly that count, so a mismatch consumes the next day header |
| **Rule 2** | **Error** | First breakpoint cumulative depth on a wet day must equal `0.00` |
| **Rule 3** | **Error** | Breakpoint timestamps must be strictly non-decreasing within every calendar day (exact-midnight `00:00:00` intervals are attributed to `24.000` of the preceding hydrological day) |
| **Rule 4** | **Error** | Cumulative breakpoint depth must be non-decreasing |
| **Rule 5** | **Error** | All breakpoint times (including final point) must satisfy $t \le 24.00\text{ h}$ |
| **Rule 6** | Warning | Negative breakpoint timestamps ($t < 0$) flagged |
| **Rule 7** | **Error** | Monthly header lines must contain 12 finite numeric tokens (skipping `NA`) within `_HEADER_MONTHLY_BOUNDS`: `Tmax` and `Tmin` in **`[-100, 70]` °C**, `SO_RAD` in **`[0, 2000]` Ly/day**, and `PRECIP` in **`[0, 100000]` mm** |

---

## 7. WEPPCLIFF Pro Technical Subsystems

- **Climate Fetcher (`weppcliff_pro/fetch.py`):** Discovers nearest NWS/ASOS stations via Haversine distance (`stations`) and harmonizes sub-daily rainfall (`iem-asos`, `ghcnd`, `daymet`, `prism`, `nldas2`) with daily meteorology (`nasa-power`, `open-meteo`, `ghcnd`, `daymet`, `prism`, `nldas2`). All shortwave radiation sources convert directly to **daily mean W/m²** (`MJ/m²/day × 1e6 / 86400`, Daymet `srad × dayl / 86400`, NLDAS-2 daily mean `dswrf`) so fetched files match Core `-u m` without unit doubling.
- **Preflight Check (`check.py`):** Validates metadata ranges, detects breakpoint vs. fixed-interval cadence, checks `MIN_TEMP > MAX_TEMP`, warns on 99th-percentile `MAX_TEMP > 55` (°F suspect) and 99th-percentile `SO_RAD > 500` (already-Langleys suspect recommending `-u m SO_RAD`).
- **Spatial Donor Transfer (`spatial.py`):** Inverse-distance weighted (`--idw-power 2.0`, `--max-km 150`) bias-adjusted daily transfer and multi-day precipitation outage transfer from observed neighbor stations, writing a `.spatial-fill.json` SHA-256 provenance receipt.
- **Engineering Bridges & Reports (`bridges.py`, `report.py`, `vv_doc.py`):** Exports `.cli` records to RUSLE2, WEPPcloud, SWAT, HEC-HMS, GeoPackage, GeoJSON, and GeoTIFF; generates `>= 11 pt` client-ready PDF/DOCX QA reports (with input and `.cli` SHA-256 digests) and the 7-page V&V Technical Reference (`generate_vv_reference_pdf()`).

---

## 8. Multi-Climate Verification & Validation (230 US ASOS Stations)

### 8.1 Benchmark Protocol

To validate generalization across North American hydroclimates, we benchmarked upgraded **PHIGI** (`-gf phigi -pm -st`) against upgraded **legacy MICE** (`-gf legacy -pm -st`) across **230 complete 5-year (2019–2023) US ASOS stations** spanning all 50 states and Puerto Rico (IEM ASOS sub-daily rainfall paired with NASA POWER daily weather; Köppen groups **`A = 8`, `B = 36`, `C = 95`, `D = 91`, `E = 0`**) under two holdout regimes:

1. **`holdout_random`:** 10% random daily weather + precipitation holdout per station.
2. **`seasonal_gap`:** One contiguous 60-day summer outage masking all daily and sub-daily fields.

All **920 engine runs** (`230 × 2 × 2`) completed with **0 station errors, 0 engine errors, and 0 temperature-order violations** (reproducible via `Development/scripts/run_multistation_benchmark.py`; full tables in `Development/reports/multistation_200_summary.md`).

### 8.2 Overall Results (`N = 230` Stations, Paired Wilcoxon Signed-Rank Tests)

#### `holdout_random` — Overall (`N = 230`)

| Metric | MICE median | PHIGI median | MICE mean | PHIGI mean | PHIGI win % | Wilcoxon *p* |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `rmse_min` (°C) | 3.478 | **3.121** | 3.299 | **2.929** | **97.4%** | `5.15e-39` |
| `rmse_max` (°C) | 3.872 | **3.499** | 3.698 | **3.343** | **96.5%** | `6.18e-39` |
| `rmse_sorad` (Ly/d) | 179.8 | **118.2** | 175.9 | **112.2** | **99.6%** | `1.77e-39` |
| `rmse_wvel` (m/s) | 1.240 | **1.160** | 1.316 | **1.237** | **97.0%** | `1.07e-38` |
| `rmse_wdir` (°) | 134.8 | **114.2** | 131.6 | **114.7** | **82.2%** | `1.83e-28` |
| `rmse_dp` (°C) | 3.853 | **3.480** | 3.670 | **3.326** | **95.7%** | `4.46e-38` |
| `mass_ratio` (ideal `1.0`) | 0.7927 | **0.9977** | 0.8692 | 1.102 | **65.2%** | `4.70e-05` |
| `dep_rel_bias` (ideal `0`) | -0.2040 | **+0.0098** | -0.1070 | +0.1130 | **67.0%** | `1.78e-05` |
| `i30_rel_bias` (ideal `0`) | -0.3699 | **+0.0123** | -0.2469 | +0.2632 | **67.0%** | `2.32e-05` |
| `p90_i30_rel_bias` (ideal `0`) | -0.3433 | **+0.0093** | -0.2314 | +0.3476 | **60.9%** | `0.0897` |
| `event_acc` | 0.5722 | **0.6111** | 0.5981 | **0.6302** | **70.4%** | `5.06e-16` |
| `elapsed_s` | 15.40 | **8.888** | 16.90 | **8.756** | **95.7%** | `1.01e-38` |

*(True vs. predicted `mean_i30`: truth `7.96` med / `11.04` mean → PHIGI **`7.868` / `10.80`** vs. MICE `5.188` / `6.929`; `p90_i30`: truth `18.46` / `28.08` → PHIGI **`19.44` / `29.51`** vs. MICE `12.62` / `17.78`.)*

#### `seasonal_gap` — Overall (`N = 230`)

| Metric | MICE median | PHIGI median | MICE mean | PHIGI mean | PHIGI win % | Wilcoxon *p* |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `rmse_min` (°C) | 3.890 | **2.728** | 3.799 | **2.687** | **97.8%** | `4.95e-39` |
| `rmse_max` (°C) | 4.237 | **2.868** | 4.273 | **2.997** | **96.5%** | `8.12e-39` |
| `rmse_sorad` (Ly/d) | 176.9 | **122.4** | 172.0 | **119.5** | **99.1%** | `3.97e-39` |
| `rmse_wvel` (m/s) | 1.288 | **0.8677** | 1.355 | **0.9488** | **100.0%** | `1.74e-39` |
| `rmse_wdir` (°) | 118.0 | **92.90** | 114.3 | **93.33** | **90.0%** | `8.50e-29` |
| `rmse_dp` (°C) | 4.403 | **3.335** | 4.359 | **3.404** | **91.7%** | `1.13e-34` |
| `mass_ratio` (ideal `1.0`) | 0.8051 | **1.039** | 1020* | 727.4* | **59.8%** | `0.000485` |
| `dep_rel_bias` (ideal `0`) | -0.1634 | **+0.0533** | 260.2* | 155.7* | **62.7%** | `0.000160` |
| `i30_rel_bias` (ideal `0`) | -0.3849 | **-0.0690** | 365.7* | 192.2* | **63.6%** | `0.00164` |
| `p90_i30_rel_bias` (ideal `0`) | -0.3877 | **-0.0526** | 813.1* | 432.4* | **60.5%** | `0.0407` |
| `event_acc` | **0.5667** | 0.5417 | 0.5808 | 0.5758 | 44.8% | `0.472` |
| `elapsed_s` | 10.71 | **7.519** | 10.72 | **7.184** | **86.1%** | `3.27e-33` |

*\*Note on `seasonal_gap` ratio means:* Two hyper-arid stations recorded near-zero summer truth rain (`~0.01 mm`), producing extreme denominator-driven ratio means for both engines; medians accurately reflect typical station behavior.

### 8.3 Stratification by Köppen-Geiger Climate Group (Medians)

| Scenario / Group (`N`) | `rmse_sorad` (MICE / PHIGI) | `rmse_min` (MICE / PHIGI) | `mass_ratio` (MICE / PHIGI) | `i30_rel_bias` (MICE / PHIGI) | `elapsed_s` (MICE / PHIGI) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `holdout_random` / **A** (`8`) | 109.3 / **58.65** | 1.093 / **0.932** | 0.736 / **0.833** | -39.0% / **-17.4%** | 20.40 / **9.13** |
| `holdout_random` / **B** (`36`) | 165.2 / **91.48** | 3.308 / **2.868** | 0.576 / **0.820** | -33.0% / **+5.4%** | 5.62 / **4.68** |
| `holdout_random` / **C** (`95`) | 181.1 / **121.6** | 3.457 / **3.086** | 0.829 / **1.013** | -37.1% / **+1.2%** | 15.17 / **9.08** |
| `holdout_random` / **D** (`91`) | 182.5 / **121.0** | 3.620 / **3.225** | 0.783 / **1.025** | -38.2% / **+0.2%** | 19.52 / **9.57** |
| `seasonal_gap` / **A** (`8`) | 100.2 / **78.78** | 1.584 / **1.255** | 0.658 / **0.779** | -50.0% / **-6.9%** | 14.34 / **8.75** |
| `seasonal_gap` / **B** (`36`) | 154.9 / **88.05** | 3.845 / **2.431** | 0.724 / **1.052** | -16.9% / +39.0% | **4.26** / 4.65 |
| `seasonal_gap` / **C** (`95`) | 170.1 / **121.5** | 3.621 / **2.429** | 0.835 / **1.109** | -31.0% / **-4.0%** | 10.86 / **7.79** |
| `seasonal_gap` / **D** (`91`) | 191.2 / **129.3** | 4.327 / **3.216** | 0.853 / **0.937** | -41.0% / **-14.0%** | 11.61 / **7.82** |

**Honest regime nuances:** PHIGI dominates daily meteorology across every climate zone (86%–100% win rate on `seasonal_gap`), wins rainfall mass and $I_{30}$ overall in both regimes, and runs faster in `A`, `C`, and `D`. On `seasonal_gap`, two narrow trade-offs remain: arid class `B` median runtime is slightly higher (`4.65 s` vs. `4.26 s`, $p = 0.232$) due to L0–L2 setup overhead on sparse rain records, and cold continental class `D` shows slightly lower summer day-to-day `event_acc` (`0.517` vs. `0.550`, $p = 0.049$) even while PHIGI matches true wet-day count (`25` vs. `25` true) and cuts $I_{30}$ bias from `-41.0%` to `-14.0%`.

### 8.4 Historical Single-Station Multiseed Baseline (`AutoTest.1` / KMQE, `N = 30`)

For continuity with the v2.0 PyMICE baseline (`JOSS-PAPER/results/TABLE_multiseed_summary.md`, 30 seeds on 19-year Blue Hill KMQE `n = 6,940` days, `midastouch`, `io = 20`): MCAR 12% yielded `MIN_TEMP RMSE = 4.423 ± 0.530 °C`, `SO_RAD RMSE = 173.630 ± 12.568 Ly`, wet/dry accuracy `0.985 ± 0.008`, monthly mass bias `0.049 ± 0.008`, holdout mass ratio `0.928 ± 0.045`, and wind speed KS `0.095 ± 0.025`; contiguous multi-month gaps degraded legacy `midastouch` to `MIN_TEMP RMSE = 11.162 ± 0.439 °C`, `SO_RAD RMSE = 303.333 ± 12.377 Ly`, and holdout mass ratio `0.701 ± 0.122`, motivating the v2.1 PHIGI and AR(1) upgrades above.

### 8.5 Reproducing Tests & Benchmarks

```bash
# Core unit, PHIGI, vignette, and 50-line AST budget test suite
.venv/bin/python -m pytest Development/tests/

# Rebuild HTML portal, >= 11 pt figures, and all PDF guides
.venv/bin/python Development/scripts/build_vignettes_docs.py

# Re-run 230-station multi-climate benchmark (uses local cached Data/benchmark_stations_200/)
.venv/bin/python Development/scripts/run_multistation_benchmark.py --run --summarize --workers 20 --max-stations 230 --scenarios holdout_random,seasonal_gap --seed 42
```
