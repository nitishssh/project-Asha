"""Visit synchronization and retry endpoints (simulation-only mock connectors).

All endpoints require an ASHA login; jobs belong to the logged-in ASHA, and new
jobs must be for a patient in their caseload and programme.
"""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..auth import Worker, current_worker, persona_id, require_scope
from ..schemas.sync import (
    CreateSyncJobRequest,
    RetrySyncJobRequest,
    SyncJobListResponse,
    SyncJobResponse,
    SyncJobStatus,
)
from ..services.patient_identity import PatientIdentityService
from ..services.sync_service import SyncService
from .patients import get_patient_identity_service

router = APIRouter(prefix="/sync", tags=["sync"])


@lru_cache(maxsize=1)
def get_sync_service() -> SyncService:
    return SyncService()


@router.post("/jobs", response_model=SyncJobResponse)
def create_or_enqueue_sync_job(
    req: CreateSyncJobRequest,
    worker: Worker = Depends(current_worker),
    service: SyncService = Depends(get_sync_service),
    identities: PatientIdentityService = Depends(get_patient_identity_service),
) -> SyncJobResponse:
    require_scope(worker, "visit:draft")
    patient = next(
        (p for p in identities.list_assigned(persona_id(worker)) if p.patient_ref == req.patient_ref),
        None,
    )
    if patient is None or patient.programme != req.programme:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={
            "error": "cross_persona_access_denied",
            "detail": f"Patient '{req.patient_ref}' ({req.programme}) is not in your assigned caseload.",
            "fix": "Sync only visits for patients on your day plan.",
            "recovery": "use_assigned_persona_caseload",
        })
    return service.create_or_enqueue_job(req, persona_id(worker))


@router.get("/jobs", response_model=SyncJobListResponse)
def list_sync_jobs(
    status: SyncJobStatus | None = Query(default=None),
    worker: Worker = Depends(current_worker),
    service: SyncService = Depends(get_sync_service),
) -> SyncJobListResponse:
    require_scope(worker, "visit:draft")
    return service.list_jobs(persona_id=persona_id(worker), status_filter=status)


@router.post("/jobs/{job_id}/retry", response_model=SyncJobResponse)
def retry_sync_job(
    job_id: str,
    req: RetrySyncJobRequest,
    worker: Worker = Depends(current_worker),
    service: SyncService = Depends(get_sync_service),
) -> SyncJobResponse:
    require_scope(worker, "visit:draft")
    return service.retry_job(job_id=job_id, req=req, persona_id=persona_id(worker))
