"""Architecture-aware visual explainability dispatcher.

Routes each facial analysis model category to its mathematically principled
visual explainability engine:
- Standard CNNs (ResNet-34, ResNet-50) -> GradCamExplainer
- Vision Transformers (ViT-B/16, DeiT, Swin) -> OcclusionExplainer
  (14x14 Patch Occlusion; GMARExplainer also available via --explainability gmar)
- Multimodal VLMs (SigLIP, CLIP) -> ContrastiveExplainer
- Edge / Quantized CNNs (MobileNet, ShuffleNet) -> EigenCamExplainer
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bias_aperture.explainability.base import BaseVisualExplainer
from bias_aperture.explainability.contrastive import (
    ContrastiveExplainer,
    is_multimodal_model,
)
from bias_aperture.explainability.eigencam import EigenCamExplainer
from bias_aperture.explainability.gmar import GMARExplainer, is_vit_model
from bias_aperture.explainability.gradcam import GradCamExplainer, is_cnn_model
from bias_aperture.explainability.occlusion import OcclusionExplainer

VISUAL_EXPLAINABILITY_METHODS: tuple[str, ...] = (
    "gradcam",
    "occlusion",
    "gmar",
    "contrastive",
    "eigencam",
    "auto",
)


def detect_architecture_family(model: Any = None, model_name: str | None = None) -> str:
    """Classify a model/name into ``cnn``, ``vit``, ``multimodal``, or ``edge``."""
    if model is not None:
        if is_multimodal_model(model)[0]:
            return "multimodal"
        cls_name = type(model).__name__.lower()
        if (
            any(tok in cls_name for tok in ("mobile", "shuffle", "efficient", "mnas"))
            and "vit" not in cls_name
        ):
            return "edge"
        if is_vit_model(model)[0]:
            return "vit"
        if is_cnn_model(model)[0]:
            return "cnn"

    hint = (model_name or "").lower()
    if any(
        tok in hint
        for tok in (
            "siglip",
            "clip",
            "blip",
            "llava",
            "realistic-gender-classification",
            "prithivmlmods",
        )
    ):
        return "multimodal"
    if any(
        tok in hint for tok in ("vit", "deit", "swin", "beit", "gender-classification")
    ):
        return "vit"
    if any(tok in hint for tok in ("mobile", "shuffle", "efficient", "onnx", "int8")):
        return "edge"
    return "cnn"


def resolve_visual_explainer(
    explainability: str,
    *,
    model: Any = None,
    sample_size: int = 100,
    output_dir: Path | str = Path("report/visual_explainability"),
    image_dir: Path | str | None = None,
    model_name: str | None = None,
    display_model_name: str | None = None,
) -> BaseVisualExplainer | GradCamExplainer:
    """Instantiate the requested or architecture-matched visual explainer."""
    method = explainability.lower().strip()
    if method == "auto":
        family = detect_architecture_family(
            model=model,
            model_name=model_name or display_model_name,
        )
        method = {
            "cnn": "gradcam",
            "vit": "occlusion",
            "multimodal": "contrastive",
            "edge": "eigencam",
        }.get(family, "gradcam")

    if method == "occlusion":
        return OcclusionExplainer(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name,
        )
    if method == "gmar":
        return GMARExplainer(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name,
        )
    if method == "contrastive":
        return ContrastiveExplainer(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name,
        )
    if method == "eigencam":
        return EigenCamExplainer(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name,
        )
    return GradCamExplainer(
        model=model,
        sample_size=sample_size,
        output_dir=output_dir,
        image_dir=image_dir,
        model_name=model_name,
    )
