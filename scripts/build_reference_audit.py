"""Recompute and retain a traceable numerical audit from prediction records.

This runner does not infer model identity from a filename or regenerate images.
The compact record snapshot permits numerical reproduction independently of the
ignored original export. HTML/PDF rendering is a separate step.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from bias_aperture.data_ingestion import (  # noqa: E402
    DataIngestionPipeline,
    IngestionConfig,
)
from bias_aperture.fairness import CrossValidationOrchestrator  # noqa: E402
from bias_aperture.fairness.statistics import (  # noqa: E402
    compute_metric_specific_test,
)
from bias_aperture.pipeline import AuditPipeline  # noqa: E402
from bias_aperture.schema import MIN_BOOTSTRAP_RESAMPLES, SubjectRecord  # noqa: E402

RECORD_FIELDS = ("image_id", "race", "gender", "age", "true_label", "predicted_label")
DEFAULT_ANNOTATIONS = (
    ROOT / "data/fairface-img-margin025-trainval/data/fairface_label_val.csv"
)
LIMITATIONS = [
    "Predictions are a retained historical export labelled ResNet-34; the exact "
    "checkpoint, preprocessing and original inference environment are unverified.",
    "Numerical reproduction is verified from retained tabular records; this is "
    "not an independently reproduced image-inference experiment.",
    "FairFace categories describe dataset annotations, including binary perceived "
    "gender; they are not self-reported identity or measured skin tone.",
    "Positive means predicted Male, not a beneficial selection outcome. "
    "Different annotated label prevalences can create demographic parity gaps "
    "even for a perfect classifier.",
    "Project thresholds are diagnostic review rules, not legal certification; "
    "results do not establish deployment generalisation or architectural causation.",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative_identity(path: Path) -> str:
    """Keep private absolute machine paths out of public manifests."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def read_records(path: Path) -> list[SubjectRecord]:
    """Accept the historical export or the compact locked-schema snapshot."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        raw = list(csv.DictReader(stream))
    if not raw:
        raise ValueError("Prediction input is empty")
    historical = "true_gender" in raw[0]
    config = IngestionConfig(
        true_label_col="true_gender" if historical else "true_label",
        predicted_label_col="predicted_gender" if historical else "predicted_label",
        race_col="true_race" if historical else "race",
        gender_col="true_gender" if historical else "gender",
        age_col="true_age" if historical else "age",
        deduplicate_strategy="keep_all",
    )
    result = DataIngestionPipeline(config=config).ingest_file(path)
    records = result.records
    if len(records) != len(raw) or result.validation_summary.issues:
        raise ValueError(
            "All input rows must pass strict validation without exclusions"
        )
    if len({record.image_id for record in records}) != len(records):
        raise ValueError("Duplicate image IDs invalidate the reference population")
    if any(
        record.true_label not in {"Male", "Female"}
        or record.predicted_label not in {"Male", "Female"}
        or record.true_label != record.gender
        for record in records
    ):
        raise ValueError("Reference task requires annotated perceived gender labels")
    return records


def verify_annotations(
    records: list[SubjectRecord], annotations: Path | None
) -> dict[str, Any]:
    if annotations is None:
        return {"status": "unavailable", "reason": "No annotation file supplied"}
    with annotations.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    mapped = {row["file"]: row for row in rows}
    if len(mapped) != len(rows) or set(mapped) != {r.image_id for r in records}:
        raise ValueError("Annotation and prediction image IDs must match exactly")
    for record in records:
        row = mapped[record.image_id]
        age = "70+" if row["age"] == "more than 70" else row["age"]
        race = row["race"]
        if (race, row["gender"], age) != (record.race, record.gender, record.age):
            raise ValueError(f"Annotation mismatch for {record.image_id}")
    return {
        "status": "exact_id_and_demographic_match",
        "records": len(rows),
        "file": relative_identity(annotations),
        "sha256": sha256_file(annotations),
        "provenance_limit": (
            "Match to this local annotation file, not proof of download origin"
        ),
    }


def confusion_counts(records: list[SubjectRecord]) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"n": 0, "tp": 0, "fn": 0, "fp": 0, "tn": 0}
    )
    for record in records:
        group = counts[record.race]
        truth, predicted = record.true_label == "Male", record.predicted_label == "Male"
        key = (
            "tp"
            if truth and predicted
            else "fn"
            if truth
            else "fp"
            if predicted
            else "tn"
        )
        group["n"] += 1
        group[key] += 1
    return dict(sorted(counts.items()))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def git_observation() -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, timeout=15
        ).strip()

    try:
        return {
            "revision": git("rev-parse", "HEAD"),
            "tracked_worktree_dirty": bool(
                git("status", "--porcelain", "--untracked-files=no")
            ),
        }
    except (OSError, subprocess.SubprocessError):
        return {"revision": None, "tracked_worktree_dirty": None}


def build_reference(
    predictions: Path,
    output_dir: Path,
    *,
    annotations: Path | None = None,
    resamples: int = 1000,
) -> dict[str, Any]:
    if resamples < MIN_BOOTSTRAP_RESAMPLES:
        raise ValueError("At least 1000 bootstrap resamples are required")
    records = read_records(predictions)
    annotation_check = verify_annotations(records, annotations)
    counts = confusion_counts(records)
    source_paths = sorted((ROOT / "src/bias_aperture").rglob("*.py")) + [
        ROOT / "scripts/build_reference_audit.py"
    ]
    source_hashes = {
        relative_identity(path): sha256_file(path) for path in source_paths
    }
    packages = {}
    for name in ("numpy", "scipy", "pandas", "fairlearn", "aif360", "scikit-learn"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    provenance = {
        "task_name": "perceived gender classification",
        "positive_label": "Male",
        "negative_label": "Female",
        "protected_axis": "race",
        "scope": "numerical audit of retained predictions",
        "input": {
            "file": relative_identity(predictions),
            "sha256": sha256_file(predictions),
        },
        "annotation_check": annotation_check,
        "model_identity_status": "historical label only; checkpoint lineage unverified",
        "checkpoint_sha256": None,
        "processor_revision": None,
        "inference_runtime_seconds": None,
        "bootstrap_resamples": resamples,
        "bootstrap_seed": 42,
        "significance_alpha": 0.05,
        "uv_lock_sha256": sha256_file(ROOT / "uv.lock"),
        "source_sha256": source_hashes,
        "code": git_observation(),
        "environment": {"python": platform.python_version(), "packages": packages},
        "dataset_source": "https://github.com/joojs/fairface",
        "license_note": (
            "Tabular labels retain FairFace attribution; no images or checkpoint "
            "redistributed. The dataset is released under CC BY 4.0."
        ),
    }
    orchestrator = CrossValidationOrchestrator()
    started = time.perf_counter()
    metrics, divergences = orchestrator.run(
        records, protected_attr="race", n_bootstrap_resamples=resamples
    )
    if orchestrator.backend_failures or divergences:
        raise RuntimeError("Reference requires both backends available and agreeing")
    explanations = AuditPipeline._run_explainability(metrics, records)
    provenance["numerical_execution"] = {
        "device": "CPU",
        "operating_system": platform.system(),
        "architecture": platform.machine(),
        "runtime_seconds": time.perf_counter() - started,
        "entry_point": "scripts/build_reference_audit.py:build_reference",
        "parameters": {
            "predictions_file": relative_identity(predictions),
            "output_dir": relative_identity(output_dir),
            "annotations": relative_identity(annotations) if annotations else None,
            "bca_resamples": resamples,
        },
    }
    truth = np.array([r.true_label == "Male" for r in records], dtype=int)
    predicted = np.array([r.predicted_label == "Male" for r in records], dtype=int)
    sensitive = np.array([f"race={r.race}" for r in records])
    tests = {
        metric.metric_name: asdict(
            compute_metric_specific_test(
                metric.metric_name, truth, predicted, sensitive
            )
        )
        for metric in metrics
        if metric.subgroup == "ALL"
    }
    true_rates = [(g["tp"] + g["fn"]) / g["n"] for g in counts.values()]
    intersectional = Counter((r.race, r.gender, r.age) for r in records)
    summary = {
        "records": len(records),
        "unique_ids": len({r.image_id for r in records}),
        "accuracy": sum(g["tp"] + g["tn"] for g in counts.values()) / len(records),
        "perfect_predictor_dpd": max(true_rates) - min(true_rates),
        "intersectional_126": {
            "total_cells": 126,
            "eligible_n_ge_30": sum(n >= 30 for n in intersectional.values()),
            "sparse_or_empty": 126 - sum(n >= 30 for n in intersectional.values()),
        },
        "tests": tests,
    }
    context = {
        "metrics": [asdict(metric) for metric in metrics],
        "model_name": (
            "Retained FairFace baseline predictions (historical ResNet-34 label)"
        ),
        "model_description": (
            "Numerical audit of a retained historical prediction export; "
            "exact checkpoint lineage unverified."
        ),
        "dataset_name": "FairFace validation annotations",
        "protected_axis": "race",
        "total_subjects": len(records),
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "explanations": [asdict(item) for item in explanations],
        "attributions": [asdict(item) for item in explanations],
        "backend": "dual",
        "backend_status": (
            "Both backend executions completed; "
            "0 point-estimate discrepancies detected."
        ),
        "dataset_limitations": LIMITATIONS,
        "subgroup_support": {
            label: {"positive_n": g["tp"] + g["fn"], "negative_n": g["tn"] + g["fp"]}
            for label, g in counts.items()
        },
        "cohort_counts": counts,
        "provenance": provenance,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot = output_dir / "reference_audit_records.csv"
    if snapshot.resolve() != predictions.resolve():
        with snapshot.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=RECORD_FIELDS, lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(asdict(record) for record in records)
    counts_path = output_dir / "reference_audit_confusion_counts.csv"
    with counts_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=("subgroup", "n", "tp", "fn", "fp", "tn"),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(
            {"subgroup": label, **values} for label, values in counts.items()
        )
    evidence = {"version": 1, "context": context, "summary": summary}
    evidence_path = output_dir / "reference_audit_evidence.json"
    write_json(evidence_path, evidence)
    manifest = {
        "version": 1,
        "provenance": provenance,
        "population": summary,
        "outputs": {
            path.name: {"sha256": sha256_file(path), "bytes": path.stat().st_size}
            for path in (snapshot, counts_path, evidence_path)
        },
        "reproduce": (
            "uv run --extra dev python scripts/build_reference_audit.py "
            "--predictions-file docs/research/reference_audit_records.csv "
            f"--output-dir scratch/reference-reproduction --bca-resamples {resamples}"
        ),
        "comparison_policy": (
            "Compare metrics/counts using absolute tolerance 1e-12; timestamps "
            "and provenance paths may differ."
        ),
    }
    write_json(output_dir / "reference_audit_manifest.json", manifest)
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions-file", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("docs/research"))
    parser.add_argument("--annotations", type=Path, default=None)
    parser.add_argument("--bca-resamples", type=int, default=1000)
    args = parser.parse_args()
    annotations = args.annotations
    if annotations is None and DEFAULT_ANNOTATIONS.exists():
        annotations = DEFAULT_ANNOTATIONS
    result = build_reference(
        args.predictions_file,
        args.output_dir,
        annotations=annotations,
        resamples=args.bca_resamples,
    )
    print(
        json.dumps(
            {"population": result["summary"], "output_dir": str(args.output_dir)},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
