import { useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Clock, Mic, RefreshCw } from "lucide-react";
import { filterAndSortDayPlan, getDayPlanCounts } from "../lib/dayPlan";
import { formatCacheAge } from "../lib/offlineCache";
import type { HouseholdVisit, LocalVisitState, Programme } from "../types/asha";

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
  const [programmeFilter, setProgrammeFilter] = useState<Programme | "all">("all");
  const [facilityFilter, setFacilityFilter] = useState<string>("");
  const [overdueOnly, setOverdueOnly] = useState<boolean>(false);

  const facilityOptions = useMemo(
    () => Array.from(new Set(visits.map((v) => v.wardOrFacility))).sort(),
    [visits]
  );

  const counts = useMemo(() => getDayPlanCounts(visits), [visits]);
  const visibleVisits = useMemo(
    () =>
      filterAndSortDayPlan(visits, {
        programme: programmeFilter,
        wardOrFacility: facilityFilter,
        overdueOnly,
      }),
    [visits, programmeFilter, facilityFilter, overdueOnly]
  );

  return (
    <section className="space-y-4">
      {/* Header with Last Synced & Provenance */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Today&apos;s Assigned Visits</h2>
          <p className="text-xs text-slate-600">
            Last synced: <span className="font-semibold">{formatCacheAge(lastSynced)}</span>{" "}
            (<span className="font-mono">{lastSynced}</span>) ·{" "}
            <span className="font-semibold text-amber-800">SIMULATION ONLY</span>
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

      {/* Summary Pills */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2">
          <div className="text-[11px] font-bold uppercase text-rose-800">Overdue</div>
          <div className="text-xl font-extrabold text-rose-950">{counts.overdue}</div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
          <div className="text-[11px] font-bold uppercase text-slate-600">Due Today</div>
          <div className="text-xl font-extrabold text-slate-900">{counts.dueToday}</div>
        </div>
        <div className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-2">
          <div className="text-[11px] font-bold uppercase text-teal-800">SSBSK</div>
          <div className="text-xl font-extrabold text-teal-950">{counts.ssbsk}</div>
        </div>
        <div className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2">
          <div className="text-[11px] font-bold uppercase text-indigo-800">NCD</div>
          <div className="text-xl font-extrabold text-indigo-950">{counts.ncd}</div>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap gap-1.5">
          {(["all", "ssbsk", "ncd"] as const).map((prog) => (
            <button
              key={prog}
              type="button"
              onClick={() => setProgrammeFilter(prog)}
              className={`min-h-[38px] rounded-lg px-3 text-xs font-bold uppercase transition ${
                programmeFilter === prog
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {prog === "all" ? "All Programmes" : prog}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by area or facility"
            value={facilityFilter}
            onChange={(e) => setFacilityFilter(e.target.value)}
            className="min-h-[38px] rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-semibold text-slate-800"
          >
            <option value="">All Areas / Facilities</option>
            {facilityOptions.map((loc) => (
              <option key={loc} value={loc}>
                {loc}
              </option>
            ))}
          </select>

          <label className="inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 text-xs font-semibold text-slate-800">
            <input
              type="checkbox"
              checked={overdueOnly}
              onChange={(e) => setOverdueOnly(e.target.checked)}
              className="h-3.5 w-3.5"
            />
            Overdue only
          </label>
        </div>
      </div>

      {/* Assigned Visit Cards */}
      <div className="space-y-3">
        {visibleVisits.map((visit) => {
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
                  {visit.isOverdue && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-rose-600 px-2 py-0.5 text-xs font-bold text-white">
                      <AlertCircle className="h-3 w-3" /> OVERDUE
                    </span>
                  )}
                  <span
                    className={`rounded-md px-2 py-0.5 text-xs font-bold uppercase ${
                      visit.priority === "high"
                        ? "bg-rose-100 text-rose-900"
                        : visit.priority === "medium"
                        ? "bg-amber-100 text-amber-900"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {visit.priority} priority
                  </span>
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
                <p className="text-sm font-medium text-slate-800">{visit.priorityRationale}</p>
                <p className="text-xs text-slate-500">
                  {visit.wardOrFacility} · Deadline:{" "}
                  <span className="font-mono">{visit.deadlineUtc}</span> · Source:{" "}
                  {visit.sourceProvenance}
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
