from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException, status

from ..mock_connectors import MockConnector, SimulationStatus, simulate
from ..schemas.referrals import (
    AnmInboxResponse,
    CreateReferralRequest,
    ReferralRecordResponse,
    ReferralStatus,
    StatusTransitionEvent,
    TransitionReferralStatusRequest,
)

_ALLOWED_TRANSITIONS: dict[ReferralStatus, set[ReferralStatus]] = {
    "pending_ack": {"acknowledged"},
    "acknowledged": {"accepted", "needs_clarification"},
    "accepted": {"closed"},
    "needs_clarification": {"closed"},
    "closed": set(),
}


def _cap6_error(
    status_code: int,
    error: str,
    detail: str,
    fix: str,
    recovery: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error": error,
            "detail": detail,
            "fix": fix,
            "recovery": recovery,
        },
    )


class ReferralService:
    """Manages explicitly approved ASHA referrals and ANM inbox status transitions."""

    def __init__(self) -> None:
        self._referrals: dict[str, ReferralRecordResponse] = {}

    def create_referral(self, req: CreateReferralRequest) -> ReferralRecordResponse:
        if not req.explicit_asha_approval:
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="explicit_approval_required",
                detail="ASHA must explicitly approve referral submission (explicit_asha_approval=true).",
                fix="Confirm the reviewed observations and check explicit referral approval.",
                recovery="obtain_explicit_asha_approval",
            )

        if req.review_status != "ready_to_submit":
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="unreviewed_draft_blocked",
                detail="Referral cannot be created from an unreviewed draft.",
                fix="Resolve missing required fields and unconfirmed critical fields so review_status='ready_to_submit'.",
                recovery="complete_draft_review",
            )

        if not req.referral_reason.strip():
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="missing_referral_reason",
                detail="referral_reason must be non-empty.",
                fix="Provide a concise observation-based referral reason.",
                recovery="enter_referral_reason",
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        receipt = simulate(MockConnector.ssbsk_anm, SimulationStatus.delivered).model_dump(
            mode="json"
        )
        referral_id = f"ref-{uuid4().hex[:8]}"

        record = ReferralRecordResponse(
            referral_id=referral_id,
            visit_id=req.visit_id,
            asha_persona_id=req.asha_persona_id,
            recipient_anm_id=req.recipient_anm_id,
            patient_ref=req.patient_ref,
            programme=req.programme,
            urgency=req.urgency,
            referral_reason=req.referral_reason.strip(),
            reviewed_observations=req.reviewed_observations,
            status="pending_ack",
            status_history=[
                StatusTransitionEvent(
                    from_status=None,
                    to_status="pending_ack",
                    actor_id=req.asha_persona_id,
                    actor_role="asha",
                    note="Explicitly approved by ASHA; queued in simulated ANM inbox.",
                    timestamp_utc=now_utc,
                )
            ],
            simulation_receipt=receipt,
            created_at_utc=now_utc,
            updated_at_utc=now_utc,
        )
        self._referrals[referral_id] = record
        return record

    def get_anm_inbox(
        self,
        anm_persona_id: str,
        status_filter: ReferralStatus | None = None,
    ) -> AnmInboxResponse:
        routed = [
            r
            for r in self._referrals.values()
            if r.recipient_anm_id == anm_persona_id
        ]
        counts_by_status = {
            "pending_ack": 0,
            "acknowledged": 0,
            "accepted": 0,
            "needs_clarification": 0,
            "closed": 0,
        }
        for r in routed:
            counts_by_status[r.status] = counts_by_status.get(r.status, 0) + 1

        unresolved_count = sum(1 for r in routed if r.status != "closed")
        visible = (
            [r for r in routed if r.status == status_filter]
            if status_filter is not None
            else routed
        )
        visible.sort(key=lambda r: r.created_at_utc, reverse=True)

        return AnmInboxResponse(
            anm_persona_id=anm_persona_id,
            total_count=len(visible),
            unresolved_count=unresolved_count,
            counts_by_status=counts_by_status,
            referrals=visible,
        )

    def list_referrals_by_asha(self, asha_persona_id: str) -> list[ReferralRecordResponse]:
        """Return all referrals originated by the given ASHA persona, newest first."""
        routed = [
            r
            for r in self._referrals.values()
            if r.asha_persona_id == asha_persona_id
        ]
        routed.sort(key=lambda r: r.created_at_utc, reverse=True)
        return routed

    def get_referral(self, referral_id: str) -> ReferralRecordResponse:
        record = self._referrals.get(referral_id)
        if record is None:
            raise _cap6_error(
                status_code=status.HTTP_404_NOT_FOUND,
                error="referral_not_found",
                detail=f"Referral '{referral_id}' was not found.",
                fix="Verify referral_id from the ANM inbox or ASHA Day Summary.",
                recovery="list_anm_inbox",
            )
        return record

    def transition_status(
        self,
        referral_id: str,
        req: TransitionReferralStatusRequest,
    ) -> ReferralRecordResponse:
        record = self.get_referral(referral_id)
        allowed = _ALLOWED_TRANSITIONS.get(record.status, set())
        if req.new_status not in allowed:
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="invalid_referral_transition",
                detail=f"Cannot transition referral from '{record.status}' to '{req.new_status}'.",
                fix=f"Allowed next statuses from '{record.status}': {', '.join(sorted(allowed)) or 'none (closed)'}.",
                recovery="use_valid_referral_transition",
            )

        if req.new_status == "closed" and not (req.outcome_note and req.outcome_note.strip()):
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="missing_outcome_note",
                detail="Closing a referral requires a non-empty outcome_note.",
                fix="Provide outcome_note summarizing the ANM/CHO resolution.",
                recovery="add_outcome_note",
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        event_note = (
            req.outcome_note.strip()
            if req.new_status == "closed" and req.outcome_note
            else req.note
        )
        updated_history = list(record.status_history) + [
            StatusTransitionEvent(
                from_status=record.status,
                to_status=req.new_status,
                actor_id=req.anm_persona_id,
                actor_role="anm",
                note=event_note,
                timestamp_utc=now_utc,
            )
        ]

        updated = record.model_copy(
            update={
                "status": req.new_status,
                "status_history": updated_history,
                "updated_at_utc": now_utc,
            }
        )
        self._referrals[referral_id] = updated
        return updated
