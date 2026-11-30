"""ASHA referral creation and simulated ANM/CHO inbox acknowledgement endpoints."""

from functools import lru_cache

from fastapi import APIRouter, Depends, Query

from ..schemas.referrals import (
    AnmInboxResponse,
    CreateReferralRequest,
    ReferralRecordResponse,
    ReferralStatus,
    TransitionReferralStatusRequest,
)
from ..services.referral_service import ReferralService

router = APIRouter(prefix="/referrals", tags=["referrals"])


@lru_cache(maxsize=1)
def get_referral_service() -> ReferralService:
    return ReferralService()


@router.post("", response_model=ReferralRecordResponse)
def create_referral(
    req: CreateReferralRequest,
    service: ReferralService = Depends(get_referral_service),
) -> ReferralRecordResponse:
    return service.create_referral(req)


@router.get("/anm-inbox", response_model=AnmInboxResponse)
def get_anm_inbox(
    anm_persona_id: str = Query(default="demo_anm_1"),
    status: ReferralStatus | None = Query(default=None),
    service: ReferralService = Depends(get_referral_service),
) -> AnmInboxResponse:
    return service.get_anm_inbox(anm_persona_id=anm_persona_id, status_filter=status)


@router.get("/{referral_id}", response_model=ReferralRecordResponse)
def get_referral(
    referral_id: str,
    service: ReferralService = Depends(get_referral_service),
) -> ReferralRecordResponse:
    return service.get_referral(referral_id)


@router.patch("/{referral_id}/status", response_model=ReferralRecordResponse)
def transition_referral_status(
    referral_id: str,
    req: TransitionReferralStatusRequest,
    service: ReferralService = Depends(get_referral_service),
) -> ReferralRecordResponse:
    return service.transition_status(referral_id, req)
