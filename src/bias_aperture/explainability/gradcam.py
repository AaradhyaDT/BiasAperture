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


def is_cnn_model(model: Any) -> tuple[bool, str]:
    """Determine whether a model possesses a convolutional backbone for Grad-CAM.

    Standard Grad-CAM (Selvaraju et al., ICCV 2017) computes gradients with respect
    to 2D spatial feature maps of convolutional layers (torch.nn.Conv2d). Models
    lacking convolutional layers (such as MLPs or tabular classifiers) or Vision
    Transformers (ViT, Swin, SigLIP, DeiT) where feature representations consist of
    1D sequence tokens produced by self-attention and MLP blocks are not compatible
    with standard Grad-CAM.

    Parameters
    ----------
    model : Any
        Model object to evaluate.

    Returns
    -------
    tuple[bool, str]
        (is_cnn, diagnostic_message)
    """
    try:
        import torch.nn as nn
    except ImportError:
        return False, "PyTorch is not installed in the environment."

    if not isinstance(model, nn.Module):
        return (
            False,
            f"Model type '{type(model).__name__}' is not a PyTorch nn.Module.",
        )

    # 1. Check HuggingFace configuration model_type if present
    if hasattr(model, "config") and hasattr(model.config, "model_type"):
        model_type = str(model.config.model_type).lower()
        non_cnn_hf_types = {
            "vit",
            "deit",
            "swin",
            "swinv2",
            "beit",
            "clip_vision_model",
            "siglip_vision_model",
            "siglip",
            "dpt",
            "glpn",
            "bert",
            "roberta",
            "gpt2",
            "t5",
        }
        if model_type in non_cnn_hf_types:
            return (
                False,
                f"Model architecture '{model.config.model_type}' is a Vision "
                "Transformer / attention-based network, not a Convolutional Neural "
                "Network (CNN). Standard Grad-CAM requires 2D convolutional "
                "feature maps (torch.nn.Conv2d) to compute spatial activations.",
            )

    # 2. Check class / type name for Transformer indicators
    cls_name = type(model).__name__.lower()
    non_cnn_name_substrings = [
        "vit",
        "visiontransformer",
        "swin",
        "transformer",
        "siglip",
        "deit",
        "beit",
    ]
    if any(sub in cls_name for sub in non_cnn_name_substrings):
        return (
            False,
            f"Model class '{type(model).__name__}' is a Vision Transformer or "
            "attention architecture. Standard Grad-CAM requires 2D convolutional "
            "feature maps (torch.nn.Conv2d) to compute spatial activations.",
        )

    # 3. Check for 2D convolutional layers (Conv2d)
    conv2d_layers = [
        name for name, mod in model.named_modules() if isinstance(mod, nn.Conv2d)
    ]
    if not conv2d_layers:
        return (
            False,
            f"Model '{type(model).__name__}' does not contain any 2D convolutional "
            "layers (torch.nn.Conv2d). Grad-CAM is strictly designed for "
            "convolutional neural networks.",
        )

    # 4. Handle Vision Transformers that use a single Conv2d only as patch tokenizer
    if len(conv2d_layers) == 1 and any(
        "patch" in name or "proj" in name or "embed" in name for name in conv2d_layers
    ):
        has_attention = any(
            "attention" in name.lower() or "encoder.layer" in name.lower()
            for name, _ in model.named_modules()
        )
        if has_attention:
            return (
                False,
                f"Model '{type(model).__name__}' is a Vision Transformer utilizing "
                "a single patch projection layer for tokenization rather than a "
                "convolutional feature hierarchy. Standard Grad-CAM requires deep "
                "2D convolutional feature maps.",
            )

    return True, "Model has convolutional layers compatible with Grad-CAM."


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
        self.generated_metadata: list[dict[str, Any]] = []

    def _resolve_target_layer(self) -> str | None:
        """Find the name of the final 2D convolutional layer in the model."""
        if self.target_layer:
            return self.target_layer
        if self.model is None:
            return None

        try:
            import torch.nn as nn

            last_conv_name = None
            for name, module in self.model.named_modules():
                if isinstance(module, nn.Conv2d):
                    last_conv_name = name
            return last_conv_name
        except Exception:
            return None

    def _find_image_path(self, image_id: str) -> Path | None:
        """Locate image file on disk checking image directory or existing paths."""
        candidate = Path(image_id)
        if candidate.is_file():
            return candidate

        # If no image directory was specified, do not search project folders.
        # CSV prediction audits must explicitly specify --gradcam-image-dir.
        if self.image_dir is None:
            return None

        search_roots: list[Path] = [
            self.image_dir,
            self.image_dir / "val",
            self.image_dir / "train",
            self.image_dir / "detected_faces" / "val",
            self.image_dir / "detected_faces" / "train",
        ]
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
        target_name = self.target_layer or self._resolve_target_layer()
        if target_name:
            named_mods = dict(self.model.named_modules())
            last_conv = named_mods.get(target_name)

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

        is_cnn, non_cnn_reason = is_cnn_model(self.model)
        if not is_cnn:
            raise ValueError(
                "Cannot validate Grad-CAM fidelity on non-CNN model "
                f"({type(self.model).__name__}): {non_cnn_reason}"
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
        self.generated_metadata = []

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

        # Validate that the model is a CNN (Grad-CAM requires CNN backbones)
        is_cnn, non_cnn_reason = is_cnn_model(self.model)
        if not is_cnn:
            logger.warning("GradCamExplainer: model is not a CNN: %s", non_cnn_reason)
            model_type_name = (
                getattr(getattr(self.model, "config", None), "model_type", None)
                or type(self.model).__name__
            )
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=(
                        "Grad-CAM results not available because the evaluated "
                        f"model ({model_type_name}) is not a Convolutional "
                        f"Neural Network (CNN). {non_cnn_reason} "
                        "Standard Grad-CAM requires 2D convolutional feature "
                        "maps (torch.nn.Conv2d) to compute spatial gradient-weighted "
                        "activations."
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

        # Stratified sampling across demographic cohorts for representative heatmaps
        if len(records) > self.sample_size:
            cohort_buckets: dict[str, list[SubjectRecord]] = {}
            for r in records:
                key = getattr(r, "race", None) or "default"
                cohort_buckets.setdefault(str(key), []).append(r)

            sampled_records: list[SubjectRecord] = []
            bucket_items = {k: list(v) for k, v in cohort_buckets.items()}
            keys = sorted(bucket_items.keys())
            idx_rr = 0
            while len(sampled_records) < self.sample_size and any(
                bucket_items.values()
            ):
                k = keys[idx_rr % len(keys)]
                if bucket_items[k]:
                    sampled_records.append(bucket_items[k].pop(0))
                idx_rr += 1
        else:
            sampled_records = list(records)

        # Resolve normalization constants once outside the per-image loop
        norm_mean = [0.485, 0.456, 0.406]
        norm_std = [0.229, 0.224, 0.225]
        try:
            from transformers import AutoImageProcessor

            processor = AutoImageProcessor.from_pretrained(
                self.model_name, local_files_only=True
            )
            if hasattr(processor, "image_mean") and processor.image_mean:
                norm_mean = list(processor.image_mean)
            if hasattr(processor, "image_std") and processor.image_std:
                norm_std = list(processor.image_std)
        except Exception:
            pass

        norm_transform = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=norm_mean,
                    std=norm_std,
                ),
            ]
        )

        resolved_target_layer = self.target_layer or self._resolve_target_layer()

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
                    input_tensor = norm_transform(pil_img).unsqueeze(0)
                    device = next(self.model.parameters()).device
                    input_tensor = input_tensor.to(device)

                    # Create a fresh GradCAM extractor per image so hooks never
                    # carry stale activations from a previous forward pass.
                    cam_extractor = None
                    if GradCAM is not None:
                        try:
                            cam_extractor = GradCAM(
                                self.model, target_layer=resolved_target_layer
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
                    self.generated_metadata.append(
                        {
                            "image_id": str(record.image_id),
                            "race": str(getattr(record, "race", "")),
                            "gender": str(getattr(record, "gender", "")),
                            "age": str(getattr(record, "age", "")),
                            "true_label": str(getattr(record, "true_label", "")),
                            "predicted_label": str(
                                getattr(record, "predicted_label", "")
                            ),
                            "target_class": target_class,
                            "sample_index": generated_count + 1,
                        }
                    )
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
            if self.image_dir is None:
                unavailable_msg = (
                    "Grad-CAM visual explainability is not available for this "
                    "CSV predictions audit: the input is a tabular predictions "
                    "file and no image directory was specified (--gradcam-image-dir). "
                    "Grad-CAM requires raw image pixel inputs to compute "
                    "gradient-weighted convolutional activation maps. "
                    "To enable visual heatmaps, specify the image directory "
                    "via --gradcam-image-dir."
                )
            else:
                unavailable_msg = (
                    "Grad-CAM results not available because dataset image files "
                    "could not be retrieved from the specified directory "
                    f"'{self.image_dir}'. The evaluated records specify image "
                    "identifiers, but the corresponding files do not exist at that "
                    "location. Verify that --gradcam-image-dir points to the actual "
                    "folder containing the image files."
                )
            return [
                ExplanationResult(
                    subgroup="ALL",
                    metric_name="gradcam",
                    details=unavailable_msg,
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
                base64_visualizations=list(self.generated_paths),
                details=details_msg,
            )
        ]
