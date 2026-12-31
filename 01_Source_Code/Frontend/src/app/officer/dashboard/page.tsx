"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth-provider";
import {
  useAnalyticsSummary,
  useDecideRecurrence,
  useRecurrence,
  useReviews,
  useUnconfirmed,
} from "@/hooks";
import { useLang } from "@/lib/i18n";
import { useRealtime } from "@/hooks/realtime";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/shared";
import { Button, buttonVariants } from "@/components/ui/button";
import { toaster } from "@/components/ui/sonner";

export default function OfficerDashboard() {
  const { token, profile } = useAuth();
  const { t } = useLang();

  const summaryQuery = useAnalyticsSummary(token);
  const reviewsQuery = useReviews(token);
  const unconfirmedQuery = useUnconfirmed(token);
  const recurrenceQuery = useRecurrence(token);
  const decideRecurrence = useDecideRecurrence(token);

  useRealtime(
    profile?.id ? [`staff:${profile.id}`] : [],
    [["analytics", token], ["reviews", token], ["unconfirmed"], ["recurrence"]]
  );

  if (summaryQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (summaryQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("dashboard")}</h1>
        <ErrorBanner
          message={summaryQuery.error.message}
          onRetry={() => summaryQuery.refetch()}
        />
      </div>
    );
  }

  const summary = summaryQuery.data?.data || {
    total_grievances: 0,
    open_grievances: 0,
    resolved_grievances: 0,
    breached_sla: 0,
  };
  const reviews = reviewsQuery.data?.data?.items || [];
  const pendingReviews = reviews.filter((r) => r.status === "PENDING");
  const unconfirmed = unconfirmedQuery.data?.data?.items || [];
  const recurrence = recurrenceQuery.data?.data?.items || [];

  const handleRecurrenceDecision = async (
    findingId: string,
    decision: "approved" | "dismissed"
  ) => {
    try {
      await decideRecurrence.mutateAsync({ findingId, decision });
      toaster.success(`Recurrence proposal ${decision}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Officer Workspace
          </h1>
          <p className="text-sm text-muted-foreground">
            Signed in as {profile?.display_name || profile?.email}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/officer/queue" className={buttonVariants({ size: "sm" })}>
            {t("queue")}
          </Link>
          <Link
            href="/officer/reviews"
            className={buttonVariants({ size: "sm", variant: "outline" })}
          >
            {t("reviews")} ({pendingReviews.length})
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("total.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">
            {summary.total_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("open.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-primary">
            {summary.open_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("resolved.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-emerald-700">
            {summary.resolved_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("breached.sla")}
          </p>
          <p className="mt-2 text-3xl font-bold text-red-700">
            {summary.breached_sla}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("pending.reviews")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">
            {pendingReviews.length}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="card space-y-3 p-5" aria-labelledby="unconfirmed-heading">
          <h2 id="unconfirmed-heading" className="text-base font-semibold text-foreground">
            Unconfirmed Repairs Queue ({unconfirmed.length})
          </h2>
          {unconfirmed.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No resolved grievances waiting over 48h for citizen confirmation.
            </p>
          ) : (
            <div className="space-y-2">
              {unconfirmed.map((u) => (
                <Link
                  key={u.grievance_id}
                  href={`/officer/grievances/${u.grievance_id}`}
                  className="flex items-center justify-between rounded-md border border-border p-3 text-sm hover:bg-muted/50"
                >
                  <span className="font-mono font-semibold text-primary">
                    {u.tracking_no}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {u.days_unconfirmed} day(s) unconfirmed
                  </span>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="recurrence-heading">
          <h2 id="recurrence-heading" className="text-base font-semibold text-foreground">
            {t("recurrence")} Proposals ({recurrence.length})
          </h2>
          {recurrence.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No recurring-problem inspection proposals detected.
            </p>
          ) : (
            <div className="space-y-3">
              {recurrence.map((f) => (
                <div
                  key={f.finding_id}
                  className="space-y-2 rounded-md border border-border p-3 text-sm"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">
                      {f.locality}, {f.taluka}
                    </span>
                    <span className="rounded border border-border bg-muted px-2 py-0.5 text-xs font-medium uppercase">
                      {f.finding} | {f.officer_decision}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">{f.reason}</p>
                  {f.officer_decision === "pending" && f.proposed_inspection && (
                    <div className="flex gap-2 pt-1">
                      <Button
                        size="sm"
                        disabled={decideRecurrence.isPending}
                        onClick={() => handleRecurrenceDecision(f.finding_id, "approved")}
                      >
                        {t("approve")}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={decideRecurrence.isPending}
                        onClick={() => handleRecurrenceDecision(f.finding_id, "dismissed")}
                      >
                        {t("dismiss")}
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
