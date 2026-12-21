# Changelog

All notable changes to WEPPCLIFF-Python are documented in this file.

## [2.1.1] — 2026-12-21

### Fixed
- **Bug Fix (#2):** Attribute exact-midnight (`00:00:00`) end-of-interval precipitation rows to the previous hydrological day (`24:00:00` on `D - 1`), update monthly precipitation headers accordingly, default `allow_midnight_wrap=False` (Rule 3 error on backward hour-24 transitions), and promote Rule 1 (`declared_breaks != actual_lines`) from warning to error so WEPP-incompatible `.cli` files fail validation.
- **Documentation:** User manual, vignettes, and generated HTML/PDF guides report 2.1.1. `main` is the 2.1 line.

## [2.1.0] — 2026-12-13

### Added
- **Three-state daily precipitation `EVENT` model** (`1` wet, `0` observed dry, `NA` missing) for regular-interval gauges (e.g., 15-minute QPCP), with automatic fallback to legacy 0/1 + calendar-month Poisson-Gamma outage detection on breakpoint-only files.
- **Climatology reference window bounds (`-fcs` / `-fce`)** and two-pass cluster imputation (`impute_by_cluster_two_pass`) so extended pre/post-window years cannot alter reference-period gap classification or donor pools.
- **Ampute–impute experiment matrix** (`Source/weppcliff_impute/experiment_matrix/`) for dual whole-series and hole-only evaluation.
- **Standard commercial CLI options:** `--help`/`-h`, `--version`/`-V`, `--quiet`/`-q`, `--no-banner`, `--config <file.toml>`, `--seed <int>`, `--log-file <path>`, and `WEPPCLIFF_ACCEPT_LICENSE=1` environment variable support.
- **Run provenance metadata** in `Imputation-Report.json` (`weppcliff_version`, `timestamp_utc`, `cli_args`, `seed`, `input_file`, `input_sha256`, Python/platform/dependency versions).
- **Rule 7 CLI header validation** in `Source/cli_validate.py` catching non-finite or physically out-of-range monthly averages in `.cli` headers.
- **Reproducible / offline installation support:** pinned `pymice-fcs` commit, `requirements.lock`, updated `Installer/Install.bat` and `Installer/Install.sh` (Python >= 3.10 check, automatic `wheelhouse/` detection, no double-install), and `Installer/build_offline_bundle.{ps1,sh}`.
- **Updated v2.1 `Documentation/Manual.md`** and CI test + `pip-audit` workflow gates.
- **Seven-vignette beginner-to-pro documentation suite** with a self-contained HTML portal, GitHub Pages workflow (`.github/workflows/docs.yml`), and print-ready PDF backup.
- **230-station multi-climate validation** of PHIGI versus legacy MICE (`Development/reports/multistation_200_summary.md`): N = 230 US ASOS stations across Köppen A/B/C/D, 920 runs, 0 errors.

### Fixed
- **Breakpoint-only `EVENT` regression:** prevented `snapshot_observed_precip_days` from marking dry days as missing (`NA`) in breakpoint-only inputs (`ASOS_BPT_KMQE.csv`), respected `-dtf1` during snapshotting, and guaranteed `PRECIP > 0` days always receive `EVENT = 1.0`.
- **PHIGI L4 lognormal precip divergence:** froze observed donor arrays during `impute_wet_event_characteristics` (preventing runaway feedback growth) and fixed `impute_event_occurrence` to sample Bernoulli(`p`) when `p >= 0.5`.
- **Gap-fill breakpoint monotonicity & pandas 3 compatibility:** retained whole-second precision in `create_cli_file`, rounded synthetic storm timestamps to whole seconds clamped within `[00:00:01, 23:59:59]`, aligned `overlap.py` duration trimming to end-stamped intervals (`ANT[i]`), and rounded `BTW` float noise in `Source/storms.py`.
- **Windows console launcher (`weppcliff.exe`):** fixed `find_this_file()` to ignore `.exe`/console-script launchers and `__main__.py` so `home_dir` resolves to the project root (or CWD for non-editable installs) without `WinError 183`.
- **Dynamic package version in banner:** license banner now reports `Source.__version__` (`2.1.0`) instead of hardcoded `Version 1.7`.
- **Warnings & test hygiene:** migrated `dayofyear` → `day_of_year`, `print_flag` → `print`, silenced benign zero-variance NumPy correlation divide warnings inside MICE, made `WEPPCLIFF_R_ROOT` configurable, and isolated gap-fill tests in `tmp_path`.

### Changed
- **`-io` default lowered from 100 to 20.** Single-column missingness uses `maxit = 1`. Multi-column missingness scales adaptively from 5 up to `-io`.
- **`SO_RAD` input unit templates and docs** now match the engine: default `-u m` and `-u e` expect daily mean W/m² and convert it to Langleys/day (`× 2.0650`) in the `.cli` file. Pass `-u m SO_RAD` or `-u e SO_RAD` when the column is already in Langleys/day.
- **AR(1) temporal neighbor blending** of imputed daily temperature, dewpoint, and wind speed toward observed neighbors (`Source/weppcliff_impute/temporal.py`).
- **Legacy MICE wet-event imputation** uses predictive mean matching (`pmm`) for right-skewed `PRECIP`, `BPS`, and `ELEN`.
- **PHIGI L4/L5 donors:** ±45-day day-of-year, season-stratified quantile wet-event donors without replacement, soft seasonal empirical-Bayes calibration, direct L4→L5 exact donor storm-template linkage, and end-stamped overlap preservation (`DUR <= ANT`).

## [2.0.0] — 2026-08

### Added
- Full Python port of WEPPCLIFF 1.7 (R) with R `.cli` formatting parity.
- PyMICE FCS gap-filling engine (`-pm`), storm-template sub-daily disaggregation (`-st`), nonstationary year-block predictors (`-ns`), JOMO/PAN multivariate blocks (`-jm`), and PHIGI L0–L6 hierarchical gap filling (`-gf phigi`, `-tauqc`, `-ir`).
- CLIGEN `.cli` input reader with trust/overwrite groups (`-ctr`, `-cow`), binary `.npz`/`.parquet` exports (`-ef`), storm omission thresholds (`-os`, `-sod`), and structural `.cli` validation.

## [1.7] — Legacy R Release
- Original R implementation published in JOSS (https://doi.org/10.21105/joss.02029).
