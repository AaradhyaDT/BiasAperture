"""Unit tests for Grad-CAM fidelity validation and Adebayo sanity checks."""

from __future__ import annotations

import pytest
from PIL import Image

from bias_aperture.explainability.gradcam import GradCamExplainer
from bias_aperture.explainability.validation import (
    GradCamFidelityReport,
    validate_gradcam_fidelity,
)


def _build_deep_toy_cnn():
    import torch
    import torch.nn as nn

    class DeepToyCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            torch.manual_seed(42)
            self.conv1 = nn.Conv2d(3, 16, kernel_size=3, padding=1)
            self.conv2 = nn.Conv2d(16, 32, kernel_size=3, padding=1)
            self.conv3 = nn.Conv2d(32, 64, kernel_size=3, padding=1)
            self.pool = nn.AdaptiveAvgPool2d((1, 1))
            self.fc = nn.Linear(64, 2)
            # Give fc distinct weights
            nn.init.constant_(self.fc.weight[0], 2.0)
            nn.init.constant_(self.fc.weight[1], -2.0)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = torch.relu(self.conv1(x))
            x = torch.relu(self.conv2(x))
            x = torch.relu(self.conv3(x))
            x = self.pool(x)
            x = torch.flatten(x, 1)
            return self.fc(x)

    model = DeepToyCNN()
    model.eval()
    return model


def test_gradcam_validation_with_synthetic_model() -> None:
    """Verify validation passes on a multi-layer CNN with spatial image inputs."""
    torch = pytest.importorskip("torch")
    model = _build_deep_toy_cnn()

    # Input tensor with spatial noise variation
    torch.manual_seed(123)
    img_tensor = torch.randn(1, 3, 224, 224)

    report = validate_gradcam_fidelity(
        model=model,
        input_tensor=img_tensor,
    )

    assert isinstance(report, GradCamFidelityReport)
    assert report.non_trivial_passed
    assert report.heatmap_std > 1e-3
    assert report.weight_sensitivity_passed
    assert report.is_valid


def test_gradcam_explainer_validate_fidelity_method(tmp_path) -> None:
    """Verify GradCamExplainer.validate_fidelity helper."""
    pytest.importorskip("torch")
    model = _build_deep_toy_cnn()

    img_file = tmp_path / "sample.png"
    img = Image.new("RGB", (64, 64), color=(100, 150, 200))
    img.save(img_file)

    explainer = GradCamExplainer(model=model, output_dir=tmp_path)
    report = explainer.validate_fidelity(img_file)

    assert isinstance(report, GradCamFidelityReport)
    assert report.non_trivial_passed
    assert "Grad-CAM fidelity validation" in report.details
