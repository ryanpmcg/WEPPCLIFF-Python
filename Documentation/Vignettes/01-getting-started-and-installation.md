# Vignette 1: Getting Started & Installation

> **Audience:** Completely new users — no prior experience with WEPPCLIFF or Python packaging required.  
> **Time:** ~5 minutes.

## What Is WEPPCLIFF?

Soil-erosion and watershed models such as **USDA WEPP**, **CLIGEN**, **RUSLE2**, **SWAT**, and **HEC-HMS** require continuous, gap-free, physically consistent daily and sub-daily weather records. Real weather station records almost always have missing hours, sensor glitches, mismatched units, and format quirks.

**WEPPCLIFF** (*WEPP Climate Input File Formatter*) automates the entire pipeline from raw station measurements to model-ready climate files:

1. **Ingests** CSV, TSV, TXT, or existing CLIGEN `.cli` files (Metric or English units).
2. **Quality-checks** observations (`-qc`) for physical limits, spikes, stuck sensors, negative precipitation, and temperature inversions.
3. **Gap-fills** missing periods using either legacy PyMICE FCS (`-pm`) or **PHIGI** (*Physics-Informed Hierarchical Generative Imputation*, `-gf phigi`) so solar radiation, temperatures, wind, and sub-daily rain intensities remain physically realistic.
4. **Separates storms & computes erosivity** (`-ei`, $EI_{30}$ / R-factor) preserving true **breakpoint** precipitation intensities.
5. **Exports** validated WEPP/CLIGEN `.cli` files (checked against Rules 1–7), summary CSV tables, diagnostic plots, and a cryptographic SHA-256 provenance report (`Imputation-Report.json`).

---

## Which Edition Should You Install?

| Option | Best For | Requirements |
| --- | --- | --- |
| **WEPPCLIFF Core (Open Source, AGPL-3.0)** | Academic research, open-source workflows, CLI automation | Python 3.10+ (Windows, macOS, Linux) |
| **WEPPCLIFF Pro Standalone Installer (Commercial)** | Engineering firms, agencies, non-Python desktop users | Windows 10/11 64-bit (**no Python needed**) |
| **Offline Wheelhouse Bundle** | Air-gapped or corporate-firewalled machines | Pre-built `wheelhouse/` folder + Python 3.10+ |

---

## Option A: Installing WEPPCLIFF Core (Windows, macOS, Linux)

### 1. Check Python Version
Open **PowerShell** (Windows) or **Terminal** (macOS/Linux) and verify Python 3.10 or newer is installed:

```bash
python --version
# Expected: Python 3.10.x, 3.11.x, or 3.12.x
```

If Python is not installed, download Python 3.12 from [python.org](https://www.python.org/downloads/) (on Windows, check **"Add python.exe to PATH"** during setup).

### 2. Download or Clone WEPPCLIFF
```bash
git clone -b v2.1 https://github.com/ryanpmcg/WEPPCLIFF-Python.git WEPPCLIFF
cd WEPPCLIFF
```

### 3. Run the One-Click Installer

**Windows (PowerShell or Command Prompt):**
```bat
Installer\Install.bat
```

**macOS / Linux:**
```bash
chmod +x Installer/Install.sh
./Installer/Install.sh
```

The installer creates an isolated `.venv` virtual environment, installs all pinned scientific dependencies (`pandas`, `numpy`, `scipy`, `matplotlib`, `pymice-fcs`), and installs the `weppcliff` command.

### 4. Air-Gapped / Firewall-Restricted Install
If your machine has no internet access, copy the pre-built `wheelhouse/` folder next to the WEPPCLIFF folder and run:

```bat
Installer\Install.bat --locked
```

`Install.bat` / `Install.sh` automatically detects `wheelhouse/` and installs 100% offline.

---

## Option B: Installing WEPPCLIFF Pro (No Python Required)

1. Double-click **`WEPPCLIFF-Pro-2.1.0-Setup-x64.exe`**.
2. Review and accept the Commercial License Agreement.
3. Keep **"Add WEPPCLIFF Pro to user PATH (recommended)"** checked.
4. Click **Install**.

You now have Start Menu shortcuts for:
- **WEPPCLIFF Pro Desktop Workbench** (point-and-click GUI)
- **WEPPCLIFF Pro Command Prompt** (pre-configured terminal with `weppcliff` and `weppcliff-pro`)
- **WEPPCLIFF User Manual** and **V&V Technical Reference PDF**

---

## Verify Your Installation

Activate your virtual environment (if using Core) and verify the CLI responds:

```powershell
# Windows (Core .venv)
.\.venv\Scripts\Activate.ps1

# macOS / Linux (Core .venv)
source .venv/bin/activate
```

```bash
weppcliff --version
# Expected: WEPPCLIFF 2.1.0

weppcliff --help
```

If you installed WEPPCLIFF Pro:
```bash
weppcliff-pro --version
# Expected: WEPPCLIFF Pro 2.1.0
```

---

## Accepting the License Agreement

Interactive runs prompt you to accept the license on first use. For scripted or batch runs, pass `-la y` on the command line or set the environment variable once:

```powershell
# PowerShell (current session)
$env:WEPPCLIFF_ACCEPT_LICENSE = "1"
```

```bash
# macOS / Linux
export WEPPCLIFF_ACCEPT_LICENSE=1
```

---

**Next:** [Vignette 2: Your First WEPP `.cli` File in 5 Minutes →](02-your-first-cli-file.md)
