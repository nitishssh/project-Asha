import { describe, expect, it } from "vitest";
import { SYNTHETIC_HOUSEHOLDS } from "../../data/syntheticData";
import {
  buildDaySummaryExport,
  computeDaySummary,
  formatDaySummaryText,
  retrySyncJobs,
} from "../daySummary";
import type {
  ExtractionDraft,
  LocalVisitState,
  SimulatedReferral,
  SyncJobRecord,
} from "../../types/asha";

function makeDraft(overrides: Partial<ExtractionDraft> = {}): ExtractionDraft {
  return {
    patient_reference: "A001",
    programme: "ssbsk",
    utterance_excerpt: "baby weight 2.8 kg",
    observations: [
      {
        field: "weight",
        value: "2.8",
        unit: "kg",
        source: "spoken",
        needs_confirmation: false,
      },
    ],
    missing_required_fields: [],
    actions_proposed: [],
    review_status: "ready_to_submit",
    risk_flags: [],
    schema_version: "1.0",
    ...overrides,
  };
}

describe("PWA Day Summary & Reconciliation", () => {
  it("computes completed, deferred, draft, followUp, referral, and failedSync totals scoped to persona", () => {
    const visitStates: Record<string, LocalVisitState> = {
      "V-R01": {
        visit_id: "V-R01",
        status: "completed",
        identity_confirmed: true,
        draft: makeDraft({
          actions_proposed: [
            { action_type: "follow_up", target: "reweigh_48h", params: {} },
          ],
        }),
        updated_at: "2026-11-30T10:00:00Z",
      },
      "V-R02": {
        visit_id: "V-R02",
        status: "draft",
        identity_confirmed: true,
        draft: makeDraft({
          patient_reference: "A002",
          programme: "ncd",
          review_status: "needs_review",
        }),
        updated_at: "2026-11-30T10:15:00Z",
      },
      "V-R03": {
        visit_id: "V-R03",
        status: "deferred",
        identity_confirmed: false,
        defer_note: "Patient out of town",
        updated_at: "2026-11-30T10:30:00Z",
      },
      // Cross-persona visit must be excluded from demo_rural_1
      "V-U01": {
        visit_id: "V-U01",
        status: "completed",
        identity_confirmed: true,
        updated_at: "2026-11-30T10:40:00Z",
      },
    };

    const referrals: SimulatedReferral[] = [
      {
        id: "ref-1",
        visit_id: "V-R01",
        patient_ref: "A001",
        patient_name: "Baby of Anitha K.",
        programme: "ssbsk",
        from_worker: "demo_rural_1",
        recipient: "demo_anm_1",
        summary: "Low weight follow-up",
        status: "pending_ack",
        simulation_only: true,
        created_at: "2026-11-30T10:01:00Z",
        updated_at: "2026-11-30T10:01:00Z",
      },
      {
        id: "ref-2",
        visit_id: "V-R04",
        patient_ref: "A004",
        patient_name: "Baby of Deepa M.",
        programme: "ssbsk",
        from_worker: "demo_rural_1",
        recipient: "demo_anm_1",
        summary: "Needs calibration check",
        status: "needs_clarification",
        simulation_only: true,
        created_at: "2026-11-30T10:02:00Z",
        updated_at: "2026-11-30T10:05:00Z",
      },
      {
        id: "ref-u1",
        visit_id: "V-U01",
        patient_ref: "U001",
        patient_name: "Baby of Fathima N.",
        programme: "ssbsk",
        from_worker: "demo_urban_1",
        recipient: "demo_anm_1",
        summary: "Urban referral",
        status: "pending_ack",
        simulation_only: true,
        created_at: "2026-11-30T10:02:00Z",
        updated_at: "2026-11-30T10:02:00Z",
      },
    ];

    const syncJobs: SyncJobRecord[] = [
      {
        id: "job-fail",
        idempotency_key: "A005:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001",
        visit_id: "V-R05",
        patient_ref: "A005",
        programme: "ncd",
        worker_id: "demo_rural_1",
        status: "simulation_failed",
        error_message: "SIMULATION ONLY: Mock connector failed.",
        retry_count: 0,
        last_attempt_utc: "2026-11-30T11:00:00Z",
        created_at: "2026-11-30T11:00:00Z",
        draft: makeDraft({ patient_reference: "A005", programme: "ncd" }),
      },
      {
        id: "job-offline",
        idempotency_key: "A006:2026-11-30:ssbsk:550e8400-e29b-41d4-a716-446655440002",
        visit_id: "V-R06",
        patient_ref: "A006",
        programme: "ssbsk",
        worker_id: "demo_rural_1",
        status: "queued_offline",
        created_at: "2026-11-30T11:05:00Z",
        draft: makeDraft({ patient_reference: "A006", programme: "ssbsk" }),
      },
    ];

    const summary = computeDaySummary({
      personaId: "demo_rural_1",
      visits: SYNTHETIC_HOUSEHOLDS,
      visitStates,
      followUps: [
        { id: "follow-1", visitId: "V-R01", ownerId: "demo_rural_1", dueDate: "2026-12-02", note: "Reweigh", status: "open" },
        { id: "follow-2", visitId: "V-R01", ownerId: "demo_rural_1", dueDate: "2026-12-02", note: "Review", status: "completed" },
        { id: "follow-3", visitId: "V-U01", ownerId: "demo_urban_1", dueDate: "2026-12-02", note: "Review", status: "open" },
      ],
      referrals,
      syncJobs,
      nowUtc: "2026-11-30T18:00:00Z",
    });

    expect(summary.totals.assignedTotal).toBe(6);
    expect(summary.totals.completed).toBe(1);
    expect(summary.totals.draft).toBe(1);
    expect(summary.totals.draftsNeedsReview).toBe(1);
    expect(summary.totals.deferred).toBe(1);
    expect(summary.totals.followUp).toBe(1);
    expect(buildDaySummaryExport(summary).reconciliation_items.follow_up_tasks.map((task) => task.id))
      .toEqual(["follow-1", "follow-2"]);
    expect(formatDaySummaryText(summary)).toContain("due 2026-12-02, completed");
    expect(summary.totals.referralTotal).toBe(2);
    expect(summary.totals.referralsUnresolved).toBe(2);
    expect(summary.totals.referralByStatus.pending_ack).toBe(1);
    expect(summary.totals.referralByStatus.needs_clarification).toBe(1);
    expect(summary.totals.failedSync).toBe(1);
    expect(summary.totals.queuedOffline).toBe(1);
    expect(summary.totals.deliveredSync).toBe(0);
    // Honest sync state: no delivered jobs -> lastSyncedUtc stays null
    expect(summary.lastSyncedUtc).toBeNull();
  });

  it("retries failed and queued sync jobs while preserving idempotency key and blocks while offline", () => {
    const key = "A005:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001";
    const initial: SyncJobRecord[] = [
      {
        id: "job-1",
        idempotency_key: key,
        visit_id: "V-R05",
        patient_ref: "A005",
        programme: "ncd",
        worker_id: "demo_rural_1",
        status: "simulation_failed",
        error_message: "Connector timeout",
        retry_count: 0,
        created_at: "2026-11-30T11:00:00Z",
        draft: makeDraft({ patient_reference: "A005", programme: "ncd" }),
      },
    ];

    const offlineAttempt = retrySyncJobs(initial, {
      workerId: "demo_rural_1",
      targetJobId: "job-1",
      isOffline: true,
      generateReceiptId: () => "sim-ignored",
    });
    expect(offlineAttempt[0].status).toBe("simulation_failed");
    expect(offlineAttempt[0].retry_count).toBe(0);

    const otherPersonasJob: SyncJobRecord = {
      ...initial[0],
      id: "job-2",
      worker_id: "demo_urban_1",
    };
    const onlineRetry = retrySyncJobs([...initial, otherPersonasJob], {
      workerId: "demo_rural_1",
      isOffline: false,
      generateReceiptId: () => "sim-abc12345",
      nowUtc: "2026-11-30T12:00:00Z",
    });
    expect(onlineRetry[0].status).toBe("simulation_delivered");
    expect(onlineRetry[0].idempotency_key).toBe(key);
    expect(onlineRetry[0].retry_count).toBe(1);
    expect(onlineRetry[0].error_message).toBeUndefined();
    expect(onlineRetry[0].receipt_id).toBe("sim-abc12345");
    expect(onlineRetry[1]).toBe(otherPersonasJob);
  });

  it("builds provenance-stamped reusable JSON and text exports", () => {
    const summary = computeDaySummary({
      personaId: "demo_rural_1",
      visits: SYNTHETIC_HOUSEHOLDS,
      visitStates: {},
      referrals: [],
      syncJobs: [
        {
          id: "job-fail",
          idempotency_key: "A005:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001",
          visit_id: "V-R05",
          patient_ref: "A005",
          programme: "ncd",
          worker_id: "demo_rural_1",
          status: "simulation_failed",
          error_message: "Connector down",
          created_at: "2026-11-30T11:00:00Z",
          draft: makeDraft({ patient_reference: "A005", programme: "ncd" }),
        },
      ],
      nowUtc: "2026-11-30T18:00:00Z",
    });

    const exported = buildDaySummaryExport(summary);
    expect(exported.simulation_only).toBe(true);
    expect(exported.schema_version).toBe("1.0");
    expect(exported.disclaimer).toContain("SIMULATION ONLY");
    expect(exported.reconciliation_items.failed_sync_jobs).toHaveLength(1);

    const text = formatDaySummaryText(summary);
    expect(text).toContain("SIMULATION ONLY");
    expect(text).toContain("Failed syncs: 1");
    expect(text).toContain("Connector down");
  });
});
