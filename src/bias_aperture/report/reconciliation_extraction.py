"""Recover exact report evidence; rounded display tables are not source data."""

from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path
from typing import TYPE_CHECKING

from bias_aperture.explainability import ExplanationResult
from bias_aperture.schema import MetricResult

if TYPE_CHECKING:
    from bias_aperture.report.generator import ReportContext

logger = logging.getLogger(__name__)


def context_from_evidence(payload: dict) -> ReportContext:
    """Deserialize the same versioned evidence contract in JSON and HTML."""
    from bias_aperture.report.generator import ReportContext

    if payload.get("version") != 1:
        raise ValueError("Unsupported report evidence version")
    raw = payload["context"]
    required = {
        "metrics",
        "model_name",
        "dataset_name",
        "protected_axis",
        "total_subjects",
        "timestamp",
        "backend",
        "backend_status",
    }
    if not required.issubset(raw):
        raise ValueError("Incomplete report evidence context")
    data = dict(raw)
    for row in data["metrics"]:
        for field in (
            "metric_value",
            "ci_lower",
            "ci_upper",
            "p_value",
            "raw_p_value",
            "adjusted_p_value",
        ):
            value = row.get(field)
            if value is not None and (
                not isinstance(value, float | int) or not math.isfinite(value)
            ):
                raise ValueError(f"Invalid numerical evidence: {field}")
    data["metrics"] = [MetricResult(**row) for row in data["metrics"]]
    for key in ("explanations", "attributions"):
        data[key] = [ExplanationResult(**row) for row in data.get(key, [])]
    return ReportContext(**data)


def extract_metrics_and_context_from_html(html_path: Path) -> ReportContext | None:
    """Read lossless embedded evidence, refusing legacy or malformed reports.

    Legacy HTML does not retain subgroup tests, intervals, backend outcomes or
    suppression reasons. Reconstructing those from display cells invents evidence.
    Such reports must be regenerated from prediction records or archived.
    """
    try:
        html_text = html_path.read_text(encoding="utf-8")
        block = re.search(
            r"""<script\b[^>]*\bid=["']bias-aperture-evidence["'][^>]*>(.*?)</script\s*>""",
            html_text,
            re.DOTALL | re.I,
        )
        if block is None:
            logger.warning(
                "No lossless evidence in %s; regeneration required.", html_path
            )
            return None
        payload = json.loads(block.group(1))
        return context_from_evidence(payload)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        logger.error("Cannot recover evidence from %s: %s", html_path, exc)
        return None

