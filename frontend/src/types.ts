export interface Household {
  id: string;
  name: string;
  village: string | null;
  share_code: string;
  is_demo: boolean;
  created_at: string;
}

export type Scope = "animals" | "events" | "reminders" | "cases";

/** A household plus how the signed-in user reaches it. */
export interface HouseholdAccess extends Household {
  access_via: "member" | "org";
  role: "owner" | "member" | "admin" | "field_worker" | "vet";
  org_id: string | null;
  org_name: string | null;
  scopes: Scope[];
  write_scopes: Scope[];
}

export interface User {
  id: string;
  name: string;
  phone: string;
  is_demo: boolean;
}

export interface SessionInfo {
  token: string;
  expires_at: string;
  method: "pin" | "demo_otp";
  is_demo: boolean;
  user: User;
}

export interface OrgRole {
  org_id: string;
  org_name: string;
  kind: string;
  role: "admin" | "field_worker" | "vet";
  join_code: string | null;
}

export interface Me {
  user: User;
  session_method: "pin" | "demo_otp";
  session_expires_at: string;
  is_demo: boolean;
  households: HouseholdAccess[];
  orgs: OrgRole[];
}

export interface DemoAccount {
  phone: string;
  name: string;
  description: string;
}

export interface DemoOtp {
  simulated: true;
  otp: string;
  expires_in_seconds: number;
  notice: string;
}

export interface OrgPublic {
  id: string;
  name: string;
  kind: string;
}

export interface Consent {
  id: string;
  household_id: string;
  org_id: string;
  org_name: string;
  scopes: Scope[];
  granted_by_user_id: string;
  granted_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  status: "active" | "expired" | "revoked";
}

export interface Animal {
  id: string;
  household_id: string;
  name: string;
  species: string;
  approx_age_months: number | null;
  ear_tag_number: string | null;
  created_at: string;
  noseprint_count: number;
}

export interface QualityReport {
  ok: boolean;
  sharpness: number;
  brightness: number;
  reason: string | null;
}

export interface EnrolResult {
  animal: Animal;
  accepted_shots: number;
  rejected: QualityReport[];
}

export interface MatchCandidate {
  animal_id: string;
  name: string;
  species: string;
  similarity: number;
}

export type IdentifyDecision = "match" | "review" | "no_match" | "low_quality";

export interface IdentifyResult {
  decision: IdentifyDecision;
  quality: QualityReport;
  best: MatchCandidate | null;
  candidates: MatchCandidate[];
  message: string;
  embedder: string | null;
  gallery_prints: number;
  incompatible_prints: number;
  thresholds: string;
}

export type VaccineKey = "fmd" | "hs" | "bq";

export interface ReminderChange {
  reminder_id: string;
  type: string;
  action: "completed" | "created";
  due_on: string;
}

export interface AppEvent {
  id: string;
  animal_id: string;
  type: string;
  vaccine: VaccineKey | null;
  note_text: string | null;
  source: string;
  occurred_on: string;
  client_id: string | null;
  created_at: string;
  reminder_changes: ReminderChange[];
}

export interface Reminder {
  id: string;
  animal_id: string;
  type: string;
  label: string;
  due_on: string;
  status: string;
  completed_on?: string | null;
  completed_by_event_id?: string | null;
  completion_source?: string | null;
  source_event_id?: string | null;
}

// ------------------------------------------------------------------ cases (WS5)

export type CaseStatus =
  | "reported"
  | "awaiting_confirmation"
  | "context_retrieved"
  | "awaiting_clarification"
  | "triaged"
  | "awaiting_approval"
  | "assigned"
  | "routing_failed"
  | "not_shared"
  | "in_progress"
  | "follow_up_due"
  | "resolved"
  | "cancelled";

export type Level = "green" | "amber" | "red";

export interface CaseEvent {
  seq: number;
  at: string;
  actor_kind: "user" | "agent" | "system";
  kind: string;
  from_status: string | null;
  to_status: string | null;
  tool: string | null;
  input: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  message: string | null;
}

export interface HealthCase {
  id: string;
  household_id: string;
  animal_id: string;
  animal_name: string;
  species: string;
  status: CaseStatus;
  version: number;
  waiting_for: string | null;
  identity_method: "nose_match" | "nose_review" | "manual_select";
  identity_similarity: number | null;
  identity_confirmed: boolean;
  reported_symptoms: string[];
  reported_text: string | null;
  answers: Record<string, string>;
  extracted: { suggested?: string[]; negated?: string[]; method?: string };
  questions: { key: string; options: string[] }[];
  summary_text: string | null;
  summary_sources: unknown[];
  triage_level: Level | null;
  triage_rule_version: string | null;
  triage_reasons: { rule: string; detail: unknown; level: Level }[];
  vet_review: string;
  share_decision: "approved" | "declined" | null;
  share_candidates: { org_id: string; name: string }[];
  share_org_id: string | null;
  share_org_name: string | null;
  assignee_name: string | null;
  delivery_status: "not_sent" | "pending" | "delivered" | "failed";
  external_notice: "none" | "simulated";
  delivery_attempts: number;
  can_retry: boolean;
  last_error: string | null;
  follow_up_due_on: string | null;
  outcome: string | null;
  outcome_note: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  timeline: CaseEvent[];
}

// ------------------------------------------------------------ organisations (WS7)

export interface OrgSummary {
  generated_on: string;
  org: { id: string; name: string; is_demo: boolean };
  totals: {
    households: number;
    animals: number;
    villages: number;
    coverage_pct: number | null;
    overdue_vaccinations: number;
    open_alerts: number;
    open_cases: number;
    followups_overdue: number;
  };
  villages: { village: string; animals: number; coverage_pct: number | null; overdue: number; alerts: number }[];
}

export interface RosterRow {
  household_id: string;
  name: string;
  village: string;
  is_demo: boolean;
  scopes: Scope[];
  consent_expires_at: string | null;
  animals: number | null;
  staff: { user_id: string; name: string; role: string }[];
}

export interface Worklist {
  generated_on: string;
  overdue_vaccinations: { animal: string; species: string; item: string; due_on: string; days_overdue: number; household: string; village: string }[];
  open_cases: { case_id: string; animal: string; level: Level | null; status: CaseStatus; household: string; village: string; follow_up_due_on: string | null; assignee_user_id: string | null }[];
  followups_overdue: Worklist["open_cases"];
}
