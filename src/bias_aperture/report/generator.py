"""
Compliance report generator engine (WP3 / Stream B).

Compiles demographic disparity audit metrics into a standalone offline HTML
compliance report adhering to the Mitchell et al. (2019) Model Card structure
and Gebru et al. (2018) Datasheet format with regulatory mapping tables
(EU AI Act Article 10, NIST AI RMF Measure 2.11).
"""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from jinja2 import Environment, FileSystemLoader

from bias_aperture import __version__
from bias_aperture.explainability import ExplanationResult
from bias_aperture.report.analysis import (
    _METRIC_SHORT_LABELS,
    _build_executive_summary,
    _build_subgroup_matrix,
    build_cohort_chart,
    build_worked_example,
    metric_evidence,
    metric_status,
)
from bias_aperture.report.metadata_registry import ModelMetadataRegistry
from bias_aperture.report.narrative import (
    METRIC_GLOSSARY,
    PlainLanguageSummary,
    build_reader_findings,
    synthesize_plain_language_narrative,
)
from bias_aperture.schema import MetricResult

__all__ = [
    "HTMLReportGenerator",
    "PlainLanguageSummary",
    "REGULATORY_MAPPING",
    "ReportContext",
]

# Static regulatory mapping table (Claim Ledger R-017, R-018)
REGULATORY_MAPPING: dict[str, str] = {
    "demographic_parity_difference": "EU AI Act Art. 10(2)(f) / NIST Measure 2.11",
    "equalized_odds_difference": "EU AI Act Art. 10(2)(g) / NIST Measure 2.11",
    "equal_opportunity_difference": "EU AI Act Art. 10(3) / NIST Measure 2.11",
    "disparate_impact_ratio": "EEOC 4/5ths Rule / EU AI Act Annex IV §2(g)",
}

_DEFAULT_MODEL_DESC: str = (
    "ImageNet-pretrained ResNet-34 terminating in an 18-unit linear head "
    "sliced for race (7), gender (2), and age (9) classification."
)


@dataclass(frozen=True, slots=True)
class ReportContext:
    """Aggregated context data model for report generation."""

    metrics: Sequence[MetricResult]
    model_name: str = "FairFace ResNet-34 Multi-Task Classifier"
    dataset_name: str = "FairFace Benchmark (7-Race)"
    protected_axis: str = "race"
    total_subjects: int = 0
    model_description: str = _DEFAULT_MODEL_DESC
    timestamp: str = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
    )
    regulatory_map: dict[str, str] = field(
        default_factory=lambda: dict(REGULATORY_MAPPING)
    )
    explanations: Sequence[ExplanationResult] = field(default_factory=list)
    attributions: Sequence[ExplanationResult] = field(default_factory=tuple)
    backend: str = "unspecified"
    backend_status: str = "Execution status was not supplied."
    dataset_limitations: Sequence[str] = field(default_factory=tuple)
    subgroup_support: dict[str, dict[str, int]] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    cohort_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    visual_explainability_paths: Sequence[str] = field(default_factory=tuple)
    visual_explainability_metadata: Sequence[dict[str, Any]] = field(
        default_factory=tuple
    )

    def __post_init__(self) -> None:
        if not self.attributions and self.explanations:
            object.__setattr__(self, "attributions", tuple(self.explanations))
        elif not self.explanations and self.attributions:
            object.__setattr__(self, "explanations", list(self.attributions))

        # Dynamically auto-resolve model description if using default
        # description with a non-default model
        if (
            self.model_description == _DEFAULT_MODEL_DESC or not self.model_description
        ) and self.model_name:
            if (
                self.model_name != "FairFace ResNet-34 Multi-Task Classifier"
                or not self.model_description
            ):
                resolved_meta = ModelMetadataRegistry.resolve(
                    self.model_name, self.protected_axis
                )
                object.__setattr__(self, "model_description", resolved_meta.description)

    def get_global_explanation(self) -> dict[str, Any]:
        """Consolidate surrogate attributions into a deduplicated explanation."""
        resolved = list(self.attributions or self.explanations)
        primary: ExplanationResult | None = None
        triggered_pairs: list[dict[str, str]] = []

        for exp in resolved:
            if exp.feature_attributions:
                if primary is None:
                    primary = exp
                short_info = _METRIC_SHORT_LABELS.get(exp.metric_name)
                metric_disp = short_info[1] if short_info else exp.metric_name
                subgroup_disp = exp.subgroup
                triggered_pairs.append(
                    {
                        "subgroup": subgroup_disp,
                        "metric_name": metric_disp,
                    }
                )

        # Deduplicate and sort triggered pairs
        seen = set()
        deduped_pairs = []
        for p in triggered_pairs:
            key = (p["subgroup"], p["metric_name"])
            if key not in seen:
                seen.add(key)
                deduped_pairs.append(p)
        deduped_pairs.sort(key=lambda p: (p["subgroup"], p["metric_name"]))

        return {
            "primary_explanation": primary,
            "triggered_pairs": deduped_pairs,
            "feature_importances": dict(
                sorted(
                    primary.feature_attributions.items(),
                    key=lambda item: (-abs(item[1]), item[0]),
                )
            )
            if primary
            else {},
            "spatial_visualizations": [
                clean_svg
                for explanation in resolved
                for visualization in explanation.base64_visualizations
                if visualization.lstrip().startswith("<svg")
                for clean_svg in (sanitize_svg_markup(visualization),)
                if clean_svg
            ],
            "has_explanation": primary is not None
            and bool(primary.feature_attributions)
            or any(explanation.base64_visualizations for explanation in resolved),
        }


def _exportable_context(context: ReportContext) -> dict[str, Any]:
    """Serialize a context without visual XAI face images or subject metadata.

    Overlays are blended onto real face photos, so they stay in Audit Studio.
    Inline SVGs are kept because the report displays them.
    """
    data = asdict(context)
    data["visual_explainability_paths"] = []
    data["visual_explainability_metadata"] = []
    for explanation in (*data["explanations"], *data["attributions"]):
        explanation["base64_visualizations"] = [
            visualization
            for visualization in explanation["base64_visualizations"]
            if visualization.lstrip().startswith("<svg")
        ]
    return data


_FORBIDDEN_SVG_TAGS = frozenset(
    {"script", "foreignobject", "iframe", "object", "embed"}
)
_UNSAFE_URI_RE = re.compile(
    r"^\s*(?:javascript:|vbscript:|data\s*:\s*text/html)", re.IGNORECASE
)


def _strip_svg_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def sanitize_svg_markup(svg_markup: str) -> str:
    """Strip active script/HTML/event vectors from raw inline SVG strings."""
    stripped = svg_markup.strip()
    if not stripped.lower().startswith("<svg"):
        return ""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    try:
        root: Element = ET.fromstring(stripped)
    except ET.ParseError:
        return ""

    if _strip_svg_ns(root.tag) != "svg":
        return ""

    def _clean(elem: Element) -> None:
        for attr in list(elem.attrib):
            local_attr = _strip_svg_ns(attr)
            val = elem.attrib[attr]
            if local_attr.startswith("on") or (
                local_attr in ("href", "src", "xlink:href")
                and _UNSAFE_URI_RE.match(val.replace("\x00", ""))
            ):
                del elem.attrib[attr]
        for child in list(elem):
            if _strip_svg_ns(child.tag) in _FORBIDDEN_SVG_TAGS:
                elem.remove(child)
            else:
                _clean(child)

    _clean(root)
    return ET.tostring(root, encoding="unicode")


class HTMLReportGenerator:
    """Standalone HTML compliance report compiler."""

    def __init__(self, template_dir: Path | None = None) -> None:
        if template_dir is None:
            template_dir = Path(__file__).parent / "templates"
        self.template_dir = template_dir
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=True,
        )

    def _prepare_template_context(self, context: ReportContext) -> dict[str, Any]:
        """Format metrics into structured presentation dictionaries."""
        summary_metrics = [m for m in context.metrics if m.subgroup == "ALL"]
        subgroup_metrics = [m for m in context.metrics if m.subgroup != "ALL"]

        groups = _build_subgroup_matrix(subgroup_metrics)
        for label, group in groups.items():
            group["support"] = context.subgroup_support.get(label, {})

        valid_groups = [g for g in groups.values() if not g["insufficient_sample"]]
        insufficient_groups = [g for g in groups.values() if g["insufficient_sample"]]

        valid_groups.sort(
            key=lambda g: (
                -g["max_deviation"],
                g["min_p_value"] if g["min_p_value"] is not None else 1.0,
            )
        )

        exec_summary = _build_executive_summary(
            groups, valid_groups, insufficient_groups, summary_metrics
        )

        plain_summary = synthesize_plain_language_narrative(context, exec_summary)
        resolved_attributions = list(context.attributions or context.explanations)
        global_explanation = context.get_global_explanation()
        cohort_chart = build_cohort_chart(context.cohort_counts)
        headline_evidence = [metric_evidence(metric) for metric in summary_metrics]

        visual_explanation = next(
            (
                e
                for e in resolved_attributions
                if e.metric_name
                in ("gradcam", "occlusion", "gmar", "contrastive", "eigencam")
            ),
            None,
        )
        gradcam_unavailable_reason = (
            visual_explanation.details
            if visual_explanation and not context.visual_explainability_paths
            else None
        )
        visual_meta = list(context.visual_explainability_metadata or ())
        detected_xai_method = (
            str(visual_meta[0].get("method", "")).lower()
            if visual_meta and isinstance(visual_meta[0], dict)
            else ""
        )
        if not detected_xai_method and visual_explanation is not None:
            detected_xai_method = str(visual_explanation.metric_name).lower()
        if not detected_xai_method and context.visual_explainability_paths:
            first_src = str(context.visual_explainability_paths[0]).lower()
            for candidate in (
                "occlusion",
                "contrastive",
                "eigencam",
                "gmar",
                "gradcam",
            ):
                if f"{candidate}_" in first_src:
                    detected_xai_method = candidate
                    break
        xai_method_labels = {
            "gradcam": (
                "Grad‑CAM",
                "Grad-CAM",
                (
                    "Convolutional feature regions most strongly weighted toward "
                    "each sample's predicted label."
                ),
            ),
            "occlusion": (
                "14x14 Patch Occlusion Sensitivity",
                "14x14 Patch Occlusion",
                (
                    "Measures prediction confidence drop when each 16x16 face region "
                    "is masked; red indicates high influence."
                ),
            ),
            "gmar": (
                "GMAR (Attention Rollout)",
                "GMAR",
                (
                    "Multi-head attention routing across transformer layers "
                    "(token routing, not causal pixel sensitivity)."
                ),
            ),
            "contrastive": (
                "Contrastive Saliency (Vision-Language)",
                "Contrastive Saliency",
                (
                    "Highlights image regions supporting the predicted class over "
                    "the competing class."
                ),
            ),
            "eigencam": (
                "Eigen-CAM (Edge-CNN Activation)",
                "Eigen-CAM",
                "Dominant principal activation patterns across edge-CNN feature maps.",
            ),
        }
        visual_xai_title, visual_xai_unavailable_label, visual_xai_desc = (
            xai_method_labels.get(
                detected_xai_method,
                (
                    "Visual Saliency Overlays",
                    "Visual XAI",
                    (
                        "Spatial heat-maps illustrating which regions most influenced "
                        "each sampled prediction."
                    ),
                ),
            )
        )

        return {
            "context": context,
            "app_version": __version__,
            "visual_explainability_paths": context.visual_explainability_paths,
            "visual_explainability_metadata": visual_meta,
            "visual_xai_title": visual_xai_title,
            "visual_xai_unavailable_label": visual_xai_unavailable_label,
            "visual_xai_desc": visual_xai_desc,
            "gradcam_unavailable_reason": gradcam_unavailable_reason,
            "summary_metrics": summary_metrics,
            "subgroup_matrix": valid_groups,
            "insufficient_groups": insufficient_groups,
            "exec_summary": exec_summary,
            "plain_summary": plain_summary,
            "metric_glossary": METRIC_GLOSSARY,
            "has_attributions": bool(resolved_attributions),
            "attributions": resolved_attributions,
            "global_explanation": global_explanation,
            "dataset_limitations": context.dataset_limitations,
            "report_evidence": {"version": 1, "context": _exportable_context(context)},
            "cohort_chart": cohort_chart,
            "worked_example": build_worked_example(cohort_chart, summary_metrics),
            "headline_evidence": headline_evidence,
            "reader_findings": build_reader_findings(context, headline_evidence),
            "metric_status": metric_status,
        }

    def generate(self, context: ReportContext) -> str:
        """Render the standalone HTML report string.

        Parameters
        ----------
        context : ReportContext
            Audit execution context and metric results.

        Returns
        -------
        str
            Rendered single-file HTML text.
        """
        template = self.env.get_template("report.html.j2")
        render_dict = self._prepare_template_context(context)
        rendered = template.render(**render_dict)
        return "\n".join(line.rstrip() for line in rendered.splitlines()) + "\n"

    def save(self, context: ReportContext, output_path: Path | str) -> Path:
        """Generate and write the report to disk.

        Parameters
        ----------
        context : ReportContext
            Audit execution context.
        output_path : Path | str
            Destination file path (.html).

        Returns
        -------
        Path
            Absolute path to the saved file.
        """
        html = self.generate(context)
        out = Path(output_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8", newline="\n")
        return out
