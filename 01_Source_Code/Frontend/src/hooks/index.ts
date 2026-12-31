/* Reusable TanStack Query hooks for HackFusion frontend. */
"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  apiActivatePolicy,
  apiAdminAuditLogs,
  apiAdminDashboard,
  apiAdminSystemHealth,
  apiAdminUsers,
  apiAnalyticsSummary,
  apiAssignGrievance,
  apiCreateGrievance,
  apiCreateTask,
  apiCreateWorkOrder,
  apiDecideRecurrence,
  apiDecideReview,
  apiDemoClock,
  apiEscalate,
  apiGetCategories,
  apiGetDemoClock,
  apiGetDepartments,
  apiGetDrafts,
  apiGetEscalations,
  apiGetEvidenceVerdict,
  apiGetGrievanceDetail,
  apiGetGrievanceTimeline,
  apiGetGrievances,
  apiGetNotifications,
  apiGetReviews,
  apiGetTasks,
  apiGetUnconfirmed,
  apiHealth,
  apiLinkIncident,
  apiListIncidents,
  apiListOfficers,
  apiListPolicyVersions,
  apiListRecurrence,
  apiMarkNotificationRead,
  apiMe,
  apiScanEscalation,
  apiSubmitEvidence,
  apiTransferTask,
  apiUnlinkIncident,
  apiUpdateGrievanceStatus,
  apiUpdateTaskStatus,
  apiValidatePolicy,
  apiWorkOrderCallback,
} from "@/lib/api-client";
import type {
  GrievanceCreate,
  GrievanceStatus,
  ReviewDecisionType,
  TaskItem,
} from "@/types";

export const queryKeys = {
  me: (token: string | null) => ["me", token] as const,
  grievances: (token: string | null) => ["grievances", token] as const,
  grievance: (id: string) => ["grievance", id] as const,
  timeline: (id: string) => ["timeline", id] as const,
  categories: (token: string | null) => ["categories", token] as const,
  departments: (token: string | null) => ["departments", token] as const,
  reviews: (token: string | null) => ["reviews", token] as const,
  notifications: (token: string | null) => ["notifications", token] as const,
  analytics: (token: string | null) => ["analytics", token] as const,
  tasks: (grievanceId?: string) => ["tasks", grievanceId || "all"] as const,
  escalations: (grievanceId: string) => ["escalations", grievanceId] as const,
  evidence: (grievanceId: string) => ["evidence", grievanceId] as const,
  recurrence: (taluka?: string, locality?: string) =>
    ["recurrence", taluka || "", locality || ""] as const,
  policyVersions: (token: string | null) => ["policy-versions", token] as const,
  adminDashboard: (token: string | null) => ["admin-dashboard", token] as const,
  adminUsers: (token: string | null) => ["admin-users", token] as const,
  auditLogs: (token: string | null) => ["audit-logs", token] as const,
  systemHealth: (token: string | null) => ["system-health", token] as const,
  health: () => ["health"] as const,
  demoClock: (token: string | null) => ["demo-clock", token] as const,
  incidents: (token: string | null) => ["incidents", token] as const,
  officers: (token: string | null) => ["officers", token] as const,
  drafts: (token: string | null) => ["drafts", token] as const,
  unconfirmed: (token: string | null) => ["unconfirmed", token] as const,
};

export function useMe(token: string | null) {
  return useQuery({
    queryKey: queryKeys.me(token),
    queryFn: () => apiMe(token!),
    enabled: !!token,
  });
}

export function useGrievances(token: string | null, limit = 50) {
  return useQuery({
    queryKey: queryKeys.grievances(token),
    queryFn: () => apiGetGrievances(token!, limit),
    enabled: !!token,
  });
}

export function useInfiniteGrievances(token: string | null, limit = 20) {
  return useInfiniteQuery({
    queryKey: [...queryKeys.grievances(token), "infinite", limit],
    queryFn: ({ pageParam }) => apiGetGrievances(token!, limit, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.data.has_more ? (lastPage.data.next_cursor ?? undefined) : undefined,
    enabled: !!token,
  });
}

export function useGrievanceDetail(token: string | null, grievanceId: string) {
  return useQuery({
    queryKey: queryKeys.grievance(grievanceId),
    queryFn: () => apiGetGrievanceDetail(token!, grievanceId),
    enabled: !!token && !!grievanceId,
  });
}

export function useGrievanceTimeline(token: string | null, grievanceId: string) {
  return useQuery({
    queryKey: queryKeys.timeline(grievanceId),
    queryFn: () => apiGetGrievanceTimeline(token!, grievanceId),
    enabled: !!token && !!grievanceId,
  });
}

export function useCreateGrievance(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: GrievanceCreate) => apiCreateGrievance(token!, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}

export function useUpdateGrievanceStatus(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { status: GrievanceStatus; note?: string }) =>
      apiUpdateGrievanceStatus(token!, grievanceId, args.status, args.note),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(grievanceId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.timeline(grievanceId) });
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}

export function useAssignGrievance(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { departmentId: string; officerId?: string; reason?: string }) =>
      apiAssignGrievance(token!, grievanceId, args.departmentId, args.officerId, args.reason),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(grievanceId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.timeline(grievanceId) });
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
    },
  });
}

export function useCategories(token: string | null) {
  return useQuery({
    queryKey: queryKeys.categories(token),
    queryFn: () => apiGetCategories(token!),
    enabled: !!token,
    staleTime: 5 * 60_000,
  });
}

export function useDepartments(token: string | null) {
  return useQuery({
    queryKey: queryKeys.departments(token),
    queryFn: () => apiGetDepartments(token!),
    enabled: !!token,
    staleTime: 5 * 60_000,
  });
}

export function useReviews(token: string | null) {
  return useQuery({
    queryKey: queryKeys.reviews(token),
    queryFn: () => apiGetReviews(token!),
    enabled: !!token,
  });
}

export function useDecideReview(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { reviewId: string; decision: ReviewDecisionType; notes?: string }) =>
      apiDecideReview(token!, args.reviewId, args.decision, args.notes),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["reviews"] });
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
    },
  });
}

export function useNotifications(token: string | null) {
  return useQuery({
    queryKey: queryKeys.notifications(token),
    queryFn: () => apiGetNotifications(token!),
    enabled: !!token,
  });
}

export function useInfiniteNotifications(token: string | null, limit = 20) {
  return useInfiniteQuery({
    queryKey: [...queryKeys.notifications(token), "infinite", limit],
    queryFn: ({ pageParam }) => apiGetNotifications(token!, limit, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.data.has_more ? (lastPage.data.next_cursor ?? undefined) : undefined,
    enabled: !!token,
  });
}

export function useMarkNotificationRead(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (notificationId: string) => apiMarkNotificationRead(token!, notificationId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useAnalyticsSummary(token: string | null) {
  return useQuery({
    queryKey: queryKeys.analytics(token),
    queryFn: () => apiAnalyticsSummary(token!),
    enabled: !!token,
  });
}

export function useTasks(token: string | null, grievanceId?: string) {
  return useQuery({
    queryKey: queryKeys.tasks(grievanceId),
    queryFn: () => apiGetTasks(token!, grievanceId),
    enabled: !!token,
  });
}

export function useCreateTask(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { department_id: string; owner_officer_id?: string }) =>
      apiCreateTask(token!, { grievance_id: grievanceId, ...args }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.tasks(grievanceId) });
    },
  });
}

export function useUpdateTaskStatus(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { taskId: string; status: TaskItem["status"] }) =>
      apiUpdateTaskStatus(token!, args.taskId, args.status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.tasks(grievanceId) });
    },
  });
}

export function useTransferTask(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: {
      taskId: string;
      to_department_id: string;
      reason?: string;
      progress_since_last_transfer?: boolean;
    }) =>
      apiTransferTask(token!, args.taskId, {
        to_department_id: args.to_department_id,
        reason: args.reason,
        progress_since_last_transfer: args.progress_since_last_transfer,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.tasks(grievanceId) });
    },
  });
}

export function useEscalations(token: string | null, grievanceId: string) {
  return useQuery({
    queryKey: queryKeys.escalations(grievanceId),
    queryFn: () => apiGetEscalations(token!, grievanceId),
    enabled: !!token && !!grievanceId,
  });
}

export function useEscalateGrievance(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { reason?: string; trigger_key?: string }) =>
      apiEscalate(token!, grievanceId, args),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.escalations(grievanceId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(grievanceId) });
    },
  });
}

export function useScanEscalation(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiScanEscalation(token!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}

export function useEvidenceVerdict(token: string | null, grievanceId: string) {
  return useQuery({
    queryKey: queryKeys.evidence(grievanceId),
    queryFn: () => apiGetEvidenceVerdict(token!, grievanceId),
    enabled: !!token && !!grievanceId,
  });
}

export function useSubmitEvidence(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      photo_before_url?: string;
      photo_after_url?: string;
      location_before?: Record<string, unknown>;
      location_after?: Record<string, unknown>;
    }) => apiSubmitEvidence(token!, grievanceId, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.evidence(grievanceId) });
    },
  });
}

export function useRecurrence(token: string | null) {
  return useQuery({
    queryKey: queryKeys.recurrence(),
    queryFn: () => apiListRecurrence(token!),
    enabled: !!token,
  });
}

export function useDecideRecurrence(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { findingId: string; decision: "approved" | "dismissed" }) =>
      apiDecideRecurrence(token!, args.findingId, args.decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["recurrence"] });
    },
  });
}

export function usePolicyVersions(token: string | null) {
  return useQuery({
    queryKey: queryKeys.policyVersions(token),
    queryFn: () => apiListPolicyVersions(token!),
    enabled: !!token,
  });
}

export function useValidatePolicy(token: string | null) {
  return useMutation({
    mutationFn: (files: Record<string, string>) => apiValidatePolicy(token!, { files }),
  });
}

export function useActivatePolicy(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { files: Record<string, string>; content_hash?: string }) =>
      apiActivatePolicy(token!, args),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["policy-versions"] });
    },
  });
}

export function useAdminDashboard(token: string | null) {
  return useQuery({
    queryKey: queryKeys.adminDashboard(token),
    queryFn: () => apiAdminDashboard(token!),
    enabled: !!token,
  });
}

export function useAdminUsers(token: string | null) {
  return useQuery({
    queryKey: queryKeys.adminUsers(token),
    queryFn: () => apiAdminUsers(token!),
    enabled: !!token,
  });
}

export function useAdminAuditLogs(token: string | null) {
  return useQuery({
    queryKey: queryKeys.auditLogs(token),
    queryFn: () => apiAdminAuditLogs(token!),
    enabled: !!token,
  });
}

export function useInfiniteAuditLogs(token: string | null, limit = 20) {
  return useInfiniteQuery({
    queryKey: [...queryKeys.auditLogs(token), "infinite", limit],
    queryFn: ({ pageParam }) => apiAdminAuditLogs(token!, limit, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) =>
      lastPage.data.has_more ? (lastPage.data.next_cursor ?? undefined) : undefined,
    enabled: !!token,
  });
}

export function useAdminSystemHealth(token: string | null) {
  return useQuery({
    queryKey: queryKeys.systemHealth(token),
    queryFn: () => apiAdminSystemHealth(token!),
    enabled: !!token,
  });
}

export function useBackendHealth() {
  return useQuery({
    queryKey: queryKeys.health(),
    queryFn: () => apiHealth(),
  });
}

export function useDemoClock(token: string | null) {
  return useQuery({
    queryKey: queryKeys.demoClock(token),
    queryFn: () => apiGetDemoClock(token!),
    enabled: !!token,
  });
}

export function useSetDemoClock(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { offset_seconds?: number; fixed_now?: string | null }) =>
      apiDemoClock(token!, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["demo-clock"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}

export function useIncidents(token: string | null) {
  return useQuery({
    queryKey: queryKeys.incidents(token),
    queryFn: () => apiListIncidents(token!),
    enabled: !!token,
  });
}

export function useOfficers(token: string | null, limit = 100) {
  return useQuery({
    queryKey: [...queryKeys.officers(token), limit],
    queryFn: () => apiListOfficers(token!, limit),
    enabled: !!token,
  });
}

export function useDrafts(token: string | null) {
  return useQuery({
    queryKey: queryKeys.drafts(token),
    queryFn: () => apiGetDrafts(token!),
    enabled: !!token,
  });
}

export function useUnconfirmed(token: string | null) {
  return useQuery({
    queryKey: queryKeys.unconfirmed(token),
    queryFn: () => apiGetUnconfirmed(token!),
    enabled: !!token,
  });
}

export function useCreateWorkOrder(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      department_id: string;
      instructions?: string;
      idempotency_key?: string;
    }) =>
      apiCreateWorkOrder(token!, {
        grievance_id: grievanceId,
        ...body,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(grievanceId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.timeline(grievanceId) });
    },
  });
}

export function useWorkOrderCallback(token: string | null, grievanceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: {
      workOrderId: string;
      status?: string;
      external_reference?: string;
      notes?: string;
    }) =>
      apiWorkOrderCallback(token!, args.workOrderId, {
        status: args.status,
        external_reference: args.external_reference,
        notes: args.notes,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(grievanceId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.timeline(grievanceId) });
    },
  });
}

export function useLinkIncident(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { incidentId: string; grievanceId: string }) =>
      apiLinkIncident(token!, args.incidentId, args.grievanceId),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(vars.grievanceId) });
    },
  });
}

export function useUnlinkIncident(token: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { incidentId: string; grievanceId: string }) =>
      apiUnlinkIncident(token!, args.incidentId, args.grievanceId),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: queryKeys.grievance(vars.grievanceId) });
    },
  });
}
