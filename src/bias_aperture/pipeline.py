"""Reusable audit execution pipeline, independent of CLI argument parsing."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bias_aperture.data_ingestion import DataIngestionPipeline, IngestionConfig
from bias_aperture.explainability import ExplanationResult, ShapExplainerEngine
from bias_aperture.fairness import (
    AIF360Backend,
    CrossValidationOrchestrator,
    FairlearnBackend,
)
from bias_aperture.fairness.base import encode_binary_labels
from bias_aperture.report import HTMLReportGenerator, PDFReportGenerator, ReportContext
from bias_aperture.schema import MetricResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AuditResult:
    """Structured output of a complete audit pipeline execution."""

    records_ingested: int
    validation_warnings: int
    metrics: list[MetricResult]
    divergence_count: int
    explained_count: int
    report_path: Path | None
    gradcam_count: int = 0
    visual_explainability_paths: tuple[str, ...] = ()
    visual_explainability_metadata: tuple[dict[str, Any], ...] = ()
    report_context: ReportContext | None = None


class AuditPipeline:
    """Reusable end-to-end audit runner decoupled from CLI argument parsing.

    Encapsulates the four-stage pipeline (ingestion → fairness engine →
    explainability → report generation) so it can be invoked
    programmatically from tests, notebooks, or the CLI without
    duplicating orchestration logic.
    """

    def run(
        self,
        predictions_file: Path,
        *,
        true_label_col: str = "true_label",
        predicted_label_col: str = "predicted_label",
        race_col: str = "race",
        gender_col: str = "gender",
        age_col: str = "age",
        protected_attr: str = "race",
        backend: str = "dual",
        bca_resamples: int = 1000,
        output_report: Path | None = None,
        model_name: str = "FairFace ResNet-34 Multi-Task Classifier",
        dataset_name: str = "FairFace Benchmark Dataset",
        explain: bool = True,
        model_description: str | None = None,
        report_format: str | None = None,
        dataset: str = "fairface",
        explainability: str = "shap",
        gradcam_sample_size: int = 100,
        gradcam_image_dir: Path | None = None,
        gradcam_model_name: str | None = None,
        model: Any = None,
    ) -> AuditResult:
        """Execute the full audit pipeline and return structured results."""

        # 1. Ingestion
        logger.info("Ingesting predictions from: %s", predictions_file)
        logger.info("Dataset benchmark adapter: %s", dataset)
        logger.info("Protected demographic axis: %s", protected_attr)
        logger.info("Computational backend: %s", backend)
        logger.info("Bootstrap resamples (BCa): %d", bca_resamples)

        if (
            dataset.lower() == "utkface"
            and dataset_name == "FairFace Benchmark Dataset"
        ):
            dataset_name = "UTKFace Benchmark Dataset"
        elif (
            dataset.lower() == "custom" and dataset_name == "FairFace Benchmark Dataset"
        ):
            dataset_name = "Custom Dataset"

        # Self-healing column name resolution for standard FairFace CSV layouts
        if predictions_file.suffix.lower() == ".csv" and predictions_file.exists():
            try:
                with predictions_file.open("r", encoding="utf-8-sig") as f:
                    first_line = f.readline().lstrip("\ufeff").strip()
                headers = [h.strip() for h in first_line.split(",")]
                if race_col not in headers and "subgroup_race" in headers:
                    race_col = "subgroup_race"
                if gender_col not in headers and "subgroup_gender" in headers:
                    gender_col = "subgroup_gender"
                if age_col not in headers and "subgroup_age" in headers:
                    age_col = "subgroup_age"
                if true_label_col not in headers:
                    if f"true_{protected_attr}" in headers:
                        true_label_col = f"true_{protected_attr}"
                    elif protected_attr == "race_gender" and "true_race" in headers:
                        true_label_col = "true_race"
                if predicted_label_col not in headers:
                    if f"predicted_{protected_attr}" in headers:
                        predicted_label_col = f"predicted_{protected_attr}"
                    elif (
                        protected_attr == "race_gender" and "predicted_race" in headers
                    ):
                        predicted_label_col = "predicted_race"
            except Exception as exc:
                logger.debug("Column auto-detection skipped: %s", exc)

        ingestion = DataIngestionPipeline(
            config=IngestionConfig(
                true_label_col=true_label_col,
                predicted_label_col=predicted_label_col,
                race_col=race_col,
                gender_col=gender_col,
                age_col=age_col,
                dataset=dataset,
            )
        )
        result = ingestion.ingest_file(predictions_file)
        records = result.records
        summary = result.validation_summary

        logger.info(
            "Ingested %d valid records (%d validation warnings/errors).",
            len(records),
            len(summary.issues),
        )
        if not records:
            logger.error("No valid SubjectRecords extracted.")
            return AuditResult(
                records_ingested=0,
                validation_warnings=len(summary.issues),
                metrics=[],
                divergence_count=0,
                explained_count=0,
                report_path=None,
                gradcam_count=0,
            )

        # 2. Fairness Engine
        logger.info("Running fairness estimation backend(s) [%s]...", backend)
        orchestrator = self._select_orchestrator(backend)
        metrics, divergences = orchestrator.run(
            records,
            protected_attr=protected_attr,
            n_bootstrap_resamples=bca_resamples,
        )

        logger.info("Evaluated %d metric rows across demographic strata.", len(metrics))
        if divergences:
            logger.warning("%d cross-backend divergences detected.", len(divergences))

        # 3. Conditional Explainability
        explanations: list[ExplanationResult] = []
        visual_explainability_paths: list[str] = []
        visual_explainability_metadata: list[dict[str, Any]] = []
        if explain:
            # Additive Logistic Surrogate (SHAP) is the core tabular explainer
            explanations = list(self._run_explainability(metrics, records))

            # Optional architecture-aware visual explainability
            from bias_aperture.explainability.dispatcher import (
                VISUAL_EXPLAINABILITY_METHODS,
                resolve_visual_explainer,
            )

            if explainability in VISUAL_EXPLAINABILITY_METHODS:
                safe_model_name = (
                    re.sub(r"[^\w\-.]", "_", model_name).strip("_") or "model"
                )
                visual_explainer = resolve_visual_explainer(
                    explainability,
                    model=model or getattr(self, "_model", None),
                    sample_size=gradcam_sample_size,
                    output_dir=Path("report/visual_explainability") / safe_model_name,
                    image_dir=gradcam_image_dir,
                    model_name=gradcam_model_name,
                    display_model_name=model_name,
                )
                visual_explanations = visual_explainer.run(
                    records=records,
                    predictions=metrics,
                )
                explanations.extend(visual_explanations)
                visual_explainability_paths = list(
                    getattr(visual_explainer, "generated_paths", [])
                )
                visual_explainability_metadata = list(
                    getattr(visual_explainer, "generated_metadata", [])
                )
        explained_count = sum(bool(e.feature_attributions) for e in explanations)

        # 4. Report Generation
        backend_status = (
            "Cross-library validation incomplete. Unavailable backend(s): "
            + ", ".join(orchestrator.backend_failures)
            if orchestrator.backend_failures
            else (
                f"Both backend executions completed; {len(divergences)} "
                "point-estimate discrepancies detected."
                if backend == "dual"
                else "Single backend execution; no cross-library validation."
            )
        )
        report_context = self._build_report_context(
            metrics=metrics,
            records=records,
            model_name=model_name,
            dataset_name=dataset_name,
            protected_attr=protected_attr,
            explanations=explanations,
            backend=backend,
            backend_status=backend_status,
            model_description=model_description,
            dataset_limitations=result.label_limitations,
            visual_explainability_paths=visual_explainability_paths,
            visual_explainability_metadata=visual_explainability_metadata,
        )
        saved_path: Path | None = None
        if output_report is not None:
            saved_path = self._generate_report(
                metrics=metrics,
                records=records,
                output_report=output_report,
                model_name=model_name,
                dataset_name=dataset_name,
                protected_attr=protected_attr,
                explanations=explanations,
                backend=backend,
                backend_status=backend_status,
                model_description=model_description,
                report_format=report_format,
                dataset_limitations=result.label_limitations,
                visual_explainability_paths=visual_explainability_paths,
                visual_explainability_metadata=visual_explainability_metadata,
                report_context=report_context,
            )

        return AuditResult(
            records_ingested=len(records),
            validation_warnings=len(summary.issues),
            metrics=metrics,
            divergence_count=len(divergences),
            explained_count=explained_count,
            report_path=saved_path,
            gradcam_count=len(visual_explainability_paths),
            visual_explainability_paths=tuple(visual_explainability_paths),
            visual_explainability_metadata=tuple(visual_explainability_metadata),
            report_context=report_context,
        )

    @staticmethod
    def _select_orchestrator(backend: str) -> CrossValidationOrchestrator:
        """Instantiate the orchestrator with the requested backend(s)."""
        if backend == "fairlearn":
            return CrossValidationOrchestrator(backends=[FairlearnBackend()])
        elif backend == "aif360":
            return CrossValidationOrchestrator(backends=[AIF360Backend()])
        return CrossValidationOrchestrator()

    @staticmethod
    def _run_explainability(
        metrics: list[MetricResult],
        records: list,
    ) -> list[ExplanationResult]:
        """Retain surrogate associations and unavailable statuses for reporting."""
        logger.info(
            "Running demographic surrogate attribution on flagged disparities..."
        )
        explainer = ShapExplainerEngine()
        explanations = []
        for m in metrics:
            if explainer.should_explain(m):
                exp_res = explainer.explain_disparity(m, records=records)
                explanations.append(exp_res)
                if exp_res.feature_attributions:
                    top_feat = list(exp_res.feature_attributions.items())[0]
                    logger.info(
                        "    -> Flagged [%s | %s]: top proxy driver = %s (%.3f)",
                        m.metric_name,
                        m.subgroup,
                        top_feat[0],
                        top_feat[1],
                    )
        explained_count = sum(bool(e.feature_attributions) for e in explanations)
        logger.info(
            "Generated targeted attributions for %d statistically flagged disparities.",
            explained_count,
        )
        return explanations

    @staticmethod
    def _build_report_context(
        metrics: list[MetricResult],
        records: list,
        model_name: str,
        dataset_name: str,
        protected_attr: str,
        explanations: list[ExplanationResult],
        backend: str,
        backend_status: str,
        model_description: str | None = None,
        dataset_limitations: tuple[str, ...] = (),
        visual_explainability_paths: Sequence[str] = (),
        visual_explainability_metadata: Sequence[dict[str, Any]] = (),
    ) -> ReportContext:
        """Assemble a complete ReportContext with cohort counts and provenance."""
        context_kwargs: dict[str, Any] = {
            "metrics": metrics,
            "model_name": model_name,
            "dataset_name": dataset_name,
            "protected_axis": protected_attr,
            "total_subjects": len(records),
            "explanations": explanations,
            "attributions": explanations,
            "backend": backend,
            "backend_status": backend_status,
            "dataset_limitations": dataset_limitations,
            "visual_explainability_paths": visual_explainability_paths,
            "visual_explainability_metadata": tuple(visual_explainability_metadata),
        }
        truth, predictions = encode_binary_labels(
            [record.true_label for record in records],
            [record.predicted_label for record in records],
        )
        cohort_counts: dict[str, dict[str, int]] = {}
        for record, actual, predicted in zip(records, truth, predictions, strict=True):
            if hasattr(record, protected_attr):
                label = str(getattr(record, protected_attr))
            else:
                label = "_".join(
                    str(getattr(record, axis)) for axis in protected_attr.split("_")
                )
            counts = cohort_counts.setdefault(
                label, {"n": 0, "tp": 0, "fn": 0, "fp": 0, "tn": 0}
            )
            counts["n"] += 1
            outcome = (
                "tp"
                if actual and predicted
                else "fn"
                if actual
                else "fp"
                if predicted
                else "tn"
            )
            counts[outcome] += 1
        labels = sorted(
            {record.true_label for record in records}
            | {record.predicted_label for record in records}
        )
        positive_label = labels[-1] if len(labels) == 2 else "unobserved positive class"
        negative_label = labels[0] if labels else "unobserved negative class"
        if len(labels) == 1 and labels[0] in ("1", "True", "true"):
            positive_label, negative_label = labels[0], "unobserved negative class"
        context_kwargs.update(
            cohort_counts=cohort_counts,
            subgroup_support={
                label: {
                    "positive_n": counts["tp"] + counts["fn"],
                    "negative_n": counts["tn"] + counts["fp"],
                }
                for label, counts in cohort_counts.items()
            },
            provenance={
                "positive_label": positive_label,
                "negative_label": negative_label,
                "task_name": "binary classification on supplied task labels",
                "scope": "validated input records; inference lineage not supplied",
            },
        )
        if model_description:
            context_kwargs["model_description"] = model_description

        return ReportContext(**context_kwargs)

    @staticmethod
    def _generate_report(
        metrics: list[MetricResult],
        records: list,
        output_report: Path,
        model_name: str,
        dataset_name: str,
        protected_attr: str,
        explanations: list[ExplanationResult],
        backend: str,
        backend_status: str,
        model_description: str | None = None,
        report_format: str | None = None,
        dataset_limitations: tuple[str, ...] = (),
        visual_explainability_paths: Sequence[str] = (),
        visual_explainability_metadata: Sequence[dict[str, Any]] = (),
        report_context: ReportContext | None = None,
    ) -> Path:
        """Compile and save compliance reports in HTML, PDF, or both formats."""
        logger.info("Compiling offline compliance report to: %s...", output_report)
        context = report_context or AuditPipeline._build_report_context(
            metrics=metrics,
            records=records,
            model_name=model_name,
            dataset_name=dataset_name,
            protected_attr=protected_attr,
            explanations=explanations,
            backend=backend,
            backend_status=backend_status,
            model_description=model_description,
            dataset_limitations=dataset_limitations,
            visual_explainability_paths=visual_explainability_paths,
            visual_explainability_metadata=visual_explainability_metadata,
        )

        # Resolve format: explicit flag overrides file extension, otherwise auto-detect
        target_path = Path(output_report).resolve()
        fmt = (report_format or "").strip().lower()
        if not fmt:
            fmt = "pdf" if target_path.suffix.lower() == ".pdf" else "html"

        if fmt == "pdf":
            target_pdf = (
                target_path
                if target_path.suffix.lower() == ".pdf"
                else target_path.with_suffix(".pdf")
            )
            pdf_generator = PDFReportGenerator()
            saved_path = pdf_generator.save(context, target_pdf, keep_html=False)
            logger.info(
                "Audit complete. Standalone PDF report saved to: %s", saved_path
            )
            return saved_path
        elif fmt == "both":
            target_pdf = (
                target_path
                if target_path.suffix.lower() == ".pdf"
                else target_path.with_suffix(".pdf")
            )
            target_html = target_pdf.with_suffix(".html")
            pdf_generator = PDFReportGenerator()
            saved_path = pdf_generator.save(context, target_pdf, keep_html=True)
            logger.info(
                "Audit complete. Dual format reports saved to: %s and %s",
                target_html,
                target_pdf,
            )
            return saved_path
        else:
            target_html = (
                target_path.with_suffix(".html")
                if target_path.suffix.lower() == ".pdf"
                else target_path
            )
            generator = HTMLReportGenerator()
            saved_path = generator.save(context, target_html)
            logger.info(
                "Audit complete. Standalone HTML report saved to: %s", saved_path
            )
            return saved_path
