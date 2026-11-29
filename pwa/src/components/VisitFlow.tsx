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
import { evaluateSafetyGates, extractObservations } from "../lib/extractor";
import { buildManualDraft, formatCacheAge } from "../lib/offlineCache";
import type {
  ExtractedObservation,
  ExtractionDraft,
  HouseholdVisit,
  LocalVisitState,
} from "../types/asha";

interface VisitFlowProps {
  visit: HouseholdVisit;
  allVisits: HouseholdVisit[];
  initialState?: LocalVisitState;
  isOffline: boolean;
  lastSynced: string;
  onBack: () => void;
  onSwitchVisit: (visit: HouseholdVisit) => void;
  onSaveDraft: (visitId: string, state: LocalVisitState) => void;
  onDeferVisit: (visitId: string, note: string) => void;
  onSubmitVisit: (
    visit: HouseholdVisit,
    draft: ExtractionDraft,
    createReferral: boolean,
    referralSummary: string
  ) => { receiptMessage: string; queuedOffline: boolean };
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
  onSwitchVisit,
  onSaveDraft,
  onDeferVisit,
  onSubmitVisit,
}: VisitFlowProps) {
  const [identityConfirmed, setIdentityConfirmed] = useState<boolean>(
    initialState?.identity_confirmed ?? false
  );
  const [showMismatchModal, setShowMismatchModal] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [deferNote, setDeferNote] = useState("");

  const [speechLang, setSpeechLang] = useState<"ml-IN" | "en-IN">("ml-IN");
  const [isListening, setIsListening] = useState(false);
  const [speechStatus, setSpeechStatus] = useState<string | null>(null);
  const [utterance, setUtterance] = useState<string>(
    initialState?.draft?.utterance_excerpt ?? ""
  );
  const [draft, setDraft] = useState<ExtractionDraft | undefined>(initialState?.draft);
  const [silentMode, setSilentMode] = useState(false);
  const [ttsStatus, setTtsStatus] = useState<string | null>(null);

  const [createReferral, setCreateReferral] = useState(false);
  const [referralSummary, setReferralSummary] = useState("");
  const [manualFields, setManualFields] = useState<Record<string, string>>({});
  const [submitResult, setSubmitResult] = useState<{
    receiptMessage: string;
    queuedOffline: boolean;
  } | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  const safetyGate = useMemo(
    () => evaluateSafetyGates(identityConfirmed, draft),
    [identityConfirmed, draft]
  );

  const handleExtract = (text: string, source: "spoken" | "typed") => {
    if (!text.trim()) return;
    const extracted = extractObservations(text, visit.programme, visit.patient_ref, source);
    setDraft(extracted);
    onSaveDraft(visit.id, {
      visit_id: visit.id,
      status: "draft",
      identity_confirmed: identityConfirmed,
      draft: extracted,
      updated_at: new Date().toISOString(),
    });
  };

  const handleTogglePushToTalk = () => {
    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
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
      handleExtract(transcript, "spoken");
      setSpeechStatus(`Captured (${speechLang}): "${transcript}"`);
    };
    rec.onerror = (err) => {
      setSpeechStatus(`ASR fallback (${err.error}) — edit or type utterance manually.`);
      setIsListening(false);
    };
    rec.onend = () => {
      setIsListening(false);
    };
    recognitionRef.current = rec;
    setIsListening(true);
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

  const filteredAssigned = allVisits.filter(
    (v) =>
      v.id !== visit.id &&
      (v.patient_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        v.patient_ref.toLowerCase().includes(searchQuery.toLowerCase()) ||
        v.household_id.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  return (
    <section className="space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-lg px-2 text-sm font-semibold text-teal-800 hover:bg-teal-50"
      >
        <ArrowLeft className="h-4 w-4" /> Back to Day Plan
      </button>

      {/* Safety Gate 1: Identity Confirmation Bar */}
      <div
        className={`rounded-xl border p-4 shadow-sm ${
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
                onClick={handleConfirmIdentity}
                className="min-h-[48px] rounded-xl bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800"
              >
                Confirm Identity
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
              Mismatch?
            </button>
          </div>
        </div>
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
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Voice Capture / Typed Fallback ({visit.programme.toUpperCase()})
              </h3>
              <p className="text-xs text-slate-600">
                Push-to-talk only (no passive listening). Works offline via Manual Draft Entry.
              </p>
            </div>
            <select
              aria-label="Speech recognition language"
              value={speechLang}
              onChange={(e) => setSpeechLang(e.target.value as "ml-IN" | "en-IN")}
              className="min-h-[44px] rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium"
            >
              <option value="ml-IN">Malayalam (ml-IN)</option>
              <option value="en-IN">English India (en-IN)</option>
            </select>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <button
              type="button"
              disabled={!identityConfirmed}
              onClick={handleTogglePushToTalk}
              className={`inline-flex min-h-[52px] items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-bold text-white transition ${
                !identityConfirmed
                  ? "cursor-not-allowed bg-slate-300 text-slate-600"
                  : isListening
                  ? "bg-rose-600 hover:bg-rose-700"
                  : "bg-teal-700 hover:bg-teal-800"
              }`}
            >
              {isListening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
              {isListening ? "Stop Recording" : "Push to Talk"}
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
              className="min-h-[52px] flex-1 rounded-xl border border-slate-300 px-3 text-sm disabled:bg-slate-100"
            />

            <button
              type="button"
              disabled={!identityConfirmed || !utterance.trim()}
              onClick={() => handleExtract(utterance, "typed")}
              className="min-h-[52px] rounded-xl bg-slate-900 px-4 py-3 text-sm font-bold text-white disabled:bg-slate-300"
            >
              Extract Fields
            </button>
          </div>

          {speechStatus && (
            <p className="text-xs font-medium text-teal-800">{speechStatus}</p>
          )}

          {/* 3 Sample Utterance Chips for Judges */}
          <div className="space-y-1.5 pt-1">
            <div className="text-xs font-semibold text-slate-500">
              Judge Quick-Test Sample Utterances:
            </div>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_UTTERANCES.map((sample) => (
                <button
                  key={sample.label}
                  type="button"
                  disabled={!identityConfirmed}
                  onClick={() => {
                    setUtterance(sample.text);
                    handleExtract(sample.text, "spoken");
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
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Structured Draft Review (Schema v{draft.schema_version})
              </h3>
              <p className="text-xs text-slate-600">
                Utterance: <span className="italic">&ldquo;{draft.utterance_excerpt}&rdquo;</span>
              </p>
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

          {ttsStatus && <p className="text-xs text-indigo-800">{ttsStatus}</p>}

          {/* Observations */}
          <div className="space-y-2">
            {draft.observations.length === 0 ? (
              <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                No structured fields recognized. Try editing the utterance or using a sample chip.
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
                          needs_confirmation: true,
                        })
                      }
                      className="w-28 rounded border border-slate-300 bg-white px-2 py-1 text-sm font-semibold"
                    />
                    {obs.unit && <span className="text-xs text-slate-600">{obs.unit}</span>}
                    <span className="rounded bg-white px-2 py-0.5 text-[11px] text-slate-600">
                      {obs.source}
                    </span>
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

          {/* Optional Referral */}
          <div className="rounded-lg border border-slate-200 p-3 space-y-2">
            <label className="flex items-center gap-2 text-sm font-semibold text-slate-800">
              <input
                type="checkbox"
                checked={createReferral}
                onChange={(e) => setCreateReferral(e.target.checked)}
                className="h-4 w-4"
              />
              Prepare Referral for ANM / CHO Inbox (Simulation)
            </label>
            {createReferral && (
              <input
                type="text"
                value={referralSummary}
                onChange={(e) => setReferralSummary(e.target.value)}
                placeholder="Brief referral handover note (no autonomous diagnosis)..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            )}
          </div>

          {/* Safety Gate 2 Status + Submit */}
          {!safetyGate.canSubmit && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <div className="font-bold">Submission Blocked by Safety Gate:</div>
                <ul className="list-disc pl-4">
                  {safetyGate.reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <button
            type="button"
            disabled={!safetyGate.canSubmit}
            onClick={handleSubmit}
            className="inline-flex min-h-[52px] w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-5 py-3 text-sm font-bold text-white shadow-sm hover:bg-teal-800 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
          >
            <Send className="h-4 w-4" />
            {isOffline ? "Queue Offline (Simulation)" : "Submit Reviewed Record (Simulation)"}
          </button>

          {submitResult && (
            <div
              className={`rounded-xl border p-4 text-sm ${
                submitResult.queuedOffline
                  ? "border-amber-300 bg-amber-50 text-amber-950"
                  : "border-emerald-300 bg-emerald-50 text-emerald-950"
              }`}
            >
              <div className="flex items-center gap-2 font-bold">
                <AlertTriangle className="h-4 w-4" />
                {submitResult.receiptMessage}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
