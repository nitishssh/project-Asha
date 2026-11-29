import { RefreshCw } from "lucide-react";
import type {
  HouseholdVisit,
  LocalVisitState,
  SimulatedReferral,
  SyncJobRecord,
} from "../types/asha";

interface DaySummaryProps {
  visits: HouseholdVisit[];
  visitStates: Record<string, LocalVisitState>;
  referrals: SimulatedReferral[];
  syncJobs: SyncJobRecord[];
  isOffline: boolean;
  onRetrySync: () => void;
}

export function DaySummary({
  visits,
  visitStates,
  referrals,
  syncJobs,
  isOffline,
  onRetrySync,
}: DaySummaryProps) {
  const visitIds = new Set(visits.map((v) => v.id));
  const completed = visits.filter((v) => visitStates[v.id]?.status === "completed").length;
  const drafts = visits.filter((v) => visitStates[v.id]?.status === "draft").length;
  const deferred = visits.filter((v) => visitStates[v.id]?.status === "deferred").length;

  const personaReferrals = referrals.filter((r) => visitIds.has(r.visit_id));
  const pendingRefs = personaReferrals.filter((r) => r.status === "pending_ack").length;
  const ackedRefs = personaReferrals.filter(
    (r) => r.status === "acknowledged" || r.status === "closed"
  ).length;

  const personaJobs = syncJobs.filter((j) => visitIds.has(j.visit_id));
  const queuedJobs = personaJobs.filter((j) => j.status === "queued_offline").length;
  const deliveredJobs = personaJobs.filter(
    (j) => j.status === "simulation_delivered"
  ).length;

  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="text-lg font-bold text-slate-900">
          Evening Day Summary &amp; Reconciliation
        </h2>
        <p className="text-xs text-slate-600">
          Honest local state — queued offline records are never shown as synced until confirmed.
        </p>

        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg bg-emerald-50 p-3">
            <div className="text-xs font-semibold text-emerald-800">Completed</div>
            <div className="text-2xl font-bold text-emerald-950">{completed}</div>
          </div>
          <div className="rounded-lg bg-amber-50 p-3">
            <div className="text-xs font-semibold text-amber-800">Pending Drafts</div>
            <div className="text-2xl font-bold text-amber-950">{drafts}</div>
          </div>
          <div className="rounded-lg bg-slate-100 p-3">
            <div className="text-xs font-semibold text-slate-700">Deferred</div>
            <div className="text-2xl font-bold text-slate-900">{deferred}</div>
          </div>
          <div className="rounded-lg bg-teal-50 p-3">
            <div className="text-xs font-semibold text-teal-800">Referrals (Ack / Pend)</div>
            <div className="text-2xl font-bold text-teal-950">
              {ackedRefs} / {pendingRefs}
            </div>
          </div>
        </div>
      </div>

      {/* Sync Queue */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Offline Queue &amp; Simulated Sync ({queuedJobs} Queued Offline · {deliveredJobs} Delivered)
            </h3>
            <p className="text-xs text-slate-600">
              Idempotency key format: <code>{`{patient_ref}:{YYYY-MM-DD}:{programme}:{uuid}`}</code>
            </p>
          </div>
          <button
            type="button"
            disabled={isOffline || queuedJobs === 0}
            onClick={onRetrySync}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-xs font-bold text-white disabled:bg-slate-300"
          >
            <RefreshCw className="h-4 w-4" />
            Sync Queued Items ({queuedJobs})
          </button>
        </div>

        {personaJobs.length === 0 ? (
          <p className="text-sm text-slate-500">No submissions yet for this persona.</p>
        ) : (
          <div className="space-y-2">
            {personaJobs.map((job) => (
              <div
                key={job.id}
                className="rounded-lg border border-slate-200 p-3 text-xs space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-bold text-slate-800">
                    {job.idempotency_key}
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-bold ${
                      job.status === "simulation_delivered"
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-amber-100 text-amber-900"
                    }`}
                  >
                    {job.status === "queued_offline"
                      ? "queued_offline (Not Synced)"
                      : "simulation_delivered"}
                  </span>
                </div>
                {job.receipt_message && (
                  <p className="text-slate-700">{job.receipt_message}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
