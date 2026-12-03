"""End-to-end orchestrator for direct dataset fetch -> HF inference -> bias audit."""

from __future__ import annotations

import logging
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from bias_aperture.dataset_fetcher import (
    DEFAULT_FAIRFACE_TARGET_DIR,
    DirectAuditCancelledError,
    fetch_dataset_from_public_url,
    fetch_fairface_from_hf,
)
from bias_aperture.explainability.dispatcher import detect_architecture_family
from bias_aperture.inference import HuggingFaceGenderRunner
from bias_aperture.pipeline import AuditPipeline, AuditResult
from bias_aperture.report.reconciliation_extraction import (
    extract_metrics_and_context_from_html,
)

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int, str], None]

CANONICAL_MODEL_LABELS: dict[str, str] = {
    "crangana/trained-gender": "ResNet-50 (crangana/trained-gender)",
    "rizvandwiki/gender-classification": (
        "ViT-B/16 gc-1 (rizvandwiki/gender-classification)"
    ),
    "rizvandwiki/gender-classification-2": (
        "ViT-B/16 gc-2 (rizvandwiki/gender-classification-2)"
    ),
    "prithivMLmods/Realistic-Gender-Classification": (
        "SigLIP (prithivMLmods/Realistic-Gender-Classification)"
    ),
}


@dataclass(frozen=True, slots=True)
class DirectAuditRequest:
    """Configuration for a one-click direct dataset + model + audit run."""

    model_id: str = "crangana/trained-gender"
    model_name: str | None = None
    dataset_source: str = "auto"  # auto | local | hf_fairface | public_url
    dataset_url: str | None = None
    dataset_root: Path | None = None
    sample_size: int | None = 700
    protected_attr: str = "race"
    backend: str = "dual"
    bca_resamples: int = 1000
    visual_xai: str = "auto"  # none | auto | gradcam | gmar | contrastive | eigencam
    visual_xai_samples: int = 14
    force_rerun: bool = False
    device: str = "auto"
    batch_size: int | None = None
    output_report: Path | None = None
    report_format: str | None = None


@dataclass(frozen=True, slots=True)
class DirectAuditOutcome:
    """Complete output of a direct-audit execution."""

    model_id: str
    model_name: str
    dataset_root: Path
    predictions_csv: Path
    cache_hit: bool
    device: str
    architecture_family: str
    visual_xai_method: str
    visual_xai_paths: tuple[str, ...]
    audit_result: AuditResult
    report_context: Any
    serialized_payload: dict[str, Any]


def _emit(
    progress_cb: ProgressCallback | None,
    stage: str,
    pct: int,
    message: str,
) -> None:
    if progress_cb is not None:
        progress_cb(stage, max(0, min(100, int(pct))), message)


def _check_cancel(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise DirectAuditCancelledError("Direct audit cancelled by user.")


def _resolve_dataset(
    request: DirectAuditRequest,
    *,
    progress_cb: ProgressCallback | None,
    cancel_event: threading.Event | None,
) -> Path:
    from bias_aperture.ui.dataset_scanner import scan_local_fairface

    source = (request.dataset_source or "auto").strip().lower()
    target_root = (
        Path(request.dataset_root).resolve()
        if request.dataset_root is not None
        else DEFAULT_FAIRFACE_TARGET_DIR.resolve()
    )
    required = request.sample_size if request.sample_size is not None else 10954

    def _fetch_progress(stage: str, pct: int, msg: str) -> None:
        # Map fetch 0..100 into overall 0..25%
        _emit(progress_cb, stage, int(pct * 0.25), msg)

    if source == "public_url":
        if not request.dataset_url:
            raise ValueError(
                "dataset_url is required when dataset_source='public_url'."
            )
        fetch_dataset_from_public_url(
            request.dataset_url,
            target_root,
            force=True,
            progress_cb=_fetch_progress,
            cancel_event=cancel_event,
        )
        return target_root

    if source == "local":
        scan = (
            scan_local_fairface(custom_root=target_root)
            if request.dataset_root is not None
            else scan_local_fairface()
        )
        if not scan.get("available"):
            raise FileNotFoundError(
                f"Local FairFace dataset not available: {scan.get('reason')}"
            )
        resolved = Path(scan.get("resolved_dataset_root") or scan["dataset_root"])
        if not resolved.is_absolute():
            resolved = Path(__file__).resolve().parents[2] / resolved
        _emit(
            progress_cb,
            "fetch",
            25,
            f"Verified local FairFace ({scan['image_count']:,} images).",
        )
        return resolved.resolve()

    if source == "hf_fairface":
        fetch_fairface_from_hf(
            target_root,
            sample_size=request.sample_size,
            force=request.force_rerun,
            progress_cb=_fetch_progress,
            cancel_event=cancel_event,
        )
        return target_root

    # source == "auto": check standard local FairFace first, else fetch from HF
    existing = (
        scan_local_fairface(custom_root=target_root)
        if request.dataset_root is not None
        else scan_local_fairface()
    )
    if existing.get("available") and existing.get("image_count", 0) >= required:
        resolved = Path(
            existing.get("resolved_dataset_root") or existing["dataset_root"]
        )
        if not resolved.is_absolute():
            resolved = Path(__file__).resolve().parents[2] / resolved
        _emit(
            progress_cb,
            "fetch",
            25,
            f"Using local FairFace dataset ({existing['image_count']:,} images).",
        )
        return resolved.resolve()

    if request.dataset_url:
        fetch_dataset_from_public_url(
            request.dataset_url,
            target_root,
            force=False,
            progress_cb=_fetch_progress,
            cancel_event=cancel_event,
        )
        return target_root

    fetch_fairface_from_hf(
        target_root,
        sample_size=request.sample_size,
        force=False,
        progress_cb=_fetch_progress,
        cancel_event=cancel_event,
    )
    return target_root


def run_direct_audit(
    request: DirectAuditRequest,
    *,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> DirectAuditOutcome:
    """Execute the full direct dataset -> HF inference -> fairness + XAI audit flow."""
    _check_cancel(cancel_event)

    display_model_name = (
        request.model_name
        or CANONICAL_MODEL_LABELS.get(request.model_id)
        or request.model_id
    )
    visual_xai = (request.visual_xai or "none").strip().lower()
    wants_visual_xai = visual_xai not in ("none", "shap", "")

    # Stage 1: Dataset provisioning (0% -> 25%)
    dataset_root = _resolve_dataset(
        request,
        progress_cb=progress_cb,
        cancel_event=cancel_event,
    )
    _check_cancel(cancel_event)

    # Stage 2 & 3: Model load & inference (25% -> 70%)
    def _inf_progress(stage: str, pct: int, msg: str) -> None:
        if stage == "model_load":
            overall = 25 + int(pct * 0.10)
        else:
            overall = 35 + int(pct * 0.35)
        _emit(progress_cb, stage, overall, msg)

    runner = HuggingFaceGenderRunner(
        request.model_id,
        device=request.device,
        batch_size=request.batch_size,
    )
    inf_res = runner.run(
        dataset_root,
        sample_size=request.sample_size,
        force_rerun=request.force_rerun,
        return_model=wants_visual_xai,
        progress_cb=_inf_progress,
        cancel_event=cancel_event,
    )
    _check_cancel(cancel_event)

    arch_family = detect_architecture_family(
        model=inf_res.model,
        model_name=request.model_id,
    )

    # Stage 4 & 5: Fairness Engine + Surrogate SHAP + Optional Visual XAI (70% -> 95%)
    _emit(
        progress_cb,
        "audit",
        75,
        (
            f"Running dual-backend fairness & Surrogate SHAP "
            f"({inf_res.total_records:,} records)..."
        ),
    )
    explainability_arg = visual_xai if wants_visual_xai else "shap"
    if wants_visual_xai:
        _emit(
            progress_cb,
            "visual_xai",
            85,
            (
                f"Computing architecture-aware visual XAI "
                f"({explainability_arg} / {arch_family.upper()})..."
            ),
        )

    temp_report_path: Path | None = None
    target_report = request.output_report
    if target_report is None:
        tmp = tempfile.NamedTemporaryFile(suffix=".html", delete=False)
        tmp.close()
        temp_report_path = Path(tmp.name)
        target_report = temp_report_path

    try:
        pipeline = AuditPipeline()
        audit_res = pipeline.run(
            predictions_file=inf_res.predictions_csv,
            true_label_col="true_label",
            predicted_label_col="predicted_label",
            race_col="race",
            gender_col="gender",
            age_col="age",
            protected_attr=request.protected_attr,
            backend=request.backend,
            bca_resamples=request.bca_resamples,
            output_report=target_report,
            model_name=display_model_name,
            dataset_name="FairFace Validation Dataset",
            explain=True,
            report_format=request.report_format,
            dataset="fairface",
            explainability=explainability_arg,
            gradcam_sample_size=request.visual_xai_samples,
            gradcam_image_dir=inf_res.images_dir,
            gradcam_model_name=request.model_id,
            model=inf_res.model,
        )
        _check_cancel(cancel_event)

        report_html_path = audit_res.report_path
        if (
            report_html_path is not None
            and report_html_path.suffix.lower() == ".pdf"
            and report_html_path.with_suffix(".html").is_file()
        ):
            report_html_path = report_html_path.with_suffix(".html")

        context = None
        if report_html_path is not None and report_html_path.suffix.lower() == ".html":
            context = extract_metrics_and_context_from_html(report_html_path)

        if (
            context is not None
            and audit_res.visual_explainability_paths
            and not context.visual_explainability_paths
        ):
            context = replace(
                context,
                visual_explainability_paths=audit_res.visual_explainability_paths,
                visual_explainability_metadata=audit_res.visual_explainability_metadata,
            )
        elif (
            context is not None
            and audit_res.visual_explainability_metadata
            and not context.visual_explainability_metadata
        ):
            context = replace(
                context,
                visual_explainability_metadata=audit_res.visual_explainability_metadata,
            )

        if context is None:
            context = getattr(audit_res, "report_context", None)

        if context is None:
            from bias_aperture.report.generator import ReportContext

            context = ReportContext(
                metrics=audit_res.metrics,
                model_name=display_model_name,
                dataset_name="FairFace Validation Dataset",
                protected_axis=request.protected_attr,
                total_subjects=audit_res.records_ingested,
                backend=request.backend,
                backend_status=(
                    f"Direct Hugging Face inference ({request.model_id}) with "
                    f"{audit_res.divergence_count} backend discrepancies."
                ),
                visual_explainability_paths=audit_res.visual_explainability_paths,
                visual_explainability_metadata=audit_res.visual_explainability_metadata,
            )

        from bias_aperture.ui.serializer import serialize_report_context_for_ui

        serialized = serialize_report_context_for_ui(
            context,
            cli_args={
                "predictions_file": str(inf_res.predictions_csv),
                "protected_attr": request.protected_attr,
                "backend": request.backend,
                "bca_resamples": request.bca_resamples,
                "dataset": "fairface",
                "model_name": display_model_name,
                "true_label_col": "true_label",
                "predicted_label_col": "predicted_label",
                "explainability": explainability_arg,
                "gradcam_image_dir": str(inf_res.images_dir),
                "gradcam_model_name": request.model_id,
                "gradcam_sample_size": request.visual_xai_samples,
            },
        )
        serialized["audit_summary"] = {
            "records_ingested": audit_res.records_ingested,
            "validation_warnings": audit_res.validation_warnings,
            "divergence_count": audit_res.divergence_count,
        }
        cards_by_label = {
            c["label"]: c["value"] for c in serialized.get("headline_cards", [])
        }
        dir_val = cards_by_label.get("DIR")
        eod_val = cards_by_label.get("EOD")
        serialized["pareto_update"] = {
            "model_id": "custom",
            "short_name": "Direct Run",
            "model_name": display_model_name,
            "architecture": arch_family.upper(),
            "params_m": 0.0,
            "dir": dir_val,
            "eod": eod_val,
            "dpd": cards_by_label.get("DPD"),
            "eop": cards_by_label.get("EOP"),
            "in_target_quadrant": (dir_val is not None and dir_val >= 0.80)
            and (eod_val is not None and eod_val <= 0.10),
            "status": serialized.get("exec_summary", {}).get("worst_status", "WARN"),
        }
        serialized["direct_meta"] = {
            "model_id": request.model_id,
            "cache_hit": inf_res.cache_hit,
            "device": inf_res.device,
            "architecture_family": arch_family,
            "visual_xai_method": explainability_arg,
            "predictions_csv": str(inf_res.predictions_csv),
            "sample_size": inf_res.total_records,
        }
        vex_root = Path("report/visual_explainability").resolve()
        raw_vex_paths = serialized.get("visual_explainability", {}).get("paths", [])
        mapped_vex_paths: list[str] = []
        for item in raw_vex_paths:
            if isinstance(item, str) and not item.startswith("data:"):
                resolved_item = Path(item).resolve()
                try:
                    rel = resolved_item.relative_to(vex_root).as_posix()
                    mapped_vex_paths.append(f"/api/visual-xai/{rel}")
                    continue
                except ValueError:
                    pass
            mapped_vex_paths.append(item)
        if "visual_explainability" in serialized:
            serialized["visual_explainability"]["paths"] = mapped_vex_paths
            serialized["visual_explainability"]["has_visuals"] = bool(mapped_vex_paths)
    finally:
        if temp_report_path is not None:
            temp_report_path.unlink(missing_ok=True)
            temp_report_path.with_suffix(".pdf").unlink(missing_ok=True)

    _emit(progress_cb, "complete", 100, "Direct audit completed successfully.")
    return DirectAuditOutcome(
        model_id=request.model_id,
        model_name=display_model_name,
        dataset_root=dataset_root,
        predictions_csv=inf_res.predictions_csv,
        cache_hit=inf_res.cache_hit,
        device=inf_res.device,
        architecture_family=arch_family,
        visual_xai_method=explainability_arg,
        visual_xai_paths=audit_res.visual_explainability_paths,
        audit_result=audit_res,
        report_context=context,
        serialized_payload=serialized,
    )
