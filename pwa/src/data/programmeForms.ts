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

export interface ChecklistValidationResult {
  validForSubmission: boolean;
  missingRequiredFields: string[];
  unconfirmedCriticalFields: string[];
  invalidFields: string[];
  notAssessedFields: string[];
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
    { name: "age_bracket", label: "Age Bracket", type: "enum", unit: "", required: true, allow_not_assessed: false, critical: false, allowed_values: ["30-39", "40-49", "50-59", "60+"] },
    { name: "tobacco_use", label: "Tobacco Use", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["never", "past", "daily", "not_assessed"] },
    { name: "alcohol_use", label: "Alcohol Use", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["no", "yes", "not_assessed"] },
    { name: "waist_circumference", label: "Waist Circumference", type: "number", unit: "cm", required: true, allow_not_assessed: true, critical: false, allowed_values: null },
    { name: "physical_activity", label: "Physical Activity (>=150 min/week)", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["adequate", "inadequate", "not_assessed"] },
    { name: "family_history_ncd", label: "Family History of Hypertension/Diabetes", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["yes", "no", "unknown", "not_assessed"] },
    { name: "BP_systolic", label: "BP Systolic", type: "number", unit: "mmHg", required: true, allow_not_assessed: true, critical: true, allowed_values: null },
    { name: "BP_diastolic", label: "BP Diastolic", type: "number", unit: "mmHg", required: true, allow_not_assessed: true, critical: true, allowed_values: null },
    { name: "facility_visit_occurred", label: "Facility / PHC Visit Occurred", type: "enum", unit: "", required: true, allow_not_assessed: true, critical: false, allowed_values: ["yes", "no", "not_assessed"] },
    { name: "date_of_visit", label: "Date of Visit", type: "date", unit: "ISO-8601", required: true, allow_not_assessed: false, critical: true, allowed_values: null },
    { name: "blood_glucose_random", label: "Random Blood Glucose", type: "number", unit: "mg/dL", required: false, allow_not_assessed: true, critical: false, allowed_values: null },
    { name: "medicine_name", label: "Prescribed Medicine Name", type: "string", unit: "", required: false, allow_not_assessed: true, critical: true, allowed_values: null },
    { name: "dose", label: "Prescribed Dose", type: "string", unit: "", required: false, allow_not_assessed: true, critical: true, allowed_values: null },
    { name: "medication_adherence", label: "Medication Adherence", type: "enum", unit: "", required: false, allow_not_assessed: true, critical: false, allowed_values: ["regular", "missed", "not_assessed"] },
    { name: "asha_notes", label: "ASHA Observation Notes", type: "string", unit: "", required: false, allow_not_assessed: false, critical: false, allowed_values: null },
  ],
};

export function getProgrammeTemplate(programme: Programme): ProgrammeFormTemplate {
  return programme === "ssbsk" ? SSBSK_TEMPLATE : NCD_CBAC_TEMPLATE;
}

export function validateChecklist(
  programme: Programme,
  entries: ChecklistValidationEntry[]
): ChecklistValidationResult {
  const template = getProgrammeTemplate(programme);
  const specMap = new Map(template.fields.map((f) => [f.name, f]));

  const seen = new Set<string>();
  const invalidFields: string[] = [];
  const notAssessedFields: string[] = [];
  const unconfirmedCriticalFields: string[] = [];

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
    } else if (spec.type === "date") {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
        invalidFields.push(entry.field);
        continue;
      }
    }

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
  };
}
