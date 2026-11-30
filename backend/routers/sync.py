"""Visit synchronization and retry endpoints (simulation-only mock connectors)."""

from functools import lru_cache

from fastapi import APIRouter, Depends, Query

from ..schemas.sync import (
    CreateSyncJobRequest,
    RetrySyncJobRequest,
    SyncJobListResponse,
    SyncJobResponse,
    SyncJobStatus,
)
from ..services.sync_service import SyncService

router = APIRouter(prefix="/sync", tags=["sync"])


@lru_cache(maxsize=1)
def get_sync_service() -> SyncService:
    return SyncService()


@router.post("/jobs", response_model=SyncJobResponse)
def create_or_enqueue_sync_job(
    req: CreateSyncJobRequest,
    service: SyncService = Depends(get_sync_service),
) -> SyncJobResponse:
    return service.create_or_enqueue_job(req)


@router.get("/jobs", response_model=SyncJobListResponse)
def list_sync_jobs(
    persona_id: str = Query(..., min_length=1),
    status: SyncJobStatus | None = Query(default=None),
    service: SyncService = Depends(get_sync_service),
) -> SyncJobListResponse:
    return service.list_jobs(persona_id=persona_id, status_filter=status)


@router.post("/jobs/{job_id}/retry", response_model=SyncJobResponse)
def retry_sync_job(
    job_id: str,
    req: RetrySyncJobRequest,
    service: SyncService = Depends(get_sync_service),
) -> SyncJobResponse:
    return service.retry_job(job_id=job_id, req=req)
