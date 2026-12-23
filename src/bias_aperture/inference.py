"""Unified in-process Hugging Face gender inference engine with prediction caching."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from bias_aperture.dataset_fetcher import DirectAuditCancelledError
from bias_aperture.schema import AGE_LABELS, GENDER_LABELS, RACE_LABELS

logger = logging.getLogger(__name__)

_MALE_ALIASES = frozenset({"male", "man", "men", "boy", "masculine", "m"})
_FEMALE_ALIASES = frozenset({"female", "woman", "women", "girl", "feminine", "f"})
_AGE_ALIASES = {"more than 70": "70+"}

InferenceProgressCallback = Callable[[str, int, str], None]


@dataclass(frozen=True, slots=True)
class InferenceRunResult:
    """Structured result from running or loading cached Hugging Face inference."""

    predictions_csv: Path
    total_records: int
    cache_hit: bool
    device: str
    model_id: str
    labels_csv: Path
    images_dir: Path
    model: Any = None


def _slugify_model_id(model_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model_id).strip("_") or "hf_model"


def validate_gender_label_map(id2label: dict[Any, Any] | None) -> dict[int, str]:
    """Validate and normalize a Hugging Face ``id2label`` map to ``Male`` / ``Female``.

    Fails loudly if the model's output classes cannot be unambiguously mapped to
    canonical BiasAperture binary gender labels.
    """
    if not id2label or not isinstance(id2label, dict):
        raise ValueError(
            "Model config does not expose an 'id2label' mapping for binary gender."
        )

    resolved: dict[int, str] = {}
    for raw_idx, raw_label in id2label.items():
        try:
            idx = int(raw_idx)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Non-integer class index {raw_idx!r} in id2label."
            ) from exc

        token = str(raw_label).strip().lower()
        words = set(re.findall(r"[a-z]+", token))
        is_male = token in _MALE_ALIASES or (
            bool(words & _MALE_ALIASES) and not bool(words & _FEMALE_ALIASES)
        )
        is_female = token in _FEMALE_ALIASES or (
            bool(words & _FEMALE_ALIASES) and not bool(words & _MALE_ALIASES)
        )
        if is_male and not is_female:
            resolved[idx] = "Male"
        elif is_female and not is_male:
            resolved[idx] = "Female"
        else:
            raise ValueError(
                f"Unrecognized gender label {raw_label!r} in id2label={id2label}. "
                "Custom models must expose binary Male/Female class labels."
            )

    if set(resolved.values()) != set(GENDER_LABELS):
        raise ValueError(
            f"Model id2label={id2label} must cover both 'Male' and 'Female' classes."
        )
    return resolved


def _stratify_dataframe(
    df: pd.DataFrame,
    sample_size: int | None,
    seed: int = 42,
) -> pd.DataFrame:
    """Deterministically sample up to ``sample_size`` rows stratified by ``race``."""
    if sample_size is None or sample_size >= len(df):
        return df.reset_index(drop=True)

    per_race = max(1, sample_size // len(RACE_LABELS))
    parts: list[pd.DataFrame] = []
    used_indices: list[int] = []
    for race in RACE_LABELS:
        sub = df[df["race"] == race]
        if sub.empty:
            continue
        take = min(per_race, len(sub))
        sampled = sub.sample(n=take, random_state=seed)
        parts.append(sampled)
        used_indices.extend(sampled.index.tolist())

    combined = pd.concat(parts, ignore_index=False) if parts else df.iloc[0:0]
    if len(combined) < sample_size:
        remaining = df.drop(index=used_indices, errors="ignore")
        need = min(sample_size - len(combined), len(remaining))
        if need > 0:
            extra = remaining.sample(n=need, random_state=seed)
            combined = pd.concat([combined, extra], ignore_index=False)

    return combined.iloc[:sample_size].reset_index(drop=True)


def _compute_dataset_fingerprint(labels_csv: Path, images_dir: Path) -> str:
    stat = labels_csv.stat()
    raw = (
        f"{labels_csv.resolve()}|{stat.st_size}|"
        f"{int(stat.st_mtime)}|{images_dir.resolve()}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _import_direct_ml() -> tuple[Any, Any, Any, Any]:
    """Lazy-import PyTorch, PIL, Torchvision, and Transformers with install guidance."""
    try:
        import torch
        import torchvision  # noqa: F401
        from PIL import Image
        from transformers import AutoImageProcessor, AutoModelForImageClassification
    except ImportError as exc:
        raise RuntimeError(
            "Direct Hugging Face inference requires optional ML dependencies "
            "(torch, torchvision, pillow, transformers). Install them with:\n"
            "  Windows: install.bat --direct\n"
            "  Linux/macOS: ./install.sh --direct\n"
            "  pip/uv: uv sync --extra direct (or pip install -e '.[direct]')"
        ) from exc
    return torch, Image, AutoImageProcessor, AutoModelForImageClassification


class _TorchvisionFallbackProcessor:
    """Standard 224x224 ImageNet fallback when HF lacks a preprocessor config."""

    def __init__(self) -> None:
        import torch
        from torchvision import transforms

        self._torch = torch
        self._transform = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406],
                    std=[0.229, 0.224, 0.225],
                ),
            ]
        )

    def __call__(
        self,
        *,
        images: list[Any],
        return_tensors: str = "pt",
    ) -> dict[str, Any]:
        if return_tensors != "pt":
            raise ValueError(
                f"Unsupported return_tensors={return_tensors!r}; expected 'pt'."
            )
        batch = self._torch.stack([self._transform(img) for img in images], dim=0)
        return {"pixel_values": batch}


class HuggingFaceGenderRunner:
    """In-process batched inference runner for Hugging Face gender classifiers."""

    def __init__(
        self,
        model_id: str,
        *,
        device: str = "auto",
        batch_size: int | None = None,
        cache_dir: Path | str = Path("data/cache/predictions"),
    ) -> None:
        cleaned_id = (model_id or "").strip()
        if not cleaned_id:
            raise ValueError("model_id must be a non-empty Hugging Face repository ID.")
        self.model_id = cleaned_id
        self.device_pref = device
        self.batch_size = batch_size
        self.cache_dir = Path(cache_dir)

    @staticmethod
    def _resolve_device(torch_mod: Any, pref: str) -> str:
        if pref != "auto":
            return pref
        if torch_mod.cuda.is_available():
            return "cuda"
        if hasattr(torch_mod.backends, "mps") and torch_mod.backends.mps.is_available():
            return "mps"
        return "cpu"

    def _load_model_and_processor(
        self,
        *,
        load_processor: bool = True,
    ) -> tuple[Any, Any, dict[int, str], str]:
        torch_mod, _, AutoImageProcessor, AutoModelForImageClassification = (
            _import_direct_ml()
        )
        device = self._resolve_device(torch_mod, self.device_pref)

        model = AutoModelForImageClassification.from_pretrained(
            self.model_id,
            trust_remote_code=False,
        )
        label_map = validate_gender_label_map(getattr(model.config, "id2label", None))
        model.to(device)
        model.eval()

        processor = None
        if load_processor:
            try:
                processor = AutoImageProcessor.from_pretrained(
                    self.model_id,
                    trust_remote_code=False,
                )
            except Exception:
                try:
                    from transformers import AutoFeatureExtractor

                    processor = AutoFeatureExtractor.from_pretrained(
                        self.model_id,
                        trust_remote_code=False,
                    )
                except Exception as exc:
                    # Transformers lists every known model type in this message.
                    reason = str(exc).partition("\n")[0].partition(". ")[0]
                    logger.warning(
                        "No Hugging Face image processor for '%s' (%s); "
                        "falling back to standard 224x224 ImageNet transforms.",
                        self.model_id,
                        reason,
                    )
                    logger.debug("Image processor lookup failed.", exc_info=exc)
                    processor = _TorchvisionFallbackProcessor()
        return model, processor, label_map, device

    @staticmethod
    def _resolve_image_path(images_dir: Path, raw_file: str) -> Path:
        name = Path(str(raw_file)).name
        candidates = (
            images_dir / name,
            images_dir / str(raw_file),
            images_dir.parent / str(raw_file),
        )
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(f"Image '{raw_file}' not found inside '{images_dir}'.")

    def run(
        self,
        dataset_root: Path | str,
        *,
        sample_size: int | None = 700,
        seed: int = 42,
        force_rerun: bool = False,
        return_model: bool = False,
        progress_cb: InferenceProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> InferenceRunResult:
        """Run or load cached batched inference over a local FairFace-layout dataset."""
        from bias_aperture.ui.dataset_scanner import scan_local_fairface

        root_path = Path(dataset_root).resolve()
        scan = scan_local_fairface(custom_root=root_path)
        if not scan.get("available"):
            raise FileNotFoundError(
                f"Valid FairFace dataset not found at '{root_path}': "
                f"{scan.get('reason')}"
            )

        direct_candidates = [
            root_path / "data" / "fairface_label_val.csv",
            root_path / "fairface_label_val.csv",
            root_path / scan["labels_csv"],
            Path(scan["labels_csv"]).resolve(),
        ]
        labels_csv = next(
            (p.resolve() for p in direct_candidates if p.is_file()),
            None,
        )
        if labels_csv is None:
            raise FileNotFoundError(
                f"FairFace labels CSV not found under '{root_path}' "
                f"({scan['labels_csv']})."
            )

        if self.batch_size is not None and self.batch_size <= 0:
            raise ValueError(
                f"batch_size must be a positive integer, got {self.batch_size!r}."
            )

        image_dir_candidates = (
            root_path / "val",
            root_path / "faces" / "val",
            root_path / "face_images" / "val",
            root_path / "detected_faces" / "val",
        )
        images_dir = next(
            (p for p in image_dir_candidates if p.is_dir()),
            None,
        )
        if images_dir is None:
            searched = ", ".join(str(p) for p in image_dir_candidates)
            raise FileNotFoundError(
                f"FairFace validation images directory not found under '{root_path}' "
                f"(searched: {searched})."
            )

        fingerprint = _compute_dataset_fingerprint(labels_csv, images_dir)
        size_tag = str(sample_size) if sample_size is not None else "full"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache_name = (
            f"{_slugify_model_id(self.model_id)}_n{size_tag}_s{seed}_{fingerprint}.csv"
        )
        cache_csv = self.cache_dir / cache_name

        if cache_csv.is_file() and not force_rerun:
            cached_df = pd.read_csv(cache_csv)
            loaded_model = None
            device_label = "cpu"
            if return_model:
                if progress_cb:
                    progress_cb(
                        "model_load",
                        20,
                        f"Cache hit! Loading '{self.model_id}' for visual XAI...",
                    )
                loaded_model, _, _, device_label = self._load_model_and_processor(
                    load_processor=False
                )
            if progress_cb:
                progress_cb(
                    "inference",
                    100,
                    f"Loaded {len(cached_df):,} cached rows for {self.model_id}.",
                )
            return InferenceRunResult(
                predictions_csv=cache_csv,
                total_records=len(cached_df),
                cache_hit=True,
                device=device_label,
                model_id=self.model_id,
                labels_csv=labels_csv,
                images_dir=images_dir,
                model=loaded_model,
            )

        if cancel_event is not None and cancel_event.is_set():
            raise DirectAuditCancelledError("Inference cancelled before model load.")

        if progress_cb:
            progress_cb(
                "model_load",
                10,
                f"Loading Hugging Face model '{self.model_id}'...",
            )
        model, processor, label_map, device = self._load_model_and_processor(
            load_processor=True
        )
        torch_mod, Image, _, _ = _import_direct_ml()

        df = pd.read_csv(labels_csv)
        file_col = "file" if "file" in df.columns else "face_name_align"
        df = df.copy()
        df["age"] = df["age"].astype(str).str.strip().replace(_AGE_ALIASES)
        df["race"] = df["race"].astype(str).str.strip()
        df["gender"] = df["gender"].astype(str).str.strip()
        df = df[
            df["race"].isin(RACE_LABELS)
            & df["gender"].isin(GENDER_LABELS)
            & df["age"].isin(AGE_LABELS)
        ].reset_index(drop=True)

        sampled_df = _stratify_dataframe(df, sample_size, seed=seed)
        total = len(sampled_df)
        if total == 0:
            raise ValueError(f"No valid FairFace rows remained in '{labels_csv}'.")

        effective_batch = self.batch_size or (32 if device in ("cuda", "mps") else 16)
        records_out: list[dict[str, str]] = []

        if progress_cb:
            progress_cb(
                "inference",
                0,
                (
                    f"Running {self.model_id} inference on {total:,} images "
                    f"({device.upper()})..."
                ),
            )

        for start in range(0, total, effective_batch):
            if cancel_event is not None and cancel_event.is_set():
                raise DirectAuditCancelledError("Inference cancelled by user.")

            chunk = sampled_df.iloc[start : start + effective_batch]
            pil_images = []
            meta_rows = []
            for _, row in chunk.iterrows():
                raw_file = str(row[file_col])
                img_path = self._resolve_image_path(images_dir, raw_file)
                with Image.open(img_path) as img:
                    pil_images.append(img.convert("RGB"))
                meta_rows.append(
                    {
                        "face_name_align": Path(raw_file).name,
                        "race": str(row["race"]),
                        "gender": str(row["gender"]),
                        "age": str(row["age"]),
                        "true_label": str(row["gender"]),
                    }
                )

            inputs = processor(images=pil_images, return_tensors="pt")
            inputs = {
                k: v.to(device) if hasattr(v, "to") else v for k, v in inputs.items()
            }
            with torch_mod.no_grad():
                outputs = model(**inputs)
                logits = outputs.logits if hasattr(outputs, "logits") else outputs[0]
                pred_indices = torch_mod.argmax(logits, dim=-1).detach().cpu().tolist()

            for meta, pred_idx in zip(meta_rows, pred_indices, strict=True):
                meta["predicted_label"] = label_map[int(pred_idx)]
                records_out.append(meta)

            done = len(records_out)
            if progress_cb:
                pct = int(100 * (done / total))
                progress_cb(
                    "inference",
                    pct,
                    f"Classified {done:,}/{total:,} images ({device.upper()})...",
                )

        out_df = pd.DataFrame(records_out)
        tmp_csv = cache_csv.with_suffix(".tmp")
        out_df.to_csv(tmp_csv, index=False)
        os.replace(tmp_csv, cache_csv)

        return InferenceRunResult(
            predictions_csv=cache_csv,
            total_records=len(out_df),
            cache_hit=False,
            device=device,
            model_id=self.model_id,
            labels_csv=labels_csv,
            images_dir=images_dir,
            model=model if return_model else None,
        )
