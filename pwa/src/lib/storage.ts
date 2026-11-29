import type {
  LocalVisitState,
  Programme,
  ReferralStatus,
  SimulatedReferral,
  SyncJobRecord,
} from "../types/asha";

const STORAGE_KEYS = {
  visits: "asha_pwa_visits_v1",
  referrals: "asha_pwa_referrals_v1",
  syncJobs: "asha_pwa_sync_jobs_v1",
  lastSynced: "asha_pwa_last_synced_v1",
};

export function generateUuidV4(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

/**
 * PRD idempotency key format: {patient_ref}:{YYYY-MM-DD}:{programme}:{uuid4}
 * Always uses UTC ISO date (never locale-formatted).
 */
export function buildIdempotencyKey(
  patientRef: string,
  programme: Programme,
  date: Date = new Date(),
  uuid: string = generateUuidV4()
): string {
  const utcDate = date.toISOString().slice(0, 10);
  return `${patientRef}:${utcDate}:${programme}:${uuid}`;
}

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson<T>(key: string, value: T): void {
  localStorage.setItem(key, JSON.stringify(value));
}

export function loadVisitStates(): Record<string, LocalVisitState> {
  return readJson<Record<string, LocalVisitState>>(STORAGE_KEYS.visits, {});
}

export function saveVisitStates(states: Record<string, LocalVisitState>): void {
  writeJson(STORAGE_KEYS.visits, states);
}

export function loadReferrals(): SimulatedReferral[] {
  return readJson<SimulatedReferral[]>(STORAGE_KEYS.referrals, []);
}

export function saveReferrals(referrals: SimulatedReferral[]): void {
  writeJson(STORAGE_KEYS.referrals, referrals);
}

export function updateReferralStatus(
  referralId: string,
  status: ReferralStatus
): SimulatedReferral[] {
  const current = loadReferrals();
  const updated = current.map((ref) =>
    ref.id === referralId
      ? { ...ref, status, updated_at: new Date().toISOString() }
      : ref
  );
  saveReferrals(updated);
  return updated;
}

export function loadSyncJobs(): SyncJobRecord[] {
  return readJson<SyncJobRecord[]>(STORAGE_KEYS.syncJobs, []);
}

export function saveSyncJobs(jobs: SyncJobRecord[]): void {
  writeJson(STORAGE_KEYS.syncJobs, jobs);
}

export function loadLastSynced(): string {
  return readJson<string>(STORAGE_KEYS.lastSynced, "2026-11-30T08:00:00Z");
}

export function saveLastSynced(iso: string): void {
  writeJson(STORAGE_KEYS.lastSynced, iso);
}
