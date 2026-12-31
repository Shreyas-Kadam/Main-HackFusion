"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/components/auth-provider";
import { useAdminDashboard } from "@/hooks";
import { useLang } from "@/lib/i18n";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/shared";

export default function AnalyticsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const dashboardQuery = useAdminDashboard(token);

  if (dashboardQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (dashboardQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("analytics")}</h1>
        <ErrorBanner
          message={dashboardQuery.error.message}
          onRetry={() => dashboardQuery.refetch()}
        />
      </div>
    );
  }

  const summary = dashboardQuery.data?.data || {
    total_grievances: 0,
    open_grievances: 0,
    resolved_grievances: 0,
    sensitive_grievances: 0,
    breached_sla: 0,
    total_users: 0,
  };

  const chartData = [
    { name: "Total", value: summary.total_grievances },
    { name: "Open", value: summary.open_grievances },
    { name: "Resolved", value: summary.resolved_grievances },
    { name: "Sensitive", value: summary.sensitive_grievances },
    { name: "Breached SLA", value: summary.breached_sla },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("analytics")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Live counts aggregated on the backend via{" "}
          <code className="rounded bg-muted px-1">/api/v1/admin/dashboard</code>.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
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
            {t("sensitive")} Cases
          </p>
          <p className="mt-2 text-3xl font-bold text-amber-800">
            {summary.sensitive_grievances}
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
            Total {t("users")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">
            {summary.total_users}
          </p>
        </div>
      </div>

      <div className="card p-6">
        <h2 className="mb-4 text-base font-semibold text-foreground">
          Grievance Volume Breakdown
        </h2>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
              <XAxis dataKey="name" stroke="#475569" fontSize={12} />
              <YAxis allowDecimals={false} stroke="#475569" fontSize={12} />
              <Tooltip />
              <Bar dataKey="value" fill="#1e3a8a" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
