/* TypeScript type definitions aligned with FastAPI backend schemas. */

export type UserRole = "citizen" | "officer" | "admin";

export type GrievanceStatus =
  | "SUBMITTED"
  | "IN_REVIEW"
  | "ASSIGNED"
  | "IN_PROGRESS"
  | "RESOLVED"
  | "CLOSED"
  | "REOPENED";

export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  error: {
    code?: string;
    message: string;
  } | null;
  meta: {
    request_id?: string;
    timestamp?: string;
  };
}

export interface CursorPage<T> {
  items: T[];
  next_cursor: string | null;
  has_more: boolean;
  message?: string;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name?: string | null;
  role: UserRole;
  email_verified_at?: string | null;
  created_at?: string | null;
}

export interface MeData {
  profile: UserProfile;
  needs_phone_verification: boolean;
}

export interface PhoneVerificationResponse {
  phone_e164: string;
  status: string;
  provider?: string;
}

export interface Category {
  id: string;
  name: string;
  department_id: string | null;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  allow_auto_resolve: boolean;
  priority_default: string;
}

export interface Department {
  id: string;
  code: string;
  name: string;
  jurisdiction: string | null;
  is_active: boolean;
}

export interface GrievanceSummary {
  id: string;
  tracking_no: string;
  status: GrievanceStatus;
  category_id?: string | null;
  priority?: string | null;
  sensitive: boolean;
  sla_due_at?: string | null;
  breach_risk?: number | null;
  current_department_id?: string | null;
  current_officer_id?: string | null;
  submitted_at: string;
  updated_at: string;
}

export interface GrievanceDetail extends GrievanceSummary {
  citizen_id: string;
  original_text?: string | null;
  normalized_text_en?: string | null;
  original_language?: string | null;
  taluka?: string | null;
  locality?: string | null;
  workflow_state: string;
  identity_hiding: boolean;
  incident_id?: string | null;
  sentiment?: string | null;
  ai_summary?: string | null;
  escalation_level: number;
  resolved_at?: string | null;
  closed_at?: string | null;
}

export type Grievance = GrievanceDetail;

export interface GrievanceCreate {
  idempotency_key: string;
  category_id?: string | null;
  original_text: string;
  original_language?: string | null;
  taluka?: string | null;
  locality?: string | null;
}

export interface TimelineEvent {
  from_status: string | null;
  to_status: string;
  actor_type: string;
  note?: string | null;
  created_at?: string | null;
}

export interface GrievanceTimelineData {
  grievance_id: string;
  tracking_no: string;
  timeline: TimelineEvent[];
}

export interface IntakeCreateData {
  session_id: string;
  status: string;
  language: string;
}

export interface IntakeSessionSummary {
  session_id: string;
  status: string;
  language?: string | null;
  created_at?: string | null;
}

export interface IntakeExtraction {
  language?: string;
  normalized_text_en?: string;
  category_id?: string | null;
  location?: {
    taluka?: string | null;
    locality?: string | null;
  };
  severity_hints?: string[];
  sentiment?: string | null;
  summary?: string | null;
  sensitivity_signal?: boolean;
  sensitive?: boolean;
  missing_fields?: string[];
  clarification_questions?: string[];
  injection_flags?: string[];
}

export interface IntakeConfirmRequest {
  idempotency_key: string;
  category_id?: string;
  taluka?: string;
  locality?: string;
  original_text?: string;
}

export interface IntakeConfirmData {
  id: string;
  tracking_no: string;
  status: string;
}

export interface TranscribeResponse {
  transcript: string;
  detected_language: string;
  message?: string;
}

export interface ReviewItem {
  review_id: string;
  grievance_id: string;
  review_type: string;
  status: string;
  reason: string;
  created_at?: string | null;
}

export type ReviewDecisionType = "APPROVED" | "MODIFIED" | "INFO_REQUESTED";

export interface ReviewDecisionData {
  review_id: string;
  decision: string;
  reviewer_id?: string | null;
}

export interface TaskItem {
  task_id: string;
  grievance_id: string;
  department_id: string;
  owner_officer_id?: string | null;
  status: "WAITING" | "READY" | "IN_PROGRESS" | "DONE" | "CANCELLED";
  deadline?: string | null;
}

export interface EscalationItem {
  escalation_id: string;
  level: number;
  reason: string;
  triggered_by: string;
  created_at?: string | null;
}

export interface EvidenceVerdictData {
  grievance_id: string;
  evidence_id?: string;
  verdict: "PENDING" | "PLAUSIBLE" | "NEEDS_MORE_EVIDENCE" | "SUSPICIOUS";
  matched?: string[];
  suspicious?: string[];
  uncertain?: string[];
  reasons?: string[];
  checked_at?: string | null;
}

export interface RecurrenceFinding {
  finding_id: string;
  taluka: string;
  locality: string;
  episode_count: number;
  finding: string;
  proposed_inspection: boolean;
  officer_decision: string;
  reason: string;
}

export interface ReminderItem {
  reminder_id: string;
  grievance_id?: string | null;
  intake_session_id?: string | null;
  reminder_type: string;
  channel: string;
  sent_at?: string | null;
}

export interface UnconfirmedItem {
  grievance_id: string;
  tracking_no: string;
  citizen_id: string;
  resolved_at?: string | null;
  days_unconfirmed: number;
}

export interface DraftItem {
  session_id: string;
  status: string;
  language?: string | null;
  created_at?: string | null;
  has_draft: boolean;
}

export interface PolicyVersion {
  version_id?: string;
  version_label: string;
  status: string;
  activated_at?: string | null;
  content_hash: string;
}

export interface PolicyValidationError {
  file: string;
  line: number;
  reason: string;
}

export interface PolicyValidateData {
  valid: boolean;
  errors: PolicyValidationError[];
  content_hash?: string;
}

export interface PolicyActivateData {
  activated: boolean;
  version?: string;
  errors?: PolicyValidationError[];
  reason?: string;
}

export interface AnalyticsSummary {
  total_grievances: number;
  open_grievances: number;
  resolved_grievances: number;
  breached_sla: number;
}

export interface NotificationItem {
  id: string;
  notification_id?: string;
  recipient_profile_id?: string;
  grievance_id?: string | null;
  event_type?: string;
  title?: string;
  body?: string;
  read_at?: string | null;
  created_at?: string | null;
}

export type Notification = NotificationItem;

export interface IncidentItem {
  id: string;
  incident_id?: string;
  title?: string;
  category_id?: string | null;
  taluka?: string | null;
  locality?: string | null;
  grievance_count?: number;
  status?: string;
  created_at?: string | null;
}

export interface OfficerItem {
  id: string;
  officer_id?: string;
  profile_id?: string;
  display_name?: string | null;
  email?: string;
  department_id?: string | null;
  officer_level?: string;
  can_review_sensitive?: boolean;
  is_department_head?: boolean;
}

export interface AdminUserItem {
  id: string;
  email: string;
  display_name?: string | null;
  role: UserRole;
  email_verified_at?: string | null;
  created_at?: string | null;
}

export interface AuditLogItem {
  id: string;
  actor_type?: string;
  actor_id?: string | null;
  action?: string;
  entity_type?: string;
  entity_id?: string;
  reason?: string;
  outcome?: string;
  success?: boolean;
  created_at?: string | null;
}

export interface AdminDashboardData {
  total_grievances: number;
  open_grievances: number;
  resolved_grievances: number;
  sensitive_grievances: number;
  breached_sla: number;
  total_users: number;
  message?: string;
}

export interface SystemHealthData {
  status: string;
  service?: string;
  llm_mode?: string;
  demo_mode?: boolean;
  database?: string;
  message?: string;
}

export type AdminHealthData = SystemHealthData;

export interface DemoClockData {
  status: string;
  now?: string;
  message?: string;
}

export interface SocketEvent {
  event_id: string;
  event_type: string;
  version: number;
  timestamp: string;
  grievance_id?: string;
  sequence?: number;
  payload: Record<string, unknown>;
}

export interface QueuedGrievanceSubmission {
  idempotency_key: string;
  payload: GrievanceCreate;
  created_at: string;
  attempts: number;
  last_error?: string;
}
