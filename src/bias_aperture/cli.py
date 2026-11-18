"""Command-line entry point for BiasAperture audits."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

from bias_aperture.cli_parser import (
    _add_audit_arguments,
    _add_ui_arguments,
    build_parser,
)
from bias_aperture.config import load_audit_config
from bias_aperture.pipeline import AuditPipeline, AuditResult

logger = logging.getLogger(__name__)

__all__ = [
    "AuditPipeline",
    "AuditResult",
    "_add_audit_arguments",
    "_add_ui_arguments",
    "build_parser",
    "main",
]


def _configure_logging() -> None:
    """Set up root logging with a human-readable StreamHandler for CLI use."""
    root = logging.getLogger("bias_aperture")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
        root.addHandler(handler)
        root.setLevel(logging.INFO)


def _pre_parse_config(argv: list[str]) -> Path | None:
    """Extract --config / -c from argument vector without raising on unknown args."""
    config_parser = argparse.ArgumentParser(add_help=False)
    config_parser.add_argument("--config", "-c", type=Path, default=None)
    known, _ = config_parser.parse_known_args(argv)
    return known.config


def main(argv: list[str] | None = None) -> int:
    """Main CLI entrypoint — thin shell delegating to pipeline or Audit Studio."""
    if argv is None:
        argv = sys.argv[1:]

    # Support both `bias-aperture audit ...` and `bias-aperture ...`
    clean_argv = list(argv)
    if clean_argv and clean_argv[0] == "audit":
        clean_argv = clean_argv[1:]

    _configure_logging()

    # Pre-parse --config to load declarative configuration file before full CLI parse
    config_defaults: dict[str, Any] = {}
    config_path = _pre_parse_config(clean_argv)
    if config_path is not None:
        try:
            config_defaults = load_audit_config(config_path)
            logger.info("Loaded audit configuration from: %s", config_path)
        except (FileNotFoundError, ValueError) as exc:
            logger.error("Configuration error: %s", exc)
            return 1

    parser = build_parser(config_defaults=config_defaults)
    args = parser.parse_args(clean_argv)

    # Route to GUI Audit Studio server or static export if ui/gui subcommand requested
    if getattr(args, "subcommand", None) in ("ui", "gui", "studio"):
        from bias_aperture.ui.server import (
            build_standalone_studio_html,
            build_standalone_studio_v2_html,
            run_ui_server,
        )

        studio_version = getattr(args, "studio_version", "v1")

        if getattr(args, "export_static", None) is not None:
            export_path = Path(args.export_static).resolve()
            if studio_version == "v2":
                build_standalone_studio_v2_html(export_path)
            else:
                build_standalone_studio_html(export_path)
            logger.info(
                "Standalone zero-Python Audit Studio (%s) written to: %s",
                studio_version,
                export_path,
            )
            return 0

        return run_ui_server(
            host=args.host,
            port=args.port,
            open_browser=args.open_browser,
        )

    if not args.predictions_file:
        logger.error(
            "Missing required input: specify --predictions-file/-i or define "
            "'predictions_file' in configuration file."
        )
        return 2

    if args.bca_resamples < 1000:
        logger.error(
            "--bca-resamples must be >= 1000 for statistical validity "
            "(NFR-002), got %d",
            args.bca_resamples,
        )
        return 1

    pred_file = args.predictions_file
    if not pred_file.exists():
        logger.error("Predictions file not found: %s", pred_file)
        return 1

    logger.info("=" * 60)
    logger.info(" BiasAperture — Demographic Bias Auditing Platform")
    logger.info("=" * 60)

    pipeline = AuditPipeline()
    try:
        result = pipeline.run(
            predictions_file=pred_file,
            true_label_col=args.true_label_col,
            predicted_label_col=args.predicted_label_col,
            race_col=args.race_col,
            gender_col=args.gender_col,
            age_col=args.age_col,
            protected_attr=args.protected_attr,
            backend=args.backend,
            bca_resamples=args.bca_resamples,
            output_report=args.output_report,
            model_name=args.model_name,
            dataset_name=args.dataset_name,
            explain=args.explain,
            model_description=getattr(args, "model_description", None),
            report_format=getattr(args, "format", None),
            dataset=getattr(args, "dataset", "fairface"),
            explainability=getattr(args, "explainability", "shap"),
            gradcam_sample_size=getattr(args, "gradcam_sample_size", 100),
            gradcam_image_dir=getattr(args, "gradcam_image_dir", None),
            gradcam_model_name=getattr(args, "gradcam_model_name", None),
        )
    except (ValueError, RuntimeError) as exc:
        logger.error("Audit failed: %s", exc)
        return 1

    if result.records_ingested == 0:
        return 1

    logger.info("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
