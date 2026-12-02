"""Build the static GitHub Pages portal bundle for BiasAperture."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_SRC = REPO_ROOT / "site"
RESEARCH_DIR = REPO_ROOT / "docs" / "research"
STUDIO_HTML = REPO_ROOT / "BiasAperture_Audit_Studio.html"
DEFAULT_OUT = REPO_ROOT / "dist" / "site"

CANONICAL_SAMPLE_CSV_FILES = (
    "reference_audit_records.csv",
    "records_resnet50.csv",
    "records_vitb16_gc1.csv",
    "records_vitb16_gc2.csv",
    "records_siglip.csv",
)

FORBIDDEN_CDN_TOKENS = (
    "https://fonts.googleapis.com",
    "http://fonts.googleapis.com",
    "<script src=",
    '<link rel="stylesheet" href="http',
    '<img src="http',
    "@import url(http",
    "@import url('http",
    '@import url("http',
)


def validate_zero_cdn(html_path: Path) -> None:
    """Assert that a built HTML file obeys the R-015 zero-CDN contract."""
    content = html_path.read_text(encoding="utf-8")
    lower = content.lower()
    for token in FORBIDDEN_CDN_TOKENS:
        if token in lower:
            raise ValueError(
                f"Forbidden external CDN reference {token!r} found in {html_path}"
            )


def build_site(output_dir: Path | None = None) -> Path:
    """Build the deployable static site bundle and validate zero-CDN rules."""
    target = (output_dir or DEFAULT_OUT).resolve()
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    required_files = ("index.html", "install.ps1", "install.sh")
    for filename in required_files:
        src_file = SITE_SRC / filename
        if not src_file.is_file():
            raise FileNotFoundError(f"Required portal asset missing: {src_file}")
        shutil.copy2(src_file, target / filename)

    if not STUDIO_HTML.is_file():
        raise FileNotFoundError(f"Standalone studio HTML missing: {STUDIO_HTML}")
    shutil.copy2(STUDIO_HTML, target / "studio.html")

    samples_dir = target / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    for csv_name in CANONICAL_SAMPLE_CSV_FILES:
        src_csv = RESEARCH_DIR / csv_name
        if not src_csv.is_file():
            raise FileNotFoundError(f"Canonical sample CSV missing: {src_csv}")
        shutil.copy2(src_csv, samples_dir / csv_name)

    # Disable Jekyll processing so .ps1/.sh/dot-assets serve verbatim on GitHub Pages.
    (target / ".nojekyll").write_text("", encoding="utf-8")

    validate_zero_cdn(target / "index.html")
    validate_zero_cdn(target / "studio.html")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build BiasAperture static download & Audit Studio portal."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUT,
        help="Destination directory for built static site (default: dist/site).",
    )
    args = parser.parse_args(argv)
    out = build_site(args.output)
    print(f"Built BiasAperture web portal at: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
