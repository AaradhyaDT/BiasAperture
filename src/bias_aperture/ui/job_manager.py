"""Thread-safe async background job manager for direct model audits in Audit Studio."""

from __future__ import annotations

import copy
import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from bias_aperture.dataset_fetcher import DirectAuditCancelledError
from bias_aperture.direct_runner import (
    DirectAuditOutcome,
    DirectAuditRequest,
    run_direct_audit,
)

logger = logging.getLogger(__name__)


@dataclass
class DirectAuditJobState:
    """Mutable progress and completion state for one background direct-audit job."""

    job_id: str
    status: str = "queued"  # queued | running | completed | failed | cancelled
    stage: str = "queued"
    progress_pct: int = 0
    message: str = "Queued..."
    cancel_event: threading.Event = field(default_factory=threading.Event)
    result: dict[str, Any] | None = None
    report_context: Any = None
    audit_id: str | None = None
    error: str | None = None
    cache_hit: bool = False
    architecture_family: str | None = None
    visual_xai_urls: list[str] = field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "stage": self.stage,
            "progress_pct": self.progress_pct,
            "message": self.message,
            "cache_hit": self.cache_hit,
            "architecture_family": self.architecture_family,
            "visual_xai_urls": list(self.visual_xai_urls),
            "audit_id": self.audit_id,
            "result": copy.deepcopy(self.result),
            "error": self.error,
        }


class DirectAuditJobManager:
    """Single-active-job async runner for local Audit Studio direct-model audits."""

    def __init__(
        self,
        runner: Callable[..., DirectAuditOutcome] = run_direct_audit,
        max_history: int = 20,
    ) -> None:
        self._runner = runner
        self._max_history = max_history
        self._lock = threading.Lock()
        self._jobs: dict[str, DirectAuditJobState] = {}
        self._active_job_id: str | None = None

    def start_job(
        self,
        request: DirectAuditRequest,
        *,
        on_complete: Callable[[DirectAuditJobState, DirectAuditOutcome], None]
        | None = None,
    ) -> DirectAuditJobState:
        """Start a background direct-audit job if none is currently active."""
        with self._lock:
            if self._active_job_id is not None:
                active = self._jobs.get(self._active_job_id)
                if active is not None and active.status in ("queued", "running"):
                    raise RuntimeError(
                        f"Direct audit job '{active.job_id}' is already running."
                    )

            job_id = uuid.uuid4().hex[:12]
            state = DirectAuditJobState(job_id=job_id)
            self._jobs[job_id] = state
            self._active_job_id = job_id

            while len(self._jobs) > self._max_history:
                oldest = next(iter(self._jobs))
                if oldest == job_id:
                    break
                self._jobs.pop(oldest, None)

        worker = threading.Thread(
            target=self._run_worker,
            args=(state, request, on_complete),
            daemon=True,
            name=f"direct-audit-{job_id}",
        )
        worker.start()
        return state

    def _run_worker(
        self,
        state: DirectAuditJobState,
        request: DirectAuditRequest,
        on_complete: Callable[[DirectAuditJobState, DirectAuditOutcome], None] | None,
    ) -> None:
        def _progress(stage: str, pct: int, message: str) -> None:
            with self._lock:
                if state.status in ("cancelled", "failed", "completed"):
                    return
                state.status = "running"
                state.stage = stage
                state.progress_pct = max(0, min(100, int(pct)))
                state.message = message

        with self._lock:
            if state.cancel_event.is_set():
                state.status = "cancelled"
                state.stage = "cancelled"
                state.message = "Cancelled before start."
                if self._active_job_id == state.job_id:
                    self._active_job_id = None
                return
            state.status = "running"
            state.stage = "fetch"
            state.message = "Starting direct audit..."

        try:
            outcome = self._runner(
                request,
                progress_cb=_progress,
                cancel_event=state.cancel_event,
            )
            with self._lock:
                state.cache_hit = outcome.cache_hit
                state.architecture_family = outcome.architecture_family
                state.report_context = outcome.report_context
                state.result = copy.deepcopy(outcome.serialized_payload)
                state.visual_xai_urls = list(
                    outcome.serialized_payload.get("visual_explainability", {}).get(
                        "paths", []
                    )
                )
            if on_complete is not None:
                on_complete(state, outcome)
            with self._lock:
                if state.audit_id and isinstance(state.result, dict):
                    state.result["audit_id"] = state.audit_id
                state.status = "completed"
                state.stage = "complete"
                state.progress_pct = 100
                state.message = "Direct audit completed."
        except DirectAuditCancelledError as exc:
            with self._lock:
                state.status = "cancelled"
                state.stage = "cancelled"
                state.message = str(exc) or "Cancelled by user."
                state.error = None
        except Exception as exc:
            logger.exception("Direct audit job %s failed: %s", state.job_id, exc)
            with self._lock:
                state.status = "failed"
                state.stage = "failed"
                state.message = f"Failed: {exc}"
                state.error = str(exc)
        finally:
            with self._lock:
                if self._active_job_id == state.job_id:
                    self._active_job_id = None

    def attach_audit_id(self, state: DirectAuditJobState, audit_id: str) -> None:
        """Attach generated audit_id to job state and result under lock."""
        with self._lock:
            state.audit_id = audit_id
            if isinstance(state.result, dict):
                state.result["audit_id"] = audit_id

    def get_status(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._jobs.get(job_id)
            return state.to_public_dict() if state is not None else None

    def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._jobs.get(job_id)
            if state is None:
                return None
            state.cancel_event.set()
            if state.status in ("queued", "running"):
                state.message = "Cancellation requested..."
            return state.to_public_dict()
