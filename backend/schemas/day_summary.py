"""Schemas for Issue #17 Evening Day Summary, Reconciliation, and Provenance Export."""

from typing import Literal
from pydantic import BaseModel, Field


class DaySummaryTotals(BaseModel):
    assigned_total: int
    completed: int
    deferred: int
    draft: int
    drafts_needs_review: int
    drafts_ready_to_submit: int
    follow_up: int
    referral: int
    referrals_unresolved: int
    referral_by_status: dict[str, int]
    failed_sync: int
    queued_offline: int
    simulation_pending: int
    simulation_delivered: int


class PendingDraftSummaryItem(BaseModel):
    draft_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    review_status: Literal["needs_review", "ready_to_submit"]
    missing_required_fields: list[str]
    unconfirmed_critical_fields: list[str]
    source_provenance: str
    updated_at_utc: str | None = None


class DeferredVisitSummaryItem(BaseModel):
    deferred_id: str
    patient_ref: str
    patient_name: str | None = None
    programme: Literal["ssbsk", "ncd"] | None = None
    reason: str
    note: str
    source_provenance: str
    created_at_utc: str | None = None


class ReferralReconciliationItem(BaseModel):
    referral_id: str
    visit_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    urgency: Literal["routine", "priority", "urgent"]
    status: str
    recipient_anm_id: str
    referral_reason: str
    source_provenance: str
    updated_at_utc: str


class SyncReconciliationItem(BaseModel):
    job_id: str
    visit_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    connector: str
    idempotency_key: str
    status: Literal[
        "queued_offline",
        "simulation_pending",
        "simulation_delivered",
        "simulation_failed",
    ]
    retry_count: int
    error_detail: str | None = None
    message: str
    source_provenance: str
    updated_at_utc: str


class DaySummaryReconciliationItems(BaseModel):
    pending_drafts: list[PendingDraftSummaryItem] = Field(default_factory=list)
    deferred_visits: list[DeferredVisitSummaryItem] = Field(default_factory=list)
    unresolved_referrals: list[ReferralReconciliationItem] = Field(default_factory=list)
    failed_sync_jobs: list[SyncReconciliationItem] = Field(default_factory=list)
    queued_offline_jobs: list[SyncReconciliationItem] = Field(default_factory=list)


class DaySummaryResponse(BaseModel):
    simulation_only: Literal[True] = True
    schema_version: str = "1.0"
    persona_id: str
    generated_at_utc: str
    last_synced_utc: str | None = None
    source_provenance: str
    disclaimer: str = "SIMULATION ONLY — Synthetic Demo Data · Not a Government Clinical Submission"
    totals: DaySummaryTotals
    reconciliation_items: DaySummaryReconciliationItems


class DaySummaryExportResponse(BaseModel):
    simulation_only: Literal[True] = True
    schema_version: str = "1.0"
    format: Literal["json", "text"] = "json"
    persona_id: str
    generated_at_utc: str
    last_synced_utc: str | None = None
    source_provenance: str
    disclaimer: str = "SIMULATION ONLY — Synthetic Demo Data · Not a Government Clinical Submission"
    totals: DaySummaryTotals
    reconciliation_items: DaySummaryReconciliationItems
    export_text: str
