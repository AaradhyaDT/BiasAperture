"""Release version integrity tests (issue #103).

The v1.0.0 stamp lives in two places by necessity — ``pyproject.toml`` for
packaging and ``bias_aperture.__version__`` for runtime rendering. These tests
fail the build if the two drift, or if a dossier footer hardcodes a literal
version again.
"""

from __future__ import annotations

import re
from pathlib import Path

import tomllib

import bias_aperture

REPO_ROOT = Path(__file__).resolve().parents[2]

REPORT_TEMPLATE = REPO_ROOT / "src/bias_aperture/report/templates/report.html.j2"


def test_pyproject_and_package_version_agree() -> None:
    """Packaging metadata and runtime version must never diverge."""
    pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    pyproject = tomllib.loads(pyproject_text)

    assert pyproject["project"]["version"] == bias_aperture.__version__


def test_release_version_is_semver() -> None:
    """The release version must be a plain MAJOR.MINOR.PATCH triple."""
    assert re.fullmatch(r"\d+\.\d+\.\d+", bias_aperture.__version__)


def test_report_template_renders_runtime_version() -> None:
    """Dossier footers must interpolate the runtime version, not hardcode it."""
    template = REPORT_TEMPLATE.read_text(encoding="utf-8")

    assert "BiasAperture v{{ app_version }}" in template
    assert not re.search(r"BiasAperture v\d+\.\d+\.\d+", template), (
        "report.html.j2 hardcodes a release version; use {{ app_version }}"
    )
