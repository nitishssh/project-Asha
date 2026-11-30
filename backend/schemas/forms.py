from typing import Any, Literal
from pydantic import BaseModel, Field


class ChecklistFieldSpec(BaseModel):
    name: str
    label: str
    type: Literal["number", "enum", "string", "date"]
    unit: str
    required: bool
    allow_not_assessed: bool
    critical: bool
    allowed_values: list[str] | None = None
    cbac_section: str | None = None
    nhm_reference: str | None = None
    applicability: str | None = None
    referral_trigger: list[str] | None = None
    scoring: dict[str, int] | None = None


class ProgrammeFormTemplateResponse(BaseModel):
    simulation_only: Literal[True] = True
    programme: Literal["ssbsk", "ncd"]
    title: str
    schema_version: str = "1.0"
    required_count: int
    optional_count: int
    nhm_source: dict[str, Any] | None = None
    part_a_scoring: dict[str, Any] | None = None
    fields: list[ChecklistFieldSpec]


class ChecklistEntryInput(BaseModel):
    field: str
    value: str | float | int
    unit: str | None = None
    confirmed: bool = False
    source: Literal["spoken", "manual", "typed"] = "manual"


class ChecklistValidationRequest(BaseModel):
    entries: list[ChecklistEntryInput] = Field(default_factory=list)


class InvalidFieldDetail(BaseModel):
    field: str
    reason: str


class CbacAssessmentSummary(BaseModel):
    part_a_score: int
    part_a_max_score: int = 10
    high_risk_threshold: int = 4
    high_risk_flagged: bool
    score_complete: bool
    missing_for_scoring: list[str]
    part_b_referral_triggers: list[str]
    referral_recommended: bool


class ChecklistValidationResponse(BaseModel):
    simulation_only: Literal[True] = True
    programme: Literal["ssbsk", "ncd"]
    schema_version: str = "1.0"
    valid_for_submission: bool
    missing_required_fields: list[str]
    unconfirmed_critical_fields: list[str]
    invalid_fields: list[InvalidFieldDetail]
    not_assessed_fields: list[str]
    unknown_fields: list[str]
    cbac_assessment: CbacAssessmentSummary | None = None
