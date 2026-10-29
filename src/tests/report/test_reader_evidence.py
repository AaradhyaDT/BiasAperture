"""Numerical reader contracts: separate decisions, supported rates and traces."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bias_aperture.report.analysis import (
    _build_executive_summary,
    build_cohort_chart,
    build_worked_example,
    metric_evidence,
)
from bias_aperture.report.generator import HTMLReportGenerator, ReportContext
from bias_aperture.report.reconciliation_extraction import context_from_evidence
from bias_aperture.schema import MetricResult


def result(name, value, lower, upper, p=0.001):
    return MetricResult(name, "ALL", 1000, value, lower, upper, p)


def test_actual_breach_precedes_larger_within_tolerance_null_distance():
    metrics = [
        result("disparate_impact_ratio", 0.855, 0.824, 0.885),
        result("demographic_parity_difference", 0.125, 0.099, 0.155),
    ]
    summary = _build_executive_summary({}, [], [], metrics)
    assert summary["headline_metric_label"] == "DPD"
    evidence = [metric_evidence(metric) for metric in metrics]
    assert evidence[0]["status"] == "WARN"
    assert evidence[0]["threshold_status"] == "Within tolerance"
    assert evidence[0]["significance_status"] == "Significant"
    assert evidence[1]["status"] == "FAIL"
    assert evidence[1]["interval_relation"] == "crosses"


@pytest.mark.parametrize(
    "name,value,lower,upper,relation",
    [
        ("demographic_parity_difference", 0.1, 0.05, 0.1, "within"),
        ("demographic_parity_difference", 0.11, 0.1, 0.13, "crosses"),
        ("demographic_parity_difference", 0.12, 0.11, 0.13, "outside"),
        ("disparate_impact_ratio", 0.85, 0.8, 0.9, "within"),
        ("disparate_impact_ratio", 0.79, 0.75, 0.8, "crosses"),
        ("disparate_impact_ratio", 0.75, 0.7, 0.79, "outside"),
    ],
)
def test_interval_relation_respects_direction_and_threshold_boundary(
    name, value, lower, upper, relation
):
    assert metric_evidence(result(name, value, lower, upper))["interval_relation"] == (
        relation
    )


def test_conditional_support_is_guarded_independently_of_total_cohort_size():
    rows = build_cohort_chart(
        {
            "conditional-small": {"n": 80, "tp": 15, "fn": 5, "fp": 6, "tn": 54},
            "at-floor": {"n": 60, "tp": 27, "fn": 3, "fp": 6, "tn": 24},
            "total-small": {"n": 20, "tp": 8, "fn": 2, "fp": 1, "tn": 9},
        }
    )
    by_label = {row["label"]: row for row in rows}
    assert by_label["conditional-small"]["false_negative_rate"] is None
    assert by_label["conditional-small"]["fn"] is None
    assert by_label["conditional-small"]["false_positive_rate"] == 0.1
    assert by_label["at-floor"]["false_negative_rate"] == 0.1
    assert by_label["at-floor"]["false_positive_rate"] == 0.2
    assert by_label["total-small"]["annotated_rate"] is None
    assert by_label["total-small"]["false_positive_rate"] is None


def test_reference_worked_example_reconciles_counts_to_global_eop():
    payload = json.loads(
        Path("docs/research/reference_audit_evidence.json").read_text(encoding="utf-8")
    )
    context = context_from_evidence(payload)
    rows = build_cohort_chart(context.cohort_counts)
    example = build_worked_example(rows, context.metrics)
    assert example["label"] == "Black"
    assert example["false_negative_rate"] == pytest.approx(59 / 799)
    assert example["false_positive_rate"] == pytest.approx(37 / 757)
    assert "59 / (740 + 59) = 7.38%" in example["text"]
    assert "5.33-point gap matches global EOP 0.053343" in example["text"]
    mismatched = [result("equal_opportunity_difference", 0.2, 0.15, 0.25)]
    assert "matches global EOP" not in build_worked_example(rows, mismatched)["text"]


def test_reader_summary_explains_magnitude_and_missing_evidence_honestly():
    context = ReportContext(
        metrics=[result("demographic_parity_difference", 0.125, 0.099, 0.155)]
    )
    data = HTMLReportGenerator()._prepare_template_context(context)
    assert "12.5 percentage points" in data["reader_findings"]["summary"]
    assert data["reader_findings"]["global_breach_count"] == 1
    assert data["worked_example"] is None
    incomplete = ReportContext(
        metrics=[result("demographic_parity_difference", 0.125, None, None)]
    )
    data = HTMLReportGenerator()._prepare_template_context(incomplete)
    assert data["reader_findings"]["global_complete_count"] == 0
    assert "No complete global measure" in data["reader_findings"]["summary"]
    assert data["plain_summary"].verdict_badge == "GUARD"
