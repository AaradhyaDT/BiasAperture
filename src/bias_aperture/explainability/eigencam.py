"""Eigen-CAM: Gradient-Free Principal Component Visual Explainability for Edge CNNs.

Implements Eigen-CAM (Muhammad & Yeasin, IJCNN 2020) using single-forward-pass
Singular Value Decomposition (SVD) on the final convolutional activation tensor.
Requires zero backpropagation, making it immune to INT8 quantization gradient
collapse and compatible with inference-only edge runtimes.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from bias_aperture.explainability.base import BaseVisualExplainer
from bias_aperture.explainability.gradcam import is_cnn_model

logger = logging.getLogger(__name__)


def is_edge_cnn_model(model: Any) -> tuple[bool, str]:
    """Check whether ``model`` is an edge/mobile CNN or standard Conv2d network."""
    is_cnn, reason = is_cnn_model(model)
    if not is_cnn:
        return False, reason
    cls_name = type(model).__name__.lower()
    if any(tok in cls_name for tok in ("mobile", "shuffle", "efficient", "mnas")):
        return True, f"Model '{type(model).__name__}' is a compact edge CNN."
    return True, reason


class EigenCamExplainer(BaseVisualExplainer):
    """Gradient-free single-pass Eigen-CAM explainer for edge/quantized CNNs."""

    method_name: str = "eigencam"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        target_layer: str | None = None,
        image_dir: Path | str | None = None,
        model_name: str | None = None,
    ) -> None:
        super().__init__(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name,
        )
        self.target_layer = target_layer

    def _validate_architecture(self) -> tuple[bool, str]:
        return is_cnn_model(self.model)

    def _resolve_target_conv(self) -> Any:
        """Return the target (or final) ``nn.Conv2d`` module."""
        import torch.nn as nn

        target = None
        for name, mod in self.model.named_modules():
            if self.target_layer and name == self.target_layer:
                return mod
            if isinstance(mod, nn.Conv2d):
                target = mod
        return target

    def _compute_saliency_map(self, input_tensor: Any, target_class: int) -> Any:
        """Compute gradient-free Eigen-CAM map in [0, 1] of shape (224, 224)."""
        del target_class  # Eigen-CAM is class-agnostic principal activation projection
        import torch
        import torch.nn.functional as F

        target_conv = self._resolve_target_conv()
        if target_conv is None:
            raise RuntimeError("No Conv2d layer found for Eigen-CAM.")

        activations: list[torch.Tensor] = []

        def fwd_hook(_mod: Any, _inp: Any, out: Any) -> None:
            activations.append(out[0] if isinstance(out, (tuple, list)) else out)

        h_f = target_conv.register_forward_hook(fwd_hook)
        try:
            with torch.no_grad():
                self.model(input_tensor)

            if not activations:
                return torch.zeros((224, 224), dtype=torch.float32)

            act = activations[0].squeeze(0).float()  # (C, H, W)
            if act.ndim != 3:
                return torch.zeros((224, 224), dtype=torch.float32)

            channels, height, width = act.shape
            reshaped = act.reshape(channels, height * width)  # (C, H*W)
            centered = reshaped - reshaped.mean(dim=1, keepdim=True)

            # First principal component projection along spatial positions
            _, _, vt = torch.linalg.svd(centered, full_matrices=False)
            pc1 = vt[0].reshape(1, 1, height, width)

            # Align sign so dominant activation corresponds to positive peak
            if float(pc1.mean()) < 0:
                pc1 = -pc1
            cam = torch.relu(pc1)

            cam = F.interpolate(
                cam, size=(224, 224), mode="bilinear", align_corners=False
            )
            cam = cam.squeeze().detach().cpu()
            cam_min, cam_max = float(cam.min()), float(cam.max())
            if cam_max > cam_min:
                cam = (cam - cam_min) / (cam_max - cam_min)
            return cam
        finally:
            h_f.remove()
