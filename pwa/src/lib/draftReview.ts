import { getProgrammeTemplate } from "../data/programmeForms";
import type { ExtractedObservation, Programme } from "../types/asha";

export const NOT_CAPTURED_LABEL = "Not captured";

export interface StructuredReviewField {
  field: string;
  label: string;
  value: string | null;
  displayValue: string;
  unit: string;
  required: boolean;
  critical: boolean;
  allowNotAssessed: boolean;
  status: "captured" | "edited" | "not_captured" | "not_assessed";
  source: string;
  needsConfirmation: boolean;
  originalValue?: string | null;
  confirmedAtUtc?: string | null;
  confirmedBy?: string | null;
}

export interface StructuredDraftReview {
  patientReference: string;
  programme: Programme;
  utteranceExcerpt: string;
  fields: StructuredReviewField[];
  missingRequiredFields: string[];
  unconfirmedCriticalFields: string[];
  reviewStatus: "needs_review" | "ready_to_submit";
  schemaVersion: "1.0";
}

function recomputeReview(
  base: Omit<
    StructuredDraftReview,
    "missingRequiredFields" | "unconfirmedCriticalFields" | "reviewStatus"
  >
): StructuredDraftReview {
  const missingRequiredFields = base.fields
    .filter((f) => f.required && f.status === "not_captured")
    .map((f) => f.field);

  const unconfirmedCriticalFields = base.fields
    .filter(
      (f) => f.critical && f.status !== "not_captured" && f.needsConfirmation
    )
    .map((f) => f.field);

  const reviewStatus =
    missingRequiredFields.length === 0 && unconfirmedCriticalFields.length === 0
      ? "ready_to_submit"
      : "needs_review";

  return {
    ...base,
    missingRequiredFields,
    unconfirmedCriticalFields,
    reviewStatus,
  };
}

export function buildStructuredDraft(
  patientReference: string,
  programme: Programme,
  utteranceExcerpt: string,
  observations: ExtractedObservation[]
): StructuredDraftReview {
  const template = getProgrammeTemplate(programme);
  const obsMap = new Map(observations.map((o) => [o.field, o]));

  const fields: StructuredReviewField[] = template.fields.map((spec) => {
    const obs = obsMap.get(spec.name);
    if (!obs || !obs.value.trim()) {
      return {
        field: spec.name,
        label: spec.label,
        value: null,
        displayValue: NOT_CAPTURED_LABEL,
        unit: spec.unit,
        required: spec.required,
        critical: spec.critical,
        allowNotAssessed: spec.allow_not_assessed,
        status: "not_captured",
        source: "none",
        needsConfirmation: false,
      };
    }

    const trimmed = obs.value.trim();
    const isNotAssessed = trimmed.toLowerCase() === "not_assessed";
    return {
      field: spec.name,
      label: spec.label,
      value: trimmed,
      displayValue: trimmed,
      unit: obs.unit || spec.unit,
      required: spec.required,
      critical: spec.critical,
      allowNotAssessed: spec.allow_not_assessed,
      status: isNotAssessed ? "not_assessed" : "captured",
      source: obs.source,
      needsConfirmation: (obs.needs_confirmation || spec.critical) && !isNotAssessed,
    };
  });

  return recomputeReview({
    patientReference,
    programme,
    utteranceExcerpt,
    fields,
    schemaVersion: "1.0",
  });
}

export function applyFieldEdit(
  review: StructuredDraftReview,
  fieldName: string,
  newValue: string
): StructuredDraftReview {
  const trimmed = newValue.trim();
  const fields = review.fields.map((item) => {
    if (item.field !== fieldName) return item;
    if (!trimmed) {
      return {
        ...item,
        value: null,
        displayValue: NOT_CAPTURED_LABEL,
        status: "not_captured" as const,
        source: "edited",
        originalValue: item.originalValue ?? item.value,
        needsConfirmation: false,
        confirmedAtUtc: null,
        confirmedBy: null,
      };
    }
    const isNotAssessed = trimmed.toLowerCase() === "not_assessed";
    return {
      ...item,
      value: trimmed,
      displayValue: trimmed,
      status: (isNotAssessed ? "not_assessed" : "edited") as
        | "not_assessed"
        | "edited",
      source: "edited",
      originalValue: item.originalValue ?? item.value,
      needsConfirmation: item.critical && !isNotAssessed,
      confirmedAtUtc: null,
      confirmedBy: null,
    };
  });

  return recomputeReview({
    ...review,
    fields,
  });
}

export function confirmDraftField(
  review: StructuredDraftReview,
  fieldName: string,
  workerId: string,
  nowUtc: string = new Date().toISOString()
): StructuredDraftReview {
  const fields = review.fields.map((item) => {
    if (item.field !== fieldName || item.status === "not_captured") return item;
    return {
      ...item,
      needsConfirmation: false,
      confirmedAtUtc: nowUtc,
      confirmedBy: workerId,
    };
  });

  return recomputeReview({
    ...review,
    fields,
  });
}
