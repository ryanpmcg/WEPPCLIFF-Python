# WEPPCLIFF User Manual (Version 2.1.1)

- **Author:** Ryan P. McGehee
- **Software Version:** 2.1.1 (Python)
- **Last Updated:** 2026-12-13

## Overview

WEPPCLIFF (WEPP Climate File Formatter) converts observed meteorological and precipitation records into validated CLIGEN `.cli` input files for WEPP and computes rainfall kinetic energy / erosion indices (EI) for USLE-family models. Version 2.1 builds on the Python 2.0 port with:

- **Three-state daily precipitation `EVENT` detection** for regular-interval (e.g., 15-minute QPCP) gauges while preserving legacy 0/1 + calendar-month outage detection on breakpoint-only files.
- **PHIGI hierarchical gap filling (`-gf phigi`)** with solar clear-sky transmittance QC, seasonal weather-type mixtures, hurdle precipitation, storm-template sub-daily disaggregation, and structured `Imputation-Report.json` provenance metadata.
- **Climatology reference window bounds (`-fcs` / `-fce`)** for two-pass imputation stability across extended records.
- **Modern CLI ergonomics:** `--help`, `--version`, `--quiet`, `--no-banner`, `--config <file.toml>`, `--seed <int>`, `--log-file <path>`, and `WEPPCLIFF_ACCEPT_LICENSE=1`.

---

## Quick Start

```bash
# Check installed version and CLI usage
weppcliff --version
weppcliff --help

# Run on bundled sample station (accepting license via flag)
weppcliff -f ASOS_BPT_KMQE.csv -la y -fn KMQE_out

# Automated/headless run with TOML config, log file, and env license acceptance
WEPPCLIFF_ACCEPT_LICENSE=1 weppcliff --config job.toml --quiet --log-file run.log
```

On Windows from a local virtual environment:

```powershell
.venv\Scripts\weppcliff.exe -f ASOS_BPT_KMQE.csv -la y -fn KMQE_out
```

---

## Standard CLI Options & Environment Variables

| Option | Argument | Description |
|---|---|---|
| `-h`, `--help` | — | Print usage summary and flag reference, then exit `0`. |
| `-V`, `--version` | — | Print `WEPPCLIFF <version>`, then exit `0`. |
| `-q`, `--quiet` | — | Suppress banner, argument table, and console status output (errors still go to stderr). |
| `--no-banner` | — | Suppress the ASCII logo and license text while keeping normal progress output. |
| `--config` | `<file.toml>` | Load defaults from a TOML file (flat keys or `[weppcliff]` table). Explicit CLI flags override file values. |
| `--seed` | `<int>` | Set random number seed for reproducible gap filling (default: `42`). |
| `--log-file` | `<path>` | Write console stdout/stderr to `<path>` (parent directories created automatically). |

**Environment variable:** Set `WEPPCLIFF_ACCEPT_LICENSE=1` (or `y`, `yes`, `true`) to accept the license agreement non-interactively (equivalent to `-la y`).

### Example `job.toml`

```toml
[weppcliff]
accept_license = true
no_banner = true
seed = 42
f = "ASOS_BPT_KMQE.csv"
fn = "KMQE_phigi"
qc = true
id = true
pm = true
st = true
gf = "phigi"
ir = true
ed = 1
```

### Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success (or `--help` / `--version`). |
| `1` | Runtime error, invalid input data, or CLI validation failure. |
| `2` | Invalid CLI option, unknown TOML config key, or missing config file. |

---

## Input Data Schema

WEPPCLIFF accepts `.csv`, `.tsv`, delimited `.txt` (via `-delim`), or existing CLIGEN `.cli` files.

### Required / Supported Columns

| Column | Group | Units (Metric `-u m` / English `-u e`) | Notes |
|---|---|---|---|
| `STATION` | Metadata | text | Station name (first row); used when `-fn station`. |
| `LAT`, `LON` | Metadata | decimal degrees | Station coordinates (used for solar astronomy & Köppen fallback). |
| `ELEV` | Metadata | m / ft | Station elevation. |
| `DT_1` | Precip | timestamp (`-dtf1`, default `%Y-%m-%d %H:%M:%S`) | End timestamp of each precipitation interval. `YYYY-MM-DD 00:00:00` is midnight ending the previous calendar day (`24:00:00` on `D - 1`). A leading `YYYY-01-01 00:00:00` row outside the simulated daily window is excluded. ISO `T`/`Z` tokens are normalized automatically. |
| `PRECIP` | Precip | mm / in | Incremental (default) or cumulative (with `-cp`) precipitation depth. |
| `DT_2` | Alt weather | timestamp (`-dtf2`) | Optional sub-daily temperature/humidity timestamp (enabled via `-alt`). |
| `AIR_TEMP`, `REL_HUM` | Alt weather | °C / °F, % | Optional sub-daily air temp and relative humidity (`-alt`). |
| `DT_3` | Daily weather | timestamp (`-dtf3`) | Daily weather date/timestamp. |
| `MAX_TEMP`, `MIN_TEMP`, `DP_TEMP` | Daily weather | °C / °F | Daily max, min, and dew point temperature. |
| `SO_RAD` | Daily weather | W/m² (default) → converted to Langleys/day | Daily mean irradiance (`W/m²`); automatically converted to Langleys/day (`× 2.0650`). Pass `-u m SO_RAD` (or `-u e SO_RAD`) if input is already in Langleys/day. |
| `W_VEL`, `W_DIR` | Daily weather | m/s / mph, degrees | Daily wind speed and direction (0–360°). |

### Missing Values & Breakpoint vs. Regular-Interval Files
- Missing numeric values may be blank, `NA`, `NaN`, or `-99999`.
- **Regular-interval files** (e.g., 15-minute QPCP with explicit `0` rows on dry days): WEPPCLIFF 2.1 snapshots observed dry vs. wet days before filtering zeros so missing/outage days are distinguished from true dry days (three-state `EVENT`).
- **Breakpoint-only files** (e.g., `ASOS_BPT_KMQE.csv`, which omit dry days by format): WEPPCLIFF automatically falls back to legacy 0/1 `EVENT` with calendar-month Poisson-Gamma outage detection so observed dry days are never misclassified as missing.

---

## Pipeline Flags Reference

### Boolean Flag Semantics
Pure on/off flags marked **flag present** below are **true when present** on the command line and **false when omitted**. Legacy `-flag t` is accepted; to disable a boolean flag, omit it.

### Installation Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-fr` | First Run | off | flag present | Install Python dependencies from `requirements.txt` and exit. |
| `-la` | License Agreement | prompt | `y` / `n` | Acknowledge license agreement non-interactively (`-la y` or `WEPPCLIFF_ACCEPT_LICENSE=1`). |

### Input / Output Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-d` | Input Directory | `./Input` | directory path | Directory containing input files. |
| `-o` | Output Directory | `./Output` | directory path | Destination directory for generated `.cli` files. |
| `-e` | Export Directory | `./Export` | directory path | Destination directory for exported tables, archives, and `Imputation-Report.json`. |
| `-p` | Plot Directory | `./Plots` | directory path | Destination directory for plots (`-pd`). |
| `-f` | Input Filename | all files in `-d` | `.csv`, `.tsv`, `.txt`, `.cli` | Single input file (relative to `-d` or absolute path). |
| `-fn` | Output Filename | `station` | string | Base name for output files; `station` uses input `STATION` metadata. |
| `-delim` | File Delimiter | space | character/string | Field delimiter for `.txt` inputs. |
| `-fsp` | File Search Pattern | none | regex | Filter filenames in `-d` when `-f` is omitted. |
| `-isc` | Ignore Search Case | off | flag present | Case-insensitive matching for `-fsp`. |
| `-rs` | Recursive Search | off | flag present | Search subdirectories under `-d`. |

### Functionality Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-u` | Unit Conversion | `m` | `m [vars]` / `e [vars]` | Input unit system (`m` Metric, `e` English) optionally followed by exception column names. |
| `-qc` | Quality Check | off | flag present | Run physical and empirical quality control checks. |
| `-id` | Impute Missing Data | off | flag present | Run gap filling on missing weather and precipitation data. |
| `-pd` | Plot Data | off | flag present | Generate diagnostic plots under `-p`. |
| `-ed` | Export Data | `0` | `0`–`6` | `0` none; `1` archive + all CSVs; `2` binary archive only; `3`–`6` specific CSVs (precip, daily, storm, breakpoints). |
| `-ef` | Export Format | `npz` | `npz` / `parquet` | Binary archive format for `-ed 1`/`2` (`parquet` requires `pyarrow`). |
| `-alt` | Use Alternative Data | off | flag present | Compute daily min/max/dew-point from `DT_2`/`AIR_TEMP`/`REL_HUM`. |

### Precipitation Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-pmd` | Preserve Missing Data | off | flag present | Propagate `NA` through aggregations instead of ignoring missing entries. |
| `-cp` | Cumulative Precipitation | off | flag present | Treat input `PRECIP` as cumulative and convert to incremental depths. |
| `-pi` | Precipitation Interval | `f` | `f` / positive minutes | Fixed-interval gauge duration in minutes (`f` = breakpoint input). |
| `-ai` | Aggregation Interval | `f` | `f` / divisor of `1440` | Aggregate breakpoints to coarser regular interval in minutes. |
| `-ei` | Calculate Erosion Indices | off | flag present | Compute kinetic energy (KE) and EI30 erosion indices. |
| `-ee` | Energy Equation(s) | `R2` | `ALL`, `ARS`, `MM`, `BF`, `AH282`, `AH537`, `AH703`, `R2`, `USER <expr>` | Kinetic energy equation(s); `USER` accepts a Python expression in intensity `i`. |

### Storm Control Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-sid` | Storm Identifier | `1` | integer `>= 1` | Target storm ID for single-storm mode (`-sm 2`). |
| `-tth` | Storm Separation Time Threshold | `6.0` | positive hours | Dry gap threshold separating storms. |
| `-dth` | Storm Separation Depth Threshold | `1.27` | positive mm | Minimum rainfall depth within `-tth` to keep storms connected. |
| `-os` | Omit Storms | off | flag present | Exclude storms shallower than `-sod` from KE/EI summaries. |
| `-sod` | Storm Omission Depth | `0.5` | positive inches | Minimum storm depth (inches; converted automatically for metric runs) when `-os` is active. |

### Quality Control Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-qcop` | Quality Checking Option | `b` | `b` / `p` / `e` | `p` physical bounds, `e` empirical checks, `b` both. |
| `-chkth` | Checking Threshold | `0.9` | `(0, 1)` | Lower quantile of rate-of-change ignored during spike detection. |
| `-spkth` | Spiking Threshold | `0.9` | `(0, 1)` | Recovery fraction required to flag a non-precip spike. |
| `-strth` | Streaking Threshold | `2.0` | positive integer | Consecutive identical values threshold for streaking. |
| `-stkth` | Sticking Threshold | `4.0` | positive integer | Non-consecutive repeated values threshold for sticking. |
| `-rp` | Return Period | `1000` | positive years | Precipitation extreme-value return period filter. |

### Impute Control Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-im` | Impute Method | `DEFAULT` | PyMICE method name | Override default PyMICE imputation method (`midastouch` / `cart`). |
| `-io` | Iteration Override | `20` | integer `>= 1` | Maximum MICE Gibbs iteration cap (single-column stages automatically use `1`; multi-column scales from `5` to `-io`). |
| `-qi` | Quick Impute | off | flag present | Use faster iteration settings. |
| `-iv` | Impute Verbosity | off | flag present | Print per-iteration PyMICE diagnostics. |
| `-pm` | PyMICE Imputation | off | flag present | Use PyMICE FCS engine instead of simple cluster means. |
| `-ns` | Nonstationary Imputation | off | flag present | Include year-block predictors for multi-decade nonstationary trends. |
| `-kg` | Köppen-Geiger Zone | `AUTO` | `AUTO` or zone code (`Dfb`, `Cfa`, `BSk`, …) | Climate zone for regional priors (`AUTO` infers from station coordinates). |
| `-st` | Storm Template Sub-Daily | off | flag present | Use donor storm-template resampling to preserve sub-daily intensity / EI30. |
| `-jm` | JOMO Multivariate Block | off | flag present | Use multivariate JOMO/PAN block imputation for coupled daily weather. |
| `-gf` | Gap-Fill Engine | `legacy` | `legacy` / `phigi` | `legacy` staged PyMICE; `phigi` hierarchical L0–L6 physical/statistical pipeline. |
| `-tauqc` | Tau QC Threshold | `auto` | `auto` / positive float | Clear-sky solar transmittance bounds for PHIGI (`auto` = `0.05`–`1.15`). |
| `-ir` | Imputation Report | off | flag present | Write `Export/Imputation-Report.json` with layer diagnostics and SHA-256 run provenance. |

### Datetime Control Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-tz` | Time Zone | `GMT` | IANA time zone | Process time zone (`TZ` env var). |
| `-sdt` | Start Datetime | `start` | `start` or timestamp | Start bound for trimming (`-dtf1` format). |
| `-edt` | End Datetime | `end` | `end` or timestamp | End bound for trimming (`-dtf1` format). |
| `-rtb` | Round Time Bounds | `m` | `m` / `d` / `h` / `f` | Rounding granularity for full calendar years (`m` month, `d` day, `h` hour, `f` exact). |
| `-ipb` | Ignore Precipitation Bounds | off | flag present | Exclude precipitation timestamps when calculating trim bounds. |
| `-dtf1` | Precipitation Datetime Format | `%Y-%m-%d %H:%M:%S` | Python `strftime` format | Format for `DT_1` (and default for `-dtf2`/`-dtf3`). |
| `-dtf2` | Alternative Data Datetime Format | `-dtf1` | Python `strftime` format | Format for `DT_2`. |
| `-dtf3` | Non-Precipitation Datetime Format | `-dtf1` | Python `strftime` format | Format for `DT_3`. |

### CLIGEN File Format Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-cv` | CLIGEN Version | `0.0` | `f`, `0.0`, `4.3`, `5.3` | Header version (`f` disables `.cli` generation for precip-only runs). |
| `-sm` | Simulation Mode | `1` | `1` / `2` | `1` continuous simulation; `2` single-storm event. |
| `-bf` | Breakpoint Format | `1` | `0` / `1` | `1` sub-daily breakpoint format; `0` daily CLIGEN (`ip`/`tp`) format. |
| `-wi` | Wind Information | `1` | `0` / `1` | Include (`1`) or ignore (`0`) wind information flag in WEPP header. |
| `-ctr` | CLI Trust Groups | `all` | `all`, `none`, or comma list (`meta,monthly,daily,precip,storm,bps`) | Sections trusted when reading an existing `.cli` input file. |
| `-cow` | CLI Overwrite Groups | `none` | `none`, `all`, or comma list | Sections to discard/recompute when reading an existing `.cli` input file. |

### Optimization & Developer Arguments
| Flag | Name | Default | Options | Description |
|---|---|---|---|---|
| `-mp` | Multiprocessing | `t` | `t` / `f` / integer cores | Parallel worker setting for multi-station batches. |
| `-prof` | Profile Code | off | flag present | Enable profiler hooks. |
| `-pint` | Profile Interval | `0.02` | positive seconds | Profiler sampling interval. |
| `-mepr` | Profile Memory | off | flag present | Enable memory profiling flag. |
| `-gcpr` | Profile Garbage Collection | off | flag present | Enable GC profiling flag. |
| `-lnpr` | Profile Lines | off | flag present | Enable line profiling flag. |
| `-warn` | Show Warnings | off | flag present | Print runtime warnings. |
| `-verb` | Verbosity | off | flag present | Print stage-by-stage execution progress. |
| `-fcs` | Fill Climatology Start Year | empty | `YYYY` | Start year of reference climatology window for two-pass gap filling. |
| `-fce` | Fill Climatology End Year | empty | `YYYY` | End year of reference climatology window for two-pass gap filling. |

---

## Reproducibility & Provenance

When running PHIGI gap filling with `-ir` (or `-verb`), WEPPCLIFF writes `Imputation-Report.json` into the export directory containing:
- Layer execution trace, strategies applied, confidence tier, and per-variable imputed counts.
- A `provenance` object recording `weppcliff_version`, `timestamp_utc`, `cli_args`, `seed`, `config_file`, `input_file`, `input_sha256`, `python_version`, `platform`, and installed scientific dependency versions.

---

## Troubleshooting & FAQ

- **Program waits on startup in a script/CI:** Pass `-la y`, set `accept_license = true` in your `--config` TOML file, or set `WEPPCLIFF_ACCEPT_LICENSE=1`.
- **`--config` fails with `Unknown key(s)`:** Check flag spelling against `weppcliff --help` (keys match flag names without the leading `-`, plus `seed`, `quiet`, `no_banner`, `log_file`, `accept_license`).
- **Offline / firewalled installation:** Build a wheelhouse on an internet-connected machine (`Installer/build_offline_bundle.ps1` or `.sh`), copy `wheelhouse/` alongside the repository, and run `Installer/Install.bat --locked` (or `sh Installer/Install.sh --locked`).
- **Validation error on `.cli` output (`CLIValidationError`):** Run with `-verb` to inspect the written `.cli.invalid` file; WEPPCLIFF validates breakpoint monotonicity, non-decreasing cumulative depth, `<= 24.000` h bounds, and Rule 7 physical header bounds before writing the final `.cli`.
