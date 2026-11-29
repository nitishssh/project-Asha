import { describe, expect, it } from "vitest";
import { SYNTHETIC_HOUSEHOLDS } from "../../data/syntheticData";
import {
  evaluateIdentityGate,
  searchAssignedCaseload,
  type IdentifierKey,
} from "../identityGate";

describe("PWA Patient Identity Gate (>=2 Identifiers & Identical Names)", () => {
  const ruralCaseload = SYNTHETIC_HOUSEHOLDS.filter(
    (h) => h.assigned_to === "demo_rural_1"
  );
  const lakshmi1 = ruralCaseload.find((h) => h.patient_ref === "A002")!;

  it("blocks when fewer than 2 identifiers are confirmed", () => {
    const res = evaluateIdentityGate(
      lakshmi1,
      new Set<IdentifierKey>(["household_id"]),
      ruralCaseload
    );
    expect(res.verified).toBe(false);
    expect(res.blocked).toBe(true);
    expect(res.ambiguousNameMatch).toBe(false);
  });

  it("flags identical-name ambiguity when only patient_name is confirmed", () => {
    const res = evaluateIdentityGate(
      lakshmi1,
      new Set<IdentifierKey>(["patient_name"]),
      ruralCaseload
    );
    expect(res.verified).toBe(false);
    expect(res.blocked).toBe(true);
    expect(res.ambiguousNameMatch).toBe(true);
  });

  it("verifies when >=2 identifiers are confirmed", () => {
    const res = evaluateIdentityGate(
      lakshmi1,
      new Set<IdentifierKey>(["patient_name", "age_display"]),
      ruralCaseload
    );
    expect(res.verified).toBe(true);
    expect(res.blocked).toBe(false);
  });

  it("scopes assigned caseload search strictly to the caller persona", () => {
    const results = searchAssignedCaseload(
      SYNTHETIC_HOUSEHOLDS,
      "demo_rural_1",
      "Lakshmi"
    );
    expect(results).toHaveLength(2);
    expect(results.every((r) => r.assigned_to === "demo_rural_1")).toBe(true);

    const crossPersona = searchAssignedCaseload(
      SYNTHETIC_HOUSEHOLDS,
      "demo_rural_1",
      "Thomas Varghese"
    );
    expect(crossPersona).toHaveLength(0);
  });
});
