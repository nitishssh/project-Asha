"""Idempotent sync job service with simulation connector outcomes and retry."""

from datetime import date, datetime, timezone
import re
from threading import Lock
from uuid import uuid4

from fastapi import status

from ..mock_connectors import MockConnector, SimulationStatus, simulate
from ..schemas.sync import (
    CreateSyncJobRequest,
    RetrySyncJobRequest,
    SyncJobListResponse,
    SyncJobResponse,
    SyncJobStatus,
)
from .errors import cap6_error

_IDEMPOTENCY_RE = re.compile(
    r"^([A-Za-z0-9_-]+):(\d{4}-\d{2}-\d{2}):(ssbsk|ncd):[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _default_connector(programme: str) -> MockConnector:
    return MockConnector.ssbsk_anm if programme == "ssbsk" else MockConnector.shaili_ncd


class SyncService:
    """Manages persona-scoped sync jobs with UTC idempotency keys and honest status."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._jobs: dict[str, SyncJobResponse] = {}
        self._job_id_by_key: dict[str, str] = {}

    def _validate_idempotency_key(
        self, key: str, patient_ref: str, programme: str
    ) -> None:
        match = _IDEMPOTENCY_RE.match(key)
        if not match:
            raise cap6_error(
                status_code=422,
                error="invalid_idempotency_key",
                detail=f"Idempotency key '{key}' does not match '{{patient_ref}}:{{YYYY-MM-DD}}:{{programme}}:{{uuid4}}'.",
                fix="Generate the idempotency key using UTC ISO-8601 date YYYY-MM-DD and a UUIDv4.",
                recovery="regenerate_idempotency_key",
            )
        key_patient, key_date, key_prog = match.group(1), match.group(2), match.group(3)
        try:
            date.fromisoformat(key_date)
        except ValueError as exc:
            raise cap6_error(
                status_code=422,
                error="invalid_idempotency_date",
                detail=f"Idempotency key date '{key_date}' is not a valid ISO-8601 calendar date.",
                fix="Format visit date in UTC ISO-8601 (YYYY-MM-DD).",
                recovery="regenerate_idempotency_key",
            ) from exc

        if key_patient != patient_ref or key_prog != programme:
            raise cap6_error(
                status_code=422,
                error="idempotency_key_mismatch",
                detail="Idempotency key patient_ref or programme does not match request payload.",
                fix="Ensure key prefix matches patient_ref and programme.",
                recovery="regenerate_idempotency_key",
            )

    def _run_simulation(
        self,
        connector: MockConnector,
        outcome: SimulationStatus,
        failure_reason: str | None,
    ) -> tuple[SyncJobStatus, dict, str | None, str]:
        receipt = simulate(connector, outcome).model_dump(mode="json")
        job_status: SyncJobStatus = receipt["status"]  # type: ignore[assignment]
        error_detail: str | None = None
        if job_status == "simulation_failed":
            error_detail = (
                failure_reason.strip()
                if failure_reason and failure_reason.strip()
                else receipt["message"]
            )
        return job_status, receipt, error_detail, receipt["message"]

    def create_or_enqueue_job(self, req: CreateSyncJobRequest, persona_id: str) -> SyncJobResponse:
        self._validate_idempotency_key(
            req.idempotency_key, req.patient_ref, req.programme
        )

        with self._lock:
            existing_id = self._job_id_by_key.get(req.idempotency_key)
            if existing_id is not None:
                existing = self._jobs[existing_id]
                if existing.persona_id != persona_id:
                    raise cap6_error(
                        status_code=status.HTTP_403_FORBIDDEN,
                        error="cross_persona_access_denied",
                        detail="Idempotency key belongs to another worker persona.",
                        fix="Use an idempotency key owned by the active persona.",
                        recovery="regenerate_idempotency_key",
                    )
                return existing.model_copy(update={"deduplicated": True})

            now_utc = datetime.now(timezone.utc).isoformat()
            connector = req.connector or _default_connector(req.programme)
            action = req.action or f"submit_{req.programme}_visit"
            job_id = f"sync-{uuid4().hex}"

            if req.offline:
                job = SyncJobResponse(
                    job_id=job_id,
                    persona_id=persona_id,
                    visit_id=req.visit_id,
                    patient_ref=req.patient_ref,
                    programme=req.programme,
                    connector=connector,
                    action=action,
                    idempotency_key=req.idempotency_key,
                    status="queued_offline",
                    retry_count=0,
                    deduplicated=False,
                    payload=req.payload,
                    simulation_receipt=None,
                    error_detail=None,
                    message=(
                        f"SIMULATION ONLY (QUEUED OFFLINE): Saved locally with key "
                        f"{req.idempotency_key}. Will sync when online."
                    ),
                    created_at_utc=now_utc,
                    updated_at_utc=now_utc,
                    last_attempt_utc=None,
                )
            else:
                job_status, receipt, error_detail, msg = self._run_simulation(
                    connector, req.simulated_outcome, req.failure_reason
                )
                job = SyncJobResponse(
                    job_id=job_id,
                    persona_id=persona_id,
                    visit_id=req.visit_id,
                    patient_ref=req.patient_ref,
                    programme=req.programme,
                    connector=connector,
                    action=action,
                    idempotency_key=req.idempotency_key,
                    status=job_status,
                    retry_count=0,
                    deduplicated=False,
                    payload=req.payload,
                    simulation_receipt=receipt,
                    error_detail=error_detail,
                    message=msg,
                    created_at_utc=now_utc,
                    updated_at_utc=now_utc,
                    last_attempt_utc=now_utc,
                )

            self._jobs[job_id] = job
            self._job_id_by_key[req.idempotency_key] = job_id
            return job

    def retry_job(self, job_id: str, req: RetrySyncJobRequest, persona_id: str) -> SyncJobResponse:
        with self._lock:
            existing = self._jobs.get(job_id)
            if existing is None or existing.persona_id != persona_id:
                raise cap6_error(
                    status_code=status.HTTP_404_NOT_FOUND,
                    error="sync_job_not_found",
                    detail=f"Sync job '{job_id}' was not found.",
                    fix="Verify job_id from GET /api/v1/sync/jobs or GET /api/v1/day-summary.",
                    recovery="refresh_sync_queue",
                )

            if req.offline:
                raise cap6_error(
                    status_code=422,
                    error="offline_retry_blocked",
                    detail="Cannot retry sync submission while device is offline.",
                    fix="Reconnect to the network before retrying queued or failed sync jobs.",
                    recovery="wait_for_connectivity",
                )

            if existing.status == "simulation_delivered":
                return existing.model_copy(update={"deduplicated": True})

            now_utc = datetime.now(timezone.utc).isoformat()
            job_status, receipt, error_detail, msg = self._run_simulation(
                existing.connector, req.simulated_outcome, req.failure_reason
            )
            updated = existing.model_copy(
                update={
                    "status": job_status,
                    "retry_count": existing.retry_count + 1,
                    "deduplicated": False,
                    "simulation_receipt": receipt,
                    "error_detail": error_detail,
                    "message": msg,
                    "updated_at_utc": now_utc,
                    "last_attempt_utc": now_utc,
                }
            )
            self._jobs[job_id] = updated
            return updated

    def list_jobs(
        self,
        persona_id: str,
        status_filter: SyncJobStatus | None = None,
    ) -> SyncJobListResponse:
        with self._lock:
            scoped = [j for j in self._jobs.values() if j.persona_id == persona_id]
        counts_by_status = {
            "queued_offline": 0,
            "simulation_pending": 0,
            "simulation_delivered": 0,
            "simulation_failed": 0,
        }
        for job in scoped:
            counts_by_status[job.status] = counts_by_status.get(job.status, 0) + 1

        visible = (
            [j for j in scoped if j.status == status_filter]
            if status_filter is not None
            else scoped
        )
        visible.sort(key=lambda j: j.updated_at_utc, reverse=True)
        return SyncJobListResponse(
            persona_id=persona_id,
            total_count=len(visible),
            counts_by_status=counts_by_status,
            jobs=visible,
        )
