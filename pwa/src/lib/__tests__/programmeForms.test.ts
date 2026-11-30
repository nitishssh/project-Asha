import { describe, expect, it } from "vitest";
import { getProgrammeTemplate, validateChecklist } from "../../data/programmeForms";

describe("PWA Programme Checklist Forms (SSBSK & NCD/CBAC)", () => {
  it("loads SSBSK and NCD templates with schema_version 1.0 and NHM §5 CBAC sections", () => {
    const ssbsk = getProgrammeTemplate("ssbsk");
    const ncd = getProgrammeTemplate("ncd");
    expect(ssbsk.schema_version).toBe("1.0");
    expect(ncd.schema_version).toBe("1.0");
    expect(ssbsk.fields.some((f) => f.name === "weight" && f.critical)).toBe(true);
    expect(ncd.fields.some((f) => f.name === "BP_systolic" && f.critical)).toBe(true);
    expect(ncd.fields.filter((f) => f.required)).toHaveLength(10);
    expect(ncd.fields.filter((f) => !f.required)).toHaveLength(18);
    expect(new Set(ncd.fields.map((f) => f.cbac_section))).toEqual(
      new Set([
        "demographics",
        "part_a_risk_assessment",
        "part_b1_early_detection",
        "part_b2_women_only",
        "part_c_copd_exposure",
        "ncd_follow_up",
      ])
    );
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
    expect(ok.cbacAssessment).toBeUndefined();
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
    expect(res.cbacAssessment?.scoreComplete).toBe(false);

    const disallowed = validateChecklist("ssbsk", [
      { field: "weight", value: "not_assessed", confirmed: true },
    ]);
    expect(disallowed.validForSubmission).toBe(false);
    expect(disallowed.invalidFields).toContain("weight");
  });

  it("computes CBAC Part A risk score with sex-specific waist thresholds and Part B triggers", () => {
    const highRisk = validateChecklist("ncd", [
      { field: "sex", value: "female", confirmed: true },
      { field: "age_bracket", value: "50-59", confirmed: true },
      { field: "tobacco_use", value: "past", confirmed: true },
      { field: "alcohol_use", value: "no", confirmed: true },
      { field: "waist_circumference", value: "85", confirmed: true },
      { field: "physical_activity", value: "inadequate", confirmed: true },
      { field: "family_history_ncd", value: "yes", confirmed: true },
      { field: "symptom_oral_ulcer_or_patch", value: "yes", confirmed: true },
      { field: "BP_systolic", value: "136", confirmed: true },
      { field: "BP_diastolic", value: "84", confirmed: true },
      { field: "facility_visit_occurred", value: "yes", confirmed: true },
      { field: "date_of_visit", value: "2026-11-30", confirmed: true },
    ]);
    expect(highRisk.validForSubmission).toBe(true);
    expect(highRisk.cbacAssessment).toEqual({
      partAScore: 7,
      partAMaxScore: 10,
      highRiskThreshold: 4,
      highRiskFlagged: true,
      scoreComplete: true,
      missingForScoring: [],
      partBReferralTriggers: ["symptom_oral_ulcer_or_patch"],
      referralRecommended: true,
    });

    const invalidMaleWomenOnly = validateChecklist("ncd", [
      { field: "sex", value: "male", confirmed: true },
      { field: "symptom_breast_lump_or_discharge", value: "yes", confirmed: true },
    ]);
    expect(invalidMaleWomenOnly.validForSubmission).toBe(false);
    expect(invalidMaleWomenOnly.invalidFields).toContain("symptom_breast_lump_or_discharge");
  });
});
