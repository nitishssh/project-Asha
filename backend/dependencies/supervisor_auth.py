from dataclasses import dataclass
from fastapi import Header, HTTPException, status


def cap6_error(
    status_code: int,
    error: str,
    detail: str,
    fix: str,
    recovery: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error": error,
            "detail": detail,
            "fix": fix,
            "recovery": recovery,
        },
    )


@dataclass(frozen=True)
class SupervisorContext:
    actor_id: str
    actor_role: str
    cluster_scope: tuple[str, ...]
    permissions: frozenset[str]
    access_reason: str | None = None


def _parse_csv_header(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def require_supervisor_context(
    x_actor_id: str | None = Header(default=None, alias="X-Actor-Id"),
    x_actor_role: str | None = Header(default=None, alias="X-Actor-Role"),
    x_cluster_scope: str | None = Header(default=None, alias="X-Cluster-Scope"),
    x_permissions: str | None = Header(default=None, alias="X-Permissions"),
    x_access_reason: str | None = Header(default=None, alias="X-Access-Reason"),
) -> SupervisorContext:
    if not x_actor_id or not x_actor_id.strip() or not x_actor_role or not x_actor_role.strip():
        raise cap6_error(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error="missing_credentials",
            detail="X-Actor-Id and X-Actor-Role headers are required.",
            fix="Provide valid X-Actor-Id and X-Actor-Role headers.",
            recovery="authenticate_and_retry",
        )

    role = x_actor_role.strip().lower()
    if role != "supervisor":
        raise cap6_error(
            status_code=status.HTTP_403_FORBIDDEN,
            error="insufficient_role",
            detail=f"Role '{role}' is not authorized for supervisor endpoints.",
            fix="Authenticate as a supervisor (X-Actor-Role: supervisor).",
            recovery="switch_to_supervisor_role",
        )

    clusters = _parse_csv_header(x_cluster_scope)
    if not clusters:
        raise cap6_error(
            status_code=status.HTTP_403_FORBIDDEN,
            error="missing_cluster_scope",
            detail="Supervisors must specify at least one authorized cluster in X-Cluster-Scope.",
            fix="Set X-Cluster-Scope to one or more assigned cluster IDs.",
            recovery="provide_cluster_scope",
        )

    permissions = frozenset(_parse_csv_header(x_permissions))
    reason = x_access_reason.strip() if x_access_reason and x_access_reason.strip() else None

    return SupervisorContext(
        actor_id=x_actor_id.strip(),
        actor_role=role,
        cluster_scope=clusters,
        permissions=permissions,
        access_reason=reason,
    )


def ensure_cluster_authorized(ctx: SupervisorContext, cluster_id: str | None) -> list[str]:
    if cluster_id is None:
        return list(ctx.cluster_scope)
    if cluster_id not in ctx.cluster_scope:
        raise cap6_error(
            status_code=status.HTTP_403_FORBIDDEN,
            error="cluster_out_of_scope",
            detail=f"Cluster '{cluster_id}' is outside your authorized scope.",
            fix=f"Query one of your authorized clusters: {', '.join(ctx.cluster_scope)}.",
            recovery="select_authorized_cluster",
        )
    return [cluster_id]
