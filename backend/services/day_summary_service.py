"""Reconciles ASHA visits, drafts, deferrals, referrals, follow-ups, and sync jobs."""

from datetime import datetime, timezone

from ..schemas.day_summary import (
    DaySummaryExportResponse,
    DaySummaryReconciliationItems,
    DaySummaryResponse,
    DaySummaryTotals,
    DeferredVisitSummaryItem,
    PendingDraftSummaryItem,
    ReferralReconciliationItem,
    SyncReconciliationItem,
)
from .day_plan_service import DayPlanService
from .draft_review_service import DraftReviewService
from .errors import cap6_error
from .patient_identity import PatientIdentityService
from .referral_service import ReferralService
from .sync_service import SyncService

_NON_ASHA_PERSONAS = {"demo_anm_1", "demo_supervisor_1"}
_REFERRAL_STATUSES = (
    "pending_ack",
    "acknowledged",
    "accepted",
    "needs_clarification",
    "closed",
)


class DaySummaryService:
    """Computes persona-scoped evening reconciliation totals and provenance export."""

    def __init__(
        self,
        day_plan_service: DayPlanService,
        identity_service: PatientIdentityService,
        draft_service: DraftReviewService,
        referral_service: ReferralService,
        sync_service: SyncService,
    ) -> None:
        self._day_plan = day_plan_service
        self._identity = identity_service
        self._drafts = draft_service
        self._referrals = referral_service
        self._sync = sync_service

    def _validate_asha_persona(self, persona_id: str) -> None:
        if persona_id in _NON_ASHA_PERSONAS:
            raise cap6_error(
                status_code=422,
                error="non_asha_persona",
                detail=f"Persona '{persona_id}' is not an ASHA worker persona.",
                fix="Select an ASHA persona (e.g., demo_rural_1 or demo_urban_1) for Day Summary.",
                recovery="select_asha_persona",
            )

    def get_summary(self, persona_id: str) -> DaySummaryResponse:
        self._validate_asha_persona(persona_id)
        day_plan = self._day_plan.get_day_plan(persona_id=persona_id)
        sync_list = self._sync.list_jobs(persona_id=persona_id)
        sync_jobs = sync_list.jobs
        drafts = self._drafts.list_drafts(worker_id=persona_id)
        deferred_raw = self._identity.list_deferred_visits(persona_id=persona_id)
        referrals = self._referrals.list_referrals_by_asha(asha_persona_id=persona_id)

        delivered_jobs = [j for j in sync_jobs if j.status == "simulation_delivered"]
        failed_jobs = [j for j in sync_jobs if j.status == "simulation_failed"]
        queued_jobs = [j for j in sync_jobs if j.status == "queued_offline"]
        pending_sim_jobs = [j for j in sync_jobs if j.status == "simulation_pending"]

        # Track completed visits and latest delivered timestamp per (patient_ref, programme)
        completed_visit_ids = {j.visit_id for j in delivered_jobs} | {
            v.visit_id for v in day_plan.visits if v.status == "completed"
        }
        latest_delivered_by_patient_prog: dict[tuple[str, str], str] = {}
        latest_delivered_by_patient: dict[str, str] = {}
        for job in delivered_jobs:
            key = (job.patient_ref, job.programme)
            if job.updated_at_utc > latest_delivered_by_patient_prog.get(key, ""):
                latest_delivered_by_patient_prog[key] = job.updated_at_utc
            if job.updated_at_utc > latest_delivered_by_patient.get(job.patient_ref, ""):
                latest_delivered_by_patient[job.patient_ref] = job.updated_at_utc

        # Active deferred visits (reconciled out if a newer delivered sync exists for that patient)
        deferred_items: list[DeferredVisitSummaryItem] = []
        seen_deferred_refs: set[str] = set()
        for item in deferred_raw:
            pref = item.get("patient_ref", "")
            created_at = item.get("created_at_utc") or ""
            delivered_ts = latest_delivered_by_patient.get(pref, "")
            if delivered_ts and delivered_ts >= created_at:
                continue
            if pref in seen_deferred_refs:
                continue
            seen_deferred_refs.add(pref)
            deferred_items.append(
                DeferredVisitSummaryItem(
                    deferred_id=item["id"],
                    patient_ref=pref,
                    patient_name=item.get("patient_name"),
                    programme=item.get("programme"),
                    reason=item.get("reason", "identity_not_confirmed"),
                    note=item.get("note", "Identity could not be confirmed"),
                    source_provenance="Identity Gate Deferral (Local Session)",
                    created_at_utc=item.get("created_at_utc"),
                )
            )

        for visit in day_plan.visits:
            if visit.status == "deferred" and visit.visit_id not in completed_visit_ids:
                if visit.patient_ref not in seen_deferred_refs:
                    seen_deferred_refs.add(visit.patient_ref)
                    deferred_items.append(
                        DeferredVisitSummaryItem(
                            deferred_id=visit.visit_id,
                            patient_ref=visit.patient_ref,
                            patient_name=visit.patient_name,
                            programme=visit.programme,
                            reason="scheduled_deferred",
                            note=visit.priority_rationale,
                            source_provenance=visit.source_provenance,
                            created_at_utc=None,
                        )
                    )

        # Pending drafts (exclude drafts superseded by a delivered sync at or after draft update)
        pending_drafts: list[PendingDraftSummaryItem] = []
        for draft in drafts:
            draft_ts = self._drafts.get_draft_updated_at(draft.draft_id) or ""
            delivered_ts = latest_delivered_by_patient_prog.get(
                (draft.patient_reference, draft.programme), ""
            )
            if delivered_ts and delivered_ts >= draft_ts:
                continue
            pending_drafts.append(
                PendingDraftSummaryItem(
                    draft_id=draft.draft_id,
                    patient_ref=draft.patient_reference,
                    programme=draft.programme,
                    review_status=draft.review_status,
                    missing_required_fields=draft.missing_required_fields,
                    unconfirmed_critical_fields=draft.unconfirmed_critical_fields,
                    source_provenance="Structured Draft Review (Local Session)",
                    updated_at_utc=draft_ts or None,
                )
            )

        # Follow-ups derived from actions_proposed on sync job payloads (0 until Issue #18)
        follow_up_keys: set[tuple[str, str]] = set()
        for job in sync_jobs:
            actions = job.payload.get("actions_proposed", [])
            if isinstance(actions, list):
                for act in actions:
                    if isinstance(act, dict) and act.get("action_type") == "follow_up":
                        follow_up_keys.add(
                            (job.visit_id, str(act.get("target", "follow_up")))
                        )

        # Referral totals & breakdown
        referral_by_status = {status_name: 0 for status_name in _REFERRAL_STATUSES}
        unresolved_referrals: list[ReferralReconciliationItem] = []
        for ref in referrals:
            referral_by_status[ref.status] = referral_by_status.get(ref.status, 0) + 1
            if ref.status != "closed":
                unresolved_referrals.append(
                    ReferralReconciliationItem(
                        referral_id=ref.referral_id,
                        visit_id=ref.visit_id,
                        patient_ref=ref.patient_ref,
                        programme=ref.programme,
                        urgency=ref.urgency,
                        status=ref.status,
                        recipient_anm_id=ref.recipient_anm_id,
                        referral_reason=ref.referral_reason,
                        source_provenance="Simulated ANM Referral Workflow",
                        updated_at_utc=ref.updated_at_utc,
                    )
                )

        def _to_sync_item(job) -> SyncReconciliationItem:
            return SyncReconciliationItem(
                job_id=job.job_id,
                visit_id=job.visit_id,
                patient_ref=job.patient_ref,
                programme=job.programme,
                connector=job.connector.value,
                idempotency_key=job.idempotency_key,
                status=job.status,
                retry_count=job.retry_count,
                error_detail=job.error_detail,
                message=job.message,
                source_provenance=f"Mock Connector ({job.connector.value})",
                updated_at_utc=job.updated_at_utc,
            )

        last_synced_utc = (
            max((j.updated_at_utc for j in delivered_jobs), default=None)
        )
        now_utc = datetime.now(timezone.utc).isoformat()

        totals = DaySummaryTotals(
            assigned_total=day_plan.counts.total,
            completed=len(completed_visit_ids),
            deferred=len(deferred_items),
            draft=len(pending_drafts),
            drafts_needs_review=sum(
                1 for d in pending_drafts if d.review_status == "needs_review"
            ),
            drafts_ready_to_submit=sum(
                1 for d in pending_drafts if d.review_status == "ready_to_submit"
            ),
            follow_up=len(follow_up_keys),
            referral=len(referrals),
            referrals_unresolved=len(unresolved_referrals),
            referral_by_status=referral_by_status,
            failed_sync=len(failed_jobs),
            queued_offline=len(queued_jobs),
            simulation_pending=len(pending_sim_jobs),
            simulation_delivered=len(delivered_jobs),
        )

        return DaySummaryResponse(
            persona_id=persona_id,
            generated_at_utc=now_utc,
            last_synced_utc=last_synced_utc,
            source_provenance="synthetic_fixture + local_session_reconciliation",
            totals=totals,
            reconciliation_items=DaySummaryReconciliationItems(
                pending_drafts=pending_drafts,
                deferred_visits=deferred_items,
                unresolved_referrals=unresolved_referrals,
                failed_sync_jobs=[_to_sync_item(j) for j in failed_jobs],
                queued_offline_jobs=[_to_sync_item(j) for j in queued_jobs],
            ),
        )

    def format_export_text(self, summary: DaySummaryResponse) -> str:
        t = summary.totals
        lines = [
            f"[{summary.disclaimer}]",
            f"ASHA Evening Day Summary & Reconciliation",
            f"Persona: {summary.persona_id}",
            f"Generated (UTC): {summary.generated_at_utc}",
            f"Last Synced (UTC): {summary.last_synced_utc or 'Not synced yet'}",
            f"Provenance: {summary.source_provenance} (schema v{summary.schema_version})",
            "",
            "Totals:",
            f"- Assigned visits: {t.assigned_total}",
            f"- Completed: {t.completed}",
            f"- Deferred: {t.deferred}",
            f"- Pending drafts: {t.draft} (needs_review={t.drafts_needs_review}, ready={t.drafts_ready_to_submit})",
            f"- Follow-ups: {t.follow_up}",
            (
                f"- Referrals: {t.referral} (unresolved={t.referrals_unresolved}; "
                f"pending_ack={t.referral_by_status['pending_ack']}, "
                f"acknowledged={t.referral_by_status['acknowledged']}, "
                f"accepted={t.referral_by_status['accepted']}, "
                f"needs_clarification={t.referral_by_status['needs_clarification']}, "
                f"closed={t.referral_by_status['closed']})"
            ),
            f"- Failed syncs: {t.failed_sync}",
            f"- Queued offline (NOT synced): {t.queued_offline}",
            f"- Delivered (Simulation only): {t.simulation_delivered}",
        ]
        if summary.reconciliation_items.failed_sync_jobs:
            lines.append("")
            lines.append("Failed Syncs Requiring Retry:")
            for job in summary.reconciliation_items.failed_sync_jobs:
                lines.append(
                    f"  * {job.patient_ref} ({job.programme}) key={job.idempotency_key} — {job.error_detail or job.message}"
                )
        if summary.reconciliation_items.queued_offline_jobs:
            lines.append("")
            lines.append("Queued Offline (Not Synced):")
            for job in summary.reconciliation_items.queued_offline_jobs:
                lines.append(
                    f"  * {job.patient_ref} ({job.programme}) key={job.idempotency_key}"
                )
        return "\n".join(lines)

    def export_summary(
        self, persona_id: str, export_format: str = "json"
    ) -> DaySummaryExportResponse:
        summary = self.get_summary(persona_id=persona_id)
        export_text = self.format_export_text(summary)
        fmt = "text" if export_format == "text" else "json"
        return DaySummaryExportResponse(
            format=fmt,
            persona_id=summary.persona_id,
            generated_at_utc=summary.generated_at_utc,
            last_synced_utc=summary.last_synced_utc,
            source_provenance=summary.source_provenance,
            disclaimer=summary.disclaimer,
            totals=summary.totals,
            reconciliation_items=summary.reconciliation_items,
            export_text=export_text,
        )
