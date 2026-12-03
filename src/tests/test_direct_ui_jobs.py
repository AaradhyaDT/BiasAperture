"""Tests for DirectAuditJobManager, direct-audit CLI, and Audit Studio job routes."""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

import pytest

from bias_aperture.cli_parser import build_parser
from bias_aperture.direct_runner import DirectAuditOutcome, DirectAuditRequest
from bias_aperture.pipeline import AuditResult
from bias_aperture.report.generator import ReportContext
from bias_aperture.ui.job_manager import DirectAuditJobManager
from bias_aperture.ui.server import StudioHTTPRequestHandler


def _fake_outcome(tmp_path: Path) -> DirectAuditOutcome:
    ctx = ReportContext(
        metrics=[],
        model_name="Synthetic ResNet",
        dataset_name="FairFace Validation Dataset",
        protected_axis="race",
        total_subjects=14,
    )
    return DirectAuditOutcome(
        model_id="crangana/trained-gender",
        model_name="Synthetic ResNet",
        dataset_root=tmp_path,
        predictions_csv=tmp_path / "preds.csv",
        cache_hit=False,
        device="cpu",
        architecture_family="cnn",
        visual_xai_method="gradcam",
        visual_xai_paths=(),
        audit_result=AuditResult(
            records_ingested=14,
            validation_warnings=0,
            metrics=[],
            divergence_count=0,
            explained_count=0,
            report_path=None,
        ),
        report_context=ctx,
        serialized_payload={
            "model_name": "Synthetic ResNet",
            "headline_cards": [],
            "cohort_cards": [],
            "exec_summary": {"worst_status": "PASS"},
            "visual_explainability": {"paths": [], "has_visuals": False},
        },
    )


def test_cli_direct_audit_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "direct-audit",
            "--model-id",
            "rizvandwiki/gender-classification",
            "--sample-size",
            "350",
            "--dataset-source",
            "hf_fairface",
            "--explainability",
            "auto",
            "--force-rerun",
        ]
    )
    assert args.subcommand == "direct-audit"
    assert args.model_id == "rizvandwiki/gender-classification"
    assert args.sample_size == 350
    assert args.dataset_source == "hf_fairface"
    assert args.explainability == "auto"
    assert args.force_rerun is True


def test_job_manager_single_active_and_cancel(tmp_path: Path) -> None:
    started = threading.Event()
    release = threading.Event()

    def _blocking_runner(req: DirectAuditRequest, progress_cb=None, cancel_event=None):
        started.set()
        release.wait(timeout=5)
        return _fake_outcome(tmp_path)

    mgr = DirectAuditJobManager(runner=_blocking_runner)
    job = mgr.start_job(DirectAuditRequest())
    assert started.wait(timeout=2)

    with pytest.raises(RuntimeError, match="already running"):
        mgr.start_job(DirectAuditRequest())

    cancelled = mgr.cancel_job(job.job_id)
    assert cancelled is not None
    release.set()

    deadline = time.time() + 3
    while time.time() < deadline:
        st = mgr.get_status(job.job_id)
        if st and st["status"] in ("completed", "cancelled", "failed"):
            break
        time.sleep(0.05)


def test_http_direct_audit_endpoints_and_visual_xai_guard(tmp_path: Path) -> None:
    def _fast_runner(req: DirectAuditRequest, progress_cb=None, cancel_event=None):
        if progress_cb:
            progress_cb("fetch", 20, "Mock fetch")
            progress_cb("inference", 60, "Mock inference")
        return _fake_outcome(tmp_path)

    server = ThreadingHTTPServer(("127.0.0.1", 0), StudioHTTPRequestHandler)
    server.direct_job_manager = DirectAuditJobManager(runner=_fast_runner)  # type: ignore[attr-defined]
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # 1. Start job
        req = urllib.request.Request(
            f"{base_url}/api/direct-audit/start",
            data=json.dumps(
                {"model_id": "crangana/trained-gender", "sample_size": 350}
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 202
            start_data = json.loads(resp.read().decode("utf-8"))
        job_id = start_data["job_id"]

        # 2. Poll until completed
        final_status = None
        for _ in range(40):
            with urllib.request.urlopen(
                f"{base_url}/api/direct-audit/status/{job_id}", timeout=5
            ) as resp:
                st = json.loads(resp.read().decode("utf-8"))
            if st["status"] == "completed":
                final_status = st
                break
            time.sleep(0.05)
        assert final_status is not None
        assert final_status["audit_id"]

        # 3. Path traversal guard on /api/visual-xai/
        with pytest.raises(urllib.error.HTTPError) as exc_traversal:
            urllib.request.urlopen(
                f"{base_url}/api/visual-xai/../../pyproject.toml", timeout=5
            )
        assert exc_traversal.value.code == 403

        # 4. Serve valid PNG inside visual XAI root
        xai_root = tmp_path / "xai_root"
        (xai_root / "demo").mkdir(parents=True)
        png_file = xai_root / "demo" / "map.png"
        png_file.write_bytes(b"\x89PNG\r\n\x1a\n")
        with patch("bias_aperture.ui.server._VISUAL_XAI_ROOT", xai_root):
            with urllib.request.urlopen(
                f"{base_url}/api/visual-xai/demo/map.png", timeout=5
            ) as resp:
                assert resp.status == 200
                assert resp.read().startswith(b"\x89PNG")
    finally:
        server.shutdown()
        server.server_close()


def test_job_manager_returns_deepcopy_and_attaches_audit_id_under_lock(
    tmp_path: Path,
) -> None:
    """Verify get_status deep-copies result and attach_audit_id updates under lock."""
    outcome = _fake_outcome(tmp_path)

    def _runner(req: DirectAuditRequest, progress_cb=None, cancel_event=None):
        del req, progress_cb, cancel_event
        return outcome

    mgr = DirectAuditJobManager(runner=_runner)

    def _on_complete(state, out):
        del out
        mgr.attach_audit_id(state, "audit-123")

    job = mgr.start_job(DirectAuditRequest(), on_complete=_on_complete)
    deadline = time.time() + 3
    status = None
    while time.time() < deadline:
        st = mgr.get_status(job.job_id)
        if st and st["status"] == "completed":
            status = st
            break
        time.sleep(0.02)

    assert status is not None
    assert status["audit_id"] == "audit-123"
    assert status["result"]["audit_id"] == "audit-123"
    # Mutating returned snapshot must not mutate manager state or outcome payload
    status["result"]["headline_cards"].append({"mutated": True})
    fresh = mgr.get_status(job.job_id)
    assert fresh is not None
    assert fresh["result"]["headline_cards"] == []
    assert "audit_id" not in outcome.serialized_payload
