from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from fastapi import HTTPException, status

from ..db import Database, get_database
from ..mock_connectors import MockConnector, SimulationStatus, simulate
from ..schemas.referrals import (
    AnmInboxResponse,
    CreateReferralRequest,
    ReferralRecordResponse,
    ReferralStatus,
    StatusTransitionEvent,
    TransitionReferralStatusRequest,
)

_ALLOWED_TRANSITIONS: dict[ReferralStatus, set[ReferralStatus]] = {
    "pending_ack": {"acknowledged"},
    "acknowledged": {"accepted", "needs_clarification"},
    "accepted": {"closed"},
    "needs_clarification": {"closed"},
    "closed": set(),
}


def _cap6_error(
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


class ReferralService:
    """Manages explicitly approved ASHA referrals and ANM inbox status transitions."""

    def __init__(self, db: Database | None = None) -> None:
        self._db = db or get_database()

    def _insert(self, record: ReferralRecordResponse) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """INSERT INTO referral (id, visit_id, asha_persona_id, recipient_anm_id, patient_ref,
                       programme, urgency, referral_reason, reviewed_observations, status,
                       simulation_receipt, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record.referral_id, record.visit_id, record.asha_persona_id, record.recipient_anm_id,
                 record.patient_ref, record.programme, record.urgency, record.referral_reason,
                 json.dumps(record.reviewed_observations, ensure_ascii=False), record.status,
                 json.dumps(record.simulation_receipt), record.created_at_utc, record.updated_at_utc),
            )
            for event in record.status_history:
                self._insert_event(conn, record.referral_id, event)

    @staticmethod
    def _insert_event(conn: sqlite3.Connection, referral_id: str, event: StatusTransitionEvent) -> None:
        conn.execute(
            """INSERT INTO referral_event (referral_id, from_status, to_status, actor_id, actor_role,
                   note, timestamp_utc) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (referral_id, event.from_status, event.to_status, event.actor_id, event.actor_role,
             event.note, event.timestamp_utc),
        )

    def _load(self, where: str, params: tuple) -> list[ReferralRecordResponse]:
        """Load referrals matching a fixed WHERE clause (never built from user input)."""
        with self._db.reading() as conn:
            rows = conn.execute(f"SELECT * FROM referral WHERE {where} ORDER BY created_at_utc DESC, rowid DESC", params).fetchall()
            events: dict[str, list[StatusTransitionEvent]] = {row["id"]: [] for row in rows}
            if rows:
                marks = ", ".join("?" for _ in rows)
                for e in conn.execute(
                    f"SELECT * FROM referral_event WHERE referral_id IN ({marks}) ORDER BY id",
                    tuple(events),
                ):
                    events[e["referral_id"]].append(StatusTransitionEvent(
                        from_status=e["from_status"], to_status=e["to_status"], actor_id=e["actor_id"],
                        actor_role=e["actor_role"], note=e["note"], timestamp_utc=e["timestamp_utc"],
                    ))
        return [
            ReferralRecordResponse(
                referral_id=row["id"],
                visit_id=row["visit_id"],
                asha_persona_id=row["asha_persona_id"],
                recipient_anm_id=row["recipient_anm_id"],
                patient_ref=row["patient_ref"],
                programme=row["programme"],
                urgency=row["urgency"],
                referral_reason=row["referral_reason"],
                reviewed_observations=json.loads(row["reviewed_observations"]),
                status=row["status"],
                status_history=events[row["id"]],
                simulation_receipt=json.loads(row["simulation_receipt"]),
                created_at_utc=row["created_at_utc"],
                updated_at_utc=row["updated_at_utc"],
            )
            for row in rows
        ]

    def create_referral(self, req: CreateReferralRequest, asha_persona_id: str) -> ReferralRecordResponse:
        if not req.explicit_asha_approval:
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="explicit_approval_required",
                detail="ASHA must explicitly approve referral submission (explicit_asha_approval=true).",
                fix="Confirm the reviewed observations and check explicit referral approval.",
                recovery="obtain_explicit_asha_approval",
            )

        if req.review_status != "ready_to_submit":
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="unreviewed_draft_blocked",
                detail="Referral cannot be created from an unreviewed draft.",
                fix="Resolve missing required fields and unconfirmed critical fields so review_status='ready_to_submit'.",
                recovery="complete_draft_review",
            )

        if not req.referral_reason.strip():
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="missing_referral_reason",
                detail="referral_reason must be non-empty.",
                fix="Provide a concise observation-based referral reason.",
                recovery="enter_referral_reason",
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        receipt = simulate(MockConnector.ssbsk_anm, SimulationStatus.delivered).model_dump(
            mode="json"
        )
        referral_id = f"ref-{uuid4().hex[:8]}"

        record = ReferralRecordResponse(
            referral_id=referral_id,
            visit_id=req.visit_id,
            asha_persona_id=asha_persona_id,
            recipient_anm_id=req.recipient_anm_id,
            patient_ref=req.patient_ref,
            programme=req.programme,
            urgency=req.urgency,
            referral_reason=req.referral_reason.strip(),
            reviewed_observations=req.reviewed_observations,
            status="pending_ack",
            status_history=[
                StatusTransitionEvent(
                    from_status=None,
                    to_status="pending_ack",
                    actor_id=asha_persona_id,
                    actor_role="asha",
                    note="Explicitly approved by ASHA; queued in simulated ANM inbox.",
                    timestamp_utc=now_utc,
                )
            ],
            simulation_receipt=receipt,
            created_at_utc=now_utc,
            updated_at_utc=now_utc,
        )
        self._insert(record)
        return record

    def get_anm_inbox(
        self,
        anm_persona_id: str,
        status_filter: ReferralStatus | None = None,
    ) -> AnmInboxResponse:
        routed = self._load("recipient_anm_id = ?", (anm_persona_id,))
        counts_by_status = {
            "pending_ack": 0,
            "acknowledged": 0,
            "accepted": 0,
            "needs_clarification": 0,
            "closed": 0,
        }
        for r in routed:
            counts_by_status[r.status] = counts_by_status.get(r.status, 0) + 1

        unresolved_count = sum(1 for r in routed if r.status != "closed")
        visible = (
            [r for r in routed if r.status == status_filter]
            if status_filter is not None
            else routed
        )
        # Already newest first from _load; ties on created_at_utc fall back to insertion order.

        return AnmInboxResponse(
            anm_persona_id=anm_persona_id,
            total_count=len(visible),
            unresolved_count=unresolved_count,
            counts_by_status=counts_by_status,
            referrals=visible,
        )

    def list_referrals_by_asha(self, asha_persona_id: str) -> list[ReferralRecordResponse]:
        """Return all referrals originated by the given ASHA persona, newest first."""
        return self._load("asha_persona_id = ?", (asha_persona_id,))

    def get_referral(self, referral_id: str) -> ReferralRecordResponse:
        found = self._load("id = ?", (referral_id,))
        record = found[0] if found else None
        if record is None:
            raise _cap6_error(
                status_code=status.HTTP_404_NOT_FOUND,
                error="referral_not_found",
                detail=f"Referral '{referral_id}' was not found.",
                fix="Verify referral_id from the ANM inbox or ASHA Day Summary.",
                recovery="list_anm_inbox",
            )
        return record

    def transition_status(
        self,
        referral_id: str,
        req: TransitionReferralStatusRequest,
        anm_persona_id: str,
    ) -> ReferralRecordResponse:
        # One transaction from reading the current status to writing the new one, so
        # two concurrent updates cannot both pass the transition check.
        with self._db.transaction():
            return self._transition_status(referral_id, req, anm_persona_id)

    def _transition_status(
        self,
        referral_id: str,
        req: TransitionReferralStatusRequest,
        anm_persona_id: str,
    ) -> ReferralRecordResponse:
        record = self.get_referral(referral_id)
        if record.recipient_anm_id != anm_persona_id:
            raise _cap6_error(
                status_code=status.HTTP_403_FORBIDDEN,
                error="referral_not_addressed_to_you",
                detail=f"Referral '{referral_id}' was sent to another ANM/CHO.",
                fix="Act only on referrals in your own inbox.",
                recovery="list_anm_inbox",
            )
        allowed = _ALLOWED_TRANSITIONS.get(record.status, set())
        if req.new_status not in allowed:
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="invalid_referral_transition",
                detail=f"Cannot transition referral from '{record.status}' to '{req.new_status}'.",
                fix=f"Allowed next statuses from '{record.status}': {', '.join(sorted(allowed)) or 'none (closed)'}.",
                recovery="use_valid_referral_transition",
            )

        if req.new_status == "closed" and not (req.outcome_note and req.outcome_note.strip()):
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="missing_outcome_note",
                detail="Closing a referral requires a non-empty outcome_note.",
                fix="Provide outcome_note summarizing the ANM/CHO resolution.",
                recovery="add_outcome_note",
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        event_note = (
            req.outcome_note.strip()
            if req.new_status == "closed" and req.outcome_note
            else req.note
        )
        event = StatusTransitionEvent(
            from_status=record.status,
            to_status=req.new_status,
            actor_id=anm_persona_id,
            actor_role="anm",
            note=event_note,
            timestamp_utc=now_utc,
        )
        updated_history = list(record.status_history) + [event]

        updated = record.model_copy(
            update={
                "status": req.new_status,
                "status_history": updated_history,
                "updated_at_utc": now_utc,
            }
        )
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE referral SET status = ?, updated_at_utc = ? WHERE id = ?",
                (req.new_status, now_utc, referral_id),
            )
            self._insert_event(conn, referral_id, event)
        return updated
