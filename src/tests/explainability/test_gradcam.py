"""Unit tests for Grad-CAM visual explainability integration."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from bias_aperture.explainability.gradcam import GradCamExplainer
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
