"""Schemas for idempotent offline/online sync jobs and simulation receipts."""

from typing import Any, Literal
from pydantic import BaseModel, Field

from ..mock_connectors import MockConnector, SimulationStatus

SyncJobStatus = Literal[
    "queued_offline",
    "simulation_pending",
    "simulation_delivered",
    "simulation_failed",
]


class CreateSyncJobRequest(BaseModel):
    persona_id: str = Field(..., min_length=1)
    visit_id: str = Field(..., min_length=1)
    patient_ref: str = Field(..., min_length=1)
    programme: Literal["ssbsk", "ncd"]
    idempotency_key: str = Field(..., min_length=1)
    connector: MockConnector | None = None
    action: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    offline: bool = False
    simulated_outcome: SimulationStatus = SimulationStatus.delivered
    failure_reason: str | None = None


class RetrySyncJobRequest(BaseModel):
    persona_id: str = Field(..., min_length=1)
    offline: bool = False
    simulated_outcome: SimulationStatus = SimulationStatus.delivered
    failure_reason: str | None = None


class SyncJobResponse(BaseModel):
    simulation_only: Literal[True] = True
    job_id: str
    persona_id: str
    visit_id: str
    patient_ref: str
    programme: Literal["ssbsk", "ncd"]
    connector: MockConnector
    action: str
    idempotency_key: str
    status: SyncJobStatus
    retry_count: int = 0
    deduplicated: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)
    simulation_receipt: dict[str, Any] | None = None
    error_detail: str | None = None
    message: str
    created_at_utc: str
    updated_at_utc: str
    last_attempt_utc: str | None = None


class SyncJobListResponse(BaseModel):
    simulation_only: Literal[True] = True
    persona_id: str
    total_count: int
    counts_by_status: dict[str, int]
    jobs: list[SyncJobResponse]
