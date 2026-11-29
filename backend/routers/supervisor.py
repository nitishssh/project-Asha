"""Supervisor aggregate view, documentation gaps, and permission-controlled case detail."""

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, Query, status

from ..dependencies.supervisor_auth import (
    SupervisorContext,
    cap6_error,
    ensure_cluster_authorized,
    require_supervisor_context,
)
from ..schemas.supervisor import (
    AuditEventListResponse,
    CaseDetailResponse,
    DocumentationGapsResponse,
    TaskStatusResponse,
)
from ..services.supervisor_store import SupervisorStore

router = APIRouter(prefix="/supervisor", tags=["supervisor"])


@lru_cache(maxsize=1)
def get_supervisor_store() -> SupervisorStore:
    """Return the default in-memory/seeded SupervisorStore instance."""
    return SupervisorStore()


@router.get("/task-status", response_model=TaskStatusResponse)
def get_task_status(
    cluster_id: str | None = Query(default=None),
    programme: Literal["ssbsk", "ncd"] | None = Query(default=None),
    worker_id: str | None = Query(default=None),
    ctx: SupervisorContext = Depends(require_supervisor_context),
    store: SupervisorStore = Depends(get_supervisor_store),
) -> TaskStatusResponse:
    scoped_clusters = ensure_cluster_authorized(ctx, cluster_id)
    data = store.get_task_status(
        clusters=scoped_clusters,
        programme=programme,
        worker_id=worker_id,
    )
    return TaskStatusResponse(**data)


@router.get("/documentation-gaps", response_model=DocumentationGapsResponse)
def get_documentation_gaps(
    cluster_id: str | None = Query(default=None),
    programme: Literal["ssbsk", "ncd"] | None = Query(default=None),
    severity: Literal["high", "medium", "low"] | None = Query(default=None),
    ctx: SupervisorContext = Depends(require_supervisor_context),
    store: SupervisorStore = Depends(get_supervisor_store),
) -> DocumentationGapsResponse:
    scoped_clusters = ensure_cluster_authorized(ctx, cluster_id)
    data = store.get_documentation_gaps(
        clusters=scoped_clusters,
        programme=programme,
        severity=severity,
    )
    return DocumentationGapsResponse(**data)


@router.get("/cases/{visit_id}", response_model=CaseDetailResponse)
def get_case_detail(
    visit_id: str,
    ctx: SupervisorContext = Depends(require_supervisor_context),
    store: SupervisorStore = Depends(get_supervisor_store),
) -> CaseDetailResponse:
    visit_meta = store.get_visit_meta(visit_id)
    audit_cluster = visit_meta["cluster_id"] if visit_meta else ctx.cluster_scope[0]
    audit_patient = visit_meta["patient_ref"] if visit_meta else None

    if "case_detail:read" not in ctx.permissions:
        store.record_audit_event(
            actor_id=ctx.actor_id,
            actor_role=ctx.actor_role,
            action="case_detail:read",
            visit_id=visit_id,
            patient_ref=audit_patient,
            cluster_id=audit_cluster,
            reason=ctx.access_reason or "missing_case_detail_permission",
            outcome="denied",
        )
        raise cap6_error(
            status_code=status.HTTP_403_FORBIDDEN,
            error="missing_permission",
            detail="Permission 'case_detail:read' is required to view individual case details.",
            fix="Request explicit 'case_detail:read' grant in X-Permissions.",
            recovery="use_aggregate_endpoints_or_request_permission",
        )

    if not ctx.access_reason:
        store.record_audit_event(
            actor_id=ctx.actor_id,
            actor_role=ctx.actor_role,
            action="case_detail:read",
            visit_id=visit_id,
            patient_ref=audit_patient,
            cluster_id=audit_cluster,
            reason="missing_access_reason",
            outcome="denied",
        )
        raise cap6_error(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error="missing_access_reason",
            detail="A non-empty X-Access-Reason header is required for case detail access.",
            fix="Provide a justification string in the X-Access-Reason header.",
            recovery="add_access_reason_and_retry",
        )

    if visit_meta is None:
        raise cap6_error(
            status_code=status.HTTP_404_NOT_FOUND,
            error="visit_not_found",
            detail=f"Visit '{visit_id}' was not found.",
            fix="Verify the visit_id from the documentation-gaps or task-status workflow.",
            recovery="check_visit_id",
        )

    if visit_meta["cluster_id"] not in ctx.cluster_scope:
        store.record_audit_event(
            actor_id=ctx.actor_id,
            actor_role=ctx.actor_role,
            action="case_detail:read",
            visit_id=visit_id,
            patient_ref=audit_patient,
            cluster_id=visit_meta["cluster_id"],
            reason=ctx.access_reason,
            outcome="denied",
        )
        raise cap6_error(
            status_code=status.HTTP_403_FORBIDDEN,
            error="cluster_out_of_scope",
            detail=f"Visit '{visit_id}' belongs to cluster '{visit_meta['cluster_id']}', outside your scope.",
            fix=f"Access only visits within your authorized clusters: {', '.join(ctx.cluster_scope)}.",
            recovery="select_in_scope_visit",
        )

    audit_id = store.record_audit_event(
        actor_id=ctx.actor_id,
        actor_role=ctx.actor_role,
        action="case_detail:read",
        visit_id=visit_id,
        patient_ref=visit_meta["patient_ref"],
        cluster_id=visit_meta["cluster_id"],
        reason=ctx.access_reason,
        outcome="granted",
    )

    detail = store.get_case_detail(visit_id, include_raw_utterance=False)
    assert detail is not None
    return CaseDetailResponse(**detail, audit_id=audit_id)


@router.get("/audit-events", response_model=AuditEventListResponse)
def list_audit_events(
    cluster_id: str | None = Query(default=None),
    ctx: SupervisorContext = Depends(require_supervisor_context),
    store: SupervisorStore = Depends(get_supervisor_store),
) -> AuditEventListResponse:
    scoped_clusters = ensure_cluster_authorized(ctx, cluster_id)
    events = store.list_audit_events(scoped_clusters)
    return AuditEventListResponse(
        clusters_scoped=scoped_clusters,
        total_events=len(events),
        events=events,
    )
