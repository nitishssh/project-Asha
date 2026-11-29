import { useEffect, useMemo, useState } from "react";
import { Wifi, WifiOff } from "lucide-react";
import { AnmInbox } from "./components/AnmInbox";
import { DayPlan } from "./components/DayPlan";
import { DaySummary } from "./components/DaySummary";
import { SupervisorView } from "./components/SupervisorView";
import { VisitFlow } from "./components/VisitFlow";
import { PERSONAS, SYNTHETIC_HOUSEHOLDS } from "./data/syntheticData";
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
  updateReferralStatus,
} from "./lib/storage";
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
  const [persona, setPersona] = useState<PersonaId>("demo_rural_1");
  const [ashaTab, setAshaTab] = useState<"day_plan" | "day_summary">("day_plan");
  const [activeVisit, setActiveVisit] = useState<HouseholdVisit | null>(null);

  const [browserOnline, setBrowserOnline] = useState<boolean>(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [simulateOffline, setSimulateOffline] = useState<boolean>(false);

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

    const receiptMessage = isOffline
      ? `SIMULATION ONLY (QUEUED OFFLINE): Saved locally with key ${idempotencyKey}. Will sync when online.`
      : `SIMULATION ONLY: Mock ${visit.programme.toUpperCase()} connector accepted (${receiptId}).`;

    const newJob: SyncJobRecord = {
      id: `job-${generateUuidV4().slice(0, 8)}`,
      idempotency_key: idempotencyKey,
      visit_id: visit.id,
      patient_ref: visit.patient_ref,
      programme: visit.programme,
      worker_id: visit.assigned_to,
      status: isOffline ? "queued_offline" : "simulation_delivered",
      receipt_id: isOffline ? undefined : receiptId,
      receipt_message: receiptMessage,
      created_at: nowIso,
      draft,
    };
    const nextJobs = isOffline
      ? enqueueOfflineJob(syncJobs, newJob)
      : [newJob, ...syncJobs];
    setSyncJobs(nextJobs);
    saveSyncJobs(nextJobs);

    if (!isOffline) {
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
        recipient: "ANM / CHO Inbox",
        summary: referralSummary,
        status: "pending_ack",
        simulation_only: true,
        created_at: nowIso,
        updated_at: nowIso,
      };
      const nextRefs = [newRef, ...referrals];
      setReferrals(nextRefs);
      saveReferrals(nextRefs);
    }

    return { receiptMessage, queuedOffline: isOffline };
  };

  const handleRetrySync = () => {
    if (isOffline) return;
    const nowIso = new Date().toISOString();
    const updatedJobs = syncJobs.map((job) => {
      if (job.status !== "queued_offline") return job;
      const receiptId = `sim-${generateUuidV4().slice(0, 8)}`;
      return {
        ...job,
        status: "simulation_delivered" as const,
        receipt_id: receiptId,
        receipt_message: `SIMULATION ONLY: Synced queued record (${receiptId}).`,
      };
    });
    setSyncJobs(updatedJobs);
    saveSyncJobs(updatedJobs);
    setLastSynced(nowIso);
    saveLastSynced(nowIso);
  };

  const handleUpdateReferral = (id: ReferralStatus extends never ? never : string, status: ReferralStatus) => {
    const updated = updateReferralStatus(id, status);
    setReferrals(updated);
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
          </div>
        </div>

        {/* 4-Persona Switcher */}
        <div className="mx-auto flex max-w-4xl gap-2 overflow-x-auto px-4 pb-3">
          {PERSONAS.map((p) => {
            const active = persona === p.id;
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
                onStartVisit={(v) => setActiveVisit(v)}
              />
            ) : (
              <DaySummary
                visits={personaVisits}
                visitStates={visitStates}
                referrals={referrals}
                syncJobs={syncJobs}
                isOffline={isOffline}
                onRetrySync={handleRetrySync}
              />
            )}
          </div>
        )}

        {persona === "anm_inbox" && (
          <AnmInbox referrals={referrals} onUpdateStatus={handleUpdateReferral} />
        )}

        {persona === "supervisor" && <SupervisorView />}
      </main>
    </div>
  );
}

export default App;
