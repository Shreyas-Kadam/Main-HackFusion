/* Typed API client for HackFusion FastAPI backend.
 * Normalizes both standard envelopes ({ success, data, error, meta }) and
 * plain JSON endpoints without masking HTTP/network errors.
 */

import type {
  AdminDashboardData,
  AdminHealthData,
  AdminUserItem,
  AnalyticsSummary,
  ApiEnvelope,
  AuditLogItem,
  Category,
  CursorPage,
  DemoClockData,
  Department,
  DraftItem,
  EscalationItem,
  EvidenceVerdictData,
  GrievanceCreate,
  GrievanceDetail,
  GrievanceStatus,
  GrievanceSummary,
  GrievanceTimelineData,
  IncidentItem,
  IntakeConfirmData,
  IntakeConfirmRequest,
  IntakeCreateData,
  IntakeExtraction,
  IntakeSessionSummary,
  MeData,
  NotificationItem,
  OfficerItem,
  PhoneVerificationResponse,
  PolicyActivateData,
  PolicyValidateData,
  PolicyVersion,
  RecurrenceFinding,
  ReminderItem,
  ReviewDecisionData,
  ReviewDecisionType,
  ReviewItem,
  TaskItem,
  TranscribeResponse,
  UnconfirmedItem,
} from "@/types";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

export function getApiBaseUrl(): string {
  return API_URL;
}

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(status: number, message: string, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function isEnvelope<T>(res: unknown): res is ApiEnvelope<T> {
  return (
    typeof res === "object" &&
    res !== null &&
    "success" in res &&
    "data" in res
  );
}

async function parseResponse(res: Response): Promise<unknown> {
  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const text = await res.text();
    if (!res.ok) {
      throw new ApiError(res.status, text || `API error ${res.status}`);
    }
    return text;
  }
  return res.json();
}

function extractErrorDetail(body: unknown, status: number): { message: string; code?: string } {
  if (typeof body !== "object" || body === null) {
    return { message: `API error ${status}` };
  }

  if (isEnvelope<unknown>(body)) {
    return {
      message: body.error?.message || `API error ${status}`,
      code: body.error?.code,
    };
  }

  const record = body as Record<string, unknown>;
  if (Array.isArray(record.detail)) {
    const msgs = record.detail
      .map((item) => {
        if (typeof item === "object" && item !== null && "msg" in item) {
          const loc = Array.isArray((item as { loc?: unknown[] }).loc)
            ? (item as { loc: unknown[] }).loc.slice(1).join(".")
            : "";
          return loc ? `${loc}: ${String((item as { msg: unknown }).msg)}` : String((item as { msg: unknown }).msg);
        }
        return String(item);
      })
      .filter(Boolean);
    return { message: msgs.join("; ") || `Validation error (${status})`, code: "VALIDATION_ERROR" };
  }

  if (typeof record.detail === "string") {
    return { message: record.detail, code: record.detail };
  }

  if (typeof record.error === "object" && record.error !== null) {
    const err = record.error as { message?: string; code?: string };
    return { message: err.message || `API error ${status}`, code: err.code };
  }

  return { message: `API error ${status}` };
}

interface RequestOptions {
  skipUnauthorizedEvent?: boolean;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
  reqOpts: RequestOptions = {}
): Promise<T> {
  const headers: Record<string, string> = {
    ...((options.headers as Record<string, string>) || {}),
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, "Network failure: unable to reach the backend", "NETWORK_ERROR");
  }

  if (!res.ok) {
    let parsed: unknown = null;
    try {
      parsed = await parseResponse(res);
    } catch {
      // keep null
    }
    const { message, code } = extractErrorDetail(parsed, res.status);

    if (
      res.status === 401 &&
      !reqOpts.skipUnauthorizedEvent &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new CustomEvent("hf:unauthorized", { detail: { path, message } }));
    }

    throw new ApiError(res.status, message, code);
  }

  return (await parseResponse(res)) as T;
}

function normalize<T>(payload: ApiEnvelope<T> | T): ApiEnvelope<T> {
  if (isEnvelope<T>(payload)) {
    return payload;
  }
  return {
    success: true,
    data: payload,
    error: null,
    meta: {},
  };
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== "") {
      qs.set(key, String(val));
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : "";
}

/* ---------- Health ---------- */
export async function apiHealth(): Promise<ApiEnvelope<AdminHealthData>> {
  const data = await request<AdminHealthData>("/health");
  return normalize(data);
}

/* ---------- Auth ---------- */
export async function apiMe(
  token: string,
  opts?: RequestOptions
): Promise<ApiEnvelope<MeData>> {
  const data = await request<ApiEnvelope<MeData>>("/api/v1/me", {}, token, opts);
  return normalize(data);
}

export async function apiPhoneStart(
  token: string,
  phone: string
): Promise<ApiEnvelope<PhoneVerificationResponse>> {
  const data = await request<PhoneVerificationResponse>(
    "/api/v1/me/phone/start",
    {
      method: "POST",
      body: JSON.stringify({ phone_e164: phone }),
    },
    token
  );
  return normalize(data);
}

export async function apiPhoneVerify(
  token: string,
  phone: string,
  otp: string
): Promise<ApiEnvelope<PhoneVerificationResponse>> {
  const data = await request<PhoneVerificationResponse>(
    "/api/v1/me/phone/verify",
    {
      method: "POST",
      body: JSON.stringify({ phone_e164: phone, otp }),
    },
    token
  );
  return normalize(data);
}

/* ---------- Intake ---------- */
export async function apiCreateIntakeSession(
  token: string,
  language?: string
): Promise<ApiEnvelope<IntakeCreateData>> {
  const data = await request<ApiEnvelope<IntakeCreateData>>(
    "/api/v1/intake/sessions",
    {
      method: "POST",
      body: JSON.stringify({ language: language || "en" }),
    },
    token
  );
  return normalize(data);
}

export async function apiSendIntakeMessage(
  token: string,
  sessionId: string,
  text: string,
  language: string = "en"
): Promise<ApiEnvelope<IntakeExtraction>> {
  const data = await request<ApiEnvelope<IntakeExtraction>>(
    `/api/v1/intake/sessions/${sessionId}/messages`,
    { method: "POST", body: JSON.stringify({ text, language }) },
    token
  );
  return normalize(data);
}

export async function apiConfirmIntake(
  token: string,
  sessionId: string,
  body: IntakeConfirmRequest
): Promise<ApiEnvelope<IntakeConfirmData>> {
  const data = await request<ApiEnvelope<IntakeConfirmData>>(
    `/api/v1/intake/sessions/${sessionId}/confirm`,
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiListIntakeSessions(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<IntakeSessionSummary>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<ApiEnvelope<CursorPage<IntakeSessionSummary>>>(
    `/api/v1/intake/sessions${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiTranscribe(
  token: string,
  file: File
): Promise<ApiEnvelope<TranscribeResponse>> {
  const form = new FormData();
  form.append("file", file);
  const data = await request<TranscribeResponse>(
    "/api/v1/intake/transcribe",
    { method: "POST", body: form },
    token
  );
  return normalize(data);
}

/* ---------- Grievances ---------- */
export async function apiCreateGrievance(
  token: string,
  body: GrievanceCreate
): Promise<ApiEnvelope<GrievanceDetail>> {
  const data = await request<ApiEnvelope<GrievanceDetail>>(
    "/api/v1/grievances",
    {
      method: "POST",
      body: JSON.stringify(body),
    },
    token
  );
  return normalize(data);
}

export async function apiGetGrievances(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<GrievanceSummary>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<ApiEnvelope<CursorPage<GrievanceSummary>>>(
    `/api/v1/grievances${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiGetGrievanceDetail(
  token: string,
  grievanceId: string
): Promise<ApiEnvelope<GrievanceDetail>> {
  const data = await request<ApiEnvelope<GrievanceDetail>>(
    `/api/v1/grievances/${grievanceId}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiGetGrievanceTimeline(
  token: string,
  grievanceId: string
): Promise<ApiEnvelope<GrievanceTimelineData>> {
  const data = await request<ApiEnvelope<GrievanceTimelineData>>(
    `/api/v1/grievances/${grievanceId}/timeline`,
    {},
    token
  );
  return normalize(data);
}

export async function apiUpdateGrievanceStatus(
  token: string,
  grievanceId: string,
  status: GrievanceStatus,
  note?: string
): Promise<ApiEnvelope<GrievanceDetail>> {
  const data = await request<ApiEnvelope<GrievanceDetail>>(
    `/api/v1/grievances/${grievanceId}/status`,
    { method: "PATCH", body: JSON.stringify({ status, note }) },
    token
  );
  return normalize(data);
}

export async function apiAssignGrievance(
  token: string,
  grievanceId: string,
  departmentId: string,
  officerId?: string,
  reason?: string
): Promise<ApiEnvelope<GrievanceDetail>> {
  const data = await request<ApiEnvelope<GrievanceDetail>>(
    `/api/v1/grievances/${grievanceId}/assign`,
    {
      method: "POST",
      body: JSON.stringify({
        department_id: departmentId,
        officer_id: officerId || null,
        reason: reason || null,
      }),
    },
    token
  );
  return normalize(data);
}

/* ---------- Reviews ---------- */
export async function apiGetReviews(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<ReviewItem>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<ApiEnvelope<CursorPage<ReviewItem>>>(
    `/api/v1/reviews${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiCreateReview(
  token: string,
  body: { grievance_id: string; review_type?: string; reason?: string }
): Promise<ApiEnvelope<{ review_id: string; status: string; reason: string }>> {
  const data = await request<ApiEnvelope<{ review_id: string; status: string; reason: string }>>(
    "/api/v1/reviews",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiDecideReview(
  token: string,
  reviewId: string,
  decision: ReviewDecisionType,
  notes?: string
): Promise<ApiEnvelope<ReviewDecisionData>> {
  const data = await request<ApiEnvelope<ReviewDecisionData>>(
    `/api/v1/reviews/${reviewId}/decision`,
    { method: "POST", body: JSON.stringify({ decision, notes }) },
    token
  );
  return normalize(data);
}

/* ---------- Tasks ---------- */
export async function apiGetTasks(
  token: string,
  grievanceId?: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<TaskItem>>> {
  const q = buildQuery({ grievance_id: grievanceId, limit, cursor });
  const data = await request<ApiEnvelope<CursorPage<TaskItem>>>(
    `/api/v1/tasks${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiCreateTask(
  token: string,
  body: {
    grievance_id: string;
    department_id: string;
    owner_officer_id?: string;
    idempotency_key?: string;
  }
): Promise<ApiEnvelope<{ task_id: string; status: string }>> {
  const data = await request<ApiEnvelope<{ task_id: string; status: string }>>(
    "/api/v1/tasks",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiUpdateTaskStatus(
  token: string,
  taskId: string,
  status: TaskItem["status"]
): Promise<ApiEnvelope<{ task_id: string; status: string }>> {
  const data = await request<ApiEnvelope<{ task_id: string; status: string }>>(
    `/api/v1/tasks/${taskId}/status`,
    { method: "PATCH", body: JSON.stringify({ status }) },
    token
  );
  return normalize(data);
}

export async function apiTransferTask(
  token: string,
  taskId: string,
  body: {
    to_department_id: string;
    reason?: string;
    instructions?: string;
    progress_since_last_transfer?: boolean;
  }
): Promise<ApiEnvelope<{ task_id: string; transferred: boolean; locked?: boolean; reason?: string }>> {
  const data = await request<
    ApiEnvelope<{ task_id: string; transferred: boolean; locked?: boolean; reason?: string }>
  >(
    `/api/v1/tasks/${taskId}/transfer`,
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

/* ---------- Work orders ---------- */
export async function apiCreateWorkOrder(
  token: string,
  body: {
    grievance_id: string;
    department_id: string;
    instructions?: string;
    idempotency_key?: string;
  }
): Promise<ApiEnvelope<{ work_order_id: string; status: string; department_id: string }>> {
  const data = await request<
    ApiEnvelope<{ work_order_id: string; status: string; department_id: string }>
  >("/api/v1/work-orders", { method: "POST", body: JSON.stringify(body) }, token);
  return normalize(data);
}

export async function apiWorkOrderCallback(
  token: string,
  workOrderId: string,
  body: { status?: string; external_reference?: string; notes?: string }
): Promise<ApiEnvelope<{ work_order_id: string; status: string; mock_webhook_status?: string }>> {
  const data = await request<
    ApiEnvelope<{ work_order_id: string; status: string; mock_webhook_status?: string }>
  >(
    `/api/v1/work-orders/${workOrderId}/callback`,
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

/* ---------- Escalation ---------- */
export async function apiScanEscalation(
  token: string
): Promise<ApiEnvelope<{ scanned: number; escalated: number }>> {
  const data = await request<ApiEnvelope<{ scanned: number; escalated: number }>>(
    "/api/v1/escalation/scan",
    { method: "POST" },
    token
  );
  return normalize(data);
}

export async function apiGetEscalations(
  token: string,
  grievanceId: string
): Promise<ApiEnvelope<{ items: EscalationItem[] }>> {
  const data = await request<ApiEnvelope<{ items: EscalationItem[] }>>(
    `/api/v1/escalation/${grievanceId}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiEscalate(
  token: string,
  grievanceId: string,
  body: { reason?: string; trigger_key?: string }
): Promise<ApiEnvelope<{ escalation_id: string; old_level: number; new_level: number }>> {
  const data = await request<
    ApiEnvelope<{ escalation_id: string; old_level: number; new_level: number }>
  >(
    `/api/v1/escalation/${grievanceId}/escalate`,
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

/* ---------- Evidence ---------- */
export async function apiSubmitEvidence(
  token: string,
  grievanceId: string,
  body: {
    photo_before_url?: string;
    photo_after_url?: string;
    location_before?: Record<string, unknown>;
    location_after?: Record<string, unknown>;
  }
): Promise<ApiEnvelope<EvidenceVerdictData>> {
  const data = await request<ApiEnvelope<EvidenceVerdictData>>(
    `/api/v1/evidence/${grievanceId}/submit`,
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiGetEvidenceVerdict(
  token: string,
  grievanceId: string
): Promise<ApiEnvelope<EvidenceVerdictData>> {
  const data = await request<ApiEnvelope<EvidenceVerdictData>>(
    `/api/v1/evidence/${grievanceId}/verdict`,
    {},
    token
  );
  return normalize(data);
}

/* ---------- Recurrence ---------- */
export async function apiListRecurrence(
  token: string,
  taluka?: string,
  locality?: string
): Promise<ApiEnvelope<{ items: RecurrenceFinding[] }>> {
  const q = buildQuery({ taluka, locality });
  const data = await request<ApiEnvelope<{ items: RecurrenceFinding[] }>>(
    `/api/v1/recurrence${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiDetectRecurrence(
  token: string,
  body: {
    taluka: string;
    locality: string;
    category_ids?: string[];
    report_dates?: string[];
  }
): Promise<ApiEnvelope<RecurrenceFinding>> {
  const data = await request<ApiEnvelope<RecurrenceFinding>>(
    "/api/v1/recurrence/detect",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiDecideRecurrence(
  token: string,
  findingId: string,
  decision: "approved" | "dismissed"
): Promise<ApiEnvelope<{ finding_id: string; decision: string }>> {
  const data = await request<ApiEnvelope<{ finding_id: string; decision: string }>>(
    `/api/v1/recurrence/${findingId}/decision`,
    { method: "POST", body: JSON.stringify({ decision }) },
    token
  );
  return normalize(data);
}

/* ---------- Silence ---------- */
export async function apiListReminders(
  token: string
): Promise<ApiEnvelope<{ items: ReminderItem[] }>> {
  const data = await request<ApiEnvelope<{ items: ReminderItem[] }>>(
    "/api/v1/silence/reminders",
    {},
    token
  );
  return normalize(data);
}

export async function apiCreateReminder(
  token: string,
  body: {
    reminder_type?: string;
    grievance_id?: string;
    intake_session_id?: string;
  }
): Promise<ApiEnvelope<{ reminder_id: string; type: string }>> {
  const data = await request<ApiEnvelope<{ reminder_id: string; type: string }>>(
    "/api/v1/silence/reminders",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiGetUnconfirmed(
  token: string
): Promise<ApiEnvelope<{ items: UnconfirmedItem[] }>> {
  const data = await request<ApiEnvelope<{ items: UnconfirmedItem[] }>>(
    "/api/v1/silence/unconfirmed",
    {},
    token
  );
  return normalize(data);
}

export async function apiGetDrafts(
  token: string
): Promise<ApiEnvelope<{ items: DraftItem[] }>> {
  const data = await request<ApiEnvelope<{ items: DraftItem[] }>>(
    "/api/v1/silence/drafts",
    {},
    token
  );
  return normalize(data);
}

/* ---------- Policy ---------- */
export async function apiListPolicyVersions(
  token: string
): Promise<ApiEnvelope<{ items: PolicyVersion[] }>> {
  const data = await request<ApiEnvelope<{ items: PolicyVersion[] }>>(
    "/api/v1/policy/versions",
    {},
    token
  );
  return normalize(data);
}

export async function apiValidatePolicy(
  token: string,
  body: { files: Record<string, string> }
): Promise<ApiEnvelope<PolicyValidateData>> {
  const data = await request<ApiEnvelope<PolicyValidateData>>(
    "/api/v1/policy/validate",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

export async function apiActivatePolicy(
  token: string,
  body: { files: Record<string, string>; content_hash?: string }
): Promise<ApiEnvelope<PolicyActivateData>> {
  const data = await request<ApiEnvelope<PolicyActivateData>>(
    "/api/v1/policy/activate",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

/* ---------- Notifications ---------- */
export async function apiGetNotifications(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<NotificationItem>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<
    ApiEnvelope<CursorPage<NotificationItem>> | CursorPage<NotificationItem>
  >(`/api/v1/notifications${q}`, {}, token);
  const env = normalize(data);
  if (env.data && Array.isArray(env.data.items)) {
    env.data = {
      ...env.data,
      items: env.data.items.map((item) => ({
        ...item,
        id: item.id || item.notification_id || "",
        notification_id: item.notification_id || item.id,
      })),
    };
  }
  return env;
}

export async function apiMarkNotificationRead(
  token: string,
  notificationId: string
): Promise<ApiEnvelope<{ notification_id: string; status: string; read_at?: string | null; message?: string }>> {
  const data = await request<
    ApiEnvelope<{ notification_id: string; status: string; read_at?: string | null; message?: string }>
    | { notification_id: string; status: string; read_at?: string | null; message?: string }
  >(`/api/v1/notifications/${notificationId}/read`, { method: "POST" }, token);
  return normalize(data);
}

/* ---------- Incidents ---------- */
export async function apiListIncidents(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<IncidentItem>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<
    ApiEnvelope<CursorPage<IncidentItem>> | CursorPage<IncidentItem>
  >(`/api/v1/incidents${q}`, {}, token);
  const env = normalize(data);
  if (env.data && Array.isArray(env.data.items)) {
    env.data = {
      ...env.data,
      items: env.data.items.map((item) => ({
        ...item,
        id: item.id || item.incident_id || "",
        incident_id: item.incident_id || item.id,
      })),
    };
  }
  return env;
}

export async function apiLinkIncident(
  token: string,
  incidentId: string,
  grievanceId: string
): Promise<ApiEnvelope<{ incident_id: string; grievance_id: string; linked: boolean; grievance_count?: number; message?: string }>> {
  const data = await request<
    ApiEnvelope<{ incident_id: string; grievance_id: string; linked: boolean; grievance_count?: number; message?: string }>
    | { incident_id: string; grievance_id: string; linked: boolean; grievance_count?: number; message?: string }
  >(
    `/api/v1/incidents/${incidentId}/link`,
    { method: "POST", body: JSON.stringify({ grievance_id: grievanceId }) },
    token
  );
  return normalize(data);
}

export async function apiUnlinkIncident(
  token: string,
  incidentId: string,
  grievanceId: string
): Promise<ApiEnvelope<{ incident_id: string; grievance_id: string; linked: boolean; was_linked?: boolean; grievance_count?: number; message?: string }>> {
  const data = await request<
    ApiEnvelope<{ incident_id: string; grievance_id: string; linked: boolean; was_linked?: boolean; grievance_count?: number; message?: string }>
    | { incident_id: string; grievance_id: string; linked: boolean; was_linked?: boolean; grievance_count?: number; message?: string }
  >(
    `/api/v1/incidents/${incidentId}/unlink`,
    { method: "POST", body: JSON.stringify({ grievance_id: grievanceId }) },
    token
  );
  return normalize(data);
}

/* ---------- Officers ---------- */
export async function apiListOfficers(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<OfficerItem>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<
    ApiEnvelope<CursorPage<OfficerItem>> | CursorPage<OfficerItem>
  >(`/api/v1/officers${q}`, {}, token);
  const env = normalize(data);
  if (env.data && Array.isArray(env.data.items)) {
    env.data = {
      ...env.data,
      items: env.data.items.map((item) => ({
        ...item,
        id: item.id || item.officer_id || item.profile_id || "",
        officer_id: item.officer_id || item.id,
      })),
    };
  }
  return env;
}

/* ---------- Admin ---------- */
export async function apiAdminDashboard(
  token: string
): Promise<ApiEnvelope<AdminDashboardData>> {
  const data = await request<AdminDashboardData>("/api/v1/admin/dashboard", {}, token);
  return normalize(data);
}

export async function apiAdminUsers(
  token: string
): Promise<ApiEnvelope<{ items: AdminUserItem[]; message?: string }>> {
  const data = await request<{ items: AdminUserItem[]; message?: string }>(
    "/api/v1/admin/users",
    {},
    token
  );
  return normalize(data);
}

export async function apiAdminAuditLogs(
  token: string,
  limit = 20,
  cursor?: string
): Promise<ApiEnvelope<CursorPage<AuditLogItem>>> {
  const q = buildQuery({ limit, cursor });
  const data = await request<CursorPage<AuditLogItem>>(
    `/api/v1/admin/audit-logs${q}`,
    {},
    token
  );
  return normalize(data);
}

export async function apiAdminSystemHealth(
  token: string
): Promise<ApiEnvelope<AdminHealthData>> {
  const data = await request<AdminHealthData>("/api/v1/admin/system-health", {}, token);
  return normalize(data);
}

export async function apiGetDemoClock(
  token: string
): Promise<ApiEnvelope<DemoClockData>> {
  const data = await request<DemoClockData>("/api/v1/admin/demo/clock", {}, token);
  return normalize(data);
}

export async function apiDemoClock(
  token: string,
  body: { offset_seconds?: number; fixed_now?: string | null }
): Promise<ApiEnvelope<DemoClockData>> {
  const data = await request<DemoClockData>(
    "/api/v1/admin/demo/clock",
    { method: "POST", body: JSON.stringify(body) },
    token
  );
  return normalize(data);
}

/* ---------- Categories / Departments ---------- */
export async function apiGetCategories(
  token: string
): Promise<ApiEnvelope<{ items: Category[] }>> {
  const data = await request<{ items: Category[] }>("/api/v1/categories", {}, token);
  return normalize(data);
}

export async function apiGetDepartments(
  token: string
): Promise<ApiEnvelope<{ items: Department[] }>> {
  const data = await request<{ items: Department[] }>("/api/v1/departments", {}, token);
  return normalize(data);
}

/* ---------- Analytics ---------- */
export async function apiAnalyticsSummary(
  token: string
): Promise<ApiEnvelope<AnalyticsSummary>> {
  const data = await request<AnalyticsSummary>("/api/v1/analytics/summary", {}, token);
  return normalize(data);
}
