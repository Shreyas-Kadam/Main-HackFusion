"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useAuth } from "@/components/auth-provider";
import { useCategories, useGrievances, useScanEscalation } from "@/hooks";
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
import { toaster } from "@/components/ui/sonner";

export default function SLARisksPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const grievancesQuery = useGrievances(token, 100);
  const categoriesQuery = useCategories(token);
  const scanMutation = useScanEscalation(token);

  const categoryMap = useMemo(() => {
    const items = categoriesQuery.data?.data?.items || [];
    return new Map(items.map((c) => [c.id, c.name]));
  }, [categoriesQuery.data]);

  if (grievancesQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (grievancesQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("sla.risks")}</h1>
        <ErrorBanner
          message={grievancesQuery.error.message}
          onRetry={() => grievancesQuery.refetch()}
        />
      </div>
    );
  }

  const allItems = grievancesQuery.data?.data?.items || [];
  const nowMs = Date.now();
  const atRisk = allItems.filter((g) => {
    if (g.status === "RESOLVED" || g.status === "CLOSED") return false;
    const hasRisk = typeof g.breach_risk === "number" && g.breach_risk > 0.4;
    const isPastDue = g.sla_due_at ? new Date(g.sla_due_at).getTime() < nowMs : false;
    return hasRisk || isPastDue;
  });

  const handleScan = async () => {
    try {
      const res = await scanMutation.mutateAsync();
      toaster.success(
        `Scanned ${res.data?.scanned ?? 0} overdue case(s), escalated ${res.data?.escalated ?? 0}`
      );
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            {t("sla.risks")}
          </h1>
          <p className="text-sm text-muted-foreground">
            Open cases past SLA due date or flagged with elevated breach risk from the backend.
          </p>
        </div>
        <Button onClick={handleScan} disabled={scanMutation.isPending} size="sm">
          {scanMutation.isPending ? t("loading") : "Run SLA Escalation Scan"}
        </Button>
      </div>

      {atRisk.length === 0 ? (
        <EmptyState
          title="No SLA-at-risk grievances"
          description="Only cases with backend-reported breach risk > 0.4 or overdue SLA deadlines appear here."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="SLA risks table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">{t("tracking.no")}</th>
                  <th scope="col" className="px-4 py-3">{t("status")}</th>
                  <th scope="col" className="px-4 py-3">{t("priority")}</th>
                  <th scope="col" className="px-4 py-3">{t("sla")} Risk</th>
                  <th scope="col" className="px-4 py-3">Due At</th>
                  <th scope="col" className="px-4 py-3">{t("category")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {atRisk.map((g) => {
                  const isPastDue = g.sla_due_at
                    ? new Date(g.sla_due_at).getTime() < nowMs
                    : false;
                  const riskLabel =
                    isPastDue || (g.breach_risk ?? 0) > 0.7 ? "BREACHED" : "AT_RISK";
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
                        <SlaRiskBadge risk={riskLabel} />
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground">
                        {g.sla_due_at ? new Date(g.sla_due_at).toLocaleString() : "Not set"}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        {(g.category_id && categoryMap.get(g.category_id)) ||
                          g.category_id ||
                          "Uncategorized"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
