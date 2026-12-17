# WEPPCLIFF 2.1 & Pro — Installer (Quick Start) Guide

> **Goal:** Get WEPPCLIFF 2.1 Core or WEPPCLIFF Pro installed on your computer and produce your first validated `.cli` climate file in under ten minutes—even if you have never used Python before.

---

## 1. Welcome & Picking Your Edition

If you run WEPP or USLE/RUSLE2 soil-erosion models, you already know how frustrating weather files can be. Station downloads arrive with missing weeks, stuck sensors, mixed units, and uneven rainfall timestamps that take hours to clean by hand. **WEPPCLIFF** handles that entire preparation workflow for you: it reads your station records, catches bad readings, fills missing weather and rainfall realistically, separates individual rainstorms, and writes a clean, verified `.cli` climate file ready to drop straight into WEPP.

Before you install anything, take ten seconds to pick the edition that fits your work:

| Feature | **WEPPCLIFF 2.1 Core** *(Free, AGPL-3.0)* | **WEPPCLIFF Pro** *(Commercial Companion)* |
| --- | --- | --- |
| Best for | Researchers, students, agencies, and open-source modeling | Consulting firms, engineering teams, and enterprise workflows |
| Full climate pipeline, QC, PHIGI gap filling, erosivity, `.cli` export | Included | Included (runs Core under the hood) |
| Preflight validator (`check`) & nearest-station lookup (`stations`) | — | Included |
| Automated downloads (IEM ASOS, NASA POWER, Open-Meteo, GHCNd, Daymet, PRISM, NLDAS-2) | — | Included |
| Neighbor-station spatial gap filling (`spatial-fill`) | — | Included |
| Client-ready PDF & Word (`.docx`) QA/QC reports + V&V Reference | — | Included |
| RUSLE2, WEPPcloud, SWAT, HEC-HMS, GIS exports & QGIS / ArcGIS Pro toolboxes | — | Included |
| Point-and-click Windows installer (no Python needed) & QA Workbench GUI | — | Included |

### System Requirements

- **WEPPCLIFF 2.1 Core** runs on **Windows, macOS, or Linux** and requires **Python 3.10 or newer** (Python 3.12 is recommended). Every scientific package it needs is installed automatically inside a private `.venv` folder so nothing on your computer is disturbed.
- **WEPPCLIFF Pro** works on **Windows 10/11 (64-bit)** with a standalone installer that bundles Python for you (no administrator privileges required), as a standard Python package on Windows/macOS/Linux alongside Core, or inside **Docker** for Linux servers and cloud pipelines.

---

## 2. Installing WEPPCLIFF 2.1 Core

### Step 1: Download WEPPCLIFF 2.1

Open a terminal (**PowerShell** on Windows, or **Terminal** on macOS/Linux) and clone the official `v2.1` branch:

```bash
git clone -b v2.1 https://github.com/ryanpmcg/WEPPCLIFF-Python.git WEPPCLIFF
cd WEPPCLIFF
```

Prefer not to use Git? Download the latest source archive from the [WEPPCLIFF 2.1 Releases page](https://github.com/ryanpmcg/WEPPCLIFF-Python/releases), unzip it into a folder like `C:\Tools\WEPPCLIFF`, and open a terminal inside that folder.

### Step 2: Run the One-Click Installer

#### Windows

Double-click `Installer\Install.bat`, or run it from PowerShell inside the `WEPPCLIFF` folder:

```powershell
.\Installer\Install.bat
```

The script checks that you have Python 3.10 or newer (and tells you how to install Python 3.12 via `winget install --id Python.Python.3.12 -e` or [python.org/downloads](https://www.python.org/downloads/) if Python is missing), creates an isolated `.venv` virtual environment, installs all required libraries (`pandas`, `numpy`, `scipy`, `matplotlib`, `pymice-fcs`), installs the `weppcliff` command, and prints your installed version.

#### macOS and Linux

```bash
bash Installer/Install.sh
```

If you have several Python versions installed and want to choose a specific one, pass it via `PYTHON`:

```bash
PYTHON=python3.12 bash Installer/Install.sh
```

### Installing Behind a Corporate Firewall (Offline Bundle)

Many agency and consulting networks block `pip` from downloading packages from GitHub or PyPI. WEPPCLIFF 2.1 solves this with a two-step portable wheelhouse:

1. **On any internet-connected computer** with the same operating system and Python version, build the offline package folder once:
   ```powershell
   # Windows
   powershell -ExecutionPolicy Bypass -File Installer\build_offline_bundle.ps1
   ```
   ```bash
   # macOS / Linux
   sh Installer/build_offline_bundle.sh
   ```
   This fills a `wheelhouse/` directory using exact pinned versions from `requirements.lock`.
2. **Copy `wheelhouse/` into your WEPPCLIFF folder on the offline computer**, then run the installer with `--locked`:
   ```powershell
   # Windows (offline)
   .\Installer\Install.bat --locked
   ```
   ```bash
   # macOS / Linux (offline)
   sh Installer/Install.sh --locked
   ```
   Whenever a `wheelhouse/` directory is present, the installer automatically switches to completely offline installation (`--no-index --find-links wheelhouse`).

### Manual Developer Install (Optional)

If you prefer managing your own virtual environment by hand:

```bash
python3 -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell:
# .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install -e .
```

### Confirming Your Core Installation

Run the version check—you should see `WEPPCLIFF 2.1.0`:

```powershell
# Windows
.\.venv\Scripts\weppcliff.exe --version
```

```bash
# macOS / Linux
.venv/bin/weppcliff --version
```

---

## 3. Installing WEPPCLIFF Pro

### Option A: Standalone Windows Installer (Easiest — No Python Needed)

1. Double-click **`WEPPCLIFF-Pro-2.1.0-Setup-x64.exe`**.
2. Follow the short setup wizard. Because it installs into your user directory (`PrivilegesRequired=lowest`), you do **not** need IT administrator rights.
3. Keep **"Add WEPPCLIFF Pro to user PATH (recommended)"** checked so `weppcliff` and `weppcliff-pro` work in any new PowerShell window.
4. Once finished, your Start Menu contains five user shortcuts:
   - **WEPPCLIFF Pro Desktop Workbench** — launches the interactive desktop GUI (`weppcliff-pro gui`)
   - **WEPPCLIFF Pro Command Prompt** — opens PowerShell with both `weppcliff` and `weppcliff-pro` ready and verifies both versions automatically
   - **WEPPCLIFF Quick Start Guide** — opens this installation and smoke-test PDF
   - **WEPPCLIFF User Guide** — opens the complete Core + Pro User Guide PDF
   - **WEPPCLIFF 2.1 V&V Technical Reference** — opens the 9-page verification and validation PDF

### Option B: Python Install Alongside Core

If you already set up a `.venv` for Core and have access to the WEPPCLIFF Pro package folder, activate your Core environment and install Pro right into it:

```bash
pip install -e /path/to/weppcliff-pro
```

*(Note: Pro requires Core to be installed in the same environment so `weppcliff` and `weppcliff-pro` work together.)*

### Option C: Containerized Docker Image (Linux Servers & Cloud)

From the parent workspace directory containing both `2.1/` and `pro/`, build one self-contained image bundling Core 2.1, Pro 2.1, and all dependencies:

```bash
docker build -f pro/packaging/Dockerfile -t weppcliff-pro:2.1.0 .
```

The container automatically sets `WEPPCLIFF_ACCEPT_LICENSE=1`, runs as a non-root `weppcliff` user, and mounts your data and offline `.lic` license in `/work`:

```bash
docker run --rm -e WEPPCLIFF_PRO_LICENSE=/work/license.lic -v "$(pwd):/work" weppcliff-pro:2.1.0 license-status
```

### Confirming Your Pro Installation & Activating Your Seat

```bash
weppcliff-pro --version
# Expected output: WEPPCLIFF Pro 2.1.0

weppcliff-pro --help
# Lists workflow commands (check, stations, fetch, spatial-fill, report, export, gui)
# and license commands (activate, install-license, license-status, deactivate)
```

Before running Pro commands (there is no public trial), activate your commercial license:

- **Standard workstation (online key):** Run `weppcliff-pro activate WPRO-XXXX-XXXX-XXXX-XXXX` (or open **WEPPCLIFF Pro Desktop Workbench** and click **License...**). This binds a hashed machine ID and caches a signed **30-day offline Ed25519 lease** refreshed silently when online. Use `weppcliff-pro deactivate` to move your seat to another computer.
- **Air-gapped workstation or Docker (offline `.lic`):** Run `weppcliff-pro install-license path\to\license.lic`, set `WEPPCLIFF_PRO_LICENSE` (to the file path or inline JSON), or place the file at `%LOCALAPPDATA%\WEPPCLIFF-Pro\license.lic` (Windows) or `~/.config/weppcliff-pro/license.lic` (Linux/Docker). Zero outbound network traffic is required.

---

## 4. Accepting the License Agreement

The first time you run `weppcliff` in an interactive terminal, it displays a brief license banner and asks you to type `y` to continue. Whenever you run WEPPCLIFF inside a script, batch job, or automated workflow, skip the prompt in either of two ways:

- **Per command:** add **`-la y`** anywhere on your command line.
- **Once per terminal session (or permanently in your environment):**
  ```powershell
  # Windows PowerShell
  $env:WEPPCLIFF_ACCEPT_LICENSE = "1"
  ```
  ```bash
  # macOS / Linux
  export WEPPCLIFF_ACCEPT_LICENSE=1
  ```

---

## 5. Your Five-Minute Smoke Test

Let's run WEPPCLIFF on the real Blue Hill Observatory sample file (`ASOS_BPT_KMQE.csv`) included inside `Input/`. This single command runs quality control (`-qc`), fills any missing days with PHIGI (`-id -pm -st -gf phigi`), calculates storm erosivity (`-ei`), saves full spreadsheet exports (`-ed 1`), writes an imputation audit report (`-ir`), and locks the random seed (`--seed 42`):

```powershell
# Windows (from your WEPPCLIFF folder)
.\.venv\Scripts\weppcliff.exe -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

```bash
# macOS / Linux
.venv/bin/weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y
```

### What You Just Created

After about 15–30 seconds, open your folders and verify three outputs:

1. **`Output/KMQE.cli`** — Your validated, WEPP-ready breakpoint climate file containing station coordinates, monthly climate normals, and every storm's cumulative rainfall curve.
2. **`Export/`** — Clean CSV tables of daily weather, separated storms (with $EI_{30}$ erosivity), and breakpoints, plus a compressed `.npz` archive.
3. **`Export/Imputation-Report.json`** — A readable audit record showing which PHIGI layers ran, how many cells were filled, your input file's SHA-256 fingerprint, and an overall confidence rating (`high`, `medium`, or `low`).

If you have **WEPPCLIFF Pro**, try running a one-second preflight check and opening your finished `.cli` in the visual QA Workbench:

```bash
weppcliff-pro check Input/ASOS_BPT_KMQE.csv
weppcliff-pro gui --cli Output/KMQE.cli
```

---

## Where to Go Next

- Ready to format your own weather spreadsheets and understand everyday options? Continue to the **[User Guide](user-guide.md)**.
- Want step-by-step hands-on walkthroughs for custom files, batch jobs, and Pro consulting projects? Open the **[Tutorial Guide](tutorial-guide.md)**.
- Looking for full equations, pipeline slots, `.cli` validation rules, and the 230-station US benchmark? Dive into the **[Technical Documentation](technical-documentation.md)**.
