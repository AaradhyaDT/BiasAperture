"""Repository verification must reject failed or unavailable tooling."""

from __future__ import annotations

import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.mark.parametrize("failed_check", ["check", "format"])
def test_verifier_rejects_lint_or_format_failure(failed_check: str) -> None:
    verifier = runpy.run_path(str(Path(__file__).parents[3] / "scripts/verify.py"))

    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        failed = command[1] == failed_check
        return SimpleNamespace(
            returncode=int(failed),
            stdout="fixture verification failure" if failed else "clean",
            stderr="",
        )

    with (
        patch(
            "shutil.which", side_effect=lambda name: "ruff" if name == "ruff" else None
        ),
        patch("subprocess.run", side_effect=run),
    ):
        verifier["check_ruff"]()

    assert len(verifier["errors"]) == 1
    assert "fixture verification failure" in verifier["errors"][0]
    assert len(verifier["passes"]) == 1


def test_verifier_rejects_missing_ruff() -> None:
    verifier = runpy.run_path(str(Path(__file__).parents[3] / "scripts/verify.py"))
    with patch("shutil.which", return_value=None):
        verifier["check_ruff"]()
    assert verifier["errors"]
    assert not verifier["passes"]
