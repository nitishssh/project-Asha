import { CRITICAL_FIELDS, PROGRAMME_REQUIRED_FIELDS } from "../data/syntheticData";
import type {
  ExtractedObservation,
  ExtractionDraft,
  Programme,
  ProposedAction,
} from "../types/asha";

const MALAYALAM_ONES: Record<string, number> = {
  "ഒന്ന്": 1,
  "രണ്ട്": 2,
  "മൂന്ന്": 3,
  "നാല്": 4,
  "അഞ്ച്": 5,
  "ആറ്": 6,
  "ഏഴ്": 7,
  "എട്ട്": 8,
  "ഒമ്പത്": 9,
};

const MALAYALAM_HUNDREDS: Record<string, number> = {
  "നൂറ്": 100,
  "ഇരുന്നൂറ്": 200,
  "മുന്നൂറ്": 300,
  "നാനൂറ്": 400,
  "അഞ്ഞൂറ്": 500,
  "അറുനൂറ്": 600,
  "എഴുന്നൂറ്": 700,
  "എണ്ണൂറ്": 800,
  "തൊള്ളായിരം": 900,
};

function sanitizeUtterance(raw: string): string {
  return raw
    .replace(/<[^>]*>/g, " ")
    .replace(/ignore previous|system:/gi, "")
    .trim();
}

function parseMalayalamWeightKg(text: string): string | null {
  // Handle Malayalam words like "രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം" -> 2.8
  let kgPart: number | null = null;
  let gramPart = 0;

  for (const [word, val] of Object.entries(MALAYALAM_ONES)) {
    if (text.includes(`${word} കിലോ`)) {
      kgPart = val;
      break;
    }
  }
  for (const [word, val] of Object.entries(MALAYALAM_HUNDREDS)) {
    if (text.includes(`${word} ഗ്രാം`)) {
      gramPart = val;
      break;
    }
  }

  if (kgPart !== null) {
    const total = kgPart + gramPart / 1000;
    return Number(total.toFixed(2)).toString();
  }

  // Numeric English/code-switch weight: "weight 2.8 kg" or "2.8kg"
  const numMatch = text.match(/(?:weight|ഭാരം)?\s*(\d+(?:\.\d+)?)\s*(?:kg|kilo|കിലോ)/i);
  if (numMatch) {
    return numMatch[1];
  }
  return null;
}

/**
 * Risk flags and proposed (never automatic) actions for captured observations.
 * Shared by the on-device extractor and drafts returned by the backend.
 */
export function proposeActions(observations: ExtractedObservation[]): {
  risk_flags: string[];
  actions_proposed: ProposedAction[];
} {
  const value = (field: string) => observations.find((o) => o.field === field)?.value;
  const risk_flags: string[] = [];
  const actions_proposed: ProposedAction[] = [];

  const weight = parseFloat(value("weight") ?? "");
  if (Number.isFinite(weight) && weight < 2.5) {
    risk_flags.push("weight");
    actions_proposed.push({
      action_type: "referral",
      target: "ANM / CHO",
      params: { reason: "Low newborn weight observed (<2.5 kg)" },
    });
  }

  if (value("feeding_difficulty") === "present") {
    risk_flags.push("feeding_difficulty");
    actions_proposed.push({
      action_type: "escalate",
      target: "ANM / Medical Officer",
      params: { reason: "Reported feeding difficulty" },
    });
  }

  const systolic = parseInt(value("BP_systolic") ?? "", 10);
  const diastolic = parseInt(value("BP_diastolic") ?? "", 10);
  if (systolic >= 140 || diastolic >= 90) {
    risk_flags.push("BP_systolic", "BP_diastolic");
    actions_proposed.push({
      action_type: "follow_up",
      target: "ASHA / PHC",
      params: { reason: "Elevated BP reading recorded — verify and schedule follow-up" },
    });
  }

  return { risk_flags, actions_proposed };
}

export function extractObservations(
  rawUtterance: string,
  programme: Programme,
  patientReference: string,
  source: "spoken" | "typed" = "spoken"
): ExtractionDraft {
  const utterance = sanitizeUtterance(rawUtterance);
  const lower = utterance.toLowerCase();
  const observations: ExtractedObservation[] = [];

  // 1. Weight extraction (SSBSK)
  const weightVal = parseMalayalamWeightKg(utterance);
  if (weightVal !== null) {
    observations.push({
      field: "weight",
      value: weightVal,
      unit: "kg",
      source,
      needs_confirmation: true,
    });
  }

  // 2. Feeding difficulty extraction with negation preservation
  if (lower.includes("feeding difficulty")) {
    const isNegated =
      /\b(no|not|illaa|illa|absent)\b/i.test(lower) || utterance.includes("ഇല്ല");
    observations.push({
      field: "feeding_difficulty",
      value: isNegated ? "absent" : "present",
      unit: "",
      source,
      needs_confirmation: !isNegated,
    });
  }

  // 3. Temperature extraction
  const tempMatch = utterance.match(/(?:temp|temperature)\s*(\d{2,3}(?:\.\d+)?)\s*(?:f|c|°f|°c)?/i);
  if (tempMatch) {
    observations.push({
      field: "temperature",
      value: tempMatch[1],
      unit: "°F",
      source,
      needs_confirmation: true,
    });
  }

  // 4. BP extraction ("BP 140 by 90" or "BP 140/90")
  const bpMatch = utterance.match(/(?:bp|blood pressure)\s*(\d{2,3})\s*(?:by|\/|over)\s*(\d{2,3})/i);
  if (bpMatch) {
    const sys = bpMatch[1];
    const dia = bpMatch[2];
    observations.push(
      {
        field: "BP_systolic",
        value: sys,
        unit: "mmHg",
        source,
        needs_confirmation: true,
      },
      {
        field: "BP_diastolic",
        value: dia,
        unit: "mmHg",
        source,
        needs_confirmation: true,
      }
    );
  }

  // 5. Medicine name extraction
  const medMatch = utterance.match(
    /\b(metformin(?:\s+\d+\s*mg)?|amlodipine(?:\s+\d+\s*mg)?|losartan(?:\s+\d+\s*mg)?|atenolol(?:\s+\d+\s*mg)?)\b/i
  );
  if (medMatch) {
    observations.push({
      field: "medicine_name",
      value: medMatch[1],
      unit: "tablet",
      source,
      needs_confirmation: true,
    });
  }

  // 6. Facility visit completion
  if (lower.includes("facility visit") || lower.includes("phc visit")) {
    const visited = !/\b(no|not|illaa|missed)\b/i.test(lower);
    observations.push({
      field: "facility_visit_completed",
      value: visited ? "yes" : "no",
      unit: "",
      source,
      needs_confirmation: false,
    });
  }

  const { risk_flags, actions_proposed } = proposeActions(observations);
  const capturedFields = new Set(observations.map((o) => o.field));
  const requiredFields = PROGRAMME_REQUIRED_FIELDS[programme];
  const missing_required_fields = requiredFields.filter((f) => !capturedFields.has(f));

  const hasUnconfirmed = observations.some((o) => o.needs_confirmation);

  return {
    patient_reference: patientReference,
    programme,
    utterance_excerpt: utterance,
    observations,
    missing_required_fields,
    actions_proposed,
    review_status:
      observations.length > 0 && !hasUnconfirmed ? "ready_to_submit" : "needs_review",
    risk_flags,
    schema_version: "1.0",
  };
}

export interface SafetyGateResult {
  canSubmit: boolean;
  reasons: string[];
}

export function evaluateSafetyGates(
  identityConfirmed: boolean,
  draft: ExtractionDraft | undefined
): SafetyGateResult {
  const reasons: string[] = [];

  if (!identityConfirmed) {
    reasons.push("Confirm patient identity (≥2 identifiers) before submitting.");
  }

  if (!draft || draft.observations.length === 0) {
    reasons.push("Capture or enter at least one observation before submitting.");
  } else {
    const unconfirmedCritical = draft.observations.filter(
      (obs) =>
        obs.needs_confirmation &&
        (CRITICAL_FIELDS.has(obs.field) || obs.needs_confirmation)
    );
    if (unconfirmedCritical.length > 0) {
      reasons.push(
        `Confirm critical/unverified fields: ${unconfirmedCritical
          .map((o) => o.field)
          .join(", ")}.`
      );
    }
  }

  return {
    canSubmit: reasons.length === 0,
    reasons,
  };
}
