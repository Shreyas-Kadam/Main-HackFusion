"use client";

import Link from "next/link";
import { PlusCircle, RefreshCw } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useCategories, useDrafts, useGrievances } from "@/hooks";
import { useRealtime } from "@/hooks/realtime";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  PriorityBadge,
  StatusBadge,
} from "@/components/shared";
import { Button } from "@/components/ui/button";

export default function CitizenDashboard() {
  const { token, profile, needsPhoneVerification } = useAuth();
  const { t } = useLang();
  const grievancesQuery = useGrievances(token, 50);
  const categoriesQuery = useCategories(token);
  const draftsQuery = useDrafts(token);

  useRealtime(
    profile?.id ? [`citizen:${profile.id}`] : [],
    [["grievances", token]]
  );

  if (grievancesQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (grievancesQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("dashboard")}</h1>
        <ErrorBanner
          message={grievancesQuery.error.message}
          onRetry={() => grievancesQuery.refetch()}
        />
      </div>
    );
  }

  const grievances = grievancesQuery.data?.data?.items || [];
  const categories = categoriesQuery.data?.data?.items || [];
  const drafts = draftsQuery.data?.data?.items || [];
  const categoryMap = new Map(categories.map((c) => [c.id, c.name]));

  const totalCount = grievances.length;
  const openCount = grievances.filter(
    (g) => g.status !== "RESOLVED" && g.status !== "CLOSED"
  ).length;
  const resolvedCount = grievances.filter(
    (g) => g.status === "RESOLVED" || g.status === "CLOSED"
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Welcome, {profile?.display_name || profile?.email || "Citizen"}
          </h1>
          <p className="text-sm text-muted-foreground">
            Track your grievances, resume drafts, and view live status updates.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => grievancesQuery.refetch()}
            disabled={grievancesQuery.isFetching}
          >
            <RefreshCw
              className={`h-4 w-4 ${grievancesQuery.isFetching ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            {t("refresh")}
          </Button>
          <Link href="/citizen/grievances/new">
            <Button size="sm">
              <PlusCircle className="h-4 w-4" aria-hidden="true" />
              {t("new.grievance")}
            </Button>
          </Link>
        </div>
      </div>

      {needsPhoneVerification && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          <span>Please verify your phone number to complete onboarding.</span>
          <Link href="/onboarding/phone">
            <Button size="sm" variant="outline">
              Verify Phone
            </Button>
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {t("total.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">{totalCount}</p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {t("open.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-blue-700">{openCount}</p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {t("resolved.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-emerald-700">{resolvedCount}</p>
        </div>
      </div>

      {drafts.length > 0 && (
        <section className="space-y-3" aria-labelledby="drafts-heading">
          <h2 id="drafts-heading" className="text-base font-semibold text-foreground">
            Continue Your Report ({drafts.length} unfinished draft{drafts.length > 1 ? "s" : ""})
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {drafts.slice(0, 4).map((d) => (
              <Link
                key={d.session_id}
                href={`/citizen/grievances/new?session=${encodeURIComponent(d.session_id)}`}
                className="card flex items-center justify-between p-4 transition-colors hover:bg-muted/50"
              >
                <div>
                  <p className="text-sm font-medium text-foreground">
                    Draft ({d.language?.toUpperCase() || "EN"})
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {d.created_at ? new Date(d.created_at).toLocaleString() : "Recent draft"}
                  </p>
                </div>
                <span className="text-xs font-semibold text-primary">Resume →</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section className="space-y-3" aria-labelledby="recent-heading">
        <div className="flex items-center justify-between">
          <h2 id="recent-heading" className="text-base font-semibold text-foreground">
            Recent Grievances
          </h2>
          <Link
            href="/citizen/grievances"
            className="text-sm font-medium text-primary hover:underline"
          >
            View all
          </Link>
        </div>

        {grievances.length === 0 ? (
          <EmptyState
            title="No grievances submitted yet"
            description="Submit a new grievance via text or voice to receive a tracking number."
            action={
              <Link href="/citizen/grievances/new">
                <Button>{t("new.grievance")}</Button>
              </Link>
            }
          />
        ) : (
          <div className="space-y-3">
            {grievances.slice(0, 5).map((g) => (
              <Link
                key={g.id}
                href={`/citizen/grievances/${g.id}`}
                className="card flex flex-wrap items-center justify-between gap-4 p-4 transition-colors hover:bg-muted/40"
              >
                <div className="space-y-1">
                  <p className="font-mono text-sm font-bold text-primary">
                    {g.tracking_no}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {(g.category_id && categoryMap.get(g.category_id)) ||
                      g.category_id ||
                      "Uncategorized"}{" "}
                    · Submitted {new Date(g.submitted_at).toLocaleDateString()}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={g.status} />
                  <PriorityBadge priority={g.priority || "MEDIUM"} />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
