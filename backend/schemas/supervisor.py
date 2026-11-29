from typing import Literal
from pydantic import BaseModel


class TaskStatusResponse(BaseModel):
    simulation_only: Literal[True] = True
    clusters_scoped: list[str]
    filters: dict[str, str | None]
    total_visits: int
    visits_by_status: dict[str, int]
    visits_by_programme: dict[str, int]
    visits_by_worker: dict[str, int]
    follow_up_tasks: dict[str, int]
    referrals: dict[str, int]
    sync_jobs: dict[str, int]
    reporting_completeness_pct: float


class DocumentationGapItem(BaseModel):
    gap_type: Literal[
        "unconfirmed_critical_field",
        "missing_required_field",
        "incomplete_draft",
        "unacknowledged_referral",
        "failed_sync",
    ]
    severity: Literal["high", "medium", "low"]
    programme: Literal["ssbsk", "ncd"]
    worker_id: str
    cluster_id: str
    count: int
    remediation_hint: str


class DocumentationGapsResponse(BaseModel):
    simulation_only: Literal[True] = True
    clusters_scoped: list[str]
    total_gaps: int
    summary_by_severity: dict[str, int]
    gaps: list[DocumentationGapItem]


class CaseObservation(BaseModel):
    id: str
    field_name: str
    value: str
    unit: str
    source: str
    needs_confirmation: bool
    utterance_excerpt: str
    confirmed_at: str | None = None
    confirmed_by: str | None = None


class CaseFollowUpTask(BaseModel):
    id: str
    owner: str
    due_date: str
    status: str


class CaseReferral(BaseModel):
    id: str
    recipient: str
    status: str
    created_at: str


class CaseDetailResponse(BaseModel):
    simulation_only: Literal[True] = True
    visit_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    worker_id: str
    cluster_id: str
    status: str
    schema_version: str
    observations: list[CaseObservation]
    follow_up_tasks: list[CaseFollowUpTask]
    referrals: list[CaseReferral]
    documentation_gap_flags: list[str]
    audit_id: str


class AuditEventItem(BaseModel):
    id: str
    actor_id: str
    actor_role: str
    action: str
    visit_id: str | None = None
    patient_ref: str | None = None
    cluster_id: str | None = None
    reason: str
    outcome: Literal["granted", "denied"]
    created_at: str


class AuditEventListResponse(BaseModel):
    simulation_only: Literal[True] = True
    clusters_scoped: list[str]
    total_events: int
    events: list[AuditEventItem]
