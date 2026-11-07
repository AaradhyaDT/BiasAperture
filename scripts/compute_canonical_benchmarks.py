#!/usr/bin/env python3
"""Compute Canonical 5-Model Demographic Fairness Comparison Suite.

Executes the BiasAperture dual-backend fairness auditing engine and statistical
testing suite across the five canonical vision checkpoints on the FairFace validation
cohort (N=10,954):
  1. ResNet-34 (21.3M) - FairFace Production Baseline
  2. ResNet-50 (25.6M) - Deep Residual Bottleneck CNN
  3. ViT-B/16 gc-1 (85.8M) - Vision Transformer (previously mislabelled MobileNetV2)
  4. ViT-B/16 gc-2 (85.8M) - Vision Transformer (alternate fine-tuning)
  5. SigLIP (92.9M) - Contrastive Vision-Language Foundation Model

Calculates:
  - Overall accuracy and demographic selection rates
  - Core Four disparity metrics across race axis (DPD, DIR, EOD, EOP)
  - 95% stratified BCa bootstrap confidence intervals (B=1,000 draws)
  - Pearson's Chi-Squared independence tests and p-values
"""

from __future__ import annotations

import json
import logging
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "src", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from build_reference_audit import (  # noqa: E402
    confusion_counts,
    read_records,
)

from bias_aperture.fairness import CrossValidationOrchestrator  # noqa: E402
from bias_aperture.fairness.statistics import (  # noqa: E402
    compute_metric_specific_test,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("canonical_benchmarks")

MODELS = [
    {
        "id": "resnet34",
        "name": "ResNet-34",
        "params": "21.3M",
        "arch": "Residual CNN (dchen236/FairFace)",
        "predictions_file": Path("docs/research/reference_audit_records.csv"),
    },
    {
        "id": "resnet50",
        "name": "ResNet-50",
        "params": "25.6M",
        "arch": "Deep Residual CNN (crangana/trained-gender)",
        "predictions_file": Path(
            "data/processed/fairface_predictions_resnet50_val.csv"
        ),
    },
    {
        "id": "vitb16_gc1",
        "name": "ViT-B/16 gc-1",
        "params": "85.8M",
        "arch": "Vision Transformer (rizvandwiki/gender-classification)",
        "predictions_file": Path(
            "data/processed/fairface_predictions_mobilenet_val.csv"
        ),
    },
    {
        "id": "vitb16_gc2",
        "name": "ViT-B/16 gc-2",
        "params": "85.8M",
        "arch": "Vision Transformer (rizvandwiki/gender-classification-2)",
        "predictions_file": Path(
            "data/processed/fairface_predictions_vit_val.csv"
        ),
    },
    {
        "id": "siglip",
        "name": "SigLIP",
        "params": "92.9M",
        "arch": "Sigmoid Contrastive (prithivMLmods/Realistic-Gender-Classification)",
        "predictions_file": Path(
            "data/processed/fairface_predictions_siglip_val.csv"
        ),
    },
]

CORE_METRIC_KEYS = [
    "demographic_parity_difference",
    "disparate_impact_ratio",
    "equalized_odds_difference",
    "equal_opportunity_difference",
]


def format_metric(
    point: float | None,
    lower: float | None,
    upper: float | None,
    is_significant: bool,
) -> str:
    if point is None:
        return "N/A"
    sig_mark = "*" if is_significant else ""
    if lower is not None and upper is not None:
        return f"${point:.3f}$ $[{lower:.3f}, {upper:.3f}]{sig_mark}$"
    return f"${point:.3f}{sig_mark}$"


def main() -> int:
    logger.info(
        "Starting Canonical 5-Model Benchmark computation across Race axis..."
    )
    all_results = []

    for m in MODELS:
        m_id = m["id"]
        m_name = m["name"]
        m_path = m["predictions_file"]

        logger.info("=" * 70)
        logger.info("Auditing %s from %s...", m_name, m_path)
        start_t = time.perf_counter()

        records = read_records(m_path)
        counts = confusion_counts(records)
        n_total = len(records)
        acc = sum(g["tp"] + g["tn"] for g in counts.values()) / n_total

        orchestrator = CrossValidationOrchestrator()
        metrics, divergences = orchestrator.run(
            records, protected_attr="race", n_bootstrap_resamples=1000
        )
        if divergences:
            logger.warning(
                "%s encountered %d backend divergences", m_name, len(divergences)
            )

        truth = np.array([r.true_label == "Male" for r in records], dtype=int)
        predicted = np.array(
            [r.predicted_label == "Male" for r in records], dtype=int
        )
        sensitive = np.array([f"race={r.race}" for r in records])

        global_metrics = {
            metric.metric_name: metric
            for metric in metrics
            if metric.subgroup == "ALL"
        }

        tests = {}
        for metric_name in CORE_METRIC_KEYS:
            if metric_name in global_metrics:
                stat_test = compute_metric_specific_test(
                    metric_name, truth, predicted, sensitive
                )
                tests[metric_name] = asdict(stat_test)

        duration = time.perf_counter() - start_t
        logger.info(
            "%s audit complete in %.2fs. Accuracy: %.2f%%",
            m_name,
            duration,
            acc * 100,
        )

        model_result = {
            "model_id": m_id,
            "model_name": m_name,
            "parameters": m["params"],
            "architecture": m["arch"],
            "total_samples": n_total,
            "accuracy": round(acc, 4),
            "metrics": {
                name: asdict(metric) for name, metric in global_metrics.items()
            },
            "tests": tests,
            "duration_seconds": round(duration, 2),
        }
        all_results.append(model_result)

    out_json = Path("docs/research/canonical_model_comparison_results.json")
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)
    logger.info("Saved comparison results to %s", out_json)

    # Print formatted markdown table
    print("\n" + "=" * 80)
    print("CANONICAL 5-MODEL FAIRNESS RESULTS MATRIX")
    print("=" * 80)
    print("| Architecture | Accuracy | DPD | DIR | EOD | EOP | Verdict |")
    print("|:---|:---:|:---:|:---:|:---:|:---:|:---|")

    for r in all_results:
        m_name = r["model_name"]
        acc_str = f"{r['accuracy'] * 100:.1f}\\%"

        dpd_m = r["metrics"].get("demographic_parity_difference", {})
        dpd_p = (
            r["tests"]
            .get("demographic_parity_difference", {})
            .get("p_value", 1.0)
        )
        dpd_s = format_metric(
            dpd_m.get("metric_value"),
            dpd_m.get("ci_lower"),
            dpd_m.get("ci_upper"),
            dpd_p < 0.05,
        )

        dir_m = r["metrics"].get("disparate_impact_ratio", {})
        dir_p = (
            r["tests"]
            .get("disparate_impact_ratio", {})
            .get("p_value", 1.0)
        )
        dir_s = format_metric(
            dir_m.get("metric_value"),
            dir_m.get("ci_lower"),
            dir_m.get("ci_upper"),
            dir_p < 0.05,
        )

        eod_m = r["metrics"].get("equalized_odds_difference", {})
        eod_p = (
            r["tests"]
            .get("equalized_odds_difference", {})
            .get("p_value", 1.0)
        )
        eod_s = format_metric(
            eod_m.get("metric_value"),
            eod_m.get("ci_lower"),
            eod_m.get("ci_upper"),
            eod_p < 0.05,
        )

        eop_m = r["metrics"].get("equal_opportunity_difference", {})
        eop_p = (
            r["tests"]
            .get("equal_opportunity_difference", {})
            .get("p_value", 1.0)
        )
        eop_s = format_metric(
            eop_m.get("metric_value"),
            eop_m.get("ci_lower"),
            eop_m.get("ci_upper"),
            eop_p < 0.05,
        )

        # Rule-based diagnostic verdict
        eod_val = eod_m.get("metric_value", 1.0) or 1.0
        dir_val = dir_m.get("metric_value", 0.0) or 0.0
        if eod_val <= 0.10:
            verdict = "**PASS (Error Parity)**: Equalized odds disparity <= 0.10"
        elif dir_val >= 0.80:
            verdict = (
                "**PASS (Selection Parity)**: Satisfies EEOC 4/5ths Rule (DIR >= 0.80)"
            )
        elif eod_val <= 0.15:
            verdict = "**WARN**: Disparity exceeds 0.10 tolerance"
        else:
            verdict = f"**FAIL**: Severe error disparity (EOD = {eod_val:.3f} > 0.15)"

        print(
            f"| **{m_name}** | {acc_str} | {dpd_s} | {dir_s} | {eod_s} | {eop_s} |"
            f" {verdict} |"
        )

    print(
        "\n* Statistically significant at alpha=0.05 under Pearson's Chi-squared"
        " test."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
