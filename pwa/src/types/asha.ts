export type PersonaId = "demo_rural_1" | "demo_urban_1" | "anm_inbox" | "supervisor";

export type Programme = "ssbsk" | "ncd";

export type VisitStatus = "due" | "draft" | "deferred" | "completed";

export interface HouseholdVisit {
  id: string;
  patient_ref: string;
  patient_name: string;
  age_display: string;
  household_id: string;
  ward_or_panchayat: string;
  programme: Programme;
  assigned_to: "demo_rural_1" | "demo_urban_1";
  priority: "high" | "normal";
  reason: string;
  due_date: string;
}

export interface ExtractedObservation {
  field: string;
  value: string;
  unit: string;
  source: "spoken" | "typed" | "manual" | "system";
  needs_confirmation: boolean;
}

export interface ProposedAction {
  action_type: "referral" | "follow_up" | "escalate";
  target: string;
  params: Record<string, string>;
}

export interface ExtractionDraft {
  patient_reference: string;
  programme: Programme;
  utterance_excerpt: string;
  observations: ExtractedObservation[];
  missing_required_fields: string[];
  actions_proposed: ProposedAction[];
  review_status: "needs_review" | "ready_to_submit";
  risk_flags: string[];
  schema_version: "1.0";
}

export type ReferralStatus =
  | "pending_ack"
  | "acknowledged"
  | "needs_clarification"
  | "closed";

export interface SimulatedReferral {
  id: string;
  visit_id: string;
  patient_ref: string;
  patient_name: string;
  programme: Programme;
  from_worker: string;
  recipient: string;
  summary: string;
  status: ReferralStatus;
  simulation_only: true;
  created_at: string;
  updated_at: string;
}

export interface SyncJobRecord {
  id: string;
  idempotency_key: string;
  visit_id: string;
  patient_ref: string;
  programme: Programme;
  worker_id: string;
  status: "queued_offline" | "simulation_delivered";
  receipt_id?: string;
  receipt_message?: string;
  created_at: string;
  draft: ExtractionDraft;
}

export interface LocalVisitState {
  visit_id: string;
  status: VisitStatus;
  identity_confirmed: boolean;
  defer_note?: string;
  draft?: ExtractionDraft;
  updated_at: string;
}
