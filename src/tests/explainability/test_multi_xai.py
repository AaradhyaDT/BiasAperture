"""Unit tests for the multi-architecture visual explainability suite (#136).

Covers GMAR (ViT), Prompt-Subtracted Contrastive Saliency (SigLIP/CLIP),
Eigen-CAM (Edge/Quantized CNNs), and architecture-aware auto-dispatch.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from bias_aperture.explainability import (
    ContrastiveExplainer,
    EigenCamExplainer,
    GMARExplainer,
    GradCamExplainer,
    detect_architecture_family,
    resolve_visual_explainer,
)
from bias_aperture.schema import SubjectRecord


def _make_sample_records(
    tmp_path: Path, count: int = 3
) -> tuple[list[SubjectRecord], Path]:
    img_dir = tmp_path / "imgs"
    img_dir.mkdir(parents=True, exist_ok=True)
    records = []
    races = ["White", "Black", "Indian"]
    for idx in range(count):
        img_path = img_dir / f"face_{idx}.png"
        Image.new("RGB", (64, 64), color=(140 + idx * 10, 110, 90)).save(img_path)
        records.append(
            SubjectRecord(
                image_id=f"face_{idx}.png",
                race=races[idx % len(races)],
                gender="Female" if idx % 2 == 0 else "Male",
                age="20-29",
                true_label="Female" if idx % 2 == 0 else "Male",
                predicted_label="Female" if idx % 2 == 0 else "Male",
            )
        )
    return records, img_dir


def test_gmar_explainer_on_mock_vit(tmp_path: Path) -> None:
    """Verify GMAR computes head-gradient attention rollout and data URIs on ViT."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class TinyViT(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.patch_proj = nn.Conv2d(
                3, 16, kernel_size=56, stride=56
            )  # -> 4x4=16 tokens
            self.q_proj = nn.Linear(16, 16)
            self.k_proj = nn.Linear(16, 16)
            self.head = nn.Linear(8, 2)

        def forward(
            self, x: torch.Tensor, output_attentions: bool = False
        ) -> SimpleNamespace:
            patches = self.patch_proj(x).flatten(2).transpose(1, 2)  # (B, 16, 16)
            cls_tok = torch.ones((x.shape[0], 1, 16), device=x.device)
            tokens = torch.cat([cls_tok, patches], dim=1)  # (B, 17, 16)
            q = self.q_proj(tokens).view(x.shape[0], 17, 2, 8).transpose(1, 2)
            k = self.k_proj(tokens).view(x.shape[0], 17, 2, 8).transpose(1, 2)
            attn = torch.softmax((q @ k.transpose(-2, -1)) / 2.828, dim=-1)
            pooled = (attn @ q).mean(dim=1)[:, 0, :]  # [CLS]
            logits = self.head(pooled)
            if output_attentions:
                return SimpleNamespace(logits=logits, attentions=(attn,))
            return SimpleNamespace(logits=logits)

    records, img_dir = _make_sample_records(tmp_path, count=2)
    out_dir = tmp_path / "gmar_out"
    explainer = GMARExplainer(
        model=TinyViT(),
        sample_size=2,
        output_dir=out_dir,
        image_dir=img_dir,
        norm="l2",
    )
    results = explainer.run(records)

    assert len(results) == 1
    assert results[0].metric_name == "gmar"
    assert len(explainer.generated_paths) == 2
    assert all(
        p.startswith("data:image/png;base64,") for p in explainer.generated_paths
    )
    assert all(p.is_file() for p in explainer.saved_file_paths)


def test_contrastive_explainer_on_mock_siglip(tmp_path: Path) -> None:
    """Verify ContrastiveExplainer generates heatmaps on SigLIP-like VLMs."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class MockSiglipClassifier(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.vision_model = nn.Module()
            self.vision_model.patch = nn.Conv2d(3, 16, kernel_size=56, stride=56)
            self.vision_model.post_layernorm = nn.LayerNorm(16)
            self.text_model = nn.Linear(16, 16)
            self.classifier = nn.Linear(16, 2)

        def forward(self, x: torch.Tensor) -> SimpleNamespace:
            feats = self.vision_model.patch(x).flatten(2).transpose(1, 2)  # (B, 16, 16)
            normed = self.vision_model.post_layernorm(feats)
            logits = self.classifier(normed.mean(dim=1))
            return SimpleNamespace(logits=logits)

    records, img_dir = _make_sample_records(tmp_path, count=2)
    out_dir = tmp_path / "contrastive_out"
    explainer = ContrastiveExplainer(
        model=MockSiglipClassifier(),
        sample_size=2,
        output_dir=out_dir,
        image_dir=img_dir,
    )
    results = explainer.run(records)

    assert len(results) == 1
    assert results[0].metric_name == "contrastive"
    assert len(explainer.generated_paths) == 2
    assert all(
        p.startswith("data:image/png;base64,") for p in explainer.generated_paths
    )


def test_eigencam_explainer_on_mock_edge_cnn(tmp_path: Path) -> None:
    """Verify gradient-free single-pass Eigen-CAM on lightweight edge CNNs."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class MobileEdgeNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.conv1 = nn.Conv2d(3, 8, kernel_size=3, padding=1)
            self.conv2 = nn.Conv2d(8, 16, kernel_size=3, padding=1)
            self.pool = nn.AdaptiveAvgPool2d((1, 1))
            self.fc = nn.Linear(16, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = torch.relu(self.conv1(x))
            x = torch.relu(self.conv2(x))
            return self.fc(torch.flatten(self.pool(x), 1))

    records, img_dir = _make_sample_records(tmp_path, count=3)
    out_dir = tmp_path / "eigen_out"
    explainer = EigenCamExplainer(
        model=MobileEdgeNet(),
        sample_size=3,
        output_dir=out_dir,
        image_dir=img_dir,
    )
    results = explainer.run(records)

    assert len(results) == 1
    assert results[0].metric_name == "eigencam"
    assert len(explainer.generated_paths) == 3
    assert {m["race"] for m in explainer.generated_metadata} == {
        "White",
        "Black",
        "Indian",
    }


def test_auto_dispatcher_and_csv_only_fallback(tmp_path: Path) -> None:
    """Verify architecture-aware auto-dispatch and graceful CSV-only notice."""
    assert detect_architecture_family(model_name="ResNet-50") == "cnn"
    assert detect_architecture_family(model_name="ViT-B/16 gc-2") == "vit"
    assert detect_architecture_family(model_name="SigLIP") == "multimodal"
    assert detect_architecture_family(model_name="MobileNetV2-INT8") == "edge"

    assert isinstance(
        resolve_visual_explainer("auto", display_model_name="ResNet-50"),
        GradCamExplainer,
    )
    assert isinstance(
        resolve_visual_explainer("auto", display_model_name="ViT-B/16 gc-1"),
        GMARExplainer,
    )
    assert isinstance(
        resolve_visual_explainer("auto", display_model_name="SigLIP"),
        ContrastiveExplainer,
    )
    assert isinstance(
        resolve_visual_explainer("auto", display_model_name="MobileNetV2"),
        EigenCamExplainer,
    )

    torch = pytest.importorskip("torch")
    dummy_cnn = torch.nn.Sequential(
        torch.nn.Conv2d(3, 4, 3),
        torch.nn.AdaptiveAvgPool2d(1),
        torch.nn.Flatten(),
        torch.nn.Linear(4, 2),
    )
    records, _ = _make_sample_records(tmp_path, count=1)
    eigen = EigenCamExplainer(model=dummy_cnn, image_dir=None, output_dir=tmp_path)
    # Remove file so record is CSV-only without path on disk
    records[0] = SubjectRecord(
        image_id="nonexistent_val_999.jpg",
        race="White",
        gender="Male",
        age="20-29",
        true_label="Male",
        predicted_label="Male",
    )
    res = eigen.run(records)
    assert len(res) == 1
    assert "not available" in res[0].details.lower()
