"""Batched Patch Occlusion Sensitivity visual explainer.

Measures causal region importance directly by masking spatial patches on the
input tensor and recording the drop in class logit margin under
``torch.inference_mode()``. Immune to Vision Transformer register/attention-sink
artifacts and model-agnostic across ViT, CNN, VLM, and edge architectures.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bias_aperture.explainability.base import BaseVisualExplainer


class OcclusionExplainer(BaseVisualExplainer):
    """Model-agnostic batched patch occlusion sensitivity explainer."""

    method_name: str = "occlusion"
    _DEFAULT_VIT_REPO = "rizvandwiki/gender-classification-2"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        image_dir: Path | str | None = None,
        model_name: str | None = None,
        patch_size: int = 16,
        stride: int = 16,
        batch_size: int = 32,
        baseline_value: float = 0.0,
    ) -> None:
        super().__init__(
            model=model,
            sample_size=sample_size,
            output_dir=output_dir,
            image_dir=image_dir,
            model_name=model_name or self._DEFAULT_VIT_REPO,
        )
        self.patch_size = max(1, int(patch_size))
        self.stride = max(1, int(stride))
        self.batch_size = max(1, int(batch_size))
        self.baseline_value = float(baseline_value)

    def _validate_architecture(self) -> tuple[bool, str]:
        if self.model is None or not callable(self.model):
            return False, "Model is None or not callable."
        return True, f"Model '{type(self.model).__name__}' supports forward occlusion."

    @staticmethod
    def _extract_logits(outputs: Any) -> Any:
        logits = getattr(outputs, "logits", outputs)
        if isinstance(logits, (tuple, list)):
            logits = logits[0]
        return logits

    @staticmethod
    def _class_margin(logits: Any, target_class: int) -> Any:
        num_classes = int(logits.shape[-1])
        if num_classes <= 1:
            return logits[:, 0]
        cls_idx = min(max(int(target_class), 0), num_classes - 1)
        other_indices = [i for i in range(num_classes) if i != cls_idx]
        other_max = logits[:, other_indices].max(dim=-1).values
        return logits[:, cls_idx] - other_max

    def _compute_saliency_map(self, input_tensor: Any, target_class: int) -> Any:
        """Compute causal patch occlusion saliency map in [0, 1] of shape (224, 224)."""
        import torch
        import torch.nn.functional as F

        x = input_tensor.detach()
        _, _, height, width = x.shape

        row_starts = list(range(0, max(1, height - self.patch_size + 1), self.stride))
        col_starts = list(range(0, max(1, width - self.patch_size + 1), self.stride))
        if not row_starts:
            row_starts = [0]
        if not col_starts:
            col_starts = [0]
        if row_starts[-1] + self.patch_size < height:
            row_starts.append(max(0, height - self.patch_size))
        if col_starts[-1] + self.patch_size < width:
            col_starts.append(max(0, width - self.patch_size))

        n_rows = len(row_starts)
        n_cols = len(col_starts)

        with torch.inference_mode():
            base_logits = self._extract_logits(self.model(x))
            base_margin = float(self._class_margin(base_logits, target_class)[0])

            coords = [(r, c) for r in row_starts for c in col_starts]
            drops: list[Any] = []
            for start in range(0, len(coords), self.batch_size):
                chunk = coords[start : start + self.batch_size]
                batch = x.repeat(len(chunk), 1, 1, 1)
                for idx, (r0, c0) in enumerate(chunk):
                    r1 = min(height, r0 + self.patch_size)
                    c1 = min(width, c0 + self.patch_size)
                    batch[idx, :, r0:r1, c0:c1] = self.baseline_value
                occ_logits = self._extract_logits(self.model(batch))
                occ_margins = self._class_margin(occ_logits, target_class)
                drops.append(base_margin - occ_margins)

            raw_grid = torch.cat(drops, dim=0)
            if float(raw_grid.max()) > 0.0:
                raw_grid = raw_grid.clamp(min=0.0)
            grid = raw_grid.reshape(1, 1, n_rows, n_cols).float()
            cam = F.interpolate(
                grid, size=(224, 224), mode="bilinear", align_corners=False
            )
            cam = cam.squeeze().detach().cpu()
            cam_min, cam_max = float(cam.min()), float(cam.max())
            if cam_max > cam_min:
                cam = (cam - cam_min) / (cam_max - cam_min)
            else:
                cam = torch.zeros_like(cam)
            return cam
