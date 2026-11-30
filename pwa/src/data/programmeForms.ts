import type { Programme } from "../types/asha";

export interface ProgrammeFieldSpec {
  name: string;
  label: string;
  type: "number" | "enum" | "string" | "date";
  unit: string;
  required: boolean;
  allow_not_assessed: boolean;
  critical: boolean;
  allowed_values: string[] | null;
  cbac_section?: string;
  nhm_reference?: string;
  applicability?: "all" | "women_only";
  referral_trigger?: string[];
  scoring?: Record<string, number>;
}

export interface ProgrammeFormTemplate {
  programme: Programme;
  title: string;
  schema_version: "1.0";
  fields: ProgrammeFieldSpec[];
}

export interface ChecklistValidationEntry {
  field: string;
  value: string;
  confirmed: boolean;
}

export interface CbacAssessmentSummary {
  partAScore: number;
  partAMaxScore: number;
  highRiskThreshold: number;
  highRiskFlagged: boolean;
  scoreComplete: boolean;
  missingForScoring: string[];
  partBReferralTriggers: string[];
  referralRecommended: boolean;
}

export interface ChecklistValidationResult {
  validForSubmission: boolean;
  missingRequiredFields: string[];
  unconfirmedCriticalFields: string[];
  invalidFields: string[];
  notAssessedFields: string[];
  cbacAssessment?: CbacAssessmentSummary;
}

export const SSBSK_TEMPLATE: ProgrammeFormTemplate = {
  programme: "ssbsk",
  title: "NHM SSBSK / HBNC Newborn Home-Visit Checklist (Simulation)",
  schema_version: "1.0",
  fields: [
    { name: "weight", label: "Newborn Weight", type: "number", unit: "kg", required: true, allow_not_assessed: false, critical: true, allowed_values: null },
    { name: "temperature", label: "Body Temperature", type: "number", unit: "C", required: true, allow_not_assessed: true, critical: false, allowed_values: null },
    { name: "feeding_difficulty", label: "Feeding Difficulty", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["absent", "present", "not_assessed"] },
    { name: "umbilical_cord_status", label: "Umbilical Cord Status", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["normal", "redness_or_discharge", "not_assessed"] },
    { name: "skin_color_jaundice", label: "Skin Color / Visible Jaundice", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["absent", "present", "not_assessed"] },
    { name: "lethargy_or_convulsions", label: "Lethargy or Convulsions", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["absent", "present", "not_assessed"] },
    { name: "date_of_visit", label: "Date of Visit", type: "date", unit: "ISO-8601", required: true, allow_not_assessed: false, critical: true, allowed_values: null },
    { name: "breathing_rate", label: "Breathing Rate", type: "number", unit: "breaths/min", required: false, allow_not_assessed: true, critical: false, allowed_values: null },
    { name: "immunization_status", label: "Birth-Dose Immunization Status", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["up_to_date", "due", "not_assessed"] },
    { name: "maternal_wellbeing_notes", label: "Maternal Wellbeing Notes", type: "string", unit: "", required: false, allow_not_assessed: false, critical: false, allowed_values: null },
  ],
};

export const NCD_CBAC_TEMPLATE: ProgrammeFormTemplate = {
  programme: "ncd",
  title: "NHM NCD / CBAC Follow-up Checklist (Simulation)",
  schema_version: "1.0",
  fields: [
    { name: "sex", label: "Sex", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["female", "male", "other", "not_assessed"], cbac_section: "demographics", nhm_reference: "NHM NCD Module §5 — CBAC General Information" },
    { name: "age_bracket", label: "Age Bracket", type: "enum", unit: "", required: true, allow_not_assessed: false, critical: false, allowed_values: ["30-39", "40-49", "50-59", "60+"], cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q1", scoring: { "30-39": 0, "40-49": 1, "50-59": 2, "60+": 2 } },
    { name: "tobacco_use", label: "Tobacco Use (Smoke / Smokeless)", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["never", "past", "daily", "not_assessed"], cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q2", scoring: { never: 0, past: 1, daily: 2 } },
    { name: "alcohol_use", label: "Daily Alcohol Consumption", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q3", scoring: { no: 0, yes: 1 } },
    { name: "waist_circumference", label: "Waist Circumference", type: "number", unit: "cm", required: true, allow_not_assessed: true, critical: false, allowed_values: null, cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q4" },
    { name: "physical_activity", label: "Physical Activity (>=150 min/week)", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["adequate", "inadequate", "not_assessed"], cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q5", scoring: { adequate: 0, inadequate: 1 } },
    { name: "family_history_ncd", label: "Family History of Hypertension/Diabetes/Heart Disease", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["yes", "no", "unknown", "not_assessed"], cbac_section: "part_a_risk_assessment", nhm_reference: "NHM NCD Module §5 — CBAC Part A Q6", scoring: { no: 0, yes: 2 } },
    { name: "symptom_shortness_of_breath", label: "Shortness of Breath", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_cough_over_2_weeks", label: "Coughing > 2 Weeks", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_blood_in_sputum", label: "Blood in Sputum", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_fever_over_2_weeks", label: "Fever > 2 Weeks", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_difficulty_opening_mouth", label: "Difficulty in Opening Mouth", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_oral_ulcer_or_patch", label: "Ulcer / Patch / Growth in Mouth (> 2 Weeks)", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_history_of_fits", label: "History of Fits", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_b1_early_detection", nhm_reference: "NHM NCD Module §5 — CBAC Part B1", applicability: "all", referral_trigger: ["yes"] },
    { name: "symptom_breast_lump_or_discharge", label: "Breast Lump / Shape Change / Blood-Stained Nipple Discharge", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_applicable", "not_assessed"], cbac_section: "part_b2_women_only", nhm_reference: "NHM NCD Module §5 — CBAC Part B2", applicability: "women_only", referral_trigger: ["yes"] },
    { name: "symptom_abnormal_vaginal_bleeding", label: "Bleeding Between Periods / After Menopause / After Intercourse", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_applicable", "not_assessed"], cbac_section: "part_b2_women_only", nhm_reference: "NHM NCD Module §5 — CBAC Part B2", applicability: "women_only", referral_trigger: ["yes"] },
    { name: "symptom_foul_vaginal_discharge", label: "Foul-Smelling Vaginal Discharge", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_applicable", "not_assessed"], cbac_section: "part_b2_women_only", nhm_reference: "NHM NCD Module §5 — CBAC Part B2", applicability: "women_only", referral_trigger: ["yes"] },
    { name: "cooking_fuel_type", label: "Primary Cooking Fuel Used", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["clean_lpg_electric", "biomass_firewood_dung_coal", "not_assessed"], cbac_section: "part_c_copd_exposure", nhm_reference: "NHM NCD Module §5 — CBAC Part C" },
    { name: "occupational_smoke_dust_exposure", label: "Occupational Smoke / Gas / Dust Exposure", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"], cbac_section: "part_c_copd_exposure", nhm_reference: "NHM NCD Module §5 — CBAC Part C" },
    { name: "BP_systolic", label: "BP Systolic", type: "number", unit: "mmHg", required: true, allow_not_assessed: true, critical: true, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "BP_diastolic", label: "BP Diastolic", type: "number", unit: "mmHg", required: true, allow_not_assessed: true, critical: true, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "facility_visit_occurred", label: "Facility / PHC Visit Occurred", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["yes", "no", "not_assessed"], cbac_section: "ncd_follow_up" },
    { name: "date_of_visit", label: "Date of Visit", type: "date", unit: "ISO-8601", required: true, allow_not_assessed: false, critical: true, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "blood_glucose_random", label: "Random Blood Glucose", type: "number", unit: "mg/dL", required: false, allow_not_assessed: true, critical: false, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "medicine_name", label: "Prescribed Medicine Name", type: "string", unit: "", required: false, allow_not_assessed: true, critical: true, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "dose", label: "Prescribed Dose", type: "string", unit: "", required: false, allow_not_assessed: true, critical: true, allowed_values: null, cbac_section: "ncd_follow_up" },
    { name: "medication_adherence", label: "Medication Adherence", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["regular", "missed", "not_assessed"], cbac_section: "ncd_follow_up" },
    { name: "asha_notes", label: "ASHA Observation Notes", type: "string", unit: "", required: false, allow_not_assessed: false, critical: false, allowed_values: null, cbac_section: "ncd_follow_up" },
  ],
};

export function getProgrammeTemplate(programme: Programme): ProgrammeFormTemplate {
  return programme === "ssbsk" ? SSBSK_TEMPLATE : NCD_CBAC_TEMPLATE;
}

function scoreWaist(waistRaw: string | undefined, sex: string | undefined): { points: number; missing: string | null } {
  if (!waistRaw || waistRaw.toLowerCase() === "not_assessed") {
    return { points: 0, missing: "waist_circumference" };
  }
  const waist = Number(waistRaw);
  if (Number.isNaN(waist) || waist <= 0) {
    return { points: 0, missing: "waist_circumference" };
  }
  if (sex === "female") {
    if (waist <= 80) return { points: 0, missing: null };
    if (waist <= 90) return { points: 1, missing: null };
    return { points: 2, missing: null };
  }
  if (sex === "male") {
    if (waist <= 90) return { points: 0, missing: null };
    if (waist <= 100) return { points: 1, missing: null };
    return { points: 2, missing: null };
  }
  return { points: 0, missing: "sex" };
}

function computeCbacAssessment(
  fields: ProgrammeFieldSpec[],
  validValues: Map<string, string>
): CbacAssessmentSummary {
  const highRiskThreshold = 4;
  let partAScore = 0;
  const missingForScoring: string[] = [];

  for (const spec of fields) {
    if (spec.cbac_section !== "part_a_risk_assessment") continue;
    const val = validValues.get(spec.name);
    if (spec.name === "waist_circumference") {
      const { points, missing } = scoreWaist(val, validValues.get("sex"));
      partAScore += points;
      if (missing) missingForScoring.push(missing);
      continue;
    }

    if (!val || val.toLowerCase() === "not_assessed" || !spec.scoring || !(val in spec.scoring)) {
      missingForScoring.push(spec.name);
    } else {
      partAScore += spec.scoring[val];
    }
  }

  const partBReferralTriggers = fields
    .filter((spec) => {
      if (!spec.referral_trigger) return false;
      const val = validValues.get(spec.name);
      return val !== undefined && spec.referral_trigger.includes(val);
    })
    .map((spec) => spec.name);

  const highRiskFlagged = partAScore > highRiskThreshold;
  return {
    partAScore,
    partAMaxScore: 10,
    highRiskThreshold,
    highRiskFlagged,
    scoreComplete: missingForScoring.length === 0,
    missingForScoring,
    partBReferralTriggers,
    referralRecommended: highRiskFlagged || partBReferralTriggers.length > 0,
  };
}

export function validateChecklist(
  programme: Programme,
  entries: ChecklistValidationEntry[]
): ChecklistValidationResult {
  const template = getProgrammeTemplate(programme);
  const specMap = new Map(template.fields.map((f) => [f.name, f]));
  const submittedSex = [...entries]
    .reverse()
    .find((e) => e.field === "sex")
    ?.value.trim();

  const seen = new Set<string>();
  const invalidFields: string[] = [];
  const notAssessedFields: string[] = [];
  const unconfirmedCriticalFields: string[] = [];
  const validValues = new Map<string, string>();

  for (const entry of entries) {
    const spec = specMap.get(entry.field);
    if (!spec) {
      invalidFields.push(entry.field);
      continue;
    }
    const raw = entry.value.trim();
    if (!raw) continue;

    seen.add(entry.field);

    if (raw.toLowerCase() === "not_assessed") {
      if (!spec.allow_not_assessed) {
        invalidFields.push(entry.field);
      } else {
        notAssessedFields.push(entry.field);
        validValues.set(entry.field, "not_assessed");
      }
      continue;
    }

    if (spec.type === "number") {
      const n = Number(raw);
      if (Number.isNaN(n) || n <= 0) {
        invalidFields.push(entry.field);
        continue;
      }
    } else if (spec.type === "enum" && spec.allowed_values) {
      if (!spec.allowed_values.includes(raw)) {
        invalidFields.push(entry.field);
        continue;
      }
      if (spec.applicability === "women_only" && submittedSex === "male" && raw === "yes") {
        invalidFields.push(entry.field);
        continue;
      }
    } else if (spec.type === "date") {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
        invalidFields.push(entry.field);
        continue;
      }
    }

    validValues.set(entry.field, raw);
    if (spec.critical && !entry.confirmed) {
      unconfirmedCriticalFields.push(entry.field);
    }
  }

  const missingRequiredFields = template.fields
    .filter((f) => f.required && !seen.has(f.name))
    .map((f) => f.name);

  return {
    validForSubmission:
      missingRequiredFields.length === 0 &&
      unconfirmedCriticalFields.length === 0 &&
      invalidFields.length === 0,
    missingRequiredFields,
    unconfirmedCriticalFields,
    invalidFields,
    notAssessedFields,
    cbacAssessment:
      programme === "ncd" ? computeCbacAssessment(template.fields, validValues) : undefined,
  };
}
