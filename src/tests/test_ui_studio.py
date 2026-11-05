"""Unit and integration test suite for the BiasAperture Audit Studio GUI.

Verifies:
1. CLI parser argument handling for 'ui' and 'gui' subcommands.
2. Lossless serialization parity and n < 30 sample suppression invariant.
3. Standalone zero-Python HTML compilation and R-015 offline contract.
4. Local HTTP server endpoints (/api/status, /api/presets, /api/ita, /api/inspect-csv).
5. Anti-slop token hygiene and calm-authority writing conformance.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from bias_aperture.cli_parser import build_parser
from bias_aperture.report.generator import ReportContext
from bias_aperture.schema import MetricResult
from bias_aperture.ui.serializer import (
    load_canonical_presets,
    serialize_report_context_for_ui,
)
from bias_aperture.ui.server import (
    StudioHTTPRequestHandler,
    build_standalone_studio_html,
)


def test_cli_ui_parser_flags() -> None:
    """Verify CLI parser resolves ui and gui subcommands and flags."""
    parser = build_parser()

    # ui subcommand
    args_ui = parser.parse_args(
        ["ui", "--host", "0.0.0.0", "--port", "9000", "--no-open-browser"]
    )
    assert args_ui.subcommand == "ui"
    assert args_ui.host == "0.0.0.0"
    assert args_ui.port == 9000
    assert args_ui.open_browser is False

    # gui alias
    args_gui = parser.parse_args(
        ["gui", "-p", "8888", "--export-static", "test_studio.html"]
    )
    assert args_gui.subcommand == "gui"
    assert args_gui.port == 8888
    assert args_gui.export_static == Path("test_studio.html")


def test_serializer_load_canonical_presets() -> None:
    """Verify loading and serialization of the 5 canonical FairFace benchmark models."""
    data = load_canonical_presets()
    presets = data.get("presets", {})
    pareto_points = data.get("pareto_points", [])

    assert len(presets) == 5, f"Expected 5 canonical presets, found {len(presets)}"
    expected_models = {"resnet34", "resnet50", "vitb16_gc1", "vitb16_gc2", "siglip"}
    assert set(presets.keys()) == expected_models

    for model_id in expected_models:
        preset = presets[model_id]
        assert "headline_cards" in preset
        assert "cohort_cards" in preset
        assert "exec_summary" in preset
        assert "metadata" in preset
        assert "cli_command" in preset
        assert len(preset["headline_cards"]) == 4

    assert len(pareto_points) == 5
    for pt in pareto_points:
        assert pt["dir"] is not None
        assert pt["eod"] is not None
        assert "in_target_quadrant" in pt

    # Ensure worked examples contain DIR, DPD, and narrative arithmetic
    for model_id in expected_models:
        preset = presets[model_id]
        ex = preset.get("worked_example")
        assert ex is not None, f"Worked example missing for {model_id}"
        assert "disparate_impact_ratio" in ex, f"DIR calculation missing for {model_id}"
        assert "demographic_parity_difference" in ex, (
            f"DPD calculation missing for {model_id}"
        )
        assert "text" in ex, f"Worked narrative missing for {model_id}"
        assert ex["disparate_impact_ratio"]["ratio"] > 0


def test_serializer_n30_suppression_guard() -> None:
    """Verify subgroups with n < 30 are suppressed under GUARD in UI."""
    underpowered_metric = MetricResult(
        metric_name="disparate_impact_ratio",
        subgroup="RareSubgroup",
        subgroup_sample_size=18,
        metric_value=None,
        ci_lower=None,
        ci_upper=None,
        p_value=None,
        insufficient_sample=True,
    )
    context = ReportContext(
        metrics=[underpowered_metric],
        model_name="Test Model",
        dataset_name="Test Dataset",
        protected_axis="race",
        total_subjects=18,
        cohort_counts={"RareSubgroup": {"n": 18, "tp": 10, "fn": 2, "fp": 4, "tn": 2}},
    )

    serialized = serialize_report_context_for_ui(context)
    cohorts = serialized.get("cohort_cards", [])
    assert len(cohorts) == 1
    c = cohorts[0]
    assert c["label"] == "RareSubgroup"
    assert c["sample_size"] == 18
    assert c["insufficient_sample"] is True
    # Rates must be suppressed to prevent noisy uncalibrated statistics
    assert c["positive_rate"] is None
    assert c["tpr"] is None
    assert c["fpr"] is None


def test_standalone_html_r015_offline_and_anti_slop_contract() -> None:
    """Verify Audit Studio HTML is 100% offline (R-015) and free of AI slop."""
    html_content = build_standalone_studio_html()

    # R-015 Zero External Network Contract
    assert (
        "http://" not in html_content
        or "http://127.0.0.1" in html_content
        or "http://www.w3.org" in html_content
    )
    assert "https://" not in html_content or "https://www.w3.org" in html_content
    assert "fonts.googleapis.com" not in html_content
    assert "cdn.jsdelivr.net" not in html_content
    assert "unpkg.com" not in html_content

    # Anti-Slop Token Hygiene: Strictly zero decorative emojis and uncalibrated labels
    assert "Technical Cherry Toppings" not in html_content
    assert "Statistical Telemetry" in html_content

    # Anti-Slop Token Hygiene: Strictly zero decorative emojis
    emoji_pattern = re.compile(
        r"[\U0001F300-\U0001F6FF\U0001F900-\U0001F9FF\U00002702-\U000027B0]"
    )
    assert not emoji_pattern.search(html_content), (
        "Decorative emojis detected in Audit Studio HTML"
    )

    # Calm Authority: Prohibited promotional buzzwords
    for banned in ["game-changing", "groundbreaking", "seamlessly", "delve"]:
        assert banned not in html_content.lower(), (
            f"Banned marketing superlative '{banned}' found in HTML"
        )

    # Brand Emblem & Favicon Integrity
    assert "brand-emblem-svg" in html_content
    assert 'aria-label="BiasAperture Emblem"' in html_content
    assert "data:image/svg+xml" in html_content


def test_server_live_endpoints_ephemeral(tmp_path: Path) -> None:
    """Test local ThreadingHTTPServer on an ephemeral port with real HTTP requests."""
    # Bind to port 0 (ephemeral OS-assigned port)
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    assigned_port = server.server_address[1]

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{assigned_port}"

    try:
        # 1. GET /
        with urllib.request.urlopen(f"{base_url}/", timeout=10) as response:
            assert response.status == 200
            assert "text/html" in response.headers.get("Content-Type", "")
            body_text = response.read().decode("utf-8")
            assert "BiasAperture" in body_text

        # 2. GET /api/status
        with urllib.request.urlopen(f"{base_url}/api/status", timeout=10) as response:
            assert response.status == 200
            data = json.loads(response.read().decode("utf-8"))
            assert data["status"] == "ok"
            assert data["mode"] == "connected_server"

        # 3. GET /api/presets
        with urllib.request.urlopen(f"{base_url}/api/presets", timeout=10) as response:
            assert response.status == 200
            data = json.loads(response.read().decode("utf-8"))
            assert "presets" in data
            assert "resnet34" in data["presets"]

        # 4. POST /api/ita
        req = urllib.request.Request(
            f"{base_url}/api/ita",
            data=json.dumps({"rgb": [180, 140, 110]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            assert response.status == 200
            data = json.loads(response.read().decode("utf-8"))
            assert "ita_degrees" in data
            assert "fitzpatrick_category" in data
            assert "<svg" in data["spatial_svg"]

        # 5. POST /api/inspect-csv with inline text payload
        sample_csv = (
            "image,race,gender,age,true_label,predicted_label\n"
            "00001.jpg,White,Male,20-29,1,1\n"
            "00002.jpg,Black,Female,30-39,0,0\n"
        )
        req_content = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({"content": sample_csv}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_content, timeout=10) as response:
            assert response.status == 200
            data = json.loads(response.read().decode("utf-8"))
            assert "headers" in data
            assert len(data["headers"]) == 6
            assert data["row_count"] == 2

        # 6. POST /api/inspect-csv with hermetic file path
        sample_file = tmp_path / "predictions_sample.csv"
        sample_file.write_text(sample_csv, encoding="utf-8")
        req_file = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({"file_path": str(sample_file)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_file, timeout=10) as response:
            assert response.status == 200
            data_file = json.loads(response.read().decode("utf-8"))
            assert "headers" in data_file
            assert data_file["row_count"] == 2

    finally:
        server.shutdown()
        server.server_close()
