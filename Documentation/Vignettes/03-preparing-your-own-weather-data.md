# Vignette 3: Preparing Your Own Meteorological Data

> **Goal:** Format your own weather station spreadsheet into a clean WEPPCLIFF input file and avoid the most common beginner formatting traps.

## Starting Templates

WEPPCLIFF includes two minimal, ready-to-edit CSV templates in `Input/Templates/`:
- **`Input/Templates/template_breakpoint.csv`** — for sub-daily / tipping-bucket / ASOS breakpoint rainfall + daily weather
- **`Input/Templates/template_daily.csv`** — for daily-total rainfall + daily weather

Open `template_breakpoint.csv` to see the exact layout:

```csv
DT_1,PRECIP,DT_3,MAX_TEMP,MIN_TEMP,SO_RAD,W_VEL,W_DIR,DP_TEMP,STATION,LAT,LON,ELEV
2023-01-01 08:00:00,0.0,2023-01-01 00:00:00,6.5,-1.2,89.6,4.8,240.0,-2.5,SAMPLE_BPT,42.2167,-71.1167,199.0
2023-01-01 08:30:00,3.2,2023-01-02 00:00:00,4.1,-3.0,101.9,3.9,295.0,-4.8,,,,
2023-01-01 09:00:00,1.8,2023-01-03 00:00:00,7.8,0.5,79.9,5.4,190.0,-0.4,,,,
2023-01-03 14:00:00,0.0,,,,,,,,,,
2023-01-03 14:15:00,6.4,,,,,,,,,,
2023-01-03 14:30:00,2.1,,,,,,,,,,
```

> **Key Concept — Side-by-Side Columns:** Notice that precipitation (`DT_1`, `PRECIP`) and daily weather (`DT_3`, `MAX_TEMP` … `DP_TEMP`) sit **side by side** in the same CSV even though they have different row counts! Row 0 holds the station metadata (`STATION`, `LAT`, `LON`, `ELEV`). Leave trailing cells blank or `NA`.

---

## Required & Optional Columns

### 1. Precipitation Block (Required)
| Column | Meaning | Metric (`-u m`) | English (`-u e`) |
| --- | --- | --- | --- |
| `DT_1` | Precipitation timestamp | `YYYY-MM-DD HH:MM:SS` (customizable via `-dtf1`) | Same |
| `PRECIP` | Incremental (or cumulative with `-cp`) rainfall depth | **mm** | **inches** |

`DT_1` is the **end** of each precipitation interval. `YYYY-MM-DD 00:00:00` is midnight ending the **previous** calendar day (`24:00:00` on `D - 1`), not the start of day `D`. A leading `YYYY-01-01 00:00:00` row that falls outside the simulated daily window is excluded when filtering to that window.

### 2. Daily Weather Block (Required for `.cli` Output)
| Column | Meaning | Metric (`-u m`) | English (`-u e`) |
| --- | --- | --- | --- |
| `DT_3` | Daily date/timestamp | `YYYY-MM-DD HH:MM:SS` (customizable via `-dtf3`) | Same |
| `MAX_TEMP` | Daily maximum air temperature | **°C** | **°F** |
| `MIN_TEMP` | Daily minimum air temperature | **°C** | **°F** |
| `SO_RAD` | Daily mean solar irradiance (converted automatically to Langleys/day) | **W/m²** | **W/m²** |
| `W_VEL` | Daily mean wind speed | **m/s** | **mph** |
| `W_DIR` | Daily wind direction (meteorological, deg clockwise from N) | **0–360°** | **0–360°** |
| `DP_TEMP` | Daily mean dewpoint temperature | **°C** | **°F** |

> **Solar Radiation Unit Trap!** Under default `-u m` (and `-u e`), WEPPCLIFF expects input `SO_RAD` in **daily mean W/m²** (typically `50–380 W/m²`) and automatically converts it to **Langleys/day** (`× 2.0650 = 86400 / 41840`) for the WEPP `.cli` file:
> - From **MJ/m²/day** to daily mean **W/m²**: multiply by **`11.5741`** ($\text{W/m}^2 = \text{MJ/m}^2 \times 10^6 / 86400$)
> - If your spreadsheet is **already in Langleys/day** (`150–750 Ly/day`), pass **`-u m SO_RAD`** (or **`-u e SO_RAD`** for English units) so WEPPCLIFF skips the `W/m² → Langley` conversion instead of doubling it!

### 3. Station Metadata (Row 0)
| Column | Meaning | Units |
| --- | --- | --- |
| `STATION` | Station name/ID (used for `.cli` filename when `-fn station`) | text |
| `LAT` | Latitude (negative for Southern Hemisphere) | decimal degrees (`-90` to `90`) |
| `LON` | Longitude (negative for Western Hemisphere) | decimal degrees (`-180` to `180`) |
| `ELEV` | Station elevation | **m** (`-u m`) or **ft** (`-u e`) |

---

## Understanding Precipitation Modes

1. **Breakpoint-Only (Wet Rows + Zero Starter)** — *Default (`-pi f`)*  
   Include each wet timestamp plus the `0.0` timestamp right before rain started (like `template_breakpoint.csv`). Dry days do not need rows — WEPPCLIFF automatically treats missing calendar days as dry (`EVENT = 0`).
2. **Regular Fixed-Interval Gauge** — *Pass `-pi <minutes>`*  
   If your logger records every 5, 15, or 60 minutes (including `0.0` on dry days), pass `-pi 15` (for 15-minute data). WEPPCLIFF uses the exact interval to distinguish true dry periods from logger outages.
3. **Cumulative Gauge Readings** — *Pass `-cp`*  
   If `PRECIP` is cumulative (running total rather than incremental per step), add `-cp` so WEPPCLIFF differences it automatically.
4. **Daily-Only Weather** — *Pass `-bf 0`*  
   If you only have daily rainfall totals (no sub-daily timestamps), pass `-bf 0` to generate standard daily CLIGEN format instead of breakpoint format.

---

## Top 7 Beginner Mistakes (and How to Avoid Them)

1. **Less than one full calendar year**: Standard WEPP continuous simulation (`-sm 1`) requires at least one complete Jan 1–Dec 31 year present in **both** `DT_1` and `DT_3`. For short single-event studies, use `-sm 2`.
2. **Fahrenheit data run with default `-u m`**: Always pass `-u e` if temperatures are in °F and precipitation is in inches.
3. **Solar radiation unit mismatch (`MJ/m²` or already-Langley `SO_RAD`)**: Default `-u m` expects **W/m²** (`50–380`) and multiplies by `2.065` to output Langleys/day. Values around `5–30` (`MJ/m²`) will dramatically under-predict ET, while already-Langley values (`200–750`) without `-u m SO_RAD` will double into unphysical `> 1000 Ly/day` radiation!
4. **Custom date formats**: Excel often saves dates as `1/5/2023 8:30` instead of `2023-01-05 08:30:00`. Pass `-dtf1 "%m/%d/%Y %H:%M"` (and `-dtf3` if daily dates differ).
5. **UTF-8 BOM from Excel**: Excel's "CSV UTF-8" prepends a hidden byte-order mark (`\ufeff`). WEPPCLIFF 2.1 strips this automatically (`utf-8-sig`), so you're safe!
6. **Negative precipitation spikes**: Always include `-qc` so negative or impossible readings (`> 2000 mm`) are flagged and replaced rather than corrupting `.cli` depths.
7. **Not running preflight check first (Pro)**: If you have WEPPCLIFF Pro, run `weppcliff-pro check my_station.csv` before running WEPPCLIFF — it detects units, intervals, missing percentages, and suggests exact flags in 1 second!

---

**Previous:** [← Vignette 2: Your First `.cli` File](02-your-first-cli-file.md) | **Next:** [Vignette 4: Quality Control & PHIGI Gap-Filling →](04-quality-control-and-gap-filling-phigi.md)
