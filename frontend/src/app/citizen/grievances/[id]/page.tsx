"use client";

import Link from "next/link";
import { use, useMemo } from "react";
import { useAuth } from "@/components/auth-provider";
import {
  queryKeys,
  useCategories,
  useDepartments,
  useEscalations,
  useEvidenceVerdict,
  useGrievanceDetail,
  useGrievanceTimeline,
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

export default function GrievanceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: grievanceId } = use(params);
  const { token } = useAuth();
  const { t } = useLang();

  const detailQuery = useGrievanceDetail(token, grievanceId);
  const timelineQuery = useGrievanceTimeline(token, grievanceId);
  const escalationsQuery = useEscalations(token, grievanceId);
  const evidenceQuery = useEvidenceVerdict(token, grievanceId);
  const categoriesQuery = useCategories(token);
  const departmentsQuery = useDepartments(token);

  useRealtime(
    grievanceId ? [`grievance:${grievanceId}`] : [],
    [
      queryKeys.grievance(grievanceId),
      queryKeys.timeline(grievanceId),
      queryKeys.escalations(grievanceId),
      queryKeys.evidence(grievanceId),
    ]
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
        <Link
          href="/citizen/grievances"
          className="text-sm font-medium text-primary hover:underline"
        >
          Back to {t("my.grievances")}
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
  const escalations = escalationsQuery.data?.data?.items || [];
  const evidence = evidenceQuery.data?.data;
  const slaRisk = grievance.breach_risk
    ? grievance.breach_risk > 0.7
      ? "BREACHED"
      : grievance.breach_risk > 0.4
      ? "AT_RISK"
      : "LOW"
    : "LOW";

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb">
        <Link
          href="/citizen/grievances"
          className="text-sm font-medium text-primary hover:underline"
        >
          Back to {t("my.grievances")}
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

      {grievance.sensitive && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
          This grievance is marked sensitive. It is handled by authorized reviewers and cannot be downgraded or auto-closed.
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
            {[grievance.locality, grievance.taluka].filter(Boolean).join(", ") ||
              "Not specified"}
          </p>
        </div>
      </div>

      <div className="card p-6">
        <h2 className="mb-2 text-base font-semibold text-foreground">
          Original Complaint
        </h2>
        <p className="whitespace-pre-line text-sm text-foreground">
          {grievance.original_text || grievance.normalized_text_en || "Not provided"}
        </p>
      </div>

      {grievance.ai_summary && <AiSuggestionBanner text={grievance.ai_summary} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section className="card p-6 space-y-3" aria-labelledby="escalation-heading">
          <h2 id="escalation-heading" className="text-base font-semibold text-foreground">
            {t("escalation")} History (Level {grievance.escalation_level})
          </h2>
          {escalationsQuery.isLoading ? (
            <p className="text-sm text-muted-foreground">{t("loading")}</p>
          ) : escalationsQuery.isError ? (
            <p className="text-sm text-destructive">{escalationsQuery.error.message}</p>
          ) : escalations.length === 0 ? (
            <p className="text-sm text-muted-foreground">No escalations recorded.</p>
          ) : (
            <ul className="space-y-3">
              {escalations.map((esc) => (
                <li
                  key={esc.escalation_id}
                  className="rounded-md border border-border bg-muted/40 p-3 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">
                      Level {esc.level}
                    </span>
                    <span className="text-xs uppercase text-muted-foreground">
                      {esc.triggered_by}
                    </span>
                  </div>
                  <p className="mt-1 text-muted-foreground">{esc.reason}</p>
                  {esc.created_at && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {new Date(esc.created_at).toLocaleString()}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card p-6 space-y-3" aria-labelledby="evidence-heading">
          <h2 id="evidence-heading" className="text-base font-semibold text-foreground">
            {t("evidence")} {t("verdict")}
          </h2>
          {evidenceQuery.isLoading ? (
            <p className="text-sm text-muted-foreground">{t("loading")}</p>
          ) : evidenceQuery.isError ? (
            <p className="text-sm text-destructive">{evidenceQuery.error.message}</p>
          ) : !evidence ? (
            <p className="text-sm text-muted-foreground">No evidence submitted yet.</p>
          ) : (
            <div className="space-y-2 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Current Verdict</span>
                <span className="rounded border border-border bg-muted px-2 py-0.5 text-xs font-semibold text-foreground">
                  {evidence.verdict}
                </span>
              </div>
              {evidence.checked_at && (
                <p className="text-xs text-muted-foreground">
                  Checked {new Date(evidence.checked_at).toLocaleString()}
                </p>
              )}
              {evidence.reasons && evidence.reasons.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                  {evidence.reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}
              {evidence.uncertain && evidence.uncertain.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                  {evidence.uncertain.map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              )}
              {evidence.suspicious && evidence.suspicious.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-xs text-red-800">
                  {evidence.suspicious.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      </div>

      <div className="card p-6">
        <h2 className="mb-4 text-base font-semibold text-foreground">
          {t("timeline")}
        </h2>
        <p className="mb-4 text-xs text-muted-foreground">
          Status updates are read-only for citizens and are recorded by authorized department officers.
        </p>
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
    </div>
  );
}
