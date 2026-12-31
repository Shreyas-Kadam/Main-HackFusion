"use client";

import Link from "next/link";
import { use, useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  queryKeys,
  useAssignGrievance,
  useCategories,
  useCreateTask,
  useCreateWorkOrder,
  useDepartments,
  useEscalateGrievance,
  useEscalations,
  useEvidenceVerdict,
  useGrievanceDetail,
  useGrievanceTimeline,
  useIncidents,
  useLinkIncident,
  useOfficers,
  useSubmitEvidence,
  useTasks,
  useTransferTask,
  useUnlinkIncident,
  useUpdateGrievanceStatus,
  useUpdateTaskStatus,
  useWorkOrderCallback,
} from "@/hooks";
import { useRealtime } from "@/hooks/realtime";
import { useLang } from "@/lib/i18n";
import {
  AiSuggestionBanner,
  ErrorBanner,
  PageLoadingSkeleton,
  PriorityBadge,
  SlaRiskBadge,
  StatusBadge,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";
import type { GrievanceStatus, TaskItem } from "@/types";

const VALID_STATUSES: Record<string, GrievanceStatus[]> = {
  SUBMITTED: ["IN_REVIEW", "ASSIGNED", "REOPENED"],
  IN_REVIEW: ["ASSIGNED", "IN_PROGRESS", "REOPENED"],
  ASSIGNED: ["IN_PROGRESS", "IN_REVIEW", "REOPENED"],
  IN_PROGRESS: ["RESOLVED", "REOPENED"],
  RESOLVED: ["CLOSED", "REOPENED"],
  CLOSED: ["REOPENED"],
  REOPENED: ["IN_REVIEW", "ASSIGNED", "IN_PROGRESS"],
};

const WORK_ORDER_CALLBACK_STATUSES = [
  "SENT",
  "IN_PROGRESS",
  "COMPLETED",
  "FAILED",
  "CANCELLED",
] as const;

interface SessionWorkOrder {
  id: string;
  departmentId: string;
  status: string;
  mockWebhookStatus?: string;
}

export default function OfficerGrievanceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: grievanceId } = use(params);
  const { token } = useAuth();
  const { t } = useLang();

  const detailQuery = useGrievanceDetail(token, grievanceId);
  const timelineQuery = useGrievanceTimeline(token, grievanceId);
  const categoriesQuery = useCategories(token);
  const departmentsQuery = useDepartments(token);
  const officersQuery = useOfficers(token);
  const incidentsQuery = useIncidents(token);
  const tasksQuery = useTasks(token, grievanceId);
  const escalationsQuery = useEscalations(token, grievanceId);
  const evidenceQuery = useEvidenceVerdict(token, grievanceId);

  const updateStatusMutation = useUpdateGrievanceStatus(token, grievanceId);
  const assignMutation = useAssignGrievance(token, grievanceId);
  const createTaskMutation = useCreateTask(token, grievanceId);
  const updateTaskMutation = useUpdateTaskStatus(token, grievanceId);
  const transferTaskMutation = useTransferTask(token, grievanceId);
  const escalateMutation = useEscalateGrievance(token, grievanceId);
  const submitEvidenceMutation = useSubmitEvidence(token, grievanceId);
  const createWorkOrderMutation = useCreateWorkOrder(token, grievanceId);
  const workOrderCallbackMutation = useWorkOrderCallback(token, grievanceId);
  const linkIncidentMutation = useLinkIncident(token);
  const unlinkIncidentMutation = useUnlinkIncident(token);

  const [newStatus, setNewStatus] = useState<string>("");
  const [statusNote, setStatusNote] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [officerId, setOfficerId] = useState("");
  const [assignReason, setAssignReason] = useState("");

  const [woDeptId, setWoDeptId] = useState("");
  const [woInstructions, setWoInstructions] = useState("");
  const [woCallbackId, setWoCallbackId] = useState("");
  const [woCallbackStatus, setWoCallbackStatus] = useState<string>("COMPLETED");
  const [woCallbackRef, setWoCallbackRef] = useState("");
  const [woCallbackNotes, setWoCallbackNotes] = useState("");
  const [sessionWorkOrders, setSessionWorkOrders] = useState<SessionWorkOrder[]>([]);

  const [taskDeptId, setTaskDeptId] = useState("");
  const [transferDepts, setTransferDepts] = useState<Record<string, string>>({});
  const [transferProgress, setTransferProgress] = useState<Record<string, boolean>>({});
  const [loopLockedTasks, setLoopLockedTasks] = useState<Record<string, string>>({});

  const [photoBeforeUrl, setPhotoBeforeUrl] = useState("");
  const [photoAfterUrl, setPhotoAfterUrl] = useState("");
  const [selectedIncidentId, setSelectedIncidentId] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const [confirmEscalateOpen, setConfirmEscalateOpen] = useState(false);

  useRealtime(
    grievanceId ? [`grievance:${grievanceId}`] : [],
    [
      queryKeys.grievance(grievanceId),
      queryKeys.timeline(grievanceId),
      queryKeys.tasks(grievanceId),
      queryKeys.escalations(grievanceId),
      queryKeys.evidence(grievanceId),
    ]
  );

  const departments = useMemo(
    () => departmentsQuery.data?.data?.items || [],
    [departmentsQuery.data]
  );
  const officers = useMemo(
    () => officersQuery.data?.data?.items || [],
    [officersQuery.data]
  );
  const incidents = useMemo(
    () => incidentsQuery.data?.data?.items || [],
    [incidentsQuery.data]
  );
  const deptMap = useMemo(
    () => new Map(departments.map((d) => [d.id, d.name])),
    [departments]
  );
  const categoryName = useMemo(() => {
    const items = categoriesQuery.data?.data?.items || [];
    const catId = detailQuery.data?.data?.category_id;
    return items.find((c) => c.id === catId)?.name || catId || "Uncategorized";
  }, [categoriesQuery.data, detailQuery.data]);

  const filteredOfficers = useMemo(() => {
    if (!departmentId) return officers;
    return officers.filter((o) => !o.department_id || o.department_id === departmentId);
  }, [officers, departmentId]);

  if (detailQuery.isLoading || timelineQuery.isLoading) {
    return <PageLoadingSkeleton rows={4} />;
  }

  if (detailQuery.isError) {
    return (
      <div className="space-y-4">
        <Link
          href="/officer/queue"
          className="text-sm font-medium text-primary hover:underline"
        >
          Back to {t("queue")}
        </Link>
        <ErrorBanner
          message={detailQuery.error.message}
          onRetry={() => detailQuery.refetch()}
        />
      </div>
    );
  }

  const grievance = detailQuery.data?.data;
  if (!grievance) {
    return (
      <div className="card p-6 text-sm text-muted-foreground">{t("not.found")}</div>
    );
  }

  const timeline = timelineQuery.data?.data?.timeline || [];
  const tasks = tasksQuery.data?.data?.items || [];
  const escalations = escalationsQuery.data?.data?.items || [];
  const evidence = evidenceQuery.data?.data;
  const allowed = VALID_STATUSES[grievance.status] || [];
  const slaRisk = grievance.breach_risk
    ? grievance.breach_risk > 0.7
      ? "BREACHED"
      : grievance.breach_risk > 0.4
      ? "AT_RISK"
      : "LOW"
    : "LOW";

  const handleStatusSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newStatus) return;
    try {
      await updateStatusMutation.mutateAsync({
        status: newStatus as GrievanceStatus,
        note: statusNote.trim() || "Officer status update",
      });
      setNewStatus("");
      setStatusNote("");
      toaster.success("Status updated");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleAssignSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetDept = departmentId || grievance.current_department_id || "";
    if (!targetDept) return;
    try {
      await assignMutation.mutateAsync({
        departmentId: targetDept,
        officerId: officerId || undefined,
        reason: assignReason.trim() || "Officer assignment",
      });
      setDepartmentId("");
      setOfficerId("");
      setAssignReason("");
      toaster.success("Grievance assigned");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleCreateWorkOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetDept = woDeptId || grievance.current_department_id || "";
    if (!targetDept) return;
    try {
      const res = await createWorkOrderMutation.mutateAsync({
        department_id: targetDept,
        instructions: woInstructions.trim() || undefined,
        idempotency_key: `wo-${grievanceId}-${Date.now()}`,
      });
      const woId = res.data?.work_order_id;
      if (woId) {
        setSessionWorkOrders((prev) => [
          { id: woId, departmentId: res.data.department_id, status: res.data.status },
          ...prev,
        ]);
        setWoCallbackId(woId);
      }
      setWoInstructions("");
      toaster.success("Work order created");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleWorkOrderCallback = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId = woCallbackId.trim();
    if (!targetId) return;
    try {
      const res = await workOrderCallbackMutation.mutateAsync({
        workOrderId: targetId,
        status: woCallbackStatus,
        external_reference: woCallbackRef.trim() || undefined,
        notes: woCallbackNotes.trim() || undefined,
      });
      setSessionWorkOrders((prev) =>
        prev.map((wo) =>
          wo.id === targetId
            ? {
                ...wo,
                status: res.data?.status || woCallbackStatus,
                mockWebhookStatus: res.data?.mock_webhook_status,
              }
            : wo
        )
      );
      setWoCallbackRef("");
      setWoCallbackNotes("");
      toaster.success(`Work order updated to ${res.data?.status || woCallbackStatus}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!taskDeptId) return;
    try {
      await createTaskMutation.mutateAsync({ department_id: taskDeptId });
      setTaskDeptId("");
      toaster.success("Linked task created");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleTaskStatus = async (taskId: string, status: TaskItem["status"]) => {
    try {
      await updateTaskMutation.mutateAsync({ taskId, status });
      toaster.success(`Task marked ${status}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleTaskTransfer = async (taskId: string) => {
    const targetDept = transferDepts[taskId];
    if (!targetDept) return;
    try {
      const res = await transferTaskMutation.mutateAsync({
        taskId,
        to_department_id: targetDept,
        progress_since_last_transfer: Boolean(transferProgress[taskId]),
      });
      if (res.data?.locked) {
        const cleanReason = (res.data.reason || "Transfer loop detected. Task held for senior officer.")
          .replace(/\u2192/g, " to ");
        setLoopLockedTasks((prev) => ({ ...prev, [taskId]: cleanReason }));
        toaster.warning(cleanReason);
      } else {
        setLoopLockedTasks((prev) => {
          const next = { ...prev };
          delete next[taskId];
          return next;
        });
        toaster.success("Task transferred");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleEvidenceSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!photoBeforeUrl.trim() && !photoAfterUrl.trim()) return;
    try {
      const res = await submitEvidenceMutation.mutateAsync({
        photo_before_url: photoBeforeUrl.trim() || undefined,
        photo_after_url: photoAfterUrl.trim() || undefined,
      });
      setPhotoBeforeUrl("");
      setPhotoAfterUrl("");
      toaster.success(`Evidence evaluated: ${res.data?.verdict || "submitted"}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleLinkIncident = async () => {
    if (!selectedIncidentId) return;
    try {
      await linkIncidentMutation.mutateAsync({
        incidentId: selectedIncidentId,
        grievanceId: grievance.id,
      });
      setSelectedIncidentId("");
      toaster.success("Grievance linked to incident");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleUnlinkIncident = async () => {
    if (!grievance.incident_id) return;
    try {
      await unlinkIncidentMutation.mutateAsync({
        incidentId: grievance.incident_id,
        grievanceId: grievance.id,
      });
      toaster.success("Grievance unlinked from incident");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleEscalate = async () => {
    setConfirmEscalateOpen(false);
    try {
      const res = await escalateMutation.mutateAsync({
        reason: escalateReason.trim() || "Manual officer escalation",
      });
      setEscalateReason("");
      toaster.success(`Escalated to level ${res.data?.new_level ?? ""}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb">
        <Link
          href="/officer/queue"
          className="text-sm font-medium text-primary hover:underline"
        >
          Back to {t("queue")}
        </Link>
      </nav>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-mono text-2xl font-bold text-foreground">
            {grievance.tracking_no}
          </h1>
          <p className="text-sm text-muted-foreground">
            Workflow state:{" "}
            <span className="font-medium text-foreground">{grievance.workflow_state}</span>
            {" | "}Escalation level:{" "}
            <span className="font-medium text-foreground">{grievance.escalation_level}</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={grievance.status} />
          <PriorityBadge priority={grievance.priority || "MEDIUM"} />
          <SlaRiskBadge risk={slaRisk} />
        </div>
      </div>

      {grievance.sensitive && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
          <span>
            Sensitive grievance: auto-closure is disabled and PII must remain masked across traces and public views.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("category")}
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">{categoryName}</p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("department")}
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">
            {(grievance.current_department_id && deptMap.get(grievance.current_department_id)) ||
              grievance.current_department_id ||
              "Unassigned"}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Sentiment (Advisory)
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">
            {grievance.sentiment || "Not analyzed"}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("sla")} Due
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">
            {grievance.sla_due_at
              ? new Date(grievance.sla_due_at).toLocaleString()
              : "Not set"}
          </p>
        </div>
      </div>

      <div className="card p-6">
        <h2 className="mb-2 text-base font-semibold text-foreground">Complaint Text</h2>
        <p className="whitespace-pre-line text-sm text-foreground">
          {grievance.original_text || grievance.normalized_text_en || "Not provided"}
        </p>
      </div>

      {grievance.ai_summary && <AiSuggestionBanner text={grievance.ai_summary} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form onSubmit={handleStatusSubmit} className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">Update {t("status")}</h2>
          {allowed.length > 0 ? (
            <>
              <div>
                <Label htmlFor="officer-status-select">{t("status")}</Label>
                <select
                  id="officer-status-select"
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value)}
                  className="select"
                >
                  <option value="">Select next status...</option>
                  {allowed.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="officer-status-note">{t("note")}</Label>
                <Input
                  id="officer-status-note"
                  value={statusNote}
                  onChange={(e) => setStatusNote(e.target.value)}
                  placeholder="Optional note for audit timeline"
                />
              </div>
              <Button
                type="submit"
                disabled={updateStatusMutation.isPending || !newStatus}
              >
                {updateStatusMutation.isPending ? t("loading") : t("submit")}
              </Button>
            </>
          ) : (
            <p className="text-sm text-muted-foreground">
              No valid transitions from {grievance.status}.
            </p>
          )}
        </form>

        <form onSubmit={handleAssignSubmit} className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">{t("assign")}</h2>
          <div>
            <Label htmlFor="officer-assign-dept">{t("department")}</Label>
            <select
              id="officer-assign-dept"
              value={departmentId}
              onChange={(e) => {
                setDepartmentId(e.target.value);
                setOfficerId("");
              }}
              className="select"
            >
              <option value="">
                {grievance.current_department_id
                  ? `Keep current (${deptMap.get(grievance.current_department_id) || "current"})`
                  : "Select department..."}
              </option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}: {d.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <Label htmlFor="officer-assign-id">Department Officer (optional)</Label>
            <select
              id="officer-assign-id"
              value={officerId}
              onChange={(e) => setOfficerId(e.target.value)}
              className="select"
            >
              <option value="">Unassigned (department queue)</option>
              {filteredOfficers.map((o) => {
                const oid = o.officer_id || o.id;
                return (
                  <option key={oid} value={oid}>
                    {o.display_name || o.email || oid} ({o.officer_level || "duty"})
                  </option>
                );
              })}
            </select>
          </div>
          <div>
            <Label htmlFor="officer-assign-reason">{t("reason")}</Label>
            <Input
              id="officer-assign-reason"
              value={assignReason}
              onChange={(e) => setAssignReason(e.target.value)}
              placeholder="Assignment reason"
            />
          </div>
          <Button
            type="submit"
            disabled={
              assignMutation.isPending ||
              (!departmentId && !grievance.current_department_id)
            }
          >
            {assignMutation.isPending ? t("loading") : t("assign")}
          </Button>
        </form>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">{t("work.order")}s</h2>
          <form onSubmit={handleCreateWorkOrder} className="space-y-3">
            <div>
              <Label htmlFor="wo-dept">{t("department")}</Label>
              <select
                id="wo-dept"
                value={woDeptId}
                onChange={(e) => setWoDeptId(e.target.value)}
                className="select"
              >
                <option value="">
                  {grievance.current_department_id
                    ? `Current (${deptMap.get(grievance.current_department_id) || "dept"})`
                    : "Select department..."}
                </option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code}: {d.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="wo-instructions">Instructions</Label>
              <Input
                id="wo-instructions"
                value={woInstructions}
                onChange={(e) => setWoInstructions(e.target.value)}
                placeholder="Work order instructions..."
              />
            </div>
            <Button
              type="submit"
              disabled={
                createWorkOrderMutation.isPending ||
                (!woDeptId && !grievance.current_department_id)
              }
            >
              {createWorkOrderMutation.isPending ? t("loading") : "Create Work Order"}
            </Button>
          </form>

          {sessionWorkOrders.length > 0 && (
            <ul className="space-y-2 border-t border-border pt-3 text-xs">
              {sessionWorkOrders.map((wo) => (
                <li
                  key={wo.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-muted/40 p-2"
                >
                  <button
                    type="button"
                    onClick={() => setWoCallbackId(wo.id)}
                    className="font-mono text-primary hover:underline"
                  >
                    {wo.id}
                  </button>
                  <span className="font-semibold text-foreground">{wo.status}</span>
                </li>
              ))}
            </ul>
          )}

          <form onSubmit={handleWorkOrderCallback} className="space-y-3 border-t border-border pt-3">
            <p className="text-xs font-semibold text-foreground">
              Department Webhook Callback
            </p>
            <div>
              <Label htmlFor="wo-cb-id">Work Order UUID</Label>
              <Input
                id="wo-cb-id"
                value={woCallbackId}
                onChange={(e) => setWoCallbackId(e.target.value)}
                placeholder="Paste work order UUID..."
              />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <Label htmlFor="wo-cb-status">Callback Status</Label>
                <select
                  id="wo-cb-status"
                  value={woCallbackStatus}
                  onChange={(e) => setWoCallbackStatus(e.target.value)}
                  className="select"
                >
                  {WORK_ORDER_CALLBACK_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="wo-cb-ref">External Ref (optional)</Label>
                <Input
                  id="wo-cb-ref"
                  value={woCallbackRef}
                  onChange={(e) => setWoCallbackRef(e.target.value)}
                  placeholder="REF-123"
                />
              </div>
            </div>
            <div>
              <Label htmlFor="wo-cb-notes">Notes (optional)</Label>
              <Input
                id="wo-cb-notes"
                value={woCallbackNotes}
                onChange={(e) => setWoCallbackNotes(e.target.value)}
                placeholder="Department callback notes"
              />
            </div>
            <Button
              type="submit"
              variant="outline"
              disabled={workOrderCallbackMutation.isPending || !woCallbackId.trim()}
            >
              {workOrderCallbackMutation.isPending ? t("loading") : "Send Callback"}
            </Button>
          </form>
        </div>

        <div className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">
            Linked Tasks ({tasks.length})
          </h2>
          {tasks.length === 0 ? (
            <p className="text-sm text-muted-foreground">No linked tasks yet.</p>
          ) : (
            <div className="space-y-3">
              {tasks.map((task) => {
                const lockedReason = loopLockedTasks[task.task_id];
                return (
                  <div
                    key={task.task_id}
                    className={`space-y-2 rounded-md border p-3 text-sm ${
                      lockedReason ? "border-red-300 bg-red-50/40" : "border-border"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-foreground">
                        {deptMap.get(task.department_id) || task.department_id}
                      </span>
                      <div className="flex items-center gap-2">
                        {lockedReason && (
                          <span className="rounded border border-red-300 bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-900">
                            Loop Locked
                          </span>
                        )}
                        <span className="rounded border border-border bg-muted px-2 py-0.5 text-xs font-semibold">
                          {task.status}
                        </span>
                      </div>
                    </div>
                    {lockedReason && (
                      <p className="text-xs text-red-800">{lockedReason}</p>
                    )}
                    <div className="flex flex-wrap gap-2">
                      {(["READY", "IN_PROGRESS", "DONE"] as TaskItem["status"][]).map((st) => (
                        <Button
                          key={st}
                          size="sm"
                          variant="outline"
                          disabled={updateTaskMutation.isPending || task.status === st}
                          onClick={() => handleTaskStatus(task.task_id, st)}
                        >
                          {st}
                        </Button>
                      ))}
                    </div>
                    <div className="space-y-2 pt-1">
                      <label className="flex items-center gap-2 text-xs text-muted-foreground">
                        <input
                          type="checkbox"
                          checked={Boolean(transferProgress[task.task_id])}
                          onChange={(e) =>
                            setTransferProgress((prev) => ({
                              ...prev,
                              [task.task_id]: e.target.checked,
                            }))
                          }
                        />
                        Progress recorded since last transfer
                      </label>
                      <div className="flex gap-2">
                        <select
                          aria-label={`Transfer task ${task.task_id} to department`}
                          value={transferDepts[task.task_id] || ""}
                          onChange={(e) =>
                            setTransferDepts((prev) => ({
                              ...prev,
                              [task.task_id]: e.target.value,
                            }))
                          }
                          className="select h-9 text-xs"
                        >
                          <option value="">Transfer to department...</option>
                          {departments.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.code}: {d.name}
                            </option>
                          ))}
                        </select>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={!transferDepts[task.task_id] || transferTaskMutation.isPending}
                          onClick={() => handleTaskTransfer(task.task_id)}
                        >
                          Transfer
                        </Button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <form onSubmit={handleCreateTask} className="flex gap-2 border-t border-border pt-3">
            <select
              aria-label="New task department"
              value={taskDeptId}
              onChange={(e) => setTaskDeptId(e.target.value)}
              className="select"
            >
              <option value="">Add linked task for department...</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}: {d.name}
                </option>
              ))}
            </select>
            <Button type="submit" disabled={!taskDeptId || createTaskMutation.isPending}>
              Add Task
            </Button>
          </form>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">
            Repair {t("evidence")} & {t("verdict")}
          </h2>
          {evidence && (
            <div className="space-y-1 rounded-md border border-border bg-muted/40 p-3 text-sm">
              <p>
                <strong>{t("verdict")}:</strong>{" "}
                <span className="font-semibold text-primary">{evidence.verdict}</span>
              </p>
              {evidence.reasons && evidence.reasons.length > 0 && (
                <p className="text-xs text-muted-foreground">
                  {evidence.reasons.join("; ")}
                </p>
              )}
              {evidence.uncertain && evidence.uncertain.length > 0 && (
                <p className="text-xs text-muted-foreground">
                  {evidence.uncertain.join("; ")}
                </p>
              )}
            </div>
          )}

          <form onSubmit={handleEvidenceSubmit} className="space-y-3">
            <div>
              <Label htmlFor="ev-before">Before Photo URL</Label>
              <Input
                id="ev-before"
                value={photoBeforeUrl}
                onChange={(e) => setPhotoBeforeUrl(e.target.value)}
                placeholder="https://..."
              />
            </div>
            <div>
              <Label htmlFor="ev-after">After Photo URL</Label>
              <Input
                id="ev-after"
                value={photoAfterUrl}
                onChange={(e) => setPhotoAfterUrl(e.target.value)}
                placeholder="https://..."
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Note: URL strings alone are marked NEEDS_MORE_EVIDENCE until image bytes are verified server-side.
            </p>
            <Button
              type="submit"
              disabled={
                submitEvidenceMutation.isPending ||
                (!photoBeforeUrl.trim() && !photoAfterUrl.trim())
              }
            >
              {submitEvidenceMutation.isPending ? t("loading") : "Submit Evidence"}
            </Button>
          </form>
        </div>

        <div className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">
            Incident Group Link
          </h2>
          {grievance.incident_id ? (
            <div className="space-y-3 rounded-md border border-border bg-muted/40 p-3 text-sm">
              <p className="text-muted-foreground">
                Linked Incident:{" "}
                <span className="font-mono font-semibold text-foreground">
                  {grievance.incident_id}
                </span>
              </p>
              <Button
                size="sm"
                variant="outline"
                disabled={unlinkIncidentMutation.isPending}
                onClick={handleUnlinkIncident}
              >
                {unlinkIncidentMutation.isPending ? t("loading") : "Unlink Incident"}
              </Button>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              Not linked to any duplicate incident group.
            </p>
          )}
          <div className="flex gap-2 border-t border-border pt-3">
            <select
              aria-label="Select incident group"
              value={selectedIncidentId}
              onChange={(e) => setSelectedIncidentId(e.target.value)}
              className="select"
            >
              <option value="">Select incident to link...</option>
              {incidents.map((inc) => {
                const iid = inc.incident_id || inc.id;
                return (
                  <option key={iid} value={iid}>
                    {inc.title || iid} ({inc.grievance_count ?? 0} linked)
                  </option>
                );
              })}
            </select>
            <Button
              type="button"
              disabled={!selectedIncidentId || linkIncidentMutation.isPending}
              onClick={handleLinkIncident}
            >
              Link
            </Button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card space-y-4 p-6">
          <h2 className="text-base font-semibold text-foreground">
            {t("escalation")} History ({escalations.length})
          </h2>
          {escalations.length === 0 ? (
            <p className="text-sm text-muted-foreground">No escalations recorded.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {escalations.map((esc) => (
                <li key={esc.escalation_id} className="rounded-md border border-border p-3">
                  <div className="flex justify-between">
                    <span className="font-semibold">Level {esc.level}</span>
                    <span className="text-xs text-muted-foreground">{esc.triggered_by}</span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{esc.reason}</p>
                </li>
              ))}
            </ul>
          )}
          <div className="flex gap-2 border-t border-border pt-3">
            <Input
              aria-label="Escalation reason"
              value={escalateReason}
              onChange={(e) => setEscalateReason(e.target.value)}
              placeholder="Escalation reason..."
            />
            <Button
              variant="destructive"
              onClick={() => setConfirmEscalateOpen(true)}
              disabled={escalateMutation.isPending}
            >
              {t("escalate")}
            </Button>
          </div>
        </div>

        <div className="card p-6">
          <h2 className="mb-4 text-base font-semibold text-foreground">{t("timeline")}</h2>
          {timeline.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("no.data")}</p>
          ) : (
            <ol className="space-y-4 border-l-2 border-border pl-4">
              {timeline.map((event, idx) => (
                <li key={idx} className="relative">
                  <span
                    className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-primary"
                    aria-hidden="true"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={event.to_status} />
                    <span className="text-xs text-muted-foreground">{event.actor_type}</span>
                  </div>
                  {event.note && <p className="mt-1 text-sm text-foreground">{event.note}</p>}
                  {event.created_at && (
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {new Date(event.created_at).toLocaleString()}
                    </p>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmEscalateOpen}
        title="Escalate Grievance?"
        description="This moves the grievance up one level on the escalation ladder (duty to supervisor to senior)."
        confirmLabel={t("escalate")}
        destructive
        loading={escalateMutation.isPending}
        onConfirm={handleEscalate}
        onCancel={() => setConfirmEscalateOpen(false)}
      />
    </div>
  );
}
