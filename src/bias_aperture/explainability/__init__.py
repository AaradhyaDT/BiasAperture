"""Explainability package providing model attribution and visual diagnostic utilities.

Currently supports:
- Additive logistic surrogate Shapley attribution via :class:`ShapExplainerEngine`
- Grad‑CAM visual heatmaps via :class:`GradCamExplainer`
"""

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
