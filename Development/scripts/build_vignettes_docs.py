"""Build WEPPCLIFF 2.1 online HTML vignette portal and print-ready PDF backup.

Reads the Markdown vignettes in ``Documentation/Vignettes/`` and generates:
1. Visual figures (workflow diagram, breakpoint storm hyetograph, PHIGI overview)
   in ``Documentation/Vignettes/site/assets/``.
2. Responsive static HTML site in ``Documentation/Vignettes/site/`` (ready for
   local browsing or GitHub Pages deployment).
3. Complete print-ready PDF backup ``WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf``
   copied to ``Documentation/``, ``Documentation/Vignettes/site/``,
   ``C:/Users/Ryan/``, and ``C:/Tools/WEPPCLIFF/pro/docs/`` (when present).
"""

from __future__ import annotations

import html
import re
import shutil
import textwrap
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

REPO_ROOT = Path(__file__).resolve().parents[2]
VIGNETTES_DIR = REPO_ROOT / "Documentation" / "Vignettes"
SITE_DIR = VIGNETTES_DIR / "site"
ASSETS_DIR = SITE_DIR / "assets"
PDF_NAME = "WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf"
PRIMARY_PDF = REPO_ROOT / "Documentation" / PDF_NAME

PAGES: list[tuple[str, str, str]] = [
    ("index.md", "Learning Hub", "Home"),
    ("01-getting-started-and-installation.md", "01. Getting Started & Install", "Vignette 01"),
    ("02-your-first-cli-file.md", "02. Your First .cli File", "Vignette 02"),
    ("03-preparing-your-own-weather-data.md", "03. Preparing Weather Data", "Vignette 03"),
    ("04-quality-control-and-gap-filling-phigi.md", "04. QC & PHIGI Gap-Filling", "Vignette 04"),
    ("05-erosivity-exports-and-reproducible-jobs.md", "05. Erosivity, TOML & Batch", "Vignette 05"),
    ("06-commercial-pro-workflows-and-gis.md", "06. Commercial Pro & GIS", "Vignette 06"),
    ("07-troubleshooting-and-faq.md", "07. Troubleshooting & FAQ", "Vignette 07"),
]

# Figure insertions for HTML & PDF (filename -> (image_file, caption))
PAGE_FIGURES: dict[str, tuple[str, str]] = {
    "01-getting-started-and-installation.md": (
        "workflow_pipeline.png",
        "Figure 1. End-to-end WEPPCLIFF 2.1 Core and Pro data pipeline from raw weather records to WEPP .cli, erosivity, QA reports, and GIS exports.",
    ),
    "02-your-first-cli-file.md": (
        "storm_hyetograph.png",
        "Figure 2. Anatomy of a WEPP breakpoint storm: cumulative rainfall depth, instantaneous intensity, and peak 30-minute window (I30) driving EI30 erosivity.",
    ),
    "04-quality-control-and-gap-filling-phigi.md": (
        "phigi_climatology.png",
        "Figure 3. Station monthly climatology envelope (left) and the 7-layer Physics-Informed Hierarchical Gap Imputation (PHIGI) architecture (right).",
    ),
}

# Palette (navy / slate / teal hydrological engineering theme)
NAVY = "#0F2A43"
SLATE = "#334E68"
TEAL = "#0E7C7B"
ACCENT = "#1E6F9F"
LIGHT_BG = "#F4F7FA"
CODE_BG = "#EEF3F8"
TIP_BG = "#E8F4F8"
BORDER = "#CBD5E1"
TEXT = "#1E293B"
MUTED = "#64748B"


@dataclass
class Block:
    kind: str  # h1, h2, h3, p, code, ul, ol, quote, table, hr
    text: str = ""
    items: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    lang: str = ""


# ---------------------------------------------------------------------------
# 1. Visual Figures (Matplotlib -> crisp PNGs for both HTML and PDF)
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
        boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor=face,
        edgecolor=edge,
        linewidth=1.4,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2,
        y + h * 0.66,
        title,
        ha="center",
        va="center",
        fontsize=9.5,
        fontweight="bold",
        color=title_color,
    )
    ax.text(
        x + w / 2,
        y + h * 0.28,
        subtitle,
        ha="center",
        va="center",
        fontsize=7.6,
        color=title_color if title_color == "white" else SLATE,
    )


def generate_workflow_figure(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9.5, 3.4), dpi=200)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    ax.text(
        0.5,
        0.93,
        "WEPPCLIFF 2.1 Architecture: From Raw Weather Data to Validated Erosion Inputs",
        ha="center",
        va="center",
        fontsize=11.5,
        fontweight="bold",
        color=NAVY,
    )

    stages = [
        (0.025, 0.44, 0.158, 0.36, "1. Input Data", "CSV / .cli / Pro Fetch\nASOS, GHCNd, Daymet,\nPRISM, NLDAS-2", "#1B4965", "white"),
        (0.223, 0.44, 0.158, 0.36, "2. QC & Preflight", "Physical bounds, spikes,\nduplicates, schema\n(-qc, pro check)", "#2A6F97", "white"),
        (0.421, 0.44, 0.158, 0.36, "3. Gap-Filling", "PHIGI (L0-L6) or\nPyMICE / Spatial Donor\n(--seed deterministic)", TEAL, "white"),
        (0.619, 0.44, 0.158, 0.36, "4. WEPP & EI30", "Breakpoint .cli,\nstorms, R-factor (-ei),\nmonthly/annual CSVs", "#0F2A43", "white"),
        (0.817, 0.44, 0.158, 0.36, "5. Reports & GIS", "QA PDF & DOCX,\nRUSLE2, SWAT, HEC-HMS,\nGeoPackage & GeoTIFF", "#2B59C3", "white"),
    ]
    for x, y, w, h, title, sub, face, tc in stages:
        _draw_box(ax, x, y, w, h, title, sub, face, edge=NAVY, title_color=tc)

    for x0 in (0.194, 0.392, 0.590, 0.788):
        ax.annotate(
            "",
            xy=(x0 + 0.022, 0.62),
            xytext=(x0 - 0.002, 0.62),
            arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 2.0},
        )

    # Bottom audit / provenance bar
    _draw_box(
        ax,
        0.025,
        0.06,
        0.95,
        0.26,
        "Reproducibility, Provenance & Automation Layer",
        "job.toml declarative configs   |   SHA-256 provenance.json & Imputation-Report.json\nMulti-core -mp batch mode   |   Desktop GUI Workbench & Native QGIS / ArcGIS Pro Toolboxes",
        LIGHT_BG,
        edge=ACCENT,
        title_color=NAVY,
    )

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)


def generate_hyetograph_figure(out_path: Path) -> None:
    times_h = np.array([14.00, 14.25, 14.50, 14.75, 15.00, 15.25, 15.50, 16.00, 16.50, 17.00])
    cum_mm = np.array([0.0, 1.8, 5.4, 16.2, 26.8, 31.0, 33.4, 35.1, 36.0, 36.2])
    dt = np.diff(times_h)
    intensity = np.diff(cum_mm) / dt  # mm/hr

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 3.4), dpi=200, gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor("white")

    # Left: cumulative depth + incremental intensity bars
    ax1_r = ax1.twinx()
    ax1_r.bar(
        times_h[:-1] + dt / 2,
        intensity,
        width=dt * 0.88,
        color="#A9D6E5",
        edgecolor="#468FAF",
        alpha=0.75,
        label="Interval intensity (mm/hr)",
    )
    ax1.plot(times_h, cum_mm, color=NAVY, marker="o", linewidth=2.2, markersize=5, label="Cumulative depth (mm)")
    ax1.axvspan(14.50, 15.00, color="#FDE68A", alpha=0.45, zorder=0, label="Peak 30-min window (I30)")

    ax1.set_title("WEPP Breakpoint Storm Hyetograph", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax1.set_xlabel("Time of Day (decimal hours)", fontsize=8.8, color=TEXT)
    ax1.set_ylabel("Cumulative Rainfall (mm)", fontsize=8.8, color=NAVY)
    ax1_r.set_ylabel("Rainfall Intensity (mm/hr)", fontsize=8.8, color="#2A6F97")
    ax1.set_ylim(0, 44)
    ax1_r.set_ylim(0, 58)
    ax1.set_zorder(ax1_r.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.tick_params(labelsize=8)
    ax1_r.tick_params(labelsize=8)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_r.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=7.0, frameon=True, facecolor="white")

    # Right: exact WEPP .cli snippet callout
    ax2.axis("off")
    ax2.set_title("Corresponding WEPP .cli Records", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    cli_text = (
        "Day Mon Year  nbrk  Tmax  Tmin  Rad   Wvl  Wdir  Tdew\n"
        " 14   7 2018    10  29.4  18.6  412   3.8   215  17.2\n"
        "-----------------------------------------------------\n"
        "  Time(h)   CumDepth(mm)      Notes\n"
        "  14.00        0.0            Storm start\n"
        "  14.25        1.8            Initial rain\n"
        "  14.50        5.4            <-- I30 window start\n"
        "  14.75       16.2            Peak intensity (43.2 mm/h)\n"
        "  15.00       26.8            <-- I30 = 42.8 mm/h\n"
        "  15.25       31.0            Recession limb\n"
        "  17.00       36.2            Total storm depth\n"
        "-----------------------------------------------------\n"
        "  Storm Energy (E):  8.42 MJ/ha\n"
        "  Peak 30-min (I30): 42.8 mm/hr\n"
        "  Erosivity (EI30):  360.4 MJ*mm/(ha*hr)"
    )
    ax2.text(
        0.02,
        0.95,
        cli_text,
        va="top",
        ha="left",
        family="monospace",
        fontsize=7.3,
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.6", "facecolor": CODE_BG, "edgecolor": BORDER, "linewidth": 1.1},
    )

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)


def generate_phigi_figure(out_path: Path) -> None:
    months = np.arange(1, 13)
    month_lbls = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    tmax = np.array([2.5, 4.1, 8.8, 14.9, 20.6, 25.4, 28.2, 27.1, 22.8, 16.4, 10.2, 4.8])
    tmin = np.array([-6.2, -5.0, -0.9, 4.2, 9.6, 14.5, 17.5, 16.6, 12.1, 6.2, 1.3, -3.5])
    prcp = np.array([98, 92, 114, 108, 102, 96, 89, 94, 101, 112, 115, 106])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 3.6), dpi=200, gridspec_kw={"width_ratios": [1.05, 1.25]})
    fig.patch.set_facecolor("white")

    # Left: Monthly climatology envelope
    ax1_r = ax1.twinx()
    ax1_r.bar(months, prcp, width=0.58, color="#BCE0F0", edgecolor="#5FA8D3", alpha=0.8, label="Mean Precip (mm)")
    ax1.fill_between(months, tmin, tmax, color="#FCA5A5", alpha=0.25)
    ax1.plot(months, tmax, color="#B91C1C", marker="o", ms=4, lw=1.8, label="Mean Tmax (C)")
    ax1.plot(months, tmin, color="#1D4ED8", marker="s", ms=4, lw=1.8, label="Mean Tmin (C)")
    ax1.set_xticks(months)
    ax1.set_xticklabels(month_lbls, fontsize=7.5)
    ax1.set_ylabel("Temperature (C)", fontsize=8.5, color=TEXT)
    ax1_r.set_ylabel("Monthly Precip (mm)", fontsize=8.5, color="#2A6F97")
    ax1_r.set_ylim(0, 175)
    ax1.set_zorder(ax1_r.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.set_title("Station Climatology Envelope (KMQE)", fontsize=10, fontweight="bold", color=NAVY, pad=8)
    ax1.grid(True, linestyle="--", alpha=0.3)
    ax1.tick_params(labelsize=7.8)
    ax1_r.tick_params(labelsize=7.8)
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax1_r.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="upper left", fontsize=6.9, frameon=True, facecolor="white")

    # Right: PHIGI L0-L6 stacked ladder
    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1)
    ax2.axis("off")
    ax2.set_title("PHIGI 7-Layer Physics-Informed Hierarchy", fontsize=10, fontweight="bold", color=NAVY, pad=8)

    layers = [
        ("L0", "Physical Bounds & Structural Sanity", "No negative rain; Tmin <= Tdew <= Tmax; Rad <= clear-sky", "#0F2A43"),
        ("L1", "Deterministic Physics & Astronomy", "Hargreaves/Bristow-Campbell solar, Magnus Tdew, clear-sky", "#1B4965"),
        ("L2", "Local Weather-Type Regimes (GMM)", "Seeded dry/wet/warm/cold synoptic cluster transitions", "#2A6F97"),
        ("L3", "Daily Coupled Multi-Variable Imputation", "Joint Tmax, Tmin, Rad, Wind, Precip occurrence & depth", TEAL),
        ("L4", "Sub-Daily Storm Disaggregation", "Analog storm profiles preserving exact daily depth & EI30", "#2B7A78"),
        ("L5", "Spatial Donor Conditioning (Pro / Multi-Station)", "IDW + elevation lapse-rate transfer from nearby stations", "#3B82F6"),
        ("L6", "Audit & Conservation Verification", "Imputation-Report.json, gap masks, SHA-256 determinism", "#475569"),
    ]
    row_h = 0.118
    gap = 0.018
    for idx, (code, name, desc, color) in enumerate(layers):
        y = 0.96 - (idx + 1) * row_h - idx * gap
        badge = mpatches.FancyBboxPatch(
            (0.01, y),
            0.095,
            row_h,
            boxstyle="round,pad=0.004,rounding_size=0.012",
            facecolor=color,
            edgecolor="none",
        )
        ax2.add_patch(badge)
        ax2.text(0.058, y + row_h / 2, code, ha="center", va="center", color="white", fontweight="bold", fontsize=8.5)

        card = mpatches.FancyBboxPatch(
            (0.115, y),
            0.875,
            row_h,
            boxstyle="round,pad=0.004,rounding_size=0.012",
            facecolor=LIGHT_BG,
            edgecolor=BORDER,
            linewidth=0.9,
        )
        ax2.add_patch(card)
        ax2.text(0.135, y + row_h * 0.67, name, ha="left", va="center", color=NAVY, fontweight="bold", fontsize=8.0)
        ax2.text(0.135, y + row_h * 0.27, desc, ha="left", va="center", color=SLATE, fontsize=7.0)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=200, facecolor="white")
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

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # consume closing fence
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
            i += 2  # skip separator row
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
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith(">")
                or nxt.startswith("|")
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
    if href == "../Manual.md":
        return f"{GITHUB_BLOB}/Documentation/Manual.md"
    if href.startswith("../../Input/Templates/"):
        return "templates/" + Path(href).name
    if href.startswith("../../"):
        return f"{GITHUB_BLOB}/{href[6:]}"
    return href


def _clean_latex_math(expr: str, for_html: bool) -> str:
    s = expr
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = s.replace(r"\_", "_").replace(r"\times", "×").replace(r"\le", "≤").replace(r"\ge", "≥")
    s = s.replace(r"\tau", "τ").replace(r"\min", "min").replace(r"\max", "max")
    if for_html:
        s = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", s)
        s = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", s)
        s = re.sub(r"\^([0-9a-zA-Z]+)", r"<sup>\1</sup>", s)
        return f"<em>{s}</em>"
    s = re.sub(r"_\{([^}]+)\}", r"_\1", s)
    s = re.sub(r"\^\{([^}]+)\}", r"^\1", s)
    return s.replace("{", "").replace("}", "")


def md_inline_to_html(text: str) -> str:
    # Protect inline code first
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        code_tokens.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"@@CODE{len(code_tokens) - 1}@@"

    s = re.sub(r"`([^`]+)`", _stash_code, text)
    s = html.escape(s)

    # Inline math like $EI_{30}$ or $R^{cs}$
    s = re.sub(r"\$([^$]+)\$", lambda m: _clean_latex_math(m.group(1), for_html=True), s)

    # Links [label](href)
    def _link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = _rewrite_html_href(match.group(2))
        return f'<a href="{href}">{label}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link, s)
    # Bold & italic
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
    s = re.sub(r"\$([^$]+)\$", lambda m: _clean_latex_math(m.group(1), for_html=False), s)
    s = s.replace("\u2192", "->").replace("\u2190", "<-").replace("\u2264", "<=").replace("\u2265", ">=").replace("\u2014", " -- ")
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
# 4. Static Online HTML Site Generator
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
  --muted: #64748b;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  color: var(--text);
  background: var(--bg);
  line-height: 1.65;
}
.layout { display: flex; min-height: 100vh; }
.sidebar {
  width: 280px;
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
  font-size: 1.25rem;
  font-weight: 700;
  color: #ffffff;
  text-decoration: none;
  display: block;
  margin-bottom: 4px;
}
.brand-sub {
  font-size: 0.8rem;
  color: #94a3b8;
  margin-bottom: 20px;
  padding-bottom: 14px;
  border-bottom: 1px solid rgba(255,255,255,0.12);
}
.nav-label {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #94a3b8;
  margin: 14px 0 8px 8px;
}
.nav-list { list-style: none; padding: 0; margin: 0; }
.nav-list li { margin-bottom: 4px; }
.nav-list a {
  display: block;
  padding: 8px 11px;
  border-radius: 6px;
  color: #cbd5e1;
  text-decoration: none;
  font-size: 0.9rem;
  transition: background 0.15s, color 0.15s;
}
.nav-list a:hover { background: rgba(255,255,255,0.1); color: #ffffff; }
.nav-list a.active { background: var(--teal); color: #ffffff; font-weight: 600; }
.sidebar-links {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid rgba(255,255,255,0.12);
  font-size: 0.82rem;
}
.sidebar-links a {
  display: block;
  color: #94a3b8;
  text-decoration: none;
  padding: 4px 8px;
  border-radius: 5px;
}
.sidebar-links a:hover { color: #ffffff; background: rgba(255,255,255,0.08); }
.pdf-btn {
  display: block;
  margin-top: 22px;
  padding: 10px 12px;
  background: rgba(14, 124, 123, 0.25);
  border: 1px solid #2dd4bf;
  color: #f0fdfa;
  text-align: center;
  border-radius: 7px;
  text-decoration: none;
  font-size: 0.86rem;
  font-weight: 600;
}
.pdf-btn:hover { background: var(--teal); }
.content-wrap { flex: 1; padding: 36px 48px 64px; max-width: 980px; margin: 0 auto; }
article {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 36px 44px;
  box-shadow: 0 2px 12px rgba(15, 42, 67, 0.05);
}
h1 {
  color: var(--navy);
  font-size: 1.95rem;
  margin-top: 0;
  padding-bottom: 12px;
  border-bottom: 2px solid var(--teal);
  line-height: 1.25;
}
h2 {
  color: var(--navy);
  font-size: 1.35rem;
  margin-top: 2rem;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}
h3 { color: var(--slate); font-size: 1.08rem; margin-top: 1.5rem; }
a { color: var(--accent); }
a:hover { color: var(--teal); }
code {
  font-family: "Cascadia Code", "Fira Code", Consolas, monospace;
  font-size: 0.88em;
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
  font-size: 0.86rem;
  line-height: 1.5;
  position: relative;
}
pre code { background: transparent; color: inherit; padding: 0; }
.copy-btn {
  position: absolute;
  top: 8px;
  right: 8px;
  background: rgba(255,255,255,0.12);
  color: #e2e8f0;
  border: 1px solid rgba(255,255,255,0.2);
  border-radius: 5px;
  padding: 3px 9px;
  font-size: 0.72rem;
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
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 18px 0;
  font-size: 0.9rem;
}
th, td {
  border: 1px solid var(--border);
  padding: 9px 12px;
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
  margin-top: 8px;
  font-size: 0.84rem;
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
  font-size: 0.9rem;
}
.pager a:hover { border-color: var(--teal); color: var(--teal); }
footer.site-footer {
  margin-top: 28px;
  font-size: 0.8rem;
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


def blocks_to_html(blocks: list[Block], md_filename: str) -> str:
    parts: list[str] = []
    fig_inserted = False
    fig_spec = PAGE_FIGURES.get(md_filename)

    # Strip trailing horizontal rule + Markdown Previous/Next nav line (HTML uses <nav class="pager">)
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
            if b.kind == "h1" and fig_spec and not fig_inserted:
                img_name, caption = fig_spec
                parts.append(
                    f'<figure class="vignette-fig">'
                    f'<img src="assets/{img_name}" alt="{html.escape(caption)}" />'
                    f"<figcaption>{html.escape(caption)}</figcaption>"
                    f"</figure>"
                )
                fig_inserted = True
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
        "index.md": "Hands-on WEPPCLIFF 2.1 online vignettes: installation, WEPP .cli formatting, quality control, PHIGI gap-filling, EI30 erosivity, and GIS workflows.",
        "01-getting-started-and-installation.md": "Install WEPPCLIFF 2.1 Core (Windows, macOS, Linux, air-gap wheelhouse) or WEPPCLIFF Pro standalone Windows installer.",
        "02-your-first-cli-file.md": "Create and verify your first WEPP/CLIGEN .cli file in 5 minutes using the bundled 19-year KMQE weather dataset.",
        "03-preparing-your-own-weather-data.md": "Prepare custom weather station CSVs for WEPPCLIFF: templates, units (W/m² in → Langleys/day .cli), breakpoint vs fixed-interval modes, and top pitfalls.",
        "04-quality-control-and-gap-filling-phigi.md": "Automated meteorological quality control (-qc) and Physics-Informed Hierarchical Gap Imputation (PHIGI L0-L6) with deterministic --seed provenance.",
        "05-erosivity-exports-and-reproducible-jobs.md": "Compute storm EI30 and R-factor erosivity, configure tabular/plot exports, automate batch runs (-mp), and use job.toml configs.",
        "06-commercial-pro-workflows-and-gis.md": "WEPPCLIFF Pro Desktop GUI, automated ASOS/GHCNd/Daymet/PRISM/NLDAS-2 fetching, spatial donor filling, PDF/DOCX QA reports, and RUSLE2/SWAT/GIS exports.",
        "07-troubleshooting-and-faq.md": "Decode WEPPCLIFF errors and exit codes, read the FAQ, and reference the one-page CLI command cheat sheet.",
    }

    written: list[Path] = []
    for idx, (md_name, short_title, _badge) in enumerate(PAGES):
        html_name = md_name[:-3] + ".html"
        desc = page_descriptions.get(md_name, "WEPPCLIFF 2.1 User Guide and Online Vignettes.")
        nav_items = []
        for nav_md, nav_title, _ in PAGES:
            nav_html = nav_md[:-3] + ".html"
            active = ' class="active"' if nav_md == md_name else ""
            nav_items.append(f'<li><a href="{nav_html}"{active}>{html.escape(nav_title)}</a></li>')

        prev_link = ""
        if idx > 0:
            p_md, p_title, _ = PAGES[idx - 1]
            prev_link = f'<a href="{p_md[:-3]}.html">&larr; {html.escape(p_title)}</a>'
        next_link = ""
        if idx < len(PAGES) - 1:
            n_md, n_title, _ = PAGES[idx + 1]
            next_link = f'<a href="{n_md[:-3]}.html">{html.escape(n_title)} &rarr;</a>'

        body_html = blocks_to_html(parsed_pages[md_name], md_name)
        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(short_title)} — WEPPCLIFF 2.1 Vignettes</title>
  <meta name="description" content="{html.escape(desc)}" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{html.escape(short_title)} — WEPPCLIFF 2.1 Vignettes" />
  <meta property="og:description" content="{html.escape(desc)}" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <a class="brand" href="index.html">WEPPCLIFF 2.1</a>
      <div class="brand-sub">Online Vignettes &amp; User Guide</div>
      <div class="nav-label">Vignettes</div>
      <ul class="nav-list">
        {"".join(nav_items)}
      </ul>
      <a class="pdf-btn" href="{PDF_NAME}" download>Download PDF Backup</a>
      <div class="sidebar-links">
        <a href="https://github.com/ryanpmcg/WEPPCLIFF-Python" target="_blank" rel="noopener noreferrer">GitHub Repository &nearr;</a>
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
        WEPPCLIFF 2.1 User Guide &amp; Online Vignettes &bull;
        <a href="https://modelslab.org" target="_blank" rel="noopener noreferrer">MODELS Lab</a> &bull;
        <a href="https://github.com/ryanpmcg/WEPPCLIFF-Python" target="_blank" rel="noopener noreferrer">GitHub</a> &bull;
        &copy; 2020&ndash;2026 Ryan P. McGehee, Ph.D. &bull;
        <a href="{PDF_NAME}">Print-Ready PDF Edition</a>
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
# 5. Pure-Python Print-Ready PDF Typesetter (Matplotlib PdfPages, US Letter)
# ---------------------------------------------------------------------------


class PdfBookBuilder:
    PAGE_W = 612.0  # 8.5 in in pt
    PAGE_H = 792.0  # 11.0 in in pt
    MARGIN_X = 48.0
    TOP_Y = 734.0
    BOTTOM_Y = 52.0
    CONTENT_W = PAGE_W - 2 * MARGIN_X

    def __init__(self, pdf: PdfPages) -> None:
        self.pdf = pdf
        self.page_num = 0
        self.fig: plt.Figure | None = None
        self.ax: plt.Axes | None = None
        self.y = self.TOP_Y
        self.section_label = ""
        self.toc_entries: list[tuple[str, int]] = []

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

        # Running header
        self.ax.text(
            self.MARGIN_X,
            760,
            "WEPPCLIFF 2.1 — Complete User Guide & Vignettes",
            fontsize=7.8,
            color=MUTED,
            va="center",
        )
        self.ax.text(
            self.PAGE_W - self.MARGIN_X,
            760,
            self.section_label,
            fontsize=7.8,
            color=TEAL,
            fontweight="bold",
            ha="right",
            va="center",
        )
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [750, 750], color=BORDER, lw=0.8)

        # Running footer
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [38, 38], color=BORDER, lw=0.8)
        self.ax.text(
            self.MARGIN_X,
            26,
            "Copyright (c) 2020-2026 Ryan P. McGehee, Ph.D.  |  ryanpmcgehee@gmail.com",
            fontsize=7.3,
            color=MUTED,
            va="center",
        )
        self.ax.text(
            self.PAGE_W - self.MARGIN_X,
            26,
            f"Page {self.page_num}",
            fontsize=7.8,
            color=NAVY,
            fontweight="bold",
            ha="right",
            va="center",
        )
        self.y = self.TOP_Y

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < self.BOTTOM_Y:
            self.new_page()

    def draw_cover_page(self, toc_preview: list[tuple[str, str, int]]) -> None:
        fig = plt.figure(figsize=(8.5, 11.0), dpi=150)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, self.PAGE_W)
        ax.set_ylim(0, self.PAGE_H)
        ax.axis("off")
        fig.patch.set_facecolor("white")

        # Top navy banner
        ax.add_patch(mpatches.Rectangle((0, 560), self.PAGE_W, 232, facecolor=NAVY, edgecolor="none"))
        ax.add_patch(mpatches.Rectangle((0, 552), self.PAGE_W, 8, facecolor=TEAL, edgecolor="none"))

        ax.text(48, 738, "OFFICIAL USER GUIDE & ONLINE VIGNETTES (PDF BACKUP)", fontsize=9.5, color="#5EEAD4", fontweight="bold")
        ax.text(48, 686, "WEPPCLIFF 2.1", fontsize=34, color="white", fontweight="bold")
        ax.text(
            48,
            642,
            "Climate Input File Formatter, Quality Control, PHIGI Gap-Filling,\nRainfall Erosivity (EI30), and Commercial GIS Workflows",
            fontsize=12.5,
            color="#E2E8F0",
            linespacing=1.4,
            va="top",
        )
        ax.text(
            48,
            578,
            f"Release v2.1.0   |   Author: Ryan P. McGehee, Ph.D.   |   Generated: {date.today().isoformat()}",
            fontsize=9.0,
            color="#CBD5E1",
        )

        # Quick-start callout box
        ax.add_patch(
            mpatches.FancyBboxPatch(
                (48, 434),
                516,
                92,
                boxstyle="round,pad=4,rounding_size=8",
                facecolor=TIP_BG,
                edgecolor=TEAL,
                linewidth=1.2,
            )
        )
        ax.text(64, 508, "Zero-to-Result Quick Start (5 Minutes)", fontsize=10.5, fontweight="bold", color=NAVY)
        ax.text(
            64,
            490,
            "New to WEPPCLIFF? Start with Vignette 01 to install, then run Vignette 02 on the bundled 19-year KMQE\n"
            "station dataset to produce your first WEPP .cli file, rainfall erosivity summary, and QA report:\n"
            "  weppcliff -d Input -f ASOS_BPT_KMQE.csv -o Output -e Export -qc -id -pm -st -gf phigi -ei -ed 1 -ir --seed 42 -la y",
            fontsize=7.9,
            color=TEXT,
            va="top",
            linespacing=1.55,
            family="sans-serif",
        )

        # Table of Contents
        ax.text(48, 404, "Contents — Seven Progressive Vignettes", fontsize=13, fontweight="bold", color=NAVY)
        ax.plot([48, 564], [394, 394], color=TEAL, lw=1.4)

        cy = 372
        for idx, (title, summary, start_pg) in enumerate(toc_preview, start=1):
            bg = LIGHT_BG if idx % 2 == 1 else "white"
            ax.add_patch(mpatches.Rectangle((48, cy - 28), 516, 36, facecolor=bg, edgecolor=BORDER, lw=0.5))
            ax.text(60, cy - 7, title, fontsize=9.6, fontweight="bold", color=NAVY)
            ax.text(552, cy - 7, f"Page {start_pg}", fontsize=8.8, fontweight="bold", color=TEAL, ha="right")
            ax.text(60, cy - 21, summary, fontsize=8.0, color=SLATE)
            cy -= 40

        # Footer note
        ax.plot([48, 564], [64, 64], color=BORDER, lw=0.8)
        ax.text(
            48,
            46,
            "Online Interactive Edition: Documentation/Vignettes/site/index.html\n"
            "WEPPCLIFF Core (AGPL-3.0-or-later) & WEPPCLIFF Pro (Commercial License)  |  ryanpmcgehee@gmail.com",
            fontsize=8.0,
            color=MUTED,
            va="top",
            linespacing=1.45,
        )

        self.pdf.savefig(fig)
        plt.close(fig)

    def draw_h1(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=48)
        height = len(lines) * 18 + 18
        self.ensure_space(height)
        assert self.ax is not None
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - height + 8), self.CONTENT_W, height - 4, facecolor=NAVY, edgecolor="none")
        )
        ty = self.y - 16
        for ln in lines:
            self.ax.text(self.MARGIN_X + 12, ty, ln, fontsize=13.5, fontweight="bold", color="white", va="center")
            ty -= 18
        self.y -= height + 6

    def draw_h2(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=64)
        height = len(lines) * 14 + 14
        self.ensure_space(height + 54)
        assert self.ax is not None
        self.y -= 6
        for ln in lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=11.0, fontweight="bold", color=NAVY, va="top")
            self.y -= 14
        self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [self.y + 2, self.y + 2], color=TEAL, lw=1.0)
        self.y -= 8

    def draw_h3(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=74)
        self.ensure_space(len(lines) * 12.5 + 16)
        assert self.ax is not None
        self.y -= 4
        for ln in lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=9.6, fontweight="bold", color=SLATE, va="top")
            self.y -= 12.5
        self.y -= 3

    def draw_paragraph(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=94)
        if not lines:
            return
        line_h = 11.1
        for ln in lines:
            self.ensure_space(line_h + 2)
            assert self.ax is not None
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=8.6, color=TEXT, va="top")
            self.y -= line_h
        self.y -= 4

    def draw_quote(self, text: str) -> None:
        clean = md_inline_to_plain(text)
        lines = textwrap.wrap(clean, width=86)
        line_h = 11.0
        box_h = len(lines) * line_h + 12
        self.ensure_space(box_h + 5)
        assert self.ax is not None
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), self.CONTENT_W, box_h, facecolor=TIP_BG, edgecolor="none")
        )
        self.ax.add_patch(
            mpatches.Rectangle((self.MARGIN_X, self.y - box_h), 3.5, box_h, facecolor=TEAL, edgecolor="none")
        )
        ty = self.y - 6
        for ln in lines:
            self.ax.text(self.MARGIN_X + 12, ty, ln, fontsize=8.4, color="#164E63", va="top")
            ty -= line_h
        self.y -= box_h + 6

    def draw_code(self, text: str) -> None:
        raw_lines = text.split("\n")
        wrapped: list[str] = []
        for rl in raw_lines:
            if len(rl) <= 90:
                wrapped.append(rl)
            else:
                wrapped.extend(textwrap.wrap(rl, width=90, break_long_words=True, break_on_hyphens=False))
        line_h = 9.8
        # Chunk very long code blocks across pages if needed
        idx = 0
        while idx < len(wrapped):
            avail = max(40.0, self.y - self.BOTTOM_Y - 14)
            max_lines = max(3, int(avail // line_h))
            chunk = wrapped[idx : idx + max_lines]
            box_h = len(chunk) * line_h + 10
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
                    linewidth=0.7,
                )
            )
            ty = self.y - 5
            for ln in chunk:
                self.ax.text(self.MARGIN_X + 8, ty, ln, fontsize=7.5, family="monospace", color=NAVY, va="top")
                ty -= line_h
            self.y -= box_h + 6
            idx += len(chunk)

    def draw_list(self, items: list[str], ordered: bool) -> None:
        line_h = 10.8
        for idx, item in enumerate(items, start=1):
            prefix = f"{idx}." if ordered else "•"
            clean = md_inline_to_plain(item)
            lines = textwrap.wrap(clean, width=88)
            self.ensure_space(len(lines) * line_h + 3)
            assert self.ax is not None
            self.ax.text(self.MARGIN_X + 6, self.y, prefix, fontsize=8.5, fontweight="bold", color=TEAL, va="top")
            for ln in lines:
                self.ax.text(self.MARGIN_X + 20, self.y, ln, fontsize=8.4, color=TEXT, va="top")
                self.y -= line_h
            self.y -= 2.0
        self.y -= 2.5

    def draw_table(self, rows: list[list[str]]) -> None:
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        norm_rows = [r + [""] * (ncols - len(r)) for r in rows]

        # Proportional column widths based on max text length (clamped)
        max_lens = [
            max(8, min(42, max(len(md_inline_to_plain(r[c])) for r in norm_rows)))
            for c in range(ncols)
        ]
        total = float(sum(max_lens))
        col_w = [self.CONTENT_W * (ml / total) for ml in max_lens]
        # Enforce minimum readable column width of 52 pt
        min_w = 52.0
        if any(w < min_w for w in col_w):
            col_w = [max(min_w, w) for w in col_w]
            scale = self.CONTENT_W / sum(col_w)
            col_w = [w * scale for w in col_w]

        def _wrap_row(row: list[str]) -> tuple[list[list[str]], float]:
            cells: list[list[str]] = []
            max_lines = 1
            for c_idx, cell in enumerate(row):
                char_cap = max(9, int((col_w[c_idx] - 8) / 4.4))
                wrapped = textwrap.wrap(md_inline_to_plain(cell), width=char_cap) or [""]
                cells.append(wrapped)
                max_lines = max(max_lines, len(wrapped))
            return cells, max_lines * 10.2 + 8.0

        header_cells, header_h = _wrap_row(norm_rows[0])

        def _draw_row(cells: list[list[str]], row_h: float, is_header: bool, shaded: bool) -> None:
            assert self.ax is not None
            x = self.MARGIN_X
            bg = NAVY if is_header else (LIGHT_BG if shaded else "white")
            fg = "white" if is_header else TEXT
            for c_idx, lines in enumerate(cells):
                w = col_w[c_idx]
                self.ax.add_patch(
                    mpatches.Rectangle((x, self.y - row_h), w, row_h, facecolor=bg, edgecolor=BORDER, lw=0.55)
                )
                ty = self.y - 4.5
                for ln in lines:
                    self.ax.text(
                        x + 4,
                        ty,
                        ln,
                        fontsize=7.7 if not is_header else 7.9,
                        fontweight="bold" if is_header else "normal",
                        color=fg,
                        va="top",
                    )
                    ty -= 10.2
                x += w
            self.y -= row_h

        self.ensure_space(header_h + 24)
        _draw_row(header_cells, header_h, is_header=True, shaded=False)

        for r_idx, row in enumerate(norm_rows[1:], start=1):
            cells, row_h = _wrap_row(row)
            if self.y - row_h < self.BOTTOM_Y:
                self.new_page()
                _draw_row(header_cells, header_h, is_header=True, shaded=False)
            _draw_row(cells, row_h, is_header=False, shaded=(r_idx % 2 == 0))
        self.y -= 8

    def draw_figure(self, img_path: Path, caption: str) -> None:
        img = mpimg.imread(str(img_path))
        h_px, w_px = img.shape[:2]
        aspect = h_px / float(w_px)
        draw_w = self.CONTENT_W
        draw_h = draw_w * aspect
        cap_lines = textwrap.wrap(caption, width=92)
        total_h = draw_h + len(cap_lines) * 10.5 + 16
        self.ensure_space(total_h)
        assert self.ax is not None
        assert self.fig is not None

        # Place image using figure-normalized coordinates
        left = self.MARGIN_X / self.PAGE_W
        bottom = (self.y - draw_h) / self.PAGE_H
        width = draw_w / self.PAGE_W
        height = draw_h / self.PAGE_H
        img_ax = self.fig.add_axes([left, bottom, width, height])
        img_ax.imshow(img)
        img_ax.axis("off")

        self.y -= draw_h + 4
        for ln in cap_lines:
            self.ax.text(self.MARGIN_X, self.y, ln, fontsize=7.8, style="italic", color=MUTED, va="top")
            self.y -= 10.5
        self.y -= 8

    def draw_blocks(self, blocks: list[Block], md_name: str) -> None:
        fig_spec = PAGE_FIGURES.get(md_name)
        fig_inserted = False
        trimmed = list(blocks)
        while trimmed and _is_md_nav_footer(trimmed[-1]):
            trimmed.pop()
        if trimmed and trimmed[-1].kind == "hr":
            trimmed.pop()
        for b in trimmed:
            if b.kind == "h1":
                self.draw_h1(b.text)
                if fig_spec and not fig_inserted:
                    img_file, caption = fig_spec
                    self.draw_figure(ASSETS_DIR / img_file, caption)
                    fig_inserted = True
            elif b.kind == "h2":
                self.draw_h2(b.text)
            elif b.kind == "h3":
                self.draw_h3(b.text)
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
                self.ensure_space(10)
                assert self.ax is not None
                self.ax.plot([self.MARGIN_X, self.PAGE_W - self.MARGIN_X], [self.y - 3, self.y - 3], color=BORDER, lw=0.7)
                self.y -= 10

    def close(self) -> None:
        self._finish_page()


def build_pdf_backup(parsed_pages: dict[str, list[Block]], out_pdf: Path) -> int:
    toc_meta = [
        ("Vignette 01 — Getting Started & Installation", "What WEPPCLIFF does; Windows/macOS/Linux, offline wheelhouse, and Pro installer setup"),
        ("Vignette 02 — Your First WEPP .cli File (5-Min Walkthrough)", "Running the bundled 19-year KMQE dataset, output directory tour, and reading .cli files"),
        ("Vignette 03 — Preparing Your Own Weather Data", "CSV column schema, minimal templates, units (W/m² in → Langleys/day .cli), breakpoint vs. interval, top 7 pitfalls"),
        ("Vignette 04 — Quality Control & PHIGI Gap-Filling", "QC filter suite (-qc), engine comparison, PHIGI L0-L6 hierarchy, --seed determinism & Imputation-Report.json"),
        ("Vignette 05 — Erosivity, Exports & Reproducible Batch Runs", "Storm separation & EI30/R-factor (-ei), -ed exports, job.toml configs, parallel -mp, .cli as input"),
        ("Vignette 06 — Commercial Pro Workflows & GIS Integration", "Desktop GUI Workbench, cloud fetchers, preflight checks, spatial donors, PDF/DOCX reports, RUSLE2/SWAT/GIS"),
        ("Vignette 07 — Troubleshooting, Exit Codes & FAQ", "Decoded errors, exit code table, Southern Hemisphere & missing-solar FAQ, one-page CLI cheat sheet"),
    ]
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    # Pass 1: measure exact starting page numbers for each vignette
    start_pages: list[int] = []
    tmp_pdf = out_pdf.with_suffix(".tmp.pdf")
    with PdfPages(tmp_pdf) as pdf_measure:
        m_builder = PdfBookBuilder(pdf_measure)
        for md_name, _short_title, badge in PAGES[1:]:
            m_builder.new_page(section_label=badge)
            start_pages.append(m_builder.page_num)
            m_builder.draw_blocks(parsed_pages[md_name], md_name)
        m_builder.close()
    tmp_pdf.unlink(missing_ok=True)

    toc_preview = [(title, desc, pg) for (title, desc), pg in zip(toc_meta, start_pages, strict=True)]
    # Pass 2: final render with accurate TOC page numbers
    with PdfPages(out_pdf) as pdf:
        builder = PdfBookBuilder(pdf)
        builder.draw_cover_page(toc_preview)
        for md_name, _short_title, badge in PAGES[1:]:
            builder.new_page(section_label=badge)
            builder.draw_blocks(parsed_pages[md_name], md_name)
        builder.close()
        total_pages = builder.page_num + 1  # cover + body pages
    return total_pages


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating visual figures...")
    generate_workflow_figure(ASSETS_DIR / "workflow_pipeline.png")
    generate_hyetograph_figure(ASSETS_DIR / "storm_hyetograph.png")
    generate_phigi_figure(ASSETS_DIR / "phigi_climatology.png")

    parsed_pages: dict[str, list[Block]] = {}
    for md_name, _, _ in PAGES:
        src = VIGNETTES_DIR / md_name
        parsed_pages[md_name] = parse_markdown(src.read_text(encoding="utf-8"))

    print("Building online HTML vignette portal...")
    html_files = build_html_site(parsed_pages)
    print(f"  Generated {len(html_files)} HTML pages in {SITE_DIR}")

    print("Building print-ready PDF backup...")
    total_pages = build_pdf_backup(parsed_pages, PRIMARY_PDF)
    pdf_kb = PRIMARY_PDF.stat().st_size / 1024.0
    print(f"  Generated {PRIMARY_PDF} ({total_pages} pages, {pdf_kb:.1f} KB)")

    # Mirror PDF to web site folder, Ryan's home folder, and Pro docs folder
    mirror_targets = [
        SITE_DIR / PDF_NAME,
        Path(r"C:\Users\Ryan") / PDF_NAME,
        Path(r"C:\Tools\WEPPCLIFF\pro\docs") / PDF_NAME,
    ]
    for dst in mirror_targets:
        if dst.parent.exists():
            shutil.copy2(PRIMARY_PDF, dst)
            print(f"  Copied PDF backup -> {dst}")


if __name__ == "__main__":
    main()
