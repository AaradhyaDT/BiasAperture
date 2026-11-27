"""Unit tests for Grad-CAM visual explainability integration."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from bias_aperture.explainability.gradcam import GradCamExplainer, is_cnn_model
from bias_aperture.explainability.shap import ExplanationResult
from bias_aperture.report import HTMLReportGenerator, ReportContext
from bias_aperture.schema import MetricResult, SubjectRecord


def test_gradcam_explainer_initialization(tmp_path: Path) -> None:
    """Verify default and custom initialization attributes."""
    explainer = GradCamExplainer(sample_size=50, output_dir=tmp_path)
    assert explainer.sample_size == 50
    assert explainer.output_dir == tmp_path
    assert explainer.model is None
    assert explainer.generated_paths == []
    assert explainer.saved_file_paths == []
    assert explainer.generated_metadata == []


def test_gradcam_fallback_when_model_is_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify graceful fallback when no model instance can be resolved."""
    monkeypatch.setattr(GradCamExplainer, "_auto_resolve_model", lambda self: None)
    explainer = GradCamExplainer(model=None, output_dir=tmp_path)
    record = SubjectRecord(
        image_id="non_existent_image_12345.jpg",
        race="White",
        gender="Male",
        age="20-29",
        true_label="Male",
        predicted_label="Male",
    )
    results = explainer.run([record])

    assert len(results) == 1
    assert isinstance(results[0], ExplanationResult)
    # Must report not available rather than drawing fake cartoon images
    d_lower = results[0].details.lower()
    assert "not available" in d_lower or "unavailable" in d_lower
    assert explainer.generated_paths == []
    assert explainer.saved_file_paths == []


def test_gradcam_fallback_for_non_torch_model() -> None:
    """Verify fallback when an arbitrary non-PyTorch object is passed as model."""
    explainer = GradCamExplainer(model="not-a-pytorch-module")
    record = SubjectRecord(
        image_id="dummy_01.jpg",
        race="Black",
        gender="Female",
        age="30-39",
        true_label="Female",
        predicted_label="Female",
    )
    results = explainer.run([record])
    assert len(results) == 1
    d_lower = results[0].details.lower()
    assert "not a pytorch" in d_lower or "not available" in d_lower
    assert explainer.generated_paths == []
    assert explainer.saved_file_paths == []


def test_gradcam_empty_records() -> None:
    """Verify handling when an empty list of records is provided."""
    explainer = GradCamExplainer(model=None)
    results = explainer.run([])
    assert len(results) == 1
    assert "no records supplied" in results[0].details.lower()
    assert explainer.generated_paths == []
    assert explainer.saved_file_paths == []


def test_gradcam_execution_with_cnn(tmp_path: Path) -> None:
    """Verify end-to-end Grad-CAM heatmap generation with PyTorch CNN on image."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class TinyCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.conv = nn.Conv2d(3, 8, kernel_size=3, padding=1)
            self.pool = nn.AdaptiveAvgPool2d((1, 1))
            self.fc = nn.Linear(8, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = torch.relu(self.conv(x))
            x = self.pool(x)
            x = torch.flatten(x, 1)
            return self.fc(x)

    model = TinyCNN()
    model.eval()

    # Create a real image on disk
    img_path = tmp_path / "test_face.png"
    dummy_img = Image.new("RGB", (64, 64), color=(180, 120, 90))
    dummy_img.save(img_path)

    record = SubjectRecord(
        image_id=str(img_path),
        race="Indian",
        gender="Male",
        age="20-29",
        true_label="Male",
        predicted_label="Male",
    )

    out_dir = tmp_path / "gradcam_out"
    explainer = GradCamExplainer(
        model=model,
        sample_size=5,
        output_dir=out_dir,
    )
    results = explainer.run([record])

    assert len(results) == 1
    assert len(explainer.generated_paths) == 1
    assert explainer.generated_paths[0].startswith("data:image/png;base64,")
    assert len(explainer.saved_file_paths) == 1
    assert explainer.saved_file_paths[0].is_file()
    assert explainer.saved_file_paths[0].stat().st_size > 0
    assert len(explainer.generated_metadata) == 1
    assert explainer.generated_metadata[0]["race"] == "Indian"
    assert len(results[0].base64_visualizations) == 1


def test_gradcam_stratified_sampling_and_target_layer_resolution(
    tmp_path: Path,
) -> None:
    """Verify deterministic stratified sampling and target layer auto-resolution."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class DummyBackbone(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.stem = nn.Conv2d(3, 16, kernel_size=3)
            self.head = nn.Conv2d(16, 32, kernel_size=3)
            self.pool = nn.AdaptiveAvgPool2d((1, 1))
            self.classifier = nn.Linear(32, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = self.stem(x)
            x = self.head(x)
            x = self.pool(x)
            return self.classifier(torch.flatten(x, 1))

    model = DummyBackbone()
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    out_dir = tmp_path / "output"
    out_dir.mkdir()

    # Create dummy images so explainer can process them
    for i in range(15):
        Image.new("RGB", (32, 32), color="red").save(img_dir / f"img_{i}.jpg")

    explainer = GradCamExplainer(
        model=model,
        sample_size=4,
        output_dir=out_dir,
        image_dir=img_dir,
    )
    assert explainer._resolve_target_layer() == "head"

    # Create dummy records across 3 demographic cohorts
    records = [
        SubjectRecord(
            image_id=f"img_{race_idx * 5 + i}.jpg",
            race=race,
            gender="Female",
            age="20-29",
            true_label="Female",
            predicted_label="Female",
        )
        for race_idx, race in enumerate(["Black", "White", "Asian"])
        for i in range(5)
    ]
    assert len(records) == 15

    results = explainer.run(records=records, predictions=[])
    assert len(results) == 1
    assert results[0].metric_name == "gradcam"
    assert len(explainer.generated_paths) == 4

    # Verify all 3 cohorts are represented in the round-robin sampled output
    sampled_races = {m["race"] for m in explainer.generated_metadata}
    assert sampled_races == {"Black", "White", "Asian"}


def test_report_gallery_rendered_when_paths_present() -> None:
    """Verify that the HTML template renders Grad-CAM gallery when paths exist."""
    context = ReportContext(
        metrics=[
            MetricResult(
                metric_name="demographic_parity_difference",
                subgroup="ALL",
                metric_value=0.08,
                p_value=0.01,
                ci_lower=0.02,
                ci_upper=0.14,
                subgroup_sample_size=500,
            )
        ],
        visual_explainability_paths=["report/visual_explainability/gradcam_0001.png"],
    )
    generator = HTMLReportGenerator()
    html = generator.generate(context)

    assert "Visual Explainability (Grad‑CAM)" in html
    assert "report/visual_explainability/gradcam_0001.png" in html


def test_report_gallery_hidden_when_paths_empty_and_not_requested() -> None:
    """Verify that HTML template omits Grad-CAM when paths empty and not requested."""
    context = ReportContext(
        metrics=[
            MetricResult(
                metric_name="demographic_parity_difference",
                subgroup="ALL",
                metric_value=0.08,
                p_value=0.01,
                ci_lower=0.02,
                ci_upper=0.14,
                subgroup_sample_size=500,
            )
        ],
        visual_explainability_paths=(),
        explanations=[],
    )
    generator = HTMLReportGenerator()
    html = generator.generate(context)

    assert "Visual Explainability (Grad‑CAM)" not in html


def test_report_renders_unavailable_notice_when_gradcam_images_missing() -> None:
    """Verify that when Grad-CAM images are missing, an explicit notice is rendered."""
    reason = (
        "Grad-CAM results not available because dataset image files could not be "
        "retrieved from disk. Provide dataset images using --gradcam-image-dir."
    )
    context = ReportContext(
        metrics=[
            MetricResult(
                metric_name="demographic_parity_difference",
                subgroup="ALL",
                metric_value=0.08,
                p_value=0.01,
                ci_lower=0.02,
                ci_upper=0.14,
                subgroup_sample_size=500,
            )
        ],
        visual_explainability_paths=(),
        explanations=[
            ExplanationResult(
                subgroup="ALL",
                metric_name="gradcam",
                details=reason,
            )
        ],
    )
    generator = HTMLReportGenerator()
    html = generator.generate(context)

    assert "Visual Explainability (Grad‑CAM)" in html
    assert "Grad-CAM results not available:" in html
    assert "dataset image files could not be retrieved from disk" in html


def test_is_cnn_model_classification() -> None:
    """Verify is_cnn_model correctly identifies CNNs vs Transformers and MLPs."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    # 1. Simple CNN
    class MyCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.conv = nn.Conv2d(3, 16, 3)
            self.fc = nn.Linear(16, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.fc(self.conv(x).mean([-2, -1]))

    is_cnn, _ = is_cnn_model(MyCNN())
    assert is_cnn is True

    # 2. Simple MLP (no Conv2d)
    class MyMLP(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.fc = nn.Linear(10, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.fc(x)

    is_cnn, reason = is_cnn_model(MyMLP())
    assert is_cnn is False
    assert "does not contain any 2d convolutional layers" in reason.lower()

    # 3. Vision Transformer mock (model_type = "vit")
    class MockConfig:
        model_type = "vit"

    class MockViT(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.config = MockConfig()
            self.proj = nn.Conv2d(3, 768, 16, 16)
            self.fc = nn.Linear(768, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.fc(x.mean())

    is_cnn, reason = is_cnn_model(MockViT())
    assert is_cnn is False
    assert "vision transformer" in reason.lower()

    # 4. Non-torch object
    is_cnn, reason = is_cnn_model("not-a-module")
    assert is_cnn is False
    assert "not a pytorch nn.module" in reason.lower()


def test_gradcam_fallback_for_non_cnn_model() -> None:
    """Verify that GradCamExplainer rejects non-CNN models with explicit reason."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class TabularMLP(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.fc1 = nn.Linear(10, 20)
            self.fc2 = nn.Linear(20, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.fc2(self.fc1(x))

    model = TabularMLP()
    explainer = GradCamExplainer(model=model)
    record = SubjectRecord(
        image_id="dummy_01.jpg",
        race="White",
        gender="Male",
        age="20-29",
        true_label="Male",
        predicted_label="Male",
    )
    results = explainer.run([record])
    assert len(results) == 1
    d_lower = results[0].details.lower()
    assert "not a convolutional neural network (cnn)" in d_lower
    assert explainer.generated_paths == []
    assert explainer.saved_file_paths == []


def test_gradcam_csv_audit_without_image_dir() -> None:
    """Verify CSV audits without --gradcam-image-dir explain why Grad-CAM is absent."""
    explainer = GradCamExplainer(model=None, image_dir=None)
    record = SubjectRecord(
        image_id="fairface_val_0001.jpg",
        race="Asian",
        gender="Female",
        age="20-29",
        true_label="Female",
        predicted_label="Female",
    )
    results = explainer.run([record])
    assert len(results) == 1
    d_lower = results[0].details.lower()
    assert "not available for this csv predictions audit" in d_lower
    assert "--gradcam-image-dir" in d_lower
    assert explainer.generated_paths == []


def test_gradcam_with_invalid_image_dir(tmp_path: Path) -> None:
    """Verify audits with a directory where files are missing name that directory."""
    empty_dir = tmp_path / "empty_dataset"
    empty_dir.mkdir()
    explainer = GradCamExplainer(model=None, image_dir=empty_dir)
    record = SubjectRecord(
        image_id="missing_file.jpg",
        race="Latino",
        gender="Male",
        age="30-39",
        true_label="Male",
        predicted_label="Male",
    )
    results = explainer.run([record])
    assert len(results) == 1
    d_lower = results[0].details.lower()
    assert "could not be retrieved from the specified directory" in d_lower
    assert explainer.generated_paths == []


def test_gradcam_validate_fidelity_rejects_non_cnn() -> None:
    """Verify validate_fidelity raises ValueError when invoked on a non-CNN model."""
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class NonCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.linear = nn.Linear(10, 2)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.linear(x)

    explainer = GradCamExplainer(model=NonCNN())
    dummy_tensor = torch.randn(1, 3, 224, 224)
    with pytest.raises(ValueError, match="non-CNN model"):
        explainer.validate_fidelity(dummy_tensor)
