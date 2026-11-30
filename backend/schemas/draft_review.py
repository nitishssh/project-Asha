from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..mock_connectors import SimulationReceipt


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
    submitted_at: str | None = None
    submitted_by: str | None = None


class SubmitDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Re-checked on the server: at least 2 must match the assigned patient's record.
    provided_identifiers: dict[str, str | int] = Field(default_factory=dict)


SIMULATION_LABEL = "SIMULATION ONLY: not sent to any government system."


class SubmissionResponse(BaseModel):
    simulation_only: Literal[True] = True
    display_label: Literal["SIMULATION ONLY: not sent to any government system."] = SIMULATION_LABEL
    draft_id: str
    patient_reference: str
    programme: Literal["ssbsk", "ncd"]
    submitted_at: str
    submitted_by: str
    receipt: SimulationReceipt

    @field_validator("receipt")
    @classmethod
    def receipt_must_read_as_simulation(cls, receipt: SimulationReceipt) -> SimulationReceipt:
        # A simulated outcome must never be presentable as a real government submission.
        if not receipt.simulation_only or not receipt.message.startswith("SIMULATION ONLY"):
            raise ValueError("Simulated receipts must be labelled SIMULATION ONLY")
        return receipt
