"""Unit tests for ReportReconciler and self-healing report engine."""

from __future__ import annotations

from pathlib import Path

from bias_aperture.report.metadata_registry import ModelMetadataRegistry
from bias_aperture.report.reconciler import (
    ReconciliationSummary,
    ReportReconciler,
)


def test_metadata_registry_known_models():
    """Verify ModelMetadataRegistry auto-resolves known architecture metadata."""
    resnet34 = ModelMetadataRegistry.resolve(
        "FairFace ResNet-34 Multi-Task Classifier", "race"
    )
    assert resnet34.parameters == "21.3 Million"
    assert "ResNet-34" in resnet34.architecture
    assert "Kärkkäinen" in resnet34.citation

    resnet50 = ModelMetadataRegistry.resolve(
        "ResNet-50 Gender Classifier (crangana/trained-gender)", "race"
    )
    assert resnet50.parameters == "25.6 Million"
    assert "ResNet-50" in resnet50.architecture

    mobilenet = ModelMetadataRegistry.resolve(
        "MobileNetV2 0.35 Rep Gender Classifier (Seeed SSCMA)", "race"
    )
    assert mobilenet.parameters == "3.5 Million"
    assert "MobileNetV2" in mobilenet.architecture

    vit = ModelMetadataRegistry.resolve(
        "HuggingFace ViT-B/16 Gender Classifier", "race"
    )
    assert vit.parameters == "85.8 Million"
    assert "ViT-B/16" in vit.architecture

    gc2 = ModelMetadataRegistry.resolve("ViT-B/16 gc-2", "race")
    assert gc2.parameters == "85.8 Million"
    assert "gc-2" in gc2.name

    gc1 = ModelMetadataRegistry.resolve("ViT-B/16 gc-1", "race")
    assert gc1.parameters == "85.8 Million"
    assert "Historical MobileNetV2" not in gc1.name


def test_metadata_registry_unknown_model_fallback():
    """Verify unindexed models dynamically construct transparent descriptions."""
    unknown = ModelMetadataRegistry.resolve("CustomDeepNet-X99", "gender")
    assert "CustomDeepNet-X99" in unknown.name
    assert "Diagnostic" in unknown.intended_use
    assert "Custom Facial Analysis Model" in unknown.architecture


def test_reconciler_audit_detects_missing_directory(tmp_path: Path):
    """Verify ReportReconciler reports missing directories gracefully."""
    non_existent = tmp_path / "does_not_exist"
    issues = ReportReconciler.audit_dossiers(non_existent)
    assert len(issues) == 1
    assert issues[0].issue_type == "MISSING_DIR"


def test_reconciler_audit_detects_empty_directory(tmp_path: Path):
    """Verify ReportReconciler reports directories with no HTML files."""
    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    issues = ReportReconciler.audit_dossiers(empty_dir)
    assert len(issues) == 1
    assert issues[0].issue_type == "NO_REPORTS"


def test_reconciler_audit_clean_on_live_reports():
    """Verify all 5 pre-compiled dossiers in report/ pass deterministic audit."""
    reconciler = ReportReconciler(Path("report"))
    issues = reconciler.audit_dossiers()
    assert issues == [], (
        f"Expected 0 audit issues, got {len(issues)}: {[i.message for i in issues]}"
    )


def test_reconciler_summary_properties():
    """Verify ReconciliationSummary property aliases function correctly."""
    summary = ReconciliationSummary(
        total_scanned=5,
        clean_count=5,
        issues=[],
        healed_reports=["rep1.html", "rep2.html"],
    )
    assert summary.scanned_count == 5
    assert summary.healed_count == 2
    assert summary.is_clean is True


def test_reconciler_refresh_manifest_updates_hashes(tmp_path: Path):
    """Verify _refresh_manifest keeps sibling .manifest.json hashes synchronized."""
    import hashlib
    import json

    html_p = tmp_path / "audit_report_val_test_race.html"
    pdf_p = tmp_path / "audit_report_val_test_race.pdf"
    prov_p = tmp_path / "audit_report_val_test_race.pdf.provenance.json"
    manifest_p = tmp_path / "audit_report_val_test_race.manifest.json"

    html_p.write_text("<html>updated</html>", encoding="utf-8")
    pdf_p.write_bytes(b"%PDF-1.4 updated")
    prov_p.write_text('{"pages": 2}', encoding="utf-8")
    manifest_p.write_text(
        json.dumps(
            {
                "version": 1,
                "outputs": {
                    html_p.name: {"sha256": "stale", "bytes": 0},
                    pdf_p.name: {"sha256": "stale", "bytes": 0},
                    prov_p.name: {"sha256": "stale", "bytes": 0},
                },
            }
        ),
        encoding="utf-8",
    )

    ReportReconciler._refresh_manifest(html_p, pdf_p)
    refreshed = json.loads(manifest_p.read_text(encoding="utf-8"))
    for p in (html_p, pdf_p, prov_p):
        expected_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        assert refreshed["outputs"][p.name]["sha256"] == expected_sha
        assert refreshed["outputs"][p.name]["bytes"] == p.stat().st_size


def test_reconciler_heal_all_excludes_skipped_and_clamps_clean_count(
    tmp_path: Path,
) -> None:
    """Verify heal_all skips tmp/test prefixes and clamps clean_count >= 0."""
    (tmp_path / "tmp_scratch.html").write_text("<html/>", encoding="utf-8")
    summary = ReportReconciler.heal_all(tmp_path)
    assert summary.total_scanned == 0
    assert summary.clean_count == 0
    assert summary.clean_count >= 0

    missing_summary = ReportReconciler.heal_all(tmp_path / "does_not_exist")
    assert missing_summary.total_scanned == 0
    assert missing_summary.clean_count == 0
