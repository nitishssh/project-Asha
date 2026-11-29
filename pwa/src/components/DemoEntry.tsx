import { ClipboardList, ShieldCheck, Stethoscope, UserCheck } from "lucide-react";
import { PERSONAS, SYNTHETIC_HOUSEHOLDS } from "../data/syntheticData";
import { filterAndSortDayPlan } from "../lib/dayPlan";
import type { PersonaId } from "../types/asha";

interface DemoEntryProps {
  onSelectPersona: (personaId: PersonaId) => void;
}

export function DemoEntry({ onSelectPersona }: DemoEntryProps) {
  const ruralVisits = filterAndSortDayPlan(
    SYNTHETIC_HOUSEHOLDS.filter((h) => h.assigned_to === "demo_rural_1")
  );
  const urbanVisits = filterAndSortDayPlan(
    SYNTHETIC_HOUSEHOLDS.filter((h) => h.assigned_to === "demo_urban_1")
  );

  const primaryPersonas = [
    {
      meta: PERSONAS.find((p) => p.id === "demo_rural_1")!,
      count: ruralVisits.length,
      nextPatient: ruralVisits[0]?.patient_name ?? "None",
      nextRef: ruralVisits[0]?.patient_ref ?? "",
    },
    {
      meta: PERSONAS.find((p) => p.id === "demo_urban_1")!,
      count: urbanVisits.length,
      nextPatient: urbanVisits[0]?.patient_name ?? "None",
      nextRef: urbanVisits[0]?.patient_ref ?? "",
    },
  ];

  return (
    <section className="space-y-5">
      <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-4 text-center shadow-sm">
        <div className="text-xs font-extrabold uppercase tracking-wide text-amber-950">
          DEMO DATA ONLY — Synthetic Rural &amp; Urban ASHA Accounts · No Real Sign-Up or Patient Access
        </div>
        <p className="mt-1 text-xs text-amber-900">
          ≤2-Tap UX: Tap a synthetic ASHA persona below (Tap 1), then tap &ldquo;Start Visit&rdquo; on the Day Plan (Tap 2) to open Voice Capture.
        </p>
      </div>

      {/* Primary ASHA Personas */}
      <div className="grid gap-4 sm:grid-cols-2">
        {primaryPersonas.map(({ meta, count, nextPatient, nextRef }) => (
          <button
            key={meta.id}
            type="button"
            onClick={() => onSelectPersona(meta.id)}
            className="flex flex-col justify-between gap-3 rounded-2xl border-2 border-teal-200 bg-white p-5 text-left shadow-sm transition hover:border-teal-600 hover:shadow-md active:scale-[0.99]"
          >
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-100 px-2.5 py-0.5 text-[11px] font-bold text-teal-900">
                <UserCheck className="h-3.5 w-3.5" />
                {meta.roleLabel} · Synthetic Demo
              </div>
              <h2 className="text-lg font-extrabold text-slate-900">{meta.label}</h2>
              <p className="text-xs text-slate-600">{meta.area}</p>
            </div>

            <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
              <div>
                Assigned Caseload: <strong>{count} synthetic visits</strong>
              </div>
              <div>
                Top Priority Next: <strong>{nextPatient}</strong>{" "}
                <span className="font-mono text-slate-500">({nextRef})</span>
              </div>
            </div>

            <div className="text-xs font-bold text-teal-800">
              Tap 1: Open Day Plan →
            </div>
          </button>
        ))}
      </div>

      {/* Secondary Judge Switcher */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
          Secondary Judge Views (Simulation)
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onSelectPersona("anm_inbox")}
            className="flex items-center gap-3 rounded-xl border border-slate-200 p-3.5 text-left hover:bg-slate-50"
          >
            <Stethoscope className="h-5 w-5 text-indigo-700 shrink-0" />
            <div>
              <div className="text-sm font-bold text-slate-900">ANM / CHO Inbox</div>
              <div className="text-xs text-slate-600">
                Acknowledge or clarify referrals submitted by ASHA personas
              </div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onSelectPersona("supervisor")}
            className="flex items-center gap-3 rounded-xl border border-slate-200 p-3.5 text-left hover:bg-slate-50"
          >
            <ShieldCheck className="h-5 w-5 text-emerald-700 shrink-0" />
            <div>
              <div className="text-sm font-bold text-slate-900">Supervisor View</div>
              <div className="text-xs text-slate-600">
                Live aggregate task status, documentation gaps &amp; audit trail
              </div>
            </div>
          </button>
        </div>
      </div>

      <div className="flex items-center justify-center gap-2 text-xs text-slate-500">
        <ClipboardList className="h-4 w-4" />
        <span>All accounts and records are synthetic MVP fixtures.</span>
      </div>
    </section>
  );
}
