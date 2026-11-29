import { useState } from "react";
import { ArrowLeft, ChevronDown, ChevronUp } from "lucide-react";
import { getAllowedNextStatuses } from "../lib/referralWorkflow";
import type { ReferralStatus, SimulatedReferral } from "../types/asha";

interface AnmInboxProps {
  referrals: SimulatedReferral[];
  onTransitionStatus: (
    referralId: string,
    newStatus: ReferralStatus,
    note?: string,
    outcomeNote?: string
  ) => void;
  onSwitchToAsha?: () => void;
}

const STATUS_BADGE: Record<ReferralStatus, { cls: string; label: string }> = {
  pending_ack: { cls: "bg-amber-100 text-amber-900", label: "Pending Ack" },
  acknowledged: { cls: "bg-sky-100 text-sky-900", label: "Acknowledged" },
  accepted: { cls: "bg-emerald-100 text-emerald-900", label: "Accepted" },
  needs_clarification: { cls: "bg-rose-100 text-rose-900", label: "Needs Clarification" },
  closed: { cls: "bg-slate-200 text-slate-800", label: "Closed" },
};

export function AnmInbox({
  referrals,
  onTransitionStatus,
  onSwitchToAsha,
}: AnmInboxProps) {
  const [outcomeNotes, setOutcomeNotes] = useState<Record<string, string>>({});
  const [expandedTimeline, setExpandedTimeline] = useState<Record<string, boolean>>({});

  const unresolvedCount = referrals.filter((r) => r.status !== "closed").length;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <h2 className="text-lg font-bold text-slate-900">
            ANM / CHO Referral Inbox (Simulation)
          </h2>
          <p className="text-xs text-slate-600">
            Unresolved referrals: <strong>{unresolvedCount}</strong> · Observations only — no AI diagnosis.
          </p>
        </div>
        {onSwitchToAsha && (
          <button
            type="button"
            onClick={onSwitchToAsha}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 text-xs font-bold text-slate-800 hover:bg-slate-100"
          >
            <ArrowLeft className="h-4 w-4" />
            Switch back to ASHA Persona
          </button>
        )}
      </div>

      {referrals.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-600">
          No referrals submitted yet. Switch to an ASHA persona, confirm identity &amp; fields, check &ldquo;Prepare Referral&rdquo; + explicit approval, and submit a visit.
        </div>
      ) : (
        <div className="space-y-3">
          {referrals.map((ref) => {
            const allowedNext = getAllowedNextStatuses(ref.status);
            const badge = STATUS_BADGE[ref.status];
            const timelineOpen = Boolean(expandedTimeline[ref.id]);
            const outcomeNote = outcomeNotes[ref.id] ?? "";

            return (
              <div
                key={ref.id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-teal-100 px-2 py-0.5 text-xs font-bold uppercase text-teal-900">
                      {ref.programme}
                    </span>
                    <span className="font-mono text-xs font-bold text-slate-700">
                      {ref.patient_ref}
                    </span>
                    <span className="text-sm font-bold text-slate-900">
                      {ref.patient_name}
                    </span>
                    <span className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-900">
                      SIMULATION ONLY {ref.receipt_id ? `· ${ref.receipt_id}` : ""}
                    </span>
                  </div>
                  <span className={`rounded-full px-3 py-0.5 text-xs font-bold ${badge.cls}`}>
                    {badge.label}
                  </span>
                </div>

                <p className="text-sm font-medium text-slate-800">{ref.summary}</p>

                {ref.reviewed_observations && ref.reviewed_observations.length > 0 && (
                  <div className="rounded-lg bg-slate-50 p-2.5 text-xs">
                    <div className="font-bold text-slate-600">
                      Reviewed Observations (Observations only — no AI diagnosis):
                    </div>
                    <div className="mt-1 flex flex-wrap gap-2">
                      {ref.reviewed_observations.map((obs, idx) => (
                        <span
                          key={`${obs.field}-${idx}`}
                          className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-slate-800"
                        >
                          {obs.field}: {obs.value} {obs.unit}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <p className="text-xs text-slate-500">From: {ref.from_worker}</p>

                {/* Allowed Step-by-Step Transitions */}
                {allowedNext.length > 0 && (
                  <div className="space-y-2 pt-1">
                    {allowedNext.includes("closed") && (
                      <input
                        type="text"
                        value={outcomeNote}
                        onChange={(e) =>
                          setOutcomeNotes((p) => ({ ...p, [ref.id]: e.target.value }))
                        }
                        placeholder="Required outcome note before closing referral..."
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                      />
                    )}
                    <div className="flex flex-wrap gap-2">
                      {allowedNext.includes("acknowledged") && (
                        <button
                          type="button"
                          onClick={() =>
                            onTransitionStatus(ref.id, "acknowledged", "Received by ANM inbox")
                          }
                          className="min-h-[44px] rounded-lg bg-sky-700 px-3 py-2 text-xs font-bold text-white hover:bg-sky-800"
                        >
                          Acknowledge
                        </button>
                      )}
                      {allowedNext.includes("accepted") && (
                        <button
                          type="button"
                          onClick={() =>
                            onTransitionStatus(ref.id, "accepted", "Accepted for PHC review")
                          }
                          className="min-h-[44px] rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-800"
                        >
                          Accept Referral
                        </button>
                      )}
                      {allowedNext.includes("needs_clarification") && (
                        <button
                          type="button"
                          onClick={() =>
                            onTransitionStatus(
                              ref.id,
                              "needs_clarification",
                              "Need clarification on measurements"
                            )
                          }
                          className="min-h-[44px] rounded-lg bg-amber-600 px-3 py-2 text-xs font-bold text-white hover:bg-amber-700"
                        >
                          Request Clarification
                        </button>
                      )}
                      {allowedNext.includes("closed") && (
                        <button
                          type="button"
                          disabled={!outcomeNote.trim()}
                          onClick={() =>
                            onTransitionStatus(ref.id, "closed", undefined, outcomeNote)
                          }
                          className="min-h-[44px] rounded-lg bg-slate-800 px-3 py-2 text-xs font-bold text-white hover:bg-slate-900 disabled:bg-slate-300"
                        >
                          Close with Outcome
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* Expandable Status Transition Timeline */}
                {ref.status_history && ref.status_history.length > 0 && (
                  <div className="border-t border-slate-100 pt-2">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedTimeline((p) => ({ ...p, [ref.id]: !p[ref.id] }))
                      }
                      className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
                    >
                      {timelineOpen ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                      Status Transition Timeline ({ref.status_history.length})
                    </button>
                    {timelineOpen && (
                      <ul className="mt-2 space-y-1 pl-2 text-[11px] text-slate-600">
                        {ref.status_history.map((ev, i) => (
                          <li key={i} className="font-mono">
                            [{ev.timestamp_utc}] {ev.actor_id}:{" "}
                            {ev.from_status ?? "created"} → <strong>{ev.to_status}</strong>
                            {ev.note ? ` — ${ev.note}` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
