# WEPPCLIFF 2.1 & Pro — Tutorial Guide

> **Goal:** Walk step by step through five realistic projects—from generating your very first `.cli` file in five minutes to running a full commercial WEPPCLIFF Pro consulting workflow with automated station downloads, neighbor gap filling, Word/PDF QA reports, and GIS exports.

---

## How to Use This Tutorial Guide

Pick whichever tutorial matches what you need today—each one takes 5 to 15 minutes and gives you copy-paste commands plus clear checkpoints so you know immediately when everything worked:

| Tutorial | Edition | What You Will Build | Time |
| --- | --- | --- | --- |
| **Tutorial 1** | Core 2.1 | Your first validated breakpoint `.cli` file from bundled sample data | 5 min |
| **Tutorial 2** | Core 2.1 | A clean custom station CSV (with safe `SO_RAD` units & logger flags) | 10 min |
| **Tutorial 3** | Core 2.1 | Quality-checked, PHIGI gap-filled climate file + audit report | 10 min |
| **Tutorial 4** | Core 2.1 | Storm erosivity ($EI_{30}$), reusable `job.toml` recipe, & batch folder run | 10 min |
| **Tutorial 5** | Pro + Core | Full consulting pipeline: discover → fetch → check → spatial-fill → report → GIS | 15 min |

*(Haven't installed WEPPCLIFF yet? Start with the [Installer (Quick Start) Guide](installer-quick-start.md) first. All commands below assume you are inside your `WEPPCLIFF` folder—on Windows replace `.venv/bin/weppcliff` with `.\.venv\Scripts\weppcliff.exe`.)*

---

## Tutorial 1: Your First `.cli` File in Five Minutes

### Step 1: Run on the Bundled Blue Hill Observatory Record

WEPPCLIFF ships with a real multi-year ASOS breakpoint weather file (`Input/ASOS_BPT_KMQE.csv`). Run this single command to convert it into a validated WEPP climate file:

```bash
.venv/bin/weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -fn KMQE_first -la y
```

### Step 2: Inspect What WEPPCLIFF Built

Open `Output/KMQE_first.cli` in any text editor. Here is what you are looking at:

- **Lines 1–15 (Station Header):** Shows your station ID (`KMQE`), latitude (`42.22`), longitude (`-71.12`), elevation (`199 m`), simulation span, and 12 monthly averages for max temperature (°C), min temperature (°C), solar radiation (**Langleys/day**), and precipitation (mm).
- **Daily Rows:** Every calendar day gets a clean row of daily weather. Whenever rain fell (`nbrkpt > 0`), the indented lines right below it give the elapsed time (hours from midnight) and cumulative rainfall depth (mm) for every recorded breakpoint.

### Step 3: Run the Automated Tutorial Verification (Optional)

Want to verify that your computer reproduces the bundled tutorial benchmark automatically? Run:

```bash
# macOS / Linux
bash Tutorial/AutoTutorial.sh
```

```powershell
# Windows
.\Tutorial\AutoTutorial.bat
```

If it finishes cleanly without errors, your Core installation is 100% verified.

---

## Tutorial 2: Formatting & Validating Your Own Station CSV

### Step 1: Copy the Right Template

Start from one of the two templates bundled in `Input/Templates/`:

- **`template_breakpoint.csv`** if you have sub-daily rainfall timestamps (ASOS, tipping bucket, 5- or 15-minute logger).
- **`template_daily.csv`** if you only have daily total rainfall.

Copy the template to `Input/MY_SITE.csv` and paste your rainfall rows into `DT_1` / `PRECIP`, your daily weather rows into `DT_3` through `DP_TEMP`, and your station name, latitude, longitude, and elevation into row 0 (`STATION`, `LAT`, `LON`, `ELEV`).

### Step 2: Check Your Solar Radiation Units Before You Run

This 10-second check prevents the most common mistake in WEPP climate preparation:

- **Your column is daily mean W/m²** (`50–380`): Do nothing extra—default `-u m` (and `-u e`) converts W/m² to Langleys/day (`× 2.0650`) automatically.
- **Your column is MJ/m²/day** (`5–30`, common from NASA POWER or Open-Meteo): Multiply the column by **`11.5741`** in Excel or Python so it is in daily mean W/m².
- **Your column is already Langleys/day** (`150–750`): Leave your numbers untouched and add **`-u m SO_RAD`** (or **`-u e SO_RAD`** for English units) when running WEPPCLIFF so it skips the `W/m² → Langley` conversion.

### Step 3: Match Your Gauge Type with One Flag

Pick the command that matches your file:

```bash
# Regular 15-minute US-customary logger (°F, inches, mph, W/m² solar)
.venv/bin/weppcliff -d Input -f STATION.csv -o Output -u e -pi 15 -qc -id -pm -st -gf phigi -la y

# Daily-only metric rain gauge (no sub-daily breakpoints)
.venv/bin/weppcliff -d Input -f DAILY.csv -o Output -bf 0 -qc -id -pm -gf phigi -la y

# Metric spreadsheet whose SO_RAD is already in Langleys/day and uses Excel US dates
.venv/bin/weppcliff -d Input -f MY_SITE.csv -o Output -u m SO_RAD -dtf1 "%m/%d/%Y %H:%M" -qc -id -pm -st -gf phigi -la y
```

**Sanity Check:** Open your output `.cli` header and glance at the monthly solar radiation row—typical mid-latitude values sit around `130–250 Ly/day` in winter and `450–650 Ly/day` in summer. If you see `> 900 Ly/day` (doubled!) or `< 40 Ly/day` (still in MJ/m²!), re-check Step 2.

---

## Tutorial 3: Quality Control & PHIGI Gap Filling on Real Gaps

### Step 1: Run Full QC + PHIGI with Audit Provenance

```bash
.venv/bin/weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

Here is what each flag is doing for you:
- `-qc` screens bad sensor readings before gap filling.
- `-id -pm -st -gf phigi` runs PHIGI's physics-informed daily and sub-daily storm-template gap filler.
- `-ei -ed 1` computes storm erosivity and exports full CSV tables + `.npz` archive.
- `-ir --seed 42` locks reproducibility and writes `Export/Imputation-Report.json`.

### Step 2: Read `Export/Imputation-Report.json`

Open `Export/Imputation-Report.json`. Check four fields:
1. **`layers_used`** — Confirms `L0` through `L6` executed.
2. **`confidence_tier`** — `high` means plenty of local station donors supported every step; `medium` or `low` flags sparse periods (check `notes` for exact dates).
3. **Imputed cell counts** — Tells you exactly how many daily weather values, wet/dry events, and sub-daily storm sequences were filled.
4. **`provenance.input_sha256`** — Cryptographic fingerprint proving which exact input CSV generated this `.cli` file.

### Step 3: Compare PHIGI vs. Legacy MICE Yourself

Run the same file with `-gf legacy` into a separate filename (`-fn KMQE_legacy`) and compare the monthly headers and storm `Export/` tables side by side. You'll see PHIGI finishes noticeably faster while keeping solar radiation physically bounded and storm peak intensity ($I_{30}$) crisp.

---

## Tutorial 4: Erosivity ($EI_{30}$), Reusable `job.toml`, & Batch Runs

### Step 1: Compare Multiple Kinetic Energy Equations

To calculate storm erosivity using all six classic USDA equations (`AH282`, `AH537`, `AH703`, `BF`, `MM`, `R2`) and drop tiny non-erosive showers (`< 0.5 in`), run:

```bash
.venv/bin/weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export -qc -ei -ee ALL -os -ed 5 -la y
```

Open the storm CSV in `Export/` to inspect storm depth, duration, $I_{30}$, kinetic energy (`KE_*`), and erosivity (`EI_*`) for every event in the record.

### Step 2: Save a Version-Controlled `job.toml` Recipe

Create `kmqe_job.toml` in your project folder:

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
ee = "R2"
ed = 1
ir = true
```

Run it cleanly with logging:

```bash
.venv/bin/weppcliff --config kmqe_job.toml --quiet --log-file logs/kmqe_run.log
```

### Step 3: Process an Entire Folder of Stations in Parallel

Put all your project CSVs into `Input/WatershedBatch/`, omit `-f`, and let WEPPCLIFF fan out across your CPU cores automatically:

```bash
WEPPCLIFF_ACCEPT_LICENSE=1 .venv/bin/weppcliff -d Input/WatershedBatch -o Output/WatershedBatch -e Export/WatershedBatch -fsp ".*\.csv$" -qc -id -pm -st -gf phigi -ei -ed 1 -ir -mp 8 --no-banner
```

---

## Tutorial 5: End-to-End WEPPCLIFF Pro Consulting Workflow

Suppose a client gives you only project coordinates (`42.212, -71.114`) and asks for a validated 4-year WEPP climate file, a QA/QC report they can attach to an engineering submittal, and exports for RUSLE2, SWAT, and QGIS. Once your Pro license is active (`weppcliff-pro activate WPRO-...` or `weppcliff-pro install-license site.lic`), here is the entire workflow in six commands:

### Step 1: Discover Nearby Observing Stations

```bash
weppcliff-pro stations --lat 42.212 --lon -71.114 --limit 5
```

This returns the five closest NWS/ASOS stations ranked by distance (km) and elevation so you can pick a primary station and backup donors.

### Step 2: Download & Harmonize Weather Data

```bash
weppcliff-pro fetch --lat 42.212 --lon -71.114 --start 2020-01-01 --end 2023-12-31 -o work/site.csv
```

Pro automatically fetches sub-daily rainfall from IEM ASOS and daily weather from NASA POWER, converts `SO_RAD` straight into Core-ready daily mean **W/m²**, and saves `work/site.meta.json` recording the exact source URLs and SHA-256 checksum.

### Step 3: Run a One-Second Preflight Check

```bash
weppcliff-pro check work/site.csv
```

Verify `PASS`, inspect any missing percentages, and note the suggested CLI flags.

### Step 4: Fill Multi-Month Outages from Nearby Donors (When Needed)

If your primary gauge has a long outage, fetch one or two neighboring stations and transfer bias-adjusted weather and storm events:

```bash
weppcliff-pro spatial-fill --target work/site.csv --donor work/neighbor1.csv --donor work/neighbor2.csv -o work/site_filled.csv
```

### Step 5: Build the `.cli` File & Client-Ready PDF + Word QA Reports

Run Core PHIGI on your prepared file, then generate matching PDF and editable `.docx` QA reports:

```bash
WEPPCLIFF_ACCEPT_LICENSE=1 weppcliff -d work -f site_filled.csv -o output -e export -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 --no-banner

weppcliff-pro report --cli output/KMQE.cli --export-dir export --input-file work/site_filled.csv --format both --project "Blue Hill Watershed Study" --client "State Conservation Agency" -o reports/KMQE_QA.pdf
```

You now have both `reports/KMQE_QA.pdf` (ready to submit) and `reports/KMQE_QA.docx` (ready to edit in Microsoft Word), complete with `>= 11 pt` charts, monthly climatology tables, and cryptographic SHA-256 provenance linking `site_filled.csv` → `Imputation-Report.json` → `KMQE.cli`.

### Step 6: Export to Downstream Models & Inspect in the QA Workbench

```bash
weppcliff-pro export --cli output/KMQE.cli --export-dir export --target all -o exports/
weppcliff-pro gui --cli output/KMQE.cli
```

Inside `exports/` you now have ready-to-import files for **RUSLE2, WEPPcloud, SWAT, HEC-HMS**, and **GIS** (GeoPackage, GeoJSON, GeoTIFF) that open cleanly in QGIS or ArcGIS Pro, while the QA Workbench lets you inspect every chart interactively before delivery.
