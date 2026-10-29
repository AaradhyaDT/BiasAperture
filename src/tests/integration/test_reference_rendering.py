"""Tampered numerical evidence must not be rendered as a verified report."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.render_reference_report import verified_payload


def test_changed_reference_evidence_is_rejected(tmp_path: Path) -> None:
    evidence = tmp_path / "reference_audit_evidence.json"
    evidence.write_text('{"version": 1}', encoding="utf-8")
    manifest = {
        "outputs": {
            evidence.name: {"sha256": hashlib.sha256(evidence.read_bytes()).hexdigest()}
        }
    }
    (tmp_path / "reference_audit_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    assert verified_payload(evidence) == {"version": 1}
    evidence.write_text('{"version": 1, "changed": true}', encoding="utf-8")
    with pytest.raises(ValueError, match="hash does not match"):
        verified_payload(evidence)
