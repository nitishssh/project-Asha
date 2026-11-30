/**
 * Calls to the FastAPI backend for speech-to-text and model extraction.
 * Every caller has an on-device fallback, so these functions throw BackendError
 * instead of returning partial results.
 */
import { getProgrammeTemplate } from "../data/programmeForms";
import type {
  ExtractedObservation,
  ExtractionDraft,
  ExtractorKind,
  HouseholdVisit,
  Programme,
} from "../types/asha";
import { proposeActions } from "./extractor";

export const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? "http://127.0.0.1:8080";
const TIMEOUT_MS = 20_000; // the backend's own provider timeout is 15s

type Fetch = typeof fetch;

/** Synthetic demo accounts from backend/auth.py. Never real credentials. */
const DEMO_ACCOUNTS: Record<HouseholdVisit["assigned_to"], { email: string; password: string }> = {
  demo_rural_1: { email: "asha.rural@example.demo", password: "demo-rural-123" },
  demo_urban_1: { email: "asha.urban@example.demo", password: "demo-urban-123" },
};

export class BackendError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
    readonly recovery: string | null = null
  ) {
    super(message);
    this.name = "BackendError";
  }
}

export interface BackendExtraction {
  extractor: Exclude<ExtractorKind, "on_device">;
  fallback_reason: string | null;
  programme: "newborn" | "ncd";
  patient_reference: string;
  original_utterance: string;
  fields: Record<string, string | null>;
  evidence: Record<string, string>;
  missing_required_fields: string[];
  needs_confirmation: string[];
}

export interface Transcription {
  utterance: string;
  transcriber: "google" | "whisper" | "simulation";
  confidence: number | null;
}

export function toBackendProgramme(programme: Programme): "newborn" | "ncd" {
  return programme === "ssbsk" ? "newborn" : "ncd";
}

/** Turn a backend draft into the review-screen draft. Only non-null values become observations. */
export function draftFromBackend(
  response: BackendExtraction,
  programme: Programme,
  source: "spoken" | "typed"
): ExtractionDraft {
  const units = new Map(getProgrammeTemplate(programme).fields.map((f) => [f.name, f.unit]));
  const confirm = new Set(response.needs_confirmation);
  const observations: ExtractedObservation[] = Object.entries(response.fields)
    .filter((entry): entry is [string, string] => entry[1] !== null)
    .map(([field, value]) => ({
      field,
      value,
      unit: units.get(field) ?? "",
      source,
      needs_confirmation: confirm.has(field),
      ...(response.evidence[field] ? { evidence: response.evidence[field] } : {}),
    }));
  const { risk_flags, actions_proposed } = proposeActions(observations);
  const hasUnconfirmed = observations.some((o) => o.needs_confirmation);

  return {
    patient_reference: response.patient_reference,
    programme,
    utterance_excerpt: response.original_utterance,
    observations,
    missing_required_fields: response.missing_required_fields,
    actions_proposed,
    review_status: observations.length > 0 && !hasUnconfirmed ? "ready_to_submit" : "needs_review",
    risk_flags,
    schema_version: "1.0",
    extractor: response.extractor,
  };
}

async function request(fetchImpl: Fetch, path: string, init: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetchImpl(`${BACKEND_URL}${path}`, { ...init, signal: controller.signal });
  } catch (err) {
    const timedOut = err instanceof DOMException && err.name === "AbortError";
    throw new BackendError(
      timedOut ? "The server took too long to respond." : "The server could not be reached.",
      null,
      "switch_to_typed_fallback"
    );
  } finally {
    clearTimeout(timer);
  }
}

async function failure(response: Response): Promise<BackendError> {
  let message = `Server error ${response.status}.`;
  let recovery: string | null = null;
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === "string") message = detail;
    else if (detail?.detail) message = String(detail.detail);
    if (detail?.recovery) recovery = String(detail.recovery);
  } catch {
    // Non-JSON error body; keep the generic message.
  }
  return new BackendError(message, response.status, recovery);
}

const tokens = new Map<string, string>();

async function login(fetchImpl: Fetch, persona: HouseholdVisit["assigned_to"]): Promise<string> {
  const response = await request(fetchImpl, "/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(DEMO_ACCOUNTS[persona]),
  });
  if (!response.ok) throw await failure(response);
  const token = (await response.json()).access_token as string;
  tokens.set(persona, token);
  return token;
}

/** Forget cached tokens (tests, persona switches). */
export function resetBackendSession(): void {
  tokens.clear();
}

export async function extractOnServer(
  text: string,
  visit: HouseholdVisit,
  source: "spoken" | "typed",
  fetchImpl: Fetch = fetch
): Promise<ExtractionDraft> {
  const body = JSON.stringify({
    programme: toBackendProgramme(visit.programme),
    patient_reference: visit.patient_ref,
    utterance: text,
  });
  const send = (token: string) =>
    request(fetchImpl, "/api/v1/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body,
    });

  let response = await send(tokens.get(visit.assigned_to) ?? (await login(fetchImpl, visit.assigned_to)));
  if (response.status === 401) {
    // Tokens expire after 30 minutes, and a server restart invalidates them.
    response = await send(await login(fetchImpl, visit.assigned_to));
  }
  if (!response.ok) throw await failure(response);
  return draftFromBackend((await response.json()) as BackendExtraction, visit.programme, source);
}

export async function transcribeOnServer(wav: Blob, fetchImpl: Fetch = fetch): Promise<Transcription> {
  const form = new FormData();
  form.append("input_mode", "voice");
  form.append("audio_file", wav, "ptt.wav");
  const response = await request(fetchImpl, "/api/v1/voice/capture", { method: "POST", body: form });
  if (!response.ok) throw await failure(response);
  const body = await response.json();
  return {
    utterance: body.utterance,
    transcriber:
      body.transcriber === "google"
        ? "google"
        : body.transcriber === "whisper"
        ? "whisper"
        : "simulation",
    confidence: body.confidence ?? null,
  };
}
