import { CRITICAL_FIELDS, PROGRAMME_REQUIRED_FIELDS } from "../data/syntheticData";
import type {
  ExtractedObservation,
  ExtractionDraft,
  Programme,
  SyncJobRecord,
} from "../types/asha";

export interface CachedTaskSnapshot<T> {
  tasks: T[];
  cachedAtUtc: string;
}

export function formatCacheAge(
  cachedAtUtc: string,
  nowMs: number = Date.now()
): string {
  const parsed = Date.parse(cachedAtUtc);
  if (Number.isNaN(parsed)) {
    return "unknown age";
  }
  const diffSec = Math.max(0, Math.floor((nowMs - parsed) / 1000));
  if (diffSec < 60) return "Just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHrs = Math.floor(diffMin / 60);
  if (diffHrs < 24) return `${diffHrs}h ago`;
  const diffDays = Math.floor(diffHrs / 24);
  return `${diffDays}d ago`;
}

const FIELD_UNITS: Record<string, string> = {
  weight: "kg",
  temperature: "°C",
  BP_systolic: "mmHg",
  BP_diastolic: "mmHg",
  medicine_name: "tablet",
};

export function buildManualDraft(
  patientReference: string,
  programme: Programme,
  fields: Record<string, string>,
  confirmedFields: Set<string> = new Set()
): ExtractionDraft {
  const observations: ExtractedObservation[] = [];
  const captured = new Set<string>();
  const risk_flags: string[] = [];

  for (const [field, rawVal] of Object.entries(fields)) {
    const value = rawVal.trim();
    if (!value) continue;

    captured.add(field);
    const isCritical = CRITICAL_FIELDS.has(field);
    const needsConfirmation = isCritical && !confirmedFields.has(field);

    observations.push({
      field,
      value,
      unit: FIELD_UNITS[field] ?? "",
      source: "manual",
      needs_confirmation: needsConfirmation,
    });

    if (field === "weight" && parseFloat(value) < 2.5) {
      risk_flags.push("weight");
    }
    if (field === "BP_systolic" && parseInt(value, 10) >= 140) {
      risk_flags.push("BP_systolic");
    }
    if (field === "BP_diastolic" && parseInt(value, 10) >= 90) {
      risk_flags.push("BP_diastolic");
    }
  }

  const required = PROGRAMME_REQUIRED_FIELDS[programme];
  const missing_required_fields = required.filter((f) => !captured.has(f));
  const hasUnconfirmed = observations.some((o) => o.needs_confirmation);

  return {
    patient_reference: patientReference,
    programme,
    utterance_excerpt: "[Manual Draft Entry — Offline/No ASR]",
    observations,
    missing_required_fields,
    actions_proposed: [],
    review_status:
      observations.length > 0 && !hasUnconfirmed ? "ready_to_submit" : "needs_review",
    risk_flags,
    schema_version: "1.0",
  };
}

export function enqueueOfflineJob(
  queue: SyncJobRecord[],
  job: SyncJobRecord
): SyncJobRecord[] {
  if (queue.some((existing) => existing.idempotency_key === job.idempotency_key)) {
    return queue;
  }
  const offlineJob: SyncJobRecord = {
    ...job,
    status: "queued_offline",
  };
  return [offlineJob, ...queue];
}
