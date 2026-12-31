"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { PlusCircle, Search } from "lucide-react";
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
import { Button, buttonVariants } from "@/components/ui/button";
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

export default function GrievancesListPage() {
  const { token, profile } = useAuth();
  const { t } = useLang();
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");

  const grievancesQuery = useInfiniteGrievances(token, 20);
  const categoriesQuery = useCategories(token);

  useRealtime(
    profile?.id ? [`citizen:${profile.id}`] : [],
    [["grievances", token]]
  );

  const categoryMap = useMemo(() => {
    const items = categoriesQuery.data?.data?.items || [];
    return new Map(items.map((c) => [c.id, c.name]));
  }, [categoriesQuery.data]);

  const allItems = useMemo(() => {
    return grievancesQuery.data?.pages.flatMap((p) => p.data.items || []) || [];
  }, [grievancesQuery.data]);

  const filteredItems = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return allItems.filter((g) => {
      if (statusFilter !== "ALL" && g.status !== statusFilter) return false;
      if (!q) return true;
      const catName = (g.category_id && categoryMap.get(g.category_id)) || "";
      return (
        g.tracking_no.toLowerCase().includes(q) ||
        (g.category_id || "").toLowerCase().includes(q) ||
        catName.toLowerCase().includes(q)
      );
    });
  }, [allItems, statusFilter, searchTerm, categoryMap]);

  if (grievancesQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (grievancesQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("my.grievances")}</h1>
        <ErrorBanner
          message={grievancesQuery.error.message}
          onRetry={() => grievancesQuery.refetch()}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            {t("my.grievances")}
          </h1>
          <p className="text-sm text-muted-foreground">
            View, filter, and track all your submitted grievances.
          </p>
        </div>
        <Link
          href="/citizen/grievances/new"
          className={buttonVariants({ size: "sm" })}
        >
          <PlusCircle className="h-4 w-4" aria-hidden="true" />
          {t("new.grievance")}
        </Link>
      </div>

      <search className="card p-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <Label htmlFor="citizen-search" className="mb-1.5">
              {t("search")}
            </Label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                id="citizen-search"
                type="search"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search by tracking number or category..."
                className="pl-9"
              />
            </div>
          </div>
          <div>
            <Label htmlFor="citizen-status-filter" className="mb-1.5">
              {t("status")}
            </Label>
            <select
              id="citizen-status-filter"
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

      {filteredItems.length === 0 ? (
        <EmptyState
          title={t("no.data")}
          description="No grievances match the current filter."
          action={
            <Link href="/citizen/grievances/new" className={buttonVariants()}>
              {t("new.grievance")}
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {filteredItems.map((g) => {
            const slaRisk = g.breach_risk
              ? g.breach_risk > 0.7
                ? "BREACHED"
                : g.breach_risk > 0.4
                ? "AT_RISK"
                : "LOW"
              : "LOW";

            return (
              <Link
                key={g.id}
                href={`/citizen/grievances/${g.id}`}
                className="card flex flex-wrap items-center justify-between gap-4 p-4 transition-colors hover:bg-muted/40"
              >
                <div className="space-y-1">
                  <p className="font-mono text-sm font-bold text-primary">
                    {g.tracking_no}
                  </p>
                  <p className="text-sm text-foreground">
                    {(g.category_id && categoryMap.get(g.category_id)) ||
                      g.category_id ||
                      "Uncategorized"}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Submitted {new Date(g.submitted_at).toLocaleString()}
                    {g.sla_due_at
                      ? ` | SLA due ${new Date(g.sla_due_at).toLocaleDateString()}`
                      : ""}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={g.status} />
                  <PriorityBadge priority={g.priority || "MEDIUM"} />
                  <SlaRiskBadge risk={slaRisk} />
                </div>
              </Link>
            );
          })}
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
