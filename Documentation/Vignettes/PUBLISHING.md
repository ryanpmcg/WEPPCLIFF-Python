# Publishing the WEPPCLIFF 2.1 Online Vignettes

The static vignette portal (`Documentation/Vignettes/site/`) is 100% self-contained HTML/CSS/PNG/CSV/PDF with `.nojekyll` and zero server dependencies, so it can be published directly to **GitHub Pages**, the **MODELS Lab website (`modelslab.org`)**, or **both**.

---

## Option A — Publish on GitHub Pages (`https://ryanpmcg.github.io/WEPPCLIFF-Python/`)

Just like `PyMICE` (`https://ryanpmcg.github.io/PyMICE/`), `.github/workflows/docs.yml` automatically rebuilds and deploys the vignette portal whenever changes land on `v2.1` or `main`.

1. **Push your branch to GitHub** (from `C:\Tools\WEPPCLIFF\2.1`):
   ```powershell
   git push origin v2.1
   ```
2. **Enable GitHub Pages once** in the GitHub repository web UI:
   - Open `https://github.com/ryanpmcg/WEPPCLIFF-Python/settings/pages`
   - Under **Build and deployment → Source**, choose **GitHub Actions**.
3. **Trigger or verify the workflow:**
   - Open **Actions → Deploy Online Vignettes (GitHub Pages)** and click **Run workflow** (or it runs automatically on the push).
   - Live URL: **`https://ryanpmcg.github.io/WEPPCLIFF-Python/`**
   - Core Guides:
     - `https://ryanpmcg.github.io/WEPPCLIFF-Python/installer-quick-start.html`
     - `https://ryanpmcg.github.io/WEPPCLIFF-Python/user-guide.html`
     - `https://ryanpmcg.github.io/WEPPCLIFF-Python/technical-documentation.html`
     - `https://ryanpmcg.github.io/WEPPCLIFF-Python/tutorial-guide.html`
   - Direct >= 11 pt PDF downloads:
     - `WEPPCLIFF-2.1-Installer-Quick-Start-Guide.pdf`
     - `WEPPCLIFF-2.1-User-Guide.pdf`
     - `WEPPCLIFF-2.1-Technical-Documentation.pdf`
     - `WEPPCLIFF-2.1-Tutorial-Guide.pdf`
     - `WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf` (complete combined backup)

---

## Option B — Publish on the MODELS Lab Website (`https://modelslab.org`)

Because `modelslab.org` is also hosted on GitHub Pages and renders its Software page (`pages/s-page.html`) from `data/software.json`, you have two clean ways to integrate the vignettes:

### B1. Link `modelslab.org` Software Catalog to GitHub Pages (Zero Duplication — Recommended)
Update the existing `WEPPCLIFF (Python)` entry in `modelslab.org/data/software.json` (mirroring how `PyMICE` links to `ryanpmcg.github.io/PyMICE`), and optionally add a direct documentation entry:

```json
{
  "title": "WEPPCLIFF (Python)",
  "authors": ["McGehee, R. P."],
  "year": 2026,
  "journal": "GitHub",
  "type": "Open source",
  "topics": ["Climate", "WEPP"],
  "projects": ["WEPPCLIFF", "PyMICE"],
  "url": "https://github.com/ryanpmcg/WEPPCLIFF-Python",
  "linkLabel": "GitHub",
  "note": "Python port of WEPPCLIFF v2.1 (QC, PHIGI gap fill, EI30, breakpoint .cli). Vignettes & PDF guide at ryanpmcg.github.io/WEPPCLIFF-Python."
},
{
  "title": "WEPPCLIFF 2.1 User Guide & Vignettes",
  "authors": ["McGehee, R. P."],
  "year": 2026,
  "journal": "MODELS Lab Docs",
  "type": "Documentation",
  "topics": ["Climate", "WEPP"],
  "projects": ["WEPPCLIFF"],
  "url": "https://ryanpmcg.github.io/WEPPCLIFF-Python/",
  "linkLabel": "Online Vignettes",
  "note": "Seven beginner-to-pro interactive vignettes (installation, .cli formatting, PHIGI, EI30, GIS) with print-ready PDF backup."
}
```

### B2. Host the Vignettes Directly Under `https://modelslab.org/weppcliff/`
A pre-packaged drop-in folder and zip archive are staged at:
- `dist/publish/modelslab-weppcliff-vignettes/weppcliff/`
- `dist/publish/modelslab-weppcliff-vignettes.zip`

1. Copy the `weppcliff/` folder into the root of your `modelslab.org` GitHub Pages repository.
2. In `data/software.json`, set `"url": "https://modelslab.org/weppcliff/"` on the documentation card above.
3. Commit and push the `modelslab.org` repository — the site goes live immediately at **`https://modelslab.org/weppcliff/`**.

---

## Rebuilding & Testing Locally Before Any Push

```powershell
# Rebuild figures, HTML portal, and PDF backup
.\.venv\Scripts\python.exe Development\scripts\build_vignettes_docs.py

# Run live HTTP server + link + markup + CLI doc tests
.\.venv\Scripts\python.exe -m pytest -v Development\tests\test_vignettes_docs.py

# Optional: preview interactively in your browser at http://127.0.0.1:8080/
.\.venv\Scripts\python.exe -m http.server 8080 --directory Documentation\Vignettes\site
```
