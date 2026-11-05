"""Explainability compatibility facade forwarding to the explainability package."""

from __future__ import annotations

from bias_aperture.explainability.gradcam import GradCamExplainer
from bias_aperture.explainability.shap import (
    ExplanationResult,
    ShapExplainerEngine,
    SpatialShapEngine,
    SurrogateAttributionEngine,
    classify_ita,
    compute_ita,
    render_spatial_svg,
)

__all__ = [
    "ExplanationResult",
    "GradCamExplainer",
    "ShapExplainerEngine",
    "SpatialShapEngine",
    "SurrogateAttributionEngine",
    "classify_ita",
    "compute_ita",
    "render_spatial_svg",
]
