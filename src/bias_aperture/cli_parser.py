"""Argument definitions and parser construction for the command-line interface."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any


def _add_audit_arguments(parser: argparse.ArgumentParser) -> None:
    """Configure arguments for the audit command."""
    parser.add_argument(
        "--config",
        "-c",
        type=Path,
        default=None,
        help=(
            "Path to YAML audit configuration file (e.g., configs/audit_default.yaml)."
        ),
    )
    parser.add_argument(
        "--predictions-file",
        "-i",
        type=Path,
        default=None,
        help="Path to predictions CSV/JSON file.",
    )
    parser.add_argument(
        "--true-label-col",
        type=str,
        default="true_label",
        help="Column name containing ground-truth labels (default: true_label).",
    )
    parser.add_argument(
        "--predicted-label-col",
        type=str,
        default="predicted_label",
        help="Column name containing predictions (default: predicted_label).",
    )
    parser.add_argument(
        "--race-col",
        type=str,
        default="race",
        help="Column name containing race labels (default: race).",
    )
    parser.add_argument(
        "--gender-col",
        type=str,
        default="gender",
        help="Column name containing gender labels (default: gender).",
    )
    parser.add_argument(
        "--age-col",
        type=str,
        default="age",
        help="Column name containing age labels (default: age).",
    )
    parser.add_argument(
        "--protected-attr",
        "-a",
        type=str,
        default="race",
        choices=["race", "gender", "age", "race_gender"],
        help=(
            "Demographic protected axis (default: race, "
            "supports intersectional: race_gender)."
        ),
    )
    parser.add_argument(
        "--backend",
        type=str,
        default="dual",
        choices=["dual", "fairlearn", "aif360"],
        help=(
            "Fairness metric computation backend: dual consensus (default), "
            "fairlearn, or aif360."
        ),
    )
    parser.add_argument(
        "--bca-resamples",
        "--bca-bootstrap",
        dest="bca_resamples",
        type=int,
        default=1000,
        help="Number of stratified BCa bootstrap resamples (default: 1000, min: 1000).",
    )
    parser.add_argument(
        "--output-report",
        "-o",
        type=Path,
        default=Path("bias_aperture_report.html"),
        help="Output report destination path.",
    )
    parser.add_argument(
        "--format",
        "-f",
        type=str,
        default=None,
        choices=["html", "pdf", "both"],
        help=(
            "Output report format: html, pdf, or both "
            "(default: auto-detected from output file suffix, otherwise html)."
        ),
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default="fairface",
        choices=["fairface", "utkface", "custom"],
        help="Dataset adapter: fairface (default), utkface, or custom labels.",
    )
    parser.add_argument(
        "--model-name",
        type=str,
        default="FairFace ResNet-34 Multi-Task Classifier",
        help="Model name for Model Card presentation.",
    )
    parser.add_argument(
        "--dataset-name",
        type=str,
        default="FairFace Benchmark Dataset",
        help="Dataset name for presentation.",
    )
    parser.add_argument(
        "--model-description",
        type=str,
        default=None,
        help=(
            "Custom model description for Model Card presentation (auto-resolved if "
            "omitted)."
        ),
    )
    parser.add_argument(
        "--explain",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Enable demographic surrogate attribution on flagged "
            "disparities (default: True)."
        ),
    )
    # Optional visual explainability (Grad-CAM, GMAR, Contrastive, Eigen-CAM)
    parser.add_argument(
        "--explainability",
        type=str,
        default="shap",
        choices=[
            "shap",
            "gradcam",
            "occlusion",
            "gmar",
            "contrastive",
            "eigencam",
            "auto",
        ],
        help=(
            "Explainability mode: shap (default), gradcam (CNNs), "
            "occlusion (ViTs/model-agnostic), gmar (legacy ViT rollout), "
            "contrastive (SigLIP/CLIP), eigencam (Edge CNNs), or auto."
        ),
    )
    parser.add_argument(
        "--gradcam",
        dest="explainability",
        action="store_const",
        const="gradcam",
        help="Enable optional Grad-CAM visual heatmaps alongside SHAP.",
    )
    parser.add_argument(
        "--gradcam-sample-size",
        type=int,
        default=100,
        help="Number of images to sample for Grad‑CAM visual explanations.",
    )
    parser.add_argument(
        "--gradcam-image-dir",
        type=Path,
        default=None,
        help=(
            "Directory containing raw face images for Grad‑CAM heatmap generation "
            "(e.g. data/raw/fairface/detected_faces/val). If omitted or images cannot "
            "be retrieved, the report explicitly notes that Grad‑CAM results are not "
            "available rather than displaying heatmaps on synthetic or dummy images."
        ),
    )
    parser.add_argument(
        "--gradcam-model-name",
        type=str,
        default=None,
        help=(
            "HuggingFace repo ID of the checkpoint to use for Grad‑CAM "
            "(default: 'crangana/trained-gender', the FairFace ResNet-34 that "
            "produced the canonical benchmark predictions). Override only when "
            "auditing predictions from a different model."
        ),
    )


def _add_direct_audit_arguments(parser: argparse.ArgumentParser) -> None:
    """Configure arguments for the one-click direct-audit subcommand."""
    parser.add_argument(
        "--model-id",
        type=str,
        default="crangana/trained-gender",
        help="Hugging Face gender classifier ID (default: crangana/trained-gender).",
    )
    parser.add_argument(
        "--model-name",
        type=str,
        default=None,
        help="Optional display name for the compliance dossier.",
    )
    parser.add_argument(
        "--dataset-source",
        type=str,
        default="auto",
        choices=["auto", "local", "hf_fairface", "public_url"],
        help="Dataset provisioning source (default: auto).",
    )
    parser.add_argument(
        "--dataset-url",
        type=str,
        default=None,
        help="Public HTTPS .zip or Google Drive URL when dataset-source is public_url.",
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=None,
        help="Local target directory for FairFace images and labels.",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=700,
        help="Stratified validation sample size (default: 700; 10954 for full split).",
    )
    parser.add_argument(
        "--protected-attr",
        "-a",
        type=str,
        default="race",
        choices=["race", "gender", "age", "race_gender"],
        help="Demographic protected axis (default: race).",
    )
    parser.add_argument(
        "--backend",
        type=str,
        default="dual",
        choices=["dual", "fairlearn", "aif360"],
        help="Fairness backend mode (default: dual).",
    )
    parser.add_argument(
        "--bca-resamples",
        type=int,
        default=1000,
        help="Number of stratified BCa bootstrap resamples (default: 1000).",
    )
    parser.add_argument(
        "--explainability",
        type=str,
        default="auto",
        choices=[
            "none",
            "shap",
            "auto",
            "gradcam",
            "occlusion",
            "gmar",
            "contrastive",
            "eigencam",
        ],
        help="Visual XAI mode alongside Surrogate SHAP (default: auto).",
    )
    parser.add_argument(
        "--visual-xai-samples",
        type=int,
        default=14,
        help="Number of stratified images for visual XAI overlays (default: 14).",
    )
    parser.add_argument(
        "--force-rerun",
        action="store_true",
        default=False,
        help="Bypass cached prediction CSV and re-run model inference.",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        choices=["auto", "cpu", "cuda", "mps"],
        help="Compute device for inference (default: auto).",
    )
    parser.add_argument(
        "--output-report",
        "-o",
        type=Path,
        default=Path("bias_aperture_direct_report.html"),
        help="Output report destination path.",
    )
    parser.add_argument(
        "--format",
        "-f",
        type=str,
        default=None,
        choices=["html", "pdf", "both"],
        help="Output report format (html, pdf, or both).",
    )


def _add_ui_arguments(parser: argparse.ArgumentParser) -> None:
    """Configure arguments for the ui / gui subcommands."""
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Host address for the local web Audit Studio (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        default=8501,
        help="Port for the local web Audit Studio server (default: 8501).",
    )
    parser.add_argument(
        "--open-browser",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Automatically open the Audit Studio in the default web "
            "browser (default: True)."
        ),
    )
    parser.add_argument(
        "--export-static",
        type=Path,
        default=None,
        help=(
            "Compile and write the standalone zero-Python Audit Studio HTML file to "
            "the specified path and exit without starting the server."
        ),
    )


def build_parser(
    config_defaults: dict[str, Any] | None = None,
) -> argparse.ArgumentParser:
    """Construct CLI argument parser supporting both flat and subcommand invocation.

    Parameters
    ----------
    config_defaults : dict[str, Any] | None
        Optional dictionary of default parameter values loaded from a
        YAML configuration.
    """
    parser = argparse.ArgumentParser(
        prog="bias-aperture",
        description=(
            "BiasAperture: Diagnostic Demographic Bias Auditing "
            "Platform for Computer Vision."
        ),
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=False)
    audit_parser = subparsers.add_parser(
        "audit",
        help="Audit demographic fairness of predictions.",
        description="Audit demographic fairness of model predictions.",
    )
    _add_audit_arguments(audit_parser)

    ui_parser = subparsers.add_parser(
        "ui",
        help="Launch the interactive web Audit Studio GUI.",
        description=(
            "Launch the interactive web Audit Studio GUI for visual bias auditing."
        ),
    )
    _add_ui_arguments(ui_parser)

    gui_parser = subparsers.add_parser(
        "gui",
        help="Launch the interactive web Audit Studio GUI (alias for 'ui').",
        description=(
            "Launch the interactive web Audit Studio GUI for visual bias auditing."
        ),
    )
    _add_ui_arguments(gui_parser)

    studio_parser = subparsers.add_parser(
        "studio",
        help="Launch the interactive web Audit Studio GUI (alias for 'ui').",
        description=(
            "Launch the interactive web Audit Studio GUI for visual bias auditing."
        ),
    )
    _add_ui_arguments(studio_parser)

    direct_parser = subparsers.add_parser(
        "direct-audit",
        help="Fetch dataset, run Hugging Face gender inference, and audit in one step.",
        description=(
            "One-click pipeline: fetch FairFace (if missing), run batched HF "
            "inference with caching, audit fairness + Surrogate SHAP + visual XAI."
        ),
    )
    _add_direct_audit_arguments(direct_parser)

    _add_audit_arguments(parser)

    if config_defaults:
        parser.set_defaults(**config_defaults)
        audit_parser.set_defaults(**config_defaults)

    return parser
