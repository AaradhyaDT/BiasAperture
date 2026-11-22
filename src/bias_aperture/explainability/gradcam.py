"""Grad-CAM visual explainability engine for convolutional vision models.

Generates gradient-weighted class activation maps (Grad-CAM) to highlight image
regions that most strongly influence model predictions across demographic cohorts.
"""

from __future__ import annotations

import base64
import io
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bias_aperture.explainability.shap import ExplanationResult
from bias_aperture.schema import SubjectRecord

logger = logging.getLogger(__name__)


class GradCamExplainer:
    """Computes and renders Grad-CAM visual heatmaps for sampled predictions."""

    # Default HuggingFace repo for the FairFace ResNet-34 multi-task classifier
    # that produced the canonical benchmark predictions.
    _FAIRFACE_RESNET34_REPO = "crangana/trained-gender"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        target_layer: str | None = None,
        image_dir: Path | str | None = None,
        model_name: str | None = None,
    ) -> None:
        self.model = model
        self.sample_size = sample_size
        self.output_dir = Path(output_dir)
        self.target_layer = target_layer
        self.image_dir = Path(image_dir) if image_dir is not None else None
        self.model_name = model_name or self._FAIRFACE_RESNET34_REPO
        self.generated_paths: list[str] = []
        self.saved_file_paths: list[Path] = []

    def _find_image_path(self, image_id: str) -> Path | None:
        """Locate image file on disk checking multiple standard search roots."""
        candidate = Path(image_id)
        if candidate.is_file():
            return candidate

        search_roots: list[Path] = []
        if self.image_dir is not None:
            search_roots.extend(
                [
                    self.image_dir,
                    self.image_dir / "val",
                    self.image_dir / "train",
                    self.image_dir / "detected_faces" / "val",
                    self.image_dir / "detected_faces" / "train",
                ]
            )
        search_roots.extend(
            [
                Path("data/raw/fairface/detected_faces/val"),
                Path("data/raw/fairface/detected_faces/train"),
                Path("data/raw/fairface/detected_faces"),
                Path("data/raw/fairface/val"),
                Path("data/raw/fairface"),
                Path("data/fairface-img-margin025-trainval/val"),
                Path("data/fairface-img-margin025-trainval"),
                Path("data/val"),
                Path("data/images"),
                Path("data"),
                Path("."),
                Path("datasets"),
            ]
        )
        bare_name = Path(image_id).name
        for root in search_roots:
            p = root / image_id
            if p.is_file():
                return p
            p_bare = root / bare_name
            if p_bare.is_file():
                return p_bare
        return None

    def _auto_resolve_model(self) -> Any:
        """Load the FairFace ResNet-34 checkpoint from HuggingFace (or fall back
        to a plain ImageNet ResNet-34 baseline when network is unavailable).

        The checkpoint must match the model that produced the CSV predictions so
        that Grad-CAM highlights correspond to the same learned features.
        """
        try:
            from transformers import AutoModelForImageClassification

            logger.info(
                "GradCamExplainer: loading FairFace checkpoint '%s' for Grad-CAM...",
                self.model_name,
            )
            # Try offline cache first to avoid slow network timeouts
            try:
                hf_model = AutoModelForImageClassification.from_pretrained(
                    self.model_name, local_files_only=True
                )
            except Exception:
                hf_model = AutoModelForImageClassification.from_pretrained(
                    self.model_name
                )
            hf_model.eval()
            logger.info(
                "GradCamExplainer: checkpoint '%s' loaded successfully.",
                self.model_name,
            )
            return hf_model
        except Exception as hf_exc:
            logger.warning(
                "GradCamExplainer: HuggingFace checkpoint unavailable (%s); "
                "falling back to ImageNet ResNet-34 baseline. "
                "Heatmaps will reflect ImageNet features, NOT FairFace predictions.",
                hf_exc,
            )

        # Fallback: plain ImageNet ResNet-34
        try:
            import torchvision.models as tv_models

            logger.info(
                "GradCamExplainer: auto-initializing ImageNet ResNet-34 baseline "
                "(heatmaps are approximate — use --gradcam-model-name to load the "
                "exact checkpoint)."
            )
            try:
                model = tv_models.resnet34(weights=tv_models.ResNet34_Weights.DEFAULT)
            except Exception:
                model = tv_models.resnet34(pretrained=True)
            model.eval()
            return model
        except Exception as exc:
            logger.warning(
                "GradCamExplainer: failed to initialize any PyTorch model: %s", exc
            )
            return None

    def _compute_native_gradcam(self, input_tensor: Any, target_class: int) -> Any:
        """Native PyTorch Grad-CAM computation when torchcam is unavailable."""
        import torch
        import torch.nn.functional as F

        last_conv = None
        if self.target_layer:
            named_mods = dict(self.model.named_modules())
            last_conv = named_mods.get(self.target_layer)

        if last_conv is None:
            for module in self.model.modules():
                if isinstance(module, torch.nn.Conv2d):
                    last_conv = module

        if last_conv is None:
            return torch.zeros((224, 224), dtype=torch.float32)

        activations: list[torch.Tensor] = []
        gradients: list[torch.Tensor] = []

        def forward_hook(module: Any, inp: Any, out: Any) -> None:
            activations.append(out[0] if isinstance(out, (tuple, list)) else out)

        def backward_hook(module: Any, grad_in: Any, grad_out: Any) -> None:
            res = grad_out[0] if isinstance(grad_out, (tuple, list)) else grad_out
            gradients.append(res)

        h_f = last_conv.register_forward_hook(forward_hook)
        h_b = last_conv.register_full_backward_hook(backward_hook)

        try:
            with torch.set_grad_enabled(True):
                output = self.model(input_tensor)
                if hasattr(output, "logits"):
                    output = output.logits
                elif isinstance(output, (tuple, list)):
                    output = output[0]

                self.model.zero_grad()
                one_hot = torch.zeros_like(output)
                one_hot[0, target_class] = 1.0
                output.backward(gradient=one_hot, retain_graph=True)

                if not activations or not gradients:
                    return torch.zeros((224, 224), dtype=torch.float32)

                act = activations[0]
                grad = gradients[0]
                weights = grad.mean(dim=(2, 3), keepdim=True)
                cam = torch.relu((weights * act).sum(dim=1, keepdim=True))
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
            h_b.remove()

    def _overlay_heatmap(self, pil_img: Any, cam: Any, alpha: float = 0.5) -> Any:
        """Blend a 2D float heatmap tensor in [0, 1] onto a PIL image."""
        import numpy as np
        from PIL import Image

        cam_np = cam.numpy()
        # Jet colormap approximation: Red=high, Blue=low
        r = np.clip(1.5 - np.abs(4.0 * cam_np - 3.0), 0.0, 1.0)
        g = np.clip(1.5 - np.abs(4.0 * cam_np - 2.0), 0.0, 1.0)
        b = np.clip(1.5 - np.abs(4.0 * cam_np - 1.0), 0.0, 1.0)
        heatmap_rgb = np.stack([r, g, b], axis=-1)
        heatmap_img = Image.fromarray((heatmap_rgb * 255).astype(np.uint8))
        return Image.blend(pil_img.convert("RGB"), heatmap_img, alpha=alpha)

    def validate_fidelity(
        self,
        input_image: Any,
        target_class: int | None = None,
    ) -> Any:
        """Validate Grad-CAM heatmaps against scientific sanity checks.

        Evaluates spatial variance, weight randomization sensitivity
        (Adebayo et al. 2018), and class discriminativeness.
        """
        import torch
        from PIL import Image
        from torchvision import transforms

        from bias_aperture.explainability.validation import validate_gradcam_fidelity

        if self.model is None:
            self.model = self._auto_resolve_model()
            if self.model is None:
                raise RuntimeError(
                    "Cannot validate fidelity: model checkpoint unavailable."
                )

        if isinstance(input_image, (str, Path)):
            pil_img = Image.open(input_image).convert("RGB")
        elif isinstance(input_image, Image.Image):
            pil_img = input_image
        elif isinstance(input_image, torch.Tensor):
            return validate_gradcam_fidelity(
                model=self.model,
                input_tensor=input_image,
                target_class=target_class,
                target_layer=self.target_layer,
            )
        else:
            raise TypeError(f"Unsupported input image type: {type(input_image)}")

        norm_transform = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406],
                    std=[0.229, 0.224, 0.225],
                ),
            ]
        )
        tensor = norm_transform(pil_img).unsqueeze(0)
        return validate_gradcam_fidelity(
            model=self.model,
            input_tensor=tensor,
            target_class=target_class,
            target_layer=self.target_layer,
        )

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
            Explanation results summarizing generated visual artifacts or
            unavailable reason if dataset images cannot be retrieved.
        """
        self.generated_paths = []
        self.saved_file_paths = []

        if not records:
            logger.info("GradCamExplainer: no records supplied; skipping.")
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details="Grad-CAM skipped: no records supplied.",
                )
            ]

        # Auto-resolve the FairFace ResNet-34 checkpoint if no model was supplied.
        if self.model is None:
            self.model = self._auto_resolve_model()
            if self.model is None:
                return [
                    ExplanationResult(
                        subgroup="ALL",
                        metric_name="gradcam",
                        details=(
                            "Grad-CAM results not available because a compatible model "
                            "checkpoint could not be loaded. Pass --gradcam-model-name "
                            "<hf-repo-id> or supply a torch.nn.Module via Python API."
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
                    details=(
                        f"Grad-CAM results not available: dependency missing: {exc}"
                    ),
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
                        "Grad-CAM results not available: model type "
                        f"{type(self.model)} is not a PyTorch nn.Module."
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

        was_training = self.model.training
        self.model.eval()

        generated_count = 0
        missing_images_count = 0

        try:
            for idx, record in enumerate(sampled_records):
                img_path = self._find_image_path(record.image_id)
                if img_path is None or not img_path.is_file():
                    # Dataset image cannot be retrieved on disk — skip it.
                    # Never generate dummy/synthetic canvases to fabricate heatmaps.
                    missing_images_count += 1
                    continue

                try:
                    pil_img = Image.open(img_path).convert("RGB")
                except Exception as img_exc:
                    logger.debug("Failed to read image %s: %s", img_path, img_exc)
                    missing_images_count += 1
                    continue

                try:
                    norm_transform = transforms.Compose(
                        [
                            transforms.Resize((224, 224)),
                            transforms.ToTensor(),
                            transforms.Normalize(
                                mean=[0.485, 0.456, 0.406],
                                std=[0.229, 0.224, 0.225],
                            ),
                        ]
                    )
                    input_tensor = norm_transform(pil_img).unsqueeze(0)
                    device = next(self.model.parameters()).device
                    input_tensor = input_tensor.to(device)

                    # Create a fresh GradCAM extractor per image so hooks never
                    # carry stale activations from a previous forward pass.
                    cam_extractor = None
                    if GradCAM is not None:
                        try:
                            cam_extractor = GradCAM(
                                self.model, target_layer=self.target_layer
                            )
                        except Exception:
                            cam_extractor = None

                    blend = None
                    if cam_extractor is not None:
                        try:
                            with cam_extractor:
                                output = self.model(input_tensor)
                                if isinstance(output, (tuple, list)):
                                    output = output[0]
                                elif hasattr(output, "logits"):
                                    output = output.logits
                                target_class = int(output.squeeze(0).argmax().item())
                                activation_map = cam_extractor(target_class, output)
                            if activation_map:
                                heatmap = activation_map[0].squeeze(0).detach().cpu()
                                mask = to_pil_image(heatmap, mode="F")
                                if overlay_mask is not None:
                                    blend = overlay_mask(
                                        pil_img.resize((224, 224)),
                                        mask,
                                        alpha=0.5,
                                    )
                                else:
                                    blend = mask.convert("RGB")
                        except Exception as cam_exc:
                            logger.debug(
                                "torchcam per-image extraction failed: %s", cam_exc
                            )
                            cam_extractor = None

                    if blend is None:
                        # Native fallback: manual hook-based Grad-CAM
                        with torch.set_grad_enabled(True):
                            output = self.model(input_tensor)
                            if isinstance(output, (tuple, list)):
                                output = output[0]
                            elif hasattr(output, "logits"):
                                output = output.logits
                            target_class = int(output.squeeze(0).argmax().item())
                        native_cam = self._compute_native_gradcam(
                            input_tensor, target_class
                        )
                        blend = self._overlay_heatmap(pil_img, native_cam)

                    out_filename = f"gradcam_{idx:04d}_{Path(record.image_id).stem}.png"
                    out_filepath = self.output_dir / out_filename
                    blend.save(out_filepath)
                    self.saved_file_paths.append(out_filepath)

                    # Base64 Data URI for lossless, air-gapped HTML embedding
                    buf = io.BytesIO()
                    blend.save(buf, format="PNG")
                    encoded_png = base64.b64encode(buf.getvalue()).decode("utf-8")
                    b64_uri = f"data:image/png;base64,{encoded_png}"
                    self.generated_paths.append(b64_uri)
                    generated_count += 1
                except Exception as exc:
                    logger.debug(
                        "Grad-CAM generation failed for %s: %s", record.image_id, exc
                    )
                    continue
        finally:
            if was_training:
                self.model.train()

        if generated_count == 0:
            logger.warning(
                "GradCamExplainer: 0 heatmaps generated because dataset images "
                "could not be retrieved (%d missing out of %d sampled records).",
                missing_images_count,
                len(sampled_records),
            )
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=(
                        "Grad-CAM results not available because dataset image files "
                        "could not be retrieved from disk. The evaluation records "
                        "specify image filenames, but the underlying image files were "
                        "not found at the specified location or standard dataset "
                        "search roots. To enable visual heatmaps, provide the "
                        "directory containing original dataset images using "
                        "--gradcam-image-dir."
                    ),
                )
            ]

        logger.info(
            "GradCamExplainer generated %d heatmaps from retrieved images in %s "
            "(%d records skipped: missing image file)",
            generated_count,
            self.output_dir,
            missing_images_count,
        )

        details_msg = (
            f"Generated {generated_count} Grad-CAM heatmaps from verified dataset "
            f"images in {self.output_dir}."
        )
        if missing_images_count > 0:
            details_msg += (
                f" ({missing_images_count} sampled records were skipped because image "
                "files could not be retrieved from disk.)"
            )

        return [
            ExplanationResult(
                subgroup="ALL",
                metric_name="gradcam",
                details=details_msg,
            )
        ]
