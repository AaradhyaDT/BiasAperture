"""Lossless ReportContext serialization and preset extraction for the UI.



Transforms internal ReportContext and MetricResult models into clean,

JSON-serializable data contracts for the Audit Studio while enforcing

Milestone M1 schema invariants (sample size n < 30 suppression,

95% bootstrap confidence intervals, and Pearson chi-squared significance tests).

"""

from __future__ import annotations

import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any

from bias_aperture.report.analysis import TOLERANCE_THRESHOLDS
from bias_aperture.report.generator import HTMLReportGenerator, ReportContext
from bias_aperture.report.metadata_registry import ModelMetadataRegistry
from bias_aperture.report.narrative import METRIC_GLOSSARY, PlainLanguageSummary
from bias_aperture.report.reconciliation_extraction import (
    extract_metrics_and_context_from_html,
)

logger = logging.getLogger(__name__)


# Standard Fitzpatrick ITA thresholds according to Del Bino & Bernerd (2013)

FITZPATRICK_ITA_REFERENCE: list[dict[str, Any]] = [
    {
        "category": "Very Light (Type I)",
        "min_ita": 55.0,
        "max_ita": 90.0,
        "tone_hex": "#f7ebe1",
        "description": "Very fair, minimal melanin pigmentation",
    },
    {
        "category": "Light (Type II)",
        "min_ita": 41.0,
        "max_ita": 55.0,
        "tone_hex": "#eed5bf",
        "description": "Fair skin, burns easily, tans minimally",
    },
    {
        "category": "Intermediate (Type III)",
        "min_ita": 28.0,
        "max_ita": 41.0,
        "tone_hex": "#dcb99c",
        "description": "Medium pigmentation, tans gradually",
    },
    {
        "category": "Tan (Type IV)",
        "min_ita": 10.0,
        "max_ita": 28.0,
        "tone_hex": "#b98e6a",
        "description": "Moderate olive or Mediterranean tones",
    },
    {
        "category": "Brown (Type V)",
        "min_ita": -30.0,
        "max_ita": 10.0,
        "tone_hex": "#895a3a",
        "description": "Dark brown pigmentation, rarely burns",
    },
    {
        "category": "Dark (Type VI)",
        "min_ita": -90.0,
        "max_ita": -30.0,
        "tone_hex": "#4b2f1f",
        "description": "Deeply pigmented melanin tone",
    },
]


def _build_cli_reproduction_command(
    predictions_file: str | Path | None,
    protected_attr: str = "race",
    backend: str = "dual",
    bca_resamples: int = 1000,
    model_name: str | None = None,
    dataset: str = "fairface",
    explain: bool = True,
    output_report: str = "bias_aperture_report.html",
    true_label_col: str | None = None,
    predicted_label_col: str | None = None,
    race_col: str | None = None,
    gender_col: str | None = None,
    age_col: str | None = None,
    explainability: str = "shap",
    gradcam_image_dir: str | Path | None = None,
    gradcam_model_name: str | None = None,
    gradcam_sample_size: int | None = None,
) -> str:
    """Generate exact, runnable CLI command corresponding to UI parameters."""

    pred_str = (
        str(predictions_file)
        if predictions_file
        else "data/processed/fairface_predictions_resnet_val.csv"
    )

    parts = [
        "bias-aperture",
        "audit",
        f"-i {pred_str}",
        f"-a {protected_attr}",
        f"--backend {backend}",
        f"--bca-resamples {bca_resamples}",
        f"--dataset {dataset}",
    ]

    for flag, val, default in [
        ("--true-label-col", true_label_col, "true_label"),
        ("--predicted-label-col", predicted_label_col, "predicted_label"),
        ("--race-col", race_col, "race"),
        ("--gender-col", gender_col, "gender"),
        ("--age-col", age_col, "age"),
    ]:
        if val and val != default:
            parts.append(f"{flag} {val}")

    if model_name:
        parts.append(f'--model-name "{model_name}"')

    visual_modes = ("gradcam", "occlusion", "gmar", "contrastive", "eigencam", "auto")
    if not explain and explainability not in visual_modes:
        parts.append("--no-explain")
    elif explainability in visual_modes:
        parts.append(f"--explainability {explainability}")
        if gradcam_image_dir:
            parts.append(f"--gradcam-image-dir {gradcam_image_dir}")
        if gradcam_model_name:
            parts.append(f'--gradcam-model-name "{gradcam_model_name}"')
        if gradcam_sample_size and gradcam_sample_size != 100:
            parts.append(f"--gradcam-sample-size {gradcam_sample_size}")

    parts.append(f"-o {output_report}")

    return " ".join(parts)


def serialize_report_context_for_ui(
    context: ReportContext,
    cli_args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convert ReportContext into structured, JSON-ready dashboard contract.



    Parameters

    ----------

    context : ReportContext

        Lossless audit execution context with evaluated metrics and attributions.

    cli_args : dict[str, Any] | None

        Optional dictionary of CLI invocation parameters for command reproduction.



    Returns

    -------

    dict[str, Any]

        Deterministic UI presentation payload.

    """

    generator = HTMLReportGenerator()

    prep = generator._prepare_template_context(context)

    # 1. Headline Core Four cards with safe-zone bounds

    headline_cards: list[dict[str, Any]] = []

    headline_by_label: dict[str, dict[str, Any]] = {}

    for evid in prep["headline_evidence"]:
        name = evid["name"]

        label = evid["label"]

        glossary = METRIC_GLOSSARY.get(name, {})

        cfg = TOLERANCE_THRESHOLDS.get(name, {})

        direction = cfg.get("direction", "max")

        threshold = cfg.get("threshold", 0.10)

        card = {
            "name": name,
            "label": label,
            "title": glossary.get("title", label),
            "plain_name": glossary.get("plain_name", label),
            "plain_question": glossary.get("plain_question", ""),
            "analogy": glossary.get("analogy", ""),
            "target": glossary.get("target", ""),
            "regulatory": glossary.get("regulatory", ""),
            "value": evid["value"],
            "ci_lower": evid["ci_lower"],
            "ci_upper": evid["ci_upper"],
            "p_value": evid["p_value"],
            "raw_p_value": evid["raw_p_value"],
            "adjusted_p_value": evid["adjusted_p_value"],
            "status": evid["status"],
            "complete": evid["complete"],
            "threshold": threshold,
            "direction": direction,
            "threshold_label": evid["threshold_label"],
            "threshold_breached": evid["threshold_breached"],
            "threshold_status": evid["threshold_status"],
            # Visual safe-zone calibration
            "safe_min": 0.80 if direction == "min" else 0.0,
            "safe_max": 1.00 if direction == "min" else threshold,
            "axis_min": 0.0,
            "axis_max": 1.0,
        }

        headline_cards.append(card)

        headline_by_label[label] = card

    # 2. Demographic Cohort Cards (with confusion matrix TP/FP/TN/FN)

    cohort_cards: list[dict[str, Any]] = []

    for group in prep["subgroup_matrix"] + prep["insufficient_groups"]:
        label = group["label"]

        counts = context.cohort_counts.get(
            label, {"n": 0, "tp": 0, "fn": 0, "fp": 0, "tn": 0}
        )

        total_n = group["sample_size"]

        insufficient = bool(group["insufficient_sample"] or total_n < 30)

        tp = counts.get("tp", 0)

        fn = counts.get("fn", 0)

        fp = counts.get("fp", 0)

        tn = counts.get("tn", 0)

        pos_ground_truth = tp + fn

        neg_ground_truth = tn + fp

        total_pred_pos = tp + fp

        # Statistical rates (suppressed if total n < 30 or conditional denominator < 30)
        pos_supported = not insufficient and pos_ground_truth >= 30
        neg_supported = not insufficient and neg_ground_truth >= 30

        tpr = (tp / pos_ground_truth) if pos_supported else None

        fnr = (fn / pos_ground_truth) if pos_supported else None

        fpr = (fp / neg_ground_truth) if neg_supported else None

        tnr = (tn / neg_ground_truth) if neg_supported else None

        pos_rate = (
            (total_pred_pos / total_n) if total_n > 0 and not insufficient else None
        )

        cohort_cards.append(
            {
                "label": label,
                "sample_size": total_n,
                "insufficient_sample": insufficient,
                "max_deviation": group["max_deviation"] if not insufficient else None,
                "min_p_value": group["min_p_value"] if not insufficient else None,
                "tp": tp,
                "fn": fn,
                "fp": fp,
                "tn": tn,
                "pos_ground_truth": pos_ground_truth,
                "neg_ground_truth": neg_ground_truth,
                "total_pred_pos": total_pred_pos,
                "tpr": tpr,
                "fnr": fnr,
                "fpr": fpr,
                "tnr": tnr,
                "positive_rate": pos_rate,
                "metrics": [
                    {
                        "metric_name": ev["name"],
                        "label": ev.get("label", ev["name"]),
                        "metric_value": ev["value"],
                        "status": ev["status"],
                        "ci_lower": ev["ci_lower"],
                        "ci_upper": ev["ci_upper"],
                        "p_value": ev["p_value"],
                        "raw_p_value": ev.get("raw_p_value"),
                        "adjusted_p_value": ev.get("adjusted_p_value"),
                        "threshold_label": ev.get("threshold_label"),
                    }
                    for ev in group.get("evidence", [])
                ],
            }
        )

    # Sort valid cohorts by max deviation descending

    cohort_cards.sort(
        key=lambda c: (
            c["insufficient_sample"],
            -(c["max_deviation"] or 0.0),
        )
    )

    # 3. Model metadata resolution

    model_meta = ModelMetadataRegistry.resolve(
        context.model_name, context.protected_axis
    )

    # 4. Plain-language narrative summary

    plain_summary: PlainLanguageSummary = prep["plain_summary"]

    exec_summary = dict(prep["exec_summary"])
    exec_summary["worst_status"] = plain_summary.verdict_badge
    if cohort_cards and not cohort_cards[0].get("insufficient_sample"):
        exec_summary["max_deviation"] = cohort_cards[0].get("max_deviation")
    else:
        exec_summary["max_deviation"] = None

    # 5. CLI command generation

    args = cli_args or {}

    cli_command = _build_cli_reproduction_command(
        predictions_file=args.get("predictions_file"),
        protected_attr=context.protected_axis,
        backend=context.backend,
        bca_resamples=args.get("bca_resamples", 1000),
        model_name=context.model_name,
        dataset=args.get("dataset", "fairface"),
        explain=args.get(
            "explain",
            bool(
                context.explanations
                or context.attributions
                or context.visual_explainability_paths
            ),
        ),
        output_report=args.get("output_report", "bias_aperture_report.html"),
        true_label_col=args.get("true_label_col"),
        predicted_label_col=args.get("predicted_label_col"),
        race_col=args.get("race_col"),
        gender_col=args.get("gender_col"),
        age_col=args.get("age_col"),
        explainability=args.get("explainability", "shap"),
        gradcam_image_dir=args.get("gradcam_image_dir"),
        gradcam_model_name=args.get("gradcam_model_name"),
        gradcam_sample_size=args.get("gradcam_sample_size"),
    )

    gradcam_exp = next(
        (
            e
            for e in (context.explanations or context.attributions or [])
            if getattr(e, "metric_name", "")
            in ("gradcam", "occlusion", "gmar", "contrastive", "eigencam")
        ),
        None,
    )
    gradcam_unavailable_reason = (
        gradcam_exp.details
        if gradcam_exp and not context.visual_explainability_paths
        else None
    )

    # Clean global_explanation for JSON serialization

    global_exp = dict(prep["global_explanation"])

    if global_exp.get("primary_explanation") is not None:
        global_exp["primary_explanation"] = asdict(global_exp["primary_explanation"])

    # Enrich worked_example with step-by-step arithmetic for DIR and DPD

    worked_ex = dict(prep["worked_example"]) if prep.get("worked_example") else {}

    valid_cohorts = [
        c
        for c in cohort_cards
        if not c.get("insufficient_sample") and c.get("positive_rate") is not None
    ]

    if len(valid_cohorts) >= 2:
        min_c = min(valid_cohorts, key=lambda c: c["positive_rate"])

        max_c = max(valid_cohorts, key=lambda c: c["positive_rate"])

        dir_ratio = (
            (min_c["positive_rate"] / max_c["positive_rate"])
            if max_c["positive_rate"] > 0
            else 0.0
        )

        dpd_gap = max_c["positive_rate"] - min_c["positive_rate"]

        worked_ex["disparate_impact_ratio"] = {
            "lowest_cohort": min_c["label"],
            "highest_cohort": max_c["label"],
            "lowest_rate": min_c["positive_rate"],
            "highest_rate": max_c["positive_rate"],
            "ratio": dir_ratio,
        }

        worked_ex["demographic_parity_difference"] = {
            "lowest_cohort": min_c["label"],
            "highest_cohort": max_c["label"],
            "lowest_rate": min_c["positive_rate"],
            "highest_rate": max_c["positive_rate"],
            "gap": dpd_gap,
        }

    return {
        "model_name": context.model_name,
        "dataset_name": context.dataset_name,
        "protected_axis": context.protected_axis,
        "total_subjects": context.total_subjects,
        "model_description": context.model_description,
        "timestamp": context.timestamp,
        "backend": context.backend,
        "backend_status": context.backend_status,
        "provenance": context.provenance,
        "dataset_limitations": list(context.dataset_limitations),
        "metadata": {
            "architecture": model_meta.architecture,
            "parameters": model_meta.parameters,
            "backbone_family": model_meta.backbone_family,
            "input_shape": model_meta.input_shape,
            "tasks": model_meta.tasks,
            "citation": model_meta.citation,
            "license": model_meta.license,
            "intended_use": model_meta.intended_use,
        },
        "exec_summary": exec_summary,
        "reader_findings": prep["reader_findings"],
        "narrative": {
            "verdict_badge": plain_summary.verdict_badge,
            "verdict_title": plain_summary.verdict_title,
            "verdict_narrative": plain_summary.verdict_narrative,
            "worst_offender_narrative": plain_summary.worst_offender_narrative,
            "surrogate_drivers_narrative": plain_summary.surrogate_drivers_narrative,
            "sample_guard_narrative": plain_summary.sample_guard_narrative,
            "top_proxy_factors": plain_summary.top_proxy_factors,
        },
        "headline_cards": headline_cards,
        "cohort_cards": cohort_cards,
        "worked_example": worked_ex if worked_ex else None,
        "global_explanation": global_exp,
        "skin_tone_evidence": [
            {
                "ita_value": explanation.ita_value,
                "category": explanation.ita_category,
                "subgroup": explanation.subgroup,
                "metric": explanation.metric_name,
                "details": explanation.details,
                "measurement_method": None,
                "source": None,
            }
            for explanation in (context.explanations or context.attributions)
            if explanation.ita_value is not None
        ],
        "fitzpatrick_reference": FITZPATRICK_ITA_REFERENCE,
        "visual_explainability": {
            "paths": list(
                context.visual_explainability_paths
                or getattr(context, "visual_explainability", None)
                or []
            ),
            "metadata": list(
                getattr(context, "visual_explainability_metadata", []) or []
            ),
            "unavailable_reason": gradcam_unavailable_reason,
            "has_visuals": bool(
                context.visual_explainability_paths
                or getattr(context, "visual_explainability", None)
            ),
        },
        "cli_command": cli_command,
    }


def load_canonical_presets(repo_root: Path | None = None) -> dict[str, Any]:
    """Load lossless ReportContext payloads for the 5 canonical models.



    Parameters

    ----------

    repo_root : Path | None

        Root path of the repository containing the report/ directory.

        Defaults to current working directory.



    Returns

    -------

    dict[str, Any]

        Dictionary of serialized model payloads and Pareto frontier trade-off points.

    """

    if repo_root:
        root = Path(repo_root).resolve()
    elif (Path.cwd() / "report").is_dir():
        root = Path.cwd().resolve()
    else:
        root = Path(__file__).resolve().parents[3]

    report_dir = root / "report"

    # Canonical model manifest definitions

    manifest_specs: list[dict[str, Any]] = [
        {
            "id": "resnet34",
            "file": "audit_report_val_resnet_race.html",
            "short_name": "ResNet-34",
            "params_m": 21.3,
            "csv_file": "data/processed/fairface_predictions_val.csv",
        },
        {
            "id": "resnet50",
            "file": "audit_report_val_resnet50_race.html",
            "short_name": "ResNet-50",
            "params_m": 25.6,
            "csv_file": "data/processed/fairface_predictions_resnet50_val.csv",
        },
        {
            "id": "vitb16_gc1",
            "file": "audit_report_val_mobilenet_race.html",
            "short_name": "ViT-B/16 gc-1",
            "params_m": 85.8,
            "csv_file": "data/processed/fairface_predictions_mobilenet_val.csv",
        },
        {
            "id": "vitb16_gc2",
            "file": "audit_report_val_vit_race.html",
            "short_name": "ViT-B/16 gc-2",
            "params_m": 85.8,
            "csv_file": "data/processed/fairface_predictions_vit_val.csv",
        },
        {
            "id": "siglip",
            "file": "audit_report_val_siglip_race.html",
            "short_name": "SigLIP",
            "params_m": 92.9,
            "csv_file": "data/processed/fairface_predictions_siglip_val.csv",
        },
    ]

    # Installed copies ship without these reports; only a partial set is a fault.
    missing_level = (
        logging.WARNING
        if any((report_dir / spec["file"]).is_file() for spec in manifest_specs)
        else logging.DEBUG
    )

    presets: dict[str, Any] = {}

    pareto_points: list[dict[str, Any]] = []

    for spec in manifest_specs:
        report_path = report_dir / spec["file"]

        if not report_path.is_file():
            logger.log(
                missing_level,
                "Canonical report not found at %s; skipping preset %s.",
                report_path,
                spec["id"],
            )

            continue

        context = extract_metrics_and_context_from_html(report_path)

        if context is None:
            logger.warning("Failed to extract lossless context from %s.", report_path)

            continue

        serialized = serialize_report_context_for_ui(
            context,
            cli_args={
                "predictions_file": spec["csv_file"],
                "protected_attr": context.protected_axis,
                "backend": context.backend,
                "bca_resamples": 1000,
                "model_name": context.model_name,
                "dataset": "fairface",
                "output_report": spec["file"],
            },
        )

        presets[spec["id"]] = serialized

        # Extract DIR (Selection Parity) and EOD (Error Parity) for Pareto scatter

        dir_val: float | None = None

        eod_val: float | None = None

        dpd_val: float | None = None

        eop_val: float | None = None

        for card in serialized["headline_cards"]:
            if card["label"] == "DIR":
                dir_val = card["value"]

            elif card["label"] == "EOD":
                eod_val = card["value"]

            elif card["label"] == "DPD":
                dpd_val = card["value"]

            elif card["label"] == "EOP":
                eop_val = card["value"]

        in_quadrant = (dir_val is not None and dir_val >= 0.80) and (
            eod_val is not None and eod_val <= 0.10
        )

        pareto_points.append(
            {
                "model_id": spec["id"],
                "short_name": spec["short_name"],
                "model_name": context.model_name,
                "architecture": serialized["metadata"]["architecture"],
                "params_m": spec["params_m"],
                "dir": dir_val,
                "eod": eod_val,
                "dpd": dpd_val,
                "eop": eop_val,
                "in_target_quadrant": in_quadrant,
                "status": serialized.get("narrative", {}).get(
                    "verdict_badge",
                    serialized.get("exec_summary", {}).get("worst_status", "WARN"),
                ),
            }
        )

    return {
        "presets": presets,
        "pareto_points": pareto_points,
        "default_preset": "resnet34"
        if "resnet34" in presets
        else (next(iter(presets.keys())) if presets else ""),
    }
