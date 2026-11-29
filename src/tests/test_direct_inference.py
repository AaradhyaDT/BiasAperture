"""Offline unit tests for HuggingFaceGenderRunner and label validation."""

from __future__ import annotations

import csv
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import torch
import torch.nn as nn
from PIL import Image

from bias_aperture.dataset_fetcher import DirectAuditCancelledError
from bias_aperture.inference import (
    HuggingFaceGenderRunner,
    _TorchvisionFallbackProcessor,
    validate_gender_label_map,
)
from bias_aperture.schema import RACE_LABELS


class _TinyGenderNet(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Conv2d(3, 4, kernel_size=3, padding=1)
        self.pool = nn.AdaptiveAvgPool2d((1, 1))
        self.fc = nn.Linear(4, 2)
        self.config = SimpleNamespace(
            model_type="resnet",
            id2label={0: "female", 1: "male"},
        )

    def forward(self, pixel_values: torch.Tensor) -> SimpleNamespace:
        x = torch.relu(self.conv(pixel_values))
        x = self.pool(x).flatten(1)
        return SimpleNamespace(logits=self.fc(x))


class _FakeProcessor:
    def __call__(
        self, images: list[Image.Image], return_tensors: str = "pt"
    ) -> dict[str, torch.Tensor]:
        batch = torch.zeros((len(images), 3, 16, 16), dtype=torch.float32)
        return {"pixel_values": batch}


def _create_mini_fairface(root: Path, per_race: int = 2) -> None:
    img_dir = root / "faces" / "val"
    img_dir.mkdir(parents=True, exist_ok=True)
    csv_path = root / "fairface_label_val.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "age", "gender", "race"])
        idx = 1
        for race in RACE_LABELS:
            for j in range(per_race):
                fname = f"{idx}.jpg"
                Image.new("RGB", (16, 16), color=(100, 100, 100)).save(img_dir / fname)
                writer.writerow(
                    [
                        f"val/{fname}",
                        "20-29",
                        "Male" if j % 2 == 0 else "Female",
                        race,
                    ]
                )
                idx += 1


def test_validate_gender_label_map_accepts_and_rejects() -> None:
    assert validate_gender_label_map({0: "Female", 1: "Male"}) == {
        0: "Female",
        1: "Male",
    }
    assert validate_gender_label_map({"0": "man", "1": "woman"}) == {
        0: "Male",
        1: "Female",
    }

    with pytest.raises(ValueError, match="Unrecognized gender label"):
        validate_gender_label_map({0: "LABEL_0", 1: "LABEL_1"})

    with pytest.raises(ValueError, match="must cover both"):
        validate_gender_label_map({0: "Male"})


def test_hf_runner_inference_cache_and_cancel(tmp_path: Path) -> None:
    dataset_root = tmp_path / "fairface"
    cache_dir = tmp_path / "cache"
    _create_mini_fairface(dataset_root, per_race=2)

    tiny_model = _TinyGenderNet()
    fake_proc = _FakeProcessor()

    runner = HuggingFaceGenderRunner(
        "org/synthetic-gender",
        device="cpu",
        batch_size=4,
        cache_dir=cache_dir,
    )

    with patch.object(
        HuggingFaceGenderRunner,
        "_load_model_and_processor",
        return_value=(tiny_model, fake_proc, {0: "Female", 1: "Male"}, "cpu"),
    ):
        res1 = runner.run(dataset_root, sample_size=14, return_model=True)
        assert res1.cache_hit is False
        assert res1.total_records == 14
        assert res1.predictions_csv.is_file()
        assert res1.model is tiny_model

        # Second call hits cache without running model forward
        res2 = runner.run(dataset_root, sample_size=14, return_model=False)
        assert res2.cache_hit is True
        assert res2.predictions_csv == res1.predictions_csv

    # Cancellation check
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(DirectAuditCancelledError):
        runner.run(dataset_root, sample_size=14, force_rerun=True, cancel_event=cancel)


def test_processor_fallback_when_hf_preprocessor_missing() -> None:
    tiny_model = _TinyGenderNet()
    runner = HuggingFaceGenderRunner("crangana/trained-gender", device="cpu")

    class _FailModelLoader:
        @staticmethod
        def from_pretrained(*_args: object, **_kwargs: object) -> _TinyGenderNet:
            return tiny_model

    class _FailProcLoader:
        @staticmethod
        def from_pretrained(*_args: object, **_kwargs: object) -> None:
            raise ValueError("Unrecognized image processor")

    with (
        patch(
            "bias_aperture.inference._import_direct_ml",
            return_value=(torch, Image, _FailProcLoader, _FailModelLoader),
        ),
        patch(
            "transformers.AutoFeatureExtractor.from_pretrained",
            side_effect=ValueError("Unrecognized image processor"),
            create=True,
        ),
    ):
        model, processor, label_map, device = runner._load_model_and_processor(
            load_processor=True
        )

    assert model is tiny_model
    assert device == "cpu"
    assert label_map == {0: "Female", 1: "Male"}
    assert isinstance(processor, _TorchvisionFallbackProcessor)

    imgs = [Image.new("RGB", (64, 48), color=(10, 20, 30)) for _ in range(2)]
    encoded = processor(images=imgs, return_tensors="pt")
    assert set(encoded.keys()) == {"pixel_values"}
    assert tuple(encoded["pixel_values"].shape) == (2, 3, 224, 224)
