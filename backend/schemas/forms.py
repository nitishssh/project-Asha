from typing import Literal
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


class ProgrammeFormTemplateResponse(BaseModel):
    simulation_only: Literal[True] = True
    programme: Literal["ssbsk", "ncd"]
    title: str
    schema_version: str = "1.0"
    required_count: int
    optional_count: int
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
