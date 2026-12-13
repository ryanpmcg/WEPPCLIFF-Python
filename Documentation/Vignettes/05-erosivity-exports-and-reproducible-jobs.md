# Vignette 5: Erosivity ($EI_{30}$ / R-Factor), Exports, Batch Runs & TOML Configs

> **Goal:** Separate storms, calculate erosivity indices, automate multi-station runs, and store reproducible project settings in `job.toml`.

## 1. Storm Separation & Rainfall Erosivity (`-ei`)

Enable `-ei` to separate discrete storms and compute kinetic energy ($E$), peak 30-minute intensity ($I_{30}$), and storm erosivity ($EI_{30}$):

```bash
weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ei -ee R2 -ed 1 -la y
```

### Key Storm & Erosivity Controls
| Flag | Default | Meaning |
| --- | --- | --- |
| `-ei` | off | Enable storm separation & erosivity calculation |
| `-ee <eq>` | `R2` | Kinetic energy equation: `R2` (RUSLE2), `BF` (Brown & Foster 1987), `MC` (McGregor), `USLE` (Wischmeier & Smith 1978), or `ALL` |
| `-tth <hr>` | `6.0` | Dry inter-storm duration threshold (hours) separating independent storms |
| `-dth <mm>` | `1.27` | Minimum storm depth threshold (`1.27 mm` = 0.05 in) |
| `-os` / `-sod` | off / `0.5` | Omit very small storms below `-sod` inches (`12.7 mm` standard USLE cutoff) from EI totals |

Results appear in `Export/<STATION>-Storm-Characteristics.csv` (storm-by-storm $I_{30}$ and $EI_{30}$), `Export/<STATION>-Annual-Time-Series.csv` (annual R-factor), and `Export/<STATION>-Annual-Average.csv`.

---

## 2. Controlling Tabular Exports (`-ed`) and Diagnostic Plots (`-pd`)

- **`-ed 0`** — Off (`.cli` file only)
- **`-ed 1`** — Export **all** CSV tables (precip, storm, breakpoint, daily, monthly/annual series & averages)
- **`-ed 2`** — Compact binary `.npz` or `.parquet` store (`-ef npz|parquet`)
- **`-ed 3`..`11`** — Export a specific individual CSV table (see `weppcliff --help`)
- **`-pd`** — Generate PNG diagnostic plots (input series, histograms, monthly/annual/daily bars, storm histograms) inside `-p Plots`

---

## 3. Reproducible Project Files (`--config job.toml`)

Instead of typing 15 command-line flags on every run, save your project settings in a version-controlled `job.toml` file:

```toml
# job.toml — Blue Hill Observatory WEPP Climate Preparation
[weppcliff]
d = "Input"
f = "ASOS_BPT_KMQE.csv"
o = "Output"
e = "Export"
u = "m"
qc = true
id = true
pm = true
st = true
gf = "phigi"
ei = true
ee = "R2"
ed = 1
ir = true
seed = 42
la = "y"
```

Run it with a single command (any CLI flag overrides the TOML default):

```bash
weppcliff --config job.toml --log-file Output/run.log
```

---

## 4. Processing Many Stations in Parallel (Batch Mode)

Omit `-f` and place multiple station CSVs in `-d Input/`:

```bash
weppcliff -d Input -o Output -e Export -mp 4 \
  -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

- `-mp t` uses all available CPU cores; `-mp 4` caps parallel workers at 4.
- Progress for parallel runs is written to `Output/log.txt`.

---

## 5. Re-Processing Existing CLIGEN `.cli` Files

WEPPCLIFF 2.1 can also read an existing `.cli` file directly as input (e.g., to recompute headers, run QC/PHIGI on gaps, or compute $EI_{30}$):

```bash
weppcliff -d Output -f KMQE.cli -o Output_Checked -e Export_Checked \
  -ctr all -cow none -ei -ed 1 -la y
```

- `-ctr` (*CLI Trust Groups*): `all`, `none`, `meta`, `monthly`, `daily`, `precip`, `storm`, `bps`
- `-cow` (*CLI Overwrite Groups*): choose which sections to recompute from scratch.

---

**Previous:** [← Vignette 4: Quality Control & PHIGI](04-quality-control-and-gap-filling-phigi.md) | **Next:** [Vignette 6: Commercial Pro Workflows & GIS →](06-commercial-pro-workflows-and-gis.md)
