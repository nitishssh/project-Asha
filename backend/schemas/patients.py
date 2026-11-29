from typing import Any, Literal
from pydantic import BaseModel, Field


CorrectionOption = Literal["confirm_and_proceed", "search_assigned_list", "defer_visit"]


class PatientSummary(BaseModel):
    id: str
    patient_ref: str
    patient_name: str
    age: int
    age_display: str
    guardian_or_landmark: str
    ward: str
    programme: Literal["ssbsk", "ncd"]
    assigned_to: str
    scheduled_visits: list[str | dict[str, Any]]


class PatientSearchResponse(BaseModel):
    simulation_only: Literal[True] = True
    persona_id: str
    query: str | None = None
    total: int
    patients: list[PatientSummary]


class IdentityVerificationRequest(BaseModel):
    persona_id: str
    patient_ref: str
    provided_identifiers: dict[str, str | int] = Field(default_factory=dict)


class IdentityVerificationResponse(BaseModel):
    simulation_only: Literal[True] = True
    verified: bool
    blocked: bool
    matched_identifiers: list[str]
    mismatched_identifiers: list[str]
    ambiguous_name_match: bool
    correction_options: list[CorrectionOption]
    message: str


class IdentityResolutionRequest(BaseModel):
    persona_id: str
    patient_ref: str
    action: CorrectionOption
    explicit_affirmation: bool = False
    search_query: str | None = None
    defer_note: str | None = None


class IdentityResolutionResponse(BaseModel):
    simulation_only: Literal[True] = True
    action: CorrectionOption
    status: str
    can_proceed: bool
    selected_patient: PatientSummary | None = None
    search_results: list[PatientSummary] = Field(default_factory=list)
    deferred_visit_id: str | None = None
    message: str
