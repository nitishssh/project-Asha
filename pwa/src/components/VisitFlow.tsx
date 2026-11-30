import { useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Mic,
  MicOff,
  Search,
  Send,
  ShieldAlert,
  Volume2,
  VolumeX,
} from "lucide-react";
import { CRITICAL_FIELDS, SAMPLE_UTTERANCES } from "../data/syntheticData";
import { getProgrammeTemplate, validateChecklist } from "../data/programmeForms";
import { recoverFromAsrTimeout, resolveCaptureMode } from "../lib/asrFallback";
import { buildStructuredDraft, NOT_CAPTURED_LABEL } from "../lib/draftReview";
import { evaluateSafetyGates, extractObservations } from "../lib/extractor";
import {
  evaluateIdentityGate,
  searchAssignedCaseload,
  type IdentifierKey,
} from "../lib/identityGate";
import { BackendError, extractOnServer, transcribeOnServer } from "../lib/backendClient";
import { buildManualDraft, formatCacheAge } from "../lib/offlineCache";
import { MAX_RECORDING_SECONDS, recordingToWav } from "../lib/wav";
import type {
  ExtractedObservation,
  ExtractionDraft,
  ExtractorKind,
  HouseholdVisit,
  LocalVisitState,
} from "../types/asha";

const EXTRACTOR_LABELS: Record<ExtractorKind, string> = {
  openai: "Extracted by OpenAI",
  claude: "Extracted by Claude",
  rules: "Server rules (AI provider not configured)",
  rules_fallback: "Server rules (AI provider unavailable)",
  on_device: "On-device rules",
};

type CaptureState =
  | "locked"
  | "ready"
  | "listening"
  | "processing"
  | "transcribed"
  | "extracting"
  | "needs_review"
  | "error"
  | "offline";

const CAPTURE_STATE_LABELS: Record<CaptureState, string> = {
  locked: "Identity check required",
  ready: "Ready to listen",
  listening: "Listening",
  processing: "Processing audio",
  transcribed: "Transcript ready",
  extracting: "Extracting fields",
  needs_review: "Review fields",
  error: "Needs attention",
  offline: "Offline draft mode",
};

interface VisitFlowProps {
  visit: HouseholdVisit;
  allVisits: HouseholdVisit[];
  initialState?: LocalVisitState;
  isOffline: boolean;
  lastSynced: string;
  onBack: () => void;
  onSwitchToAnmInbox?: () => void;
  onSwitchVisit: (visit: HouseholdVisit) => void;
  onSaveDraft: (visitId: string, state: LocalVisitState) => void;
  onDeferVisit: (visitId: string, note: string) => void;
  onSubmitVisit: (
    visit: HouseholdVisit,
    draft: ExtractionDraft,
    createReferral: boolean,
    referralSummary: string
  ) => { receiptMessage: string; queuedOffline: boolean; failedSync?: boolean };
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function getSpeechRecognitionConstructor(): (new () => SpeechRecognitionLike) | null {
  const w = window as unknown as {
    SpeechRecognition?: new () => SpeechRecognitionLike;
    webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function VisitFlow({
  visit,
  allVisits,
  initialState,
  isOffline,
  lastSynced,
  onBack,
  onSwitchToAnmInbox,
  onSwitchVisit,
  onSaveDraft,
  onDeferVisit,
  onSubmitVisit,
}: VisitFlowProps) {
  const [identityConfirmed, setIdentityConfirmed] = useState<boolean>(
    initialState?.identity_confirmed ?? false
  );
  const [checkedIdentifiers, setCheckedIdentifiers] = useState<Set<IdentifierKey>>(
    () =>
      initialState?.identity_confirmed
        ? new Set<IdentifierKey>(["patient_name", "age_display", "household_id"])
        : new Set<IdentifierKey>()
  );
  const [showMismatchModal, setShowMismatchModal] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [deferNote, setDeferNote] = useState("");

  const [speechLang, setSpeechLang] = useState<"ml-IN" | "en-IN">("ml-IN");
  const [isListening, setIsListening] = useState(false);
  const [speechStatus, setSpeechStatus] = useState<string | null>(null);
  const [captureState, setCaptureState] = useState<CaptureState>(
    initialState?.identity_confirmed ? "ready" : "locked"
  );
  const [utterance, setUtterance] = useState<string>(
    initialState?.draft?.utterance_excerpt ?? ""
  );
  const [draft, setDraft] = useState<ExtractionDraft | undefined>(initialState?.draft);
  const [silentMode, setSilentMode] = useState(false);
  const [ttsStatus, setTtsStatus] = useState<string | null>(null);

  const [createReferral, setCreateReferral] = useState(false);
  const [explicitReferralApproval, setExplicitReferralApproval] = useState(false);
  const [referralSummary, setReferralSummary] = useState("");
  const [manualFields, setManualFields] = useState<Record<string, string>>({});
  const [forceTypedFallback, setForceTypedFallback] = useState(false);
  const [asrGateNotice, setAsrGateNotice] = useState<string | null>(null);
  const [submitResult, setSubmitResult] = useState<{
    receiptMessage: string;
    queuedOffline: boolean;
    failedSync?: boolean;
  } | null>(null);

  const [isExtracting, setIsExtracting] = useState(false);
  const [extractNotice, setExtractNotice] = useState<string | null>(null);
  // Server speech-to-text is tried first; once it reports it isn't set up, use the browser's.
  const [serverAsrUnavailable, setServerAsrUnavailable] = useState(false);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recordingTimerRef = useRef<number | null>(null);
  const extractRequestRef = useRef(0);

  const safetyGate = useMemo(
    () => evaluateSafetyGates(identityConfirmed, draft),
    [identityConfirmed, draft]
  );

  const handleExtract = async (text: string, source: "spoken" | "typed") => {
    if (!text.trim()) return;
    setCaptureState(isOffline ? "offline" : "extracting");
    const requestId = ++extractRequestRef.current;
    const onDevice = (): ExtractionDraft => ({
      ...extractObservations(text, visit.programme, visit.patient_ref, source),
      extractor: "on_device",
    });

    let extracted: ExtractionDraft;
    if (isOffline) {
      extracted = onDevice();
      setExtractNotice("Offline: fields extracted on this device.");
    } else {
      setIsExtracting(true);
      try {
        const server = await extractOnServer(text, visit, source);
        if (server.extractor === "claude" || server.extractor === "openai") {
          extracted = server;
          setExtractNotice(null);
        } else {
          // The on-device rules understand more (e.g. Malayalam number words) than the
          // server's regex fallback, so only a provider draft replaces them.
          extracted = onDevice();
          setExtractNotice(
            server.extractor === "rules_fallback"
              ? "AI extraction was unavailable — fields extracted on this device. Check every field."
              : "AI extraction isn't configured on the server — fields extracted on this device."
          );
        }
      } catch (err) {
        extracted = onDevice();
        const reason = err instanceof BackendError ? err.message : "unexpected error";
        setExtractNotice(`Server extraction unavailable (${reason}) — fields extracted on this device.`);
      } finally {
        if (requestId === extractRequestRef.current) setIsExtracting(false);
      }
    }
    // A newer extraction started while this one was in flight; keep the newer result.
    if (requestId !== extractRequestRef.current) return;

    setDraft(extracted);
    setCaptureState(extracted.observations.length > 0 ? "needs_review" : "transcribed");
    onSaveDraft(visit.id, {
      visit_id: visit.id,
      status: "draft",
      identity_confirmed: identityConfirmed,
      draft: extracted,
      updated_at: new Date().toISOString(),
    });
  };

  const stopServerRecording = () => {
    if (recordingTimerRef.current !== null) {
      window.clearTimeout(recordingTimerRef.current);
      recordingTimerRef.current = null;
    }
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
  };

  const startServerRecording = async () => {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setServerAsrUnavailable(true);
      setCaptureState("error");
      setSpeechStatus("Microphone access was blocked — allow it, use browser speech recognition, or type.");
      return;
    }

    const recorder = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      recorderRef.current = null;
      setIsListening(false);
      setSpeechStatus("Transcribing on the server...");
      setCaptureState("processing");
      try {
        const wav = await recordingToWav(new Blob(chunks, { type: recorder.mimeType }));
        const result = await transcribeOnServer(wav);
        if (result.transcriber !== "google") {
          setServerAsrUnavailable(true);
          setSpeechStatus(
            "Server speech-to-text isn't set up. Tap Push to Talk again to use the browser's speech recognition, or type."
          );
          setCaptureState("error");
          return;
        }
        setUtterance(result.utterance);
        const confidence =
          result.confidence === null ? "" : ` · confidence ${Math.round(result.confidence * 100)}%`;
        setSpeechStatus(`Transcribed (Google${confidence}): "${result.utterance}"`);
        setCaptureState("transcribed");
        await handleExtract(result.utterance, "spoken");
      } catch (err) {
        const reason = err instanceof BackendError ? err.message : "the recording could not be processed";
        setSpeechStatus(`Speech-to-text failed (${reason}) — re-record or type the observation.`);
        setCaptureState("error");
      }
    };

    recorderRef.current = recorder;
    recorder.start();
    setIsListening(true);
    setCaptureState("listening");
    setSpeechStatus(`Recording — tap Stop when done (max ${MAX_RECORDING_SECONDS}s).`);
    recordingTimerRef.current = window.setTimeout(stopServerRecording, MAX_RECORDING_SECONDS * 1000);
  };

  const handleTogglePushToTalk = () => {
    if (isListening) {
      if (recorderRef.current) {
        stopServerRecording();
      } else {
        recognitionRef.current?.stop();
        setIsListening(false);
      }
      return;
    }

    const canRecord = typeof MediaRecorder !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);
    if (!isOffline && !serverAsrUnavailable && canRecord) {
      void startServerRecording();
      return;
    }

    const RecognitionCtor = getSpeechRecognitionConstructor();
    if (!RecognitionCtor) {
      setSpeechStatus(
        "Browser SpeechRecognition is unavailable here — use typed input or the sample utterance chips below."
      );
      return;
    }

    const rec = new RecognitionCtor();
    rec.lang = speechLang;
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript ?? "";
      setUtterance(transcript);
      void handleExtract(transcript, "spoken");
      setSpeechStatus(`Captured (${speechLang}): "${transcript}"`);
    };
    rec.onerror = (err) => {
      setSpeechStatus(`ASR fallback (${err.error}) — edit or type utterance manually.`);
      setCaptureState("error");
      setIsListening(false);
    };
    rec.onend = () => {
      setIsListening(false);
    };
    recognitionRef.current = rec;
    setIsListening(true);
    setCaptureState("listening");
    setSpeechStatus(`Listening (${speechLang})...`);
    rec.start();
  };

  const handleObservationChange = (
    idx: number,
    patch: Partial<ExtractedObservation>
  ) => {
    if (!draft) return;
    const nextObs = draft.observations.map((obs, i) =>
      i === idx ? { ...obs, ...patch } : obs
    );
    const hasUnconfirmed = nextObs.some((o) => o.needs_confirmation);
    const nextDraft: ExtractionDraft = {
      ...draft,
      observations: nextObs,
      review_status: hasUnconfirmed ? "needs_review" : "ready_to_submit",
    };
    setDraft(nextDraft);
    onSaveDraft(visit.id, {
      visit_id: visit.id,
      status: "draft",
      identity_confirmed: identityConfirmed,
      draft: nextDraft,
      updated_at: new Date().toISOString(),
    });
  };

  const handleReadbackTts = () => {
    if (!draft || draft.observations.length === 0) return;
    if (silentMode) {
      setTtsStatus("Silent mode is ON — verify critical fields visually below.");
      return;
    }
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setTtsStatus("Web Speech TTS unavailable — switched to visual confirmation.");
      return;
    }
    const criticalLines = draft.observations
      .filter((o) => CRITICAL_FIELDS.has(o.field) || o.needs_confirmation)
      .map((o) => `${o.field.replace(/_/g, " ")}: ${o.value} ${o.unit}`.trim());
    const spokenText =
      criticalLines.length > 0
        ? `Please confirm: ${criticalLines.join(". ")}`
        : "All observations captured.";
    window.speechSynthesis.cancel();
    const msg = new SpeechSynthesisUtterance(spokenText);
    msg.lang = "en-IN";
    window.speechSynthesis.speak(msg);
    setTtsStatus(`Reading aloud: "${spokenText}"`);
  };

  const handleConfirmIdentity = () => {
    setIdentityConfirmed(true);
    setCaptureState(isOffline ? "offline" : "ready");
    setShowMismatchModal(false);
    onSaveDraft(visit.id, {
      visit_id: visit.id,
      status: draft ? "draft" : "due",
      identity_confirmed: true,
      draft,
      updated_at: new Date().toISOString(),
    });
  };

  const handleSubmit = () => {
    if (!safetyGate.canSubmit || !draft) return;
    const res = onSubmitVisit(
      visit,
      draft,
      createReferral,
      referralSummary || `Review requested for ${visit.patient_ref} (${visit.programme})`
    );
    setSubmitResult(res);
  };

  const identityCheck = useMemo(
    () => evaluateIdentityGate(visit, checkedIdentifiers, allVisits),
    [visit, checkedIdentifiers, allVisits]
  );

  const toggleIdentifier = (key: IdentifierKey) => {
    const next = new Set(checkedIdentifiers);
    if (next.has(key)) {
      next.delete(key);
    } else {
      next.add(key);
    }
    setCheckedIdentifiers(next);
    const check = evaluateIdentityGate(visit, next, allVisits);
    setIdentityConfirmed(check.verified);
    onSaveDraft(visit.id, {
      visit_id: visit.id,
      status: draft ? "draft" : "due",
      identity_confirmed: check.verified,
      draft,
      updated_at: new Date().toISOString(),
    });
  };

  const filteredAssigned = searchAssignedCaseload(
    allVisits,
    visit.assigned_to,
    searchQuery
  ).filter((v) => v.id !== visit.id);

  return (
    <section className="voice-flow space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-lg px-2 text-sm font-semibold text-teal-800 hover:bg-teal-50"
      >
        <ArrowLeft className="h-4 w-4" /> Back to Day Plan
      </button>

      {/* Safety Gate 1: Identity Confirmation Bar */}
      <div
        className={`rounded-xl border p-4 shadow-sm space-y-3 ${
          identityConfirmed
            ? "border-emerald-300 bg-emerald-50"
            : "border-amber-300 bg-amber-50"
        }`}
      >
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <div className="text-xs font-bold uppercase tracking-wide text-slate-600">
              Safety Gate 1 · Patient Identity (≥2 Identifiers)
            </div>
            <h2 className="text-lg font-bold text-slate-900">{visit.patient_name}</h2>
            <p className="text-sm text-slate-700">
              Age: <strong>{visit.age_display}</strong> · Household:{" "}
              <strong className="font-mono">{visit.household_id}</strong> · Ref:{" "}
              <strong className="font-mono">{visit.patient_ref}</strong>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {!identityConfirmed ? (
              <button
                type="button"
                onClick={() => {
                  setCheckedIdentifiers(
                    new Set<IdentifierKey>(["patient_name", "age_display", "household_id"])
                  );
                  handleConfirmIdentity();
                }}
                className="min-h-[48px] rounded-xl bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800"
              >
                Confirm ≥2 Identifiers
              </button>
            ) : (
              <span className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-bold text-white">
                <CheckCircle2 className="h-4 w-4" /> Identity Confirmed
              </span>
            )}
            <button
              type="button"
              onClick={() => setShowMismatchModal(true)}
              className="min-h-[48px] rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-100"
            >
              Mismatch / Ambiguity?
            </button>
          </div>
        </div>

        {/* Individual Identifier Verification Chips */}
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["patient_name", `Name: ${visit.patient_name}`],
              ["age_display", `Age: ${visit.age_display}`],
              ["household_id", `Household: ${visit.household_id}`],
            ] as Array<[IdentifierKey, string]>
          ).map(([key, label]) => {
            const checked = checkedIdentifiers.has(key);
            return (
              <button
                key={key}
                type="button"
                onClick={() => toggleIdentifier(key)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                  checked
                    ? "border-emerald-600 bg-emerald-100 text-emerald-950"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                }`}
              >
                {checked ? "✓ " : ""}
                {label}
              </button>
            );
          })}
        </div>

        {!identityConfirmed && (
          <p
            className={`text-xs font-semibold ${
              identityCheck.ambiguousNameMatch ? "text-rose-800" : "text-amber-900"
            }`}
          >
            {identityCheck.message}
          </p>
        )}
      </div>

      {/* 3-Option Identity Mismatch Resolution Modal */}
      {showMismatchModal && (
        <div className="rounded-xl border-2 border-rose-300 bg-white p-4 shadow-md space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-bold text-rose-900">
              Identity Mismatch Resolution (3 Options)
            </h3>
            <button
              type="button"
              onClick={() => setShowMismatchModal(false)}
              className="text-xs font-semibold text-slate-600 underline"
            >
              Close
            </button>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            {/* Option A */}
            <div className="rounded-lg border border-slate-200 p-3 space-y-2">
              <div className="text-xs font-bold uppercase text-emerald-800">
                (a) Confirm &amp; Proceed
              </div>
              <p className="text-xs text-slate-600">
                ASHA affirms this is the correct patient despite minor detail mismatch.
              </p>
              <button
                type="button"
                onClick={handleConfirmIdentity}
                className="w-full min-h-[44px] rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white"
              >
                Affirm &amp; Proceed
              </button>
            </div>

            {/* Option B */}
            <div className="rounded-lg border border-slate-200 p-3 space-y-2">
              <div className="text-xs font-bold uppercase text-teal-800">
                (b) Search Assigned List
              </div>
              <div className="relative">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Name, Ref, Household..."
                  className="w-full rounded-lg border border-slate-300 py-1.5 pl-8 pr-2 text-xs"
                />
              </div>
              <div className="max-h-28 space-y-1 overflow-y-auto">
                {filteredAssigned.map((alt) => (
                  <button
                    key={alt.id}
                    type="button"
                    onClick={() => {
                      setShowMismatchModal(false);
                      onSwitchVisit(alt);
                    }}
                    className="block w-full rounded bg-slate-100 px-2 py-1 text-left text-xs hover:bg-teal-100"
                  >
                    <strong>{alt.patient_ref}</strong> · {alt.patient_name}
                  </button>
                ))}
              </div>
            </div>

            {/* Option C */}
            <div className="rounded-lg border border-slate-200 p-3 space-y-2">
              <div className="text-xs font-bold uppercase text-amber-800">
                (c) Defer Visit
              </div>
              <input
                type="text"
                value={deferNote}
                onChange={(e) => setDeferNote(e.target.value)}
                placeholder="Reason (e.g. wrong household)"
                className="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              />
              <button
                type="button"
                onClick={() =>
                  onDeferVisit(
                    visit.id,
                    deferNote.trim() || "Identity could not be confirmed"
                  )
                }
                className="w-full min-h-[44px] rounded-lg bg-amber-600 px-3 py-2 text-xs font-bold text-white"
              >
                Save Deferred Note
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Offline Mode Banner + Manual Draft Entry OR Voice Capture */}
      {isOffline ? (
        <div className="rounded-xl border-2 border-amber-400 bg-amber-50 p-4 shadow-sm space-y-4">
          <div className="flex items-start gap-2 text-amber-950">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <div className="text-sm font-extrabold">
                Offline Mode — Showing cached tasks (cached {formatCacheAge(lastSynced)}) · Voice ASR unavailable offline; use Manual Draft Entry
              </div>
              <p className="text-xs text-amber-900">
                Push-to-talk cloud ASR is disabled while offline. Records saved here are stored locally as{" "}
                <code>queued_offline</code> until connectivity returns.
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-amber-200 bg-white p-3 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">
              Manual Draft Entry ({visit.programme.toUpperCase()})
            </h3>

            {visit.programme === "ssbsk" ? (
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Baby Weight (kg)
                  </label>
                  <input
                    type="text"
                    disabled={!identityConfirmed}
                    value={manualFields.weight ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({ ...p, weight: e.target.value }))
                    }
                    placeholder="e.g. 2.8"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Feeding Difficulty
                  </label>
                  <select
                    disabled={!identityConfirmed}
                    value={manualFields.feeding_difficulty ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({
                        ...p,
                        feeding_difficulty: e.target.value,
                      }))
                    }
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  >
                    <option value="">Select...</option>
                    <option value="absent">absent</option>
                    <option value="present">present</option>
                    <option value="not_assessed">not_assessed</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Temperature (°C)
                  </label>
                  <input
                    type="text"
                    disabled={!identityConfirmed}
                    value={manualFields.temperature ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({ ...p, temperature: e.target.value }))
                    }
                    placeholder="e.g. 36.8"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Notes
                  </label>
                  <input
                    type="text"
                    disabled={!identityConfirmed}
                    value={manualFields.notes ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({ ...p, notes: e.target.value }))
                    }
                    placeholder="Optional observation note"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
              </div>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    BP Systolic (mmHg)
                  </label>
                  <input
                    type="text"
                    disabled={!identityConfirmed}
                    value={manualFields.BP_systolic ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({ ...p, BP_systolic: e.target.value }))
                    }
                    placeholder="e.g. 140"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    BP Diastolic (mmHg)
                  </label>
                  <input
                    type="text"
                    disabled={!identityConfirmed}
                    value={manualFields.BP_diastolic ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({ ...p, BP_diastolic: e.target.value }))
                    }
                    placeholder="e.g. 90"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Facility Visit
                  </label>
                  <select
                    disabled={!identityConfirmed}
                    value={manualFields.facility_visit_completed ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({
                        ...p,
                        facility_visit_completed: e.target.value,
                      }))
                    }
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  >
                    <option value="">Select...</option>
                    <option value="yes">yes</option>
                    <option value="no">no</option>
                    <option value="not_assessed">not_assessed</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Medication Adherence
                  </label>
                  <select
                    disabled={!identityConfirmed}
                    value={manualFields.medication_adherence ?? ""}
                    onChange={(e) =>
                      setManualFields((p) => ({
                        ...p,
                        medication_adherence: e.target.value,
                      }))
                    }
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  >
                    <option value="">Select...</option>
                    <option value="regular">regular</option>
                    <option value="missed">missed</option>
                    <option value="not_assessed">not_assessed</option>
                  </select>
                </div>
              </div>
            )}

            <button
              type="button"
              disabled={!identityConfirmed}
              onClick={() => {
                const manualDraft = buildManualDraft(
                  visit.patient_ref,
                  visit.programme,
                  manualFields
                );
                setDraft(manualDraft);
                onSaveDraft(visit.id, {
                  visit_id: visit.id,
                  status: "draft",
                  identity_confirmed: identityConfirmed,
                  draft: manualDraft,
                  updated_at: new Date().toISOString(),
                });
              }}
              className="min-h-[48px] rounded-xl bg-amber-700 px-4 py-2 text-sm font-bold text-white hover:bg-amber-800 disabled:bg-slate-300"
            >
              Stage Manual Draft for Review
            </button>
          </div>
        </div>
      ) : (
        <div className="voice-capture-panel space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="voice-eyebrow">Voice note · {visit.programme.toUpperCase()}</div>
              <h3 className="text-2xl font-bold text-white">
                Tell me what happened
              </h3>
              <p className="text-sm text-slate-300">
                Tap once, speak naturally, then review every field.
              </p>
            </div>
            <select
              aria-label="Speech recognition language"
              value={speechLang}
              onChange={(e) => setSpeechLang(e.target.value as "ml-IN" | "en-IN")}
              className="voice-language-select min-h-[44px] rounded-lg px-3 text-sm font-medium"
            >
              <option value="ml-IN">Malayalam (ml-IN)</option>
              <option value="en-IN">English India (en-IN)</option>
            </select>
          </div>

          <div className="voice-state-row" aria-live="polite">
            <span className={`voice-state-dot voice-state-${captureState}`} aria-hidden="true" />
            <span>{CAPTURE_STATE_LABELS[captureState]}</span>
            {captureState === "listening" && <span className="voice-state-hint">Tap Stop when finished</span>}
          </div>

          {/* ASR Quality Gate (WER > 15% Demo Toggle + Timeout Recovery) */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
            <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-slate-800">
              <input
                type="checkbox"
                checked={forceTypedFallback}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setForceTypedFallback(checked);
                  const res = resolveCaptureMode({
                    wer: checked ? 0.2 : 0.05,
                    forceTypedFallback: checked,
                    isOffline,
                    speechSupported: Boolean(getSpeechRecognitionConstructor()),
                  });
                  setAsrGateNotice(checked ? res.reason : null);
                }}
                className="h-3.5 w-3.5"
              />
              Simulate WER &gt; 15% (Typed Fallback)
            </label>
            <button
              type="button"
              onClick={() => {
                setForceTypedFallback(true);
                const recovered = recoverFromAsrTimeout(manualFields);
                setManualFields(recovered.preservedFields);
                setAsrGateNotice(recovered.notice);
              }}
              className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 font-semibold text-amber-900 hover:bg-amber-100"
            >
              Simulate ASR Timeout
            </button>
          </div>

          {asrGateNotice && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-950">
              {asrGateNotice}
            </p>
          )}

          <div className="voice-input-row flex flex-col gap-2 sm:flex-row">
            <button
              type="button"
              disabled={!identityConfirmed || forceTypedFallback}
              onClick={handleTogglePushToTalk}
              className={`voice-primary-button inline-flex min-h-[60px] items-center justify-center gap-2 rounded-2xl px-5 py-3 text-sm font-bold text-white transition ${
                !identityConfirmed || forceTypedFallback
                  ? "cursor-not-allowed bg-slate-300 text-slate-600"
                  : isListening
                  ? "bg-rose-600 hover:bg-rose-700"
                  : "bg-teal-700 hover:bg-teal-800"
              }`}
            >
              {isListening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
              {forceTypedFallback
                ? "Voice Disabled (WER > 15%)"
                : isListening
                ? "Stop Recording"
                : "Push to Talk"}
            </button>

            <input
              type="text"
              disabled={!identityConfirmed}
              value={utterance}
              onChange={(e) => setUtterance(e.target.value)}
              placeholder={
                identityConfirmed
                  ? "Or type Malayalam/English observation here..."
                  : "Confirm identity above to unlock capture"
              }
              className="voice-transcript-input min-h-[60px] flex-1 rounded-2xl px-4 text-sm disabled:bg-slate-100"
            />

            <button
              type="button"
              disabled={!identityConfirmed || !utterance.trim() || isExtracting}
              onClick={() => void handleExtract(utterance, "typed")}
              className="voice-extract-button min-h-[60px] rounded-2xl px-4 py-3 text-sm font-bold text-white disabled:bg-slate-300"
            >
              {isExtracting ? "Extracting..." : "Extract Fields"}
            </button>
          </div>

          {speechStatus && (
            <p className="voice-status text-xs font-medium">{speechStatus}</p>
          )}
          {extractNotice && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-950">
              {extractNotice}
            </p>
          )}

          {/* 3 Sample Utterance Chips for Judges */}
          <div className="voice-suggestions space-y-1.5 pt-1">
            <div className="text-xs font-semibold">
              Try a quick note
            </div>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_UTTERANCES.map((sample) => (
                <button
                  key={sample.label}
                  type="button"
                  disabled={!identityConfirmed || isExtracting}
                  onClick={() => {
                    setUtterance(sample.text);
                    void handleExtract(sample.text, "spoken");
                  }}
                  className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-900 hover:bg-teal-100 disabled:opacity-50"
                >
                  {sample.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Structured Draft Review & TTS Readback */}
      {draft && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
          {(() => {
            const structured = buildStructuredDraft(
              visit.patient_ref,
              visit.programme,
              draft.utterance_excerpt,
              draft.observations
            );
            return (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold text-slate-900">
                      Structured Draft Review (Schema v{draft.schema_version})
                    </h3>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                        structured.reviewStatus === "ready_to_submit"
                          ? "bg-emerald-100 text-emerald-900"
                          : "bg-amber-100 text-amber-900"
                      }`}
                    >
                      {structured.reviewStatus === "ready_to_submit"
                        ? "Ready to Submit"
                        : "Needs Review"}
                    </span>
                    {draft.extractor && (
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                        {EXTRACTOR_LABELS[draft.extractor]}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSilentMode((prev) => !prev)}
                      className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${
                        silentMode
                          ? "border-amber-400 bg-amber-50 text-amber-900"
                          : "border-slate-300 bg-white text-slate-700"
                      }`}
                    >
                      {silentMode ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
                      {silentMode ? "Silent Mode: ON" : "Silent Mode: OFF"}
                    </button>
                    <button
                      type="button"
                      onClick={handleReadbackTts}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg bg-indigo-700 px-3 py-2 text-xs font-bold text-white hover:bg-indigo-800"
                    >
                      <Volume2 className="h-4 w-4" />
                      Read Critical Fields (TTS)
                    </button>
                  </div>
                </div>

                {/* Highlighted Original Utterance Excerpt */}
                <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-xs text-teal-950">
                  <span className="font-bold uppercase tracking-wide text-teal-800">
                    Original Utterance Excerpt:
                  </span>{" "}
                  <span className="italic">&ldquo;{draft.utterance_excerpt}&rdquo;</span>
                </div>
              </>
            );
          })()}

          {ttsStatus && <p className="text-xs text-indigo-800">{ttsStatus}</p>}

          {/* Observations */}
          <div className="space-y-2">
            {draft.observations.length === 0 ? (
              <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                No structured fields recognized. Missing fields remain marked{" "}
                <strong>{NOT_CAPTURED_LABEL}</strong>.
              </p>
            ) : (
              draft.observations.map((obs, idx) => (
                <div
                  key={`${obs.field}-${idx}`}
                  className={`flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 ${
                    obs.needs_confirmation
                      ? "border-amber-300 bg-amber-50"
                      : "border-emerald-200 bg-emerald-50"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-800">
                      {obs.field}
                    </span>
                    <input
                      type="text"
                      aria-label={`Value for ${obs.field}`}
                      value={obs.value}
                      onChange={(e) =>
                        handleObservationChange(idx, {
                          value: e.target.value,
                          source: "edited",
                          needs_confirmation: true,
                        })
                      }
                      className="w-28 rounded border border-slate-300 bg-white px-2 py-1 text-sm font-semibold"
                    />
                    {obs.unit && <span className="text-xs text-slate-600">{obs.unit}</span>}
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                        obs.source === "edited"
                          ? "bg-indigo-100 text-indigo-900"
                          : "bg-white text-slate-600"
                      }`}
                    >
                      {obs.source === "edited" ? "Edited" : obs.source}
                    </span>
                    {obs.evidence && obs.source !== "edited" && (
                      <span className="basis-full text-xs text-slate-600">
                        Heard: <span className="italic">&ldquo;{obs.evidence}&rdquo;</span>
                      </span>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      handleObservationChange(idx, {
                        needs_confirmation: !obs.needs_confirmation,
                      })
                    }
                    className={`min-h-[40px] rounded-lg px-3 py-1.5 text-xs font-bold ${
                      obs.needs_confirmation
                        ? "bg-amber-600 text-white hover:bg-amber-700"
                        : "bg-emerald-700 text-white"
                    }`}
                  >
                    {obs.needs_confirmation ? "Tap to Confirm Value" : "Confirmed ✓"}
                  </button>
                </div>
              ))
            )}
          </div>

          {/* Missing required fields */}
          {draft.missing_required_fields.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="text-xs font-bold uppercase text-slate-600">
                Missing Required Fields (Not Captured — Never Fabricated)
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {draft.missing_required_fields.map((field) => (
                  <span
                    key={field}
                    className="rounded bg-slate-200 px-2 py-0.5 font-mono text-xs text-slate-800"
                  >
                    {field}: Not captured
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Structured Programme Checklist (Required vs Optional + Not Assessed) */}
          {(() => {
            const template = getProgrammeTemplate(visit.programme);
            const obsByField = new Map(draft.observations.map((o) => [o.field, o]));
            const checklistStatus = validateChecklist(
              visit.programme,
              draft.observations.map((o) => ({
                field: o.field,
                value: o.value,
                confirmed: !o.needs_confirmation,
              }))
            );
            const setFieldValue = (fieldName: string, unit: string, value: string, confirmed: boolean) => {
              const existingIdx = draft.observations.findIndex((o) => o.field === fieldName);
              const nextObs = [...draft.observations];
              if (existingIdx >= 0) {
                nextObs[existingIdx] = {
                  ...nextObs[existingIdx],
                  value,
                  needs_confirmation: !confirmed,
                };
              } else {
                nextObs.push({
                  field: fieldName,
                  value,
                  unit,
                  source: "manual",
                  needs_confirmation: !confirmed,
                });
              }
              const nextDraft: ExtractionDraft = {
                ...draft,
                observations: nextObs,
                missing_required_fields: draft.missing_required_fields.filter((f) => f !== fieldName),
                review_status: nextObs.some((o) => o.needs_confirmation)
                  ? "needs_review"
                  : "ready_to_submit",
              };
              setDraft(nextDraft);
              onSaveDraft(visit.id, {
                visit_id: visit.id,
                status: "draft",
                identity_confirmed: identityConfirmed,
                draft: nextDraft,
                updated_at: new Date().toISOString(),
              });
            };

            const requiredSpecs = template.fields.filter((f) => f.required);
            const optionalSpecs = template.fields.filter((f) => !f.required);

            return (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-bold uppercase text-slate-700">
                    {template.title} (v{template.schema_version})
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                      checklistStatus.validForSubmission
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-amber-100 text-amber-900"
                    }`}
                  >
                    {checklistStatus.validForSubmission
                      ? "Checklist Complete"
                      : `${checklistStatus.missingRequiredFields.length} required missing`}
                  </span>
                </div>

                {checklistStatus.cbacAssessment && (
                  <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-700 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        CBAC Part A Score: {checklistStatus.cbacAssessment.partAScore}/
                        {checklistStatus.cbacAssessment.partAMaxScore}
                        {checklistStatus.cbacAssessment.scoreComplete ? "" : " (partial)"}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          checklistStatus.cbacAssessment.referralRecommended
                            ? "bg-amber-100 text-amber-900"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {checklistStatus.cbacAssessment.referralRecommended
                          ? "Protocol Screening Referral Triggered (Simulation)"
                          : "Routine Follow-up"}
                      </span>
                    </div>
                    {checklistStatus.cbacAssessment.partBReferralTriggers.length > 0 && (
                      <div className="text-[11px] text-amber-900">
                        Part B triggers:{" "}
                        {checklistStatus.cbacAssessment.partBReferralTriggers.join(", ")}
                      </div>
                    )}
                  </div>
                )}

                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase text-slate-600">
                    Required Fields ({requiredSpecs.length})
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {requiredSpecs.map((spec) => {
                      const obs = obsByField.get(spec.name);
                      return (
                        <div
                          key={spec.name}
                          className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold text-slate-900">
                              {spec.label} {spec.unit ? `(${spec.unit})` : ""}
                            </span>
                            {spec.critical && (
                              <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-900">
                                Critical
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center justify-between gap-1">
                            <span className="font-mono text-slate-700">
                              {obs ? obs.value : "Not captured"}
                            </span>
                            {spec.allow_not_assessed && (
                              <button
                                type="button"
                                onClick={() =>
                                  setFieldValue(spec.name, spec.unit, "not_assessed", true)
                                }
                                className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                              >
                                Not assessed
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase text-slate-600">
                    Optional Fields ({optionalSpecs.length})
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {optionalSpecs.map((spec) => {
                      const obs = obsByField.get(spec.name);
                      return (
                        <div
                          key={spec.name}
                          className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs flex items-center justify-between gap-2"
                        >
                          <div>
                            <span className="font-semibold text-slate-800">{spec.label}</span>
                            {spec.critical && (
                              <span className="ml-1.5 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-900">
                                Critical
                              </span>
                            )}
                            <div className="font-mono text-slate-600">
                              {obs ? obs.value : "Not captured"}
                            </div>
                          </div>
                          {spec.allow_not_assessed && (
                            <button
                              type="button"
                              onClick={() =>
                                setFieldValue(spec.name, spec.unit, "not_assessed", true)
                              }
                              className="shrink-0 rounded border border-slate-300 px-2 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                            >
                              Not assessed
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            );
          })()}

          {/* Optional Referral */}
          <div className="rounded-lg border border-slate-200 p-3 space-y-2">
            <label className="flex items-center gap-2 text-sm font-semibold text-slate-800">
              <input
                type="checkbox"
                checked={createReferral}
                onChange={(e) => {
                  setCreateReferral(e.target.checked);
                  if (!e.target.checked) setExplicitReferralApproval(false);
                }}
                className="h-4 w-4"
              />
              Prepare Referral for ANM / CHO Inbox (Simulation)
            </label>
            {createReferral && (
              <div className="space-y-2 pt-1">
                <input
                  type="text"
                  value={referralSummary}
                  onChange={(e) => setReferralSummary(e.target.value)}
                  placeholder="Brief referral handover note (no autonomous diagnosis)..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <label className="flex items-start gap-2 rounded-lg bg-amber-50 p-2.5 text-xs font-semibold text-amber-950">
                  <input
                    type="checkbox"
                    checked={explicitReferralApproval}
                    onChange={(e) => setExplicitReferralApproval(e.target.checked)}
                    className="mt-0.5 h-4 w-4"
                  />
                  <span>
                    I have reviewed these observations and approve sending this simulated referral to ANM
                  </span>
                </label>
              </div>
            )}
          </div>

          {/* Safety Gate 2 Status + Submit */}
          {(!safetyGate.canSubmit || (createReferral && !explicitReferralApproval)) && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <div className="font-bold">Submission Blocked by Safety Gate:</div>
                <ul className="list-disc pl-4">
                  {safetyGate.reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                  {createReferral && !explicitReferralApproval && (
                    <li>
                      Explicitly approve sending the referral to ANM before submitting.
                    </li>
                  )}
                </ul>
              </div>
            </div>
          )}

          <button
            type="button"
            disabled={!safetyGate.canSubmit || (createReferral && !explicitReferralApproval)}
            onClick={handleSubmit}
            className="inline-flex min-h-[52px] w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-5 py-3 text-sm font-bold text-white shadow-sm hover:bg-teal-800 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
          >
            <Send className="h-4 w-4" />
            {isOffline ? "Queue Offline (Simulation)" : "Submit Reviewed Record (Simulation)"}
          </button>

          {submitResult && (
            <div
              className={`rounded-xl border p-4 text-sm space-y-2 ${
                submitResult.failedSync
                  ? "border-rose-300 bg-rose-50 text-rose-950"
                  : submitResult.queuedOffline
                    ? "border-amber-300 bg-amber-50 text-amber-950"
                    : "border-emerald-300 bg-emerald-50 text-emerald-950"
              }`}
            >
              <div className="flex items-center gap-2 font-bold">
                <AlertTriangle className="h-4 w-4" />
                {submitResult.receiptMessage}
              </div>
              {createReferral && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-white p-3 text-xs text-slate-800">
                  <span className="font-bold text-amber-900">
                    SIMULATION ONLY Referral Queued (Pending ANM Ack)
                  </span>
                  {onSwitchToAnmInbox && (
                    <button
                      type="button"
                      onClick={onSwitchToAnmInbox}
                      className="rounded-lg bg-indigo-700 px-3 py-1.5 font-bold text-white hover:bg-indigo-800"
                    >
                      Switch to ANM Inbox Persona →
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
