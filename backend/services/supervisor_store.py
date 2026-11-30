import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

DEFAULT_SEED_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "supervisor_seed.json"

CRITICAL_FIELDS = {"weight", "BP_systolic", "BP_diastolic", "medicine_name"}

_GAP_HINTS = {
    "unconfirmed_critical_field": "Verify critical measurement or medicine name with ASHA before submission.",
    "missing_required_field": "Complete required programme checklist field or mark 'Not assessed' if permitted.",
    "incomplete_draft": "Review and finalize draft or deferred visit record.",
    "unacknowledged_referral": "Follow up with ANM/CHO inbox for referral acknowledgement or clarification.",
    "failed_sync": "Inspect failed sync job and retry with existing idempotency key.",
}

_GAP_SEVERITY = {
    "unconfirmed_critical_field": "high",
    "missing_required_field": "high",
    "failed_sync": "high",
    "unacknowledged_referral": "medium",
    "incomplete_draft": "low",
}


class SupervisorStore:
    """SQLite-backed store for supervisor aggregate, gap, case-detail, and audit queries."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        seed_path: Path | None = None,
    ) -> None:
        self._db_path = str(db_path)
        self._seed_path = seed_path or DEFAULT_SEED_PATH
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_if_empty()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS visit (
                    id TEXT PRIMARY KEY,
                    worker_id TEXT NOT NULL,
                    cluster_id TEXT NOT NULL,
                    patient_ref TEXT NOT NULL,
                    programme TEXT NOT NULL,
                    status TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS observation (
                    id TEXT PRIMARY KEY,
                    visit_id TEXT NOT NULL,
                    field_name TEXT NOT NULL,
                    value TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    source TEXT NOT NULL,
                    needs_confirmation INTEGER NOT NULL,
                    utterance_excerpt TEXT NOT NULL,
                    confirmed_at TEXT,
                    confirmed_by TEXT,
                    FOREIGN KEY (visit_id) REFERENCES visit(id)
                );

                CREATE TABLE IF NOT EXISTS follow_up_task (
                    id TEXT PRIMARY KEY,
                    visit_id TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    FOREIGN KEY (visit_id) REFERENCES visit(id)
                );

                CREATE TABLE IF NOT EXISTS referral (
                    id TEXT PRIMARY KEY,
                    visit_id TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (visit_id) REFERENCES visit(id)
                );

                CREATE TABLE IF NOT EXISTS sync_job (
                    id TEXT PRIMARY KEY,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_event (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    visit_id TEXT,
                    patient_ref TEXT,
                    cluster_id TEXT,
                    reason TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sync_job_status ON sync_job(status);
                CREATE INDEX IF NOT EXISTS idx_observation_visit ON observation(visit_id);
                CREATE INDEX IF NOT EXISTS idx_visit_cluster ON visit(cluster_id);
                CREATE INDEX IF NOT EXISTS idx_audit_cluster ON audit_event(cluster_id);
                """
            )
            self._conn.commit()

    def _seed_if_empty(self) -> None:
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) FROM visit").fetchone()[0]
            if count > 0:
                return

            data = json.loads(self._seed_path.read_text(encoding="utf-8"))
            cur = self._conn.cursor()

            for v in data.get("visits", []):
                cur.execute(
                    """
                    INSERT INTO visit (
                        id, worker_id, cluster_id, patient_ref, programme,
                        status, schema_version, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        v["id"],
                        v["worker_id"],
                        v["cluster_id"],
                        v["patient_ref"],
                        v["programme"],
                        v["status"],
                        v["schema_version"],
                        v["created_at"],
                        v["updated_at"],
                    ),
                )

            for obs in data.get("observations", []):
                cur.execute(
                    """
                    INSERT INTO observation (
                        id, visit_id, field_name, value, unit, source,
                        needs_confirmation, utterance_excerpt, confirmed_at, confirmed_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obs["id"],
                        obs["visit_id"],
                        obs["field_name"],
                        obs["value"],
                        obs["unit"],
                        obs["source"],
                        int(obs["needs_confirmation"]),
                        obs["utterance_excerpt"],
                        obs.get("confirmed_at"),
                        obs.get("confirmed_by"),
                    ),
                )

            for fut in data.get("follow_up_tasks", []):
                cur.execute(
                    """
                    INSERT INTO follow_up_task (id, visit_id, owner, due_date, status)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (fut["id"], fut["visit_id"], fut["owner"], fut["due_date"], fut["status"]),
                )

            for ref in data.get("referrals", []):
                cur.execute(
                    """
                    INSERT INTO referral (id, visit_id, recipient, status, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (ref["id"], ref["visit_id"], ref["recipient"], ref["status"], ref["created_at"]),
                )

            for job in data.get("sync_jobs", []):
                cur.execute(
                    """
                    INSERT INTO sync_job (id, idempotency_key, action, status, payload, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job["id"],
                        job["idempotency_key"],
                        job["action"],
                        job["status"],
                        job["payload"],
                        job["created_at"],
                    ),
                )

            self._conn.commit()

    def _visit_where_clause(
        self,
        clusters: list[str],
        programme: str | None = None,
        worker_id: str | None = None,
    ) -> tuple[str, list[str]]:
        placeholders = ",".join("?" for _ in clusters)
        clauses = [f"v.cluster_id IN ({placeholders})"]
        params: list[str] = list(clusters)

        if programme:
            clauses.append("v.programme = ?")
            params.append(programme)
        if worker_id:
            clauses.append("v.worker_id = ?")
            params.append(worker_id)

        return " AND ".join(clauses), params

    def get_task_status(
        self,
        clusters: list[str],
        programme: str | None = None,
        worker_id: str | None = None,
    ) -> dict:
        where_sql, params = self._visit_where_clause(clusters, programme=programme, worker_id=worker_id)

        with self._lock:
            visit_rows = self._conn.execute(
                f"SELECT v.id, v.worker_id, v.programme, v.status FROM visit v WHERE {where_sql}",
                params,
            ).fetchall()

            visit_ids = [r["id"] for r in visit_rows]
            visits_by_status = {"completed": 0, "draft": 0, "deferred": 0, "needs_review": 0}
            visits_by_programme = {"ssbsk": 0, "ncd": 0}
            visits_by_worker: dict[str, int] = {}

            for r in visit_rows:
                visits_by_status[r["status"]] = visits_by_status.get(r["status"], 0) + 1
                visits_by_programme[r["programme"]] = visits_by_programme.get(r["programme"], 0) + 1
                visits_by_worker[r["worker_id"]] = visits_by_worker.get(r["worker_id"], 0) + 1

            follow_up_tasks = {"pending": 0, "overdue": 0, "completed": 0}
            referrals = {"pending_ack": 0, "acknowledged": 0, "needs_clarification": 0, "closed": 0}
            sync_jobs = {"synced": 0, "pending": 0, "failed": 0}

            if visit_ids:
                v_placeholders = ",".join("?" for _ in visit_ids)
                for row in self._conn.execute(
                    f"SELECT status, COUNT(*) AS cnt FROM follow_up_task WHERE visit_id IN ({v_placeholders}) GROUP BY status",
                    visit_ids,
                ).fetchall():
                    follow_up_tasks[row["status"]] = row["cnt"]

                for row in self._conn.execute(
                    f"SELECT status, COUNT(*) AS cnt FROM referral WHERE visit_id IN ({v_placeholders}) GROUP BY status",
                    visit_ids,
                ).fetchall():
                    referrals[row["status"]] = row["cnt"]

                visit_id_set = set(visit_ids)
                for row in self._conn.execute("SELECT status, payload FROM sync_job").fetchall():
                    try:
                        payload_obj = json.loads(row["payload"])
                    except json.JSONDecodeError:
                        continue
                    if payload_obj.get("visit_id") in visit_id_set:
                        sync_jobs[row["status"]] = sync_jobs.get(row["status"], 0) + 1

        total_visits = len(visit_rows)
        completeness = (
            round((visits_by_status["completed"] / total_visits) * 100.0, 2)
            if total_visits > 0
            else 0.0
        )

        return {
            "clusters_scoped": clusters,
            "filters": {"programme": programme, "worker_id": worker_id},
            "total_visits": total_visits,
            "visits_by_status": visits_by_status,
            "visits_by_programme": visits_by_programme,
            "visits_by_worker": visits_by_worker,
            "follow_up_tasks": follow_up_tasks,
            "referrals": referrals,
            "sync_jobs": sync_jobs,
            "reporting_completeness_pct": completeness,
        }

    def get_documentation_gaps(
        self,
        clusters: list[str],
        programme: str | None = None,
        severity: str | None = None,
    ) -> dict:
        where_sql, params = self._visit_where_clause(clusters, programme=programme)
        grouped: dict[tuple[str, str, str, str], int] = {}

        def _add_gap(gap_type: str, prog: str, worker: str, cluster: str) -> None:
            key = (gap_type, prog, worker, cluster)
            grouped[key] = grouped.get(key, 0) + 1

        with self._lock:
            visit_rows = self._conn.execute(
                f"SELECT v.id, v.worker_id, v.cluster_id, v.programme, v.status FROM visit v WHERE {where_sql}",
                params,
            ).fetchall()
            visit_map = {r["id"]: r for r in visit_rows}

            for v in visit_rows:
                if v["status"] in {"draft", "deferred", "needs_review"}:
                    _add_gap("incomplete_draft", v["programme"], v["worker_id"], v["cluster_id"])

            if visit_map:
                v_placeholders = ",".join("?" for _ in visit_map)
                visit_ids = list(visit_map.keys())

                for obs in self._conn.execute(
                    f"""
                    SELECT visit_id, field_name, value, needs_confirmation, confirmed_at
                    FROM observation
                    WHERE visit_id IN ({v_placeholders})
                    """,
                    visit_ids,
                ).fetchall():
                    v = visit_map[obs["visit_id"]]
                    if obs["value"] == "Not captured":
                        _add_gap("missing_required_field", v["programme"], v["worker_id"], v["cluster_id"])
                    elif obs["field_name"] in CRITICAL_FIELDS and (
                        obs["confirmed_at"] is None or int(obs["needs_confirmation"]) == 1
                    ):
                        _add_gap(
                            "unconfirmed_critical_field",
                            v["programme"],
                            v["worker_id"],
                            v["cluster_id"],
                        )

                for ref in self._conn.execute(
                    f"""
                    SELECT visit_id, status
                    FROM referral
                    WHERE visit_id IN ({v_placeholders}) AND status IN ('pending_ack', 'needs_clarification')
                    """,
                    visit_ids,
                ).fetchall():
                    v = visit_map[ref["visit_id"]]
                    _add_gap("unacknowledged_referral", v["programme"], v["worker_id"], v["cluster_id"])

                for job in self._conn.execute(
                    "SELECT payload FROM sync_job WHERE status = 'failed'"
                ).fetchall():
                    try:
                        payload_obj = json.loads(job["payload"])
                    except json.JSONDecodeError:
                        continue
                    vid = payload_obj.get("visit_id")
                    if vid in visit_map:
                        v = visit_map[vid]
                        _add_gap("failed_sync", v["programme"], v["worker_id"], v["cluster_id"])

        items = []
        summary_by_severity = {"high": 0, "medium": 0, "low": 0}
        total_gaps = 0

        for (gap_type, prog, worker, cluster), count in sorted(grouped.items()):
            sev = _GAP_SEVERITY[gap_type]
            if severity and sev != severity:
                continue
            summary_by_severity[sev] += count
            total_gaps += count
            items.append(
                {
                    "gap_type": gap_type,
                    "severity": sev,
                    "programme": prog,
                    "worker_id": worker,
                    "cluster_id": cluster,
                    "count": count,
                    "remediation_hint": _GAP_HINTS[gap_type],
                }
            )

        return {
            "clusters_scoped": clusters,
            "total_gaps": total_gaps,
            "summary_by_severity": summary_by_severity,
            "gaps": items,
        }

    def get_visit_meta(self, visit_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, cluster_id, patient_ref, programme, worker_id, status, schema_version FROM visit WHERE id = ?",
                (visit_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_case_detail(self, visit_id: str, include_raw_utterance: bool = False) -> dict | None:
        with self._lock:
            visit = self._conn.execute(
                "SELECT id, worker_id, cluster_id, patient_ref, programme, status, schema_version FROM visit WHERE id = ?",
                (visit_id,),
            ).fetchone()
            if not visit:
                return None

            obs_rows = self._conn.execute(
                """
                SELECT id, field_name, value, unit, source, needs_confirmation,
                       utterance_excerpt, confirmed_at, confirmed_by
                FROM observation
                WHERE visit_id = ?
                """,
                (visit_id,),
            ).fetchall()

            fut_rows = self._conn.execute(
                "SELECT id, owner, due_date, status FROM follow_up_task WHERE visit_id = ?",
                (visit_id,),
            ).fetchall()

            ref_rows = self._conn.execute(
                "SELECT id, recipient, status, created_at FROM referral WHERE visit_id = ?",
                (visit_id,),
            ).fetchall()

            sync_rows = self._conn.execute(
                "SELECT status, payload FROM sync_job WHERE status = 'failed'"
            ).fetchall()

        observations = []
        gap_flags: list[str] = []

        if visit["status"] in {"draft", "deferred", "needs_review"}:
            gap_flags.append(f"incomplete_draft:{visit['status']}")

        for obs in obs_rows:
            if obs["value"] == "Not captured":
                gap_flags.append(f"missing_required_field:{obs['field_name']}")
            elif obs["field_name"] in CRITICAL_FIELDS and (
                obs["confirmed_at"] is None or int(obs["needs_confirmation"]) == 1
            ):
                gap_flags.append(f"unconfirmed_critical_field:{obs['field_name']}")

            excerpt = obs["utterance_excerpt"] if include_raw_utterance else "[REDACTED]"
            observations.append(
                {
                    "id": obs["id"],
                    "field_name": obs["field_name"],
                    "value": obs["value"],
                    "unit": obs["unit"],
                    "source": obs["source"],
                    "needs_confirmation": bool(obs["needs_confirmation"]),
                    "utterance_excerpt": excerpt,
                    "confirmed_at": obs["confirmed_at"],
                    "confirmed_by": obs["confirmed_by"],
                }
            )

        for ref in ref_rows:
            if ref["status"] in {"pending_ack", "needs_clarification"}:
                gap_flags.append(f"unacknowledged_referral:{ref['id']}")

        for job in sync_rows:
            try:
                payload_obj = json.loads(job["payload"])
            except json.JSONDecodeError:
                continue
            if payload_obj.get("visit_id") == visit_id:
                gap_flags.append("failed_sync")
                break

        return {
            "visit_id": visit["id"],
            "patient_ref": visit["patient_ref"],
            "programme": visit["programme"],
            "worker_id": visit["worker_id"],
            "cluster_id": visit["cluster_id"],
            "status": visit["status"],
            "schema_version": visit["schema_version"],
            "observations": observations,
            "follow_up_tasks": [dict(r) for r in fut_rows],
            "referrals": [dict(r) for r in ref_rows],
            "documentation_gap_flags": gap_flags,
        }

    def record_audit_event(
        self,
        actor_id: str,
        actor_role: str,
        action: str,
        visit_id: str | None,
        patient_ref: str | None,
        cluster_id: str | None,
        reason: str,
        outcome: str,
    ) -> str:
        event_id = f"aud-{uuid4()}"
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO audit_event (
                    id, actor_id, actor_role, action, visit_id,
                    patient_ref, cluster_id, reason, outcome, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    actor_id,
                    actor_role,
                    action,
                    visit_id,
                    patient_ref,
                    cluster_id,
                    reason,
                    outcome,
                    created_at,
                ),
            )
            self._conn.commit()
        return event_id

    def list_audit_events(self, clusters: list[str]) -> list[dict]:
        placeholders = ",".join("?" for _ in clusters)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT id, actor_id, actor_role, action, visit_id, patient_ref,
                       cluster_id, reason, outcome, created_at
                FROM audit_event
                WHERE cluster_id IN ({placeholders})
                ORDER BY created_at DESC
                """,
                clusters,
            ).fetchall()
        return [dict(r) for r in rows]
