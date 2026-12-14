"""Automated verification for WEPPCLIFF 2.1 online vignettes, HTML portal, and PDF backup."""

from __future__ import annotations

import csv
import functools
import hashlib
import http.server
import re
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VIGNETTES_DIR = REPO_ROOT / "Documentation" / "Vignettes"
SITE_DIR = VIGNETTES_DIR / "site"
PDF_NAME = "WEPPCLIFF-2.1-User-Guide-and-Vignettes.pdf"
PRIMARY_PDF = REPO_ROOT / "Documentation" / PDF_NAME
ALL_PDF_NAMES = [
    "WEPPCLIFF-2.1-Installer-Quick-Start-Guide.pdf",
    "WEPPCLIFF-2.1-User-Guide.pdf",
    "WEPPCLIFF-2.1-Technical-Documentation.pdf",
    "WEPPCLIFF-2.1-Tutorial-Guide.pdf",
    PDF_NAME,
]

EXPECTED_PAGES = [
    "index.html",
    "installer-quick-start.html",
    "user-guide.html",
    "technical-documentation.html",
    "tutorial-guide.html",
    "01-getting-started-and-installation.html",
    "02-your-first-cli-file.html",
    "03-preparing-your-own-weather-data.html",
    "04-quality-control-and-gap-filling-phigi.html",
    "05-erosivity-exports-and-reproducible-jobs.html",
    "06-commercial-pro-workflows-and-gis.html",
    "07-troubleshooting-and-faq.html",
]


@pytest.fixture(scope="module")
def local_site_url():
    """Serve Documentation/Vignettes/site over a real local HTTP server."""

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    handler = functools.partial(QuietHandler, directory=str(SITE_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_markdown_vignettes_and_nojekyll_present() -> None:
    for html_name in EXPECTED_PAGES:
        md_path = VIGNETTES_DIR / (html_name[:-5] + ".md")
        assert md_path.exists(), f"Missing source vignette: {md_path}"
        assert md_path.stat().st_size > 1000, f"Vignette unexpectedly small: {md_path}"
    assert (SITE_DIR / ".nojekyll").exists(), ".nojekyll required for GitHub Pages"


def test_http_all_pages_links_assets_and_clean_markup(local_site_url: str) -> None:
    checked_assets: set[str] = set()
    raw_latex_pattern = re.compile(r"\\text\{|\\times|\\tau|\\le\b|\\ge\b|\\phi\b|\\alpha\b|\\frac\{|\$\$")

    for page in EXPECTED_PAGES:
        url = f"{local_site_url}/{page}"
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            assert "text/html" in resp.headers.get("Content-Type", "")
            body = resp.read().decode("utf-8")

        assert '<meta name="description"' in body
        assert '<meta property="og:title"' in body
        assert "https://modelslab.org" in body
        assert "https://github.com/ryanpmcg/WEPPCLIFF-Python" in body
        assert PDF_NAME in body
        assert "```" not in body, f"Unrendered code fence found in {page}"
        assert not raw_latex_pattern.search(body), f"Raw LaTeX leaked into {page}"

        for match in re.finditer(r'(?:href|src)="([^"]+)"', body):
            target = match.group(1)
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            if target in checked_assets:
                continue
            checked_assets.add(target)
            asset_url = f"{local_site_url}/{target}"
            with urllib.request.urlopen(asset_url, timeout=5) as aresp:
                assert aresp.status == 200, f"Broken asset {target} referenced from {page}"
                data = aresp.read()
                if target.endswith(".png"):
                    assert data.startswith(b"\x89PNG"), f"Invalid PNG: {target}"
                elif target.endswith(".pdf"):
                    assert data.startswith(b"%PDF-"), f"Invalid PDF: {target}"
                    assert len(data) > 40_000


def test_pdf_backup_matches_site_copy_sha256() -> None:
    for pdf_name in ALL_PDF_NAMES:
        doc_pdf = REPO_ROOT / "Documentation" / pdf_name
        site_pdf = SITE_DIR / pdf_name
        assert doc_pdf.exists(), f"Missing primary PDF: {doc_pdf}"
        assert site_pdf.exists(), f"Missing site PDF mirror: {site_pdf}"
        assert hashlib.sha256(doc_pdf.read_bytes()).hexdigest() == hashlib.sha256(site_pdf.read_bytes()).hexdigest()


def test_all_doc_fonts_at_least_11pt() -> None:
    """Enforce strict >= 11.0 pt font floor across HTML CSS, figures, and PDF builder."""
    script_src = (REPO_ROOT / "Development" / "scripts" / "build_vignettes_docs.py").read_text(encoding="utf-8")
    for m in re.finditer(r"(?:fontsize|labelsize)\s*=\s*([0-9]+(?:\.[0-9]+)?)", script_src):
        val = float(m.group(1))
        assert val >= 11.0, f"Font size {val} pt < 11.0 pt in build_vignettes_docs.py: {m.group(0)}"
    for m in re.finditer(r"set_fontsize\(\s*([0-9]+(?:\.[0-9]+)?)\s*\)", script_src):
        val = float(m.group(1))
        assert val >= 11.0, f"Table font size {val} pt < 11.0 pt in build_vignettes_docs.py: {m.group(0)}"

    css_src = (SITE_DIR / "style.css").read_text(encoding="utf-8")
    for m in re.finditer(r"font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)(rem|em|px|pt)", css_src):
        num = float(m.group(1))
        unit = m.group(2)
        if unit == "rem":
            pt = num * 12.0  # 1rem = 16px = 12pt
        elif unit == "em":
            pt = num * 11.4  # nested inside >= 0.95rem parent
        elif unit == "px":
            pt = num * 0.75
        else:
            pt = num
        assert pt >= 11.0, f"CSS font-size {m.group(0)} evaluates to {pt:.2f} pt < 11.0 pt"


def test_bundled_csv_templates_match_vignette_schema() -> None:
    required = {
        "DT_1",
        "PRECIP",
        "DT_3",
        "MAX_TEMP",
        "MIN_TEMP",
        "SO_RAD",
        "W_VEL",
        "W_DIR",
        "DP_TEMP",
        "STATION",
        "LAT",
        "LON",
        "ELEV",
    }
    for name in ("template_breakpoint.csv", "template_daily.csv"):
        path = SITE_DIR / "templates" / name
        assert path.exists(), f"Template missing from web portal: {path}"
        with path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            assert required.issubset(set(reader.fieldnames or []))


def test_documented_cli_flags_and_version_command() -> None:
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "weppcliff.py"), "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "WEPPCLIFF 2.1" in res.stdout

    # Verify Vignette 02, 05, and 07 documented CLI invocations parse cleanly
    sys.path.insert(0, str(REPO_ROOT))
    from Source.args import parse_args

    cfg = parse_args(
        [
            "-d",
            "Input",
            "-f",
            "ASOS_BPT_KMQE.csv",
            "-o",
            "Output",
            "-e",
            "Export",
            "-qc",
            "-id",
            "-pm",
            "-st",
            "-gf",
            "phigi",
            "-ei",
            "-ed",
            "1",
            "-ir",
            "--seed",
            "42",
            "-la",
            "y",
        ]
    )
    assert cfg.gf == "phigi"
    assert cfg.seed == 42
    assert cfg.qc == "t"
    assert cfg.ei == "t"

    # Vignette 07 English + fixed-interval & daily-only invocations
    cfg_en = parse_args(
        ["-d", "Input", "-f", "STATION.csv", "-o", "Output", "-u", "e", "-pi", "15", "-qc", "-id", "-pm", "-st", "-gf", "phigi", "-la", "y"]
    )
    assert cfg_en.u == "e"
    assert cfg_en.pi == "15"

    cfg_daily = parse_args(
        ["-d", "Input", "-f", "DAILY.csv", "-o", "Output", "-bf", "0", "-qc", "-id", "-pm", "-gf", "phigi", "-la", "y"]
    )
    assert str(cfg_daily.bf) == "0"


def test_github_pages_workflow_present_and_consistent() -> None:
    wf = REPO_ROOT / ".github" / "workflows" / "docs.yml"
    assert wf.exists()
    text = wf.read_text(encoding="utf-8")
    assert "Development/scripts/build_vignettes_docs.py" in text
    assert "Documentation/Vignettes/site" in text
    assert "actions/deploy-pages@v4" in text
