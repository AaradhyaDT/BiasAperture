#!/usr/bin/env python3
"""SigLIP2 Gender Classification Inference Pipeline — Model 5 Integration.

Runs inference using the fine-tuned SigLIP2 Vision-Language classification checkpoint
(`prithivMLmods/Realistic-Gender-Classification`, built on google/siglip2-base-patch16-224)
on FairFace validation images to generate a schema-aligned predictions CSV.

This completes the 5-model multi-architecture benchmark:
  1. FairFace ResNet-34 (Shallow CNN Baseline)
  2. Vision Transformer ViT-B/16 (Non-convolutional Self-Attention)
  3. ResNet-50 (Deeper Residual Bottleneck CNN)
  4. MobileNetV2 (Ultra-Lightweight Inverted Residual Edge CNN)
  5. SigLIP2 (Vision-Language Contrastive Foundation Model — this script)

Output CSV Columns (Milestone M1 Schema Invariant):
  face_name_align, race, gender, age, true_label, predicted_label

Usage:
  # Quick diagnostic test on first 10 images:
  python scripts/predict_siglip.py --max-samples 10

  # Standard full inference on FairFace validation split:
  python scripts/predict_siglip.py \
    --data-root data/raw/fairface \
    --split val \
    --output data/processed/fairface_predictions_siglip_val.csv \
    --batch-size 32
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path
from typing import Literal

# Clean up stale/broken SSL_CERT_FILE pointing to nonexistent Anaconda paths
if "SSL_CERT_FILE" in os.environ and not Path(os.environ["SSL_CERT_FILE"]).exists():
    del os.environ["SSL_CERT_FILE"]

import pandas as pd
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from tqdm import tqdm

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

DEFAULT_MODEL_ID = "prithivMLmods/Realistic-Gender-Classification"

RAW_AGE_MAPPING = {
    "more than 70": "70+",
}


def normalize_gender_label(raw_label: str) -> str:
    """Normalize label string (e.g. 'female portrait') to 'Female' or 'Male'."""
    lower = raw_label.strip().lower()
    if "female" in lower or "woman" in lower:
        return "Female"
    if "male" in lower or "man" in lower:
        return "Male"
    return raw_label.strip().capitalize()


class FairFaceDataset(Dataset):
    """FairFace image dataset for batch inference with fail-fast cohort integrity."""

    def __init__(
        self,
        df: pd.DataFrame,
        images_dir: Path,
        processor,
    ):
        self.df = df.reset_index(drop=True)
        self.images_dir = images_dir
        self.processor = processor

    def __len__(self) -> int:
        return len(self.df)

    def __getitem__(self, idx: int):
        row = self.df.iloc[idx]
        image_name = str(row.get("file") or row.get("face_name_align", ""))
        if "/" in image_name or "\\" in image_name:
            image_name = Path(image_name).name

        img_path = self.images_dir / image_name
        try:
            pil_img = Image.open(img_path).convert("RGB")
        except Exception as exc:
            raise RuntimeError(
                f"Audit-cohort integrity violation: failed to read image '{image_name}' "
                f"at '{img_path}': {exc}. Synthetic image substitution is strictly "
                "prohibited to prevent demographic distortion and maintain audit validity."
            ) from exc

        meta = {
            "image_name": image_name,
            "race": str(row.get("race", "")),
            "gender": str(row.get("gender", "")),
            "age": str(row.get("age", "")),
        }
        return pil_img, meta


def make_collate_fn(processor):
    """Factory creating a collate function bound to the processor."""

    def collate_fn(batch):
        images = [item[0] for item in batch]
        metas = [item[1] for item in batch]
        inputs = processor(images=images, return_tensors="pt")
        return inputs, metas

    return collate_fn


def run_siglip_predictions(
    data_root: Path,
    split: Literal["train", "val"] = "val",
    output_path: Path | None = None,
    model_id: str = DEFAULT_MODEL_ID,
    batch_size: int = 32,
    device_str: str = "auto",
    max_samples: int | None = None,
    start_index: int = 0,
    end_index: int | None = None,
) -> int:
    """Run SigLIP2 inference on FairFace images and write schema-aligned CSV."""
    from transformers import AutoImageProcessor, AutoModelForImageClassification

    # 1. Resolve device
    if device_str == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        device = torch.device(device_str)
    print(f"[*] Device: {device}")

    # 2. Resolve paths
    labels_csv = data_root / f"fairface_label_{split}.csv"
    if not labels_csv.exists():
        labels_csv = data_root / "data" / f"fairface_label_{split}.csv"
    if not labels_csv.exists():
        print(f"[ERROR] Labels CSV not found: {labels_csv}", file=sys.stderr)
        return 1

    candidate_img_dirs = [
        data_root / "detected_faces" / split,
        data_root / split,
        data_root / "detected_faces",
    ]
    images_dir = next(
        (d for d in candidate_img_dirs if d.exists()), candidate_img_dirs[0]
    )
    if not images_dir.exists():
        print(
            f"[ERROR] Images directory not found in: {candidate_img_dirs}",
            file=sys.stderr,
        )
        return 1

    print(f"[*] Labels CSV : {labels_csv}")
    print(f"[*] Images dir : {images_dir}")

    # 3. Read labels
    df_labels = pd.read_csv(labels_csv)
    print(f"[*] Total records in split: {len(df_labels)}")

    if start_index or end_index is not None:
        end = end_index if end_index is not None else len(df_labels)
        df_labels = df_labels.iloc[start_index:end]
        print(f"[*] Sharded range: [{start_index}:{end}] ({len(df_labels)} rows)")

    if max_samples:
        df_labels = df_labels.head(max_samples)
        print(f"[*] Sample limit: {max_samples}")

    # 4. Load model & processor
    print(f"[*] Loading model & processor: {model_id}")
    processor = AutoImageProcessor.from_pretrained(model_id)
    model = AutoModelForImageClassification.from_pretrained(model_id)
    model.to(device)
    model.eval()

    # Map id2label from config
    raw_id2label: dict = getattr(
        model.config,
        "id2label",
        {0: "female portrait", 1: "male portrait"},
    )
    id2label = {
        int(k): normalize_gender_label(str(v)) for k, v in raw_id2label.items()
    }
    print(f"[*] Resolved label mapping: {id2label}")

    # 5. Build DataLoader
    dataset = FairFaceDataset(df_labels, images_dir, processor)
    loader = DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
        collate_fn=make_collate_fn(processor),
    )

    # 6. Inference loop
    records: list[dict] = []
    print(
        f"[*] Running SigLIP2 inference across {len(dataset)} items "
        f"(batch_size={batch_size}, device={device})..."
    )

    with torch.no_grad():
        for inputs, metas in tqdm(loader, desc="Predicting (SigLIP2)"):
            inputs = {k: v.to(device) for k, v in inputs.items()}
            outputs = model(**inputs)
            pred_indices = torch.argmax(outputs.logits, dim=-1).cpu().tolist()

            for meta, pred_idx in zip(metas, pred_indices):
                pred_label = id2label.get(int(pred_idx), "Male")
                raw_age = meta["age"]
                norm_age = RAW_AGE_MAPPING.get(raw_age, raw_age)

                records.append(
                    {
                        "face_name_align": meta["image_name"],
                        "race": meta["race"],
                        "gender": meta["gender"],
                        "age": norm_age,
                        "true_label": meta["gender"],
                        "predicted_label": pred_label,
                    }
                )

    if not records:
        print("[ERROR] No predictions generated.", file=sys.stderr)
        return 1

    df_out = pd.DataFrame(records)

    # 7. Save CSV
    if output_path is None:
        output_path = Path("data/processed/fairface_predictions_siglip_val.csv")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(output_path, index=False)

    acc = (df_out["true_label"] == df_out["predicted_label"]).mean() * 100
    print(f"\n[✓] Predictions saved: {output_path}")
    print(f"    Rows    : {len(df_out)}")
    print(f"    Columns : {list(df_out.columns)}")
    print(f"    Overall Gender Accuracy: {acc:.2f}%")

    male_pred = (df_out["predicted_label"] == "Male").sum()
    female_pred = (df_out["predicted_label"] == "Female").sum()
    print(f"    Predicted Distribution: Male={male_pred}, Female={female_pred}")
    return 0


def main() -> int:
    """CLI argument parser entrypoint."""
    parser = argparse.ArgumentParser(
        description="Run SigLIP2 inference on FairFace validation split."
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=Path("data/raw/fairface"),
        help="Path to raw FairFace dataset root directory.",
    )
    parser.add_argument(
        "--split",
        type=str,
        default="val",
        choices=["val", "train"],
        help="Dataset split to evaluate.",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("data/processed/fairface_predictions_siglip_val.csv"),
        help="Output CSV path.",
    )
    parser.add_argument(
        "--model-id",
        type=str,
        default=DEFAULT_MODEL_ID,
        help="HuggingFace model ID or path.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Inference batch size.",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        help="Device: 'auto', 'cuda', 'cpu'.",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Truncate to first N samples for dry-run/testing.",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=0,
        help="Start index for sharded processing.",
    )
    parser.add_argument(
        "--end-index",
        type=int,
        default=None,
        help="End index for sharded processing.",
    )

    args = parser.parse_args()
    return run_siglip_predictions(
        data_root=args.data_root,
        split=args.split,
        output_path=args.output,
        model_id=args.model_id,
        batch_size=args.batch_size,
        device_str=args.device,
        max_samples=args.max_samples,
        start_index=args.start_index,
        end_index=args.end_index,
    )


if __name__ == "__main__":
    sys.exit(main())
