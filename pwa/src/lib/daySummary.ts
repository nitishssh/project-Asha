import type {
  DaySummaryExportPayload,
  DaySummaryTotals,
  HouseholdVisit,
  FollowUpTask,
  LocalVisitState,
  PersonaId,
  ReferralStatus,
  SimulatedReferral,
  SyncJobRecord,
} from "../types/asha";

export const DAY_SUMMARY_DISCLAIMER =
  "SIMULATION ONLY — Synthetic Demo Data · Not a Government Clinical Submission";

export interface ComputedDaySummary {
  personaId: string;
  generatedAtUtc: string;
  lastSyncedUtc: string | null;
  sourceProvenance: string;
  totals: DaySummaryTotals;
  personaVisits: HouseholdVisit[];
  followUps: FollowUpTask[];
  completedVisits: HouseholdVisit[];
  pendingDraftVisits: Array<{ visit: HouseholdVisit; state: LocalVisitState }>;
  deferredVisits: Array<{ visit: HouseholdVisit; state: LocalVisitState }>;
  personaReferrals: SimulatedReferral[];
  unresolvedReferrals: SimulatedReferral[];
  personaJobs: SyncJobRecord[];
  failedSyncJobs: SyncJobRecord[];
  queuedOfflineJobs: SyncJobRecord[];
  deliveredSyncJobs: SyncJobRecord[];
}

export interface ComputeDaySummaryInput {
  personaId: PersonaId | string;
  visits: HouseholdVisit[];
  visitStates: Record<string, LocalVisitState>;
  referrals: SimulatedReferral[];
  syncJobs: SyncJobRecord[];
  followUps?: FollowUpTask[];
  nowUtc?: string;
}

export function computeDaySummary({
  personaId,
  visits,
  visitStates,
  referrals,
  syncJobs,
  followUps = [],
  nowUtc = new Date().toISOString(),
}: ComputeDaySummaryInput): ComputedDaySummary {
  const personaVisits = visits.filter((v) => v.assigned_to === personaId);

  const personaJobs = syncJobs.filter(
    (j) => j.worker_id === personaId
  );
  const failedSyncJobs = personaJobs.filter((j) => j.status === "simulation_failed");
  const queuedOfflineJobs = personaJobs.filter((j) => j.status === "queued_offline");
  const deliveredSyncJobs = personaJobs.filter(
    (j) => j.status === "simulation_delivered"
  );
  const deliveredVisitIds = new Set(deliveredSyncJobs.map((j) => j.visit_id));

  const completedVisits = personaVisits.filter(
    (v) =>
      visitStates[v.id]?.status === "completed" || deliveredVisitIds.has(v.id)
  );
  const completedIds = new Set(completedVisits.map((v) => v.id));

  const pendingDraftVisits = personaVisits
    .filter((v) => !completedIds.has(v.id) && visitStates[v.id]?.status === "draft")
    .map((v) => ({ visit: v, state: visitStates[v.id] }));

  const deferredVisits = personaVisits
    .filter((v) => !completedIds.has(v.id) && visitStates[v.id]?.status === "deferred")
    .map((v) => ({ visit: v, state: visitStates[v.id] }));

  const visitIds = new Set(personaVisits.map((visit) => visit.id));
  const personaFollowUps = followUps.filter(
    (task) => task.ownerId === personaId && visitIds.has(task.visitId)
  );

  const personaReferrals = referrals.filter(
    (r) => r.from_worker === personaId
  );
  const referralByStatus: Record<ReferralStatus, number> = {
    pending_ack: 0,
    acknowledged: 0,
    accepted: 0,
    needs_clarification: 0,
    closed: 0,
  };
  for (const ref of personaReferrals) {
    referralByStatus[ref.status] = (referralByStatus[ref.status] ?? 0) + 1;
  }
  const unresolvedReferrals = personaReferrals.filter((r) => r.status !== "closed");

  const draftsNeedsReview = pendingDraftVisits.filter(
    ({ state }) => state.draft?.review_status !== "ready_to_submit"
  ).length;
  const draftsReadyToSubmit = pendingDraftVisits.length - draftsNeedsReview;

  const deliveredTimestamps = deliveredSyncJobs
    .map((j) => j.last_attempt_utc ?? j.created_at)
    .filter(Boolean)
    .sort();
  const lastSyncedUtc =
    deliveredTimestamps.length > 0
      ? deliveredTimestamps[deliveredTimestamps.length - 1]
      : null;

  return {
    personaId,
    generatedAtUtc: nowUtc,
    lastSyncedUtc,
    sourceProvenance: "synthetic_fixture + local_pwa_reconciliation",
    totals: {
      assignedTotal: personaVisits.length,
      completed: completedVisits.length,
      deferred: deferredVisits.length,
      draft: pendingDraftVisits.length,
      draftsNeedsReview,
      draftsReadyToSubmit,
      followUp: personaFollowUps.filter((task) => task.status === "open").length,
      referralTotal: personaReferrals.length,
      referralsUnresolved: unresolvedReferrals.length,
      referralByStatus,
      failedSync: failedSyncJobs.length,
      queuedOffline: queuedOfflineJobs.length,
      deliveredSync: deliveredSyncJobs.length,
    },
    personaVisits,
    followUps: personaFollowUps,
    completedVisits,
    pendingDraftVisits,
    deferredVisits,
    personaReferrals,
    unresolvedReferrals,
    personaJobs,
    failedSyncJobs,
    queuedOfflineJobs,
    deliveredSyncJobs,
  };
}

export function retrySyncJobs(
  jobs: SyncJobRecord[],
  options: {
    targetJobId?: string;
    workerId: PersonaId;
    isOffline: boolean;
    simulateFailure?: boolean;
    generateReceiptId: () => string;
    nowUtc?: string;
  }
): SyncJobRecord[] {
  const {
    targetJobId,
    workerId,
    isOffline,
    simulateFailure = false,
    generateReceiptId,
    nowUtc = new Date().toISOString(),
  } = options;
  if (isOffline) return jobs;

  return jobs.map((job) => {
    const matchesTarget = targetJobId
      ? job.id === targetJobId
      : job.status === "queued_offline" || job.status === "simulation_failed";
    if (!matchesTarget || job.status === "simulation_delivered" ||
        job.worker_id !== workerId) {
      return job;
    }

    const nextRetry = (job.retry_count ?? 0) + 1;
    if (simulateFailure) {
      return {
        ...job,
        status: "simulation_failed",
        retry_count: nextRetry,
        last_attempt_utc: nowUtc,
        error_message:
          "SIMULATION ONLY: Mock connector retry failed. Key preserved for safe retry.",
        receipt_message: `SIMULATION ONLY (FAILED): Retry #${nextRetry} failed for ${job.idempotency_key}.`,
      };
    }

    const receiptId = generateReceiptId();
    return {
      ...job,
      status: "simulation_delivered",
      receipt_id: receiptId,
      retry_count: nextRetry,
      last_attempt_utc: nowUtc,
      error_message: undefined,
      receipt_message: `SIMULATION ONLY: Synced record (${receiptId}) with preserved key.`,
    };
  });
}

export function formatDaySummaryText(summary: ComputedDaySummary): string {
  const t = summary.totals;
  const lines = [
    `[${DAY_SUMMARY_DISCLAIMER}]`,
    "ASHA Evening Day Summary & Reconciliation",
    `Persona: ${summary.personaId}`,
    `Generated (UTC): ${summary.generatedAtUtc}`,
    `Last Synced (UTC): ${summary.lastSyncedUtc ?? "Not synced yet"}`,
    `Provenance: ${summary.sourceProvenance} (schema v1.0)`,
    "",
    "Totals:",
    `- Assigned visits: ${t.assignedTotal}`,
    `- Completed: ${t.completed}`,
    `- Deferred: ${t.deferred}`,
    `- Pending drafts: ${t.draft} (needs_review=${t.draftsNeedsReview}, ready=${t.draftsReadyToSubmit})`,
    `- Follow-ups: ${t.followUp}`,
    `- Referrals: ${t.referralTotal} (unresolved=${t.referralsUnresolved}, pending_ack=${t.referralByStatus.pending_ack}, acknowledged=${t.referralByStatus.acknowledged}, accepted=${t.referralByStatus.accepted}, needs_clarification=${t.referralByStatus.needs_clarification}, closed=${t.referralByStatus.closed})`,
    `- Failed syncs: ${t.failedSync}`,
    `- Queued offline (NOT synced): ${t.queuedOffline}`,
    `- Delivered (Simulation only): ${t.deliveredSync}`,
  ];

  for (const task of summary.followUps) {
    lines.push(`- Follow-up ${task.visitId}, owner ${task.ownerId}, due ${task.dueDate}, ${task.status}: ${task.note}`);
  }

  if (summary.failedSyncJobs.length > 0) {
    lines.push("", "Failed Syncs Requiring Retry:");
    for (const job of summary.failedSyncJobs) {
      lines.push(
        `  * ${job.patient_ref} (${job.programme}) key=${job.idempotency_key} — ${job.error_message ?? job.receipt_message ?? "Connector error"}`
      );
    }
  }
  if (summary.queuedOfflineJobs.length > 0) {
    lines.push("", "Queued Offline (Not Synced):");
    for (const job of summary.queuedOfflineJobs) {
      lines.push(
        `  * ${job.patient_ref} (${job.programme}) key=${job.idempotency_key}`
      );
    }
  }

  return lines.join("\n");
}

export function buildDaySummaryExport(
  summary: ComputedDaySummary
): DaySummaryExportPayload {
  return {
    simulation_only: true,
    schema_version: "1.0",
    disclaimer: DAY_SUMMARY_DISCLAIMER,
    persona_id: summary.personaId,
    generated_at_utc: summary.generatedAtUtc,
    last_synced_utc: summary.lastSyncedUtc,
    source_provenance: summary.sourceProvenance,
    totals: summary.totals,
    reconciliation_items: {
      follow_up_tasks: summary.followUps,
      pending_drafts: summary.pendingDraftVisits.map(({ visit, state }) => ({
        visit_id: visit.id,
        patient_ref: visit.patient_ref,
        programme: visit.programme,
        review_status: state.draft?.review_status ?? "needs_review",
      })),
      deferred_visits: summary.deferredVisits.map(({ visit, state }) => ({
        visit_id: visit.id,
        patient_ref: visit.patient_ref,
        note: state.defer_note ?? "Identity could not be confirmed",
      })),
      unresolved_referrals: summary.unresolvedReferrals.map((ref) => ({
        id: ref.id,
        patient_ref: ref.patient_ref,
        status: ref.status,
        summary: ref.summary,
      })),
      failed_sync_jobs: summary.failedSyncJobs.map((job) => ({
        id: job.id,
        idempotency_key: job.idempotency_key,
        patient_ref: job.patient_ref,
        error_message: job.error_message,
      })),
      queued_offline_jobs: summary.queuedOfflineJobs.map((job) => ({
        id: job.id,
        idempotency_key: job.idempotency_key,
        patient_ref: job.patient_ref,
      })),
    },
    export_text: formatDaySummaryText(summary),
  };
}
