/* TypeScript type definitions for HackFusion frontend. */

export type UserProfile = {
  id: string;
  email: string;
  display_name?: string;
  role: "citizen" | "officer" | "admin";
  email_verified_at?: string;
  created_at: string;
};

export type Grievance = {
  id: string;
  tracking_no: string;
  citizen_id: string;
  category_id?: string;
  original_text: string;
  normalized_text_en?: string;
  original_language?: string;
  taluka?: string;
  locality?: string;
  status: string;
  workflow_state: string;
  priority?: string;
  priority_score?: number;
  sensitive: boolean;
  identity_hiding: boolean;
  sla_days?: number;
  sla_due_at?: string;
  breach_risk?: number;
  incident_id?: string;
  current_department_id?: string;
  current_officer_id?: string;
  sentiment?: string;
  ai_summary?: string;
  submitted_at: string;
  updated_at: string;
  resolved_at?: string;
  closed_at?: string;
};

export type GrievanceCreate = {
  idempotency_key: string;
  category_id?: string;
  original_text: string;
  original_language?: string;
  taluka?: string;
  locality?: string;
};

export type SocketEvent = {
  event_id: string;
  event_type: string;
  version: number;
  timestamp: string;
  grievance_id?: string;
  sequence?: number;
  payload: Record<string, any>;
};

export type Notification = {
  id: string;
  recipient_profile_id: string;
  grievance_id?: string;
  event_type: string;
  title: string;
  body: string;
  read_at?: string;
  created_at: string;
};
