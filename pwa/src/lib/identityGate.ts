import type { HouseholdVisit } from "../types/asha";

export type IdentifierKey = "patient_name" | "age_display" | "household_id";

export interface IdentityCheckState {
  verified: boolean;
  blocked: boolean;
  ambiguousNameMatch: boolean;
  matchedCount: number;
  message: string;
}

export function evaluateIdentityGate(
  target: HouseholdVisit,
  confirmedIdentifiers: Set<IdentifierKey>,
  assignedCaseload: HouseholdVisit[]
): IdentityCheckState {
  const duplicateNameCount = assignedCaseload.filter(
    (v) =>
      v.assigned_to === target.assigned_to &&
      v.patient_name.trim().toLowerCase() === target.patient_name.trim().toLowerCase()
  ).length;

  const matchedCount = confirmedIdentifiers.size;
  const ambiguousNameMatch =
    duplicateNameCount > 1 &&
    confirmedIdentifiers.has("patient_name") &&
    matchedCount < 2;

  if (ambiguousNameMatch) {
    return {
      verified: false,
      blocked: true,
      ambiguousNameMatch: true,
      matchedCount,
      message: `Multiple assigned patients share "${target.patient_name}". Confirm >=2 identifiers (e.g. Age or Household ID) or use the 3-option resolution.`,
    };
  }

  if (matchedCount < 2) {
    return {
      verified: false,
      blocked: true,
      ambiguousNameMatch: false,
      matchedCount,
      message: `Confirm at least 2 identifiers (${matchedCount}/2 confirmed) before unlocking capture.`,
    };
  }

  return {
    verified: true,
    blocked: false,
    ambiguousNameMatch: false,
    matchedCount,
    message: "Patient identity verified (>=2 identifiers matched).",
  };
}

export function searchAssignedCaseload(
  assignedCaseload: HouseholdVisit[],
  personaId: string,
  query: string
): HouseholdVisit[] {
  const q = query.trim().toLowerCase();
  return assignedCaseload.filter(
    (v) =>
      v.assigned_to === personaId &&
      (!q ||
        v.patient_name.toLowerCase().includes(q) ||
        v.patient_ref.toLowerCase().includes(q) ||
        v.household_id.toLowerCase().includes(q))
  );
}
