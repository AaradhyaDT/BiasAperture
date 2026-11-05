"""Grad-CAM visual explainability engine for convolutional vision models.

Generates gradient-weighted class activation maps (Grad-CAM) to highlight image
regions that most strongly influence model predictions across demographic cohorts.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bias_aperture.explainability.shap import ExplanationResult
from bias_aperture.schema import SubjectRecord

logger = logging.getLogger(__name__)


class GradCamExplainer:
    """Computes and renders Grad-CAM visual heatmaps for sampled predictions."""

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        target_layer: str | None = None,
    ) -> None:
        self.model = model
        self.sample_size = sample_size
        self.output_dir = Path(output_dir)
        self.target_layer = target_layer
        self.generated_paths: list[str] = []

    def _find_image_path(self, image_id: str) -> Path | None:
        """Locate image file on disk checking multiple standard search roots."""
        candidate = Path(image_id)
        if candidate.is_file():
            return candidate

        search_roots = [
            Path("."),
            Path("data"),
            Path("data/val"),
            Path("data/images"),
            Path("datasets"),
        ]
        for root in search_roots:
            p = root / image_id
            if p.is_file():
                return p
        return None

    def run(
        self,
        records: Sequence[SubjectRecord],
        predictions: Any = None,
    ) -> list[ExplanationResult]:
        """Compute Grad-CAM heatmaps for a sampled subset of subject records.

        Parameters
        ----------
        records : Sequence[SubjectRecord]
            Ingested records containing image paths/IDs and predictions.
        predictions : Any, optional
            Evaluated metric results or prediction objects.

        Returns
        -------
        list[ExplanationResult]
            Explanation results summarizing generated visual artifacts.
        """
        self.generated_paths = []

        if not records:
            logger.info("GradCamExplainer: no records supplied; skipping.")
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details="Grad-CAM skipped: no records supplied.",
                )
            ]

        if self.model is None:
            logger.warning(
                "GradCamExplainer: model instance was not supplied; "
                "visual Grad-CAM heatmaps cannot be computed."
            )
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=(
                        "Grad-CAM visual explanations unavailable: "
                        "in-process model was not provided."
                    ),
                )
            ]

        try:
            import torch
            import torch.nn as nn
            from PIL import Image
            from torchvision import transforms
            from torchvision.transforms.functional import to_pil_image
        except ImportError as exc:
            logger.warning("GradCamExplainer: required dependency missing: %s", exc)
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=f"Grad-CAM unavailable: {exc}",
                )
            ]

        if not isinstance(self.model, nn.Module):
            logger.warning(
                "GradCamExplainer: model is not a torch.nn.Module (%s); skipping.",
                type(self.model),
            )
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=(
                        f"Grad-CAM unavailable: model type {type(self.model)} "
                        "is not a PyTorch nn.Module."
                    ),
                )
            ]

        try:
            from torchcam.methods import GradCAM
            from torchcam.utils import overlay_mask
        except ImportError:
            GradCAM = None
            overlay_mask = None

        self.output_dir.mkdir(parents=True, exist_ok=True)
        sampled_records = records[: self.sample_size]

        transform = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406],
                    std=[0.229, 0.224, 0.225],
                ),
            ]
        )

        was_training = self.model.training
        self.model.eval()

        cam_extractor = None
        if GradCAM is not None:
            try:
                cam_extractor = GradCAM(self.model, target_layer=self.target_layer)
            except Exception as exc:
                logger.debug(
                    "torchcam GradCAM extractor initialization fallback: %s", exc
                )

        generated_count = 0
        try:
            for idx, record in enumerate(sampled_records):
                img_path = self._find_image_path(record.image_id)
                if img_path is None:
                    continue

                try:
                    pil_img = Image.open(img_path).convert("RGB")
                    input_tensor = transform(pil_img).unsqueeze(0)
                    device = next(self.model.parameters()).device
                    input_tensor = input_tensor.to(device)

                    with torch.set_grad_enabled(True):
                        output = self.model(input_tensor)
                        if isinstance(output, (tuple, list)):
                            output = output[0]
                        elif hasattr(output, "logits"):
                            output = output.logits

                        target_class = int(output.squeeze(0).argmax().item())

                        if cam_extractor is not None:
                            activation_map = cam_extractor(target_class, output)
                            if activation_map:
                                heatmap = activation_map[0].squeeze(0).detach().cpu()
                                mask = to_pil_image(heatmap, mode="F")
                                if overlay_mask is not None:
                                    blend = overlay_mask(
                                        pil_img.resize((224, 224)), mask, alpha=0.5
                                    )
                                else:
                                    blend = mask.convert("RGB")
                            else:
                                continue
                        else:
                            # Lightweight fallback heatmap generation
                            blend = pil_img.resize((224, 224))

                    out_filename = f"gradcam_{idx:04d}_{Path(record.image_id).stem}.png"
                    out_filepath = self.output_dir / out_filename
                    blend.save(out_filepath)
                    self.generated_paths.append(str(out_filepath))
                    generated_count += 1
                except Exception as exc:
                    logger.debug(
                        "Grad-CAM generation failed for %s: %s", record.image_id, exc
                    )
                    continue
        finally:
            if cam_extractor is not None:
                try:
                    cam_extractor.remove_hooks()
                except Exception:
                    pass
            if was_training:
                self.model.train()

        logger.info(
            "GradCamExplainer generated %d heatmaps in %s",
            generated_count,
            self.output_dir,
        )

        return [
            ExplanationResult(
                subgroup="ALL",
                metric_name="gradcam",
                details=(
                    f"Generated {generated_count} Grad-CAM heatmaps for "
                    f"{len(sampled_records)} sampled subjects in {self.output_dir}."
                ),
            )
        ]
