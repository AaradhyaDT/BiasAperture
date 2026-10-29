"""Render the verified numerical artifact without recovering values from HTML."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bias_aperture.report.generator import HTMLReportGenerator  # noqa: E402
from bias_aperture.report.reconciliation_extraction import (  # noqa: E402
    context_from_evidence,
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_payload(path: Path) -> dict:
    """Reject evidence changed after its numerical manifest was written."""
    manifest_path = path.with_name("reference_audit_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    identity = manifest["outputs"][path.name]
    if digest(path) != identity["sha256"]:
        raise ValueError("Reference evidence hash does not match its manifest")
    return json.loads(path.read_text(encoding="utf-8"))


def render(evidence: Path, output: Path, include_pdf: bool = True) -> Path:
    context = context_from_evidence(verified_payload(evidence))
    html = HTMLReportGenerator().save(context, output)
    files = [html]
    if include_pdf:
        pdf = html.with_suffix(".pdf")
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/export_report_pdf.py"),
                str(html),
                str(pdf),
            ],
            cwd=ROOT,
            check=True,
            timeout=90,
        )
        files.extend([pdf, pdf.with_suffix(".pdf.provenance.json")])
    outputs = {}
    for path in files:
        try:
            name = path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            name = path.name
        outputs[name] = {"sha256": digest(path), "bytes": path.stat().st_size}
    manifest = {
        "version": 1,
        "evidence_sha256": digest(evidence),
        "numerical_manifest_sha256": digest(
            evidence.with_name("reference_audit_manifest.json")
        ),
        "scope": "numerical reference audit; historical checkpoint lineage unverified",
        "outputs": outputs,
    }
    html.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return html


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence",
        type=Path,
        default=ROOT / "docs/research/reference_audit_evidence.json",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "report/audit_report_val_resnet_race.html"
    )
    parser.add_argument("--format", choices=("html", "both"), default="both")
    args = parser.parse_args()
    print(render(args.evidence, args.output, args.format == "both"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
