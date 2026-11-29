import { describe, expect, it } from "vitest";
import {
  canCreateReferral,
  canTransitionReferralStatus,
  transitionReferral,
} from "../referralWorkflow";
import type { SimulatedReferral } from "../../types/asha";

describe("PWA Referral Workflow & ANM State Machine", () => {
  it("requires explicit ASHA approval and ready_to_submit review status", () => {
    expect(canCreateReferral(false, "ready_to_submit")).toBe(false);
    expect(canCreateReferral(true, "needs_review")).toBe(false);
    expect(canCreateReferral(true, "ready_to_submit")).toBe(true);
  });

  it("enforces distinct status transitions and records UTC timestamps", () => {
    const initial: SimulatedReferral = {
      id: "ref-1",
      visit_id: "V-R01",
      patient_ref: "A001",
      patient_name: "Baby of Anitha K.",
      programme: "ssbsk",
      from_worker: "demo_rural_1",
      recipient: "demo_anm_1",
      summary: "Low weight observed",
      status: "pending_ack",
      simulation_only: true,
      created_at: "2026-11-30T10:00:00Z",
      updated_at: "2026-11-30T10:00:00Z",
    };

    expect(canTransitionReferralStatus("pending_ack", "closed", "Done")).toBe(false);
    expect(() =>
      transitionReferral(initial, "closed", "demo_anm_1", undefined, "Skipped")
    ).toThrow();

    const acked = transitionReferral(
      initial,
      "acknowledged",
      "demo_anm_1",
      "Received",
      undefined,
      "2026-11-30T10:05:00Z"
    );
    expect(acked.status).toBe("acknowledged");

    const accepted = transitionReferral(
      acked,
      "accepted",
      "demo_anm_1",
      "Accepted",
      undefined,
      "2026-11-30T10:10:00Z"
    );
    expect(accepted.status).toBe("accepted");

    expect(canTransitionReferralStatus("accepted", "closed", "")).toBe(false);
    const closed = transitionReferral(
      accepted,
      "closed",
      "demo_anm_1",
      undefined,
      "Evaluated at PHC",
      "2026-11-30T11:00:00Z"
    );
    expect(closed.status).toBe("closed");
    expect(closed.status_history).toHaveLength(4);
    expect(closed.status_history?.[3].timestamp_utc).toBe("2026-11-30T11:00:00Z");
  });
});
