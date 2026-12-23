"""Local HTTP server and standalone HTML Audit Studio compiler.



Implements zero-dependency Python stdlib ThreadingHTTPServer serving the

BiasAperture interactive web Audit Studio with REST endpoints for presets,

live audits, CSV inspection, and export.

"""

from __future__ import annotations

import csv
import io
import ipaddress
import json
import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from jinja2 import Environment, FileSystemLoader

from bias_aperture.pipeline import AuditPipeline
from bias_aperture.report.pdf import find_blink_browser
from bias_aperture.ui.dataset_scanner import scan_local_fairface
from bias_aperture.ui.job_manager import DirectAuditJobManager
from bias_aperture.ui.serializer import (
    load_canonical_presets,
    serialize_report_context_for_ui,
)

logger = logging.getLogger(__name__)

_CUSTOM_REPORTS_LOCK = threading.Lock()
_DIRECT_JOB_MANAGER = DirectAuditJobManager()
_VISUAL_XAI_ROOT = Path("report/visual_explainability")
_BUNDLED_FAIRFACE_CSV = "docs/research/reference_audit_records.csv"
_LEGACY_FAIRFACE_CSV = "data/processed/fairface_predictions_val.csv"


class StudioHTTPServer(ThreadingHTTPServer):
    """Threaded server that treats a browser hanging up as routine."""

    def handle_error(self, request: Any, client_address: Any) -> None:
        if isinstance(sys.exc_info()[1], ConnectionError):
            logger.debug("Client %s closed the connection early.", client_address)
            return
        super().handle_error(request, client_address)


CANONICAL_SAMPLE_CSVS: dict[str, dict[str, str]] = {
    "resnet34": {
        "filename": "reference_audit_records.csv",
        "label": "ResNet-34 (Reference)",
        "model_name": "FairFace ResNet-34 (Reference)",
    },
    "resnet50": {
        "filename": "records_resnet50.csv",
        "label": "ResNet-50",
        "model_name": "ResNet-50 (crangana/trained-gender)",
    },
    "vitb16_gc1": {
        "filename": "records_vitb16_gc1.csv",
        "label": "ViT-B/16 gc-1",
        "model_name": "ViT-B/16 gc-1 (rizvandwiki/gender-classification)",
    },
    "vitb16_gc2": {
        "filename": "records_vitb16_gc2.csv",
        "label": "ViT-B/16 gc-2",
        "model_name": "ViT-B/16 gc-2 (rizvandwiki/gender-classification-2)",
    },
    "siglip": {
        "filename": "records_siglip.csv",
        "label": "SigLIP",
        "model_name": "SigLIP (prithivMLmods/Realistic-Gender-Classification)",
    },
}

_SAMPLE_CSV_BY_FILENAME: dict[str, str] = {
    meta["filename"]: key for key, meta in CANONICAL_SAMPLE_CSVS.items()
}


def _sanitize_export_filename_stem(raw_id: str) -> str:
    """Return an ASCII header-safe filename stem free of CR/LF or quotes."""
    no_crlf = raw_id.replace("\r", "").replace("\n", "")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", no_crlf).strip("_")
    return cleaned or "audit"


def _resolve_research_dir() -> Path:
    """Locate docs/research directory from cwd or package repository root."""
    cwd_candidate = (Path.cwd() / "docs" / "research").resolve()
    if cwd_candidate.is_dir():
        return cwd_candidate
    return (Path(__file__).resolve().parents[3] / "docs" / "research").resolve()


def load_sample_csv_catalog(preview_rows: int = 25) -> dict[str, dict[str, Any]]:
    """Load allowlisted canonical sample CSV metadata and bounded offline previews."""
    research_dir = _resolve_research_dir()
    catalog: dict[str, dict[str, Any]] = {}
    for preset_key, meta in CANONICAL_SAMPLE_CSVS.items():
        filename = meta["filename"]
        csv_path = research_dir / filename
        if not csv_path.is_file():
            continue
        raw_text = csv_path.read_text(encoding="utf-8")
        lines = raw_text.splitlines()
        if not lines:
            continue
        header_row = next(csv.reader([lines[0]]), [])
        columns = [col.strip().lstrip("\ufeff") for col in header_row if col.strip()]
        non_empty_rows = [line for line in lines[1:] if line.strip()]
        preview_lines = [lines[0], *non_empty_rows[: max(1, preview_rows)]]
        catalog[preset_key] = {
            "preset": preset_key,
            "filename": filename,
            "label": meta["label"],
            "model_name": meta["model_name"],
            "url": f"./samples/{filename}",
            "total_rows": len(non_empty_rows),
            "size_bytes": csv_path.stat().st_size,
            "columns": columns,
            "preview_csv": "\n".join(preview_lines) + "\n",
        }
    return catalog


TEMPLATES_DIR = Path(__file__).parent / "templates"


STUDIO_TEMPLATE_NAME = "audit_studio.html.j2"


if not (TEMPLATES_DIR / STUDIO_TEMPLATE_NAME).is_file():  # pragma: no cover
    raise RuntimeError(
        f"Audit Studio template {STUDIO_TEMPLATE_NAME!r} is missing from "
        f"{TEMPLATES_DIR}. Restore the template before starting the studio."
    )


def build_standalone_studio_html(output_path: Path | str | None = None) -> str:
    """Render single-file standalone Audit Studio HTML with pre-embedded canonical data.



    Parameters

    ----------

    output_path : Path | str | None

        Optional destination file path (e.g. BiasAperture_Audit_Studio.html).



    Returns

    -------

    str

        Rendered offline HTML text with zero external network dependencies (R-015).

    """

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=True,
    )

    template = env.get_template(STUDIO_TEMPLATE_NAME)

    canonical_data = load_canonical_presets()

    if not canonical_data.get("presets"):
        logger.warning("No benchmark reports found; the exported Studio has no models.")

    # Pre-render initial state with default preset

    default_id = canonical_data.get("default_preset", "resnet34")

    initial_model = canonical_data.get("presets", {}).get(default_id, {})

    rendered = template.render(
        mode="standalone",
        canonical_presets=canonical_data.get("presets", {}),
        pareto_points=canonical_data.get("pareto_points", []),
        sample_csv_catalog=load_sample_csv_catalog(),
        default_preset=default_id,
        initial_model=initial_model,
        has_blink=bool(find_blink_browser()),
    )

    clean_html = "\n".join(line.rstrip() for line in rendered.splitlines()) + "\n"

    if output_path is not None:
        out = Path(output_path).resolve()

        out.parent.mkdir(parents=True, exist_ok=True)

        out.write_text(clean_html, encoding="utf-8")

        logger.info(
            "Compiled standalone zero-Python Audit Studio to %s (%d bytes)",
            out,
            len(clean_html),
        )

    return clean_html


class StudioHTTPRequestHandler(BaseHTTPRequestHandler):
    """Zero-dependency HTTP request handler for the interactive Audit Studio server."""

    server_version = "BiasApertureStudio/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        """Format request logs cleanly via bias_aperture logger."""

        logger.debug(
            "%s - - [%s] %s",
            self.address_string(),
            self.log_date_time_string(),
            format % args,
        )

    def _send_json(self, data: Any, status: int = 200) -> None:

        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")

        try:
            self.send_response(status)

            self.send_header("Content-Type", "application/json; charset=utf-8")

            self.send_header("Content-Length", str(len(body)))

            self.end_headers()

            self.wfile.write(body)
        except ConnectionError:
            # Caught here so that request handlers do not log it as a failed audit.
            logger.debug("Client %s closed the connection early.", self.client_address)
            self.close_connection = True

    def _send_error_json(self, message: str, status: int = 400) -> None:

        self._send_json({"error": message, "status": status}, status=status)

    def _reject_unread_body(self, message: str, status: int) -> None:
        """Send an error before the body is read, so that the client receives it.

        Closing a socket that holds unread data resets it, and the browser then
        shows a network failure instead of the message.
        """
        self._send_error_json(message, status)
        self.close_connection = True
        deadline = time.monotonic() + 2
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(1)
            while time.monotonic() < deadline and self.connection.recv(65536):
                pass
        except OSError:
            pass

    def do_GET(self) -> None:

        if not self._same_origin():
            self._send_error_json("Cross-origin requests are not permitted.", 403)
            return

        parsed = urlparse(self.path)

        path = parsed.path.rstrip("/")

        if path in ("", "/index.html"):
            env = Environment(
                loader=FileSystemLoader(str(TEMPLATES_DIR)),
                autoescape=True,
            )

            template = env.get_template(STUDIO_TEMPLATE_NAME)

            canonical_data = load_canonical_presets()

            default_id = canonical_data.get("default_preset", "resnet34")

            initial_model = canonical_data.get("presets", {}).get(default_id, {})

            html = template.render(
                mode="connected_server",
                canonical_presets=canonical_data.get("presets", {}),
                pareto_points=canonical_data.get("pareto_points", []),
                sample_csv_catalog=load_sample_csv_catalog(),
                default_preset=default_id,
                initial_model=initial_model,
                has_blink=bool(find_blink_browser()),
            )

            body = html.encode("utf-8")

            self.send_response(HTTPStatus.OK)

            self.send_header("Content-Type", "text/html; charset=utf-8")

            self.send_header("Content-Length", str(len(body)))

            self.end_headers()

            self.wfile.write(body)

            return

        if path == "/api/status":
            self._send_json(
                {
                    "status": "ok",
                    "mode": "connected_server",
                    "has_blink": bool(find_blink_browser()),
                    "version": "1.0.0",
                }
            )

            return

        if path == "/api/presets":
            self._send_json(load_canonical_presets())

            return

        if path == "/api/dataset-status":
            self._send_json(scan_local_fairface())

            return

        if path.startswith("/api/direct-audit/status/"):
            job_id = path.removeprefix("/api/direct-audit/status/").strip("/")
            manager = self._get_job_manager()
            job_status = manager.get_status(job_id)
            if job_status is None:
                self._send_error_json(f"Unknown job ID: {job_id}", status=404)
                return
            self._send_json(job_status)
            return

        if path.startswith("/api/visual-xai/"):
            rel_path = unquote(path.removeprefix("/api/visual-xai/")).lstrip("/")
            self._serve_visual_xai_file(rel_path)
            return

        if path.startswith("/samples/"):
            filename = path.removeprefix("/samples/")
            self._serve_sample_csv(filename)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def do_POST(self) -> None:

        if not self._same_origin():
            self._reject_unread_body("Cross-origin requests are not permitted.", 403)
            return
        if self.headers.get_content_type() != "application/json":
            self._reject_unread_body("Content-Type must be application/json.", 415)
            return

        parsed = urlparse(self.path)

        path = parsed.path.rstrip("/")

        raw_len = self.headers.get("Content-Length", "0")
        try:
            content_length = int(raw_len)
        except (TypeError, ValueError):
            self._reject_unread_body("Invalid Content-Length header.", status=400)
            return
        if content_length < 0:
            self._reject_unread_body("Invalid Content-Length header.", status=400)
            return
        if content_length > 64 * 1024 * 1024:
            self._reject_unread_body(
                "Request payload exceeds 64 MiB limit.", status=413
            )
            return

        raw_body = self.rfile.read(content_length)

        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}

        except Exception as exc:
            self._send_error_json(f"Invalid JSON payload: {exc}", status=400)

            return

        if not isinstance(payload, dict):
            self._send_error_json("JSON payload must be an object.")
            return

        if path == "/api/inspect-csv":
            self._handle_inspect_csv(payload)

            return

        if path == "/api/audit":
            self._handle_audit(payload)

            return

        if path == "/api/export":
            self._handle_export(payload)

            return

        if path == "/api/direct-audit/start":
            self._handle_direct_audit_start(payload)
            return

        if path.startswith("/api/direct-audit/cancel/"):
            job_id = path.removeprefix("/api/direct-audit/cancel/").strip("/")
            manager = self._get_job_manager()
            job_status = manager.cancel_job(job_id)
            if job_status is None:
                self._send_error_json(f"Unknown job ID: {job_id}", status=404)
                return
            self._send_json(job_status)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "POST endpoint not found")

    @staticmethod
    def _is_loopback_host(hostname: str | None) -> bool:
        if not hostname:
            return False
        if hostname == "localhost":
            return True
        try:
            return ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            return False

    def _same_origin(self) -> bool:
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        host_header = self.headers.get("Host")
        if host_header:
            parsed_host = urlparse(f"http://{host_header}")
            if not self._is_loopback_host(parsed_host.hostname):
                return False
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        return (
            self._is_loopback_host(parsed.hostname)
            and parsed.scheme == "http"
            and (not host_header or parsed.netloc == host_header)
        )

    def _handle_inspect_csv(self, payload: dict[str, Any]) -> None:
        """Inspect column headers and sample count from a CSV path or text."""

        content_text = payload.get("content")

        headers: list[str] = []

        row_count = 0

        try:
            if not isinstance(content_text, str) or not content_text.strip():
                self._send_error_json("CSV content must be supplied.")
                return

            rows = csv.reader(io.StringIO(content_text, newline=""), strict=True)
            headers = [h.strip().lstrip("\ufeff") for h in next(rows, [])]
            row_count = sum(1 for row in rows if row)

            def _detect_col(exact: str, token_pattern: str) -> str | None:
                lowered = {h.lower(): h for h in headers}
                if exact in lowered:
                    return lowered[exact]
                rx = re.compile(token_pattern, re.IGNORECASE)
                return next((h for h in headers if rx.search(h)), None)

            self._send_json(
                {
                    "headers": headers,
                    "row_count": row_count,
                    "detected_axes": {
                        "race": _detect_col("race", r"(?:^|[_\s-])race(?:$|[_\s-])"),
                        "gender": _detect_col(
                            "gender", r"(?:^|[_\s-])gender(?:$|[_\s-])"
                        ),
                        "age": _detect_col("age", r"(?:^|[_\s-])age(?:$|[_\s-])"),
                        "true_label": _detect_col(
                            "true_label", r"(?:^|[_\s-])true(?:$|[_\s-])"
                        ),
                        "predicted_label": _detect_col(
                            "predicted_label", r"(?:^|[_\s-])pred"
                        ),
                    },
                }
            )

        except Exception as exc:
            self._send_error_json(f"Failed to inspect CSV: {exc}", status=500)

    def _handle_audit(self, payload: dict[str, Any]) -> None:
        """Execute AuditPipeline.run() on demand and return serialized UI payload."""

        predictions_file = payload.get("predictions_file")

        csv_content = payload.get("csv_content")

        protected_attr = payload.get("protected_attr", "race")

        backend = payload.get("backend", "dual")

        raw_resamples = payload.get("bca_resamples", 1000)
        if raw_resamples is None or isinstance(raw_resamples, bool):
            self._send_error_json(
                "Invalid 'bca_resamples': must be an integer >= 1000.", status=400
            )
            return
        try:
            bca_resamples = max(1000, int(raw_resamples))
        except (TypeError, ValueError):
            self._send_error_json(
                "Invalid 'bca_resamples': must be an integer >= 1000.", status=400
            )
            return

        dataset = payload.get("dataset", "custom" if csv_content else "fairface")

        model_name = payload.get("model_name", "Custom Audited Model")

        explain = bool(payload.get("explain", True))

        temp_file: Path | None = None

        try:
            if csv_content:
                # Save uploaded text to temporary CSV file

                file_type = payload.get("file_type", "csv")
                if file_type not in ("csv", "json"):
                    self._send_error_json("Unsupported upload format.")
                    return
                fd, tmp_path_str = tempfile.mkstemp(
                    suffix=f".{file_type}", prefix="bias_audit_upload_"
                )

                os.write(fd, csv_content.encode("utf-8"))

                os.close(fd)

                temp_file = Path(tmp_path_str)

                target_path = temp_file

            elif predictions_file:
                if predictions_file not in (
                    _BUNDLED_FAIRFACE_CSV,
                    _LEGACY_FAIRFACE_CSV,
                ):
                    self._send_error_json(
                        "Arbitrary predictions_file paths are not permitted."
                    )
                    return
                cwd_root = Path.cwd().resolve()
                pkg_root = Path(__file__).resolve().parents[3]
                repo_root = cwd_root if (cwd_root / "data").is_dir() else pkg_root
                if (
                    predictions_file == _LEGACY_FAIRFACE_CSV
                    and not (repo_root / _LEGACY_FAIRFACE_CSV).is_file()
                ):
                    predictions_file = _BUNDLED_FAIRFACE_CSV
                target_path = (repo_root / predictions_file).resolve()

                if not target_path.is_file():
                    self._send_error_json(f"File not found: {predictions_file}")

                    return

            else:
                self._send_error_json(
                    "Either predictions_file or csv_content is required."
                )

                return

            logger.info(
                "UI Server executing live audit on %s (axis: %s, backend: %s)...",
                target_path,
                protected_attr,
                backend,
            )

            # Generate a temporary HTML report to capture complete, lossless context

            # (including cohort_counts, confusion matrices, and surrogate attributions)

            temp_rep_fd, temp_rep_str = tempfile.mkstemp(
                suffix=".html", prefix="bias_audit_ui_report_"
            )

            os.close(temp_rep_fd)

            temp_rep_path = Path(temp_rep_str)

            pipeline = AuditPipeline()

            uses_legacy_fairface_columns = (
                not csv_content and predictions_file == _LEGACY_FAIRFACE_CSV
            )
            true_label_col = payload.get("true_label_col") or (
                "true_gender" if uses_legacy_fairface_columns else "true_label"
            )
            predicted_label_col = payload.get("predicted_label_col") or (
                "predicted_gender"
                if uses_legacy_fairface_columns
                else "predicted_label"
            )
            race_col = payload.get("race_col") or "race"
            gender_col = payload.get("gender_col") or "gender"
            age_col = payload.get("age_col") or "age"
            explainability = payload.get("explainability", "shap")
            gradcam_sample_size = int(payload.get("gradcam_sample_size", 100))
            raw_img_dir = payload.get("gradcam_image_dir")
            gradcam_image_dir = Path(raw_img_dir) if raw_img_dir else None
            gradcam_model_name = payload.get("gradcam_model_name")

            result = pipeline.run(
                predictions_file=target_path,
                protected_attr=protected_attr,
                true_label_col=true_label_col,
                predicted_label_col=predicted_label_col,
                race_col=race_col,
                gender_col=gender_col,
                age_col=age_col,
                backend=backend,
                bca_resamples=bca_resamples,
                dataset=dataset,
                dataset_name={
                    "fairface": "FairFace Benchmark Dataset",
                    "custom": "Custom Dataset",
                }.get(dataset, dataset),
                model_name=model_name,
                explain=explain,
                explainability=explainability,
                gradcam_sample_size=gradcam_sample_size,
                gradcam_image_dir=gradcam_image_dir,
                gradcam_model_name=gradcam_model_name,
                output_report=temp_rep_path,
            )

            if not result.records_ingested or not result.report_path:
                temp_rep_path.unlink(missing_ok=True)
                self._send_error_json("Audit produced no valid report.")
                return

            from bias_aperture.report.reconciliation_extraction import (
                extract_metrics_and_context_from_html,
            )

            context = extract_metrics_and_context_from_html(temp_rep_path)

            try:
                temp_rep_path.unlink(missing_ok=True)

            except OSError:
                pass

            result_vex_paths = getattr(result, "visual_explainability_paths", ())
            result_vex_meta = getattr(result, "visual_explainability_metadata", ())
            if (
                context is not None
                and result_vex_paths
                and not context.visual_explainability_paths
            ):
                context = replace(
                    context,
                    visual_explainability_paths=result_vex_paths,
                    visual_explainability_metadata=result_vex_meta,
                )
            elif (
                context is not None
                and result_vex_meta
                and not context.visual_explainability_metadata
            ):
                context = replace(
                    context,
                    visual_explainability_metadata=result_vex_meta,
                )

            if context is None:
                from bias_aperture.report.generator import ReportContext

                context = ReportContext(
                    metrics=result.metrics,
                    model_name=model_name,
                    dataset_name="FairFace Benchmark Dataset"
                    if dataset == "fairface"
                    else "Custom Benchmark Dataset",
                    protected_axis=protected_attr,
                    total_subjects=result.records_ingested,
                    backend=backend,
                    backend_status=(
                        f"Executed via local Audit Studio with "
                        f"{result.divergence_count} backend discrepancies."
                    ),
                    visual_explainability_paths=result_vex_paths,
                    visual_explainability_metadata=result_vex_meta,
                )

            serialized = serialize_report_context_for_ui(
                context,
                cli_args={
                    "predictions_file": payload.get(
                        "upload_name", "uploaded_predictions"
                    )
                    if csv_content
                    else str(target_path),
                    "protected_attr": protected_attr,
                    "backend": backend,
                    "bca_resamples": bca_resamples,
                    "dataset": dataset,
                    "model_name": model_name,
                    "true_label_col": true_label_col,
                    "predicted_label_col": predicted_label_col,
                    "race_col": race_col,
                    "gender_col": gender_col,
                    "age_col": age_col,
                    "explainability": explainability,
                    "gradcam_sample_size": gradcam_sample_size,
                    **(
                        {"gradcam_image_dir": str(gradcam_image_dir)}
                        if gradcam_image_dir is not None
                        else {}
                    ),
                    **(
                        {"gradcam_model_name": gradcam_model_name}
                        if gradcam_model_name
                        else {}
                    ),
                },
            )
            serialized["audit_summary"] = {
                "records_ingested": getattr(result, "records_ingested", 0),
                "validation_warnings": getattr(result, "validation_warnings", 0),
                "divergence_count": getattr(result, "divergence_count", 0),
            }

            audit_id = uuid.uuid4().hex
            with _CUSTOM_REPORTS_LOCK:
                reports = getattr(self.server, "custom_audit_contexts", {})
                reports[audit_id] = context
                while len(reports) > 20:
                    reports.pop(next(iter(reports)))
                self.server.custom_audit_contexts = reports
            serialized["audit_id"] = audit_id

            # Extract headline metrics for Pareto update
            cards_by_label = {
                c["label"]: c["value"] for c in serialized["headline_cards"]
            }
            dir_val = cards_by_label.get("DIR")
            eod_val = cards_by_label.get("EOD")
            dpd_val = cards_by_label.get("DPD")
            eop_val = cards_by_label.get("EOP")

            try:
                params_m = float(payload.get("params_m") or 0.0)
            except (TypeError, ValueError):
                params_m = 0.0

            serialized["pareto_update"] = {
                "model_id": "custom",
                "short_name": "Active Run",
                "model_name": model_name,
                "architecture": serialized.get("metadata", {}).get(
                    "architecture", "Evaluated Model"
                ),
                "params_m": params_m,
                "dir": dir_val,
                "eod": eod_val,
                "dpd": dpd_val,
                "eop": eop_val,
                "in_target_quadrant": (dir_val is not None and dir_val >= 0.80)
                and (eod_val is not None and eod_val <= 0.10),
                "status": serialized["exec_summary"].get("worst_status", "WARN"),
            }

            self._send_json(serialized)

        except Exception as exc:
            logger.exception("Error executing live audit: %s", exc)

            self._send_error_json(f"Audit failed: {exc}", status=500)

        finally:
            if temp_file and temp_file.is_file():
                try:
                    temp_file.unlink()

                except OSError:
                    pass

    def _handle_export(self, payload: dict[str, Any]) -> None:
        """Export standalone HTML or companion A4 PDF."""

        model_id = payload.get("model_id")

        export_format = payload.get("format", "html").lower()

        try:
            if not isinstance(model_id, str):
                self._send_error_json("Invalid preset model ID.", status=400)

                return

            canonical_data = load_canonical_presets()

            presets = canonical_data.get("presets", {})

            model_data = presets.get(model_id)

            with _CUSTOM_REPORTS_LOCK:
                custom_context = getattr(self.server, "custom_audit_contexts", {}).get(
                    payload.get("audit_id")
                )

            if model_id == "custom" and custom_context:
                safe_model_id = "custom"
            else:
                canonical_key = next(
                    (
                        key
                        for key in presets
                        if isinstance(key, str) and key == model_id
                    ),
                    None,
                )
                if not model_data or canonical_key is None:
                    self._send_error_json(f"Unknown preset model ID: {model_id}")

                    return
                safe_model_id = _sanitize_export_filename_stem(canonical_key)

            from bias_aperture.report.reconciliation_extraction import (
                extract_metrics_and_context_from_html,
            )

            report_filename = f"audit_report_val_{safe_model_id}_race.html"

            report_dir = Path(__file__).resolve().parents[3] / "report"
            report_path = report_dir / report_filename

            if not report_path.is_file():
                # Fallback mapping

                mapping = {
                    "resnet34": "audit_report_val_resnet_race.html",
                    "resnet50": "audit_report_val_resnet50_race.html",
                    "vitb16_gc1": "audit_report_val_mobilenet_race.html",
                    "vitb16_gc2": "audit_report_val_vit_race.html",
                    "siglip": "audit_report_val_siglip_race.html",
                }

                report_path = report_dir / mapping.get(
                    safe_model_id, "audit_report_val_resnet_race.html"
                )

            context = (
                custom_context
                if safe_model_id == "custom"
                else extract_metrics_and_context_from_html(report_path)
            )

            if not context:
                self._send_error_json(
                    f"Failed to extract context for export from {report_path}"
                )

                return

            if export_format == "pdf":
                from bias_aperture.report.pdf import PDFReportGenerator

                with tempfile.NamedTemporaryFile(
                    suffix=".pdf", delete=False
                ) as tmp_pdf:
                    tmp_pdf_path = Path(tmp_pdf.name)

                try:
                    pdf_gen = PDFReportGenerator()

                    saved = pdf_gen.save(context, tmp_pdf_path, keep_html=False)

                    pdf_bytes = saved.read_bytes()

                    self.send_response(HTTPStatus.OK)

                    self.send_header("Content-Type", "application/pdf")

                    pdf_disposition = (
                        f'attachment; filename="BiasAperture_{safe_model_id}_audit.pdf"'
                    )
                    self.send_header("Content-Disposition", pdf_disposition)

                    self.send_header("Content-Length", str(len(pdf_bytes)))

                    self.end_headers()

                    self.wfile.write(pdf_bytes)

                    return

                finally:
                    if tmp_pdf_path.is_file():
                        tmp_pdf_path.unlink()

            else:
                from bias_aperture.report.generator import HTMLReportGenerator

                html_gen = HTMLReportGenerator()

                html_text = html_gen.generate(context)

                body = html_text.encode("utf-8")

                self.send_response(HTTPStatus.OK)

                self.send_header("Content-Type", "text/html; charset=utf-8")

                html_disposition = (
                    f'attachment; filename="BiasAperture_{safe_model_id}_audit.html"'
                )
                self.send_header("Content-Disposition", html_disposition)

                self.send_header("Content-Length", str(len(body)))

                self.end_headers()

                self.wfile.write(body)

        except ConnectionError:
            raise  # The browser left; StudioHTTPServer.handle_error covers it.

        except Exception as exc:
            logger.exception("Export failed: %s", exc)

            self._send_error_json(f"Export failed: {exc}", status=500)

    def _get_job_manager(self) -> DirectAuditJobManager:
        manager = getattr(self.server, "direct_job_manager", None)
        if manager is None:
            manager = _DIRECT_JOB_MANAGER
            self.server.direct_job_manager = manager
        return manager

    def _serve_visual_xai_file(self, rel_path: str) -> None:
        if not rel_path or ".." in Path(rel_path).parts:
            self._send_error_json("Invalid visual XAI path.", status=403)
            return
        root = _VISUAL_XAI_ROOT.resolve()
        candidate = (root / rel_path).resolve()
        if not candidate.is_relative_to(root):
            self._send_error_json("Access denied outside visual XAI root.", status=403)
            return
        if not candidate.is_file() or candidate.suffix.lower() not in (
            ".png",
            ".jpg",
            ".jpeg",
        ):
            self._send_error_json("Visual XAI artifact not found.", status=404)
            return
        body = candidate.read_bytes()
        content_type = (
            "image/png" if candidate.suffix.lower() == ".png" else "image/jpeg"
        )
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_sample_csv(self, filename: str) -> None:
        """Serve an allowlisted canonical sample CSV from docs/research/."""
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            self._send_error_json("Sample CSV not found.", status=404)
            return
        if filename not in _SAMPLE_CSV_BY_FILENAME:
            self._send_error_json("Sample CSV not found.", status=404)
            return
        csv_path = (_resolve_research_dir() / filename).resolve()
        if not csv_path.is_file():
            self._send_error_json("Sample CSV file missing on disk.", status=404)
            return
        body = csv_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'inline; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_direct_audit_start(self, payload: dict[str, Any]) -> None:
        """Start an async direct dataset -> inference -> audit background job."""
        from bias_aperture.direct_runner import DirectAuditRequest

        model_id = str(payload.get("model_id") or "").strip()
        if not model_id:
            self._send_error_json("model_id is required.")
            return

        try:
            raw_sample = payload.get("sample_size", 700)
            sample_size = int(raw_sample) if raw_sample is not None else 700
            bca_resamples = int(payload.get("bca_resamples", 1000))
            visual_xai_samples = int(payload.get("visual_xai_samples", 14))
        except (TypeError, ValueError):
            self._send_error_json("Numeric parameters must be valid integers.")
            return

        if bca_resamples < 1000:
            self._send_error_json("bca_resamples must be >= 1000.")
            return
        if sample_size < 1:
            self._send_error_json("sample_size must be >= 1.")
            return

        dataset_source = str(payload.get("dataset_source") or "auto").strip().lower()
        if dataset_source not in ("auto", "local", "hf_fairface", "public_url"):
            self._send_error_json(f"Unsupported dataset_source: {dataset_source!r}")
            return

        visual_xai = str(payload.get("visual_xai") or "auto").strip().lower()
        if visual_xai not in (
            "none",
            "shap",
            "auto",
            "gradcam",
            "occlusion",
            "gmar",
            "contrastive",
            "eigencam",
        ):
            self._send_error_json(f"Unsupported visual_xai mode: {visual_xai!r}")
            return

        protected_attr = str(payload.get("protected_attr") or "race").strip()
        backend = str(payload.get("backend") or "dual").strip()
        dataset_url = str(payload.get("dataset_url") or "").strip() or None
        model_name = str(payload.get("model_name") or "").strip() or None
        force_rerun = bool(payload.get("force_rerun", False))

        request = DirectAuditRequest(
            model_id=model_id,
            model_name=model_name,
            dataset_source=dataset_source,
            dataset_url=dataset_url,
            sample_size=sample_size,
            protected_attr=protected_attr,
            backend=backend,
            bca_resamples=bca_resamples,
            visual_xai=visual_xai,
            visual_xai_samples=max(1, min(100, visual_xai_samples)),
            force_rerun=force_rerun,
        )

        manager = self._get_job_manager()

        def _register_context(state: Any, outcome: Any) -> None:
            audit_id = uuid.uuid4().hex
            with _CUSTOM_REPORTS_LOCK:
                reports = getattr(self.server, "custom_audit_contexts", {})
                reports[audit_id] = outcome.report_context
                while len(reports) > 20:
                    reports.pop(next(iter(reports)))
                self.server.custom_audit_contexts = reports
            manager.attach_audit_id(state, audit_id)

        try:
            job_state = manager.start_job(request, on_complete=_register_context)
        except RuntimeError as exc:
            self._send_error_json(str(exc), status=409)
            return

        self._send_json(
            {
                "job_id": job_state.job_id,
                "status": job_state.status,
                "stage": job_state.stage,
                "progress_pct": job_state.progress_pct,
                "message": job_state.message,
            },
            status=202,
        )


def run_ui_server(
    host: str = "127.0.0.1",
    port: int = 8501,
    open_browser: bool = True,
) -> int:
    """Start local ThreadingHTTPServer and optionally launch default web browser.



    Parameters

    ----------

    host : str

        Host network interface to bind (default: 127.0.0.1).

    port : int

        Initial port to attempt binding (default: 8501).

    open_browser : bool

        Whether to automatically open the default web browser.



    Returns

    -------

    int

        Process exit code (0 on clean shutdown).

    """

    server: ThreadingHTTPServer | None = None

    target_port = port

    # Self-healing port binding: attempt port up to 10 increments

    for p in range(target_port, target_port + 10):
        try:
            server = StudioHTTPServer((host, p), StudioHTTPRequestHandler)

            target_port = p

            break

        except OSError as exc:
            logger.debug("Port %d busy (%s), trying %d...", p, exc, p + 1)

    if server is None:
        logger.error("Could not bind to any port in range %d-%d.", port, port + 9)

        return 1

    url = f"http://{host}:{target_port}"

    print("=" * 66)

    print(" BiasAperture — Interactive Demographic Bias Audit Studio")

    print("=" * 66)

    print(f" Local Web Server: {url}")

    print(" Press Ctrl+C in this terminal to stop the server.")

    print("=" * 66)

    if open_browser:

        def _open() -> None:

            time.sleep(0.4)

            webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    try:
        server.serve_forever()

    except KeyboardInterrupt:
        print("\nStopping BiasAperture Audit Studio server...")

    finally:
        server.server_close()

        print("Server stopped cleanly.")

    return 0


# Backwards-compatibility aliases
CockpitHTTPRequestHandler = StudioHTTPRequestHandler
build_standalone_cockpit_html = build_standalone_studio_html
