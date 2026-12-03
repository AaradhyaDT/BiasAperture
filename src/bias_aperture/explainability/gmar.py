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
    if cls_name.startswith(("siglip", "clip")):
        return (
            False,
            f"Model '{type(model).__name__}' is a multimodal vision-language model.",
        )

    config_type = str(
        getattr(getattr(model, "config", None), "model_type", "") or ""
    ).lower()
    vit_tokens = ("vit", "deit", "swin", "beit", "dinov2", "eva")
    if any(tok in cls_name for tok in vit_tokens) or any(
        tok in config_type for tok in vit_tokens
    ):
        return True, f"Model '{type(model).__name__}' is a Vision Transformer."

    conv_count = 0
    has_transformer_attn = False
    for name, module in model.named_modules():
        m_cls = type(module).__name__.lower()
        n_low = name.lower()
        if "conv2d" in m_cls:
            conv_count += 1
        # Exclude CNN spatial/channel attention modules (SE, CBAM, etc.)
        if any(
            cnn_tok in n_low or cnn_tok in m_cls
            for cnn_tok in (
                "channel_attention",
                "channelattention",
                "spatial_attention",
                "spatialattention",
                "cbam",
                "se_block",
                "seblock",
            )
        ):
            continue
        if (
            "multiheadattention" in m_cls
            or "vitselfattention" in m_cls
            or "vitattention" in m_cls
            or "self_attn" in n_low
            or "selfattention" in m_cls
            or ("encoder" in n_low and "attention" in n_low)
        ):
            has_transformer_attn = True

    if has_transformer_attn and conv_count <= 1:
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
        ok, reason = is_vit_model(self.model)
        if not ok:
            return False, reason
        cls_name = type(self.model).__name__.lower()
        config_type = str(
            getattr(getattr(self.model, "config", None), "model_type", "") or ""
        ).lower()
        if "swin" in cls_name or "swin" in config_type:
            return (
                False,
                "Hierarchical/windowed Swin attention is unsupported by GMAR; "
                "use occlusion explainability instead.",
            )
        return True, reason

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

            first_attn = attentions[0]
            if (
                first_attn.ndim != 4
                or first_attn.shape[0] != 1
                or first_attn.shape[-1] != first_attn.shape[-2]
            ):
                raise ValueError(
                    "GMAR requires uniform (1, num_heads, N, N) attention matrices; "
                    f"got shape {tuple(first_attn.shape)} (windowed/hierarchical "
                    "attention is unsupported)."
                )

            num_tokens = first_attn.shape[-1]
            for layer_idx, attn in enumerate(attentions):
                if (
                    attn.ndim != 4
                    or attn.shape[0] != 1
                    or attn.shape[-1] != num_tokens
                    or attn.shape[-2] != num_tokens
                ):
                    raise ValueError(
                        "GMAR requires uniform (1, num_heads, N, N) attention matrices "
                        f"across all layers; layer {layer_idx} has shape "
                        f"{tuple(attn.shape)} (expected N={num_tokens})."
                    )

            device = first_attn.device
            eye = torch.eye(num_tokens, device=device, dtype=first_attn.dtype)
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
