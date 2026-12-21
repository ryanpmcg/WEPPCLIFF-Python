# WEPPCLIFF (Python)

Python port of [WEPPCLIFF](https://github.com/ryanpmcg/WEPPCLIFF) — a command-line tool for preparing climate inputs for WEPP, quality checking, gap filling, and erosion-index calculations (USLE-family models). The original R software was published in the Journal of Open Source Software [![DOI](https://joss.theoj.org/papers/10.21105/joss.02029/status.svg)](https://doi.org/10.21105/joss.02029).

## Documentation

Read the full interactive documentation online at **[https://ryanpmcg.github.io/WEPPCLIFF-Python/](https://ryanpmcg.github.io/WEPPCLIFF-Python/)** (all text, tables, and figures typeset at **>= 11 pt**), or browse the local Markdown and PDF editions in [`Documentation/`](Documentation/):

| Document | Online (GitHub Pages) | Local Markdown & PDF |
|----------|-----------------------|----------------------|
| **Documentation Hub** | [ryanpmcg.github.io/WEPPCLIFF-Python](https://ryanpmcg.github.io/WEPPCLIFF-Python/) | [index.md](Documentation/Vignettes/index.md) · [Complete PDF Backup (67 pp.)](Documentation/WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf) |
| **Installer & Quick Start Guide** | [installer-quick-start.html](https://ryanpmcg.github.io/WEPPCLIFF-Python/installer-quick-start.html) | [installer-quick-start.md](Documentation/Vignettes/installer-quick-start.md) · [PDF](Documentation/WEPPCLIFF-2.1-Installer-Quick-Start-Guide.pdf) |
| **User Guide** (Core 2.1 + Pro) | [user-guide.html](https://ryanpmcg.github.io/WEPPCLIFF-Python/user-guide.html) | [user-guide.md](Documentation/Vignettes/user-guide.md) · [PDF](Documentation/WEPPCLIFF-2.1-User-Guide.pdf) |
| **Technical Documentation** | [technical-documentation.html](https://ryanpmcg.github.io/WEPPCLIFF-Python/technical-documentation.html) | [technical-documentation.md](Documentation/Vignettes/technical-documentation.md) · [PDF](Documentation/WEPPCLIFF-2.1-Technical-Documentation.pdf) |
| **Tutorial Guide** | [tutorial-guide.html](https://ryanpmcg.github.io/WEPPCLIFF-Python/tutorial-guide.html) | [tutorial-guide.md](Documentation/Vignettes/tutorial-guide.md) · [PDF](Documentation/WEPPCLIFF-2.1-Tutorial-Guide.pdf) |
| **Topic Vignettes (01–07)** | [01](https://ryanpmcg.github.io/WEPPCLIFF-Python/01-getting-started-and-installation.html) · [02](https://ryanpmcg.github.io/WEPPCLIFF-Python/02-your-first-cli-file.html) · [03](https://ryanpmcg.github.io/WEPPCLIFF-Python/03-preparing-your-own-weather-data.html) · [04](https://ryanpmcg.github.io/WEPPCLIFF-Python/04-quality-control-and-gap-filling-phigi.html) · [05](https://ryanpmcg.github.io/WEPPCLIFF-Python/05-erosivity-exports-and-reproducible-jobs.html) · [06](https://ryanpmcg.github.io/WEPPCLIFF-Python/06-commercial-pro-workflows-and-gis.html) · [07](https://ryanpmcg.github.io/WEPPCLIFF-Python/07-troubleshooting-and-faq.html) | [Documentation/Vignettes/](Documentation/Vignettes/) |
| **CLI Reference Manual** | — | [Documentation/Manual.md](Documentation/Manual.md) |
| **Software Licensing Guide** | — | [Documentation/LICENSING_GUIDE.md](Documentation/LICENSING_GUIDE.md) · [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) |
| **JOSS 2.1 Manuscript Draft** | — | [JOSS-PAPER/paper.md](JOSS-PAPER/paper.md) · [paper.bib](JOSS-PAPER/paper.bib) |
| **Legacy Shell Tutorial & Planning** | — | [Tutorial/](Tutorial/) · [Documentation/Planning/](Documentation/Planning/) |

## Install

From the repository root:

```bash
bash Installer/Install.sh
```

Or manually:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt   # pulls PyMICE from github.com/ryanpmcg/PyMICE
pip install -e .
```

Requires Python 3.10+.

## Quick start

```bash
.venv/bin/python weppcliff.py -f ASOS_BPT_KMQE.csv -la y
```

## Tutorial, autotest, and tests

```bash
bash Tutorial/AutoTutorial.sh
bash Autotest/AutoTest.sh
.venv/bin/python -m pytest Development/tests/
```

Development tooling (scripts, reports, launchers) is described in [Development/README.md](Development/README.md).

### Ampute–impute experiment matrix

Dual whole-series vs hole-only climate scoring across experiments A–G (MCAR, powered short gaps, seasonal long gaps, variable-absent, breakpoints, PHIGI workflow, MNAR):

```bash
.venv/bin/python Development/scripts/run_experiment_matrix.py --list
.venv/bin/python Development/scripts/run_experiment_matrix.py --profile default --workers 4
```

See [Documentation/Planning/AmputeImputeExperimentMatrix.md](Documentation/Planning/AmputeImputeExperimentMatrix.md).

## Defaults and multi-climate validation

- **`SO_RAD` input** under default `-u m` and `-u e` is daily mean **W/m²** (about 50–380). WEPPCLIFF converts it to Langleys/day (`× 2.0650`) in the `.cli` file. If the column is already Langleys/day (150–750), pass `-u m SO_RAD` or `-u e SO_RAD`.
- **End-of-interval midnight (`00:00:00`):** For precipitation timestamps, `YYYY-MM-DD 00:00:00` is midnight ending the **previous** calendar day (`24:00:00` on `D - 1`), not the start of day `D`. A leading `YYYY-01-01 00:00:00` row that falls outside the simulated daily window is excluded when filtering precipitation to that window.
- **MICE iterations (`-io`)** default to **20**. One missing column uses `maxit = 1`. Several missing columns scale from 5 up to `-io`.
- **PHIGI vs legacy MICE** on 230 US ASOS stations (Köppen A/B/C/D, 920 runs, 0 errors). On `holdout_random`, PHIGI median `mass_ratio` is 0.998, depth bias +1.0%, I30 bias +1.2%, p90 I30 bias +0.9%, and `SO_RAD` RMSE is 118.2 versus 179.8 Ly/d (1.73× faster). Tables: [Development/reports/multistation_200_summary.md](Development/reports/multistation_200_summary.md).

## Repository layout

```
Source/                              # production code
Input/  Export/  Output/  Plots/   # runtime directories
Tutorial/                            # step-by-step tutorial and AutoTutorial.sh
Documentation/                       # manual and planning docs
Development/                         # tests, scripts, reports
Installer/  Autotest/
weppcliff.py                         # CLI entry point
```

## License & Commercial Distribution

WEPPCLIFF Core is dual-licensed:

- **Community / Open Source:** [GNU Affero General Public License v3.0 (AGPL-3.0-or-later)](LICENSE) — free for any use (including academic, agency, open-source, and internal commercial modeling) that strictly complies with AGPL-3.0 terms.
- **Commercial / OEM / Enterprise:** See [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) and the plain-language [Software Licensing Guide](Documentation/LICENSING_GUIDE.md) for AGPL-3.0 commercial waivers (closed-source SaaS/cloud/OEM embedding), **WEPPCLIFF Pro** access, signed installers, and support agreements. Contact: `ryanpmcgehee@gmail.com`.

See also: [CHANGELOG.md](CHANGELOG.md) | [SECURITY.md](SECURITY.md) | [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) | [CLA.md](CLA.md).