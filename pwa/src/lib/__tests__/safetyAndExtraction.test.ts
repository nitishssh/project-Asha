import { describe, expect, it } from "vitest";
import { evaluateSafetyGates, extractObservations } from "../extractor";
import { buildIdempotencyKey } from "../storage";

describe("Deterministic Malayalam/English Extractor (PRD Sample Cases)", () => {
  it("extracts Malayalam newborn weight 2.8 kg with needs_confirmation=true", () => {
    const draft = extractObservations(
      "കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം",
      "ssbsk",
      "A001"
    );
    expect(draft.schema_version).toBe("1.0");
    expect(draft.observations).toEqual([
      {
        field: "weight",
        value: "2.8",
        unit: "kg",
        source: "spoken",
        needs_confirmation: true,
      },
    ]);
    expect(draft.missing_required_fields).toContain("feeding_difficulty");
    expect(draft.review_status).toBe("needs_review");
  });

  it("extracts code-switched BP 140 by 90 as systolic/diastolic mmHg", () => {
    const draft = extractObservations("BP 140 by 90", "ncd", "A002");
    expect(draft.observations).toEqual([
      {
        field: "BP_systolic",
        value: "140",
        unit: "mmHg",
        source: "spoken",
        needs_confirmation: true,
      },
      {
        field: "BP_diastolic",
        value: "90",
        unit: "mmHg",
        source: "spoken",
        needs_confirmation: true,
      },
    ]);
    expect(draft.risk_flags).toEqual(["BP_systolic", "BP_diastolic"]);
  });

  it("preserves negation in 'feeding difficulty illaa'", () => {
    const draft = extractObservations("feeding difficulty illaa", "ssbsk", "A001");
    expect(draft.observations).toEqual([
      {
        field: "feeding_difficulty",
        value: "absent",
        unit: "",
        source: "spoken",
        needs_confirmation: false,
      },
    ]);
    expect(draft.risk_flags).toEqual([]);
    expect(draft.review_status).toBe("ready_to_submit");
  });
});

describe("UTC Idempotency Key Format", () => {
  it("builds {patient_ref}:{YYYY-MM-DD}:{programme}:{uuid} in UTC", () => {
    const fixedDate = new Date("2026-11-30T23:30:00-05:00"); // 2026-12-01 in UTC
    const key = buildIdempotencyKey(
      "A001",
      "ssbsk",
      fixedDate,
      "550e8400-e29b-41d4-a716-446655440000"
    );
    expect(key).toBe("A001:2026-12-01:ssbsk:550e8400-e29b-41d4-a716-446655440000");
  });
});

describe("Safety Gate Evaluation", () => {
  it("blocks when patient identity is unconfirmed", () => {
    const draft = extractObservations("feeding difficulty illaa", "ssbsk", "A001");
    const gate = evaluateSafetyGates(false, draft);
    expect(gate.canSubmit).toBe(false);
    expect(gate.reasons[0]).toMatch(/identity/i);
  });

  it("blocks when any critical field still has needs_confirmation=true", () => {
    const draft = extractObservations("BP 140 by 90", "ncd", "A002");
    const gate = evaluateSafetyGates(true, draft);
    expect(gate.canSubmit).toBe(false);
    expect(gate.reasons[0]).toMatch(/BP_systolic/);
  });

  it("allows submission only when identity and all critical fields are confirmed", () => {
    const draft = extractObservations("BP 140 by 90", "ncd", "A002");
    draft.observations = draft.observations.map((o) => ({
      ...o,
      needs_confirmation: false,
    }));
    const gate = evaluateSafetyGates(true, draft);
    expect(gate.canSubmit).toBe(true);
    expect(gate.reasons).toEqual([]);
  });
});
