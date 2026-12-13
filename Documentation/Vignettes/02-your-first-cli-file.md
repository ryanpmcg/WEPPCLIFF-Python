# Vignette 2: Your First WEPP `.cli` File in 5 Minutes

> **Goal:** Run WEPPCLIFF on the bundled 19-year Blue Hill Observatory ASOS dataset (`Input/ASOS_BPT_KMQE.csv`), inspect the generated `.cli` file, and understand every output artifact.

## Step 1: Run WEPPCLIFF on the Sample Dataset

From your WEPPCLIFF directory (with `.venv` activated, or using the Pro Command Prompt), run:

```bash
weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

### What Each Flag Does

| Flag | Meaning |
| --- | --- |
| `-d Input` | Folder containing your input file |
| `-f ASOS_BPT_KMQE.csv` | Input meteorological filename |
| `-o Output` | Folder where the `.cli` file is written |
| `-e Export` | Folder where CSV summaries and `Imputation-Report.json` are written |
| `-qc` | Run quality-control checks (physical limits, spikes, stuck sensors) |
| `-id` | Impute (gap-fill) missing values |
| `-pm` | Use PyMICE multivariate imputation backend |
| `-st` | Use storm-template resampling to preserve sub-daily rain intensities |
| `-gf phigi` | Use **PHIGI** physics-informed gap-filling engine |
| `-ei` | Separate storms and compute erosion indices ($EI_{30}$ / R-factor) |
| `-ed 1` | Export all summary CSV tables (`0` = off, `1` = all) |
| `-ir` | Write `Imputation-Report.json` with diagnostics & SHA-256 provenance |
| `--seed 42` | Fixed random seed for 100% byte-identical reproducibility |
| `-la y` | Accept license agreement non-interactively |

On a typical laptop, this 19-year breakpoint record (89,977 sub-daily rain rows, 6,940 daily rows) finishes in **~20–25 seconds**.

---

## Step 2: Inspect the Generated Outputs

Open your `Output/` and `Export/` folders:

```text
Output/
  KMQE.cli                                 <-- Ready for USDA WEPP / CLIGEN!

Export/
  Imputation-Report.json                   <-- Gap-fill diagnostics & SHA-256 audit
  KMQE-Annual-Average.csv                  <-- Long-term annual climatology & R-factor
  KMQE-Annual-Time-Series.csv              <-- Year-by-year totals & annual EI30
  KMQE-Monthly-Averages.csv                <-- 12-month climatology table
  KMQE-Monthly-Time-Series.csv             <-- Month-by-month series
  KMQE-Biweekly-Averages.csv               <-- 26-period biweekly averages
  KMQE-Daily-Time-Series.csv               <-- Gap-filled daily weather table
  KMQE-Storm-Characteristics.csv           <-- Separated storm events + I30 & EI30
  KMQE-Precipitation-Breakpoints.csv       <-- Sub-daily breakpoint series
  KMQE-Precipitation.csv                   <-- Quality-controlled precip series
  KMQE.npz                                 <-- Compact binary archive of all tables
```

---

## Step 3: How to Read Your New `.cli` File

Open `Output/KMQE.cli` in any text editor. Every WEPP breakpoint `.cli` file has two parts:

### A. 15-Line CLIGEN Header
```text
 0.0
   1   1   1
   Station: KMQE
 Latitude Longitude Elevation (m) Obs. Years   Beginning Year  Years Simulated
  42.2167  -71.1167     199.00          19           2000              19
 Observed monthly ave max temperature (C)
   0.8   2.3   7.0  13.2  18.7  23.6  26.6  26.0  22.0  15.2   9.9   3.5
 Observed monthly ave min temperature (C)
  -6.6  -5.7  -1.3   3.7   9.0  14.6  17.6  17.4  13.5   7.6   2.6  -3.4
 Observed monthly ave solar radiation (Langleys/day)
 177.4 255.4 369.9 499.9 591.9 651.4 664.6 578.0 462.1 318.2 217.6 163.2
 Observed monthly ave precipitation (mm)
 106.7 128.7 128.1 105.3  95.8  88.6  78.6  84.0  97.1 121.8  97.1 124.6
  Day Month Year  Breaks  T-Max  T-Min   Rad   W-Vel  W-Dir  T-Dew
                    (#)    (C)    (C)   (L/d)  (m/s)  (Deg)   (C)
```
Check these numbers first — they give an instant sanity check of your site's coordinates, elevation, and seasonal cycle!

### B. Daily Lines & Breakpoint Pairs
```text
    1    1  2000      0     6.1   -2.8 180.4    5.2  230.0   -4.1
    2    1  2000      4     9.4    1.1 112.0    6.4  195.0    0.5
 10.833   0.00
 11.000   1.27
 11.250   4.57
 11.500   6.10
```
- **Dry day (`Breaks = 0`)**: Just one line with daily `T-Max`, `T-Min`, `Rad` (Langleys/day), `W-Vel` (m/s), `W-Dir` (deg), and `T-Dew` (°C).
- **Wet day (`Breaks = 4`)**: Followed immediately by 4 `(time_hours, cumulative_depth_mm)` pairs. Here rain began at `10.833` h (10:50 AM) with `0.00 mm` and reached `6.10 mm` cumulative depth by `11.500` h (11:30 AM).

---

## Step 4: Quick Verification Checklist

Before loading `KMQE.cli` into WEPP, verify:
1. **Zero CLI errors**: WEPPCLIFF automatically validates Rules 1–7 before writing the `.cli` file — if the command exited with code `0`, your `.cli` passed all hard structural and physical checks.
2. **Realistic header climatology**: Monthly precipitation for KMQE should sit around `78–129 mm/mo` (annual total `~1,256 mm/yr`).
3. **Check `Export/Imputation-Report.json`**: Confirm `confidence_tier` is `"high"` and note the input/output SHA-256 digests for your project audit log.

---

**Previous:** [← Vignette 1: Getting Started](01-getting-started-and-installation.md) | **Next:** [Vignette 3: Preparing Your Own Weather Data →](03-preparing-your-own-weather-data.md)
