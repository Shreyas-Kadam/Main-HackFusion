"use client";

import Link from "next/link";
import { use, useMemo, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import {
  queryKeys,
  useCategories,
  useDepartments,
  useGrievanceDetail,
  useGrievanceTimeline,
  useUpdateGrievanceStatus,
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

export default function GrievanceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: grievanceId } = use(params);
  const { token, role } = useAuth();
  const { t } = useLang();

  const detailQuery = useGrievanceDetail(token, grievanceId);
  const timelineQuery = useGrievanceTimeline(token, grievanceId);
  const categoriesQuery = useCategories(token);
  const departmentsQuery = useDepartments(token);
  const updateStatusMutation = useUpdateGrievanceStatus(token, grievanceId);

  const [pendingAction, setPendingAction] = useState<"CLOSED" | "REOPENED" | null>(null);
  const [resolutionNote, setResolutionNote] = useState("");

  useRealtime(
    grievanceId ? [`grievance:${grievanceId}`] : [],
    [queryKeys.grievance(grievanceId), queryKeys.timeline(grievanceId)]
  );

  const categoryName = useMemo(() => {
    const items = categoriesQuery.data?.data?.items || [];
    const catId = detailQuery.data?.data?.category_id;
    return items.find((c) => c.id === catId)?.name || catId || "Uncategorized";
  }, [categoriesQuery.data, detailQuery.data]);

  const departmentName = useMemo(() => {
    const items = departmentsQuery.data?.data?.items || [];
    const deptId = detailQuery.data?.data?.current_department_id;
    if (!deptId) return "Pending Assignment";
    return items.find((d) => d.id === deptId)?.name || deptId;
  }, [departmentsQuery.data, detailQuery.data]);

  if (detailQuery.isLoading || timelineQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (detailQuery.isError) {
    return (
      <div className="space-y-4">
        <Link href="/citizen/grievances" className="text-sm font-medium text-primary hover:underline">
          ← {t("back")}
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
    return <div className="card p-6 text-sm text-muted-foreground">{t("not.found")}</div>;
  }

  const timeline = timelineQuery.data?.data?.timeline || [];
  const slaRisk = grievance.breach_risk
    ? grievance.breach_risk > 0.7
      ? "BREACHED"
      : grievance.breach_risk > 0.4
      ? "AT_RISK"
      : "LOW"
    : "LOW";

  const canConfirmOrDispute = role === "citizen" && grievance.status === "RESOLVED";

  const handleConfirmAction = async () => {
    if (!pendingAction) return;
    const action = pendingAction;
    setPendingAction(null);
    try {
      await updateStatusMutation.mutateAsync({
        status: action,
        note:
          resolutionNote.trim() ||
          (action === "CLOSED" ? "Citizen confirmed resolution" : "Citizen disputed resolution"),
      });
      setResolutionNote("");
      toaster.success(
        action === "CLOSED" ? "Resolution confirmed" : "Grievance reopened"
      );
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb">
        <Link href="/citizen/grievances" className="text-sm font-medium text-primary hover:underline">
          ← {t("back")} to {t("my.grievances")}
        </Link>
      </nav>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-mono text-2xl font-bold text-foreground">
            {grievance.tracking_no}
          </h1>
          <p className="text-sm text-muted-foreground">
            Submitted {new Date(grievance.submitted_at).toLocaleString()}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={grievance.status} />
          <PriorityBadge priority={grievance.priority || "MEDIUM"} />
          <SlaRiskBadge risk={slaRisk} />
        </div>
      </div>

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
          <p className="mt-1 text-sm font-medium text-foreground">{departmentName}</p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("sla")} Due Date
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">
            {grievance.sla_due_at
              ? new Date(grievance.sla_due_at).toLocaleString()
              : "Pending policy calculation"}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Location
          </p>
          <p className="mt-1 text-sm font-medium text-foreground">
            {[grievance.locality, grievance.taluka].filter(Boolean).join(", ") || "Not specified"}
          </p>
        </div>
      </div>

      <div className="card p-6">
        <h2 className="text-base font-semibold text-foreground mb-2">
          Original Complaint
        </h2>
        <p className="whitespace-pre-line text-sm text-foreground">
          {grievance.original_text || grievance.normalized_text_en || "—"}
        </p>
      </div>

      {grievance.ai_summary && <AiSuggestionBanner text={grievance.ai_summary} />}

      {canConfirmOrDispute && (
        <div className="card border-emerald-200 bg-emerald-50/50 p-6 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-foreground">
              {t("confirm.resolution")}
            </h2>
            <p className="text-sm text-muted-foreground">
              This grievance has been marked resolved. Confirm if the repair is satisfactory, or dispute to reopen the same grievance ID.
            </p>
          </div>
          <div>
            <Label htmlFor="citizen-resolution-note">{t("note")} (optional)</Label>
            <Input
              id="citizen-resolution-note"
              value={resolutionNote}
              onChange={(e) => setResolutionNote(e.target.value)}
              placeholder="Add comments on the resolution..."
            />
          </div>
          <div className="flex flex-wrap gap-3">
            <Button
              onClick={() => setPendingAction("CLOSED")}
              disabled={updateStatusMutation.isPending}
            >
              {t("confirm.resolution")}
            </Button>
            <Button
              variant="outline"
              onClick={() => setPendingAction("REOPENED")}
              disabled={updateStatusMutation.isPending}
            >
              {t("dispute")}
            </Button>
          </div>
        </div>
      )}

      <div className="card p-6">
        <h2 className="text-base font-semibold text-foreground mb-4">
          {t("timeline")}
        </h2>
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
                  <span className="text-xs font-medium text-muted-foreground">
                    by {event.actor_type}
                  </span>
                </div>
                {event.note && (
                  <p className="mt-1 text-sm text-foreground">{event.note}</p>
                )}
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

      <ConfirmDialog
        open={pendingAction !== null}
        title={
          pendingAction === "CLOSED"
            ? "Confirm Grievance Resolution?"
            : "Dispute & Reopen Grievance?"
        }
        description={
          pendingAction === "CLOSED"
            ? "This will mark the grievance as CLOSED."
            : "This will reopen the same grievance ID for further review and escalation."
        }
        confirmLabel={pendingAction === "CLOSED" ? t("confirm.resolution") : t("dispute")}
        destructive={pendingAction === "REOPENED"}
        loading={updateStatusMutation.isPending}
        onConfirm={handleConfirmAction}
        onCancel={() => setPendingAction(null)}
      />
    </div>
  );
}
