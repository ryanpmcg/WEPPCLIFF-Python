# Vignette 6: Commercial Pro Workflows — Fetch, Spatial Donors, QA Reports, GIS & Desktop GUI

> **Audience:** Users of **WEPPCLIFF Pro 2.1** (commercial companion suite).  
> **Goal:** Go from a project latitude/longitude to a validated `.cli`, client-ready PDF & Word QA reports, and GIS/model exports in minutes — via CLI or Desktop GUI.

---

## Step 0: Activate Your WEPPCLIFF Pro License

WEPPCLIFF Pro requires an active commercial or manually issued evaluation license (no public trial):

```bash
# Standard workstation (online key -> caches signed 30-day offline Ed25519 lease):
weppcliff-pro activate WPRO-XXXX-XXXX-XXXX-XXXX

# Air-gapped workstation or Docker (zero outbound network traffic):
weppcliff-pro install-license /path/to/license.lic

# Inspect active organization attribution & lease status, or release a seat:
weppcliff-pro license-status
weppcliff-pro deactivate
```

---

## Workflow A: Point-and-Click Desktop GUI

Launch the Desktop Workbench from the Start Menu (**WEPPCLIFF Pro Desktop Workbench**) or terminal:

```bash
weppcliff-pro gui
# Or open an existing .cli directly in the Visual QA/QC Workbench:
weppcliff-pro gui --cli Output/KMQE.cli
```

The GUI organizes the entire commercial workflow into 4 tabs (plus a top-bar **License...** manager for online activation, offline `.lic` import, and seat deactivation):
1. **Fetch & Spatial Fill** — Discover nearest ASOS stations, fetch & harmonize weather CSVs (including optional GHCNd ID and offline PRISM/NLDAS-2/GHCNd CSVs), or fill multi-week outages from neighboring donor stations (leave Donors blank to auto-fetch the 2 nearest ASOS stations).
2. **Preflight & Run Core** — Run instant preflight checks, save/load `job.toml` presets, and execute WEPPCLIFF Core with live log output.
3. **Visual QA/QC Workbench** — Inspect **Monthly Climatology**, **Daily Time Series**, **Year × Month Outage Heatmap**, and **Storm Hyetograph** (cumulative depth + intensity bars) with interactive zoom, pan, and PNG export.
4. **Reports & GIS Exports** — One-click PDF/DOCX QA reports and RUSLE2 / WEPPcloud / SWAT / HEC-HMS / GIS exports.

---

## Workflow B: End-to-End Pro CLI Pipeline

### Step 1: Discover Nearest Stations to Your Site
```bash
weppcliff-pro stations --lat 42.212 --lon -71.114 --limit 5
```
Returns the closest NWS/ASOS observing stations ranked by Haversine distance (km) with elevation and coordinates.

### Step 2: Automatically Fetch & Harmonize Climate Data
```bash
# Sub-daily ASOS precip + NASA POWER daily weather (auto-discovers nearest station!)
weppcliff-pro fetch --lat 42.212 --lon -71.114 \
  --start 2020-01-01 --end 2023-12-31 -o site_raw.csv

# Or specify station & alternative sources:
# --precip-source: iem-asos | ghcnd | daymet | prism | nldas2
# --daily-source:  nasa-power | open-meteo | ghcnd | daymet | prism | nldas2
weppcliff-pro fetch --station KBOS --daily-source open-meteo \
  --start 2020-01-01 --end 2023-12-31 -o kbos.csv
```
Writes both `site_raw.csv` and `site_raw.meta.json` (source URLs, coordinates, and output SHA-256).

### Step 3: Preflight Validation (Before Running Core)
```bash
weppcliff-pro check site_raw.csv
# Machine-readable JSON for CI/automation:
weppcliff-pro check site_raw.csv --json
```
Checks required columns, metadata bounds, breakpoint vs. regular-interval detection, missingness rates, temperature inversions, negative precip, unit plausibility (°F vs. °C, Ly/d), and prints exact recommended `weppcliff` flags.

### Step 4: Multi-Station Spatial Donor Gap-Filling (Optional for Long Outages)
When a target station has multi-week/multi-month outages, borrow concurrent weather and storm profiles from nearby stations using skill-weighted IDW, monthly bias/normal-ratio calibration, lapse-rate fallback, and circular wind averaging:

```bash
weppcliff-pro spatial-fill \
  --target site_raw.csv \
  --donor neighbor1.csv --donor neighbor2.csv \
  -o site_filled.csv

# Or auto-discover and fetch the 2 nearest ASOS donors automatically:
weppcliff-pro spatial-fill --target site_raw.csv --auto-fetch-donors 2 -o site_filled.csv
```

### Step 5: Run WEPPCLIFF Core
```bash
weppcliff -d . -f site_filled.csv -o Output -e Export \
  -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

### Step 6: Generate Client-Ready PDF & Word (`.docx`) QA/QC Reports
```bash
weppcliff-pro report \
  --cli Output/KOWD.cli \
  --export-dir Export \
  --input-file site_filled.csv \
  --format both \
  --project "Watershed Erosion Assessment" \
  --client "Acme Civil Engineering" \
  --prepared-by "J. Smith, PE" \
  -o Reports/KOWD_QA.pdf
```
Produces **both** `Reports/KOWD_QA.pdf` (4-page executive verification PDF) and `Reports/KOWD_QA.docx` (editable Microsoft Word appendix with styled tables, embedded high-DPI charts, and full SHA-256 provenance audit trail).

### Step 7: Export to RUSLE2, WEPPcloud, SWAT, HEC-HMS & OGC GIS
```bash
# Export all 5 targets at once:
weppcliff-pro export --cli Output/KOWD.cli --export-dir Export --target all -o ModelExports/

# Multi-station regional GIS R-factor & precipitation GeoTIFF + GeoPackage:
weppcliff-pro export --cli Output/STN1.cli --cli Output/STN2.cli --target gis -o RegionalGIS/
```
Generates:
- **RUSLE2**: monthly climate & $EI_{30}$ distribution CSV + SI/US R-factor & 10-yr storm JSON
- **WEPPcloud**: validated `.cli` + custom-climate manifest JSON
- **SWAT / SWAT+**: `pcp`, `tmp`, `slr` (MJ/m²), `wnd`, `hmd` station & index `.txt` files
- **HEC-HMS**: incremental/cumulative hyetograph CSV + daily meteorology CSV
- **GIS**: `weppcliff_stations.geojson`, OGC GeoPackage 1.2 (`weppcliff_stations.gpkg`), and WGS84 Float32 GeoTIFFs (`weppcliff_rfactor_si.tif`, `weppcliff_annual_precip_mm.tif`)

### Step 8: Native QGIS & ArcGIS Pro Toolboxes
- **QGIS**: Processing Toolbox → Scripts → *Add Script to Toolbox* → select `gis/qgis_weppcliff_pro.py`.
- **ArcGIS Pro**: Catalog → Toolboxes → *Add Toolbox* → select `gis/WEPPCLIFF_Pro.pyt`.

---

**Previous:** [← Vignette 5: Erosivity, Exports & Batch Runs](05-erosivity-exports-and-reproducible-jobs.md) | **Next:** [Vignette 7: Troubleshooting & FAQ →](07-troubleshooting-and-faq.md)
