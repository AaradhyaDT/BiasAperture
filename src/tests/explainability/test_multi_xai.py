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
    OcclusionExplainer,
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


def test_gmar_rollout_order_and_outlier_clipping(tmp_path: Path) -> None:
    """Verify GMAR backward rollout and outlier clipping (#143)."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    # - Layer 2: CLS->token2 (backward: A2@A1 routes CLS->2->1),
    #            outlier sink on token16 (register-like).
    # Forward order (rollout@A) would miss token1; backward order
    # (A@rollout) correctly routes CLS attention through token2->1.
    class TwoLayerRolloutViT(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(
            self, x: torch.Tensor, output_attentions: bool = False
        ) -> SimpleNamespace:
            del x
            n_tok = 17
            a1 = torch.full((1, 1, n_tok, n_tok), 0.01)
            a1[0, 0, 2, 1] = 0.85  # token 2 -> patch 1
            a1[0, 0, 0, 5] = 0.85  # CLS -> patch 5
            a1 = a1 / a1.sum(dim=-1, keepdim=True)

            a2 = torch.full((1, 1, n_tok, n_tok), 0.01)
            a2[0, 0, 0, 2] = 0.80  # CLS -> token 2 (routes to patch 1 under A2 @ A1)
            a2[0, 0, 0, 16] = 0.90  # outlier register-like sink on corner patch 16
            a2 = a2 / a2.sum(dim=-1, keepdim=True)

            a1_g = a1 * self.scale
            a2_g = a2 * self.scale
            logits = torch.stack([a1_g.sum(), a2_g.sum()], dim=0).unsqueeze(0)
            if output_attentions:
                return SimpleNamespace(logits=logits, attentions=(a1_g, a2_g))
            return SimpleNamespace(logits=logits)

    explainer = GMARExplainer(
        model=TwoLayerRolloutViT(),
        sample_size=1,
        output_dir=tmp_path / "gmar_out",
        alpha=0.5,
    )
    cam = explainer._compute_saliency_map(torch.zeros((1, 3, 224, 224)), target_class=1)

    assert cam.shape == (224, 224)
    assert float(cam.min()) >= 0.0
    assert float(cam.max()) <= 1.0 + 1e-6
    # Under backward rollout (A2@A1), patch 1 (top-left quadrant) must be
    # strongly active (> 0.35), not crushed by the patch 16 outlier.
    top_left_patch = float(cam[:56, :56].mean())
    assert top_left_patch > 0.35, (
        f"Expected top-left patch mean > 0.35 with backward rollout "
        f"+ p95 clip, got {top_left_patch:.4f}"
    )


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
        OcclusionExplainer,
    )
    assert isinstance(
        resolve_visual_explainer("gmar", display_model_name="ViT-B/16 gc-1"),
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


def test_occlusion_explainer_causal_localization(tmp_path: Path) -> None:
    """Verify OcclusionExplainer localizes the causal region without gradients."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class CenterSignalModel(nn.Module):
        def forward(self, x: torch.Tensor) -> SimpleNamespace:
            # Class 1 logit depends solely on mean signal in the center 64x64 region.
            center = x[:, :, 80:144, 80:144].mean(dim=(1, 2, 3)) * 10.0
            logits = torch.stack([-center, center], dim=-1)
            return SimpleNamespace(logits=logits)

    records, img_dir = _make_sample_records(tmp_path, count=2)
    out_dir = tmp_path / "occ_out"
    explainer = OcclusionExplainer(
        model=CenterSignalModel(),
        sample_size=2,
        output_dir=out_dir,
        image_dir=img_dir,
        patch_size=32,
        stride=32,
    )
    results = explainer.run(records)

    assert len(results) == 1
    assert results[0].metric_name == "occlusion"
    assert len(explainer.generated_paths) == 2
    assert all(
        p.startswith("data:image/png;base64,") for p in explainer.generated_paths
    )
    assert all(p.is_file() for p in explainer.saved_file_paths)

    cam = explainer._compute_saliency_map(torch.ones((1, 3, 224, 224)), target_class=1)
    assert cam.shape == (224, 224)
    center_mean = float(cam[80:144, 80:144].mean())
    corner_mean = float(cam[:32, :32].mean())
    assert center_mean > 0.5
    assert corner_mean < 0.1


def test_infer_target_class_respects_inverted_id2label() -> None:
    """Verify BaseVisualExplainer target index respects model.config.id2label."""
    from bias_aperture.explainability.base import infer_target_class

    record = SubjectRecord(
        image_id="val/1.jpg",
        race="White",
        gender="Female",
        age="20-29",
        true_label="Female",
        predicted_label="Female",
    )
    inverted_model = SimpleNamespace(
        config=SimpleNamespace(id2label={0: "Male", 1: "Female"})
    )
    assert infer_target_class(record, model=inverted_model) == 1
    assert infer_target_class(record, model=None) == 0


def test_report_template_renders_method_aware_visual_xai_heading() -> None:
    """Verify HTML report renders method-specific heading and sample caption."""
    from bias_aperture.report.generator import HTMLReportGenerator, ReportContext
    from bias_aperture.schema import MetricResult

    ctx = ReportContext(
        metrics=[
            MetricResult(
                metric_name="demographic_parity_difference",
                subgroup="ALL",
                metric_value=0.05,
                p_value=0.01,
                ci_lower=0.01,
                ci_upper=0.09,
                subgroup_sample_size=100,
            )
        ],
        visual_explainability_paths=("data:image/png;base64,AAAA",),
        visual_explainability_metadata=(
            {
                "method": "occlusion",
                "sample_index": 1,
                "race": "Black",
                "age": "20-29",
                "predicted_label": "Female",
                "true_label": "Female",
            },
        ),
    )
    html = HTMLReportGenerator().generate(ctx)
    assert "Visual Explainability (14x14 Patch Occlusion Sensitivity)" in html
    assert "Sample 1" in html
    assert "Black" in html


@pytest.mark.parametrize(
    ("label", "expected_default", "expected_inverted"),
    [
        ("0", 0, 1),
        (0, 0, 1),
        ("1", 1, 0),
        (1, 1, 0),
        ("Female", 0, 1),
        ("female", 0, 1),
        ("Male", 1, 0),
        ("male", 1, 0),
    ],
)
def test_infer_target_class_numeric_and_string_polarity(
    label: str | int, expected_default: int, expected_inverted: int
) -> None:
    """Verify numeric '0'/'1' labels map identically to 'Female'/'Male'."""
    from bias_aperture.explainability.base import infer_target_class

    record = SimpleNamespace(predicted_label=label, true_label=label)
    inverted_model = SimpleNamespace(
        config=SimpleNamespace(id2label={0: "Male", 1: "Female"})
    )
    assert infer_target_class(record, model=None) == expected_default
    assert infer_target_class(record, model=inverted_model) == expected_inverted


def test_base_visual_explainer_moves_input_to_model_device(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify BaseVisualExplainer.run() moves input_tensor to model device."""
    torch = pytest.importorskip("torch")
    from bias_aperture.explainability.base import BaseVisualExplainer

    seen_devices: list[str] = []
    fake_device = torch.device("meta")

    class _DeviceSpyExplainer(BaseVisualExplainer):
        method_name = "spy"

        def _validate_architecture(self) -> tuple[bool, str]:
            return True, "ok"

        def _compute_saliency_map(self, input_tensor, target_class):
            del target_class
            seen_devices.append(str(input_tensor.device))
            return torch.zeros((224, 224), dtype=torch.float32)

    class _DummyModel(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.p = torch.nn.Parameter(torch.empty(1, device=fake_device))

    records, img_dir = _make_sample_records(tmp_path, count=1)
    explainer = _DeviceSpyExplainer(
        model=_DummyModel(),
        sample_size=1,
        output_dir=tmp_path / "spy_out",
        image_dir=img_dir,
    )
    res = explainer.run(records)
    assert len(res) == 1
    assert seen_devices == ["meta"]


def test_gradcam_overlay_resizes_non_224_images() -> None:
    """Verify _overlay_heatmap resizes 224x224 CAM to match non-square PIL images."""
    torch = pytest.importorskip("torch")
    explainer = GradCamExplainer()
    for size in ((128, 256), (300, 300)):
        pil_img = Image.new("RGB", size, color=(80, 90, 100))
        cam = torch.linspace(0.0, 1.0, 224 * 224).reshape(224, 224)
        blended = explainer._overlay_heatmap(pil_img, cam)
        assert blended.size == size


def test_gmar_gracefully_refuses_swin_and_windowed_attention(tmp_path: Path) -> None:
    """Verify GMAR refuses Swin / hierarchical windowed attention without crashing."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class MockSwinClassifier(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.conv = nn.Conv2d(3, 4, 3)

        def forward(self, x: torch.Tensor) -> SimpleNamespace:
            return SimpleNamespace(logits=torch.zeros((x.shape[0], 2)))

    records, img_dir = _make_sample_records(tmp_path, count=1)
    swin_explainer = GMARExplainer(
        model=MockSwinClassifier(),
        sample_size=1,
        output_dir=tmp_path / "swin_out",
        image_dir=img_dir,
    )
    res = swin_explainer.run(records)
    assert len(res) == 1
    assert "unsupported" in res[0].details.lower()

    class WindowedAttentionViT(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, x: torch.Tensor, output_attentions: bool = False):
            del x, output_attentions
            logits = torch.stack([self.scale, -self.scale]).unsqueeze(0)
            a1 = torch.ones((16, 2, 49, 49))
            a2 = torch.ones((4, 2, 49, 49))
            return SimpleNamespace(logits=logits, attentions=(a1, a2))

    win_explainer = GMARExplainer(
        model=WindowedAttentionViT(),
        sample_size=1,
        output_dir=tmp_path / "win_out",
        image_dir=img_dir,
    )
    res2 = win_explainer.run(records)
    assert len(res2) == 1
    assert not win_explainer.generated_paths
    assert "unsupported" in res2[0].details.lower()


def test_attention_equipped_cnn_not_misclassified_as_vit() -> None:
    """Verify CNNs with SE/CBAM attention submodules stay classified as cnn/edge."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class ChannelAttention(nn.Module):
        def __init__(self, ch: int) -> None:
            super().__init__()
            self.fc = nn.Linear(ch, ch)

    class ResNetWithCBAM(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.conv1 = nn.Conv2d(3, 8, 3, padding=1)
            self.conv2 = nn.Conv2d(8, 8, 3, padding=1)
            self.channel_attention = ChannelAttention(8)
            self.spatial_attention = nn.Conv2d(2, 1, 7, padding=3)
            self.fc = nn.Linear(8, 2)

    assert detect_architecture_family(model=ResNetWithCBAM()) == "cnn"
