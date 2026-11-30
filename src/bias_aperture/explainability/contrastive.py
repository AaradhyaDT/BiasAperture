"""Prompt-Subtracted Contrastive Saliency for Multimodal Vision-Language Models.

Addresses the contrastive background-activation bias in SigLIP and CLIP
classifiers (Li et al., NeurIPS 2023; LeGrad, 2024) by backpropagating the
class-contrastive logit margin against the final vision encoder layer.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

from bias_aperture.explainability.base import BaseVisualExplainer

logger = logging.getLogger(__name__)


def is_multimodal_model(model: Any) -> tuple[bool, str]:
    """Check whether ``model`` is a Vision-Language / Contrastive architecture."""
    if model is None:
        return False, "Model is None."

    cls_name = type(model).__name__.lower()
    if any(tok in cls_name for tok in ("siglip", "clip", "blip", "llava", "vlm")):
        return True, f"Model '{type(model).__name__}' is a multimodal VLM."

    module_names = [name.lower() for name, _ in model.named_modules()]
    has_vision = any("vision_model" in n or "visual" in n for n in module_names)
    has_text = any("text_model" in n or "language_model" in n for n in module_names)
    if has_vision and has_text:
        return True, f"Model '{type(model).__name__}' has dual vision-text encoders."

    return (
        False,
        f"Model '{type(model).__name__}' is not a multimodal Vision-Language model.",
    )


class ContrastiveExplainer(BaseVisualExplainer):
    """Contrastive-margin saliency explainer for SigLIP and CLIP models."""

    method_name: str = "contrastive"
    _DEFAULT_SIGLIP_REPO = "prithivMLmods/Realistic-Gender-Classification"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        image_dir: Path | str | None = None,
        model_name: str | None = None,
        target_layer: str | None = None,
    ) -> None:
        super().__init__(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name or self._DEFAULT_SIGLIP_REPO,
        )
        self.target_layer = target_layer

    def _validate_architecture(self) -> tuple[bool, str]:
        return is_multimodal_model(self.model)

    def _resolve_vision_layer(self) -> Any:
        """Locate the final spatial/token layer in the vision backbone."""
        if self.target_layer:
            for name, mod in self.model.named_modules():
                if name == self.target_layer:
                    return mod

        import torch.nn as nn

        # Prefer final LayerNorm of vision_model (e.g. SiglipVisionTransformer)
        for preferred in (
            "vision_model.post_layernorm",
            "visual.ln_post",
            "vision_model.encoder.layers",
        ):
            for name, mod in self.model.named_modules():
                if name == preferred:
                    if isinstance(mod, nn.ModuleList) and len(mod) > 0:
                        return mod[-1]
                    return mod

        # Fallback: last LayerNorm or Conv2d in vision/root module
        last_norm = None
        last_conv = None
        for _, mod in self.model.named_modules():
            if isinstance(mod, nn.LayerNorm):
                last_norm = mod
            elif isinstance(mod, nn.Conv2d):
                last_conv = mod
        return last_norm if last_norm is not None else last_conv

    def _compute_saliency_map(self, input_tensor: Any, target_class: int) -> Any:
        """Compute contrastive-margin saliency map in [0, 1] of shape (224, 224)."""
        import torch
        import torch.nn.functional as F

        target_mod = self._resolve_vision_layer()
        if target_mod is None:
            raise RuntimeError("No compatible vision layer found for Contrastive XAI.")

        activations: list[torch.Tensor] = []
        gradients: list[torch.Tensor] = []

        def fwd_hook(_mod: Any, _inp: Any, out: Any) -> None:
            activations.append(out[0] if isinstance(out, (tuple, list)) else out)

        def bwd_hook(_mod: Any, _gin: Any, gout: Any) -> None:
            gradients.append(gout[0] if isinstance(gout, (tuple, list)) else gout)

        h_f = target_mod.register_forward_hook(fwd_hook)
        h_b = target_mod.register_full_backward_hook(bwd_hook)

        try:
            with torch.set_grad_enabled(True):
                outputs = self.model(input_tensor)
                logits = getattr(outputs, "logits", outputs)
                if isinstance(logits, (tuple, list)):
                    logits = logits[0]

                num_classes = logits.shape[-1]
                cls_idx = min(target_class, num_classes - 1)

                # Contrastive margin: target logit minus mean of competing logits
                # suppresses input-invariant background bias in SigLIP/CLIP.
                if num_classes > 1:
                    other_mask = torch.ones(
                        num_classes, dtype=torch.bool, device=logits.device
                    )
                    other_mask[cls_idx] = False
                    contrastive_score = (
                        logits[0, cls_idx] - logits[0, other_mask].mean()
                    )
                else:
                    contrastive_score = logits[0, cls_idx]

                self.model.zero_grad()
                contrastive_score.backward(retain_graph=True)

                if not activations or not gradients:
                    return torch.zeros((224, 224), dtype=torch.float32)

                act = activations[0]
                grad = gradients[0]

                if act.ndim == 4:
                    # Conv feature map (B, C, H, W)
                    weights = grad.mean(dim=(2, 3), keepdim=True)
                    cam = torch.relu((weights * act).sum(dim=1, keepdim=True))
                elif act.ndim == 3:
                    # Token sequence (B, N, D) -> reshape patches to 2D spatial grid
                    n_tokens = act.shape[1]
                    side = int(math.isqrt(n_tokens))
                    if side * side != n_tokens and n_tokens > 1:
                        # Strip [CLS] token at index 0
                        act = act[:, 1:, :]
                        grad = grad[:, 1:, :]
                        side = int(math.isqrt(act.shape[1]))
                    if side <= 0 or side * side != act.shape[1]:
                        return torch.zeros((224, 224), dtype=torch.float32)

                    act_2d = act.permute(0, 2, 1).reshape(1, -1, side, side)
                    grad_2d = grad.permute(0, 2, 1).reshape(1, -1, side, side)
                    weights = grad_2d.mean(dim=(2, 3), keepdim=True)
                    cam = torch.relu((weights * act_2d).sum(dim=1, keepdim=True))
                else:
                    return torch.zeros((224, 224), dtype=torch.float32)

                cam = F.interpolate(
                    cam.float(), size=(224, 224), mode="bilinear", align_corners=False
                )
                cam = cam.squeeze().detach().cpu()
                cam_min, cam_max = float(cam.min()), float(cam.max())
                if cam_max > cam_min:
                    cam = (cam - cam_min) / (cam_max - cam_min)
                return cam
        finally:
            h_f.remove()
            h_b.remove()
