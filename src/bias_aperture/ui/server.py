"""Local HTTP server and standalone HTML Audit Studio compiler.



Implements zero-dependency Python stdlib ThreadingHTTPServer serving the

BiasAperture interactive web Audit Studio with REST endpoints for presets,

live audits, ITA colorimetry, and export.

"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader

from bias_aperture.explainability import classify_ita, compute_ita, render_spatial_svg
from bias_aperture.pipeline import AuditPipeline
from bias_aperture.report.pdf import find_blink_browser
from bias_aperture.ui.serializer import (
    load_canonical_presets,
    serialize_report_context_for_ui,
)

logger = logging.getLogger(__name__)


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

    # Pre-render initial state with default preset

    default_id = canonical_data.get("default_preset", "resnet34")

    initial_model = canonical_data.get("presets", {}).get(default_id, {})

    rendered = template.render(
        mode="standalone",
        canonical_presets=canonical_data.get("presets", {}),
        pareto_points=canonical_data.get("pareto_points", []),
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


class StudioHTTPRequestHandler(SimpleHTTPRequestHandler):
    """Zero-dependency HTTP request handler for the BiasAperture GUI."""

    server_version = "BiasApertureStudio/1.0"
    _last_custom_context: Any = None
    _last_custom_report_path: Path | None = None
    _last_custom_model_id: str = "custom"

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

        self.send_response(status)

        self.send_header("Content-Type", "application/json; charset=utf-8")

        self.send_header("Content-Length", str(len(body)))

        self.send_header("Access-Control-Allow-Origin", "*")

        self.end_headers()

        self.wfile.write(body)

    def _send_error_json(self, message: str, status: int = 400) -> None:

        self._send_json({"error": message, "status": status}, status=status)

    def do_GET(self) -> None:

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

        if path.startswith("/report/"):
            rel_name = path[len("/report/"):].lstrip("/")
            report_root = Path("report").resolve()
            file_path = (report_root / rel_name).resolve()
            if file_path.is_file() and report_root in file_path.parents:
                content_type = (
                    "application/pdf"
                    if file_path.suffix.lower() == ".pdf"
                    else "text/html; charset=utf-8"
                )
                data = file_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def do_POST(self) -> None:

        parsed = urlparse(self.path)

        path = parsed.path.rstrip("/")

        content_length = int(self.headers.get("Content-Length", 0))

        raw_body = self.rfile.read(content_length)

        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}

        except Exception as exc:
            self._send_error_json(f"Invalid JSON payload: {exc}", status=400)

            return

        if path == "/api/inspect-csv":
            self._handle_inspect_csv(payload)

            return

        if path == "/api/audit":
            self._handle_audit(payload)

            return

        if path == "/api/ita":
            self._handle_ita(payload)

            return

        if path == "/api/export":
            self._handle_export(payload)

            return

        self.send_error(HTTPStatus.NOT_FOUND, "POST endpoint not found")

    def _handle_inspect_csv(self, payload: dict[str, Any]) -> None:
        """Inspect column headers and sample count from a CSV path or text."""

        file_path_str = payload.get("file_path")

        content_text = payload.get("content")

        headers: list[str] = []

        row_count = 0

        try:
            if file_path_str:
                path = Path(file_path_str).resolve()

                if not path.is_file():
                    self._send_error_json(f"File not found: {file_path_str}")

                    return

                with open(path, encoding="utf-8") as f:
                    first = f.readline().strip()

                    headers = [h.strip() for h in first.split(",") if h.strip()]

                    row_count = sum(1 for _ in f)

            elif content_text:
                lines = content_text.strip().splitlines()

                if lines:
                    headers = [h.strip() for h in lines[0].split(",") if h.strip()]

                    row_count = len(lines) - 1

            else:
                self._send_error_json(
                    "Either 'file_path' or 'content' must be supplied."
                )

                return

            self._send_json(
                {
                    "headers": headers,
                    "row_count": row_count,
                    "detected_axes": {
                        "race": next(
                            (h for h in headers if "race" in h.lower()), "race"
                        ),
                        "gender": next(
                            (h for h in headers if "gender" in h.lower()), "gender"
                        ),
                        "age": next((h for h in headers if "age" in h.lower()), "age"),
                        "true_label": next(
                            (h for h in headers if "true" in h.lower()), "true_label"
                        ),
                        "predicted_label": next(
                            (h for h in headers if "pred" in h.lower()),
                            "predicted_label",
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

        bca_resamples = max(1000, int(payload.get("bca_resamples", 1000)))

        dataset = payload.get("dataset", "fairface")

        model_name = payload.get("model_name", "Custom Audited Model")

        explain = bool(payload.get("explain", True))

        temp_file: Path | None = None

        try:
            if csv_content:
                # Save uploaded text to temporary CSV file

                fd, tmp_path_str = tempfile.mkstemp(
                    suffix=".csv", prefix="bias_audit_upload_"
                )

                os.write(fd, csv_content.encode("utf-8"))

                os.close(fd)

                temp_file = Path(tmp_path_str)

                target_path = temp_file

            elif predictions_file:
                target_path = Path(predictions_file).resolve()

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

            # Persist the actual compliance report directly into the report/ directory
            import re

            report_dir = Path("report")
            report_dir.mkdir(parents=True, exist_ok=True)
            safe_model = re.sub(r"[^\w\-]", "_", model_name.strip().lower())
            if not safe_model or safe_model == "custom_audited_model":
                safe_model = "custom"
            persistent_report_path = (
                report_dir / f"audit_report_{safe_model}_{protected_attr}.html"
            ).resolve()

            pipeline = AuditPipeline()

            result = pipeline.run(
                predictions_file=target_path,
                protected_attr=protected_attr,
                backend=backend,
                bca_resamples=bca_resamples,
                dataset=dataset,
                model_name=model_name,
                explain=explain,
                output_report=persistent_report_path,
            )

            from bias_aperture.report.reconciliation_extraction import (
                extract_metrics_and_context_from_html,
            )

            context = extract_metrics_and_context_from_html(persistent_report_path)

            # Preserve active custom context and report path for UI exports and download
            StudioHTTPRequestHandler._last_custom_context = context
            StudioHTTPRequestHandler._last_custom_report_path = persistent_report_path
            StudioHTTPRequestHandler._last_custom_model_id = "custom"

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
                )

            serialized = serialize_report_context_for_ui(
                context,
                cli_args={
                    "predictions_file": str(target_path),
                    "protected_attr": protected_attr,
                    "backend": backend,
                    "bca_resamples": bca_resamples,
                    "dataset": dataset,
                    "model_name": model_name,
                },
            )

            # Extract DIR and EOD for Pareto update

            dir_val = next(
                (
                    c["value"]
                    for c in serialized["headline_cards"]
                    if c["label"] == "DIR"
                ),
                None,
            )

            eod_val = next(
                (
                    c["value"]
                    for c in serialized["headline_cards"]
                    if c["label"] == "EOD"
                ),
                None,
            )

            serialized["pareto_update"] = {
                "model_id": "custom_run",
                "short_name": "Active Run",
                "model_name": model_name,
                "architecture": "Evaluated Model",
                "params_m": 0.0,
                "dir": dir_val,
                "eod": eod_val,
                "in_target_quadrant": (dir_val is not None and dir_val >= 0.80)
                and (eod_val is not None and eod_val <= 0.10),
                "status": serialized["exec_summary"].get("worst_status", "WARN"),
            }

            serialized["saved_report"] = {
                "path": str(persistent_report_path.as_posix()),
                "filename": persistent_report_path.name,
                "url": f"/report/{persistent_report_path.name}",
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

    def _handle_ita(self, payload: dict[str, Any]) -> None:
        """Compute Individual Typology Angle (ITA) and spatial preview."""

        rgb = payload.get("rgb")

        l_star = payload.get("l_star")

        b_star = payload.get("b_star")

        try:
            if rgb is not None:
                patch = [float(v) for v in rgb]

                ita_val = compute_ita(patch)

            elif l_star is not None and b_star is not None:
                ita_val = compute_ita(float(l_star), float(b_star))

            else:
                self._send_error_json(
                    "Provide either 'rgb' [r, g, b] or 'l_star' and 'b_star'."
                )

                return

            category = classify_ita(ita_val)

            # Generate sample 12x12 spatial heatmap SVG

            import numpy as np

            grid = np.linspace(-1.0, 1.0, 144).reshape((12, 12))

            svg = render_spatial_svg(grid, ita_value=ita_val, ita_category=category)

            self._send_json(
                {
                    "ita_degrees": round(ita_val, 2),
                    "fitzpatrick_category": category,
                    "spatial_svg": svg,
                }
            )

        except Exception as exc:
            self._send_error_json(f"ITA computation error: {exc}", status=500)

    def _handle_export(self, payload: dict[str, Any]) -> None:
        """Export standalone HTML or companion A4 PDF for canonical or custom audits."""

        model_id = payload.get("model_id", "custom")
        export_format = payload.get("format", "html").lower()

        try:
            context = None
            report_path: Path | None = None

            if model_id in ("custom", "custom_run", "active_run") or (
                StudioHTTPRequestHandler._last_custom_context is not None
                and model_id == StudioHTTPRequestHandler._last_custom_model_id
            ):
                if StudioHTTPRequestHandler._last_custom_context is not None:
                    context = StudioHTTPRequestHandler._last_custom_context
                    report_path = StudioHTTPRequestHandler._last_custom_report_path
                else:
                    self._send_error_json(
                        "No custom audit has been executed yet in this session. Run an audit first."
                    )
                    return
            else:
                canonical_data = load_canonical_presets()
                model_data = canonical_data.get("presets", {}).get(model_id)

                if not model_data:
                    # Fallback to last custom context if available
                    if StudioHTTPRequestHandler._last_custom_context is not None:
                        context = StudioHTTPRequestHandler._last_custom_context
                        report_path = StudioHTTPRequestHandler._last_custom_report_path
                    else:
                        self._send_error_json(f"Unknown preset model ID: {model_id}")
                        return
                else:
                    from bias_aperture.report.reconciliation_extraction import (
                        extract_metrics_and_context_from_html,
                    )

                    report_filename = f"audit_report_val_{model_id}_race.html"
                    report_path = Path("report") / report_filename

                    if not report_path.is_file():
                        mapping = {
                            "resnet34": "audit_report_val_resnet_race.html",
                            "resnet50": "audit_report_val_resnet50_race.html",
                            "vitb16_gc1": "audit_report_val_mobilenet_race.html",
                            "vitb16_gc2": "audit_report_val_vit_race.html",
                            "siglip": "audit_report_val_siglip_race.html",
                        }
                        report_path = Path("report") / mapping.get(
                            model_id, "audit_report_val_resnet_race.html"
                        )

                    context = extract_metrics_and_context_from_html(report_path)

            if not context:
                self._send_error_json(
                    f"Failed to extract context for export from {report_path}"
                )
                return

            if export_format == "pdf":
                from bias_aperture.report.pdf import PDFReportGenerator

                # Ensure PDF is also persisted in the report/ folder
                report_dir = Path("report")
                report_dir.mkdir(parents=True, exist_ok=True)
                pdf_target = report_dir / f"audit_report_{model_id}.pdf"

                pdf_gen = PDFReportGenerator()
                saved = pdf_gen.save(context, pdf_target, keep_html=False)
                pdf_bytes = saved.read_bytes()

                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/pdf")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="BiasAperture_{model_id}_audit.pdf"',
                )
                self.send_header("Content-Length", str(len(pdf_bytes)))
                self.end_headers()
                self.wfile.write(pdf_bytes)
                return

            else:
                # HTML export: if report file is already saved on disk, stream it directly
                if report_path is not None and Path(report_path).is_file():
                    body = Path(report_path).read_bytes()
                else:
                    from bias_aperture.report.generator import HTMLReportGenerator

                    html_gen = HTMLReportGenerator()
                    body = html_gen.generate(context).encode("utf-8")
                    report_dir = Path("report")
                    report_dir.mkdir(parents=True, exist_ok=True)
                    (report_dir / f"audit_report_{model_id}.html").write_bytes(body)

                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="BiasAperture_{model_id}_audit.html"',
                )
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        except Exception as exc:
            logger.exception("Export failed: %s", exc)

            self._send_error_json(f"Export failed: {exc}", status=500)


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
            server = ThreadingHTTPServer((host, p), StudioHTTPRequestHandler)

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
