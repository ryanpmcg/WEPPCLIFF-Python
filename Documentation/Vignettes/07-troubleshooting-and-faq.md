# Vignette 7: Troubleshooting, Exit Codes & FAQ

> **Goal:** Quickly diagnose common errors, understand CLI exit codes, and find answers to frequent questions.

## Common Error Messages Decoded

### 1. `Insufficient Data: At least one full calendar year must be available...`
- **Cause:** Standard continuous simulation (`-sm 1`) requires at least one complete **January 1 through December 31** span present in **both** `DT_1` (precipitation) and `DT_3` (daily weather). Even missing 4 days at the start or end of a 1-year file leaves 0 full calendar years.
- **Fix:**
  - Extend your download/CSV to include full calendar years (e.g., `2020-01-01` through `2021-12-31`), **or**
  - For short single-storm/sub-year simulations, pass **`-sm 2`**.

### 2. `License agreement required. Pass '-la y' or set WEPPCLIFF_ACCEPT_LICENSE=1.`
- **Cause:** You ran with `--quiet` or `--no-banner` without accepting the license.
- **Fix:** Add `-la y` to the command or set `WEPPCLIFF_ACCEPT_LICENSE=1` in your environment.

### 3. `Invalid Argument: [-ed] must be specified as '0' (off), '1' (all)...`
- **Cause:** `-ed` takes a numeric code (`0`–`11`), not a bare boolean flag.
- **Fix:** Pass `-ed 1` (export all CSVs) or `-ed 0` (no CSV exports).

### 4. `CLI validation failed (...): depth decreased ...`
- **Cause:** Negative precipitation values or non-monotonic cumulative depths entered the pipeline without `-qc`, or raw cumulative data was passed without `-cp`.
- **Fix:** Enable `-qc` (and `-cp` if your input `PRECIP` column is cumulative rather than incremental). With `-verb`, WEPPCLIFF also writes `<station>.cli.invalid` so you can inspect the exact offending day.

### 5. `No valid timestamps parsed from DT_1`
- **Cause:** Your file's datetime format does not match the default `%Y-%m-%d %H:%M:%S` (for example, Excel saved `1/5/2023 8:30`).
- **Fix:** Pass `-dtf1 "%m/%d/%Y %H:%M"` (and `-dtf3` if `DT_3` uses a different format).

### 6. Unrealistically Low or High Temperatures / Solar Radiation in `.cli` Header
- **Cause:** English-unit temperature, precipitation, or wind (°F, inches, mph) run with default metric `-u m`, or input `SO_RAD` supplied in MJ/m²/day or already in Langleys/day while the default W/m² conversion is still applied.
- **Fix:** Pass `-u e` for English temperature, precipitation, and wind. Under default `-u m` (and `-u e`), input `SO_RAD` must be **daily mean W/m²** (about `50–380 W/m²`). Convert MJ/m²/day with `× 11.5741` ($\text{W/m}^2 = \text{MJ/m}^2/\text{day} \times 10^6 / 86400$). WEPPCLIFF then writes Langleys/day in the `.cli` file (`× 2.0650 = 86400 / 41840`). If input `SO_RAD` is already in Langleys/day (`150–750`), pass `-u m SO_RAD` (or `-u e SO_RAD`) so that conversion is skipped and the value is not doubled.

### 7. Corporate Firewall Blocks `pip install` of `pymice-fcs`
- **Cause:** Online Core installation fetches commit-pinned `pymice-fcs` from GitHub.
- **Fix:** Use the offline `wheelhouse/` bundle (`Installer\Install.bat --locked`) or the standalone **WEPPCLIFF Pro** Windows installer (`WEPPCLIFF-Pro-2.1.0-Setup-x64.exe`), which requires neither Python nor internet access.

---

## CLI Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | Success (all `.cli` Rules 1–7 passed) |
| `1` | Runtime error, missing file, insufficient data, or hard CLI validation failure |
| `2` | Invalid CLI usage or malformed `--config` TOML file |

---

## Frequently Asked Questions (FAQ)

**Q: Does WEPPCLIFF work in the Southern Hemisphere (`LAT < 0`)?**  
Yes. PHIGI L0 astronomy, meteorological season flipping, and Köppen priors automatically adjust for negative latitudes (verified by automated Southern Hemisphere tests).

**Q: Can I run WEPPCLIFF if my station has NO solar radiation (`SO_RAD`) or dewpoint (`DP_TEMP`)?**  
Yes! Run with `-id -pm -st -gf phigi -ir`. PHIGI computes exact clear-sky radiation $R^{cs}$ from latitude and day of year (L0) and uses Köppen-calibrated cloud transmittance priors (L1/L3) to reconstruct physically bounded `SO_RAD` and `DP_TEMP`.

**Q: How do I guarantee my collaborator gets the exact same `.cli` file?**  
Pass `--seed 42` (or put `seed = 42` in `job.toml`) and `-ir`. Identical inputs + `--seed` produce **100% byte-identical `.cli` SHA-256 hashes**, recorded in `Imputation-Report.json`.

**Q: What is the difference between WEPPCLIFF Core and WEPPCLIFF Pro?**  
**WEPPCLIFF Core** is open-source (`AGPL-3.0-or-later`) and contains the complete scientific engine (QC, PyMICE, PHIGI, storm separation, EI30, `.cli` export & validation). **WEPPCLIFF Pro** is a commercially licensed companion adding zero-Python Windows installers, automated multi-source fetching, preflight checks, multi-station spatial donor filling, PDF/Word QA reports, RUSLE2/WEPPcloud/SWAT/HEC-HMS/GIS bridges, and the Desktop GUI Workbench.

---

## Essential Command Cheat Sheet

```bash
# Minimal clean run (recommended PHIGI defaults)
weppcliff -d Input -f STATION.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y

# English units + 15-min fixed-interval gauge
weppcliff -d Input -f STATION.csv -o Output -u e -pi 15 -qc -id -pm -st -gf phigi -la y

# Daily-only CLIGEN format (no sub-daily breakpoints)
weppcliff -d Input -f DAILY.csv -o Output -bf 0 -qc -id -pm -gf phigi -la y

# Reproducible TOML project run
weppcliff --config job.toml --log-file Output/run.log
```

---

**Previous:** [← Vignette 6: Commercial Pro Workflows & GIS](06-commercial-pro-workflows-and-gis.md) | **Home:** [Learning Hub Index ↑](index.md)
