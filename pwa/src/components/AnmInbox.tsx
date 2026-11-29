import type { ReferralStatus, SimulatedReferral } from "../types/asha";

interface AnmInboxProps {
  referrals: SimulatedReferral[];
  onUpdateStatus: (referralId: string, status: ReferralStatus) => void;
}

const STATUS_BADGE: Record<ReferralStatus, string> = {
  pending_ack: "bg-amber-100 text-amber-900",
  acknowledged: "bg-emerald-100 text-emerald-900",
  needs_clarification: "bg-rose-100 text-rose-900",
  closed: "bg-slate-200 text-slate-800",
};

export function AnmInbox({ referrals, onUpdateStatus }: AnmInboxProps) {
  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="text-lg font-bold text-slate-900">
          ANM / CHO Referral Inbox (Simulation)
        </h2>
        <p className="text-xs text-slate-600">
          Actions taken here immediately update the ASHA Day Summary. No autonomous clinical diagnosis is generated.
        </p>
      </div>

      {referrals.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-600">
          No referrals submitted yet. Switch to an ASHA persona, confirm identity &amp; fields, check &ldquo;Prepare Referral&rdquo;, and submit a visit.
        </div>
      ) : (
        <div className="space-y-3">
          {referrals.map((ref) => (
            <div
              key={ref.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-teal-100 px-2 py-0.5 text-xs font-bold uppercase text-teal-900">
                    {ref.programme}
                  </span>
                  <span className="font-mono text-xs font-bold text-slate-700">
                    {ref.patient_ref}
                  </span>
                  <span className="text-sm font-bold text-slate-900">
                    {ref.patient_name}
                  </span>
                </div>
                <span
                  className={`rounded-full px-3 py-0.5 text-xs font-bold ${
                    STATUS_BADGE[ref.status]
                  }`}
                >
                  {ref.status}
                </span>
              </div>

              <p className="text-sm text-slate-700">{ref.summary}</p>
              <p className="text-xs text-slate-500">
                From: {ref.from_worker} · SIMULATION ONLY
              </p>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => onUpdateStatus(ref.id, "acknowledged")}
                  className="min-h-[44px] rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-800"
                >
                  Acknowledge
                </button>
                <button
                  type="button"
                  onClick={() => onUpdateStatus(ref.id, "needs_clarification")}
                  className="min-h-[44px] rounded-lg bg-amber-600 px-3 py-2 text-xs font-bold text-white hover:bg-amber-700"
                >
                  Request Clarification
                </button>
                <button
                  type="button"
                  onClick={() => onUpdateStatus(ref.id, "closed")}
                  className="min-h-[44px] rounded-lg bg-slate-700 px-3 py-2 text-xs font-bold text-white hover:bg-slate-800"
                >
                  Close Referral
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
