export type VerificationStatus = "pending" | "accepted" | "rejected";
export type RiskState = "on_track" | "tight" | "at_risk" | "infeasible";
export type ReasonCode =
  | "early_deadline"
  | "low_slack"
  | "high_weight"
  | "preserve_future_capacity"
  | "missed_work_recovery";

export interface FieldProposal {
  id: string;
  assessment_id: string;
  field_name: string;
  proposed_value: string | number;
  source_document_id: string;
  source_page: number;
  source_text: string;
  confidence: number;
  verification_status: VerificationStatus;
}

export interface AssessmentDraft {
  id: string;
  course_code: string;
  title: string;
  proposals: FieldProposal[];
}

export interface DailyCapacity {
  day: string;
  raw_minutes: number;
  protected: boolean;
}

export interface Scenario {
  id: string;
  today: string;
  source_document: {
    id: string;
    name: string;
    page_count: number;
    synthetic: boolean;
  };
  assessment_drafts: AssessmentDraft[];
  default_capacities: DailyCapacity[];
  expected_deficit_minutes: number;
}

export interface Explanation {
  reason_codes: ReasonCode[];
  days_remaining: number;
  grade_weight: number;
  assessment_remaining_minutes: number;
  usable_minutes_before_deadline: number;
}

export interface StudySession {
  id: string;
  assessment_id: string;
  course_code: string;
  title: string;
  day: string;
  planned_minutes: number;
  locked: boolean;
  explanation: Explanation;
}

export interface WeeklyRisk {
  week_start: string;
  week_end: string;
  raw_capacity_minutes: number;
  reserved_minutes: number;
  usable_capacity_minutes: number;
  allocated_minutes: number;
  utilization_percent: number;
  minimum_slack_minutes: number;
  deficit_minutes: number;
  state: RiskState;
}

export interface UnallocatedWork {
  assessment_id: string;
  course_code: string;
  title: string;
  minutes: number;
  deadline: string;
  reason: string;
}

export interface PlanResult {
  today: string;
  sessions: StudySession[];
  weekly_risks: WeeklyRisk[];
  unallocated_work: UnallocatedWork[];
}

export interface PlanRequest {
  scenario_id: string;
  today: string;
  verified_field_ids: string[];
  capacities: DailyCapacity[];
  safety_buffer_percent: number;
  minimum_session_minutes: number;
  maximum_session_minutes: number;
}

export interface PlanChange {
  kind: "kept" | "moved" | "added" | "removed" | "unallocated";
  session_id?: string;
  assessment_id: string;
  minutes: number;
  from_day?: string;
  to_day?: string;
  reason: string;
}

export interface ReplanResult {
  plan: PlanResult;
  changes: PlanChange[];
}
