# WEPPCLIFF 2.1 & Pro — Documentation Hub

Welcome to the official **WEPPCLIFF 2.1 & Pro** documentation portal. Whether you are installing WEPPCLIFF for the very first time, preparing station spreadsheets for a consulting project, or auditing the statistical equations and 230-station multi-climate validation behind PHIGI, start with one of the **four core guides** below—each available online and as a print-ready PDF set at **11 pt or larger** throughout every paragraph, table, code block, and figure.

---

## The Four Core Guides (Core 2.1 + Pro)

| Guide | Audience & Style | Online Page | Print-Ready PDF |
| --- | --- | --- | --- |
| **1. Installer (Quick Start) Guide** | Conversational, zero-to-running setup for Core 2.1 (Windows, macOS, Linux, offline firewall bundles) and Pro (Windows `.exe`, Python, Docker) | [Installer (Quick Start) Guide](installer-quick-start.md) | [Installer Guide PDF](WEPPCLIFF-2.1-Installer-Quick-Start-Guide.pdf) |
| **2. User Guide** | Warm, plain-English day-to-day playbook covering data prep (`SO_RAD` W/m² vs. Langleys), QC, PHIGI gap filling, batch `job.toml`, Pro tools, and troubleshooting | [User Guide](user-guide.md) | [User Guide PDF](WEPPCLIFF-2.1-User-Guide.pdf) |
| **3. Technical Documentation** | Deep engineering and scientific reference: 1-based data slots (`1`–`22`), 3-state `EVENT`, PHIGI `L0`–`L6` equations, legacy MICE `adaptive_maxit`, KE/$EI_{30}$, `.cli` Rules 1–7, Pro internals, and full 230-station US V&V | [Technical Documentation](technical-documentation.md) | [Technical Docs PDF](WEPPCLIFF-2.1-Technical-Documentation.pdf) |
| **4. Tutorial Guide** | Hands-on, step-by-step worked walkthroughs from your first 5-minute `.cli` file to a complete Pro consulting + GIS pipeline | [Tutorial Guide](tutorial-guide.md) | [Tutorial Guide PDF](WEPPCLIFF-2.1-Tutorial-Guide.pdf) |

> **All-in-One Backup PDF:** Want the complete vignette handbook in a single file? Download [WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf](WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf).

---

## Bite-Sized Vignettes & Topic Modules

Prefer short, focused topic pages? All seven original vignette modules remain live and synchronized with the four guides:

1. [01. Getting Started & Installation](01-getting-started-and-installation.md) — Core vs. Pro, Python setup, offline wheelhouses
2. [02. Your First `.cli` File](02-your-first-cli-file.md) — Running `ASOS_BPT_KMQE.csv` and reading `.cli` output
3. [03. Preparing Your Own Weather Data](03-preparing-your-own-weather-data.md) — Side-by-side CSV templates, units (W/m² in → Langleys/day `.cli`), logger modes
4. [04. Quality Control & PHIGI Gap Filling](04-quality-control-and-gap-filling-phigi.md) — Cleaning glitches, PHIGI layers, 230-station validation highlights
5. [05. Erosivity, Exports, & Reproducible Jobs](05-erosivity-exports-and-reproducible-jobs.md) — $EI_{30}$ equations, `-ed` exports, `job.toml`, parallel batches
6. [06. Commercial Pro Workflows & GIS](06-commercial-pro-workflows-and-gis.md) — `check`, `stations`, `fetch`, `spatial-fill`, `report`, `export`, `gui`, QGIS/ArcGIS
7. [07. Troubleshooting & FAQ](07-troubleshooting-and-faq.md) — Quick fixes for solar units, Excel dates, firewalls, and `.cli.invalid`

---

## Ready-to-Use Templates & Research Resources

- **Starter CSV Templates:** [template_breakpoint.csv](templates/template_breakpoint.csv) (sub-daily rainfall) | [template_daily.csv](templates/template_daily.csv) (daily totals)
- **Full CLI Flag Manual:** [Documentation/Manual.md](../Manual.md)
- **JOSS Paper Manuscript (Updated 2.1):** [JOSS-PAPER/paper.md](../../JOSS-PAPER/paper.md)
- **Source Repository & Releases:** [github.com/ryanpmcg/WEPPCLIFF-Python](https://github.com/ryanpmcg/WEPPCLIFF-Python)
- **Software Licensing Guide (AGPL-3.0 & Commercial Dual Licensing):** [LICENSING_GUIDE.md](../LICENSING_GUIDE.md)
- **MODELS Lab Software Page:** [modelslab.org](https://modelslab.org)
