# WEPPCLIFF (Python)

Python port of [WEPPCLIFF](https://github.com/ryanpmcg/WEPPCLIFF) — a command-line tool for preparing climate inputs for WEPP, quality checking, gap filling, and erosion-index calculations (USLE-family models). The original R software was published in the Journal of Open Source Software [![DOI](https://joss.theoj.org/papers/10.21105/joss.02029/status.svg)](https://doi.org/10.21105/joss.02029).

## Documentation

User and developer documentation lives in [`Documentation/`](Documentation/):

| Document | Description |
|----------|-------------|
| [Online Vignettes (Learning Hub)](Documentation/Vignettes/index.md) | **New to WEPPCLIFF? Start here:** 7 hands-on vignettes from installation to PHIGI, EI30 & GIS |
| [Interactive HTML Portal](Documentation/Vignettes/site/index.html) | Self-contained browser edition (auto-deployed via `.github/workflows/docs.yml`) |
| [User Guide PDF Backup](Documentation/WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf) | Complete 19-page print-ready PDF edition of all vignettes |
| [Manual.md](Documentation/Manual.md) | Complete CLI flags, arguments, and usage reference |
| [Tutorial/](Tutorial/) | Step-by-step tutorial and `AutoTutorial.sh` |
| [Planning/](Documentation/Planning/) | Implementation plans and agent guide |
| [JOSS-PAPER/](JOSS-PAPER/) | Draft paper on Python gap filling (PyMICE / PHIGI), multiseed tables, new vs legacy features |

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

- **Community / Open Source:** [GNU Affero General Public License v3.0 (AGPL-3.0-or-later)](LICENSE) — free for academic, agency, and open-source use.
- **Commercial / OEM / Enterprise:** See [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) for commercial licensing (AGPL waiver for SaaS/OEM embedding, signed enterprise installers, commercial Pro tooling, and support SLAs). Contact: `ryanpmcgehee@gmail.com`.

See also: [CHANGELOG.md](CHANGELOG.md) | [SECURITY.md](SECURITY.md) | [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) | [CLA.md](CLA.md).