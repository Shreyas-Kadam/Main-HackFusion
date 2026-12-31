"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useCategories, useInfiniteGrievances } from "@/hooks";
import { useRealtime } from "@/hooks/realtime";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  PriorityBadge,
  SlaRiskBadge,
  StatusBadge,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";

const STATUS_OPTIONS = [
  "ALL",
  "SUBMITTED",
  "IN_REVIEW",
  "ASSIGNED",
  "IN_PROGRESS",
  "RESOLVED",
  "CLOSED",
  "REOPENED",
] as const;

export default function QueuePage() {
  const { token, profile } = useAuth();
  const { t } = useLang();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");

  const grievancesQuery = useInfiniteGrievances(token, 20);
  const categoriesQuery = useCategories(token);

  useRealtime(
    profile?.id ? [`staff:${profile.id}`] : [],
    [["grievances", token]]
  );

  const categoryMap = useMemo(() => {
    const items = categoriesQuery.data?.data?.items || [];
    return new Map(items.map((c) => [c.id, c.name]));
  }, [categoriesQuery.data]);

  const items = useMemo(() => {
    return grievancesQuery.data?.pages.flatMap((p) => p.data.items || []) || [];
  }, [grievancesQuery.data]);

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return items.filter((g) => {
      if (statusFilter !== "ALL" && g.status !== statusFilter) return false;
      if (!q) return true;
      const catName = (g.category_id && categoryMap.get(g.category_id)) || "";
      return (
        g.tracking_no.toLowerCase().includes(q) ||
        (g.category_id || "").toLowerCase().includes(q) ||
        catName.toLowerCase().includes(q)
      );
    });
  }, [items, statusFilter, searchTerm, categoryMap]);

  if (grievancesQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (grievancesQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("queue")}</h1>
        <ErrorBanner
          message={grievancesQuery.error.message}
          onRetry={() => grievancesQuery.refetch()}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("queue")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Department-scoped grievances ordered by most recent submission.
        </p>
      </div>

      <search className="card p-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <Label htmlFor="officer-search">{t("search")}</Label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                id="officer-search"
                type="search"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search by tracking number or category..."
                className="pl-9"
              />
            </div>
          </div>
          <div>
            <Label htmlFor="officer-status-filter">{t("status")}</Label>
            <select
              id="officer-status-filter"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="select"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt === "ALL" ? t("all") : opt}
                </option>
              ))}
            </select>
          </div>
        </div>
      </search>

      {filtered.length === 0 ? (
        <EmptyState title={t("no.data")} description="No grievances in queue for this filter." />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-labelledby="officer-queue-caption" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <caption id="officer-queue-caption" className="sr-only">
                Officer grievance queue
              </caption>
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">{t("tracking.no")}</th>
                  <th scope="col" className="px-4 py-3">{t("status")}</th>
                  <th scope="col" className="px-4 py-3">{t("priority")}</th>
                  <th scope="col" className="px-4 py-3">{t("sla")}</th>
                  <th scope="col" className="px-4 py-3">{t("sensitive")}</th>
                  <th scope="col" className="px-4 py-3">{t("category")}</th>
                  <th scope="col" className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filtered.map((g) => {
                  const risk = g.breach_risk
                    ? g.breach_risk > 0.7
                      ? "BREACHED"
                      : g.breach_risk > 0.4
                      ? "AT_RISK"
                      : "LOW"
                    : "LOW";
                  return (
                    <tr key={g.id} className="hover:bg-muted/40">
                      <td className="px-4 py-3 font-mono font-semibold text-primary">
                        <Link
                          href={`/officer/grievances/${g.id}`}
                          className="hover:underline"
                        >
                          {g.tracking_no}
                        </Link>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={g.status} />
                      </td>
                      <td className="px-4 py-3">
                        <PriorityBadge priority={g.priority || "MEDIUM"} />
                      </td>
                      <td className="px-4 py-3">
                        <SlaRiskBadge risk={risk} />
                      </td>
                      <td className="px-4 py-3 text-xs font-medium">
                        {g.sensitive ? "Yes" : "No"}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        {(g.category_id && categoryMap.get(g.category_id)) ||
                          g.category_id ||
                          "Uncategorized"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Link
                          href={`/officer/grievances/${g.id}`}
                          className="text-xs font-semibold text-primary hover:underline"
                        >
                          Open
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {grievancesQuery.hasNextPage && (
        <div className="flex justify-center">
          <Button
            variant="outline"
            onClick={() => grievancesQuery.fetchNextPage()}
            disabled={grievancesQuery.isFetchingNextPage}
          >
            {grievancesQuery.isFetchingNextPage ? t("loading") : t("load.more")}
          </Button>
        </div>
      )}
    </div>
  );
}
