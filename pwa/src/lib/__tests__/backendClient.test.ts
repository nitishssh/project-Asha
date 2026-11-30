import { beforeEach, describe, expect, it } from "vitest";
import {
  BACKEND_URL,
  BackendError,
  draftFromBackend,
  extractOnServer,
  resetBackendSession,
  toBackendProgramme,
  transcribeOnServer,
  type BackendExtraction,
} from "../backendClient";
import type { HouseholdVisit } from "../../types/asha";

const visit = {
  id: "V-R01",
  patient_ref: "A001",
  programme: "ssbsk",
  assigned_to: "demo_rural_1",
} as HouseholdVisit;

function backendDraft(overrides: Partial<BackendExtraction> = {}): BackendExtraction {
  return {
    extractor: "claude",
    fallback_reason: null,
    programme: "newborn",
    patient_reference: "A001",
    original_utterance: "കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ ഇരുന്നൂറ് ഗ്രാം",
    fields: { weight: "2.2", temperature: null },
    evidence: { weight: "ഭാരം രണ്ട് കിലോ ഇരുന്നൂറ് ഗ്രാം" },
    missing_required_fields: ["temperature", "feeding_difficulty"],
    needs_confirmation: ["weight", "temperature"],
    ...overrides,
  };
}

type Call = { url: string; init: RequestInit };

function fakeFetch(responses: Array<{ status: number; body: unknown }>) {
  const calls: Call[] = [];
  const impl = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    const next = responses.shift();
    if (!next) throw new Error(`unexpected request to ${url}`);
    return new Response(JSON.stringify(next.body), { status: next.status });
  }) as unknown as typeof fetch;
  return { impl, calls };
}

const LOGIN_OK = { status: 200, body: { access_token: "token-1" } };

beforeEach(() => resetBackendSession());

describe("draftFromBackend", () => {
  it("keeps captured values with units and evidence, and proposes the low-weight referral", () => {
    const draft = draftFromBackend(backendDraft(), "ssbsk", "spoken");

    expect(draft.observations).toEqual([
      {
        field: "weight",
        value: "2.2",
        unit: "kg",
        source: "spoken",
        needs_confirmation: true,
        evidence: "ഭാരം രണ്ട് കിലോ ഇരുന്നൂറ് ഗ്രാം",
      },
    ]);
    expect(draft.missing_required_fields).toEqual(["temperature", "feeding_difficulty"]);
    expect(draft.risk_flags).toEqual(["weight"]);
    expect(draft.actions_proposed[0].action_type).toBe("referral");
    expect(draft.review_status).toBe("needs_review");
    expect(draft.extractor).toBe("claude");
  });

  it("maps NCD blood pressure from the regex fallback", () => {
    const draft = draftFromBackend(
      backendDraft({
        extractor: "rules_fallback",
        programme: "ncd",
        fields: { BP_systolic: "150", BP_diastolic: "95" },
        evidence: {},
        needs_confirmation: ["BP_systolic", "BP_diastolic"],
        missing_required_fields: [],
      }),
      "ncd",
      "typed"
    );

    expect(draft.observations.map((o) => [o.field, o.value, o.unit])).toEqual([
      ["BP_systolic", "150", "mmHg"],
      ["BP_diastolic", "95", "mmHg"],
    ]);
    expect(draft.observations[0]).not.toHaveProperty("evidence");
    expect(draft.risk_flags).toEqual(["BP_systolic", "BP_diastolic"]);
    expect(draft.extractor).toBe("rules_fallback");
  });
});

describe("extractOnServer", () => {
  it("logs in as the visit's demo ASHA and sends the backend programme name", async () => {
    const { impl, calls } = fakeFetch([LOGIN_OK, { status: 200, body: backendDraft() }]);

    const draft = await extractOnServer("ഭാരം 2.2 kg", visit, "typed", impl);

    expect(toBackendProgramme("ssbsk")).toBe("newborn");
    expect(calls[0].url).toBe(`${BACKEND_URL}/api/v1/auth/login`);
    expect(JSON.parse(calls[0].init.body as string).email).toBe("asha.rural@example.demo");
    expect(calls[1].url).toBe(`${BACKEND_URL}/api/v1/extract`);
    expect(JSON.parse(calls[1].init.body as string)).toEqual({
      programme: "newborn",
      patient_reference: "A001",
      utterance: "ഭാരം 2.2 kg",
    });
    expect((calls[1].init.headers as Record<string, string>).Authorization).toBe("Bearer token-1");
    expect(draft.observations[0].source).toBe("typed");
  });

  it("reuses the token, and logs in again once after a 401", async () => {
    const { impl, calls } = fakeFetch([
      LOGIN_OK,
      { status: 200, body: backendDraft() },
      { status: 401, body: { detail: "Invalid credentials or access token" } },
      { status: 200, body: { access_token: "token-2" } },
      { status: 200, body: backendDraft() },
    ]);

    await extractOnServer("a", visit, "typed", impl);
    await extractOnServer("b", visit, "typed", impl);

    expect(calls.map((c) => c.url.replace(BACKEND_URL, ""))).toEqual([
      "/api/v1/auth/login",
      "/api/v1/extract",
      "/api/v1/extract",
      "/api/v1/auth/login",
      "/api/v1/extract",
    ]);
    expect((calls[4].init.headers as Record<string, string>).Authorization).toBe("Bearer token-2");
  });

  it("throws BackendError with the server's message", async () => {
    const { impl } = fakeFetch([LOGIN_OK, { status: 404, body: { detail: "Assigned patient not found" } }]);

    await expect(extractOnServer("a", visit, "typed", impl)).rejects.toMatchObject({
      name: "BackendError",
      status: 404,
      message: "Assigned patient not found",
    });
  });

  it("reports an unreachable server as BackendError", async () => {
    const impl = (async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;

    const error = await extractOnServer("a", visit, "typed", impl).catch((e) => e);

    expect(error).toBeInstanceOf(BackendError);
    expect(error.status).toBeNull();
    expect(error.recovery).toBe("switch_to_typed_fallback");
  });
});

describe("transcribeOnServer", () => {
  it("uploads the WAV and returns the Google transcript", async () => {
    const { impl, calls } = fakeFetch([
      { status: 200, body: { utterance: "BP 140/90 mmHg", transcriber: "google", confidence: 0.82 } },
    ]);

    const result = await transcribeOnServer(new Blob(["RIFF"], { type: "audio/wav" }), impl);

    expect(result).toEqual({ utterance: "BP 140/90 mmHg", transcriber: "google", confidence: 0.82 });
    const form = calls[0].init.body as FormData;
    expect(form.get("input_mode")).toBe("voice");
    expect((form.get("audio_file") as File).name).toBe("ptt.wav");
  });

  it("flags simulation mode so the caller can switch to browser speech recognition", async () => {
    const { impl } = fakeFetch([
      { status: 200, body: { utterance: "SIMULATION ONLY: ...", transcriber: "simulation" } },
    ]);

    const result = await transcribeOnServer(new Blob([]), impl);

    expect(result.transcriber).toBe("simulation");
  });

  it("passes on the typed-fallback recovery from ASR errors", async () => {
    const { impl } = fakeFetch([
      {
        status: 504,
        body: { detail: { detail: "ASR request exceeded 15s read timeout.", recovery: "switch_to_typed_fallback" } },
      },
    ]);

    await expect(transcribeOnServer(new Blob([]), impl)).rejects.toMatchObject({
      status: 504,
      message: "ASR request exceeded 15s read timeout.",
      recovery: "switch_to_typed_fallback",
    });
  });
});
