"""Explainability package providing model attribution and visual diagnostic utilities.

Supports:
- Additive logistic surrogate Shapley attribution via :class:`ShapExplainerEngine`
- Grad-CAM visual heatmaps for CNNs via :class:`GradCamExplainer`
- GMAR visual heatmaps for Vision Transformers via :class:`GMARExplainer`
- Prompt-subtracted Contrastive Saliency for VLMs via :class:`ContrastiveExplainer`
- Gradient-free Eigen-CAM for Edge/Quantized CNNs via :class:`EigenCamExplainer`
- Architecture-aware dispatch via :func:`resolve_visual_explainer`
- Grad-CAM mathematical and empirical validation via :func:`validate_gradcam_fidelity`
"""

from __future__ import annotations

from bias_aperture.explainability.base import BaseVisualExplainer
from bias_aperture.explainability.contrastive import (
    ContrastiveExplainer,
    is_multimodal_model,
)
from bias_aperture.explainability.dispatcher import (
    VISUAL_EXPLAINABILITY_METHODS,
    detect_architecture_family,
    resolve_visual_explainer,
)
from bias_aperture.explainability.eigencam import EigenCamExplainer, is_edge_cnn_model
from bias_aperture.explainability.gmar import GMARExplainer, is_vit_model
from bias_aperture.explainability.gradcam import GradCamExplainer, is_cnn_model
from bias_aperture.explainability.occlusion import OcclusionExplainer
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
    "VISUAL_EXPLAINABILITY_METHODS",
    "BaseVisualExplainer",
    "ContrastiveExplainer",
    "EigenCamExplainer",
    "ExplanationResult",
    "GMARExplainer",
    "GradCamExplainer",
    "GradCamFidelityReport",
    "OcclusionExplainer",
    "ShapExplainerEngine",
    "SpatialShapEngine",
    "SurrogateAttributionEngine",
    "classify_ita",
    "compute_ita",
    "detect_architecture_family",
    "is_cnn_model",
    "is_edge_cnn_model",
    "is_multimodal_model",
    "is_vit_model",
    "render_spatial_svg",
    "resolve_visual_explainer",
    "validate_gradcam_fidelity",
]
