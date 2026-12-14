"""Build WEPPCLIFF 2.1 online HTML documentation portal, figures, and >=11 pt PDF guides.

Reads the Markdown guides and vignettes in ``Documentation/Vignettes/`` and generates:
1. Publication-quality >=11 pt figures (workflow diagram, breakpoint storm hyetograph,
   PHIGI overview, and 230-station verification charts) in ``Documentation/Vignettes/site/assets/``
   and ``JOSS-PAPER/figures/``.
2. Responsive static HTML portal (>=11 pt everywhere) in ``Documentation/Vignettes/site/``
   ready for local browsing or GitHub Pages deployment.
3. Five >=11 pt print-ready PDFs (four individual Core Guides + unified backup edition)
   mirrored to ``Documentation/``, ``Documentation/Vignettes/site/``,
   ``C:/Tools/WEPPCLIFF/pro/docs/``, and ``C:/Users/Ryan/`` (when present).
"""

from __future__ import annotations

import html
import json
import re
import shutil
import textwrap
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

plt.rcParams.update(
    {
        "font.size": 11.0,
        "axes.titlesize": 13.0,
        "axes.labelsize": 11.5,
        "xtick.labelsize": 11.0,
        "ytick.labelsize": 11.0,
        "legend.fontsize": 11.0,
    }
)

REPO_ROOT = Path(__file__).resolve().parents[2]
VIGNETTES_DIR = REPO_ROOT / "Documentation" / "Vignettes"
SITE_DIR = VIGNETTES_DIR / "site"
ASSETS_DIR = SITE_DIR / "assets"
JOSS_FIG_DIR = REPO_ROOT / "JOSS-PAPER" / "figures"
BENCH_JSONL = REPO_ROOT / "Development" / "reports" / "multistation_200_results.jsonl"

PDF_NAME = "WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf"
PRIMARY_PDF = REPO_ROOT / "Documentation" / PDF_NAME

# (md_filename, short_nav_title, section_badge, nav_group)
PAGES: list[tuple[str, str, str, str]] = [
    ("index.md", "Documentation Hub", "Home", "guides"),
    ("installer-quick-start.md", "Installer & Quick Start", "Core Guide 1", "guides"),
    ("user-guide.md", "User Guide", "Core Guide 2", "guides"),
    ("technical-documentation.md", "Technical Documentation", "Core Guide 3", "guides"),
    ("tutorial-guide.md", "Tutorial Guide", "Core Guide 4", "guides"),
    ("01-getting-started-and-installation.md", "01. Getting Started & Install", "Vignette 01", "vignettes"),
    ("02-your-first-cli-file.md", "02. Your First .cli File", "Vignette 02", "vignettes"),
    ("03-preparing-your-own-weather-data.md", "03. Preparing Weather Data", "Vignette 03", "vignettes"),
    ("04-quality-control-and-gap-filling-phigi.md", "04. QC & PHIGI Gap-Filling", "Vignette 04", "vignettes"),
    ("05-erosivity-exports-and-reproducible-jobs.md", "05. Erosivity, TOML & Batch", "Vignette 05", "vignettes"),
    ("06-commercial-pro-workflows-and-gis.md", "06. Commercial Pro & GIS", "Vignette 06", "vignettes"),
    ("07-troubleshooting-and-faq.md", "07. Troubleshooting & FAQ", "Vignette 07", "vignettes"),
]

# Individual Core Guide PDF exports: (md_filename, pdf_filename, cover_title, cover_subtitle, badge)
INDIVIDUAL_GUIDES: list[tuple[str, str, str, str, str]] = [
    (
        "installer-quick-start.md",
        "WEPPCLIFF-2.1-Installer-Quick-Start-Guide.pdf",
        "Installer & Quick Start Guide",
        "WEPPCLIFF 2.1 Core and WEPPCLIFF Pro Installation, First Run, and Verification",
        "Installer & Quick Start",
    ),
    (
        "user-guide.md",
        "WEPPCLIFF-2.1-User-Guide.pdf",
        "User Guide",
        "Plain-Language Field Reference for WEPPCLIFF 2.1 Core and WEPPCLIFF Pro Workflows",
        "User Guide",
    ),
    (
        "technical-documentation.md",
        "WEPPCLIFF-2.1-Technical-Documentation.pdf",
        "Technical Documentation",
        "Software Architecture, PHIGI Mathematics, Validation Rules, and 230-Station V&V",
        "Technical Reference",
    ),
    (
        "tutorial-guide.md",
        "WEPPCLIFF-2.1-Tutorial-Guide.pdf",
        "Tutorial Guide",
        "Hands-On Worked Walkthroughs for WEPPCLIFF 2.1 Core and WEPPCLIFF Pro",
        "Tutorial Guide",
    ),
]

# Figure insertions for HTML & PDF:
# md_filename -> list of (image_file, caption, h2_anchor_substring_or_None_for_h1)
PAGE_FIGURES: dict[str, list[tuple[str, str, str | None]]] = {
    "user-guide.md": [
        (
            "workflow_pipeline.png",
            "Figure 1. End-to-end WEPPCLIFF 2.1 Core and Pro data pipeline from raw weather records to WEPP .cli, erosivity, QA reports, and GIS exports.",
            None,
        ),
        (
            "storm_hyetograph.png",
            "Figure 2. Anatomy of a WEPP breakpoint storm: cumulative rainfall depth, interval intensity, and peak 30-minute window (I30) driving EI30 erosivity.",
            "Erosion Indices",
        ),
    ],
    "technical-documentation.md": [
        (
            "phigi_climatology.png",
            "Figure 1. Station monthly climatology envelope (left) and the 7-layer Physics-Informed Hierarchical Gap Imputation (PHIGI) architecture (right).",
            "PHIGI",
        ),
        (
            "fig_multistation_weather_runtime.png",
            "Figure 2. Paired 230-station US ASOS validation comparing legacy PyMICE vs. PHIGI across Koppen A, B, C, and D climates for solar radiation, temperature RMSE, and runtime.",
            "230 US ASOS",
        ),
        (
            "fig_multistation_precip_i30.png",
            "Figure 3. Paired 230-station precipitation mass conservation (mass ratio) and peak 30-minute storm intensity (mean I30 and P90 I30) relative bias for PyMICE vs. PHIGI.",
            "230 US ASOS",
        ),
    ],
    "01-getting-started-and-installation.md": [
        (
            "workflow_pipeline.png",
            "Figure 1. End-to-end WEPPCLIFF 2.1 Core and Pro data pipeline from raw weather records to WEPP .cli, erosivity, QA reports, and GIS exports.",
            None,
        ),
    ],
    "02-your-first-cli-file.md": [
        (
            "storm_hyetograph.png",
            "Figure 2. Anatomy of a WEPP breakpoint storm: cumulative rainfall depth, interval intensity, and peak 30-minute window (I30) driving EI30 erosivity.",
            None,
        ),
    ],
    "04-quality-control-and-gap-filling-phigi.md": [
        (
            "phigi_climatology.png",
            "Figure 3. Station monthly climatology envelope (left) and the 7-layer Physics-Informed Hierarchical Gap Imputation (PHIGI) architecture (right).",
            None,
        ),
    ],
}

# Palette (navy / slate / teal hydrological engineering theme)
NAVY = "#0F2A43"
SLATE = "#334E68"
TEAL = "#0E7C7B"
ACCENT = "#1E6F9F"
AMBER = "#D97706"
LIGHT_BG = "#F4F7FA"
CODE_BG = "#EEF3F8"
TIP_BG = "#E8F4F8"
BORDER = "#CBD5E1"
TEXT = "#1E293B"
MUTED = "#475569"


@dataclass
class Block:
    kind: str  # h1, h2, h3, p, code, ul, ol, quote, table, hr, math
    text: str = ""
    items: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    lang: str = ""


# ---------------------------------------------------------------------------
# 1. Visual Figures (Matplotlib -> crisp >=11 pt PNGs for HTML, PDF & JOSS)
# ---------------------------------------------------------------------------


def _draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    face: str,
    edge: str = NAVY,
    title_color: str = "white",
) -> None:
    patch = mpatches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.010,rounding_size=0.018",
        facecolor=face,
        edgecolor=edge,
        linewidth=1.5,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2,
        y + h * 0.72,
        title,
        ha="center",
        va="center",
        fontsize=12.0,
        fontweight="bold",
        color=title_color,
    )
    ax.text(
        x + w / 2,
        y + h * 0.30,
        subtitle,
        ha="center",
        va="center",
        fontsize=11.0,
        color=title_color if title_color == "white" else SLATE,
        linespacing=1.25,
    )


def generate_workflow_figure(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(14.5, 5.4), dpi=200)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    ax.text(
        0.5,
        0.93,
        "WEPPCLIFF 2.1 Architecture: Raw Weather Data to Validated Erosion Inputs",
        ha="center",
        va="center",
        fontsize=15.0,
        fontweight="bold",
        color=NAVY,
    )

    stages = [
        (0.015, 0.42, 0.172, 0.42, "1. Input Data", "CSV / .cli / Fetch\nASOS, NCEI, POWER,\nOpen-Meteo", "#1B4965", "white"),
        (0.215, 0.42, 0.172, 0.42, "2. QC & Check", "Bounds, spikes,\nduplicates, schema\n(-qc, pro check)", "#2A6F97", "white"),
        (0.415, 0.42, 0.172, 0.42, "3. Gap-Filling", "PHIGI (L0-L6) or\nPyMICE / Donor\n(--seed exact)", TEAL, "white"),
        (0.615, 0.42, 0.172, 0.42, "4. WEPP & EI30", "Breakpoint .cli,\nR-factor (-ei),\nmonthly CSVs", "#0F2A43", "white"),
        (0.815, 0.42, 0.172, 0.42, "5. Reports & GIS", "QA PDF & DOCX,\nRUSLE2, SWAT,\nGPKG & GeoTIFF", "#2B59C3", "white"),
    ]
    for x, y, w, h, title, sub, face, tc in stages:
        _draw_box(ax, x, y, w, h, title, sub, face, edge=NAVY, title_color=tc)

    for x0 in (0.193, 0.393, 0.593, 0.793):
        ax.annotate(
            "",
            xy=(x0 + 0.018, 0.63),
            xytext=(x0 - 0.002, 0.63),
            arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 2.2},
        )

    _draw_box(
        ax,
        0.015,
        0.05,
        0.972,
        0.28,
        "Reproducibility, Provenance & Automation Layer",
        "job.toml declarative configs  |  SHA-256 provenance.json & Imputation-Report.json\nMulti-core -mp batch mode  |  Desktop GUI Workbench & QGIS / ArcGIS Pro Toolboxes",
        LIGHT_BG,
        edge=ACCENT,
        title_color=NAVY,
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)


def generate_hyetograph_figure(out_path: Path) -> None:
    times_h = np.array([14.00, 14.25, 14.50, 14.75, 15.00, 15.25, 15.50, 16.00, 16.50, 17.00])
    cum_mm = np.array([0.0, 1.8, 5.4, 16.2, 26.8, 31.0, 33.4, 35.1, 36.0, 36.2])
    dt = np.diff(times_h)
    intensity = np.diff(cum_mm) / dt

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(14.5, 5.6),
        dpi=200,
        gridspec_kw={"width_ratios": [1.15, 1.05]},
    )
    fig.patch.set_facecolor("white")

    ax1_r = ax1.twinx()
    ax1_r.bar(
        times_h[:-1] + dt / 2,
        intensity,
        width=dt * 0.86,
        color="#A9D6E5",
        edgecolor="#468FAF",
        alpha=0.78,
        label="Interval intensity (mm/hr)",
    )
    ax1.plot(times_h, cum_mm, color=NAVY, marker="o", linewidth=2.4, markersize=6, label="Cumulative depth (mm)")
    ax1.axvspan(14.50, 15.00, color="#FDE68A", alpha=0.45, zorder=0, label="Peak 30-min window (I30)")

    ax1.set_title("WEPP Breakpoint Storm Hyetograph", fontsize=13.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xlabel("Time of Day (decimal hours)", fontsize=11.5, color=TEXT)
    ax1.set_ylabel("Cumulative Rainfall (mm)", fontsize=11.5, color=NAVY)
    ax1_r.set_ylabel("Rainfall Intensity (mm/hr)", fontsize=11.5, color="#2A6F97")
    ax1.set_ylim(0, 48)
    ax1_r.set_ylim(0, 62)
    ax1.set_zorder(ax1_r.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.tick_params(labelsize=11.0)
    ax1_r.tick_params(labelsize=11.0)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_r.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=11.0, frameon=True, facecolor="white")

    ax2.axis("off")
    ax2.set_title("Corresponding WEPP .cli Records", fontsize=13.5, fontweight="bold", color=NAVY, pad=10)
    cli_text = (
        "Day Mon Year nbrk Tmax Tmin Rad Wvl Wdir Tdew\n"
        " 14   7 2018   10 29.4 18.6 412 3.8  215 17.2\n"
        "---------------------------------------------\n"
        "Time(h) CumDepth(mm)  Notes\n"
        " 14.00      0.0       Storm start\n"
        " 14.25      1.8       Initial rain\n"
        " 14.50      5.4       <- I30 window start\n"
        " 14.75     16.2       Peak (43.2 mm/h)\n"
        " 15.00     26.8       <- I30 = 42.8 mm/h\n"
        " 15.25     31.0       Recession limb\n"
        " 17.00     36.2       Total storm depth\n"
        "---------------------------------------------\n"
        "Storm Energy (E):  8.42 MJ/ha\n"
        "Peak 30-min (I30): 42.8 mm/hr\n"
        "Erosivity (EI30):  360.4 MJ*mm/(ha*hr)"
    )
    ax2.text(
        0.01,
        0.96,
        cli_text,
        va="top",
        ha="left",
        family="monospace",
        fontsize=11.0,
        color=NAVY,
        linespacing=1.32,
        bbox={"boxstyle": "round,pad=0.6", "facecolor": CODE_BG, "edgecolor": BORDER, "linewidth": 1.2},
    )

    fig.tight_layout(pad=0.8)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)


def generate_phigi_figure(out_path: Path) -> None:
    months = np.arange(1, 13)
    month_lbls = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
    tmax = np.array([2.5, 4.1, 8.8, 14.9, 20.6, 25.4, 28.2, 27.1, 22.8, 16.4, 10.2, 4.8])
    tmin = np.array([-6.2, -5.0, -0.9, 4.2, 9.6, 14.5, 17.5, 16.6, 12.1, 6.2, 1.3, -3.5])
    prcp = np.array([98, 92, 114, 108, 102, 96, 89, 94, 101, 112, 115, 106])

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(15.2, 6.8),
        dpi=200,
        gridspec_kw={"width_ratios": [0.95, 1.45]},
    )
    fig.patch.set_facecolor("white")

    ax1_r = ax1.twinx()
    ax1_r.bar(months, prcp, width=0.58, color="#BCE0F0", edgecolor="#5FA8D3", alpha=0.8, label="Mean Precip (mm)")
    ax1.fill_between(months, tmin, tmax, color="#FCA5A5", alpha=0.25)
    ax1.plot(months, tmax, color="#B91C1C", marker="o", ms=5, lw=2.0, label="Mean Tmax (C)")
    ax1.plot(months, tmin, color="#1D4ED8", marker="s", ms=5, lw=2.0, label="Mean Tmin (C)")
    ax1.set_xticks(months)
    ax1.set_xticklabels(month_lbls, fontsize=11.0)
    ax1.set_xlabel("Calendar Month", fontsize=11.5, color=TEXT)
    ax1.set_ylabel("Temperature (C)", fontsize=11.5, color=TEXT)
    ax1_r.set_ylabel("Monthly Precip (mm)", fontsize=11.5, color="#2A6F97")
    ax1_r.set_ylim(0, 195)
    ax1.set_ylim(-10, 34)
    ax1.set_zorder(ax1_r.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.set_title("Station Climatology Envelope (KMQE)", fontsize=13.5, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(True, linestyle="--", alpha=0.3)
    ax1.tick_params(labelsize=11.0)
    ax1_r.tick_params(labelsize=11.0)
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax1_r.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="upper left", fontsize=11.0, frameon=True, facecolor="white")

    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1)
    ax2.axis("off")
    ax2.set_title("PHIGI 7-Layer Physics-Informed Hierarchy", fontsize=13.5, fontweight="bold", color=NAVY, pad=10)

    layers = [
        ("L0", "Astronomy & Calendar Skeleton", "Clear-sky solar ceiling R_cs(lat, doy) & physical bounds", "#0F2A43"),
        ("L1", "Regional Climate Priors", "Koppen-Geiger zone (-kg) & seasonal fallback priors", "#1B4965"),
        ("L2", "Seasonal Weather-Type Regimes", "Seeded seasonal Gaussian mixture clustering", "#2A6F97"),
        ("L3", "Directed Daily Weather Fill", "Transmittance tau + AR(1) blend; Tmin <= Tdew <= Tmax", TEAL),
        ("L4", "Precipitation Hurdle & Donors", "DOY +/-45 quantile donors, soft EB scale, dry-day guard", "#2B7A78"),
        ("L5", "Sub-Daily Storm Disaggregation", "Direct L4 donor storm linkage & end-stamped overlap", "#3B82F6"),
        ("L6", "Audit & Conservation Export", "CLI Rules 1-7 + Imputation-Report.json SHA-256 trail", "#475569"),
    ]
    row_h = 0.120
    gap = 0.017
    for idx, (code, name, desc, color) in enumerate(layers):
        y = 0.96 - (idx + 1) * row_h - idx * gap
        badge = mpatches.FancyBboxPatch(
            (0.01, y),
            0.088,
            row_h,
            boxstyle="round,pad=0.004,rounding_size=0.012",
            facecolor=color,
            edgecolor="none",
        )
        ax2.add_patch(badge)
        ax2.text(0.054, y + row_h / 2, code, ha="center", va="center", color="white", fontweight="bold", fontsize=11.5)

        card = mpatches.FancyBboxPatch(
            (0.108, y),
            0.885,
            row_h,
            boxstyle="round,pad=0.004,rounding_size=0.012",
            facecolor=LIGHT_BG,
            edgecolor=BORDER,
            linewidth=0.9,
        )
        ax2.add_patch(card)
        ax2.text(0.125, y + row_h * 0.69, name, ha="left", va="center", color=NAVY, fontweight="bold", fontsize=11.5)
        ax2.text(0.125, y + row_h * 0.27, desc, ha="left", va="center", color=SLATE, fontsize=11.0)

    fig.tight_layout(pad=0.8)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)


def _load_multistation_records() -> list[dict[str, object]]:
    if not BENCH_JSONL.exists():
        return []
    records: list[dict[str, object]] = []
    for line in BENCH_JSONL.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        if rec.get("status") == "ok":
            records.append(rec)
    return records


def _extract_paired_metric(
    records: list[dict[str, object]],
    scenario: str,
    metric: str,
    koppen: str | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    mice_vals: list[float] = []
    phigi_vals: list[float] = []
    for rec in records:
        if koppen is not None and rec.get("koppen_group") != koppen:
            continue
        scen = rec.get("scenarios", {}).get(scenario, {})  # type: ignore[union-attr]
        m_val = scen.get("mice", {}).get(metric)
        p_val = scen.get("phigi", {}).get(metric)
        if m_val is None or p_val is None:
            continue
        mf, pf = float(m_val), float(p_val)
        if np.isfinite(mf) and np.isfinite(pf):
            mice_vals.append(mf)
            phigi_vals.append(pf)
    return np.array(mice_vals, dtype=float), np.array(phigi_vals, dtype=float)


def generate_multistation_figures(assets_dir: Path, joss_fig_dir: Path) -> None:
    """Generate the two >=11 pt 230-station figures (with graceful CI fallback)."""
    f_weather = "fig_multistation_weather_runtime.png"
    f_precip = "fig_multistation_precip_i30.png"
    records = _load_multistation_records()
    joss_fig_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    if not records:
        # CI fallback: mirror pre-generated JOSS figures into site assets
        for fname in (f_weather, f_precip):
            src = joss_fig_dir / fname
            if src.exists():
                shutil.copy2(src, assets_dir / fname)
        return

    # ---- Figure A: Weather RMSE (SO_RAD & Tmin/Tmax) + Runtime across Koppen groups ----
    groups = ["A", "B", "C", "D"]
    group_labels = [
        f"A\n(n={sum(1 for r in records if r.get('koppen_group') == 'A')})",
        f"B\n(n={sum(1 for r in records if r.get('koppen_group') == 'B')})",
        f"C\n(n={sum(1 for r in records if r.get('koppen_group') == 'C')})",
        f"D\n(n={sum(1 for r in records if r.get('koppen_group') == 'D')})",
    ]
    x = np.arange(len(groups))
    w = 0.34

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.8), dpi=220)
    fig.patch.set_facecolor("white")

    m_rad = [float(np.median(_extract_paired_metric(records, "holdout_random", "rmse_sorad", g)[0])) for g in groups]
    p_rad = [float(np.median(_extract_paired_metric(records, "holdout_random", "rmse_sorad", g)[1])) for g in groups]
    b1 = ax1.bar(x - w / 2, m_rad, width=w, color="#94A3B8", edgecolor=NAVY, lw=1.0, label="Legacy PyMICE")
    b2 = ax1.bar(x + w / 2, p_rad, width=w, color=TEAL, edgecolor=NAVY, lw=1.0, label="PHIGI (v2.1)")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                h + 4.5,
                f"{h:.0f}",
                ha="center",
                va="bottom",
                fontsize=11.0,
                fontweight="bold",
                color=NAVY,
            )
    ax1.set_xticks(x)
    ax1.set_xticklabels(group_labels, fontsize=11.0)
    ax1.set_ylabel("Median SO_RAD RMSE (Ly/day)", fontsize=11.5, color=TEXT)
    ax1.set_xlabel("Koppen Climate Group (Random 15% Holdout)", fontsize=11.5, color=TEXT)
    ax1.set_title("A. Solar Radiation RMSE by Climate Zone", fontsize=13.0, fontweight="bold", color=NAVY, pad=10)
    ax1.set_ylim(0, max(m_rad) * 1.28)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.tick_params(labelsize=11.0)
    ax1.legend(loc="upper left", fontsize=11.0, frameon=True, facecolor="white")

    # Panel B: Median Runtime & PHIGI Win Rate across key continuous metrics
    metrics_spec = [
        ("SO_RAD\nRMSE", "rmse_sorad", "holdout_random"),
        ("Tmin\nRMSE", "rmse_min", "holdout_random"),
        ("Tmax\nRMSE", "rmse_max", "holdout_random"),
        ("Dewpt\nRMSE", "rmse_dp", "holdout_random"),
        ("Wind\nRMSE", "rmse_wvel", "holdout_random"),
        ("Runtime\n(s/stn)", "elapsed_s", "holdout_random"),
    ]
    win_pcts: list[float] = []
    red_pcts: list[float] = []
    for _lbl, key, scen in metrics_spec:
        mv, pv = _extract_paired_metric(records, scen, key)
        win_pcts.append(100.0 * float(np.mean(pv < mv)))
        red_pcts.append(100.0 * (1.0 - float(np.median(pv)) / float(np.median(mv))))

    xm = np.arange(len(metrics_spec))
    bars_win = ax2.bar(xm, win_pcts, width=0.58, color=ACCENT, edgecolor=NAVY, lw=1.0, label="PHIGI paired win rate (%)")
    ax2.axhline(50.0, color=AMBER, linestyle="--", linewidth=1.6, label="Parity (50%)")
    for bar, wp, rp in zip(bars_win, win_pcts, red_pcts, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            wp + 2.0,
            f"{wp:.0f}%\n(-{rp:.0f}%)",
            ha="center",
            va="bottom",
            fontsize=11.0,
            fontweight="bold",
            color=NAVY,
        )
    ax2.set_xticks(xm)
    ax2.set_xticklabels([m[0] for m in metrics_spec], fontsize=11.0)
    ax2.set_ylabel("PHIGI Paired Win Rate (% of 230 Stations)", fontsize=11.5, color=TEXT)
    ax2.set_xlabel("Metric (Annotated with Median Reduction)", fontsize=11.5, color=TEXT)
    ax2.set_title("B. PHIGI Win Rate & Median Error/Time Reduction", fontsize=13.0, fontweight="bold", color=NAVY, pad=10)
    ax2.set_ylim(0, 122)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.tick_params(labelsize=11.0)
    ax2.legend(loc="lower right", fontsize=11.0, frameon=True, facecolor="white")

    fig.suptitle(
        "WEPPCLIFF 2.1 Paired Benchmark Across 230 US ASOS Stations (Random 15% Holdout)",
        fontsize=14.0,
        fontweight="bold",
        color=NAVY,
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94], pad=0.9)
    fig.savefig(joss_fig_dir / f_weather, dpi=220, facecolor="white")
    shutil.copy2(joss_fig_dir / f_weather, assets_dir / f_weather)
    plt.close(fig)

    # ---- Figure B: Precipitation Mass Conservation & I30 Relative Bias ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.8), dpi=220)
    fig.patch.set_facecolor("white")

    mr_hr_m, mr_hr_p = _extract_paired_metric(records, "holdout_random", "mass_ratio")
    mr_sg_m, mr_sg_p = _extract_paired_metric(records, "seasonal_gap", "mass_ratio")
    box_data = [
        np.clip(mr_hr_m, 0.0, 2.2),
        np.clip(mr_hr_p, 0.0, 2.2),
        np.clip(mr_sg_m, 0.0, 2.2),
        np.clip(mr_sg_p, 0.0, 2.2),
    ]
    raw_meds = [
        float(np.median(mr_hr_m)),
        float(np.median(mr_hr_p)),
        float(np.median(mr_sg_m)),
        float(np.median(mr_sg_p)),
    ]
    bp = ax1.boxplot(
        box_data,
        positions=[1.0, 1.8, 3.0, 3.8],
        widths=0.55,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": NAVY, "linewidth": 2.2},
        whiskerprops={"color": SLATE, "linewidth": 1.3},
        capprops={"color": SLATE, "linewidth": 1.3},
    )
    colors = ["#CBD5E1", "#5EEAD4", "#CBD5E1", "#5EEAD4"]
    for patch, col in zip(bp["boxes"], colors, strict=True):
        patch.set_facecolor(col)
        patch.set_edgecolor(NAVY)
        patch.set_linewidth(1.2)
    ax1.axhline(1.0, color=AMBER, linestyle="--", linewidth=1.8, label="Exact conservation (1.00)")
    for pos, med in zip([1.0, 1.8, 3.0, 3.8], raw_meds, strict=True):
        ax1.text(
            pos,
            2.42,
            f"med\n{med:.3f}",
            ha="center",
            va="top",
            fontsize=11.0,
            fontweight="bold",
            color=NAVY,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.9, "pad": 1.5},
        )
    ax1.set_xticks([1.0, 1.8, 3.0, 3.8])
    ax1.set_xticklabels(["PyMICE\nRandom", "PHIGI\nRandom", "PyMICE\nSeasonal", "PHIGI\nSeasonal"], fontsize=11.0)
    ax1.set_ylabel("Imputed / Observed Mass Ratio", fontsize=11.5, color=TEXT)
    ax1.set_xlabel("Engine and Gap Scenario (N = 230 Stations)", fontsize=11.5, color=TEXT)
    ax1.set_title("A. Precipitation Mass Conservation (IQR Boxplots)", fontsize=13.0, fontweight="bold", color=NAVY, pad=10)
    ax1.set_ylim(0.0, 2.52)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.tick_params(labelsize=11.0)
    ax1.legend(loc="lower right", fontsize=11.0, frameon=True, facecolor="white")

    # Panel B: Median relative bias (%) for Mean I30 and P90 I30
    bias_specs = [
        ("Mean I30\n(Random)", "holdout_random", "i30_rel_bias"),
        ("P90 I30\n(Random)", "holdout_random", "p90_i30_rel_bias"),
        ("Mean I30\n(Seasonal)", "seasonal_gap", "i30_rel_bias"),
        ("P90 I30\n(Seasonal)", "seasonal_gap", "p90_i30_rel_bias"),
    ]
    m_bias: list[float] = []
    p_bias: list[float] = []
    for _lbl, scen, key in bias_specs:
        mv, pv = _extract_paired_metric(records, scen, key)
        m_bias.append(100.0 * float(np.median(mv)))
        p_bias.append(100.0 * float(np.median(pv)))

    xb = np.arange(len(bias_specs))
    bw = 0.34
    bm = ax2.bar(xb - bw / 2, m_bias, width=bw, color="#94A3B8", edgecolor=NAVY, lw=1.0, label="Legacy PyMICE")
    bp_bar = ax2.bar(xb + bw / 2, p_bias, width=bw, color=TEAL, edgecolor=NAVY, lw=1.0, label="PHIGI (v2.1)")
    ax2.axhline(0.0, color=NAVY, linewidth=1.4)
    for bars in (bm, bp_bar):
        for bar in bars:
            val = bar.get_height()
            offset = -3.8 if val < 0 else 2.2
            va = "top" if val < 0 else "bottom"
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                val + offset,
                f"{val:+.1f}%",
                ha="center",
                va=va,
                fontsize=11.0,
                fontweight="bold",
                color=NAVY,
            )
    ax2.set_xticks(xb)
    ax2.set_xticklabels([b[0] for b in bias_specs], fontsize=11.0)
    ax2.set_ylabel("Median Relative Bias (%)", fontsize=11.5, color=TEXT)
    ax2.set_xlabel("Peak 30-Minute Intensity Metric and Scenario", fontsize=11.5, color=TEXT)
    ax2.set_title("B. Peak Storm Intensity (I30) Bias (Closer to 0% is Better)", fontsize=13.0, fontweight="bold", color=NAVY, pad=10)
    ax2.set_ylim(-48, 28)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.tick_params(labelsize=11.0)
    ax2.legend(loc="upper right", fontsize=11.0, frameon=True, facecolor="white")

    fig.suptitle(
        "Precipitation Mass Conservation & Erosivity-Critical I30 Fidelity (230 US ASOS Stations)",
        fontsize=14.0,
        fontweight="bold",
        color=NAVY,
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94], pad=0.9)
    fig.savefig(joss_fig_dir / f_precip, dpi=220, facecolor="white")
    shutil.copy2(joss_fig_dir / f_precip, assets_dir / f_precip)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 2. Markdown Parser (shared by HTML builder and PDF typesetter)
# ---------------------------------------------------------------------------


def parse_markdown(text: str) -> list[Block]:
    lines = text.replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if re.fullmatch(r"[-*_]{3,}", stripped):
            blocks.append(Block(kind="hr"))
            i += 1
            continue

        # Display math block $$...$$
        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                blocks.append(Block(kind="math", text=stripped[2:-2].strip()))
                i += 1
                continue
            m_lines: list[str] = []
            rest = stripped[2:].strip()
            if rest:
                m_lines.append(rest)
            i += 1
            while i < n and not lines[i].strip().endswith("$$"):
                m_lines.append(lines[i].strip())
                i += 1
            if i < n:
                tail = lines[i].strip()[:-2].strip()
                if tail:
                    m_lines.append(tail)
                i += 1
            blocks.append(Block(kind="math", text=" ".join(m_lines)))
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            blocks.append(Block(kind="code", text="\n".join(code_lines), lang=lang))
            continue

        # Headings
        m_head = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if m_head:
            level = len(m_head.group(1))
            blocks.append(Block(kind=f"h{level}", text=m_head.group(2).strip()))
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            blocks.append(Block(kind="quote", text=" ".join(q_lines)))
            continue

        # Markdown pipe table
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            rows: list[list[str]] = []
            header = [c.strip() for c in stripped.strip("|").split("|")]
            rows.append(header)
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(row)
                i += 1
            blocks.append(Block(kind="table", rows=rows))
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()
                i += 1
                while i < n and lines[i].startswith("  ") and not re.match(r"^\s*[-*]\s+", lines[i]):
                    item_text += " " + lines[i].strip()
                    i += 1
                items.append(item_text)
            blocks.append(Block(kind="ul", items=items))
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()
                i += 1
                while i < n and lines[i].startswith("  ") and not re.match(r"^\s*\d+\.\s+", lines[i]):
                    item_text += " " + lines[i].strip()
                    i += 1
                items.append(item_text)
            blocks.append(Block(kind="ol", items=items))
            continue

        # Paragraph
        p_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", "```", ">", "|", "$$"))
                or re.fullmatch(r"[-*_]{3,}", nxt)
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            p_lines.append(nxt)
            i += 1
        blocks.append(Block(kind="p", text=" ".join(p_lines)))

    return blocks


# ---------------------------------------------------------------------------
# 3. Inline Formatting Helpers (HTML and Plain-Text for PDF)
# ---------------------------------------------------------------------------


GITHUB_BLOB = "https://github.com/ryanpmcg/WEPPCLIFF-Python/blob/v2.1"


def _rewrite_html_href(href: str) -> str:
    if href.endswith(".md") and not href.startswith(("http://", "https://", "../", "../../")):
        return href[:-3] + ".html"
    if href == f"../{PDF_NAME}":
        return PDF_NAME
    if href == "site/index.html":
        return "index.html"
    if href in ("../Manual.md", "../LICENSING_GUIDE.md"):
        return f"{GITHUB_BLOB}/Documentation/{Path(href).name}"
    if href.startswith("../../Input/Templates/"):
        return "templates/" + Path(href).name
    if href.startswith("../../"):
        return f"{GITHUB_BLOB}/{href[6:]}"
    return href


def _replace_frac(expr: str) -> str:
    """Convert nested or flat \\frac{A}{B} expressions into (A)/(B)."""
    while r"\frac{" in expr:
        idx = expr.find(r"\frac{")
        # Parse first brace group
        p = idx + 6
        depth = 1
        while p < len(expr) and depth > 0:
            if expr[p] == "{":
                depth += 1
            elif expr[p] == "}":
                depth -= 1
            p += 1
        num = expr[idx + 6 : p - 1]
        if p < len(expr) and expr[p] == "{":
            q = p + 1
            depth = 1
            while q < len(expr) and depth > 0:
                if expr[q] == "{":
                    depth += 1
                elif expr[q] == "}":
                    depth -= 1
                q += 1
            den = expr[p + 1 : q - 1]
            expr = expr[:idx] + f"({num}) / ({den})" + expr[q:]
        else:
            break
    return expr


def _clean_latex_math(expr: str, for_html: bool) -> str:
    s = _replace_frac(expr)
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\hat\{([^}]*)\}", r"\1_hat", s)
    s = re.sub(r"\\tilde\{([^}]*)\}", r"\1_tilde", s)
    replacements = [
        (r"\_", "_"),
        (r"\left", ""),
        (r"\right", ""),
        (r"\times", "×" if for_html else "x"),
        (r"\cdot", "·" if for_html else "*"),
        (r"\pm", "±" if for_html else "+/-"),
        (r"\le", "≤" if for_html else "<="),
        (r"\ge", "≥" if for_html else ">="),
        (r"\to", "→" if for_html else "->"),
        (r"\in", "∈" if for_html else "in"),
        (r"\sim", "~"),
        (r"\dots", "..."),
        (r"\sum", "Σ" if for_html else "sum"),
        (r"\alpha", "α" if for_html else "alpha"),
        (r"\delta", "δ" if for_html else "delta"),
        (r"\epsilon", "ε" if for_html else "eps"),
        (r"\omega", "ω" if for_html else "omega"),
        (r"\phi", "φ" if for_html else "phi"),
        (r"\pi", "π" if for_html else "pi"),
        (r"\rho", "ρ" if for_html else "rho"),
        (r"\tau", "τ" if for_html else "tau"),
        (r"\lceil", "⌈" if for_html else "ceil("),
        (r"\rceil", "⌉" if for_html else ")"),
        (r"\arccos", "arccos"),
        (r"\cos", "cos"),
        (r"\sin", "sin"),
        (r"\tan", "tan"),
        (r"\log", "log"),
        (r"\min", "min"),
        (r"\max", "max"),
    ]
    for src, dst in replacements:
        s = s.replace(src, dst)
    if for_html:
        s = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", s)
        s = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", s)
        s = re.sub(r"_([0-9a-zA-Z]+)", r"<sub>\1</sub>", s)
        s = re.sub(r"\^([0-9a-zA-Z]+)", r"<sup>\1</sup>", s)
        s = s.replace("{", "").replace("}", "")
        return f"<em>{s}</em>"
    s = re.sub(r"_\{([^}]+)\}", r"_\1", s)
    s = re.sub(r"\^\{([^}]+)\}", r"^\1", s)
    return s.replace("{", "").replace("}", "")


def md_inline_to_html(text: str) -> str:
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        code_tokens.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"@@CODE{len(code_tokens) - 1}@@"

    s = re.sub(r"`([^`]+)`", _stash_code, text)
    s = html.escape(s)

    # Display or inline math
    s = re.sub(r"\$\$([^$]+)\$\$", lambda m: _clean_latex_math(m.group(1), for_html=True), s)
    s = re.sub(r"\$([^$]+)\$", lambda m: _clean_latex_math(m.group(1), for_html=True), s)

    def _link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = _rewrite_html_href(match.group(2))
        return f'<a href="{href}">{label}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link, s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)

    for idx, token in enumerate(code_tokens):
        s = s.replace(f"@@CODE{idx}@@", token)
    return s


def md_inline_to_plain(text: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\$\$([^$]+)\$\$", lambda m: _clean_latex_math(m.group(1), for_html=False), s)
    s = re.sub(r"\$([^$]+)\$", lambda m: _clean_latex_math(m.group(1), for_html=False), s)
    repl = {
        "\u2192": "->",
        "\u2190": "<-",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u2014": " -- ",
        "\u2013": "-",
        "\u00d7": "x",
        "\u00b1": "+/-",
        "\u00b2": "^2",
        "\u00b0": " deg",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    return s


def _is_md_nav_footer(block: Block) -> bool:
    if block.kind != "p":
        return False
    plain = md_inline_to_plain(block.text).strip()
    return plain.startswith(("Previous:", "Next:"))


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9\s-]", "", md_inline_to_plain(text)).strip().lower()
    return re.sub(r"[\s-]+", "-", clean)


# ---------------------------------------------------------------------------
# 4. Static Online HTML Site Generator (STRICT >= 11 pt CSS EVERYWHERE)
# ---------------------------------------------------------------------------

SITE_CSS = """\
:root {
  --navy: #0f2a43;
  --slate: #334e68;
  --teal: #0e7c7b;
  --accent: #1e6f9f;
  --bg: #f8fafc;
  --card: #ffffff;
  --border: #dce4ec;
  --code-bg: #0f172a;
  --code-fg: #e2e8f0;
  --text: #1e293b;
  --muted: #475569;
}
* { box-sizing: border-box; }
html { font-size: 16px; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 1rem;
  color: var(--text);
  background: var(--bg);
  line-height: 1.68;
}
.layout { display: flex; min-height: 100vh; }
.sidebar {
  width: 300px;
  flex-shrink: 0;
  background: var(--navy);
  color: #e2e8f0;
  padding: 24px 18px;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
}
.brand {
  font-size: 1.35rem;
  font-weight: 700;
  color: #ffffff;
  text-decoration: none;
  display: block;
  margin-bottom: 4px;
}
.brand-sub {
  font-size: 0.92rem;
  color: #cbd5e1;
  margin-bottom: 18px;
  padding-bottom: 14px;
  border-bottom: 1px solid rgba(255,255,255,0.14);
}
.nav-label {
  font-size: 0.92rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 700;
  color: #94a3b8;
  margin: 16px 0 8px 8px;
}
.nav-list { list-style: none; padding: 0; margin: 0; }
.nav-list li { margin-bottom: 4px; }
.nav-list a {
  display: block;
  padding: 8px 11px;
  border-radius: 6px;
  color: #e2e8f0;
  text-decoration: none;
  font-size: 0.95rem;
  transition: background 0.15s, color 0.15s;
}
.nav-list a:hover { background: rgba(255,255,255,0.1); color: #ffffff; }
.nav-list a.active { background: var(--teal); color: #ffffff; font-weight: 600; }
.sidebar-links {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid rgba(255,255,255,0.14);
  font-size: 0.92rem;
}
.sidebar-links a {
  display: block;
  color: #cbd5e1;
  text-decoration: none;
  padding: 5px 8px;
  border-radius: 5px;
}
.sidebar-links a:hover { color: #ffffff; background: rgba(255,255,255,0.08); }
.pdf-btn {
  display: block;
  margin-top: 20px;
  padding: 10px 12px;
  background: rgba(14, 124, 123, 0.25);
  border: 1px solid #2dd4bf;
  color: #f0fdfa;
  text-align: center;
  border-radius: 7px;
  text-decoration: none;
  font-size: 0.95rem;
  font-weight: 600;
}
.pdf-btn:hover { background: var(--teal); }
.content-wrap { flex: 1; padding: 36px 48px 64px; max-width: 1020px; margin: 0 auto; }
article {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 36px 44px;
  box-shadow: 0 2px 12px rgba(15, 42, 67, 0.05);
}
h1 {
  color: var(--navy);
  font-size: 2rem;
  margin-top: 0;
  padding-bottom: 12px;
  border-bottom: 2px solid var(--teal);
  line-height: 1.25;
}
h2 {
  color: var(--navy);
  font-size: 1.45rem;
  margin-top: 2rem;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}
h3 { color: var(--slate); font-size: 1.18rem; margin-top: 1.5rem; }
a { color: var(--accent); }
a:hover { color: var(--teal); }
code {
  font-family: "Cascadia Code", "Fira Code", Consolas, monospace;
  font-size: 0.95rem;
  background: #eef2f6;
  color: #0f2a43;
  padding: 2px 6px;
  border-radius: 4px;
}
pre {
  background: var(--code-bg);
  color: var(--code-fg);
  padding: 16px 18px;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 0.95rem;
  line-height: 1.55;
  position: relative;
}
pre code { background: transparent; color: inherit; padding: 0; font-size: 1em; }
.math-block {
  margin: 18px 0;
  padding: 14px 18px;
  background: #f1f5f9;
  border-left: 4px solid var(--accent);
  border-radius: 0 8px 8px 0;
  font-size: 1rem;
  color: var(--navy);
  overflow-x: auto;
}
.copy-btn {
  position: absolute;
  top: 8px;
  right: 8px;
  background: rgba(255,255,255,0.14);
  color: #e2e8f0;
  border: 1px solid rgba(255,255,255,0.22);
  border-radius: 5px;
  padding: 3px 10px;
  font-size: 0.92rem;
  cursor: pointer;
}
.copy-btn:hover { background: var(--teal); }
blockquote {
  margin: 18px 0;
  padding: 14px 18px;
  background: #edf7f8;
  border-left: 4px solid var(--teal);
  border-radius: 0 8px 8px 0;
  color: #164e63;
  font-size: 1rem;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 18px 0;
  font-size: 0.95rem;
}
th, td {
  border: 1px solid var(--border);
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
}
th { background: var(--navy); color: #ffffff; font-weight: 600; }
tr:nth-child(even) td { background: #f8fafc; }
hr { border: 0; border-top: 1px solid var(--border); margin: 26px 0; }
figure.vignette-fig {
  margin: 24px 0;
  padding: 14px;
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 8px;
  text-align: center;
}
figure.vignette-fig img { max-width: 100%; height: auto; border-radius: 4px; }
figure.vignette-fig figcaption {
  margin-top: 10px;
  font-size: 0.95rem;
  color: var(--muted);
  text-align: left;
}
.pager {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 28px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}
.pager a {
  display: inline-block;
  padding: 10px 16px;
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 8px;
  text-decoration: none;
  color: var(--navy);
  font-weight: 600;
  font-size: 0.95rem;
}
.pager a:hover { border-color: var(--teal); color: var(--teal); }
footer.site-footer {
  margin-top: 28px;
  font-size: 0.92rem;
  color: var(--muted);
  text-align: center;
}
@media (max-width: 860px) {
  .layout { flex-direction: column; }
  .sidebar { width: 100%; height: auto; position: static; }
  .content-wrap { padding: 18px; }
  article { padding: 22px 20px; }
}
"""


def _render_figure_html(img_name: str, caption: str) -> str:
    return (
        f'<figure class="vignette-fig">'
        f'<img src="assets/{img_name}" alt="{html.escape(caption)}" />'
        f"<figcaption>{html.escape(caption)}</figcaption>"
        f"</figure>"
    )


def blocks_to_html(blocks: list[Block], md_filename: str) -> str:
    parts: list[str] = []
    fig_specs = list(PAGE_FIGURES.get(md_filename, []))
    inserted_figs: set[int] = set()

    trimmed = list(blocks)
    while trimmed and _is_md_nav_footer(trimmed[-1]):
        trimmed.pop()
    if trimmed and trimmed[-1].kind == "hr":
        trimmed.pop()

    for b in trimmed:
        if b.kind in ("h1", "h2", "h3"):
            tag = b.kind
            anchor = slugify(b.text)
            parts.append(f'<{tag} id="{anchor}">{md_inline_to_html(b.text)}</{tag}>')
            if b.kind == "h1":
                for idx, (img_name, caption, h2_key) in enumerate(fig_specs):
                    if h2_key is None and idx not in inserted_figs:
                        parts.append(_render_figure_html(img_name, caption))
                        inserted_figs.add(idx)
            elif b.kind == "h2":
                for idx, (img_name, caption, h2_key) in enumerate(fig_specs):
                    if h2_key is not None and h2_key.lower() in b.text.lower() and idx not in inserted_figs:
                        parts.append(_render_figure_html(img_name, caption))
                        inserted_figs.add(idx)
        elif b.kind == "math":
            parts.append(f'<div class="math-block">{_clean_latex_math(b.text, for_html=True)}</div>')
        elif b.kind == "p":
            parts.append(f"<p>{md_inline_to_html(b.text)}</p>")
        elif b.kind == "hr":
            parts.append("<hr />")
        elif b.kind == "quote":
            parts.append(f"<blockquote>{md_inline_to_html(b.text)}</blockquote>")
        elif b.kind == "code":
            escaped = html.escape(b.text)
            parts.append(
                f'<pre><button class="copy-btn" onclick="copyCode(this)">Copy</button>'
                f'<code class="lang-{html.escape(b.lang or "text")}">{escaped}</code></pre>'
            )
        elif b.kind in ("ul", "ol"):
            lis = "".join(f"<li>{md_inline_to_html(item)}</li>" for item in b.items)
            parts.append(f"<{b.kind}>{lis}</{b.kind}>")
        elif b.kind == "table" and b.rows:
            head_cells = "".join(f"<th>{md_inline_to_html(c)}</th>" for c in b.rows[0])
            body_rows = "".join(
                "<tr>" + "".join(f"<td>{md_inline_to_html(c)}</td>" for c in r) + "</tr>"
                for r in b.rows[1:]
            )
            parts.append(f"<table><thead><tr>{head_cells}</tr></thead><tbody>{body_rows}</tbody></table>")

    # Fallback: emit any unmatched figures at end of article
    for idx, (img_name, caption, _h2_key) in enumerate(fig_specs):
        if idx not in inserted_figs:
            parts.append(_render_figure_html(img_name, caption))

    return "\n".join(parts)


def build_html_site(parsed_pages: dict[str, list[Block]]) -> list[Path]:
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    tpl_dst = SITE_DIR / "templates"
    tpl_dst.mkdir(parents=True, exist_ok=True)
    tpl_src = REPO_ROOT / "Input" / "Templates"
    if tpl_src.exists():
        for csv_file in tpl_src.glob("*.csv"):
            shutil.copy2(csv_file, tpl_dst / csv_file.name)
    (SITE_DIR / "style.css").write_text(SITE_CSS, encoding="utf-8")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")

    page_descriptions = {
        "index.md": "Official WEPPCLIFF 2.1 Core and WEPPCLIFF Pro documentation hub: Installer Quick Start, User Guide, Technical Documentation, Tutorial Guide, and Topic Vignettes.",
        "installer-quick-start.md": "Conversational installation and 5-minute quick start guide for WEPPCLIFF 2.1 Core and WEPPCLIFF Pro.",
        "user-guide.md": "Plain-language User Guide for WEPPCLIFF 2.1 Core and WEPPCLIFF Pro: preparing data, QC, PHIGI gap-filling, EI30 erosivity, and Pro workflows.",
        "technical-documentation.md": "In-depth Technical Documentation for WEPPCLIFF 2.1 Core and Pro: architecture, PHIGI L0-L6 equations, validation rules 1-7, and 230-station V&V.",
        "tutorial-guide.md": "Hands-on Tutorial Guide with worked walkthroughs for WEPPCLIFF 2.1 Core and WEPPCLIFF Pro.",
        "01-getting-started-and-installation.md": "Install WEPPCLIFF 2.1 Core (Windows, macOS, Linux, air-gap wheelhouse) or WEPPCLIFF Pro standalone Windows installer.",
        "02-your-first-cli-file.md": "Create and verify your first WEPP/CLIGEN .cli file in 5 minutes using the bundled 19-year KMQE weather dataset.",
        "03-preparing-your-own-weather-data.md": "Prepare custom weather station CSVs for WEPPCLIFF: templates, units (W/m2 in -> Langleys/day .cli), breakpoint vs fixed-interval modes, and top pitfalls.",
        "04-quality-control-and-gap-filling-phigi.md": "Automated meteorological quality control (-qc) and Physics-Informed Hierarchical Gap Imputation (PHIGI L0-L6) with deterministic --seed provenance.",
        "05-erosivity-exports-and-reproducible-jobs.md": "Compute storm EI30 and R-factor erosivity, configure tabular/plot exports, automate batch runs (-mp), and use job.toml configs.",
        "06-commercial-pro-workflows-and-gis.md": "WEPPCLIFF Pro Desktop GUI, automated NCEI/ASOS/POWER/Open-Meteo fetching, spatial donor filling, PDF/DOCX QA reports, and RUSLE2/SWAT/GIS exports.",
        "07-troubleshooting-and-faq.md": "Decode WEPPCLIFF errors and exit codes, read the FAQ, and reference the one-page CLI command cheat sheet.",
    }

    written: list[Path] = []
    for idx, (md_name, short_title, _badge, _group) in enumerate(PAGES):
        html_name = md_name[:-3] + ".html"
        desc = page_descriptions.get(md_name, "WEPPCLIFF 2.1 Documentation Portal.")

        guide_nav_items: list[str] = []
        vig_nav_items: list[str] = []
        for nav_md, nav_title, _, nav_group in PAGES:
            nav_html = nav_md[:-3] + ".html"
            active = ' class="active"' if nav_md == md_name else ""
            item_html = f'<li><a href="{nav_html}"{active}>{html.escape(nav_title)}</a></li>'
            if nav_group == "guides":
                guide_nav_items.append(item_html)
            else:
                vig_nav_items.append(item_html)

        prev_link = ""
        if idx > 0:
            p_md, p_title, _, _ = PAGES[idx - 1]
            prev_link = f'<a href="{p_md[:-3]}.html">&larr; {html.escape(p_title)}</a>'
        next_link = ""
        if idx < len(PAGES) - 1:
            n_md, n_title, _, _ = PAGES[idx + 1]
            next_link = f'<a href="{n_md[:-3]}.html">{html.escape(n_title)} &rarr;</a>'

        body_html = blocks_to_html(parsed_pages[md_name], md_name)
        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(short_title)} — WEPPCLIFF 2.1 Documentation</title>
  <meta name="description" content="{html.escape(desc)}" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{html.escape(short_title)} — WEPPCLIFF 2.1 Documentation" />
  <meta property="og:description" content="{html.escape(desc)}" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <a class="brand" href="index.html">WEPPCLIFF 2.1</a>
      <div class="brand-sub">Core &amp; Pro Documentation</div>
      <div class="nav-label">Core Guides</div>
      <ul class="nav-list">
        {"".join(guide_nav_items)}
      </ul>
      <div class="nav-label">Topic Vignettes</div>
      <ul class="nav-list">
        {"".join(vig_nav_items)}
      </ul>
      <a class="pdf-btn" href="{PDF_NAME}" download>Complete PDF Backup</a>
      <div class="sidebar-links">
        <a href="https://github.com/ryanpmcg/WEPPCLIFF-Python" target="_blank" rel="noopener noreferrer">GitHub Repository &nearr;</a>
        <a href="{GITHUB_BLOB}/Documentation/LICENSING_GUIDE.md" target="_blank" rel="noopener noreferrer">Software Licensing Guide &nearr;</a>
        <a href="https://modelslab.org/pages/s-page.html" target="_blank" rel="noopener noreferrer">MODELS Lab Software &nearr;</a>
      </div>
    </aside>
    <main class="content-wrap">
      <article>
        {body_html}
        <nav class="pager">
          <div>{prev_link}</div>
          <div>{next_link}</div>
        </nav>
      </article>
      <footer class="site-footer">
        WEPPCLIFF 2.1 Core &amp; Pro Documentation &bull;
        <a href="https://modelslab.org" target="_blank" rel="noopener noreferrer">MODELS Lab</a> &bull;
        <a href="https://github.com/ryanpmcg/WEPPCLIFF-Python" target="_blank" rel="noopener noreferrer">GitHub</a> &bull;
        &copy; 2020&ndash;2026 Ryan P. McGehee, Ph.D. &bull;
        <a href="{PDF_NAME}">Complete PDF Edition</a>
      </footer>
    </main>
  </div>
  <script>
    function copyCode(btn) {{
      const code = btn.nextElementSibling.innerText;
      navigator.clipboard.writeText(code).then(() => {{
        const orig = btn.innerText;
        btn.innerText = 'Copied!';
        setTimeout(() => btn.innerText = orig, 1400);
      }});
    }}
  </script>
</body>
</html>
"""
        out_file = SITE_DIR / html_name
        out_file.write_text(doc, encoding="utf-8")
        written.append(out_file)

    return written


# ---------------------------------------------------------------------------
# 5. Pure-Python >=11 pt Print-Ready PDF Typesetter (US Letter)
# ---------------------------------------------------------------------------


class PdfBookBuilder:
    PAGE_W = 612.0  # 8.5 in in pt
    PAGE_H = 792.0  # 11.0 in in pt
    MARGIN_X = 48.0
    TOP_Y = 724.0
    BOTTOM_Y = 60.0
    CONTENT_W = PAGE_W - 2 * MARGIN_X

    def __init__(self, pdf: PdfPages, doc_header: str = "WEPPCLIFF 2.1 Documentation") -> None:
        self.pdf = pdf
        self.doc_header = doc_header
        self.page_num = 0
        self.fig: plt.Figure | None = None
        self.ax: plt.Axes | None = None
        self.y = self.TOP_Y
        self.section_label = ""

    def _finish_page(self) -> None:
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
            self.fig = None
            self.ax = None

    def new_page(self, section_label: str | None = None) -> None:
        self._finish_page()
        if section_label is not None:
            self.section_label = section_label
        self.page_num += 1
        self.fig = plt.figure(figsize=(8.5, 11.0), dpi=150)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, self.PAGE_W)
        self.ax.set_ylim(0, self.PAGE_H)
        self.ax.axis("off")
        self.fig.patch.set_facecolor("white")

        # Running header (>= 11 pt)
        self.ax.text(
            self.MARGIN_X,
            758,
            self.doc_header,
            fontsize=11.0,
            color=MUTED,
            va="center",
        )
        self.ax.text(
            self.PAGE_W - self.MARGIN_X,
            758,
            self.section_label,
            fontsize=11.0,
            color=TEAL,
            fontweight="bold",
            ha="right",
            va="center",
        )
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [744, 744], color=BORDER, lw=0.9)

        # Running footer (>= 11 pt)
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [44, 44], color=BORDER, lw=0.9)
        self.ax.text(
            self.MARGIN_X,
            26,
            "(c) 2020-2026 Ryan P. McGehee, Ph.D.",
            fontsize=11.0,
            color=MUTED,
            va="center",
        )
        self.ax.text(
            self.PAGE_W - self.MARGIN_X,
            26,
            f"Page {self.page_num}",
            fontsize=11.0,
            color=NAVY,
            fontweight="bold",
            ha="right",
            va="center",
        )
        self.y = self.TOP_Y

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < self.BOTTOM_Y:
            self.new_page()

    def draw_cover_page(
        self,
        badge_line: str,
        title: str,
        subtitle: str,
        toc_preview: list[tuple[str, int]],
    ) -> None:
        fig = plt.figure(figsize=(8.5, 11.0), dpi=150)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, self.PAGE_W)
        ax.set_ylim(0, self.PAGE_H)
        ax.axis("off")
        fig.patch.set_facecolor("white")

        # Top navy banner
        ax.add_patch(mpatches.Rectangle((0, 540), self.PAGE_W, 252, facecolor=NAVY, edgecolor="none"))
        ax.add_patch(mpatches.Rectangle((0, 532), self.PAGE_W, 8, facecolor=TEAL, edgecolor="none"))

        ax.text(48, 748, badge_line, fontsize=11.0, color="#5EEAD4", fontweight="bold")
        title_lines = textwrap.wrap(title, width=24)
        ty = 700
        for ln in title_lines:
            ax.text(48, ty, ln, fontsize=28.0, color="white", fontweight="bold")
            ty -= 34
        sub_lines = textwrap.wrap(subtitle, width=54)
        sy = min(ty + 6, 626)
        for ln in sub_lines:
            ax.text(48, sy, ln, fontsize=12.5, color="#E2E8F0", va="top")
            sy -= 18
        ax.text(
            48,
            558,
            f"Release v2.1.0  |  Ryan P. McGehee, Ph.D.  |  {date.today().isoformat()}",
            fontsize=11.0,
            color="#CBD5E1",
        )

        # Contents block (up to 11 compact >=11 pt rows cleanly fit on US Letter)
        ax.text(48, 496, "Contents", fontsize=14.0, fontweight="bold", color=NAVY)
        ax.plot([48, 564], [486, 486], color=TEAL, lw=1.5)

        cy = 468
        for idx, (entry_title, start_pg) in enumerate(toc_preview[:11], start=1):
            bg = LIGHT_BG if idx % 2 == 1 else "white"
            ax.add_patch(mpatches.Rectangle((48, cy - 24), 516, 28, facecolor=bg, edgecolor=BORDER, lw=0.5))
            label = entry_title if len(entry_title) <= 50 else entry_title[:47] + "..."
            ax.text(58, cy - 10, label, fontsize=11.0, fontweight="bold", color=NAVY, va="center")
            ax.text(554, cy - 10, f"p. {start_pg}", fontsize=11.0, fontweight="bold", color=TEAL, ha="right", va="center")
            cy -= 31

        # Footer note
        ax.plot([48, 564], [92, 92], color=BORDER, lw=0.9)
        ax.text(
            48,
            76,
            "Online Portal: https://ryanpmcg.github.io/WEPPCLIFF-Python/\n"
            "Core (AGPL-3.0-or-later) & Pro (Commercial)  |  ryanpmcgehee@gmail.com",
            fontsize=11.0,
            color=MUTED,
            va="top",
            linespacing=1.45,
        )

        self.pdf.savefig(fig)
        plt.close(fig)

    def draw_h1(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=38)
        height = len(lines) * 22 + 22
        self.ensure_space(height + 16)
        assert self.ax is not None
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - height + 6), self.CONTENT_W, height - 2, facecolor=NAVY, edgecolor="none")
        )
        ty = self.y - 16
        for ln in lines:
            self.ax.text(self.MARGIN_X + 12, ty, ln, fontsize=16.0, fontweight="bold", color="white", va="center")
            ty -= 22
        self.y -= height + 8

    def draw_h2(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=48)
        height = len(lines) * 19 + 16
        self.ensure_space(height + 56)
        assert self.ax is not None
        self.y -= 8
        for ln in lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=14.0, fontweight="bold", color=NAVY, va="top")
            self.y -= 19
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [self.y + 2, self.y + 2], color=TEAL, lw=1.2)
        self.y -= 10

    def draw_h3(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=56)
        self.ensure_space(len(lines) * 17 + 20)
        assert self.ax is not None
        self.y -= 5
        for ln in lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=12.5, fontweight="bold", color=SLATE, va="top")
            self.y -= 17
        self.y -= 4

    def draw_paragraph(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=72)
        if not lines:
            return
        line_h = 15.2
        for ln in lines:
            self.ensure_space(line_h + 2)
            assert self.ax is not None
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=11.0, color=TEXT, va="top")
            self.y -= line_h
        self.y -= 6

    def draw_math_block(self, text: str) -> None:
        clean = _clean_latex_math(text, for_html=False)
        lines = textwrap.wrap(clean, width=64)
        line_h = 15.2
        box_h = len(lines) * line_h + 14
        self.ensure_space(box_h + 6)
        assert self.ax is not None
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), self.CONTENT_W, box_h, facecolor=LIGHT_BG, edgecolor=BORDER, lw=0.8)
        )
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), 3.5, box_h, facecolor=ACCENT, edgecolor="none")
        )
        ty = self.y - 7
        for ln in lines:
            self.ax.text(self.MARGIN_X + 12, ty, ln, fontsize=11.0, family="monospace", color=NAVY, va="top")
            ty -= line_h
        self.y -= box_h + 8

    def draw_quote(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=66)
        line_h = 15.2
        box_h = len(lines) * line_h + 14
        self.ensure_space(box_h + 6)
        assert self.ax is not None
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), self.CONTENT_W, box_h, facecolor=TIP_BG, edgecolor="none")
        )
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), 3.5, box_h, facecolor=TEAL, edgecolor="none")
        )
        ty = self.y - 7
        for ln in lines:
            self.ax.text(self.MARGIN_X + 12, ty, ln, fontsize=11.0, color="#164E63", va="top")
            ty -= line_h
        self.y -= box_h + 8

    def draw_code(self, text: str) -> None:
        raw_lines = text.split("\n")
        wrapped: list[str] = []
        for rl in raw_lines:
            if len(rl) <= 64:
                wrapped.append(rl)
            else:
                wrapped.extend(textwrap.wrap(rl, width=64, break_long_words=True, break_on_hyphens=False))
        line_h = 14.5
        idx = 0
        while idx < len(wrapped):
            avail = max(48.0, self.y - self.BOTTOM_Y - 16)
            max_lines = max(3, int(avail // line_h))
            chunk = wrapped[idx : idx + max_lines]
            box_h = len(chunk) * line_h + 12
            if self.y - box_h < self.BOTTOM_Y:
                self.new_page()
                continue
            assert self.ax is not None
            self.ax.add_patch(
                mpatches.FancyBboxPatch(
                    (self.MARGIN_X, self.y - box_h),
                    self.CONTENT_W,
                    box_h,
                    boxstyle="round,pad=0,rounding_size=4",
                    facecolor=CODE_BG,
                    edgecolor=BORDER,
                    linewidth=0.8,
                )
            )
            ty = self.y - 6
            for ln in chunk:
                self.ax.text(self.MARGIN_X + 8, ty, ln, fontsize=11.0, family="monospace", color=NAVY, va="top")
                ty -= line_h
            self.y -= box_h + 8
            idx += len(chunk)

    def draw_list(self, items: list[str], ordered: bool) -> None:
        line_h = 15.0
        for idx, item in enumerate(items, start=1):
            prefix = f"{idx}." if ordered else "-"
            clean = md_inline_to_plain(item)
            lines = textwrap.wrap(clean, width=66)
            self.ensure_space(min(len(lines), 3) * line_h + 4)
            assert self.ax is not None
            self.ax.text(self.MARGIN_X + 4, self.y, prefix, fontsize=11.0, fontweight="bold", color=TEAL, va="top")
            for ln in lines:
                self.ensure_space(line_h + 2)
                assert self.ax is not None
                self.ax.text(self.MARGIN_X + 22, self.y, ln, fontsize=11.0, color=TEXT, va="top")
                self.y -= line_h
            self.y -= 3.0
        self.y -= 4.0

    def draw_table(self, rows: list[list[str]]) -> None:
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        norm_rows = [r + [""] * (ncols - len(r)) for r in rows]

        max_lens = [
            max(8, min(36, max(len(md_inline_to_plain(r[c])) for r in norm_rows)))
            for c in range(ncols)
        ]
        total = float(sum(max_lens))
        col_w = [self.CONTENT_W * (ml / total) for ml in max_lens]
        min_w = 56.0
        if any(w < min_w for w in col_w):
            col_w = [max(min_w, w) for w in col_w]
            scale = self.CONTENT_W / sum(col_w)
            col_w = [w * scale for w in col_w]

        def _wrap_row(row: list[str]) -> tuple[list[list[str]], float]:
            cells: list[list[str]] = []
            max_lines = 1
            for c_idx, cell in enumerate(row):
                char_cap = max(6, int((col_w[c_idx] - 8) / 6.3))
                wrapped = textwrap.wrap(md_inline_to_plain(cell), width=char_cap, break_long_words=True) or [""]
                cells.append(wrapped)
                max_lines = max(max_lines, len(wrapped))
            return cells, max_lines * 14.2 + 9.0

        header_cells, header_h = _wrap_row(norm_rows[0])

        def _draw_row(cells: list[list[str]], row_h: float, is_header: bool, shaded: bool) -> None:
            assert self.ax is not None
            x = self.MARGIN_X
            bg = NAVY if is_header else (LIGHT_BG if shaded else "white")
            fg = "white" if is_header else TEXT
            for c_idx, lines in enumerate(cells):
                w = col_w[c_idx]
                self.ax.add_patch(
                    mpatches.Rectangle((x, self.y - row_h), w, row_h, facecolor=bg, edgecolor=BORDER, lw=0.6)
                )
                ty = self.y - 4.5
                for ln in lines:
                    self.ax.text(
                        x + 4,
                        ty,
                        ln,
                        fontsize=11.0,
                        fontweight="bold" if is_header else "normal",
                        color=fg,
                        va="top",
                    )
                    ty -= 14.2
                x += w
            self.y -= row_h

        self.ensure_space(header_h + 28)
        _draw_row(header_cells, header_h, is_header=True, shaded=False)

        for r_idx, row in enumerate(norm_rows[1:], start=1):
            cells, row_h = _wrap_row(row)
            if self.y - row_h < self.BOTTOM_Y:
                self.new_page()
                _draw_row(header_cells, header_h, is_header=True, shaded=False)
            _draw_row(cells, row_h, is_header=False, shaded=(r_idx % 2 == 0))
        self.y -= 10

    def draw_figure(self, img_path: Path, caption: str) -> None:
        if not img_path.exists():
            return
        img = mpimg.imread(str(img_path))
        h_px, w_px = img.shape[:2]
        aspect = h_px / float(w_px)
        draw_w = self.CONTENT_W
        draw_h = min(draw_w * aspect, 320.0)
        cap_lines = textwrap.wrap(caption, width=70)
        total_h = draw_h + len(cap_lines) * 14.5 + 18
        self.ensure_space(total_h)
        assert self.ax is not None
        assert self.fig is not None

        left = self.MARGIN_X / self.PAGE_W
        bottom = (self.y - draw_h) / self.PAGE_H
        width = draw_w / self.PAGE_W
        height = draw_h / self.PAGE_H
        img_ax = self.fig.add_axes([left, bottom, width, height])
        img_ax.imshow(img)
        img_ax.axis("off")

        self.y -= draw_h + 6
        for ln in cap_lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=11.0, style="italic", color=MUTED, va="top")
            self.y -= 14.5
        self.y -= 10

    def draw_blocks(self, blocks: list[Block], md_name: str) -> None:
        fig_specs = list(PAGE_FIGURES.get(md_name, []))
        inserted_figs: set[int] = set()
        trimmed = list(blocks)
        while trimmed and _is_md_nav_footer(trimmed[-1]):
            trimmed.pop()
        if trimmed and trimmed[-1].kind == "hr":
            trimmed.pop()
        for b in trimmed:
            if b.kind == "h1":
                self.draw_h1(b.text)
                for idx, (img_file, caption, h2_key) in enumerate(fig_specs):
                    if h2_key is None and idx not in inserted_figs:
                        self.draw_figure(ASSETS_DIR / img_file, caption)
                        inserted_figs.add(idx)
            elif b.kind == "h2":
                self.draw_h2(b.text)
                for idx, (img_file, caption, h2_key) in enumerate(fig_specs):
                    if h2_key is not None and h2_key.lower() in b.text.lower() and idx not in inserted_figs:
                        self.draw_figure(ASSETS_DIR / img_file, caption)
                        inserted_figs.add(idx)
            elif b.kind == "h3":
                self.draw_h3(b.text)
            elif b.kind == "math":
                self.draw_math_block(b.text)
            elif b.kind == "p":
                self.draw_paragraph(b.text)
            elif b.kind == "quote":
                self.draw_quote(b.text)
            elif b.kind == "code":
                self.draw_code(b.text)
            elif b.kind == "ul":
                self.draw_list(b.items, ordered=False)
            elif b.kind == "ol":
                self.draw_list(b.items, ordered=True)
            elif b.kind == "table":
                self.draw_table(b.rows)
            elif b.kind == "hr":
                self.ensure_space(12)
                assert self.ax is not None
                self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [self.y - 4, self.y - 4], color=BORDER, lw=0.8)
                self.y -= 12

        for idx, (img_file, caption, _h2_key) in enumerate(fig_specs):
            if idx not in inserted_figs:
                self.draw_figure(ASSETS_DIR / img_file, caption)

    def close(self) -> None:
        self._finish_page()


def build_single_guide_pdf(
    md_name: str,
    blocks: list[Block],
    out_pdf: Path,
    cover_title: str,
    cover_subtitle: str,
    badge: str,
) -> int:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    # Extract H2 headings for cover TOC
    h2_titles = [md_inline_to_plain(b.text) for b in blocks if b.kind == "h2"]

    # Pass 1: measure section page numbers
    h2_pages: dict[str, int] = {}
    tmp_pdf = out_pdf.with_suffix(".tmp.pdf")
    with PdfPages(tmp_pdf) as pdf_measure:
        mb = PdfBookBuilder(pdf_measure, doc_header=f"WEPPCLIFF 2.1 — {cover_title}")
        mb.new_page(section_label=badge)
        for b in blocks:
            if b.kind == "h2":
                clean = md_inline_to_plain(b.text)
                mb.ensure_space(80)
                h2_pages.setdefault(clean, mb.page_num + 1)
            mb.draw_blocks([b], "__none__")
        mb.close()
    tmp_pdf.unlink(missing_ok=True)

    toc_preview = [(t, h2_pages.get(t, 2)) for t in h2_titles]

    with PdfPages(out_pdf) as pdf:
        builder = PdfBookBuilder(pdf, doc_header=f"WEPPCLIFF 2.1 — {cover_title}")
        builder.draw_cover_page(
            badge_line="OFFICIAL WEPPCLIFF 2.1 CORE & PRO GUIDE (>=11 PT EDITION)",
            title=cover_title,
            subtitle=cover_subtitle,
            toc_preview=toc_preview,
        )
        builder.new_page(section_label=badge)
        builder.draw_blocks(blocks, md_name)
        builder.close()
        return builder.page_num + 1


def build_pdf_backup(parsed_pages: dict[str, list[Block]], out_pdf: Path) -> int:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    chapters = PAGES[1:]  # 4 Core Guides + 7 Topic Vignettes (11 chapters total)

    # Pass 1: measure exact starting page numbers
    start_pages: list[int] = []
    tmp_pdf = out_pdf.with_suffix(".tmp.pdf")
    with PdfPages(tmp_pdf) as pdf_measure:
        m_builder = PdfBookBuilder(pdf_measure, doc_header="WEPPCLIFF 2.1 — Complete Guides & Vignettes")
        for md_name, _short_title, badge, _grp in chapters:
            m_builder.new_page(section_label=badge)
            start_pages.append(m_builder.page_num + 1)  # +1 for cover page
            m_builder.draw_blocks(parsed_pages[md_name], md_name)
        m_builder.close()
    tmp_pdf.unlink(missing_ok=True)

    toc_preview = [
        (f"{badge} — {short_title}", pg)
        for (_md, short_title, badge, _grp), pg in zip(chapters, start_pages, strict=True)
    ]

    with PdfPages(out_pdf) as pdf:
        builder = PdfBookBuilder(pdf, doc_header="WEPPCLIFF 2.1 — Complete Guides & Vignettes")
        builder.draw_cover_page(
            badge_line="COMPLETE OFFICIAL DOCUMENTATION & VIGNETTES (>=11 PT BACKUP)",
            title="WEPPCLIFF 2.1",
            subtitle="Installer Quick Start, User Guide, Technical Documentation, Tutorial Guide, and Seven Topic Vignettes",
            toc_preview=toc_preview,
        )
        for md_name, _short_title, badge, _grp in chapters:
            builder.new_page(section_label=badge)
            builder.draw_blocks(parsed_pages[md_name], md_name)
        builder.close()
        return builder.page_num + 1


def _mirror_pdf(src_pdf: Path, include_home: bool = False) -> None:
    targets = [
        SITE_DIR / src_pdf.name,
        Path(r"C:\Tools\WEPPCLIFF\pro\docs") / src_pdf.name,
    ]
    if include_home:
        targets.append(Path(r"C:\Users\Ryan") / src_pdf.name)
    for dst in targets:
        if dst.parent.exists():
            shutil.copy2(src_pdf, dst)
            print(f"  Mirrored -> {dst}")


def _refresh_modelslab_bundle() -> None:
    publish_root = REPO_ROOT / "dist" / "publish"
    if not publish_root.exists():
        return
    bundle_dir = publish_root / "modelslab-weppcliff-vignettes" / "weppcliff"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    shutil.copytree(SITE_DIR, bundle_dir)
    zip_path = publish_root / "modelslab-weppcliff-vignettes.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                arcname = Path("weppcliff") / file_path.relative_to(bundle_dir)
                zf.write(file_path, arcname.as_posix())
    print(f"  Refreshed MODELS Lab bundle -> {zip_path}")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating >=11 pt visual figures...")
    generate_workflow_figure(ASSETS_DIR / "workflow_pipeline.png")
    generate_hyetograph_figure(ASSETS_DIR / "storm_hyetograph.png")
    generate_phigi_figure(ASSETS_DIR / "phigi_climatology.png")
    generate_multistation_figures(ASSETS_DIR, JOSS_FIG_DIR)

    parsed_pages: dict[str, list[Block]] = {}
    for md_name, _, _, _ in PAGES:
        src = VIGNETTES_DIR / md_name
        parsed_pages[md_name] = parse_markdown(src.read_text(encoding="utf-8"))

    print("Building online HTML documentation portal...")
    html_files = build_html_site(parsed_pages)
    print(f"  Generated {len(html_files)} HTML pages in {SITE_DIR}")

    print("Building 4 individual >=11 pt Core Guide PDFs...")
    for md_name, pdf_filename, cover_title, cover_subtitle, badge in INDIVIDUAL_GUIDES:
        out_pdf = REPO_ROOT / "Documentation" / pdf_filename
        n_pages = build_single_guide_pdf(
            md_name, parsed_pages[md_name], out_pdf, cover_title, cover_subtitle, badge
        )
        print(f"  Generated {pdf_filename} ({n_pages} pages, {out_pdf.stat().st_size / 1024.0:.1f} KB)")
        _mirror_pdf(out_pdf, include_home=False)

    print("Building unified >=11 pt PDF backup...")
    total_pages = build_pdf_backup(parsed_pages, PRIMARY_PDF)
    print(f"  Generated {PDF_NAME} ({total_pages} pages, {PRIMARY_PDF.stat().st_size / 1024.0:.1f} KB)")
    _mirror_pdf(PRIMARY_PDF, include_home=True)

    _refresh_modelslab_bundle()


if __name__ == "__main__":
    main()
