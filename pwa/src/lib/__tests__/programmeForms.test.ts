import { describe, expect, it } from "vitest";
import { getProgrammeTemplate, validateChecklist } from "../../data/programmeForms";

describe("PWA Programme Checklist Forms (SSBSK & NCD/CBAC)", () => {
  it("loads SSBSK and NCD templates with schema_version 1.0", () => {
    const ssbsk = getProgrammeTemplate("ssbsk");
    const ncd = getProgrammeTemplate("ncd");
    expect(ssbsk.schema_version).toBe("1.0");
    expect(ncd.schema_version).toBe("1.0");
    expect(ssbsk.fields.some((f) => f.name === "weight" && f.critical)).toBe(true);
    expect(ncd.fields.some((f) => f.name === "BP_systolic" && f.critical)).toBe(true);
  });

  it("validates complete SSBSK submission and blocks unconfirmed critical fields", () => {
    const blocked = validateChecklist("ssbsk", [
      { field: "weight", value: "3.1", confirmed: false },
      { field: "temperature", value: "36.8", confirmed: true },
      { field: "feeding_difficulty", value: "absent", confirmed: true },
      { field: "umbilical_cord_status", value: "normal", confirmed: true },
      { field: "skin_color_jaundice", value: "absent", confirmed: true },
      { field: "lethargy_or_convulsions", value: "absent", confirmed: true },
      { field: "date_of_visit", value: "2026-11-30", confirmed: true },
    ]);
    expect(blocked.validForSubmission).toBe(false);
    expect(blocked.unconfirmedCriticalFields).toEqual(["weight"]);

    const ok = validateChecklist("ssbsk", [
      { field: "weight", value: "3.1", confirmed: true },
      { field: "temperature", value: "36.8", confirmed: true },
      { field: "feeding_difficulty", value: "absent", confirmed: true },
      { field: "umbilical_cord_status", value: "normal", confirmed: true },
      { field: "skin_color_jaundice", value: "absent", confirmed: true },
      { field: "lethargy_or_convulsions", value: "absent", confirmed: true },
      { field: "date_of_visit", value: "2026-11-30", confirmed: true },
    ]);
    expect(ok.validForSubmission).toBe(true);
  });

  it("permits not_assessed only where allow_not_assessed is true", () => {
    const res = validateChecklist("ncd", [
      { field: "age_bracket", value: "50-59", confirmed: true },
      { field: "tobacco_use", value: "never", confirmed: true },
      { field: "alcohol_use", value: "no", confirmed: true },
      { field: "waist_circumference", value: "not_assessed", confirmed: true },
      { field: "physical_activity", value: "adequate", confirmed: true },
      { field: "family_history_ncd", value: "no", confirmed: true },
      { field: "BP_systolic", value: "130", confirmed: true },
      { field: "BP_diastolic", value: "84", confirmed: true },
      { field: "facility_visit_occurred", value: "yes", confirmed: true },
      { field: "date_of_visit", value: "2026-11-30", confirmed: true },
    ]);
    expect(res.validForSubmission).toBe(true);
    expect(res.notAssessedFields).toEqual(["waist_circumference"]);

    const disallowed = validateChecklist("ssbsk", [
      { field: "weight", value: "not_assessed", confirmed: true },
    ]);
    expect(disallowed.validForSubmission).toBe(false);
    expect(disallowed.invalidFields).toContain("weight");
  });
});
