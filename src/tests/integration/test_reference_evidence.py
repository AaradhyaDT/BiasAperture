"""Behavioral checks for the retained-reference evidence boundary."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from bias_aperture.schema import SubjectRecord
from scripts.benchmark_shap_vs_surrogate import run_native_shap_benchmark
from scripts.build_reference_audit import (
    RECORD_FIELDS,
    build_reference,
    read_records,
    sha256_file,
    verify_annotations,
)


def write_records(path: Path, records: list[SubjectRecord]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=RECORD_FIELDS)
        writer.writeheader()
        writer.writerows(asdict(record) for record in records)


def known_records() -> list[SubjectRecord]:
    # Distinct row IDs; eight copies of the independent 8-record fixture yield
    # two supported groups while retaining explicit nontrivial confusion counts.
    fixture = [
        ("White", "Male", "Male"),
        ("White", "Male", "Male"),
        ("White", "Female", "Male"),
        ("White", "Female", "Female"),
        ("Black", "Male", "Male"),
        ("Black", "Male", "Female"),
        ("Black", "Female", "Female"),
        ("Black", "Female", "Female"),
    ]
    return [
        SubjectRecord(f"fixture-{repeat}-{i}", race, truth, "20-29", truth, pred)
        for repeat in range(8)
        for i, (race, truth, pred) in enumerate(fixture)
    ]


def test_reference_bundle_preserves_records_and_independent_confusion_math(tmp_path):
    source = tmp_path / "input.csv"
    original = known_records()
    write_records(source, original)
    output = tmp_path / "output"
    evidence = build_reference(source, output)
    assert read_records(output / "reference_audit_records.csv") == original
    assert evidence["context"]["cohort_counts"] == {
        "Black": {"n": 32, "tp": 8, "fn": 8, "fp": 0, "tn": 16},
        "White": {"n": 32, "tp": 16, "fn": 0, "fp": 8, "tn": 8},
    }
    summary = {
        row["metric_name"]: row
        for row in evidence["context"]["metrics"]
        if row["subgroup"] == "ALL"
    }
    assert summary["demographic_parity_difference"]["metric_value"] == 0.5
    assert summary["equal_opportunity_difference"]["metric_value"] == 0.5
    assert summary["equalized_odds_difference"]["metric_value"] == 0.5
    assert summary["disparate_impact_ratio"]["metric_value"] == pytest.approx(1 / 3)
    assert all(row["raw_p_value"] is not None for row in summary.values())
    assert all(row["adjusted_p_value"] is not None for row in summary.values())
    manifest = json.loads((output / "reference_audit_manifest.json").read_text())
    for filename, identity in manifest["outputs"].items():
        assert sha256_file(output / filename) == identity["sha256"]
    assert manifest["provenance"]["checkpoint_sha256"] is None
    assert "unverified" in manifest["provenance"]["model_identity_status"]


def test_duplicate_ids_are_rejected_instead_of_silently_deduplicated(tmp_path):
    records = known_records()
    source = tmp_path / "duplicate.csv"
    write_records(source, records + [records[0]])
    with pytest.raises(ValueError, match="Duplicate image IDs"):
        read_records(source)


def test_annotation_join_requires_labels_and_ids_to_match(tmp_path):
    record = SubjectRecord("fixture", "Black", "Male", "20-29", "Male", "Female")
    annotations = tmp_path / "annotation.csv"
    annotations.write_text(
        "file,race,gender,age\nfixture,Black,Female,20-29\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Annotation mismatch"):
        verify_annotations([record], annotations)
    annotations.write_text(
        "file,race,gender,age\nother,Black,Male,20-29\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="image IDs must match exactly"):
        verify_annotations([record], annotations)


def test_native_benchmark_does_not_return_fixed_measurements():
    result = run_native_shap_benchmark(6)
    assert result.status == "unavailable"
    assert result.total_time_seconds is None
    assert result.per_fit_seconds is None
    assert result.python_peak_memory_mb is None


def test_reference_refuses_subminimum_bootstrap_budget(tmp_path):
    with pytest.raises(ValueError, match="At least 1000"):
        build_reference(tmp_path / "unused.csv", tmp_path / "output", resamples=200)
