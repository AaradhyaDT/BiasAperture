"""Autonomous compliance report reconciler and self-healing engine.

Audits pre-compiled and dynamic HTML/PDF compliance dossiers for factual,
visual, and structural integrity, and automatically heals/regenerates them
when templates, metadata, or metrics drift. Built entirely on standard library
dependencies (zero third-party HTML parser dependencies).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

from bias_aperture.report.reconciliation_extraction import (
    extract_metrics_and_context_from_html,
)
from bias_aperture.report.reconciliation_support import (
    ReconciliationIssue,
    ReconciliationSummary,
    _convert_pdf,
    count_pdf_pages,
)

logger = logging.getLogger(__name__)

__all__ = [
    "ReconciliationIssue",
    "ReconciliationSummary",
    "ReportReconciler",
    "count_pdf_pages",
    "extract_metrics_and_context_from_html",
]


class ReportReconciler:
    """Audits and self-heals compliance reports across HTML and PDF formats."""

    def __init__(self, report_dir: Path | str | None = None) -> None:
        if report_dir is None:
            self.report_dir = Path("report")
        else:
            self.report_dir = Path(report_dir)

    @classmethod
    def audit_dossiers(
        cls, report_dir: Path | str | None = None
    ) -> list[ReconciliationIssue]:
        """Audit HTML and companion PDF reports in report_dir against invariants."""
        target_dir = Path(report_dir) if report_dir is not None else Path("report")
        issues: list[ReconciliationIssue] = []
        if not target_dir.exists():
            return [
                ReconciliationIssue(
                    str(target_dir), "MISSING_DIR", f"Directory not found: {target_dir}"
                )
            ]

        html_files = sorted(target_dir.glob("*.html"))
        if not html_files:
            return [
                ReconciliationIssue(
                    str(target_dir),
                    "NO_REPORTS",
                    f"No HTML reports found in: {target_dir}",
                )
            ]

        for html_path in html_files:
            if html_path.name.startswith(
                (
                    "test_",
                    "tmp_",
                    "audit_report_custom",
                    "audit_report_fairface",
                    "demo_",
                )
            ):
                continue
            name = html_path.name
            try:
                html_text = html_path.read_text(encoding="utf-8")
            except Exception as exc:
                issues.append(
                    ReconciliationIssue(
                        name, "READ_ERROR", f"Could not read HTML: {exc}"
                    )
                )
                continue

            # 1. Companion PDF Exists, fresh, and not empty
            pdf_path = html_path.with_suffix(".pdf")
            if not pdf_path.exists():
                issues.append(
                    ReconciliationIssue(
                        name, "MISSING_PDF", f"Missing companion PDF: {pdf_path.name}"
                    )
                )
            elif pdf_path.stat().st_size < 1000:
                issues.append(
                    ReconciliationIssue(
                        name,
                        "CORRUPT_PDF",
                        f"PDF is abnormally small ({pdf_path.stat().st_size} bytes)",
                    )
                )
            else:
                # A detailed report can legitimately exceed eight pages.
                pages = count_pdf_pages(pdf_path)
                if pages < 1:
                    issues.append(
                        ReconciliationIssue(
                            name,
                            "CORRUPT_PDF",
                            "No PDF page objects found",
                        )
                    )

            context = extract_metrics_and_context_from_html(html_path)
            if context is None:
                issues.append(
                    ReconciliationIssue(
                        name,
                        "MISSING_EVIDENCE",
                        "Lossless evidence is missing or invalid; regenerate from "
                        "source records or archive this historical report.",
                    )
                )
            else:
                from bias_aperture.report.generator import HTMLReportGenerator

                if HTMLReportGenerator().generate(context).strip() != html_text.strip():
                    issues.append(
                        ReconciliationIssue(
                            name,
                            "RENDER_DRIFT",
                            "Displayed report differs from its evidence/current "
                            "template.",
                        )
                    )
            sidecar = pdf_path.with_suffix(".pdf.provenance.json")
            try:
                identity = json.loads(sidecar.read_text(encoding="utf-8"))
                if (
                    identity.get("version") != 1
                    or identity.get("html_sha256")
                    != hashlib.sha256(html_path.read_bytes()).hexdigest()
                    or identity.get("pdf_sha256")
                    != hashlib.sha256(pdf_path.read_bytes()).hexdigest()
                ):
                    raise ValueError("HTML/PDF hashes do not match")
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                issues.append(
                    ReconciliationIssue(
                        name,
                        "UNVERIFIED_PDF_PAIR",
                        f"Cannot verify paired export identity: {exc}",
                    )
                )

            # 2. Strict R-015 Offline Contract (Zero external network resources)
            external_scripts = re.findall(
                r'<script[^>]+src=["\'](http[s]?://[^"\']+)["\']', html_text, re.I
            )
            external_links = re.findall(
                r'<link[^>]+href=["\'](http[s]?://[^"\']+)["\']', html_text, re.I
            )
            external_images = re.findall(
                r'<img[^>]+src=["\'](http[s]?://[^"\']+)["\']', html_text, re.I
            )
            external_fonts = re.findall(
                r'@import\s+url\(["\']?(http[s]?://[^"\'\)]+)["\']?\)', html_text, re.I
            )

            if external_scripts or external_links or external_images or external_fonts:
                total_ext = (
                    len(external_scripts)
                    + len(external_links)
                    + len(external_images)
                    + len(external_fonts)
                )
                issues.append(
                    ReconciliationIssue(
                        name,
                        "OFFLINE_BREACH",
                        "Violates R-015 Offline Contract: "
                        f"{total_ext} external network references found",
                    )
                )

            # 3. Factual & Data Integrity Invariants
            # Check for raw NaN / undefined / None leaked into HTML text
            if re.search(r">\s*(?:NaN|undefined|None)\s*<", html_text, re.I):
                issues.append(
                    ReconciliationIssue(
                        name,
                        "RAW_NAN_OR_NONE",
                        "Raw 'NaN', 'undefined', or 'None' rendered in text",
                    )
                )

            # Check for duplicate dataset name suffix e.g. (N=10954) (N=10954)
            if re.search(r"\(N=\d+\)\s*\(N=\d+\)", html_text):
                issues.append(
                    ReconciliationIssue(
                        name,
                        "DUPLICATE_N_LABEL",
                        "Duplicate (N=XXXX) dataset size label in header",
                    )
                )

            # Check that Section 3 explainability is not duplicated 30+ times
            h3_shap_count = len(re.findall(r"Flagged Disparity:\s*<code>", html_text))
            if h3_shap_count > 5:
                issues.append(
                    ReconciliationIssue(
                        name,
                        "EXPLAINABILITY_DUPLICATION",
                        f"Explainer rendered {h3_shap_count} duplicate blocks; "
                        "should be unified in Section 3",
                    )
                )

            # Presentation wording may change; the findings section is the contract.
            if not re.search(
                r'<(?:section|div)\b[^>]*class="[^"]*\bplain-narrative-card\b',
                html_text,
            ):
                issues.append(
                    ReconciliationIssue(
                        name,
                        "MISSING_PLAIN_LANGUAGE_SUMMARY",
                        "Report is missing plain-language executive translation card",
                    )
                )

        return issues

    @classmethod
    def extract_metrics_and_context_from_html(cls, html_path: Path) -> Any | None:
        """Compatibility delegate to the report-context HTML extractor."""
        return extract_metrics_and_context_from_html(html_path)

    def heal_dossiers(
        self, predictions_csv: Path | None = None
    ) -> ReconciliationSummary:
        """Instance method delegating to heal_all on self.report_dir."""
        return self.heal_all(self.report_dir, predictions_csv=predictions_csv)

    @classmethod
    def heal_all(
        cls,
        report_dir: Path | str | None = None,
        predictions_csv: Path | None = None,
    ) -> ReconciliationSummary:
        """Self-heal all reports in report_dir: regenerate HTML, re-export PDFs."""
        target_dir = Path(report_dir) if report_dir is not None else Path("report")
        from bias_aperture.report.generator import HTMLReportGenerator

        if predictions_csv is not None:
            logger.info(
                "Healing re-renders retained evidence; use the audit pipeline "
                "to recompute predictions-file statistics."
            )
        healed: list[str] = []
        export_issues: list[ReconciliationIssue] = []
        scanned_count = 0
        html_files = sorted(target_dir.glob("*.html")) if target_dir.is_dir() else []
        for html_path in html_files:
            if html_path.name.startswith(
                (
                    "test_",
                    "tmp_",
                    "audit_report_custom",
                    "audit_report_fairface",
                    "demo_",
                )
            ):
                continue
            scanned_count += 1
            name = html_path.name
            context = cls.extract_metrics_and_context_from_html(html_path)
            if context is None:
                logger.warning(
                    "Refusing legacy report healing for %s: "
                    "source regeneration required.",
                    name,
                )
                continue
            try:
                HTMLReportGenerator().save(context, html_path)
                pdf_path = html_path.with_suffix(".pdf")
                _convert_pdf(html_path, pdf_path)
                cls._refresh_manifest(html_path, pdf_path)
            except Exception as exc:
                logger.error("Failed to render/export %s: %s", name, exc)
                export_issues.append(
                    ReconciliationIssue(name, "EXPORT_FAILED", str(exc))
                )
            else:
                healed.append(name)

        # Run final audit
        issues = export_issues + cls.audit_dossiers(target_dir)
        return ReconciliationSummary(
            total_scanned=scanned_count,
            clean_count=max(0, scanned_count - len({i.report_name for i in issues})),
            issues=issues,
            healed_reports=healed,
        )

    @staticmethod
    def _refresh_manifest(html_path: Path, pdf_path: Path) -> None:
        """Keep sibling .manifest.json output hashes synchronized after healing."""
        manifest_path = html_path.with_suffix(".manifest.json")
        if not manifest_path.is_file():
            return
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return
        outputs = data.get("outputs")
        if not isinstance(outputs, dict):
            return
        prov_path = pdf_path.with_suffix(".pdf.provenance.json")
        candidates = {
            html_path.name: html_path,
            pdf_path.name: pdf_path,
            prov_path.name: prov_path,
        }
        updated = False
        for key, meta in outputs.items():
            if not isinstance(meta, dict):
                continue
            target = candidates.get(Path(key).name)
            if target is not None and target.is_file():
                meta["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
                meta["bytes"] = target.stat().st_size
                updated = True
        if updated:
            manifest_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
