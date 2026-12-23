"""Regressions for statistical evidence, nontechnical visuals and export failures."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from bias_aperture.explainability import ExplanationResult
from bias_aperture.report.generator import HTMLReportGenerator, ReportContext
from bias_aperture.report.narrative import synthesize_plain_language_narrative
from bias_aperture.report.pdf import convert_html_to_pdf
from bias_aperture.report.reconciler import ReportReconciler
from bias_aperture.report.reconciliation_extraction import (
    extract_metrics_and_context_from_html,
)
from bias_aperture.schema import MetricResult


def metric(group="ALL", *, value=0.20, p=0.40, lower=0.01, upper=0.30):
    return MetricResult(
        "demographic_parity_difference",
        group,
        100,
        value,
        lower,
        upper,
        p,
        raw_p_value=0.02,
        adjusted_p_value=p,
        hypothesis_family="test-family",
        adjustment_method="holm",
    )


def test_evidence_round_trip_preserves_stats_backend_and_chart_counts(tmp_path):
    original = ReportContext(
        metrics=[metric(), metric("race=Black")],
        backend="fairlearn",
        backend_status="Single backend fixture; no dual execution",
        cohort_counts={
            "race=Black": {"n": 100, "tp": 40, "fn": 10, "fp": 20, "tn": 30}
        },
        subgroup_support={"race=Black": {"positive_n": 50, "negative_n": 50}},
        provenance={"positive_label": "Male", "note": "</script>"},
    )
    output = HTMLReportGenerator().save(original, tmp_path / "report.html")
    recovered = extract_metrics_and_context_from_html(output)
    assert recovered is not None
    assert json.loads(json.dumps(asdict(recovered))) == json.loads(
        json.dumps(asdict(original))
    )
    html = output.read_text(encoding="utf-8")
    assert "0.4" in html
    assert "test-family" in html and "adjusted p=0.4" in html
    assert "Annotated Male" in html and "Predicted Male" in html
    assert "50/100 (50.0%)" in html and "60/100 (60.0%)" in html
    assert 'aria-labelledby="cohort-rate-title cohort-rate-description"' in html
    assert '<title id="cohort-rate-title">' in html
    assert "Text equivalent of the cohort composition chart" in html
    assert "</script>" not in html.split('"note": ')[1].split('"positive_label"')[0]


def test_exported_html_never_embeds_visual_xai_images_or_subject_metadata(tmp_path):
    """Heatmaps are blended face photos: they stay in Audit Studio, not in exports."""
    face = "data:image/png;base64,RkFDRQ=="
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>'
    context = ReportContext(
        metrics=[metric()],
        explanations=[
            ExplanationResult("ALL", "gradcam", base64_visualizations=[face]),
            ExplanationResult(
                "ALL",
                "demographic_parity_difference",
                feature_attributions={"race_Black": 0.3},
                base64_visualizations=[svg],
            ),
        ],
        visual_explainability_paths=[face],
        visual_explainability_metadata=[{"image_id": "face_0001.jpg"}],
    )
    output = HTMLReportGenerator().save(context, tmp_path / "report.html")
    html = output.read_text(encoding="utf-8")

    assert "RkFDRQ" not in html
    assert "face_0001" not in html
    # Studio renders from this same object, so stripping must not mutate it.
    assert context.visual_explainability_paths == [face]
    assert context.explanations[0].base64_visualizations == [face]
    # Displayed evidence survives, and re-rendering it is drift-free.
    recovered = extract_metrics_and_context_from_html(output)
    assert recovered is not None
    assert recovered.explanations[1].base64_visualizations == [svg]
    assert HTMLReportGenerator().generate(recovered) == html


def test_threshold_breach_without_significance_is_warn_not_confirmed():
    context = ReportContext(metrics=[metric()], total_subjects=100)
    summary = synthesize_plain_language_narrative(
        context,
        {
            "worst_metric_label": "DPD",
            "worst_metric_value": 0.2,
            "worst_is_overall": True,
        },
    )
    assert summary.verdict_badge == "WARN"
    assert "0 reported tests have p < 0.05" in summary.verdict_narrative
    assert "statistically verified" not in summary.verdict_narrative


@pytest.mark.parametrize("metrics", [[], [metric(p=None)], [metric(lower=None)]])
def test_missing_evidence_cannot_be_pass(metrics):
    summary = synthesize_plain_language_narrative(ReportContext(metrics=metrics), {})
    assert summary.verdict_badge == "GUARD"
    assert "Missing evidence does not establish parity" in summary.verdict_narrative


def test_global_ratio_is_not_attributed_to_adjacent_worst_cohort():
    context = ReportContext(
        metrics=[
            MetricResult(
                "disparate_impact_ratio",
                "ALL",
                100,
                0.713,
                0.68,
                0.76,
                0.001,
            )
        ]
    )
    summary = synthesize_plain_language_narrative(
        context,
        {
            "worst_group_label": "Middle Eastern",
            "worst_metric_label": "DIR",
            "worst_metric_value": 0.713,
            "worst_is_overall": True,
        },
    )
    assert "Middle Eastern" not in summary.worst_offender_narrative
    assert "lowest cohort" in summary.worst_offender_narrative
    assert "71.3%" in summary.worst_offender_narrative


def test_legacy_html_cannot_be_healed_into_statistical_evidence(tmp_path, monkeypatch):
    source = tmp_path / "legacy.html"
    original = "<html><body>DPD .2, p .4 - historical</body></html>"
    source.write_text(original, encoding="utf-8")
    assert extract_metrics_and_context_from_html(source) is None
    monkeypatch.setattr(
        "bias_aperture.report.reconciler._convert_pdf",
        lambda *args: pytest.fail("Legacy report must not be re-exported"),
    )
    result = ReportReconciler.heal_all(tmp_path)
    assert source.read_text(encoding="utf-8") == original
    assert result.healed_reports == []
    assert any(i.issue_type == "MISSING_EVIDENCE" for i in result.issues)


def test_chart_suppresses_sparse_cohort_and_rejects_inconsistent_counts():
    context = ReportContext(
        metrics=[],
        cohort_counts={
            "small": {"n": 12, "tp": 4, "fn": 2, "fp": 1, "tn": 5},
        },
    )
    html = HTMLReportGenerator().generate(context)
    assert "GUARD: n &lt; 30; proportions not displayed" in html
    assert "6/12" not in html and "5/12" not in html
    with pytest.raises(ValueError, match="Inconsistent confusion counts"):
        HTMLReportGenerator().generate(
            ReportContext(
                metrics=[],
                cohort_counts={
                    "bad": {"n": 100, "tp": 4, "fn": 2, "fp": 1, "tn": 5},
                },
            )
        )


@pytest.mark.parametrize("returncode,has_old", [(0, False), (1, True)])
def test_missing_or_failed_pdf_never_reports_old_output_as_success(
    tmp_path,
    monkeypatch,
    returncode,
    has_old,
):
    html = tmp_path / "report.html"
    html.write_text("<html>source</html>", encoding="utf-8")
    target = tmp_path / "report.pdf"
    if has_old:
        target.write_bytes(b"old immutable PDF bytes")
    monkeypatch.setattr(
        "bias_aperture.report.pdf.find_blink_browser", lambda: Path("browser")
    )
    monkeypatch.setattr(
        "bias_aperture.report.pdf.subprocess.run",
        lambda *a, **k: SimpleNamespace(returncode=returncode, stderr="failure"),
    )
    with pytest.raises(RuntimeError, match="produced no new output|compilation failed"):
        convert_html_to_pdf(html, target)
    if has_old:
        assert target.read_bytes() == b"old immutable PDF bytes"
    else:
        assert not target.exists()


def test_pdf_timeout_preserves_existing_output(tmp_path, monkeypatch):
    html = tmp_path / "report.html"
    html.write_text("<html>source</html>", encoding="utf-8")
    target = tmp_path / "report.pdf"
    target.write_bytes(b"old PDF")
    monkeypatch.setattr(
        "bias_aperture.report.pdf.find_blink_browser", lambda: Path("browser")
    )

    def timeout(*args, **kwargs):
        assert kwargs["timeout"] <= 30
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr("bias_aperture.report.pdf.subprocess.run", timeout)
    with pytest.raises(RuntimeError, match="timed out"):
        convert_html_to_pdf(html, target)
    assert target.read_bytes() == b"old PDF"


def test_reconciliation_detects_display_tampering_and_stale_pdf_pair(tmp_path):
    context = ReportContext(metrics=[metric()])
    source = HTMLReportGenerator().save(context, tmp_path / "report.html")
    pdf = source.with_suffix(".pdf")
    pdf.write_bytes(b"%PDF-1.4\n/Type /Page\n" + b" " * 1200 + b"\n%%EOF")
    sidecar = pdf.with_suffix(".pdf.provenance.json")
    sidecar.write_text(
        json.dumps(
            {
                "version": 1,
                "html_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    assert ReportReconciler.audit_dossiers(tmp_path) == []
    original = source.read_text(encoding="utf-8")
    tampered = original.replace("How to read this audit", "Tampered finding")
    assert tampered != original, "The fixture must actually change visible content"
    source.write_text(tampered, encoding="utf-8")
    kinds = {issue.issue_type for issue in ReportReconciler.audit_dossiers(tmp_path)}
    assert "RENDER_DRIFT" in kinds and "UNVERIFIED_PDF_PAIR" in kinds


def test_successful_export_replaces_pdf_and_binds_exact_html(tmp_path, monkeypatch):
    source = tmp_path / "source.html"
    source.write_text("<html>exact source</html>", encoding="utf-8")
    target = tmp_path / "target.pdf"
    target.write_bytes(b"old output")
    fresh = b"%PDF-1.4\n/Type /Page\n" + b" " * 1200 + b"\n%%EOF"
    monkeypatch.setattr(
        "bias_aperture.report.pdf.find_blink_browser", lambda: Path("browser")
    )

    def render(command, **kwargs):
        output = next(
            arg.split("=", 1)[1] for arg in command if arg.startswith("--print-to-pdf=")
        )
        Path(output).write_bytes(fresh)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr("bias_aperture.report.pdf.subprocess.run", render)
    assert convert_html_to_pdf(source, target) == target
    assert target.read_bytes() == fresh
    identity = json.loads(
        target.with_suffix(".pdf.provenance.json").read_text(encoding="utf-8")
    )
    assert identity["html_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert identity["pdf_sha256"] == hashlib.sha256(fresh).hexdigest()


POSITIVE = {"positive_n": 100, "negative_n": 0}
NEGATIVE = {"positive_n": 0, "negative_n": 100}
MIXED = {"positive_n": 99, "negative_n": 1}


@pytest.mark.parametrize(
    ("groups", "badge", "note"),
    [
        ([NEGATIVE, POSITIVE], "GUARD", "Comparison Not Meaningful"),
        # Race and gender: gaps between groups sharing a label are real evidence.
        ([NEGATIVE, POSITIVE] * 2, "FAIL", "groups that share a label"),
        ([NEGATIVE, MIXED], "FAIL", None),
        ([POSITIVE, POSITIVE], "FAIL", None),
        ([], "FAIL", None),
    ],
)
def test_groups_that_follow_the_label_are_explained(groups, badge, note):
    context = ReportContext(
        metrics=[metric(value=0.79, p=0.001)],
        subgroup_support={f"group {i}": group for i, group in enumerate(groups)},
    )
    html = HTMLReportGenerator().generate(context)
    summary = synthesize_plain_language_narrative(context, {})
    assert summary.verdict_badge == badge
    for text in ("Comparison Not Meaningful", "groups that share a label"):
        assert (text in html) is (text == note)
