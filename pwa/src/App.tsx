import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Wifi, WifiOff } from "lucide-react";
import { AnmInbox } from "./components/AnmInbox";
import { DayPlan } from "./components/DayPlan";
import { DaySummary } from "./components/DaySummary";
import { DemoEntry } from "./components/DemoEntry";
import { SupervisorView } from "./components/SupervisorView";
import { VisitFlow } from "./components/VisitFlow";
import { PERSONAS, SYNTHETIC_HOUSEHOLDS } from "./data/syntheticData";
import { retrySyncJobs } from "./lib/daySummary";
import {
  createInitialNavState,
  openVoiceCapture,
  selectDemoPersona,
} from "./lib/personaNavigation";
import {
  buildIdempotencyKey,
  generateUuidV4,
  loadLastSynced,
  loadReferrals,
  loadSyncJobs,
  loadVisitStates,
  saveLastSynced,
  saveReferrals,
  saveSyncJobs,
  saveVisitStates,
} from "./lib/storage";
import { transitionReferral } from "./lib/referralWorkflow";
import { enqueueOfflineJob } from "./lib/offlineCache";
import type {
  ExtractionDraft,
  HouseholdVisit,
  LocalVisitState,
  PersonaId,
  ReferralStatus,
  SimulatedReferral,
  SyncJobRecord,
} from "./types/asha";

export function App() {
  const [navState, setNavState] = useState(() => createInitialNavState());
  const [persona, setPersona] = useState<PersonaId>("demo_rural_1");
  const [ashaTab, setAshaTab] = useState<"day_plan" | "day_summary">("day_plan");
  const [activeVisit, setActiveVisit] = useState<HouseholdVisit | null>(null);

  const [browserOnline, setBrowserOnline] = useState<boolean>(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [simulateOffline, setSimulateOffline] = useState<boolean>(false);
  const [simulateSyncFailure, setSimulateSyncFailure] = useState<boolean>(false);

  const [visitStates, setVisitStates] = useState<Record<string, LocalVisitState>>(
    () => loadVisitStates()
  );
  const [referrals, setReferrals] = useState<SimulatedReferral[]>(() =>
    loadReferrals()
  );
  const [syncJobs, setSyncJobs] = useState<SyncJobRecord[]>(() => loadSyncJobs());
  const [lastSynced, setLastSynced] = useState<string>(() => loadLastSynced());

  useEffect(() => {
    const onOnline = () => setBrowserOnline(true);
    const onOffline = () => setBrowserOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const isOffline = simulateOffline || !browserOnline;

  const personaVisits = useMemo(() => {
    if (persona !== "demo_rural_1" && persona !== "demo_urban_1") return [];
    return SYNTHETIC_HOUSEHOLDS.filter((h) => h.assigned_to === persona);
  }, [persona]);

  const handlePersonaChange = (next: PersonaId) => {
    setPersona(next);
    setActiveVisit(null);
    setAshaTab("day_plan");
    setNavState(selectDemoPersona(next));
  };

  const handleSaveDraft = (visitId: string, state: LocalVisitState) => {
    const next = { ...visitStates, [visitId]: state };
    setVisitStates(next);
    saveVisitStates(next);
  };

  const handleDeferVisit = (visitId: string, note: string) => {
    const next: Record<string, LocalVisitState> = {
      ...visitStates,
      [visitId]: {
        visit_id: visitId,
        status: "deferred",
        identity_confirmed: false,
        defer_note: note,
        updated_at: new Date().toISOString(),
      },
    };
    setVisitStates(next);
    saveVisitStates(next);
    setActiveVisit(null);
  };

  const handleSubmitVisit = (
    visit: HouseholdVisit,
    draft: ExtractionDraft,
    createReferral: boolean,
    referralSummary: string
  ) => {
    const nowIso = new Date().toISOString();
    const idempotencyKey = buildIdempotencyKey(visit.patient_ref, visit.programme);
    const receiptId = `sim-${generateUuidV4().slice(0, 8)}`;

    const nextVisitStates: Record<string, LocalVisitState> = {
      ...visitStates,
      [visit.id]: {
        visit_id: visit.id,
        status: "completed",
        identity_confirmed: true,
        draft,
        updated_at: nowIso,
      },
    };
    setVisitStates(nextVisitStates);
    saveVisitStates(nextVisitStates);

    const shouldFail = !isOffline && simulateSyncFailure;
    const jobStatus = isOffline
      ? "queued_offline"
      : shouldFail
        ? "simulation_failed"
        : "simulation_delivered";

    const receiptMessage = isOffline
      ? `SIMULATION ONLY (QUEUED OFFLINE): Saved locally with key ${idempotencyKey}. Will sync when online.`
      : shouldFail
        ? `SIMULATION ONLY (FAILED): Mock ${visit.programme.toUpperCase()} connector failed. Retry from Evening Summary with preserved key ${idempotencyKey}.`
        : `SIMULATION ONLY: Mock ${visit.programme.toUpperCase()} connector accepted (${receiptId}).`;

    const newJob: SyncJobRecord = {
      id: `job-${generateUuidV4().slice(0, 8)}`,
      idempotency_key: idempotencyKey,
      visit_id: visit.id,
      patient_ref: visit.patient_ref,
      programme: visit.programme,
      worker_id: visit.assigned_to,
      status: jobStatus,
      receipt_id: jobStatus === "simulation_delivered" ? receiptId : undefined,
      receipt_message: receiptMessage,
      error_message: shouldFail ? receiptMessage : undefined,
      retry_count: 0,
      last_attempt_utc: isOffline ? undefined : nowIso,
      created_at: nowIso,
      draft,
    };
    const nextJobs = isOffline
      ? enqueueOfflineJob(syncJobs, newJob)
      : [newJob, ...syncJobs];
    setSyncJobs(nextJobs);
    saveSyncJobs(nextJobs);

    if (jobStatus === "simulation_delivered") {
      setLastSynced(nowIso);
      saveLastSynced(nowIso);
    }

    if (createReferral) {
      const newRef: SimulatedReferral = {
        id: `ref-${generateUuidV4().slice(0, 8)}`,
        visit_id: visit.id,
        patient_ref: visit.patient_ref,
        patient_name: visit.patient_name,
        programme: visit.programme,
        from_worker: visit.assigned_to,
        recipient: "demo_anm_1",
        summary: referralSummary,
        reviewed_observations: draft.observations,
        status: "pending_ack",
        status_history: [
          {
            from_status: null,
            to_status: "pending_ack",
            actor_id: visit.assigned_to,
            actor_role: "asha",
            note: "Explicitly approved by ASHA; queued in simulated ANM inbox.",
            timestamp_utc: nowIso,
          },
        ],
        receipt_id: receiptId,
        simulation_only: true,
        created_at: nowIso,
        updated_at: nowIso,
      };
      const nextRefs = [newRef, ...referrals];
      setReferrals(nextRefs);
      saveReferrals(nextRefs);
    }

    return { receiptMessage, queuedOffline: isOffline, failedSync: shouldFail };
  };

  const handleRetrySync = (jobId?: string) => {
    if (isOffline) return;
    const nowIso = new Date().toISOString();
    const updatedJobs = retrySyncJobs(syncJobs, {
      targetJobId: jobId,
      workerId: persona,
      isOffline,
      simulateFailure: simulateSyncFailure,
      generateReceiptId: () => `sim-${generateUuidV4().slice(0, 8)}`,
      nowUtc: nowIso,
    });
    const newlyDelivered = updatedJobs.some(
      (job, idx) =>
        job.status === "simulation_delivered" &&
        syncJobs[idx]?.status !== "simulation_delivered"
    );
    setSyncJobs(updatedJobs);
    saveSyncJobs(updatedJobs);
    if (newlyDelivered) {
      setLastSynced(nowIso);
      saveLastSynced(nowIso);
    }
  };

  const handleTransitionReferral = (
    referralId: string,
    newStatus: ReferralStatus,
    note?: string,
    outcomeNote?: string
  ) => {
    const updated = referrals.map((r) =>
      r.id === referralId
        ? transitionReferral(r, newStatus, "demo_anm_1", note, outcomeNote)
        : r
    );
    setReferrals(updated);
    saveReferrals(updated);
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      {/* Persistent Top Simulation Banner */}
      <div className="bg-amber-400 px-4 py-2 text-center text-xs font-extrabold tracking-wide text-slate-950">
        SIMULATION ONLY — Synthetic Demo Data · Not a Government Clinical Product
      </div>

      {/* Header & Persona Switcher */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-4xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-lg font-extrabold text-teal-900">
              ASHA Voice Copilot (PWA Demo)
            </h1>
            <p className="text-xs text-slate-600">
              Speak once, verify once · Speech-to-workflow assistant
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {navState.screen !== "demo_entry" && (
              <button
                type="button"
                onClick={() => {
                  setActiveVisit(null);
                  setNavState(createInitialNavState());
                }}
                className="inline-flex min-h-[40px] items-center rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-100"
              >
                Switch Persona
              </button>
            )}
            <button
              type="button"
              onClick={() => setSimulateOffline((prev) => !prev)}
              className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border px-3 text-xs font-bold ${
                isOffline
                  ? "border-amber-400 bg-amber-100 text-amber-950"
                  : "border-slate-300 bg-white text-slate-700"
              }`}
            >
              {isOffline ? <WifiOff className="h-3.5 w-3.5" /> : <Wifi className="h-3.5 w-3.5" />}
              {simulateOffline ? "Simulated Offline: ON" : "Simulate Offline Mode"}
            </button>
            <button
              type="button"
              onClick={() => setSimulateSyncFailure((prev) => !prev)}
              className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border px-3 text-xs font-bold ${
                simulateSyncFailure
                  ? "border-rose-400 bg-rose-100 text-rose-950"
                  : "border-slate-300 bg-white text-slate-700"
              }`}
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              {simulateSyncFailure ? "Sync Failure Sim: ON" : "Simulate Sync Failure"}
            </button>
          </div>
        </div>

        {/* 4-Persona Switcher */}
        <div className="mx-auto flex max-w-4xl gap-2 overflow-x-auto px-4 pb-3">
          {PERSONAS.map((p) => {
            const active = navState.screen !== "demo_entry" && persona === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => handlePersonaChange(p.id)}
                className={`min-h-[44px] shrink-0 rounded-xl border px-3.5 py-2 text-left transition ${
                  active
                    ? "border-teal-700 bg-teal-700 text-white shadow-sm"
                    : "border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100"
                }`}
              >
                <div className="text-xs font-bold">{p.label}</div>
                <div
                  className={`text-[11px] ${
                    active ? "text-teal-100" : "text-slate-500"
                  }`}
                >
                  {p.roleLabel}
                </div>
              </button>
            );
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-4xl px-4 pt-5">
        {navState.screen === "demo_entry" ? (
          <DemoEntry onSelectPersona={handlePersonaChange} />
        ) : (
          <>
            {(persona === "demo_rural_1" || persona === "demo_urban_1") && (
              <div className="space-y-4">
                {!activeVisit && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setAshaTab("day_plan")}
                      className={`min-h-[44px] rounded-xl px-4 text-sm font-bold ${
                        ashaTab === "day_plan"
                          ? "bg-slate-900 text-white"
                          : "border border-slate-300 bg-white text-slate-700"
                      }`}
                    >
                      Day Plan
                    </button>
                    <button
                      type="button"
                      onClick={() => setAshaTab("day_summary")}
                      className={`min-h-[44px] rounded-xl px-4 text-sm font-bold ${
                        ashaTab === "day_summary"
                          ? "bg-slate-900 text-white"
                          : "border border-slate-300 bg-white text-slate-700"
                      }`}
                    >
                      Evening Summary
                    </button>
                  </div>
                )}

                {activeVisit ? (
                  <VisitFlow
                    visit={activeVisit}
                    allVisits={personaVisits}
                    initialState={visitStates[activeVisit.id]}
                    isOffline={isOffline}
                    lastSynced={lastSynced}
                    onBack={() => setActiveVisit(null)}
                    onSwitchToAnmInbox={() => {
                      setActiveVisit(null);
                      handlePersonaChange("anm_inbox");
                    }}
                    onSwitchVisit={(next) => setActiveVisit(next)}
                    onSaveDraft={handleSaveDraft}
                    onDeferVisit={handleDeferVisit}
                    onSubmitVisit={handleSubmitVisit}
                  />
                ) : ashaTab === "day_plan" ? (
                  <DayPlan
                    visits={personaVisits}
                    visitStates={visitStates}
                    lastSynced={lastSynced}
                    isOffline={isOffline}
                    onStartVisit={(v) => {
                      setActiveVisit(v);
                      setNavState((prev) => openVoiceCapture(prev, v.id));
                    }}
                  />
                ) : (
                  <DaySummary
                    personaId={persona}
                    visits={personaVisits}
                    visitStates={visitStates}
                    referrals={referrals}
                    syncJobs={syncJobs}
                    isOffline={isOffline}
                    onRetrySync={handleRetrySync}
                    onOpenVisit={(v) => {
                      setActiveVisit(v);
                      setNavState((prev) => openVoiceCapture(prev, v.id));
                    }}
                  />
                )}
              </div>
            )}

            {persona === "anm_inbox" && (
              <AnmInbox
                referrals={referrals}
                onTransitionStatus={handleTransitionReferral}
                onSwitchToAsha={() => {
                  handlePersonaChange("demo_rural_1");
                  setAshaTab("day_summary");
                }}
              />
            )}

            {persona === "supervisor" && <SupervisorView />}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
