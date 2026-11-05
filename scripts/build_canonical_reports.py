#!/usr/bin/env python3
"""Build and compile canonical compliance dossiers and companion PDFs.

Executes the BiasAperture statistical engine (dual-backend Fairlearn + AIF360,
1,000 stratified BCa bootstrap resamples, Pearson's chi-squared independence
tests, and demographic surrogate feature attributions) across the canonical
vision models, generating standalone offline HTML reports and companion A4 PDFs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "src", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from build_reference_audit import (  # noqa: E402
    confusion_counts,
    read_records,
)

from bias_aperture.explainability import (  # noqa: E402
    ShapExplainerEngine,
)
from bias_aperture.fairness import CrossValidationOrchestrator  # noqa: E402
from bias_aperture.report.generator import (  # noqa: E402
    HTMLReportGenerator,
    ReportContext,
)
from bias_aperture.report.metadata_registry import (  # noqa: E402
    ModelMetadataRegistry,
)
from bias_aperture.report.pdf import convert_html_to_pdf  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("build_canonical_reports")

REPORT_MODELS = [
    {
        "id": "resnet34",
        "name": "FairFace ResNet-34 Multi-Task Classifier",
        "report_basename": "audit_report_val_resnet_race",
        "records_file": ROOT / "docs/research/reference_audit_records.csv",
        "description": (
            "Benchmark numerical reference: ImageNet-pretrained ResNet-34 "
            "terminating in an 18-unit multi-task linear head (race=7, gender=2, "
            "age=9). Retained prediction export."
        ),
        "hf_repo": "dchen236/FairFace",
        "checkpoint": "historical baseline export",
    },
    {
        "id": "resnet50",
        "name": "ResNet-50 (FairFace Baseline)",
        "report_basename": "audit_report_val_resnet50_race",
        "records_file": ROOT / "docs/research/records_resnet50.csv",
        "description": (
            "Deep residual network (25.6M parameters) fine-tuned for perceived "
            "gender classification (crangana/trained-gender, commit 5cdda77). "
            "Regenerated on NVIDIA L4 GPU."
        ),
        "hf_repo": "crangana/trained-gender",
        "checkpoint": "5cdda77753659b5a2910b793914f6edf98fc9600",
    },
    {
        "id": "vitb16_gc1",
        "name": "ViT-B/16 gc-1 (Rizvandwiki Gender Classification)",
        "report_basename": "audit_report_val_mobilenet_race",
        "records_file": ROOT / "docs/research/records_vitb16_gc1.csv",
        "description": (
            "Vision Transformer (85.8M parameters, "
            "google/vit-base-patch16-224-in21k) fine-tuned for gender "
            "classification (rizvandwiki/gender-classification). Corrected "
            "provenance for checkpoint historically mislabelled MobileNetV2; "
            "regenerated on NVIDIA L4 GPU."
        ),
        "hf_repo": "rizvandwiki/gender-classification",
        "checkpoint": "a2f647970d4cff44e59dbb5f90374e2ba097d91e",
    },
    {
        "id": "vitb16_gc2",
        "name": "ViT-B/16 gc-2 (Rizvandwiki Gender Classification 2)",
        "report_basename": "audit_report_val_vit_race",
        "records_file": ROOT / "docs/research/records_vitb16_gc2.csv",
        "description": (
            "Vision Transformer Base (85.8M parameters) fine-tuned for gender "
            "classification (rizvandwiki/gender-classification-2, commit df8baee). "
            "Regenerated on NVIDIA L4 GPU."
        ),
        "hf_repo": "rizvandwiki/gender-classification-2",
        "checkpoint": "df8baee12e3e57f12e873cb7386d34e2b02e7dc9",
    },
    {
        "id": "siglip",
        "name": "SigLIP (Realistic Gender Classification)",
        "report_basename": "audit_report_val_siglip_race",
        "records_file": ROOT / "docs/research/records_siglip.csv",
        "description": (
            "Contrastive vision-language foundation model (92.9M parameters, "
            "google/siglip-base-patch16-224) fine-tuned for perceived gender "
            "classification (prithivMLmods/Realistic-Gender-Classification). "
            "Regenerated on NVIDIA L4 GPU."
        ),
        "hf_repo": "prithivMLmods/Realistic-Gender-Classification",
        "checkpoint": "b24f5a639be582a2082b20fb9759c53326eb2da7",
    },
]

STANDARD_LIMITATIONS = [
    "FairFace demographic categories describe human annotations of perceived "
    "facial attributes, including binary gender ('Male' / 'Female'); they are not "
    "self-reported identities, ground-truth biological realities, or objective "
    "skin tone.",
    "Positive class designates predicted 'Male'; this is a binary classifier "
    "convention, not a beneficial employment selection or welfare outcome. "
    "Group base-rate differences in annotations yield intrinsic demographic "
    "disparity even for a perfect classifier (DPD=0.1839).",
    "Model inferences evaluate specific released checkpoint weights and "
    "preprocessing pipelines; observed disparities do not isolate architecture "
    "as an isolated causal factor.",
    "Feature attributions derive from an additive logistic surrogate over "
    "categorical demographic features, identifying statistical associations in "
    "prediction space; they do not provide causal image-space explanations.",
    "Diagnostic thresholds and parity badges (PASS / WARN / FAIL) represent "
    "project audit policies and regulatory risk indicators under EU AI Act "
    "Art. 10 and NIST AI RMF; they do not constitute statutory compliance "
    "certifications or judicial findings.",
]


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_and_render_model(
    m: dict[str, Any], report_dir: Path, resamples: int = 1000
) -> Path:
    m_name = m["name"]
    records_path = m["records_file"]
    base_name = m["report_basename"]
    logger.info("=" * 70)
    logger.info("Processing canonical report for %s...", m_name)
    start_t = time.perf_counter()

    records = read_records(records_path)
    counts = confusion_counts(records)
    n_total = len(records)
    logger.info("Ingested %d records from %s", n_total, records_path.name)

    orchestrator = CrossValidationOrchestrator()
    metrics, divergences = orchestrator.run(
        records, protected_attr="race", n_bootstrap_resamples=resamples
    )
    if divergences:
        logger.warning("%s: %d backend divergences detected", m_name, len(divergences))

    # Explainability: surrogate attribution on flagged disparities
    explainer = ShapExplainerEngine()
    explanations = []
    for metric in metrics:
        if explainer.should_explain(metric):
            exp_res = explainer.explain_disparity(metric, records=records)
            explanations.append(exp_res)

    logger.info(
        "Computed %d metrics and %d surrogate explanations",
        len(metrics),
        len(explanations),
    )

    meta = ModelMetadataRegistry.resolve(
        m_name, target_axis="race", custom_description=m["description"]
    )

    provenance = {
        "model_id": m["id"],
        "model_name": meta.name,
        "parameters": meta.parameters,
        "architecture": meta.architecture,
        "hf_repository": m["hf_repo"],
        "checkpoint_commit": m["checkpoint"],
        "task_name": "binary perceived gender classification",
        "positive_label": "Male",
        "negative_label": "Female",
        "protected_axis": "race",
        "evaluation_cohort": "FairFace validation cohort (N=10,954)",
        "bootstrap_resamples": resamples,
        "bootstrap_seed": 42,
        "significance_alpha": 0.05,
        "execution_platform": platform.platform(),
        "input_records_sha256": sha256_path(records_path),
    }

    subgroup_support = {
        label: {
            "positive_n": g["tp"] + g["fn"],
            "negative_n": g["tn"] + g["fp"],
        }
        for label, g in counts.items()
    }

    context = ReportContext(
        metrics=metrics,
        model_name=meta.name,
        model_description=m["description"],
        dataset_name="FairFace Benchmark Dataset",
        protected_axis="race",
        total_subjects=n_total,
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        explanations=explanations,
        attributions=explanations,
        backend="dual",
        backend_status=(
            f"Both backend executions completed; {len(divergences)} "
            "point-estimate discrepancies detected."
        ),
        dataset_limitations=STANDARD_LIMITATIONS,
        subgroup_support=subgroup_support,
        cohort_counts=counts,
        provenance=provenance,
    )

    report_dir.mkdir(parents=True, exist_ok=True)
    html_path = report_dir / f"{base_name}.html"
    pdf_path = report_dir / f"{base_name}.pdf"

    HTMLReportGenerator().save(context, html_path)
    logger.info("Saved HTML report: %s", html_path)

    convert_html_to_pdf(html_path, pdf_path)
    logger.info("Exported A4 companion PDF: %s", pdf_path)

    manifest_data = {
        "version": 1,
        "model_id": m["id"],
        "model_name": meta.name,
        "provenance": provenance,
        "outputs": {
            html_path.name: {
                "sha256": sha256_path(html_path),
                "bytes": html_path.stat().st_size,
            },
            pdf_path.name: {
                "sha256": sha256_path(pdf_path),
                "bytes": pdf_path.stat().st_size,
            },
        },
        "records_sha256": sha256_path(records_path),
        "runtime_seconds": round(time.perf_counter() - start_t, 2),
    }
    manifest_path = report_dir / f"{base_name}.manifest.json"
    manifest_path.write_text(
        json.dumps(manifest_data, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    logger.info("Finished %s in %.2fs", m_name, manifest_data["runtime_seconds"])
    return html_path


def main() -> int:
    report_dir = ROOT / "report"
    logger.info(
        "Building canonical reports in %s for %d models...",
        report_dir,
        len(REPORT_MODELS),
    )
    start_total = time.perf_counter()

    for m in REPORT_MODELS:
        audit_and_render_model(m, report_dir=report_dir, resamples=1000)

    total_time = time.perf_counter() - start_total
    logger.info(
        "All %d canonical reports built in %.2fs!",
        len(REPORT_MODELS),
        total_time,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
