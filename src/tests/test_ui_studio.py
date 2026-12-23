"""Unit and integration test suite for the BiasAperture Audit Studio GUI.

Verifies:
1. CLI parser argument handling for 'ui', 'gui', and 'studio' subcommands.
2. Lossless serialization parity and n < 30 sample suppression invariant.
3. Standalone zero-Python HTML compilation and R-015 offline contract.
4. Local HTTP server endpoints (/api/status, /api/presets, /api/ita, /api/inspect-csv).
5. Anti-slop token hygiene and calm-authority writing conformance.
6. Dropzone inspection wiring and bundled-export labelling (issue #117).
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Prevent local ephemeral test servers from being routed through external proxies
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

import pytest

from bias_aperture.cli import main as cli_main
from bias_aperture.cli_parser import build_parser
from bias_aperture.explainability import ExplanationResult
from bias_aperture.report.generator import ReportContext
from bias_aperture.schema import MetricResult
from bias_aperture.ui import (
    build_standalone_cockpit_html,
    build_standalone_studio_html,
)
from bias_aperture.ui.serializer import (
    load_canonical_presets,
    serialize_report_context_for_ui,
)
from bias_aperture.ui.server import (
    CANONICAL_SAMPLE_CSVS,
    STUDIO_TEMPLATE_NAME,
    TEMPLATES_DIR,
    StudioHTTPRequestHandler,
    _sanitize_export_filename_stem,
    load_sample_csv_catalog,
)


class _InlineScriptExtractor(HTMLParser):
    """Extract non-JSON inline <script> blocks using stdlib HTML parsing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._in_executable_script = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if "src" in attr_map:
            return
        if "application/json" in attr_map.get("type", "").lower():
            return
        self._in_executable_script = True
        self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_executable_script:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_executable_script:
            body = "".join(self._chunks)
            if body.strip():
                self.scripts.append(body)
            self._in_executable_script = False
            self._chunks = []


def _extract_inline_executable_scripts(html: str) -> list[str]:
    """Return executable inline script bodies from HTML without regex tag matching."""
    extractor = _InlineScriptExtractor()
    extractor.feed(html)
    extractor.close()
    return extractor.scripts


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

    # studio subcommand
    args_studio = parser.parse_args(
        ["studio", "--host", "127.0.0.1", "-p", "7777", "--no-open-browser"]
    )
    assert args_studio.subcommand == "studio"
    assert args_studio.host == "127.0.0.1"
    assert args_studio.port == 7777
    assert args_studio.open_browser is False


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


def test_serializer_visual_explainability_contract() -> None:
    """Verify visual_explainability serialization and diagnostic reason."""
    # 1. With visual explainability paths present
    context_with_visuals = ReportContext(
        metrics=[],
        model_name="ResNet-34",
        dataset_name="FairFace",
        protected_axis="race",
        total_subjects=100,
        cohort_counts={},
        visual_explainability_paths=[
            "data:image/png;base64,sample1",
            "data:image/png;base64,sample2",
        ],
    )
    serialized_with_visuals = serialize_report_context_for_ui(
        context_with_visuals,
        cli_args={
            "explainability": "gradcam",
            "gradcam_image_dir": "data/detected_faces/val",
            "gradcam_sample_size": 4,
        },
    )
    vex = serialized_with_visuals["visual_explainability"]
    assert vex["has_visuals"] is True
    assert len(vex["paths"]) == 2
    assert vex["unavailable_reason"] is None
    assert "--explainability gradcam" in serialized_with_visuals["cli_command"]
    assert (
        "--gradcam-image-dir data/detected_faces/val"
        in serialized_with_visuals["cli_command"]
    )
    assert "--gradcam-sample-size 4" in serialized_with_visuals["cli_command"]

    # 2. With unavailable reason from ExplanationResult
    gradcam_unavailable = ExplanationResult(
        subgroup="Overall",
        metric_name="gradcam",
        details=(
            "Grad-CAM visualization requires --gradcam-image-dir "
            "pointing to image files."
        ),
    )
    context_unavailable = ReportContext(
        metrics=[],
        model_name="Custom CSV",
        dataset_name="FairFace",
        protected_axis="race",
        total_subjects=100,
        cohort_counts={},
        explanations=[gradcam_unavailable],
    )
    serialized_unavailable = serialize_report_context_for_ui(context_unavailable)
    vex_un = serialized_unavailable["visual_explainability"]
    assert vex_un["has_visuals"] is False
    assert vex_un["paths"] == []
    assert "Grad-CAM visualization requires" in vex_un["unavailable_reason"]

    # 2b. Non-GradCAM visual XAI unavailable notice & CLI command (e.g. gmar)
    gmar_unavailable = ExplanationResult(
        subgroup="ALL",
        metric_name="gmar",
        details="gmar visual explainability is not available.",
    )
    serialized_gmar = serialize_report_context_for_ui(
        ReportContext(
            metrics=[],
            model_name="ViT-B/16",
            dataset_name="FairFace",
            protected_axis="race",
            total_subjects=100,
            cohort_counts={},
            explanations=[gmar_unavailable],
        ),
        cli_args={"explainability": "gmar"},
    )
    assert (
        serialized_gmar["visual_explainability"]["unavailable_reason"]
        == "gmar visual explainability is not available."
    )
    assert "--explainability gmar" in serialized_gmar["cli_command"]

    # 3. Default when not enabled
    context_empty = ReportContext(
        metrics=[],
        model_name="Test",
        dataset_name="FairFace",
        protected_axis="race",
        total_subjects=100,
        cohort_counts={},
    )
    serialized_empty = serialize_report_context_for_ui(context_empty)
    vex_empty = serialized_empty["visual_explainability"]
    assert vex_empty["has_visuals"] is False
    assert vex_empty["paths"] == []
    assert vex_empty["unavailable_reason"] is None


def test_standalone_html_r015_offline_and_anti_slop_contract() -> None:
    """Verify Audit Studio HTML is 100% offline (R-015) and free of AI slop."""
    html_content = build_standalone_studio_html()

    # R-015 Zero External Network Contract
    allowed_http_hosts = {"127.0.0.1", "www.w3.org"}
    allowed_https_hosts = {
        "www.w3.org",
        "github.com",
        "schema.org",
        "aaradhyadt.github.io",
    }
    for raw_url in re.findall(r"""https?://[^\s"'<>`\\)]+""", html_content):
        parsed = urllib.parse.urlparse(raw_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "http":
            assert host in allowed_http_hosts, f"Unexpected HTTP URL: {raw_url}"
        else:
            assert host in allowed_https_hosts, f"Unexpected HTTPS URL: {raw_url}"
    assert not re.findall(
        r'<script[^>]+src=["\'](http[s]?://[^"\']+)["\']', html_content, re.I
    )
    assert not re.findall(
        r'<link[^>]+href=["\'](http[s]?://[^"\']+)["\']', html_content, re.I
    )
    assert not re.findall(
        r'<img[^>]+src=["\'](http[s]?://[^"\']+)["\']', html_content, re.I
    )
    assert not re.findall(
        r'@import\s+url\(["\']?(http[s]?://[^"\'\)]+)["\']?\)', html_content, re.I
    )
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

        # 4. POST /api/ita is removed (404)
        req = urllib.request.Request(
            f"{base_url}/api/ita",
            data=json.dumps({"rgb": [180, 140, 110]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_ita:
            urllib.request.urlopen(req, timeout=10)
        assert exc_ita.value.code == 404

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
            assert data["detected_axes"] == {
                "race": "race",
                "gender": "gender",
                "age": "age",
                "true_label": "true_label",
                "predicted_label": "predicted_label",
            }

        # 5b. image_id must never be misclassified as the age column (#130)
        image_id_csv = (
            "image_id,race,gender,age,true_label,predicted_label\n"
            "val/1.jpg,East Asian,Male,3-9,Male,Male\n"
        )
        req_image_id = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({"content": image_id_csv}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_image_id, timeout=10) as response:
            assert response.status == 200
            id_data = json.loads(response.read().decode("utf-8"))
            assert id_data["detected_axes"]["age"] == "age"

        # 6. POST /api/inspect-csv with hermetic file path
        sample_file = tmp_path / "predictions_sample.csv"
        sample_file.write_text(sample_csv, encoding="utf-8")
        req_file = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({"file_path": str(sample_file)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_file, timeout=10)
        assert exc_info.value.code == 400

        # Quoted commas and embedded newlines represent one CSV record.
        quoted = '"image,name",true_label\n"one\ntwo",1\n'
        req_quoted = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({"content": quoted}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_quoted, timeout=10) as response:
            inspected = json.load(response)
            assert inspected["headers"] == ["image,name", "true_label"]
            assert inspected["row_count"] == 1
            assert inspected["detected_axes"]["race"] is None

        for headers, expected in [
            ({"Content-Type": "text/plain"}, 415),
            (
                {"Content-Type": "application/json", "Origin": "https://evil.example"},
                403,
            ),
        ]:
            request = urllib.request.Request(
                f"{base_url}/api/inspect-csv", data=b"{}", headers=headers
            )
            with pytest.raises(urllib.error.HTTPError) as rejected:
                urllib.request.urlopen(request, timeout=10)
            assert rejected.value.code == expected

    finally:
        server.shutdown()
        server.server_close()


def test_serializer_contract_parity_with_ui() -> None:
    """Verify serialized payloads adhere strictly to UI hydration contracts (#112).

    Guarantees:
    1. executive_summary contains worst_status, worst_group_label,
       worst_metric_label/value, insufficient_count, and max_deviation.
    2. reader_findings contains global_breach_count and global_complete_count.
    3. pareto_points status reflects authentic narrative verdict_badge.
    4. SigLIP benchmark exhibits FAIL verdict and 4/4 global breaches.
    """
    data = load_canonical_presets()
    presets = data["presets"]
    pareto_points = data["pareto_points"]

    pareto_status_by_id = {pt["model_id"]: pt["status"] for pt in pareto_points}

    for model_id, preset in presets.items():
        # 1. Narrative and Verdict
        narrative = preset.get("narrative", {})
        verdict = narrative.get("verdict_badge")
        assert verdict in {"PASS", "WARN", "FAIL"}, (
            f"Invalid verdict for {model_id}: {verdict}"
        )

        # 2. Executive Summary Keys
        exec_sum = preset.get("exec_summary", {})
        assert "worst_status" in exec_sum, (
            f"worst_status missing in exec_summary for {model_id}"
        )
        assert exec_sum["worst_status"] == verdict
        assert "worst_group_label" in exec_sum, (
            f"worst_group_label missing for {model_id}"
        )
        assert isinstance(exec_sum["worst_group_label"], str)
        assert "worst_metric_label" in exec_sum, (
            f"worst_metric_label missing for {model_id}"
        )
        assert "worst_metric_value" in exec_sum, (
            f"worst_metric_value missing for {model_id}"
        )
        assert "insufficient_count" in exec_sum, (
            f"insufficient_count missing for {model_id}"
        )
        assert isinstance(exec_sum["insufficient_count"], int)
        assert "max_deviation" in exec_sum, f"max_deviation missing for {model_id}"

        # 3. Reader Findings Keys
        reader_findings = preset.get("reader_findings", {})
        assert "global_breach_count" in reader_findings
        assert "global_complete_count" in reader_findings
        assert reader_findings["global_complete_count"] == 4

        # 4. Pareto Point Status Integrity
        assert model_id in pareto_status_by_id
        actual_status = pareto_status_by_id[model_id]
        assert actual_status == verdict, (
            f"Pareto status mismatch for {model_id}: {actual_status} != {verdict}"
        )

        # 5. Headline Card Titles (no duplicated acronyms)
        for card in preset.get("headline_cards", []):
            title = card.get("title", "")
            label = card.get("label", "")
            # Ensure no double acronym like (DPD) (DPD)
            assert f"({label}) ({label})" not in title

    # SigLIP Ground Truth Verification
    siglip = presets["siglip"]
    assert siglip["narrative"]["verdict_badge"] == "FAIL"
    assert siglip["exec_summary"]["worst_status"] == "FAIL"
    assert siglip["reader_findings"]["global_breach_count"] == 4
    assert siglip["exec_summary"]["worst_group_label"] == "Middle Eastern"
    assert siglip["exec_summary"]["worst_metric_label"] == "DPD"
    assert siglip["exec_summary"]["insufficient_count"] == 0


def test_cli_import_smoke() -> None:
    """Smoke test ensuring bias_aperture.cli imports without syntax or export errors."""
    import bias_aperture.cli as cli_module

    assert hasattr(cli_module, "main")
    assert hasattr(cli_module, "build_parser")
    assert callable(cli_module.main)


def test_server_error_handling_boundaries() -> None:
    """Verify HTTP error codes and JSON error messages for invalid requests."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"

    try:
        # 1. 404 on unknown GET endpoint
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base_url}/nonexistent")
        assert exc_info.value.code == 404

        # 2. 404 on unknown POST endpoint
        req_unknown = urllib.request.Request(
            f"{base_url}/api/unknown_post",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_unknown)
        assert exc_info.value.code == 404

        # 3. 400 on malformed JSON payload in POST
        req_malformed = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=b"INVALID_NON_JSON",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_malformed)
        assert exc_info.value.code == 400
        data = json.loads(exc_info.value.read().decode("utf-8"))
        assert "Invalid JSON" in data["error"]

        # 4. 400 on POST /api/inspect-csv without file_path or content
        req_missing = urllib.request.Request(
            f"{base_url}/api/inspect-csv",
            data=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_missing)
        assert exc_info.value.code == 400
        data = json.loads(exc_info.value.read().decode("utf-8"))
        assert "CSV content must be supplied" in data["error"]

        # 5. 404 on removed POST /api/ita endpoint
        req_ita_empty = urllib.request.Request(
            f"{base_url}/api/ita",
            data=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_ita_empty)
        assert exc_info.value.code == 404

    finally:
        server.shutdown()
        server.server_close()


def test_server_export_endpoint() -> None:
    """Verify POST /api/export endpoint returns standalone HTML report."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"

    try:
        # Export valid preset (resnet34) as HTML
        req = urllib.request.Request(
            f"{base_url}/api/export",
            data=json.dumps({"model_id": "resnet34", "format": "html"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            assert response.status == 200
            assert "text/html" in response.headers.get("Content-Type", "")
            body = response.read().decode("utf-8")
            assert "BiasAperture" in body

        # Error on unknown preset
        req_bad = urllib.request.Request(
            f"{base_url}/api/export",
            data=json.dumps({"model_id": "nonexistent_model", "format": "html"}).encode(
                "utf-8"
            ),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_bad, timeout=10)
        assert exc_info.value.code == 400
        data = json.loads(exc_info.value.read().decode("utf-8"))
        assert "Unknown preset model ID" in data["error"]

    finally:
        server.shutdown()
        server.server_close()


def test_export_filename_sanitization_and_crlf_rejection() -> None:
    """Verify export filename stems strip CR/LF and reject CRLF payloads."""
    sanitized = _sanitize_export_filename_stem('resnet34\r\nX-Injected: "evil"')
    assert "\r" not in sanitized
    assert "\n" not in sanitized
    assert '"' not in sanitized
    assert sanitized == "resnet34X-Injected_evil"
    assert _sanitize_export_filename_stem("\r\n\r\n") == "audit"

    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"

    try:
        req = urllib.request.Request(
            f"{base_url}/api/export",
            data=json.dumps(
                {"model_id": "resnet34\r\nX-Test: 1", "format": "html"}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req, timeout=10)
        assert exc_info.value.code == 400
        assert exc_info.value.headers.get("X-Test") is None
    finally:
        server.shutdown()
        server.server_close()


def test_custom_json_audit_and_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preserve JSON format and dataset provenance through audit and export."""
    monkeypatch.chdir(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    context = ReportContext(
        metrics=[], model_name="Uploaded", dataset_name="Custom Dataset"
    )
    seen = {}

    def run(**kwargs):
        seen.update(kwargs)
        assert kwargs["predictions_file"].suffix == ".json"
        assert json.loads(kwargs["predictions_file"].read_text()) == []
        return SimpleNamespace(records_ingested=1, report_path=kwargs["output_report"])

    try:
        with (
            patch("bias_aperture.ui.server.AuditPipeline.run", side_effect=run),
            patch(
                "bias_aperture.report.reconciliation_extraction."
                "extract_metrics_and_context_from_html",
                return_value=context,
            ),
            patch(
                "bias_aperture.ui.server.serialize_report_context_for_ui",
                return_value={"headline_cards": [], "exec_summary": {}},
            ),
            patch(
                "bias_aperture.report.generator.HTMLReportGenerator.generate",
                return_value="custom report",
            ),
        ):
            request = urllib.request.Request(
                f"{url}/api/audit",
                data=json.dumps(
                    {"csv_content": "[]", "file_type": "json", "dataset": "custom"}
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                result = json.load(response)
            assert seen["dataset"] == "custom"
            assert seen["dataset_name"] == "Custom Dataset"
            assert result["pareto_update"]["model_id"] == "custom"
            request = urllib.request.Request(
                f"{url}/api/export",
                data=json.dumps(
                    {
                        "model_id": "custom",
                        "audit_id": result["audit_id"],
                        "format": "html",
                    }
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                exported = response.read()
                # Export now streams the actual saved compliance HTML report from disk,
                # not the mocked HTMLReportGenerator.generate return value.
                assert len(exported) > 0
                assert response.headers.get_content_type() == "text/html"
    finally:
        server.shutdown()
        server.server_close()


def test_presets_resolve_outside_repository(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    assert len(load_canonical_presets()["presets"]) == 5


@pytest.mark.parametrize("values", [[], [29.1], [0.0], [0.0, -12.5, 40.0]])
def test_skin_tone_report_evidence(values) -> None:
    explanations = [
        ExplanationResult(
            subgroup=f"group-{index}",
            metric_name="equalized_odds_difference",
            ita_value=value,
            ita_category="Intermediate",
            details="Recorded estimate",
        )
        for index, value in enumerate(values)
    ]
    explanations.append(ExplanationResult(subgroup="missing", metric_name="test"))
    context = ReportContext(metrics=[], explanations=explanations)
    payload = serialize_report_context_for_ui(context)
    evidence = payload["skin_tone_evidence"]
    assert [item["ita_value"] for item in evidence] == values
    assert [item["subgroup"] for item in evidence] == [
        f"group-{index}" for index in range(len(values))
    ]
    assert all(item["details"] == "Recorded estimate" for item in evidence)
    assert all(item["source"] is None for item in evidence)
    assert all(item["measurement_method"] is None for item in evidence)
    with patch(
        "bias_aperture.ui.server.load_canonical_presets",
        return_value={
            "presets": {"example": payload},
            "default_preset": "example",
        },
    ):
        html = build_standalone_studio_html()
    embedded = re.search(
        r'<script id="bias-aperture-studio-presets" '
        r'type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    assert json.loads(embedded.group(1))["example"]["skin_tone_evidence"] == evidence
    assert "ita-l-slider" not in html
    assert "ita-b-slider" not in html
    assert "tab-ita" not in html
    assert "Skin-tone evidence" not in html
    assert "Skin-tone measurements are unavailable for this audit." not in html


def test_cli_studio_subcommand_dispatch() -> None:
    """Verify the 'studio' subcommand in cli.py dispatches to run_ui_server."""
    with patch("bias_aperture.ui.server.run_ui_server", return_value=0) as mock_run:
        exit_code = cli_main(
            ["studio", "--host", "127.0.0.1", "-p", "7777", "--no-open-browser"]
        )
        assert exit_code == 0
        mock_run.assert_called_once_with(
            host="127.0.0.1",
            port=7777,
            open_browser=False,
        )


def test_canonical_presets_vit_metadata_provenance_consistency() -> None:
    """ViT presets must not expose contradictory header provenance (R-015 UI).

    Source of the original defect: the legacy ``vit`` metadata registry entry
    advertised 86.6M parameters while the same preset's provenance block and
    model description reported the retained 85.8M checkpoint. The Audit Studio
    header renders ``metadata.parameters`` next to a ``gc-2 (85.8M)`` pill, so
    any divergence is user-visible.
    """
    presets = load_canonical_presets()["presets"]

    gc2 = presets["vitb16_gc2"]
    assert gc2["metadata"]["parameters"] == gc2["provenance"]["parameters"]
    assert gc2["metadata"]["parameters"].startswith("85.8")
    assert gc2["provenance"]["hf_repository"].endswith("gender-classification-2")
    assert "FairFace Baseline" not in gc2["model_name"]

    gc1 = presets["vitb16_gc1"]
    assert gc1["metadata"]["parameters"] == gc1["provenance"]["parameters"]
    assert "Historical MobileNetV2" not in gc1["model_name"]


def test_studio_template_resolves_existing_file() -> None:
    """The studio template must exist; no silent fallback to a dead filename."""
    assert (TEMPLATES_DIR / STUDIO_TEMPLATE_NAME).is_file()

    # The pre-#110 fallback pointed at cockpit.html.j2, which never existed in
    # this repository, turning a missing template into an opaque TemplateNotFound.
    assert not (TEMPLATES_DIR / "cockpit.html.j2").exists()
    assert "cockpit" not in STUDIO_TEMPLATE_NAME


def test_standalone_aliases_are_equivalent() -> None:
    """The deprecated cockpit symbol must remain a working alias."""
    assert build_standalone_cockpit_html is build_standalone_studio_html


def test_dropzone_inspection_and_fallback_labelling() -> None:
    """Dropped CSVs must be inspected through the server contract (#117).

    The standalone build has no server, so it must render the local header
    summary without issuing a request. Both builds must name the bundled
    reference export correctly instead of a generic custom-model placeholder.
    """
    html = build_standalone_studio_html()

    # Inspection is wired to the tested endpoint rather than console.log.
    assert "/api/inspect-csv" in html
    assert "summarizeCsvInspection" in html
    assert "inspectUploadedCsv" in html
    assert 'console.log("Detected headers' not in html
    assert "inspectCsvLocally" not in html

    # Offline contract: the standalone mode short-circuits before any fetch.
    assert 'if ("standalone" !== "connected_server")' in html

    # Bundled-export fallback is named for the model that produced it.
    assert 'model_name: "Custom Audited Model"' not in html
    assert "FairFace ResNet-34 Multi-Task Classifier" in html
    assert "bundled ResNet-34 reference export" in html

    # Nomenclature: no legacy DOM ids or dead template references remain.
    assert "bias-aperture-cockpit-" not in html
    assert "bias-aperture-studio-presets" in html
    assert "bias-aperture-studio-pareto" in html


def test_custom_pareto_state_and_standalone_export_selection() -> None:
    """Verify custom Pareto state, standalone export, and JSON inspection (#120)."""
    html = build_standalone_studio_html()

    # Custom Pareto state: stale custom points are cleared and null coords skipped.
    filter_idx = html.index('paretoPoints.filter(point => point.model_id !== "custom")')
    guard_str = (
        "if (data.pareto_update && data.pareto_update.dir != null "
        "&& data.pareto_update.eod != null)"
    )
    guard_idx = html.index(guard_str)
    push_idx = html.index("paretoPoints.push(data.pareto_update)")
    assert filter_idx < guard_idx < push_idx

    # Standalone export selection: embedded JSON, preset, theme, and telemetry sync.
    assert "function syncEmbeddedStudioState()" in html
    assert "syncEmbeddedStudioState();" in html
    assert "(savedPresetKey && presetsData[savedPresetKey])" in html
    assert 'document.documentElement.getAttribute("data-theme") === "obsidian"' in html
    assert (
        'document.documentElement.getAttribute("data-telemetry") === "expanded"' in html
    )

    # JSON upload inspection validates record arrays and delegates to summary helper.
    assert "Array.isArray(parsed)" in html
    assert "summarizeCsvInspection(fileName, headers, parsed.length" in html


def test_server_security_boundaries_and_pareto_payload() -> None:
    """Verify HEAD, Host/Sec-Fetch-Site checks, and audit path guard (#120)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    try:
        # 1. HEAD is not served by BaseHTTPRequestHandler (no static file probing)
        req_head = urllib.request.Request(f"{url}/", method="HEAD")
        with pytest.raises(urllib.error.HTTPError) as exc_head:
            urllib.request.urlopen(req_head, timeout=10)
        assert exc_head.value.code == 501

        # 2. Cross-site Sec-Fetch-Site and non-loopback Host are rejected with 403
        for headers in [
            {"Sec-Fetch-Site": "cross-site"},
            {"Host": "evil.example:8501"},
        ]:
            req_get = urllib.request.Request(f"{url}/api/status", headers=headers)
            with pytest.raises(urllib.error.HTTPError) as exc_get:
                urllib.request.urlopen(req_get, timeout=10)
            assert exc_get.value.code == 403

        # 3. Arbitrary predictions_file path in /api/audit is rejected with 400
        req_audit = urllib.request.Request(
            f"{url}/api/audit",
            data=json.dumps({"predictions_file": "/etc/passwd"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_audit:
            urllib.request.urlopen(req_audit, timeout=10)
        assert exc_audit.value.code == 400
        err_data = json.loads(exc_audit.value.read().decode("utf-8"))
        assert "Arbitrary predictions_file paths are not permitted" in err_data["error"]
    finally:
        server.shutdown()
        server.server_close()


def test_serializer_cohort_metrics_and_conditional_guard() -> None:
    """Verify cohort_cards carry metric evidence and enforce n_pos/n_neg >= 30."""
    m1 = MetricResult(
        metric_name="demographic_parity_difference",
        subgroup="SmallPosGroup",
        subgroup_sample_size=60,
        metric_value=0.14,
        ci_lower=0.05,
        ci_upper=0.22,
        p_value=0.01,
        raw_p_value=0.005,
        adjusted_p_value=0.01,
        insufficient_sample=False,
    )
    m2 = MetricResult(
        metric_name="equalized_odds_difference",
        subgroup="SmallNegGroup",
        subgroup_sample_size=60,
        metric_value=0.04,
        ci_lower=0.01,
        ci_upper=0.08,
        p_value=0.40,
        raw_p_value=0.40,
        adjusted_p_value=0.40,
        insufficient_sample=False,
    )
    context = ReportContext(
        metrics=[m1, m2],
        model_name="Test Model",
        dataset_name="Test Dataset",
        protected_axis="race",
        total_subjects=120,
        cohort_counts={
            "SmallPosGroup": {"n": 60, "tp": 10, "fn": 5, "fp": 5, "tn": 40},
            "SmallNegGroup": {"n": 60, "tp": 35, "fn": 5, "fp": 4, "tn": 16},
        },
    )
    serialized = serialize_report_context_for_ui(context)
    by_label = {c["label"]: c for c in serialized["cohort_cards"]}

    small_pos = by_label["SmallPosGroup"]
    assert len(small_pos["metrics"]) == 1
    assert small_pos["metrics"][0]["metric_name"] == "demographic_parity_difference"
    assert small_pos["metrics"][0]["adjusted_p_value"] == 0.01
    # pos_ground_truth = 15 < 30 -> tpr/fnr suppressed;
    # neg_ground_truth = 45 >= 30 -> fpr/tnr kept
    assert small_pos["tpr"] is None
    assert small_pos["fnr"] is None
    assert small_pos["fpr"] is not None
    assert small_pos["tnr"] is not None

    small_neg = by_label["SmallNegGroup"]
    # pos_ground_truth = 40 >= 30 -> tpr/fnr kept;
    # neg_ground_truth = 20 < 30 -> fpr/tnr suppressed
    assert small_neg["tpr"] is not None
    assert small_neg["fnr"] is not None
    assert small_neg["fpr"] is None
    assert small_neg["tnr"] is None


def test_phase1_studio_html_and_default_fairface_audit() -> None:
    """Verify Phase 1 template integrity and default bundled FairFace run."""
    html = build_standalone_studio_html()
    assert '<option value="utkface">' not in html
    assert "EU AI Act Article 10 disparity tolerance" not in html
    assert "US EEOC 4/5ths safe harbor rule" not in html
    assert "project diagnostic tolerance" in html
    assert "cohort-rate-benchmark" in html
    assert "Positive Rate · vs average" in html
    assert "prefers-reduced-motion: reduce" in html
    assert "Visual Heatmaps</button>" in html
    assert "Grad-CAM activation overlays" not in html
    assert (
        'payload.predictions_file = "docs/research/reference_audit_records.csv"' in html
    )
    assert "All cohorts meet minimum size" in html
    assert "All cohorts powered" not in html
    assert "inform—but do not certify" in html
    assert "bias-aperture audit -i reference_audit_records.csv" in html

    report_out = Path("report/audit_report_custom_race.html")
    existed_before = report_out.exists()
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    try:
        req = urllib.request.Request(
            f"{url}/api/audit",
            data=json.dumps(
                {
                    "predictions_file": "docs/research/reference_audit_records.csv",
                    "protected_attr": "race",
                    "backend": "fairlearn",
                    "bca_resamples": 1000,
                    "explain": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
        assert data["audit_summary"]["records_ingested"] == 10_954
        assert len(data["cohort_cards"]) == 7
        assert len(data["cohort_cards"][0]["metrics"]) > 0
    finally:
        server.shutdown()
        server.server_close()
        if not existed_before:
            report_out.unlink(missing_ok=True)


def test_phase2_custom_column_mapping_and_cli_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Phase 2 column-mapping UI, custom /api/audit mapping, and CLI flags."""
    monkeypatch.chdir(tmp_path)
    html = build_standalone_studio_html()
    for elem_id in [
        "col-true-label",
        "col-predicted-label",
        "col-race",
        "col-gender",
        "col-age",
        "param-params-m",
        "param-model-name",
        "applyDetectedColumnHints",
    ]:
        assert elem_id in html

    rows = ["image_id,gt_bin,pred_bin,ethnic_group,sex_col,age_group"]
    for i in range(40):
        rows.append(f"img_{i}_a,{i % 2},{i % 2},White,Female,20-29")
        rows.append(f"img_{i}_b,{i % 2},{(i + 1) % 2},Black,Male,30-39")
    custom_csv = "\n".join(rows) + "\n"

    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    try:
        req = urllib.request.Request(
            f"{url}/api/audit",
            data=json.dumps(
                {
                    "csv_content": custom_csv,
                    "file_type": "csv",
                    "upload_name": "mapped.csv",
                    "protected_attr": "race",
                    "true_label_col": "gt_bin",
                    "predicted_label_col": "pred_bin",
                    "race_col": "ethnic_group",
                    "gender_col": "sex_col",
                    "age_col": "age_group",
                    "model_name": "Custom Mapped Model",
                    "params_m": 12.5,
                    "backend": "fairlearn",
                    "bca_resamples": 1000,
                    "explain": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

        assert data["audit_summary"]["records_ingested"] == 80
        assert "validation_warnings" in data["audit_summary"]
        assert data["pareto_update"]["params_m"] == 12.5
        assert data["pareto_update"]["model_name"] == "Custom Mapped Model"
        assert "--true-label-col gt_bin" in data["cli_command"]
        assert "--predicted-label-col pred_bin" in data["cli_command"]
        assert "--race-col ethnic_group" in data["cli_command"]
        assert "--gender-col sex_col" in data["cli_command"]
        assert "--age-col age_group" in data["cli_command"]
    finally:
        server.shutdown()
        server.server_close()


def test_minimal_default_ui_and_gradcam_hook() -> None:
    """Verify progressive disclosure decluttering and Grad-CAM hook (#132)."""
    html = build_standalone_studio_html()

    # Bulky orientation guide strip is removed from default view
    assert 'class="guide-strip"' not in html

    # Sidebar technical controls and explainability studio collapse via <details>
    assert '<details class="tech-drawer" id="sidebar-tech-options">' in html
    assert '<details class="tech-details" id="technical-details-drawer">' in html
    sidebar_idx = html.index('id="sidebar-tech-options"')
    for elem_id in ("param-backend", "param-resamples", "cli-command-box"):
        assert sidebar_idx < html.index(f'id="{elem_id}"')

    # Cohort table does not auto-open the 2x2 drilldown on initial load
    assert "showDrilldown(cohorts[0])" not in html
    assert 'id="drilldown-close-btn"' in html

    # Conditional Grad-CAM tab exists, hidden by default when no heatmaps exist
    assert 'id="tab-btn-gradcam" style="display:none;"' in html
    assert 'id="gradcam-gallery"' in html
    assert "renderGradCamGallery()" in html

    # Serializer emits visual_explainability and forwards attached items
    empty_ctx = ReportContext(metrics=[])
    empty_vex = serialize_report_context_for_ui(empty_ctx)["visual_explainability"]
    assert empty_vex["paths"] == []
    assert empty_vex["has_visuals"] is False

    @dataclasses.dataclass(frozen=True)
    class _GradCamReportContext(ReportContext):
        visual_explainability: tuple[dict[str, str], ...] = ()

    sample_item = {"subgroup": "White", "data_uri": "data:image/png;base64,AAAA"}
    gradcam_ctx = _GradCamReportContext(
        metrics=[],
        visual_explainability=(sample_item,),
    )
    populated_vex = serialize_report_context_for_ui(gradcam_ctx)[
        "visual_explainability"
    ]
    assert populated_vex["paths"] == [sample_item]
    assert populated_vex["has_visuals"] is True


def test_dataset_scanner_detects_valid_fairface(tmp_path: Path) -> None:
    """Verify scan_local_fairface detects valid local FairFace labels and images."""
    from bias_aperture.ui.dataset_scanner import scan_local_fairface

    ff_root = tmp_path / "data" / "fairface-img-margin025-trainval"
    (ff_root / "data").mkdir(parents=True)
    (ff_root / "val").mkdir(parents=True)
    (ff_root / "data" / "fairface_label_val.csv").write_text(
        "file,age,gender,race,service_test\n"
        "val/1.jpg,20-29,Male,White,True\n"
        "val/2.jpg,30-39,Female,Black,True\n"
        "val/3.jpg,40-49,Male,Indian,True\n",
        encoding="utf-8",
    )
    for idx in (1, 2, 3):
        (ff_root / "val" / f"{idx}.jpg").write_bytes(b"\xff\xd8\xff")

    result = scan_local_fairface(repo_root=tmp_path)
    assert result["available"] is True
    assert result["label_count"] == 3
    assert result["image_count"] == 3
    assert result["dataset_root"] == "data/fairface-img-margin025-trainval"
    assert result["device"] in {"cpu", "cuda"}
    assert "FAIRFACE_IMAGES_SETUP.md" in result["setup_guide"]


def test_dataset_scanner_finds_images_downloaded_to_working_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Installed copies save FairFace under the cwd, not beside the package."""
    from bias_aperture.ui import dataset_scanner

    package_file = tmp_path / "env" / "Lib" / "site-packages" / "pkg" / "ui" / "m.py"
    monkeypatch.setattr(dataset_scanner, "__file__", str(package_file))
    monkeypatch.delenv("BIAS_APERTURE_FAIRFACE_ROOT", raising=False)
    work = tmp_path / "work"
    images = work / "data" / "raw" / "fairface" / "faces" / "val"
    images.mkdir(parents=True)
    (images / "1.jpg").write_bytes(b"\xff\xd8\xff")
    (images.parents[1] / "fairface_label_val.csv").write_text(
        "file,age,gender,race,service_test\nval/1.jpg,20-29,Male,White,True\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(work)

    result = dataset_scanner.scan_local_fairface()
    assert result["available"] is True
    assert result["image_count"] == 1
    assert result["dataset_root"] == "data/raw/fairface"


def test_dataset_scanner_reports_missing_fairface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify scan_local_fairface reports clear guidance when FairFace is absent."""
    from bias_aperture.ui.dataset_scanner import scan_local_fairface

    monkeypatch.delenv("BIAS_APERTURE_FAIRFACE_ROOT", raising=False)
    result = scan_local_fairface(repo_root=tmp_path)
    assert result["available"] is False
    assert result["label_count"] == 0
    assert result["image_count"] == 0
    assert "FAIRFACE_IMAGES_SETUP.md" in result["setup_guide"]
    assert result["reason"]


def test_server_dataset_status_endpoint_and_origin_guard() -> None:
    """Verify GET /api/dataset-status returns scanner JSON and enforces same-origin."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"

    mock_status = {
        "available": True,
        "dataset_root": "data/fairface-img-margin025-trainval",
        "labels_csv": (
            "data/fairface-img-margin025-trainval/data/fairface_label_val.csv"
        ),
        "images_dir": "data/fairface-img-margin025-trainval/val",
        "label_count": 10954,
        "image_count": 10954,
        "device": "cpu",
        "torch_available": True,
        "transformers_available": True,
        "hf_inference_ready": True,
        "setup_guide": "scripts/FAIRFACE_IMAGES_SETUP.md",
        "expected_paths": ["data/fairface-img-margin025-trainval"],
        "status_message": (
            "Local FairFace validation split detected (10,954 images, 10,954 labels)."
        ),
    }

    try:
        with patch(
            "bias_aperture.ui.server.scan_local_fairface", return_value=mock_status
        ):
            with urllib.request.urlopen(
                f"{base_url}/api/dataset-status", timeout=10
            ) as resp:
                assert resp.status == 200
                data = json.loads(resp.read().decode("utf-8"))
                for key in (
                    "available",
                    "label_count",
                    "image_count",
                    "device",
                    "setup_guide",
                ):
                    assert key in data
                assert data["available"] is True
                assert data["image_count"] == 10954

        req_cross = urllib.request.Request(
            f"{base_url}/api/dataset-status",
            headers={"Origin": "https://evil.example"},
            method="GET",
        )
        with pytest.raises(urllib.error.HTTPError) as rejected:
            urllib.request.urlopen(req_cross, timeout=10)
        assert rejected.value.code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_dual_input_mode_ui_contract() -> None:
    """Verify two-option input mode selector and FairFace setup guidance in HTML."""
    html = build_standalone_studio_html()
    for token in (
        'id="input-mode-tabs"',
        'id="mode-tab-csv"',
        'id="mode-tab-model"',
        'id="panel-predictions-csv"',
        'id="panel-direct-model"',
        'id="fairface-status-card"',
        'id="rescan-fairface-btn"',
        'id="switch-to-csv-btn"',
        'id="direct-model-select"',
        'id="direct-sample-size"',
        "scripts/FAIRFACE_IMAGES_SETUP.md",
        "R-021",
    ):
        assert token in html
    assert "Users\\" not in html and "Users/" not in html


def test_standalone_guidance_points_to_local_app() -> None:
    """The hosted build must not promise audits that need the Python server."""
    html = build_standalone_studio_html()
    assert html.count('href="https://aaradhyadt.github.io/BiasAperture/"') == 2
    assert "View Precomputed Results" in html
    for misleading in (
        "Use Upload Predictions CSV Instead",
        "requires the local FairFace validation images",
        "Works without local FairFace images",
    ):
        assert misleading not in html
    portal = Path("site/index.html").read_text(encoding="utf-8")
    assert "drop a predictions CSV/JSON file immediately" not in portal


def test_guided_demo_tour_contract_and_print_isolation() -> None:
    """Verify portfolio-style Guided Demo Tour markup, JS API, and print hiding."""
    html = build_standalone_studio_html()
    for token in (
        'id="demo-tour-btn"',
        'id="demo-tour-overlay"',
        'id="demo-tour-tooltip"',
        'id="tour-hole-rect"',
        'id="tour-spotlight-frame"',
        'id="tour-prev-btn"',
        'id="tour-next-btn"',
        'id="tour-autoplay-btn"',
        'id="tour-restart-btn"',
        "DEMO_TOUR_STEPS",
        'id: "sample-csv"',
        "window.BiasApertureDemoTour",
        'urlParams.get("demo")',
        "#demo-autoplay",
    ):
        assert token in html

    # Print media must suppress tour overlays and the header tour trigger
    assert ".tour-overlay, .tour-tooltip, #demo-tour-btn" in html
    # Preserve R-015 zero-external-network-request contract
    assert "https://fonts.googleapis.com" not in html
    assert "http://fonts.googleapis.com" not in html


def test_exported_static_studio_has_demo_tour_and_no_external_urls() -> None:
    """Verify the checked-in standalone BiasAperture_Audit_Studio.html matches."""
    static_path = Path("BiasAperture_Audit_Studio.html")
    content = static_path.read_text(encoding="utf-8")
    assert 'id="demo-tour-overlay"' in content
    assert "window.BiasApertureDemoTour" in content
    assert "`bias-aperture ui`" not in content
    assert '.closest(".tour-mask-svg")' in content
    assert "<script src=" not in content.lower()
    assert '<link rel="stylesheet" href="http' not in content.lower()


def test_studio_without_presets_shows_no_verdict_or_dead_buttons() -> None:
    """Installed copies have no benchmark reports, so Studio must open empty."""
    with patch(
        "bias_aperture.ui.server.load_canonical_presets",
        return_value={"presets": {}, "pareto_points": []},
    ):
        html = build_standalone_studio_html()
    assert ">No audit yet</span>" in html
    assert 'presetsData[p.getAttribute("data-preset")] ? "" : "none"' in html
    assert 'Object.keys(presetsData).length ? "" : "none"' in html
    assert 'step.id !== "presets" || presetsData["vitb16_gc1"]' in html


def test_studio_inline_javascript_parses_cleanly(tmp_path: Path) -> None:
    """Validate all non-JSON inline script blocks pass JS syntax checking."""
    html = build_standalone_studio_html()
    assert html.count("const gradcamDirGroup") <= 1

    scripts = _extract_inline_executable_scripts(html)
    assert scripts, "Expected at least one executable inline <script> block"

    node_bin = shutil.which("node")
    if node_bin:
        for idx, script_body in enumerate(scripts):
            js_file = tmp_path / f"studio_inline_{idx}.js"
            js_file.write_text(script_body, encoding="utf-8")
            proc = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, (
                f"Inline script #{idx} failed node --check:\n{proc.stderr}"
            )


def test_sample_csv_catalog_and_studio_preview_contract() -> None:
    """Verify embedded sample CSV catalog and preview modal markers in Studio HTML."""
    catalog = load_sample_csv_catalog()
    assert set(catalog.keys()) == set(CANONICAL_SAMPLE_CSVS.keys())
    for preset_key, entry in catalog.items():
        assert entry["preset"] == preset_key
        assert entry["filename"] == CANONICAL_SAMPLE_CSVS[preset_key]["filename"]
        assert entry["url"] == f"./samples/{entry['filename']}"
        assert entry["total_rows"] == 10954
        assert entry["columns"][:6] == [
            "image_id",
            "race",
            "gender",
            "age",
            "true_label",
            "predicted_label",
        ]
        preview_lines = [line for line in entry["preview_csv"].splitlines() if line]
        assert len(preview_lines) == 26  # header + 25 rows

    html = build_standalone_studio_html()
    for token in (
        'id="bias-aperture-studio-sample-csvs"',
        'id="open-sample-csv-btn"',
        'id="quick-download-csv-link"',
        'id="sample-csv-modal"',
        'id="csv-modal-source-select"',
        'id="csv-modal-load-btn"',
        'id="csv-modal-download-btn"',
        ".csv-modal-backdrop",
    ):
        assert token in html


def test_server_sample_csv_allowlist_and_traversal_guard() -> None:
    """Verify /samples/<file> serves allowlisted canonical CSVs and blocks traversal."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    assigned_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{assigned_port}"

    try:
        with urllib.request.urlopen(
            f"{base_url}/samples/reference_audit_records.csv", timeout=10
        ) as response:
            assert response.status == 200
            assert "text/csv" in response.headers.get("Content-Type", "")
            first_line = response.readline().decode("utf-8").strip()
            assert first_line == "image_id,race,gender,age,true_label,predicted_label"

        for bad_path in ("/samples/nope.csv", "/samples/../../pyproject.toml"):
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(f"{base_url}{bad_path}", timeout=10)
            assert exc_info.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_studio_template_escaping_null_guards_and_server_validation(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify escaping, null guards, Pareto flip, 400 validation, and unquote."""
    html = build_standalone_studio_html()
    assert "function safeJsonStringify" in html
    assert "if (!currentModelData) return;" in html
    assert "escapeHtml(cohort.label)" in html
    assert "escapeHtml(card.title)" in html
    assert "cx > W * 0.75" in html

    vex_root = tmp_path / "vex"
    vex_root.mkdir()
    img = vex_root / "face sample.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    monkeypatch.setattr("bias_aperture.ui.server._VISUAL_XAI_ROOT", vex_root)

    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"

    try:
        # Percent-decoded visual XAI path
        with urllib.request.urlopen(
            f"{base_url}/api/visual-xai/face%20sample.png", timeout=10
        ) as resp:
            assert resp.status == 200
            assert resp.read().startswith(b"\x89PNG")

        # bca_resamples: null -> 400 JSON error (no unhandled crash)
        req_null = urllib.request.Request(
            f"{base_url}/api/audit",
            data=json.dumps(
                {"bca_resamples": None, "csv_content": "a,b\n1,2\n"}
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as err_null:
            urllib.request.urlopen(req_null, timeout=10)
        assert err_null.value.code == 400

        # Invalid Content-Length -> 400
        req_bad_len = urllib.request.Request(
            f"{base_url}/api/audit",
            data=b"{}",
            headers={"Content-Type": "application/json", "Content-Length": "notanint"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as err_len:
            urllib.request.urlopen(req_bad_len, timeout=10)
        assert err_len.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_obsidian_theme_contrast_and_svg_tokens() -> None:
    """Verify Obsidian mode avoids white-on-sky-blue buttons and dark-on-dark SVGs."""
    html = build_standalone_studio_html()

    obsidian_match = re.search(
        r':root\[data-theme="obsidian"\]\s*\{([^}]*)\}', html, flags=re.DOTALL
    )
    assert obsidian_match is not None
    obsidian_block = obsidian_match.group(1)
    assert "color-scheme: dark;" in obsidian_block
    assert "--accent-fill:" in obsidian_block
    assert "--accent-on-fill:" in obsidian_block
    assert "--brand-navy: #38bdf8;" not in obsidian_block

    assert "background: var(--accent-fill);" in html
    assert "color: var(--accent-on-fill);" in html
    assert 'fill="var(--brand-blade-primary)"' in html
    assert 'fill="var(--brand-blade-accent)"' in html
    assert 'stroke="var(--gauge-marker-stroke)"' in html
    assert 'fill="var(--gauge-fail-fill)"' in html
    assert 'stroke="#ffffff"' not in html


def test_unified_squircle_mark_and_zero_theme_keymap() -> None:
    """Verify uniform squircle lens tile across themes and '0' color-mode keymap."""
    studio_html = build_standalone_studio_html()
    portal_html = (
        Path(__file__).resolve().parents[2] / "site" / "index.html"
    ).read_text(encoding="utf-8")

    for html in (studio_html, portal_html):
        assert "--brand-lens-ground: #0f172a;" in html
        assert "--brand-lens-ground: transparent;" not in html
        assert "--brand-lens-border:" in html
        assert ".brand-iris-stage" in html
        assert 'data-theme="obsidian"] .brand-iris-stage' not in html
        assert 'aria-keyshortcuts="0"' in html
        assert 'evt.key === "0"' in html
        assert "toggleTheme();" in html


def test_portal_and_studio_keymap_shortcuts() -> None:
    """Verify full keymap shortcuts and '?' cheat-sheet modal in Portal and Studio."""
    studio_html = build_standalone_studio_html()
    portal_html = (
        Path(__file__).resolve().parents[2] / "site" / "index.html"
    ).read_text(encoding="utf-8")

    for html in (studio_html, portal_html):
        assert 'id="shortcuts-modal"' in html
        assert 'id="shortcuts-open-btn"' in html
        assert 'aria-keyshortcuts="?"' in html
        assert 'evt.key === "?"' in html
        assert "toggleShortcutsModal()" in html

    for shortcut in ("1", "2", "3", "m", "c", "w", "Shift+T"):
        assert f'aria-keyshortcuts="{shortcut}"' in portal_html
    assert "OS_BY_KEY" in portal_html

    for shortcut in ("1", "2", "3", "4", "5", "6", "s", "i", "e", "p", "Shift+T"):
        assert f'aria-keyshortcuts="{shortcut}"' in studio_html
    assert "PRESET_BY_KEY" in studio_html
    assert "cycleDiagnosticTab" in studio_html

    for html in (studio_html, portal_html):
        assert "lastShortcutsTrigger" in html
        assert "shortcutsCloseBtn.focus()" in html


def test_portal_keymap_runtime_dispatch_and_modal_focus(tmp_path: Path) -> None:
    """Execute Portal JS in Node to verify keymap dispatch and modal focus."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node not available for runtime keymap test")

    portal_html = (
        Path(__file__).resolve().parents[2] / "site" / "index.html"
    ).read_text(encoding="utf-8")
    script_match = re.search(
        r"<script>([\s\S]*?)</script>\s*</body>", portal_html, re.IGNORECASE
    )
    assert script_match is not None
    portal_script = script_match.group(1)

    harness = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

function makeClassList(initial = []) {
    const set = new Set(initial);
    return {
        add: (c) => set.add(c),
        remove: (c) => set.delete(c),
        contains: (c) => set.has(c),
        toggle: (c, force) => {
            if (force === undefined) {
                if (set.has(c)) { set.delete(c); return false; }
                set.add(c); return true;
            }
            if (force) set.add(c); else set.delete(c);
            return Boolean(force);
        },
    };
}

function makeEl(id, opts = {}) {
    const el = {
        id,
        tagName: opts.tagName || "BUTTON",
        dataset: Object.assign({}, opts.dataset || {}),
        attrs: Object.assign({}, opts.attrs || {}),
        classList: makeClassList(opts.classes || []),
        hidden: Boolean(opts.hidden),
        textContent: opts.textContent || "",
        listeners: {},
        style: {},
        setAttribute(k, v) { this.attrs[k] = String(v); },
        getAttribute(k) { return this.attrs[k] ?? null; },
        addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
        click() {
            const evt = { target: this, preventDefault() {} };
            (this.listeners.click || []).forEach((fn) => fn(evt));
        },
        focus() { document.activeElement = this; },
    };
    return el;
}

const osTabs = [
    makeEl("os-tab-windows", {
        dataset: { os: "windows" },
        classes: ["os-tab", "active"],
    }),
    makeEl("os-tab-macos", { dataset: { os: "macos" }, classes: ["os-tab"] }),
    makeEl("os-tab-linux", { dataset: { os: "linux" }, classes: ["os-tab"] }),
];
const modeTabs = [
    makeEl("mode-core", { dataset: { mode: "core" }, classes: ["mode-tab", "active"] }),
    makeEl("mode-direct", { dataset: { mode: "direct" }, classes: ["mode-tab"] }),
];
const els = {
    "os-detected-badge": makeEl("os-detected-badge", { tagName: "SPAN" }),
    "install-command": makeEl("install-command", { tagName: "CODE" }),
    "mode-summary": makeEl("mode-summary", { tagName: "SPAN" }),
    "copy-install-cmd": makeEl("copy-install-cmd"),
    "theme-toggle-btn": makeEl("theme-toggle-btn"),
    "shortcuts-open-btn": makeEl("shortcuts-open-btn"),
    "shortcuts-close-btn": makeEl("shortcuts-close-btn"),
    "shortcuts-modal": makeEl("shortcuts-modal", { tagName: "DIV", hidden: true }),
    "open-web-studio": makeEl("open-web-studio", { tagName: "A" }),
    "open-guided-tour": makeEl("open-guided-tour", { tagName: "A" }),
};
[...osTabs, ...modeTabs].forEach((e) => { els[e.id] = e; });

const docListeners = {};
const document = {
    documentElement: makeEl("html", {
        tagName: "HTML",
        attrs: { "data-theme": "paper" },
    }),
    activeElement: els["shortcuts-open-btn"],
    getElementById: (id) => els[id] || null,
    querySelectorAll: (sel) => {
        if (sel === ".os-tab") return osTabs;
        if (sel === ".mode-tab") return modeTabs;
        return [];
    },
    addEventListener: (type, fn) => { (docListeners[type] ||= []).push(fn); },
    createElement: () => makeEl("tmp"),
    body: { appendChild() {}, removeChild() {} },
    execCommand: () => true,
};
const window = {
    location: {
        protocol: "https:",
        origin: "https://example.test",
        pathname: "/BiasAperture/",
    },
};
const navigator = {
    platform: "Win32",
    userAgent: "Windows",
    clipboard: { writeText: async () => {} },
};

const code = fs.readFileSync(process.argv[2], "utf8");
vm.runInNewContext(code, { document, window, navigator, console });

function keydown(key, extra = {}) {
    let prevented = false;
    const evt = Object.assign({
        key,
        ctrlKey: false,
        metaKey: false,
        altKey: false,
        shiftKey: false,
        target: els["shortcuts-open-btn"],
        preventDefault() { prevented = true; },
    }, extra);
    (docListeners.keydown || []).forEach((fn) => fn(evt));
    return prevented;
}

assert.strictEqual(keydown("0"), true);
assert.strictEqual(document.documentElement.getAttribute("data-theme"), "obsidian");
assert.strictEqual(keydown("0"), true);
assert.strictEqual(document.documentElement.getAttribute("data-theme"), "paper");

assert.strictEqual(keydown("0", { target: { tagName: "INPUT" } }), false);
assert.strictEqual(document.documentElement.getAttribute("data-theme"), "paper");

assert.strictEqual(keydown("2"), true);
assert.strictEqual(els["os-tab-macos"].getAttribute("aria-selected"), "true");

assert.strictEqual(keydown("m"), true);
assert.strictEqual(els["mode-direct"].getAttribute("aria-pressed"), "true");

assert.strictEqual(keydown("?"), true);
assert.strictEqual(els["shortcuts-modal"].hidden, false);
assert.strictEqual(document.activeElement, els["shortcuts-close-btn"]);

assert.strictEqual(keydown("Escape"), true);
assert.strictEqual(els["shortcuts-modal"].hidden, true);
assert.strictEqual(document.activeElement, els["shortcuts-open-btn"]);
"""
    script_file = tmp_path / "portal.js"
    harness_file = tmp_path / "harness.js"
    script_file.write_text(portal_script, encoding="utf-8")
    harness_file.write_text(harness, encoding="utf-8")
    proc = subprocess.run(
        [node_bin, str(harness_file), str(script_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Portal keymap runtime test failed:\n{proc.stderr}"


def test_server_ignores_dropped_connections_but_reports_real_errors(capsys) -> None:
    """A browser closing early is routine; other failures still print a traceback."""
    from bias_aperture.ui.server import StudioHTTPServer

    server = StudioHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    try:
        for error in (ConnectionAbortedError(), ValueError("real failure")):
            try:
                raise error
            except type(error):
                server.handle_error(None, ("127.0.0.1", 1))
    finally:
        server.server_close()
    stderr = capsys.readouterr().err
    assert "ConnectionAbortedError" not in stderr
    assert "real failure" in stderr


def test_missing_presets_warn_only_when_the_set_is_partial(tmp_path, caplog) -> None:
    """Installed copies have no benchmark reports, which is not a fault."""
    report_dir = tmp_path / "report"
    report_dir.mkdir()
    with caplog.at_level("WARNING"):
        assert load_canonical_presets(tmp_path)["presets"] == {}
        assert not caplog.records
        (report_dir / "audit_report_val_siglip_race.html").write_text("<html></html>")
        load_canonical_presets(tmp_path)
    assert caplog.text.count("Canonical report not found") == 4


@pytest.mark.parametrize(
    ("length", "status"), [("notanint", b"400"), (str(65 * 1024 * 1024), b"413")]
)
def test_rejected_upload_still_receives_the_error_message(length, status) -> None:
    """Closing with unread data resets the connection and loses the response."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with socket.create_connection(server.server_address, timeout=10) as client:
            client.sendall(
                b"POST /api/audit HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: " + length.encode() + b"\r\n\r\n"
            )
            time.sleep(0.2)
            client.sendall(b"x" * 500_000)
            time.sleep(0.2)
            assert status in client.recv(200).split(b"\r\n")[0]
    finally:
        server.shutdown()
        server.server_close()


def test_disconnect_during_a_reply_is_not_logged_as_a_failed_audit(caplog) -> None:
    class _ClosedSocket:
        def write(self, _data: bytes) -> None:
            raise ConnectionResetError

    handler = StudioHTTPRequestHandler.__new__(StudioHTTPRequestHandler)
    handler.client_address = ("127.0.0.1", 1)
    handler.request_version = "HTTP/1.0"
    handler.requestline = "POST /api/audit HTTP/1.0"
    handler.wfile = _ClosedSocket()
    handler._send_json({"ok": True})
    assert handler.close_connection is True
    assert not caplog.records
