import { useEffect, useMemo, useState } from "react";
import { FollowUpTasks } from "./FollowUpTasks";
import type { FollowUpTask } from "../types/asha";
import {
  AlertOctagon,
  Copy,
  Download,
  FileWarning,
  RefreshCw,
} from "lucide-react";
import {
  buildDaySummaryExport,
  computeDaySummary,
  formatDaySummaryText,
} from "../lib/daySummary";
import type {
  HouseholdVisit,
  LocalVisitState,
  PersonaId,
  SimulatedReferral,
  SyncJobRecord,
} from "../types/asha";

interface DaySummaryProps {
  personaId: PersonaId;
  visits: HouseholdVisit[];
  visitStates: Record<string, LocalVisitState>;
  referrals: SimulatedReferral[];
  syncJobs: SyncJobRecord[];
  isOffline: boolean;
  onRetrySync: (jobId?: string) => void;
  onOpenVisit?: (visit: HouseholdVisit) => void;
}

export function DaySummary({
  personaId,
  visits,
  visitStates,
  referrals,
  syncJobs,
  isOffline,
  onRetrySync,
  onOpenVisit,
}: DaySummaryProps) {
  const [copyNotice, setCopyNotice] = useState("");

  const [followUps, setFollowUps] = useState<FollowUpTask[]>(() => {
    try {
      const stored = JSON.parse(localStorage.getItem("asha.followUps.v1") ?? "[]");
      return Array.isArray(stored) ? stored : [];
    } catch {
      return [];
    }
  });
  const [saveError, setSaveError] = useState(false);

  useEffect(() => {
    try {
      localStorage.setItem("asha.followUps.v1", JSON.stringify(followUps));
      setSaveError(false);
    } catch {
      setSaveError(true);
    }
  }, [followUps]);

  const summary = useMemo(
    () =>
      computeDaySummary({
        personaId,
        visits,
        visitStates,
        referrals,
        syncJobs,
        followUps,
      }),
    [personaId, visits, visitStates, referrals, syncJobs, followUps]
  );

  const { totals } = summary;
  const pendingRetryCount = totals.queuedOffline + totals.failedSync;

  const handleCopySummary = async () => {
    const text = formatDaySummaryText(summary);
    try {
      await navigator.clipboard.writeText(text);
      setCopyNotice("Summary copied.");
    } catch {
      setCopyNotice("Clipboard unavailable. Use Export JSON to save the summary.");
    }
  };

  const handleDownloadJson = () => {
    const payload = buildDaySummaryExport(summary);
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `asha-day-summary-${personaId}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Evening Day Summary &amp; Reconciliation
            </h2>
            <p className="text-xs text-slate-600">
              Honest local state — queued offline and failed sync records are never shown as synced until confirmed.
            </p>
            <p className="mt-1 text-[11px] font-medium text-slate-500">
              Provenance: {summary.sourceProvenance} · Last synced:{" "}
              {summary.lastSyncedUtc ?? "Not synced yet"}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleCopySummary}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-100"
            >
              <Copy className="h-3.5 w-3.5" />
              Copy Summary
            </button>
            <button
              type="button"
              onClick={handleDownloadJson}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-bold text-white hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" />
              Export JSON (Provenance)
            </button>
          </div>
        </div>

        {/* 6 Core Issue #17 / PRD Totals */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-lg bg-emerald-50 p-3">
            <div className="text-xs font-semibold text-emerald-800">Completed</div>
            <div className="text-2xl font-bold text-emerald-950">
              {totals.completed}
            </div>
            <div className="text-[11px] text-emerald-700">
              of {totals.assignedTotal} assigned
            </div>
          </div>
          <div className="rounded-lg bg-amber-50 p-3">
            <div className="text-xs font-semibold text-amber-800">Drafts</div>
            <div className="text-2xl font-bold text-amber-950">{totals.draft}</div>
            <div className="text-[11px] text-amber-700">
              {totals.draftsNeedsReview} review · {totals.draftsReadyToSubmit} ready
            </div>
          </div>
          <div className="rounded-lg bg-slate-100 p-3">
            <div className="text-xs font-semibold text-slate-700">Deferred</div>
            <div className="text-2xl font-bold text-slate-900">
              {totals.deferred}
            </div>
            <div className="text-[11px] text-slate-600">Needs follow-up visit</div>
          </div>
          <div className="rounded-lg bg-indigo-50 p-3">
            <div className="text-xs font-semibold text-indigo-800">Follow-ups</div>
            <div className="text-2xl font-bold text-indigo-950">
              {totals.followUp}
            </div>
            <div className="text-[11px] text-indigo-700">Proposed tasks</div>
          </div>
          <div className="rounded-lg bg-teal-50 p-3">
            <div className="text-xs font-semibold text-teal-800">Referrals</div>
            <div className="text-2xl font-bold text-teal-950">
              {totals.referralTotal}
            </div>
            <div className="text-[11px] text-teal-700">
              {totals.referralsUnresolved} unresolved · {totals.referralByStatus.closed} closed
            </div>
          </div>
          <div
            className={`rounded-lg p-3 ${
              totals.failedSync > 0 ? "bg-rose-50" : "bg-slate-50"
            }`}
          >
            <div
              className={`text-xs font-semibold ${
                totals.failedSync > 0 ? "text-rose-800" : "text-slate-700"
              }`}
            >
              Failed Syncs
            </div>
            <div
              className={`text-2xl font-bold ${
                totals.failedSync > 0 ? "text-rose-950" : "text-slate-900"
              }`}
            >
              {totals.failedSync}
            </div>
            <div
              className={`text-[11px] ${
                totals.failedSync > 0 ? "text-rose-700" : "text-slate-600"
              }`}
            >
              {totals.queuedOffline} queued offline
            </div>
          </div>
        </div>
      </div>

      {/* Failed Sync Reconciliation */}
      {summary.failedSyncJobs.length > 0 && (
        <div className="rounded-xl border-2 border-rose-300 bg-rose-50 p-4 shadow-sm space-y-3">
          <div className="flex items-center gap-2 text-rose-950">
            <AlertOctagon className="h-4 w-4 shrink-0" />
            <h3 className="text-sm font-bold">
              Failed Sync Submissions ({summary.failedSyncJobs.length})
            </h3>
          </div>
          <div className="space-y-2">
            {summary.failedSyncJobs.map((job) => (
              <div
                key={job.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-white p-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="font-mono font-bold text-slate-900">
                    {job.patient_ref} ({job.programme.toUpperCase()}) · {job.idempotency_key}
                  </div>
                  <div className="text-rose-800">
                    {job.error_message ?? job.receipt_message ?? "Connector failure"}
                  </div>
                </div>
                <button
                  type="button"
                  disabled={isOffline}
                  onClick={() => onRetrySync(job.id)}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-rose-700 px-3 py-1.5 font-bold text-white hover:bg-rose-800 disabled:bg-slate-300"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry Sync
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Pending Drafts & Deferred Visits */}
      {(summary.pendingDraftVisits.length > 0 || summary.deferredVisits.length > 0) && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <FileWarning className="h-4 w-4 text-amber-700" />
            <h3 className="text-sm font-bold text-slate-900">
              Visits Requiring Reconciliation ({summary.pendingDraftVisits.length} Drafts ·{" "}
              {summary.deferredVisits.length} Deferred)
            </h3>
          </div>
          <div className="space-y-2">
            {summary.pendingDraftVisits.map(({ visit, state }) => (
              <div
                key={visit.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">
                    {visit.patient_name} ({visit.patient_ref})
                  </span>{" "}
                  · Draft ({state.draft?.review_status ?? "needs_review"})
                </div>
                {onOpenVisit && (
                  <button
                    type="button"
                    onClick={() => onOpenVisit(visit)}
                    className="rounded-lg bg-amber-700 px-3 py-1.5 font-bold text-white hover:bg-amber-800"
                  >
                    Resume Draft
                  </button>
                )}
              </div>
            ))}
            {summary.deferredVisits.map(({ visit, state }) => (
              <div
                key={visit.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">
                    {visit.patient_name} ({visit.patient_ref})
                  </span>{" "}
                  · Deferred: {state.defer_note ?? "Identity could not be confirmed"}
                </div>
                {onOpenVisit && (
                  <button
                    type="button"
                    onClick={() => onOpenVisit(visit)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-bold text-slate-800 hover:bg-slate-100"
                  >
                    Revisit
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Referral Status Breakdown */}
      {summary.personaReferrals.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-2">
          <h3 className="text-sm font-bold text-slate-900">
            Referral Reconciliation ({totals.referralTotal} Total ·{" "}
            {totals.referralByStatus.pending_ack} Pending Ack ·{" "}
            {totals.referralByStatus.needs_clarification} Needs Clarification ·{" "}
            {totals.referralByStatus.accepted} Accepted ·{" "}
            {totals.referralByStatus.closed} Closed)
          </h3>
          <div className="space-y-1.5">
            {summary.personaReferrals.map((ref) => (
              <div
                key={ref.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-2.5 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">
                    {ref.patient_name} ({ref.patient_ref})
                  </span>{" "}
                  — {ref.summary}
                </div>
                <span className="rounded-full bg-teal-100 px-2.5 py-0.5 font-bold text-teal-900">
                  {ref.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {copyNotice && <p role="status" className="text-sm text-slate-700">{copyNotice}</p>}

      <FollowUpTasks
        key={personaId}
        ownerId={personaId}
        visits={summary.completedVisits}
        tasks={summary.followUps}
        onCreate={(task) => setFollowUps((current) => [...current, task])}
        onComplete={(id) => setFollowUps((current) => current.map((task) =>
          task.id === id && task.ownerId === personaId ? { ...task, status: "completed" } : task
        ))}
      />
      {saveError && <p role="alert">Follow-up changes could not be saved on this device.</p>}

      {/* Sync Queue */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Offline Queue &amp; Simulated Sync ({totals.queuedOffline} Queued Offline ·{" "}
              {totals.failedSync} Failed · {totals.deliveredSync} Delivered)
            </h3>
            <p className="text-xs text-slate-600">
              Idempotency key format: <code>{`{patient_ref}:{YYYY-MM-DD}:{programme}:{uuid}`}</code>
            </p>
          </div>
          <button
            type="button"
            disabled={isOffline || pendingRetryCount === 0}
            onClick={() => onRetrySync()}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-xs font-bold text-white disabled:bg-slate-300"
          >
            <RefreshCw className="h-4 w-4" />
            Sync Queued &amp; Failed ({pendingRetryCount})
          </button>
        </div>

        {summary.personaJobs.length === 0 ? (
          <p className="text-sm text-slate-500">No submissions yet for this persona.</p>
        ) : (
          <div className="space-y-2">
            {summary.personaJobs.map((job) => (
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
                        : job.status === "simulation_failed"
                          ? "bg-rose-100 text-rose-900"
                          : "bg-amber-100 text-amber-900"
                    }`}
                  >
                    {job.status === "queued_offline"
                      ? "queued_offline (Not Synced)"
                      : job.status === "simulation_failed"
                        ? "simulation_failed (Retry Needed)"
                        : "simulation_delivered"}
                  </span>
                </div>
                {(job.error_message || job.receipt_message) && (
                  <p className="text-slate-700">
                    {job.error_message ?? job.receipt_message}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
