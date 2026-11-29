import type { ReferralStatus, SimulatedReferral } from "../types/asha";

const ALLOWED_TRANSITIONS: Record<ReferralStatus, ReferralStatus[]> = {
  pending_ack: ["acknowledged"],
  acknowledged: ["accepted", "needs_clarification"],
  accepted: ["closed"],
  needs_clarification: ["closed"],
  closed: [],
};

export function canCreateReferral(
  explicitAshaApproval: boolean,
  reviewStatus: "needs_review" | "ready_to_submit"
): boolean {
  return explicitAshaApproval && reviewStatus === "ready_to_submit";
}

export function getAllowedNextStatuses(current: ReferralStatus): ReferralStatus[] {
  return ALLOWED_TRANSITIONS[current] ?? [];
}

export function canTransitionReferralStatus(
  from: ReferralStatus,
  to: ReferralStatus,
  outcomeNote?: string
): boolean {
  const allowed = getAllowedNextStatuses(from);
  if (!allowed.includes(to)) return false;
  if (to === "closed" && (!outcomeNote || !outcomeNote.trim())) return false;
  return true;
}

export function transitionReferral(
  referral: SimulatedReferral,
  toStatus: ReferralStatus,
  anmPersonaId: string,
  note?: string,
  outcomeNote?: string,
  nowUtc: string = new Date().toISOString()
): SimulatedReferral {
  if (!canTransitionReferralStatus(referral.status, toStatus, outcomeNote)) {
    throw new Error(`Invalid transition from ${referral.status} to ${toStatus}`);
  }

  const history = referral.status_history ?? [
    {
      from_status: null,
      to_status: referral.status,
      actor_id: referral.from_worker,
      actor_role: "asha" as const,
      note: "Explicitly approved by ASHA.",
      timestamp_utc: referral.created_at,
    },
  ];

  return {
    ...referral,
    status: toStatus,
    updated_at: nowUtc,
    status_history: [
      ...history,
      {
        from_status: referral.status,
        to_status: toStatus,
        actor_id: anmPersonaId,
        actor_role: "anm",
        note: toStatus === "closed" ? outcomeNote?.trim() : note,
        timestamp_utc: nowUtc,
      },
    ],
  };
}
