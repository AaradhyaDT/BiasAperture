"""Explainability package providing model attribution and visual diagnostic utilities.

Currently supports:
- Additive logistic surrogate Shapley attribution via :class:`ShapExplainerEngine`
- Grad‑CAM visual heatmaps via :class:`GradCamExplainer`
- Grad‑CAM mathematical and empirical validation via :func:`validate_gradcam_fidelity`
"""

from __future__ import annotations

from bias_aperture.explainability.gradcam import GradCamExplainer, is_cnn_model
from bias_aperture.explainability.shap import (
    ExplanationResult,
    ShapExplainerEngine,
    SpatialShapEngine,
    SurrogateAttributionEngine,
    classify_ita,
    compute_ita,
    render_spatial_svg,
)
from bias_aperture.explainability.validation import (
    GradCamFidelityReport,
    validate_gradcam_fidelity,
)

__all__ = [
    "ExplanationResult",
    "GradCamExplainer",
    "GradCamFidelityReport",
    "ShapExplainerEngine",
    "SpatialShapEngine",
    "SurrogateAttributionEngine",
    "classify_ita",
    "compute_ita",
    "is_cnn_model",
    "render_spatial_svg",
    "validate_gradcam_fidelity",
]
