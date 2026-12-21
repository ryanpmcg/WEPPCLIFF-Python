# WEPPCLIFF 2.1 & Pro — User Guide

> **Goal:** Give you a friendly, plain-English playbook for turning everyday weather-station spreadsheets into clean, trustworthy climate files for WEPP, RUSLE2, and watershed models—using either WEPPCLIFF 2.1 Core or WEPPCLIFF Pro.

---

## 1. How WEPPCLIFF Fits Into Your Modeling Day

Anyone who has prepared multi-year climate files for WEPP knows the real bottleneck isn't running the erosion model—it's wrangling the weather data first. Rain gauges drop offline during storms, airport spreadsheets mix Fahrenheit with millimeters, solar radiation arrives in three different unit systems, and one stray negative rainfall reading or inverted temperature (`Tmin > Tmax`) can silently derail a 20-year runoff simulation.

WEPPCLIFF takes that entire chore off your plate by walking every station through five clean stages:

1. **Read & Convert Units** — Loads your CSV, TSV, text file, or existing `.cli` file, standardizes dates, and converts everything cleanly into WEPP's internal units.
2. **Quality Check (`-qc`)** — Catches impossible temperatures, stuck or flatlining sensors, sudden unnatural spikes, and extreme rainfall glitches before they contaminate your averages.
3. **Fill Missing Days (`-id`)** — Reconstructs gaps in temperature, solar radiation, dewpoint, wind, and rainfall using either PHIGI (recommended for production) or legacy MICE.
4. **Separate Storms & Compute Erosivity (`-ei`)** — Groups sub-daily rainfall into individual storms and optionally calculates rainfall kinetic energy and $EI_{30}$ erosion indices.
5. **Validate & Export** — Verifies every line of your climate file against seven safety checks and writes your final `.cli` file alongside optional spreadsheet exports and plots.

---

## 2. Preparing Your Own Weather Spreadsheet

### Start from a Bundled Template

Never build a WEPPCLIFF spreadsheet from scratch when you can copy a ready-made template in `Input/Templates/`:

- **`Input/Templates/template_breakpoint.csv`** — Use this when you have sub-daily rainfall (tipping-bucket loggers, ASOS airport gauges, 5-minute or 15-minute records) plus daily weather.
- **`Input/Templates/template_daily.csv`** — Use this when you only have daily rainfall totals plus daily weather.

### How the Side-by-Side Layout Works

A quick glance at `template_breakpoint.csv` shows WEPPCLIFF's signature layout:

```csv
DT_1,PRECIP,DT_3,MAX_TEMP,MIN_TEMP,SO_RAD,W_VEL,W_DIR,DP_TEMP,STATION,LAT,LON,ELEV
2023-01-01 08:00:00,0.0,2023-01-01 00:00:00,6.5,-1.2,89.6,4.8,240.0,-2.5,SAMPLE_BPT,42.2167,-71.1167,199.0
2023-01-01 08:30:00,3.2,2023-01-02 00:00:00,4.1,-3.0,101.9,3.9,295.0,-4.8,,,,
2023-01-01 09:00:00,1.8,2023-01-03 00:00:00,7.8,0.5,79.9,5.4,190.0,-0.4,,,,
2023-01-03 14:00:00,0.0,,,,,,,,,,
2023-01-03 14:15:00,6.4,,,,,,,,,,
2023-01-03 14:30:00,2.1,,,,,,,,,,
```

Notice how tidy that is: **precipitation (`DT_1`, `PRECIP`) sits side by side next to daily weather (`DT_3` through `DP_TEMP`)** even though the two blocks have different numbers of rows. You do not need to align dates horizontally across columns. Your station metadata (`STATION`, `LAT`, `LON`, `ELEV`) goes once on row 0, and any trailing blank cells can simply be left empty or marked `NA`.

*(Optional advanced input: if you have sub-daily air temperature and relative humidity instead of daily min/max/dewpoint, you can include `DT_2`, `AIR_TEMP`, and `REL_HUM` and pass `-alt` so WEPPCLIFF derives daily values automatically.)*

### Required Columns, Units, and the #1 Solar Radiation Trap

| Column | What It Represents | Metric (`-u m`, default) | English (`-u e`) |
| --- | --- | --- | --- |
| `DT_1` | End timestamp of each rainfall step | `YYYY-MM-DD HH:MM:SS` | Same |
| `PRECIP` | Rainfall depth per step (or cumulative with `-cp`) | **mm** | **inches** |
| `DT_3` | Daily weather date | `YYYY-MM-DD HH:MM:SS` | Same |
| `MAX_TEMP`, `MIN_TEMP`, `DP_TEMP` | Daily max, min, and dewpoint temperature | **°C** | **°F** |
| `SO_RAD` | Daily mean solar irradiance *(auto-converted to Langleys/day)* | **W/m²** | **W/m²** |
| `W_VEL` | Daily mean wind speed | **m/s** | **mph** |
| `W_DIR` | Meteorological wind direction (degrees from North) | **0–360°** | **0–360°** |
| `STATION`, `LAT`, `LON`, `ELEV` | Station ID, decimal degrees (`-90..90`, `-180..180`), elevation | **m** | **ft** |

`YYYY-MM-DD 00:00:00` on `DT_1` is midnight ending the **previous** calendar day (`24:00:00` on `D - 1`). A leading `YYYY-01-01 00:00:00` row outside the simulated daily window is excluded when filtering to that window.

> **Watch Out for Solar Radiation Units!** Under both default `-u m` and `-u e`, WEPPCLIFF expects input `SO_RAD` in **daily mean W/m²** (typical values: `50–380 W/m²`) and automatically converts it to **Langleys/day** (`× 2.0650`) when writing the `.cli` file.
> - **Have MJ/m²/day** (from NASA POWER, Open-Meteo, or agronomy portals)? Multiply by **`11.5741`** to get daily mean W/m².
> - **Already have Langleys/day** (`150–750 Ly/day`)? Keep your numbers as-is and pass **`-u m SO_RAD`** (or **`-u e SO_RAD`** for English units) so WEPPCLIFF skips the `W/m² → Langley` conversion instead of doubling your solar radiation!

### Picking the Right Rainfall Mode

Tell WEPPCLIFF how your rain gauge logs dry periods so it never confuses a dry week with a broken gauge:

1. **Breakpoint-only files (wet timestamps + zero starter)** — *Default (`-pi f`)*: Only rain events appear in `DT_1`, each preceded by a `0.0` timestamp marking when rain started. WEPPCLIFF treats unlisted days as dry unless a whole calendar month looks suspiciously silent.
2. **Fixed-interval logger (5-, 15-, or 60-minute rows)** — *Pass `-pi 15` (or your interval in minutes)*: Because your file records explicit `0.0` rows on dry days, WEPPCLIFF automatically distinguishes true dry days from actual logger outages.
3. **Cumulative tipping-bucket readings** — *Add `-cp`*: WEPPCLIFF differences the running total into incremental storm steps automatically.
4. **Daily-only rainfall** — *Pass `-bf 0`*: Generates standard daily CLIGEN format instead of sub-daily breakpoints.

### Taming Excel & Missing Values

- **Custom dates:** If Excel saved `1/5/2023 8:30`, pass `-dtf1 "%m/%d/%Y %H:%M"` (and `-dtf3` if your daily column uses a different pattern). ISO timestamps with `T` and `Z` are handled automatically.
- **Missing entries:** Blank cells, `NA`, `NaN`, and `-99999` are all recognized cleanly.
- **UTF-8 BOM:** Excel's "CSV UTF-8" header mark is stripped automatically—no special cleanup required.

---

## 3. Cleaning & Gap-Filling Your Data

### Automatic Quality Control (`-qc`)

Always include **`-qc`** on real-world station records. Before any storm summaries or gap filling begin, WEPPCLIFF checks both physical reality (like `MIN_TEMP > MAX_TEMP`, negative rainfall, or wind speeds out of bounds) and sensor behavior (flatlining streaks, repeated stuck readings, unnatural one-day spikes, and extreme rainfall outliers beyond a 1,000-year return period). Any flagged value is cleared cleanly so your gap-filling engine can replace it responsibly.

### Choosing a Gap-Filling Engine: PHIGI vs. Legacy MICE

When your station has missing days, turn on gap filling with `-id -pm -st` and pick an engine via `-gf`:

| Engine | Flag | Plain-English Summary |
| --- | --- | --- |
| **PHIGI** *(Recommended for production)* | `-id -pm -st -gf phigi` | Uses solar astronomy, local weather patterns, day-to-day continuity, seasonal wet-day donor quantiles, and exact real storm shapes to fill gaps cleanly and quickly. |
| **Legacy Staged PyMICE** *(Code default)* | `-id -pm -st` (`-gf legacy`) | Classic chained-equations multivariate imputation upgraded in 2.1 with neighbor temperature/wind blending and predictive mean matching on rainfall. Kept for reproducibility and side-by-side comparison. |
| **Simple Cluster Means** | `-id` *(without `-pm`)* | Fast fallback that plugs in seasonal averages when `pymice-fcs` is unavailable. Not recommended when storm intensity matters. |

### Why We Recommend PHIGI for Production Work

Instead of guessing based on a single weather station, we tested PHIGI head-to-head against upgraded legacy MICE across **230 real US ASOS stations** spanning all 50 states and Puerto Rico (tropical, arid, temperate, and cold continental climates—920 total runs with zero errors). In everyday terms, here is what stood out:

- **Better daily weather everywhere:** PHIGI beat legacy MICE on 82%–99.6% of stations for random gaps—and 90%–100% of stations during 60-day summer outages—cutting solar radiation error by roughly a third.
- **Water balance stays true:** Across 230 stations on random holdouts, PHIGI's median reconstructed rainfall total matched truth almost on the nose (**0.998**, compared to 0.793 for MICE).
- **Storm intensity ($I_{30}$) stays sharp:** Erosion models care deeply about how hard rain falls during the peak 30 minutes of a storm. Legacy MICE under-predicted peak intensity by 37%, whereas PHIGI kept median $I_{30}$ bias within **+1.2%** (and 90th-percentile heavy-storm $I_{30}$ within **+0.9%**).
- **Noticeably faster:** PHIGI finished about **1.7× faster** overall (`8.9 s` vs. `15.4 s` median per 5-year station).

### Controlling Speed, Repeatability, and Audit Reports

- **Iteration cap (`-io`):** Version 2.1 lowers the default cap from `100` to **`20`**, automatically uses `1` iteration when only one column is missing, and scales smoothly from `5` to `-io` on multi-column gaps.
- **Exact repeatability (`--seed`):** Pass `--seed 42` (the default) so colleagues get identical outputs every time they re-run your file.
- **Climatology window (`-fcs` / `-fce`):** Working with a 40-year record where climate has shifted? Pass `-fcs 2000 -fce 2023` to anchor gap filling to a chosen reference window.
- **Audit trail (`-ir`):** Always add `-ir` when using PHIGI. It writes `Export/Imputation-Report.json` with your exact CLI flags, input file SHA-256 fingerprint, imputed cell counts, and a plain confidence tier:
  - **`high`** — Plenty of local observations supported every layer.
  - **`medium`** — Local data were sparse for at least one variable, so PHIGI leaned on regional Köppen climate priors or fallback routines.
  - **`low`** — Unusual input conditions triggered a conservative fallback; open the `notes` list in the JSON report to inspect which dates were affected.

---

## 4. Working with Outputs, Erosion Indices, & Batch Jobs

### Reading Your `.cli` File

Your finished `.cli` file in `Output/` has two parts:
1. **The 15-line station header:** Lists CLIGEN format version, latitude, longitude, elevation, years of record, and 12 monthly averages for max temperature (°C), min temperature (°C), solar radiation (**Langleys/day**), and precipitation (mm).
2. **Daily records:** One row per calendar day (day, month, year, number of breakpoints, max/min temp, solar radiation, wind speed, wind direction, dewpoint). Whenever rain fell on a day in breakpoint mode (`-bf 1`), the lines immediately below list cumulative rainfall depth (mm) at each elapsed hour of the day—giving WEPP the exact storm intensity curve.

### Computing Rainfall Erosivity (`-ei`)

Need storm-by-storm kinetic energy and $EI_{30}$ for USLE or RUSLE2? Add **`-ei`**. By default WEPPCLIFF uses the Revised Universal Soil Loss Equation (`-ee R2`), or you can request all six classic USDA equations at once with `-ee ALL` (or `-ee ARS`), or supply a custom intensity formula with `-ee USER "<expr>"`. Add `-os` to omit tiny storms smaller than `-sod` (`0.5` inches by default).

### Exporting Spreadsheets & Archives (`-ed`)

| Flag | What Gets Written to `Export/` |
| --- | --- |
| `-ed 0` *(default)* | Nothing extra (only `.cli` in `Output/`) |
| `-ed 1` | Compressed `.npz` archive **plus** all CSV tables (precipitation, daily weather, storms, breakpoints) |
| `-ed 2` | Compressed `.npz` archive only |
| `-ed 3` … `-ed 6` | Individual CSVs (`3` precip, `4` daily, `5` storms, `6` breakpoints) |

### Reusable `job.toml` Recipes & Multi-Station Batches

Instead of copying a 20-flag command line across projects, save your settings in a clean `job.toml` file:

```toml
[weppcliff]
accept_license = true
no_banner = true
seed = 42
d = "Input"
f = "ASOS_BPT_KMQE.csv"
o = "Output"
e = "Export"
qc = true
id = true
pm = true
st = true
gf = "phigi"
ei = true
ed = 1
ir = true
```

Run it quietly while saving a clean log:

```bash
weppcliff --config job.toml --quiet --log-file logs/kmqe.log
```

To process an entire folder of stations at once, simply omit `-f` and point `-d` at your folder (add `-fsp "ASOS_.*\.csv"` to match a filename pattern, `-rs` to search subfolders, and `-mp 8` to pick how many CPU cores to use).

---

## 5. Using WEPPCLIFF Pro in Everyday Projects

WEPPCLIFF Pro wraps Core 2.1 in focused tools built for consulting, agency, and multi-station engineering work. First activate your license (`weppcliff-pro activate WPRO-...` or `weppcliff-pro install-license site.lic`, or click **License...** in the GUI), then run any of the workflow commands:

1. **Catch input problems in 1 second (`weppcliff-pro check`):**
   ```bash
   weppcliff-pro check my_station.csv
   ```
   Reports missing percentages, detects breakpoint vs. fixed-interval gauges, warns if temperatures look like °F or if `SO_RAD` looks like Langleys instead of W/m², and prints the exact Core flags to use.
2. **Find stations & download harmonized weather (`stations` and `fetch`):**
   ```bash
   weppcliff-pro stations --lat 42.212 --lon -71.114 --limit 5
   weppcliff-pro fetch --lat 42.212 --lon -71.114 --start 2020-01-01 --end 2023-12-31 -o site.csv
   ```
   Combines sub-daily rainfall (`iem-asos`, `ghcnd`, `daymet`, `prism`, or `nldas2`) with daily weather (`nasa-power`, `open-meteo`, `ghcnd`, `daymet`, `prism`, or `nldas2`), harmonizes `SO_RAD` directly to daily mean **W/m²** for Core `-u m`, and saves a `.meta.json` download receipt.
3. **Borrow from nearby stations for long outages (`spatial-fill`):**
   ```bash
   weppcliff-pro spatial-fill --target site.csv --donor neighbor1.csv --donor neighbor2.csv -o site_filled.csv
   ```
   Transfers bias-adjusted daily weather (inverse-distance weighted) and storm sequences from nearby gauges before you run Core PHIGI.
4. **Generate client-ready QA/QC reports (`report`):**
   ```bash
   weppcliff-pro report --cli Output/SITE.cli --format both --project "Watershed Study" -o reports/SITE_QA.pdf
   ```
   Produces matching PDF and editable Word (`.docx`) verification reports with `>= 11 pt` charts, climatology tables, validation badges, licensee provenance attribution, and SHA-256 input/output digests. *(Note: the 9-page V&V Technical Reference PDF is built via Python API `weppcliff_pro.vv_doc.generate_vv_reference_pdf`, not a CLI subcommand.)*
5. **Export directly to downstream models & GIS (`export`):**
   ```bash
   weppcliff-pro export --cli Output/SITE.cli --target all -o exports/
   ```
   Writes ready-to-use files for **RUSLE2, WEPPcloud, SWAT, HEC-HMS**, and **GIS** (GeoPackage, GeoJSON, GeoTIFF), paired with drop-in toolboxes in `pro/gis/` for **QGIS** and **ArcGIS Pro**.
6. **Review visually in the QA Workbench (`gui`):**
   ```bash
   weppcliff-pro gui --cli Output/SITE.cli
   ```
   Opens a desktop dashboard showing climate summaries, rainfall heatmaps, storm intensity distributions, `.cli` validation results, and PHIGI provenance in one window.

---

## 6. Practical Flag Cheat Sheet & Troubleshooting

### Everyday Core Options

| Task | Flags & Defaults |
| --- | --- |
| Standard CLI | `--help`, `--version`, `-q`/`--quiet`, `--no-banner`, `--config <toml>`, `--seed 42`, `--log-file <path>`, `-la y` |
| Input / Output | `-d ./Input`, `-f <file>`, `-o ./Output`, `-e ./Export`, `-p ./Plots`, `-fn station`, `-fsp <regex>`, `-rs`, `-ed 0`, `-ef npz` |
| Units & Dates | `-u m` (or `-u e`, optional exception list like `-u m SO_RAD`), `-dtf1 "%Y-%m-%d %H:%M:%S"`, `-dtf3`, `-sdt`, `-edt`, `-rtb m`, `-tz GMT` |
| Rainfall & Storms | `-pi f` (or minutes), `-cp`, `-ai f`, `-bf 1` (`0` = daily), `-sm 1` (`2` = single storm), `-tth 6.0`, `-dth 1.27`, `-ei`, `-ee R2`, `-os`, `-sod 0.5` |
| QC & Gap Filling | `-qc`, `-qcop b`, `-id`, `-pm`, `-st`, `-gf legacy` (**recommend `-gf phigi`**), `-io 20`, `-qi`, `-ns`, `-kg AUTO`, `-tauqc auto`, `-fcs`/`-fce`, `-ir` |
| Performance | `-mp t` (or core count), `-pd`, `-verb`, `-warn` |

### Top 10 Everyday Hiccups & 30-Second Fixes

1. **Solar radiation looks twice as high (or 20× too low) in the `.cli` header:** Default `-u m` / `-u e` expects daily mean **W/m²** (`50–380`). Convert MJ/m²/day by `× 11.5741`, or pass `-u m SO_RAD` (or `-u e SO_RAD`) if your column is already in Langleys/day (`150–750`).
2. **Program pauses waiting for input in a script:** Add `-la y`, set `accept_license = true` in `job.toml`, or set `WEPPCLIFF_ACCEPT_LICENSE=1`.
3. **Less than one full calendar year:** Continuous WEPP simulation (`-sm 1`) needs at least one complete Jan 1–Dec 31 year in both `DT_1` and `DT_3`. For short single-storm studies, pass `-sm 2`.
4. **Temperatures look way too hot (`80–100` °C in `.cli`):** Your CSV is in °F/inches/mph—add **`-u e`**.
5. **Dates fail to parse from Excel:** Check your raw CSV in Notepad and pass the matching format, e.g., `-dtf1 "%m/%d/%Y %H:%M"`.
6. **`CLIValidationError` and a `.cli.invalid` file appear:** WEPPCLIFF refused to write a broken climate file (such as inverted timestamps or non-finite monthly headers). Re-run with `-qc -verb` to inspect which date or header row triggered the check.
7. **Dry days marked missing (or outages treated as dry):** Pass `-pi 15` (your logger's interval) for fixed-interval gauges, or leave `-pi f` for breakpoint-only files.
8. **Corporate firewall blocks `pip install`:** Build `wheelhouse/` once on an online machine (`Installer/build_offline_bundle.{ps1,sh}`) and install offline with `--locked`.
9. **`--config` rejects a key:** Keys match flag names without the leading dash (`qc`, `gf`, `io`), plus `seed`, `quiet`, `no_banner`, `log_file`, `accept_license`.
10. **Want to verify every column before running Core?** Run `weppcliff-pro check my_station.csv` first—it catches units, intervals, missingness, and `SO_RAD` traps automatically.
