# WEPPCLIFF 2.1 Learning Hub & Online Vignettes

Welcome to the official hands-on guide to **WEPPCLIFF 2.1** — designed to take a completely new user from zero installation to validated WEPP `.cli` files, physics-informed gap-filling (**PHIGI**), rainfall erosivity ($EI_{30}$ / R-factor), and commercial GIS/reporting workflows.

> **Offline / Print Backup:** A complete, self-contained print-ready PDF edition of all seven vignettes is available at [WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf](../WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf).  
> **Interactive Web Edition:** Open [site/index.html](site/index.html) in any browser (ready for direct GitHub Pages deployment).

---

## Recommended Learning Path

| Vignette | Topic | Time | Level |
| --- | --- | --- | --- |
| **[01 — Getting Started & Installation](01-getting-started-and-installation.md)** | What WEPPCLIFF does; Windows/macOS/Linux, offline `wheelhouse/`, and Pro `.exe` installs | 5 min | Beginner |
| **[02 — Your First WEPP `.cli` File](02-your-first-cli-file.md)** | End-to-end 5-minute walkthrough using the bundled 19-yr KMQE station; reading `.cli` output | 5 min | Beginner |
| **[03 — Preparing Your Own Weather Data](03-preparing-your-own-weather-data.md)** | Input CSV schema, minimal templates, units (W/m² in → Langleys/day .cli), breakpoint vs. interval, top 7 pitfalls | 10 min | Beginner |
| **[04 — Quality Control & PHIGI Gap-Filling](04-quality-control-and-gap-filling-phigi.md)** | `-qc` filters, choosing an engine, PHIGI L0–L6 explained, `--seed` determinism & `Imputation-Report.json` | 10 min | Intermediate |
| **[05 — Erosivity, Exports & Batch Runs](05-erosivity-exports-and-reproducible-jobs.md)** | Storm separation & $EI_{30}$/R-factor (`-ei`), `-ed` exports, `job.toml` configs, parallel `-mp`, `.cli` input | 10 min | Intermediate |
| **[06 — Commercial Pro Workflows & GIS](06-commercial-pro-workflows-and-gis.md)** | Desktop GUI Workbench, auto-fetchers, preflight checks, spatial donors, PDF/DOCX QA reports, RUSLE2/SWAT/HEC-HMS/GIS | 15 min | Pro / Commercial |
| **[07 — Troubleshooting, Exit Codes & FAQ](07-troubleshooting-and-faq.md)** | Common errors decoded, exit codes, Southern Hemisphere & missing-solar FAQ, CLI cheat sheet | 5 min | Reference |

---

## Additional Reference Documentation

- **Complete Flag & Technical Reference:** [Manual.md](../Manual.md) (all 72 CLI flags, TOML schema, and provenance specification)
- **Minimal Input CSV Templates:** [template_breakpoint.csv](../../Input/Templates/template_breakpoint.csv) and [template_daily.csv](../../Input/Templates/template_daily.csv)
- **Release Notes:** [CHANGELOG.md](../../CHANGELOG.md)
- **Commercial Licensing:** [COMMERCIAL_LICENSE.md](../../COMMERCIAL_LICENSE.md)
