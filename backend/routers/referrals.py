"""ASHA referral creation and simulated ANM/CHO inbox acknowledgement endpoints.

Every endpoint requires a login. The ASHA and ANM identities come from the token:
an ASHA refers patients from their own caseload, and only the recipient ANM/CHO
sees the referral in their inbox or changes its status.
"""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..auth import WORKERS, Worker, current_worker, persona_id, require_scope
from ..schemas.referrals import (
    AnmInboxResponse,
    CreateReferralRequest,
    ReferralRecordResponse,
    ReferralStatus,
    TransitionReferralStatusRequest,
)
from ..services.patient_identity import PatientIdentityService
from ..services.referral_service import ReferralService
from .patients import get_patient_identity_service

router = APIRouter(prefix="/referrals", tags=["referrals"])

ANM_RECIPIENTS = {persona_id(w) for w in WORKERS.values() if "referral:review" in w.scopes}


def _error(status_code: int, error: str, detail: str, fix: str, recovery: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"error": error, "detail": detail, "fix": fix, "recovery": recovery},
    )


@lru_cache(maxsize=1)
def get_referral_service() -> ReferralService:
    return ReferralService()


@router.post("", response_model=ReferralRecordResponse)
def create_referral(
    req: CreateReferralRequest,
    worker: Worker = Depends(current_worker),
    service: ReferralService = Depends(get_referral_service),
    identities: PatientIdentityService = Depends(get_patient_identity_service),
) -> ReferralRecordResponse:
    require_scope(worker, "referral:create")
    patient = next(
        (p for p in identities.list_assigned(persona_id(worker)) if p.patient_ref == req.patient_ref),
        None,
    )
    if patient is None:
        raise _error(
            status.HTTP_403_FORBIDDEN, "cross_persona_access_denied",
            f"Patient '{req.patient_ref}' is not in your assigned caseload.",
            "Refer only patients from your day plan.", "use_assigned_persona_caseload",
        )
    if patient.programme != req.programme:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "programme_mismatch",
            f"Patient '{req.patient_ref}' is enrolled in '{patient.programme}', not '{req.programme}'.",
            "Use the programme shown on the day plan.", "select_assigned_programme",
        )
    if req.recipient_anm_id not in ANM_RECIPIENTS:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown_recipient",
            f"'{req.recipient_anm_id}' is not an ANM/CHO who can receive referrals.",
            f"Choose one of: {', '.join(sorted(ANM_RECIPIENTS))}.", "select_recipient",
        )
    return service.create_referral(req, persona_id(worker))


@router.get("/anm-inbox", response_model=AnmInboxResponse)
def get_anm_inbox(
    status: ReferralStatus | None = Query(default=None),
    worker: Worker = Depends(current_worker),
    service: ReferralService = Depends(get_referral_service),
) -> AnmInboxResponse:
    """The logged-in ANM/CHO's own inbox."""
    require_scope(worker, "referral:review")
    return service.get_anm_inbox(anm_persona_id=persona_id(worker), status_filter=status)


@router.get("/{referral_id}", response_model=ReferralRecordResponse)
def get_referral(
    referral_id: str,
    worker: Worker = Depends(current_worker),
    service: ReferralService = Depends(get_referral_service),
) -> ReferralRecordResponse:
    record = service.get_referral(referral_id)
    if persona_id(worker) not in (record.asha_persona_id, record.recipient_anm_id):
        raise _error(
            403, "referral_not_visible",
            f"Referral '{referral_id}' is visible only to its ASHA and recipient ANM/CHO.",
            "Open referrals you sent or received.", "list_own_referrals",
        )
    return record


@router.patch("/{referral_id}/status", response_model=ReferralRecordResponse)
def transition_referral_status(
    referral_id: str,
    req: TransitionReferralStatusRequest,
    worker: Worker = Depends(current_worker),
    service: ReferralService = Depends(get_referral_service),
) -> ReferralRecordResponse:
    require_scope(worker, "referral:review")
    return service.transition_status(referral_id, req, persona_id(worker))
