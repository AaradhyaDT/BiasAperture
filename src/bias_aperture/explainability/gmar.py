"""GMAR: Gradient-Driven Multi-Head Attention Rollout for Vision Transformers.

Implements Algorithm 1 from Jo, Jang, & Park (arXiv:2504.19414, 2025),
quantifying individual attention head importance via class-specific gradients
and recursively rolling out head-weighted attention matrices across layers.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Literal

from bias_aperture.explainability.base import BaseVisualExplainer

logger = logging.getLogger(__name__)


def is_vit_model(model: Any) -> tuple[bool, str]:
    """Check whether ``model`` exposes Vision Transformer attention layers."""
    if model is None:
        return False, "Model is None."

    cls_name = type(model).__name__.lower()
    if any(tok in cls_name for tok in ("vit", "deit", "swin", "beit")):
        return True, f"Model '{type(model).__name__}' is a Vision Transformer."

    has_attention = any(
        "attention" in name.lower() or "self_attn" in name.lower()
        for name, _ in model.named_modules()
    )
    if has_attention and not cls_name.startswith(("siglip", "clip")):
        return True, f"Model '{type(model).__name__}' exposes self-attention blocks."

    return (
        False,
        f"Model '{type(model).__name__}' is not a standard Vision Transformer.",
    )


class GMARExplainer(BaseVisualExplainer):
    """Gradient-Driven Multi-Head Attention Rollout explainer for ViT models."""

    method_name: str = "gmar"
    _DEFAULT_VIT_REPO = "rizvandwiki/gender-classification-2"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        image_dir: Path | str | None = None,
        model_name: str | None = None,
        alpha: float = 0.5,
        norm: Literal["l1", "l2"] = "l2",
    ) -> None:
        super().__init__(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name or self._DEFAULT_VIT_REPO,
        )
        self.alpha = alpha
        self.norm = norm

    def _validate_architecture(self) -> tuple[bool, str]:
        return is_vit_model(self.model)

    def _compute_saliency_map(self, input_tensor: Any, target_class: int) -> Any:
        """Compute GMAR attention rollout map in [0, 1] of shape (224, 224)."""
        import torch
        import torch.nn.functional as F

        # Ensure eager attention output is enabled if supported by HuggingFace config
        config = getattr(self.model, "config", None)
        if config is not None and hasattr(config, "_attn_implementation"):
            try:
                config._attn_implementation = "eager"
            except Exception:
                pass

        with torch.set_grad_enabled(True):
            try:
                outputs = self.model(input_tensor, output_attentions=True)
            except TypeError:
                outputs = self.model(input_tensor)

            attentions = getattr(outputs, "attentions", None)
            logits = getattr(outputs, "logits", outputs)
            if isinstance(logits, (tuple, list)):
                logits = logits[0]

            if not attentions:
                raise RuntimeError(
                    "Model did not return attention matrices (output_attentions=True)."
                )

            for attn in attentions:
                if attn.requires_grad:
                    attn.retain_grad()

            self.model.zero_grad()
            cls_idx = min(target_class, logits.shape[-1] - 1)
            score = logits[0, cls_idx]
            score.backward(retain_graph=True)

            num_tokens = attentions[0].shape[-1]
            device = attentions[0].device
            eye = torch.eye(num_tokens, device=device, dtype=attentions[0].dtype)
            rollout = eye.clone()

            for attn in attentions:
                # attn shape: (1, num_heads, N, N)
                grad = attn.grad
                if grad is None:
                    # Uniform head weights fallback if gradient unavailable for a layer
                    weighted = attn.mean(dim=1).squeeze(0)
                else:
                    if self.norm == "l1":
                        head_scores = grad.abs().sum(dim=(0, 2, 3))
                    else:
                        head_scores = torch.sqrt((grad**2).sum(dim=(0, 2, 3)) + 1e-12)
                    total = head_scores.sum()
                    if float(total) > 0:
                        weights = head_scores / total
                    else:
                        weights = torch.full_like(
                            head_scores, 1.0 / max(len(head_scores), 1)
                        )
                    weighted = (attn * weights.view(1, -1, 1, 1)).sum(dim=1).squeeze(0)

                # Normalize rows before and after residual skip
                row_sum = weighted.sum(dim=-1, keepdim=True).clamp(min=1e-8)
                weighted = weighted / row_sum
                residual_attn = weighted + self.alpha * eye
                residual_attn = residual_attn / residual_attn.sum(
                    dim=-1, keepdim=True
                ).clamp(min=1e-8)
                rollout = torch.matmul(residual_attn, rollout)

            # Extract [CLS] token (index 0) attention to patch tokens (indices 1:)
            if num_tokens > 1:
                patch_attn = rollout[0, 1:]
                grid_size = int(math.isqrt(patch_attn.numel()))
                if grid_size * grid_size == patch_attn.numel() and grid_size > 0:
                    cam = patch_attn.reshape(1, 1, grid_size, grid_size)
                else:
                    # Fallback if non-square or no [CLS] token
                    side = int(math.isqrt(num_tokens))
                    cam = rollout.mean(dim=0)[: side * side].reshape(1, 1, side, side)
            else:
                cam = rollout.reshape(1, 1, 1, 1)

            cam = F.interpolate(
                cam.float(), size=(224, 224), mode="bilinear", align_corners=False
            )
            cam = cam.squeeze().detach().cpu()
            # Clip extreme ViT register/sink outlier patches before min-max scaling
            if cam.numel() > 4:
                q_hi = torch.quantile(cam.reshape(-1), 0.95)
                if float(q_hi) > float(cam.min()):
                    cam = cam.clamp(max=q_hi)
            cam_min, cam_max = float(cam.min()), float(cam.max())
            if cam_max > cam_min:
                cam = (cam - cam_min) / (cam_max - cam_min)
            return cam
