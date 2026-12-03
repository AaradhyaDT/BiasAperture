"""Shared base class and utilities for architecture-aware visual explainers.

Provides demographic stratified sampling, safe disk image resolution,
heatmap overlay rendering, R-015 base64 data-URI encoding, and a unified
``BaseVisualExplainer`` interface for Grad-CAM, GMAR, Contrastive Saliency,
and Eigen-CAM.
"""

from __future__ import annotations

import base64
import io
import logging
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bias_aperture.explainability.shap import ExplanationResult
from bias_aperture.schema import MetricResult, SubjectRecord

logger = logging.getLogger(__name__)


def stratified_sample_records(
    records: Sequence[SubjectRecord],
    sample_size: int,
) -> list[SubjectRecord]:
    """Select up to ``sample_size`` records via demographic stratification."""
    if len(records) <= sample_size:
        return list(records)

    cohort_buckets: dict[str, list[SubjectRecord]] = {}
    for record in records:
        key = getattr(record, "race", None) or "default"
        cohort_buckets.setdefault(str(key), []).append(record)

    sampled: list[SubjectRecord] = []
    bucket_items = {k: list(v) for k, v in cohort_buckets.items()}
    keys = sorted(bucket_items.keys())
    idx = 0
    while len(sampled) < sample_size and any(bucket_items.values()):
        k = keys[idx % len(keys)]
        if bucket_items[k]:
            sampled.append(bucket_items[k].pop(0))
        idx += 1
    return sampled


def find_image_path(image_id: str, image_dir: Path | None) -> Path | None:
    """Locate an image file on disk from ``image_id`` or ``image_dir``."""
    candidate = Path(image_id)
    if candidate.is_file():
        return candidate
    if image_dir is None:
        return None

    search_roots: tuple[Path, ...] = (
        image_dir,
        image_dir / "val",
        image_dir / "train",
        image_dir / "detected_faces" / "val",
        image_dir / "detected_faces" / "train",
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


def overlay_heatmap(pil_img: Any, cam: Any, alpha: float = 0.5) -> Any:
    """Blend a 2D float heatmap tensor/array in [0, 1] onto a PIL image."""
    import numpy as np
    from PIL import Image

    cam_np = cam.detach().cpu().numpy() if hasattr(cam, "detach") else np.asarray(cam)
    cam_np = np.clip(cam_np, 0.0, 1.0)
    r = np.clip(1.5 - np.abs(4.0 * cam_np - 3.0), 0.0, 1.0)
    g = np.clip(1.5 - np.abs(4.0 * cam_np - 2.0), 0.0, 1.0)
    b = np.clip(1.5 - np.abs(4.0 * cam_np - 1.0), 0.0, 1.0)
    heatmap_rgb = np.stack([r, g, b], axis=-1)
    heatmap_img = Image.fromarray((heatmap_rgb * 255).astype(np.uint8))
    base_rgb = pil_img.convert("RGB")
    if heatmap_img.size != base_rgb.size:
        heatmap_img = heatmap_img.resize(base_rgb.size)
    return Image.blend(base_rgb, heatmap_img, alpha=alpha)


def encode_pil_to_data_uri(pil_img: Any) -> str:
    """Encode a PIL Image into an inline PNG base64 data URI (R-015 compliant)."""
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def resolve_norm_stats(
    model_name: str,
    default_mean: tuple[float, float, float] = (0.485, 0.456, 0.406),
    default_std: tuple[float, float, float] = (0.229, 0.224, 0.225),
) -> tuple[list[float], list[float]]:
    """Resolve image normalization mean/std from HuggingFace processor if cached."""
    mean = list(default_mean)
    std = list(default_std)
    try:
        from transformers import AutoImageProcessor

        processor = AutoImageProcessor.from_pretrained(
            model_name, local_files_only=True
        )
        if getattr(processor, "image_mean", None):
            mean = list(processor.image_mean)
        if getattr(processor, "image_std", None):
            std = list(processor.image_std)
    except Exception:
        pass
    return mean, std


def _resolve_model_device(model: Any) -> Any:
    """Return the torch device of ``model`` parameters/buffers, or ``None``."""
    params_fn = getattr(model, "parameters", None)
    if callable(params_fn):
        try:
            first_param = next(iter(params_fn()), None)
            if first_param is not None and hasattr(first_param, "device"):
                return first_param.device
        except Exception:
            pass
    buffers_fn = getattr(model, "buffers", None)
    if callable(buffers_fn):
        try:
            first_buf = next(iter(buffers_fn()), None)
            if first_buf is not None and hasattr(first_buf, "device"):
                return first_buf.device
        except Exception:
            pass
    return None


def infer_target_class(record: SubjectRecord, model: Any = None) -> int:
    """Map predicted/true gender label string to binary class index (0 or 1)."""
    raw_label = getattr(record, "predicted_label", None)
    if raw_label is None or str(raw_label).strip() == "":
        raw_label = getattr(record, "true_label", "Male")
    pred_label = str(raw_label).strip().lower()

    if pred_label in ("0", "0.0", "female", "f", "woman", "girl"):
        is_female = True
    elif pred_label in ("1", "1.0", "male", "m", "man", "boy"):
        is_female = False
    else:
        is_female = "female" in pred_label

    id2label = getattr(getattr(model, "config", None), "id2label", None)
    if isinstance(id2label, dict):
        for raw_idx, raw_name in id2label.items():
            name = str(raw_name).strip().lower()
            if (is_female and "female" in name) or (
                not is_female and "male" in name and "female" not in name
            ):
                try:
                    return int(raw_idx)
                except (TypeError, ValueError):
                    pass
    return 0 if is_female else 1


class BaseVisualExplainer(ABC):
    """Abstract base class for architecture-specific visual explainers."""

    method_name: str = "visual"

    def __init__(
        self,
        model: Any = None,
        sample_size: int = 100,
        output_dir: Path | str = Path("report/visual_explainability"),
        image_dir: Path | str | None = None,
        model_name: str | None = None,
    ) -> None:
        self.model = model
        self.sample_size = sample_size
        self.output_dir = Path(output_dir)
        self.image_dir = Path(image_dir) if image_dir is not None else None
        self.model_name = model_name or ""
        self.generated_paths: list[str] = []
        self.saved_file_paths: list[Path] = []
        self.generated_metadata: list[dict[str, Any]] = []

    def _unavailable_result(self, reason: str) -> list[ExplanationResult]:
        return [
            ExplanationResult(
                subgroup="ALL",
                metric_name=self.method_name,
                details=reason,
            )
        ]

    @abstractmethod
    def _validate_architecture(self) -> tuple[bool, str]:
        """Return ``(True, reason)`` if ``self.model`` is compatible."""

    @abstractmethod
    def _compute_saliency_map(self, input_tensor: Any, target_class: int) -> Any:
        """Compute a normalized 2D saliency map in [0, 1] of shape (224, 224)."""

    def _auto_resolve_model(self) -> Any:
        """Load a cached/remote HuggingFace checkpoint if ``model_name`` is set."""
        if not self.model_name:
            return None
        try:
            from transformers import AutoModelForImageClassification

            try:
                hf_model = AutoModelForImageClassification.from_pretrained(
                    self.model_name, local_files_only=True
                )
            except Exception:
                hf_model = AutoModelForImageClassification.from_pretrained(
                    self.model_name
                )
            hf_model.eval()
            return hf_model
        except Exception as exc:
            logger.warning(
                "%s: HuggingFace checkpoint '%s' unavailable: %s",
                self.__class__.__name__,
                self.model_name,
                exc,
            )
            return None

    def run(
        self,
        records: Sequence[SubjectRecord],
        predictions: Sequence[MetricResult] | None = None,
    ) -> list[ExplanationResult]:
        """Execute visual explainability over stratified sampled records."""
        del predictions
        self.generated_paths = []
        self.saved_file_paths = []
        self.generated_metadata = []

        if not records:
            return self._unavailable_result(
                f"{self.method_name} skipped: no records supplied."
            )

        if self.model is None:
            self.model = self._auto_resolve_model()
            if self.model is None:
                return self._unavailable_result(
                    f"{self.method_name} results not available because a compatible "
                    "model checkpoint could not be loaded."
                )

        compatible, reason = self._validate_architecture()
        if not compatible:
            return self._unavailable_result(
                f"{self.method_name} results not available for this architecture "
                f"({type(self.model).__name__}): {reason}"
            )

        try:
            from PIL import Image
            from torchvision import transforms
        except ImportError as exc:
            return self._unavailable_result(
                f"{self.method_name} results not available: missing dependency ({exc})."
            )

        sampled = stratified_sample_records(records, self.sample_size)
        norm_mean, norm_std = resolve_norm_stats(self.model_name)
        preprocess = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=norm_mean, std=norm_std),
            ]
        )

        self.output_dir.mkdir(parents=True, exist_ok=True)
        was_training = bool(getattr(self.model, "training", False))
        self.model.eval()

        missing_count = 0
        last_error: str | None = None
        model_device = _resolve_model_device(self.model)
        try:
            for idx, record in enumerate(sampled):
                img_path = find_image_path(record.image_id, self.image_dir)
                if img_path is None:
                    missing_count += 1
                    continue

                try:
                    pil_img = Image.open(img_path).convert("RGB")
                    input_tensor = preprocess(pil_img).unsqueeze(0)
                    if model_device is not None and hasattr(input_tensor, "to"):
                        input_tensor = input_tensor.to(model_device)
                    target_class = infer_target_class(record, model=self.model)
                    saliency = self._compute_saliency_map(input_tensor, target_class)

                    out_filename = (
                        f"{self.method_name}_{idx:04d}_{Path(record.image_id).stem}.png"
                    )
                    out_path = self.output_dir / out_filename

                    blend = overlay_heatmap(pil_img.resize((224, 224)), saliency)
                    blend.save(out_path)
                    data_uri = encode_pil_to_data_uri(blend)

                    self.generated_paths.append(data_uri)
                    self.saved_file_paths.append(out_path)
                    self.generated_metadata.append(
                        {
                            "image_id": str(record.image_id),
                            "method": self.method_name,
                            "race": str(getattr(record, "race", "")),
                            "gender": str(getattr(record, "gender", "")),
                            "age": str(getattr(record, "age", "")),
                            "true_label": str(getattr(record, "true_label", "")),
                            "predicted_label": str(
                                getattr(record, "predicted_label", "")
                            ),
                            "target_class": target_class,
                            "sample_index": len(self.generated_paths),
                        }
                    )
                except Exception as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    logger.debug(
                        "%s failed for %s: %s",
                        self.method_name,
                        record.image_id,
                        exc,
                    )
                    continue
        finally:
            if was_training:
                self.model.train()

        if not self.generated_paths:
            if self.image_dir is None:
                msg = (
                    f"{self.method_name} visual explainability is not available for "
                    "this CSV-only audit because no image directory was supplied "
                    "(--gradcam-image-dir)."
                )
            elif last_error and missing_count < len(sampled):
                msg = (
                    f"{self.method_name} results not available: saliency computation "
                    f"failed ({last_error})."
                )
            else:
                msg = (
                    f"{self.method_name} results not available: dataset images could "
                    f"not be retrieved ({missing_count}/{len(sampled)} missing)."
                )
            return self._unavailable_result(msg)

        return [
            ExplanationResult(
                subgroup="ALL",
                metric_name=self.method_name,
                base64_visualizations=list(self.generated_paths),
                details=(
                    f"Generated {len(self.generated_paths)} {self.method_name} "
                    f"visual heatmaps from {len(sampled)} stratified samples."
                ),
            )
        ]
