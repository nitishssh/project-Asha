import { AlertCircle, CheckCircle2, Clock, Mic, RefreshCw } from "lucide-react";
import { formatCacheAge } from "../lib/offlineCache";
import type { HouseholdVisit, LocalVisitState } from "../types/asha";

interface DayPlanProps {
  visits: HouseholdVisit[];
  visitStates: Record<string, LocalVisitState>;
  lastSynced: string;
  isOffline: boolean;
  onStartVisit: (visit: HouseholdVisit) => void;
}

export function DayPlan({
  visits,
  visitStates,
  lastSynced,
  isOffline,
  onStartVisit,
}: DayPlanProps) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Today&apos;s Assigned Visits</h2>
          <p className="text-xs text-slate-600">
            Cached {formatCacheAge(lastSynced)} ·{" "}
            <span className="font-mono">{lastSynced}</span>
          </p>
        </div>
        <div
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
            isOffline
              ? "bg-amber-100 text-amber-900"
              : "bg-emerald-100 text-emerald-900"
          }`}
        >
          <RefreshCw className="h-3.5 w-3.5" />
          {isOffline ? "Offline Cache Active" : "Online (Simulation)"}
        </div>
      </div>

      <div className="space-y-3">
        {visits.map((visit) => {
          const state = visitStates[visit.id];
          const status = state?.status ?? "due";
          return (
            <div
              key={visit.id}
              className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-md px-2 py-0.5 text-xs font-bold uppercase ${
                      visit.programme === "ssbsk"
                        ? "bg-teal-100 text-teal-900"
                        : "bg-indigo-100 text-indigo-900"
                    }`}
                  >
                    {visit.programme}
                  </span>
                  {visit.priority === "high" && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-rose-100 px-2 py-0.5 text-xs font-semibold text-rose-900">
                      <AlertCircle className="h-3 w-3" /> High Priority
                    </span>
                  )}
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                    {visit.patient_ref} · {visit.household_id}
                  </span>
                  {status === "completed" && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-900">
                      <CheckCircle2 className="h-3 w-3" /> Completed
                    </span>
                  )}
                  {status === "draft" && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
                      <Clock className="h-3 w-3" /> Draft Saved
                    </span>
                  )}
                  {status === "deferred" && (
                    <span className="rounded-md bg-slate-200 px-2 py-0.5 text-xs font-semibold text-slate-800">
                      Deferred
                    </span>
                  )}
                </div>
                <h3 className="text-base font-bold text-slate-900">
                  {visit.patient_name}{" "}
                  <span className="text-sm font-normal text-slate-600">
                    ({visit.age_display})
                  </span>
                </h3>
                <p className="text-sm text-slate-700">{visit.reason}</p>
                <p className="text-xs text-slate-500">
                  {visit.ward_or_panchayat} · Due: {visit.due_date}
                </p>
              </div>

              <button
                type="button"
                onClick={() => onStartVisit(visit)}
                className="inline-flex min-h-[48px] shrink-0 items-center justify-center gap-2 rounded-xl bg-teal-700 px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:scale-[0.99]"
              >
                <Mic className="h-4 w-4" />
                Start Visit
              </button>
            </div>
          );
        })}
      </div>
    </section>
  );
}
