import type { HouseholdVisit, PersonaId, Programme } from "../types/asha";

export interface PersonaOption {
  id: PersonaId;
  label: string;
  roleLabel: string;
  area: string;
}

export const PERSONAS: PersonaOption[] = [
  {
    id: "demo_rural_1",
    label: "Lakshmi (Rural ASHA)",
    roleLabel: "ASHA · Rural North",
    area: "Wayanad / Rural Block (Synthetic)",
  },
  {
    id: "demo_urban_1",
    label: "Meera (Urban ASHA)",
    roleLabel: "ASHA · Urban Kochi",
    area: "Ernakulam Ward 14 (Synthetic)",
  },
  {
    id: "anm_inbox",
    label: "ANM / CHO Inbox",
    roleLabel: "Secondary · Referral Review",
    area: "PHC Handover Queue (Simulation)",
  },
  {
    id: "supervisor",
    label: "Supervisor View",
    roleLabel: "Secondary · Cluster Audit",
    area: "Live FastAPI Backend",
  },
];

export const PROGRAMME_REQUIRED_FIELDS: Record<Programme, string[]> = {
  ssbsk: ["weight", "feeding_difficulty", "temperature"],
  ncd: ["BP_systolic", "BP_diastolic", "medicine_name", "facility_visit_completed"],
};

export const CRITICAL_FIELDS = new Set<string>([
  "weight",
  "BP_systolic",
  "BP_diastolic",
  "date_of_visit",
  "medicine_name",
  "dose",
]);

export const SAMPLE_UTTERANCES: Array<{
  label: string;
  programme: Programme;
  text: string;
}> = [
  {
    label: "Malayalam Newborn Weight (2.8 kg)",
    programme: "ssbsk",
    text: "കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം",
  },
  {
    label: "Code-switched BP (140/90)",
    programme: "ncd",
    text: "BP 140 by 90, medicine Metformin 500mg",
  },
  {
    label: "Negation (No feeding difficulty)",
    programme: "ssbsk",
    text: "feeding difficulty illaa",
  },
];

export const SYNTHETIC_HOUSEHOLDS: HouseholdVisit[] = [
  // 6 Rural households (demo_rural_1)
  {
    id: "V-R01",
    patient_ref: "A001",
    patient_name: "Baby of Anitha K. (Synthetic)",
    age_display: "14 days",
    household_id: "H-RN-01",
    ward_or_panchayat: "Ward 3, Rural North",
    programme: "ssbsk",
    assigned_to: "demo_rural_1",
    priority: "high",
    reason: "SSBSK Day-14 newborn weight & feeding check",
    due_date: "2026-11-30",
  },
  {
    id: "V-R02",
    patient_ref: "A002",
    patient_name: "Raghavan Nair (Synthetic)",
    age_display: "62 yrs",
    household_id: "H-RN-04",
    ward_or_panchayat: "Ward 3, Rural North",
    programme: "ncd",
    assigned_to: "demo_rural_1",
    priority: "high",
    reason: "NCD hypertension & CBAC monthly follow-up",
    due_date: "2026-11-30",
  },
  {
    id: "V-R03",
    patient_ref: "A003",
    patient_name: "Suhara Beevi (Synthetic)",
    age_display: "54 yrs",
    household_id: "H-RN-07",
    ward_or_panchayat: "Ward 4, Rural North",
    programme: "ncd",
    assigned_to: "demo_rural_1",
    priority: "normal",
    reason: "Diabetes medication adherence check",
    due_date: "2026-11-30",
  },
  {
    id: "V-R04",
    patient_ref: "A004",
    patient_name: "Baby of Deepa M. (Synthetic)",
    age_display: "28 days",
    household_id: "H-RN-09",
    ward_or_panchayat: "Ward 4, Rural North",
    programme: "ssbsk",
    assigned_to: "demo_rural_1",
    priority: "normal",
    reason: "SSBSK Day-28 post-discharge follow-up",
    due_date: "2026-11-30",
  },
  {
    id: "V-R05",
    patient_ref: "A005",
    patient_name: "Kunjumon P. (Synthetic)",
    age_display: "67 yrs",
    household_id: "H-RN-11",
    ward_or_panchayat: "Ward 5, Rural North",
    programme: "ncd",
    assigned_to: "demo_rural_1",
    priority: "normal",
    reason: "Overdue BP reading & PHC visit verification",
    due_date: "2026-11-29",
  },
  {
    id: "V-R06",
    patient_ref: "A006",
    patient_name: "Baby of Remya S. (Synthetic)",
    age_display: "7 days",
    household_id: "H-RN-14",
    ward_or_panchayat: "Ward 5, Rural North",
    programme: "ssbsk",
    assigned_to: "demo_rural_1",
    priority: "high",
    reason: "Low-birth-weight Day-7 home check",
    due_date: "2026-11-30",
  },
  // 6 Urban households (demo_urban_1)
  {
    id: "V-U01",
    patient_ref: "U001",
    patient_name: "Baby of Fathima N. (Synthetic)",
    age_display: "10 days",
    household_id: "H-UK-02",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ssbsk",
    assigned_to: "demo_urban_1",
    priority: "high",
    reason: "SSBSK newborn feeding & weight check",
    due_date: "2026-11-30",
  },
  {
    id: "V-U02",
    patient_ref: "U002",
    patient_name: "Thomas Varghese (Synthetic)",
    age_display: "59 yrs",
    household_id: "H-UK-05",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ncd",
    assigned_to: "demo_urban_1",
    priority: "high",
    reason: "Hypertension follow-up & medicine check",
    due_date: "2026-11-30",
  },
  {
    id: "V-U03",
    patient_ref: "U003",
    patient_name: "Mary Joseph (Synthetic)",
    age_display: "64 yrs",
    household_id: "H-UK-08",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ncd",
    assigned_to: "demo_urban_1",
    priority: "normal",
    reason: "CBAC diabetes review",
    due_date: "2026-11-30",
  },
  {
    id: "V-U04",
    patient_ref: "U004",
    patient_name: "Baby of Divya R. (Synthetic)",
    age_display: "21 days",
    household_id: "H-UK-10",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ssbsk",
    assigned_to: "demo_urban_1",
    priority: "normal",
    reason: "SSBSK Day-21 routine home visit",
    due_date: "2026-11-30",
  },
  {
    id: "V-U05",
    patient_ref: "U005",
    patient_name: "Suresh Babu (Synthetic)",
    age_display: "51 yrs",
    household_id: "H-UK-12",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ncd",
    assigned_to: "demo_urban_1",
    priority: "normal",
    reason: "NCD lifestyle screening follow-up",
    due_date: "2026-11-30",
  },
  {
    id: "V-U06",
    patient_ref: "U006",
    patient_name: "Baby of Kavitha T. (Synthetic)",
    age_display: "3 days",
    household_id: "H-UK-15",
    ward_or_panchayat: "Ward 14, Urban Kochi",
    programme: "ssbsk",
    assigned_to: "demo_urban_1",
    priority: "high",
    reason: "Post-discharge Day-3 newborn check",
    due_date: "2026-11-30",
  },
];
