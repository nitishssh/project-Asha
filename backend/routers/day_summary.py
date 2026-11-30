"""Day Summary, evening reconciliation, and provenance export endpoints (Issue #17)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse

from ..auth import Worker, current_worker, persona_id, require_scope
from ..schemas.day_summary import DaySummaryExportResponse, DaySummaryResponse
from ..services.day_plan_service import DayPlanService
from ..services.day_summary_service import DaySummaryService
from ..services.draft_review_service import DraftReviewService
from ..services.patient_identity import PatientIdentityService
from ..services.referral_service import ReferralService
from ..services.sync_service import SyncService
from .day_plan import get_day_plan_service
from .drafts import get_draft_review_service
from .patients import get_patient_identity_service
from .referrals import get_referral_service
from .sync import get_sync_service

router = APIRouter(prefix="/day-summary", tags=["day-summary"])


def get_day_summary_service(
    day_plan_service: DayPlanService = Depends(get_day_plan_service),
    identity_service: PatientIdentityService = Depends(get_patient_identity_service),
    draft_service: DraftReviewService = Depends(get_draft_review_service),
    referral_service: ReferralService = Depends(get_referral_service),
    sync_service: SyncService = Depends(get_sync_service),
) -> DaySummaryService:
    return DaySummaryService(
        day_plan_service=day_plan_service,
        identity_service=identity_service,
        draft_service=draft_service,
        referral_service=referral_service,
        sync_service=sync_service,
    )


@router.get("", response_model=DaySummaryResponse)
def get_day_summary(
    worker: Worker = Depends(current_worker),
    service: DaySummaryService = Depends(get_day_summary_service),
) -> DaySummaryResponse:
    """The logged-in ASHA's own evening summary."""
    require_scope(worker, "visit:draft")
    return service.get_summary(persona_id=persona_id(worker))


@router.get("/export", response_model=None)
def export_day_summary(
    format: Literal["json", "text"] = Query(default="json"),
    worker: Worker = Depends(current_worker),
    service: DaySummaryService = Depends(get_day_summary_service),
):
    require_scope(worker, "visit:draft")
    exported = service.export_summary(persona_id=persona_id(worker), export_format=format)
    if format == "text":
        return PlainTextResponse(
            content=exported.export_text,
            media_type="text/plain; charset=utf-8",
        )
    return exported
