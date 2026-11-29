import { describe, expect, it } from "vitest";
import { buildManualDraft, enqueueOfflineJob, formatCacheAge } from "../offlineCache";
import { buildIdempotencyKey } from "../storage";
import type { SyncJobRecord } from "../../types/asha";

describe("Offline Cache Age Formatting", () => {
  it("formats cache age cleanly across seconds, minutes, and hours", () => {
    const now = Date.parse("2026-11-30T10:00:00Z");
    expect(formatCacheAge("2026-11-30T09:59:40Z", now)).toBe("Just now");
    expect(formatCacheAge("2026-11-30T09:55:00Z", now)).toBe("5m ago");
    expect(formatCacheAge("2026-11-30T07:00:00Z", now)).toBe("3h ago");
  });
});

describe("Manual Draft Builder (Offline Mode)", () => {
  it("builds valid ssbsk manual draft with source='manual' and preserves missing fields", () => {
    const draft = buildManualDraft("A001", "ssbsk", {
      weight: "2.9",
      feeding_difficulty: "absent",
    });

    expect(draft.programme).toBe("ssbsk");
    expect(draft.observations.every((o) => o.source === "manual")).toBe(true);
    expect(draft.observations.find((o) => o.field === "weight")?.needs_confirmation).toBe(true);
    expect(draft.missing_required_fields).toContain("temperature");
    expect(draft.review_status).toBe("needs_review");
  });

  it("builds valid ncd manual draft with source='manual' and flags unentered required fields", () => {
    const draft = buildManualDraft(
      "A002",
      "ncd",
      {
        BP_systolic: "130",
        BP_diastolic: "84",
        facility_visit_completed: "yes",
      },
      new Set(["BP_systolic", "BP_diastolic"])
    );

    expect(draft.programme).toBe("ncd");
    expect(draft.observations.every((o) => o.source === "manual")).toBe(true);
    expect(draft.missing_required_fields).toEqual(["medicine_name"]);
    expect(draft.review_status).toBe("ready_to_submit");
  });
});

describe("Offline Queue Idempotency & Honest Status", () => {
  it("enqueues items as queued_offline with UTC YYYY-MM-DD key and prevents duplicates", () => {
    const draft = buildManualDraft("A001", "ssbsk", { weight: "3.0" });
    const key = buildIdempotencyKey(
      "A001",
      "ssbsk",
      new Date("2026-11-30T20:00:00Z"),
      "550e8400-e29b-41d4-a716-446655440000"
    );

    const job: SyncJobRecord = {
      id: "job-1",
      idempotency_key: key,
      visit_id: "V-R01",
      patient_ref: "A001",
      programme: "ssbsk",
      worker_id: "demo_rural_1",
      status: "queued_offline",
      created_at: "2026-11-30T20:00:00Z",
      draft,
    };

    const q1 = enqueueOfflineJob([], job);
    expect(q1).toHaveLength(1);
    expect(q1[0].status).toBe("queued_offline");
    expect(q1[0].idempotency_key).toMatch(/^A001:2026-11-30:ssbsk:/);

    // Duplicate enqueue with same idempotency_key is ignored
    const q2 = enqueueOfflineJob(q1, { ...job, id: "job-2" });
    expect(q2).toHaveLength(1);
  });
});
