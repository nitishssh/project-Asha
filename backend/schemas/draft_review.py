from typing import Any, Literal
from pydantic import BaseModel, Field


class DraftFieldItem(BaseModel):
    field: str
    label: str
    value: str | None = None
    display_value: str
    unit: str | None = None
    required: bool
    critical: bool
    status: Literal["captured", "edited", "not_captured", "not_assessed"]
    source: Literal["spoken", "manual", "typed", "edited", "none"]
    needs_confirmation: bool
    original_value: str | None = None
    confirmed_at: str | None = None
    confirmed_by: str | None = None


class CreateDraftReviewRequest(BaseModel):
    worker_id: str
    patient_reference: str
    programme: Literal["ssbsk", "ncd"]
    utterance_excerpt: str
    observations: list[dict[str, Any]] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)


class EditDraftFieldRequest(BaseModel):
    worker_id: str
    field: str
    value: str | None = None
    unit: str | None = None
    confirm: bool = False


class DraftReviewResponse(BaseModel):
    simulation_only: Literal[True] = True
    schema_version: str = "1.0"
    draft_id: str
    worker_id: str
    patient_reference: str
    programme: Literal["ssbsk", "ncd"]
    utterance_excerpt: str
    fields: list[DraftFieldItem]
    missing_required_fields: list[str]
    unconfirmed_critical_fields: list[str]
    review_status: Literal["needs_review", "ready_to_submit"]
    risk_flags: list[str]
    edit_history: list[dict[str, Any]]
