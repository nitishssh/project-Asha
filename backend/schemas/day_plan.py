from typing import Literal
from pydantic import BaseModel


class DayPlanVisitItem(BaseModel):
    visit_id: str
    patient_ref: str
    patient_name: str
    age: int
    household_id: str
    ward_or_facility: str
    programme: Literal["ssbsk", "ncd"]
    deadline_utc: str
    is_overdue: bool
    priority: Literal["high", "medium", "low"]
    priority_rationale: str
    source_provenance: str
    status: Literal["due", "overdue", "completed", "deferred"]


class DayPlanSummaryCounts(BaseModel):
    total: int
    overdue: int
    due_today: int
    completed: int
    by_programme: dict[str, int]


class DayPlanResponse(BaseModel):
    simulation_only: Literal[True] = True
    persona_id: str
    last_synced_utc: str
    cache_source: Literal["synthetic_fixture"] = "synthetic_fixture"
    filters_applied: dict[str, str | bool | None]
    counts: DayPlanSummaryCounts
    visits: list[DayPlanVisitItem]
