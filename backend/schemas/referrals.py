from typing import Any, Literal
from pydantic import BaseModel, Field

ReferralStatus = Literal[
    "pending_ack",
    "acknowledged",
    "accepted",
    "needs_clarification",
    "closed",
]

TransitionTargetStatus = Literal[
    "acknowledged",
    "accepted",
    "needs_clarification",
    "closed",
]


class StatusTransitionEvent(BaseModel):
    from_status: ReferralStatus | None = None
    to_status: ReferralStatus
    actor_id: str
    actor_role: Literal["asha", "anm"]
    note: str | None = None
    timestamp_utc: str


class CreateReferralRequest(BaseModel):
    visit_id: str
    asha_persona_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    recipient_anm_id: str = "demo_anm_1"
    review_status: Literal["needs_review", "ready_to_submit"]
    explicit_asha_approval: bool
    reviewed_observations: list[dict[str, Any]] = Field(default_factory=list)
    referral_reason: str
    urgency: Literal["routine", "priority", "urgent"] = "priority"


class TransitionReferralStatusRequest(BaseModel):
    anm_persona_id: str
    new_status: TransitionTargetStatus
    note: str | None = None
    outcome_note: str | None = None


class ReferralRecordResponse(BaseModel):
    simulation_only: Literal[True] = True
    referral_id: str
    visit_id: str
    asha_persona_id: str
    recipient_anm_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    urgency: Literal["routine", "priority", "urgent"]
    referral_reason: str
    reviewed_observations: list[dict[str, Any]]
    status: ReferralStatus
    status_history: list[StatusTransitionEvent]
    simulation_receipt: dict[str, Any]
    created_at_utc: str
    updated_at_utc: str


class AnmInboxResponse(BaseModel):
    simulation_only: Literal[True] = True
    anm_persona_id: str
    total_count: int
    unresolved_count: int
    counts_by_status: dict[str, int]
    referrals: list[ReferralRecordResponse]
