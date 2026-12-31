"use client";

import Link from "next/link";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import {
  useAdminDashboard,
  useAdminSystemHealth,
  useCategories,
  useDemoClock,
  useDepartments,
  useSetDemoClock,
} from "@/hooks";
import { useLang } from "@/lib/i18n";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";

export default function AdminDashboard() {
  const { token } = useAuth();
  const { t } = useLang();

  const adminDashQuery = useAdminDashboard(token);
  const categoriesQuery = useCategories(token);
  const departmentsQuery = useDepartments(token);
  const healthQuery = useAdminSystemHealth(token);
  const clockQuery = useDemoClock(token);
  const setClockMutation = useSetDemoClock(token);

  const [fixedNowInput, setFixedNowInput] = useState("");

  if (adminDashQuery.isLoading) {
    return <PageLoadingSkeleton />;
  }

  if (adminDashQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("dashboard")}</h1>
        <ErrorBanner
          message={adminDashQuery.error.message}
          onRetry={() => adminDashQuery.refetch()}
        />
      </div>
    );
  }

  const stats = adminDashQuery.data?.data || {
    total_grievances: 0,
    open_grievances: 0,
    resolved_grievances: 0,
    sensitive_grievances: 0,
    breached_sla: 0,
    total_users: 0,
  };
  const categories = categoriesQuery.data?.data?.items || [];
  const departments = departmentsQuery.data?.data?.items || [];
  const health = healthQuery.data?.data;
  const demoClock = clockQuery.data?.data;

  const handleSetClock = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = fixedNowInput.trim();
    if (raw && Number.isNaN(Date.parse(raw))) {
      toaster.error("Enter a valid ISO-8601 timestamp, e.g. 2026-12-30T18:00:00+00:00");
      return;
    }
    try {
      await setClockMutation.mutateAsync({
        offset_seconds: 0,
        fixed_now: raw || null,
      });
      toaster.success(
        raw ? "Demo clock updated" : "Demo clock reset to live UTC"
      );
      if (!raw) setFixedNowInput("");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          Admin Control Panel
        </h1>
        <p className="text-sm text-muted-foreground">
          System-wide metrics from <code className="rounded bg-muted px-1">/api/v1/admin/dashboard</code> and master catalogs.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("total.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">
            {stats.total_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("open.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-primary">
            {stats.open_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("resolved.grievances")}
          </p>
          <p className="mt-2 text-3xl font-bold text-emerald-700">
            {stats.resolved_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("sensitive")} Cases
          </p>
          <p className="mt-2 text-3xl font-bold text-amber-800">
            {stats.sensitive_grievances}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            {t("breached.sla")}
          </p>
          <p className="mt-2 text-3xl font-bold text-red-700">
            {stats.breached_sla}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Total {t("users")}
          </p>
          <p className="mt-2 text-3xl font-bold text-foreground">
            {stats.total_users}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="card space-y-3 p-5" aria-labelledby="admin-clock-heading">
          <h2 id="admin-clock-heading" className="text-base font-semibold text-foreground">
            {t("demo.clock")}
          </h2>
          <p className="text-xs text-muted-foreground">
            Effective clock:{" "}
            <span className="font-mono text-foreground">
              {demoClock?.now || "Unavailable"}
            </span>
          </p>
          <form onSubmit={handleSetClock} className="flex flex-wrap items-end gap-2">
            <div className="min-w-[200px] flex-1">
              <Label htmlFor="demo-clock-input">ISO Timestamp (leave empty to reset)</Label>
              <Input
                id="demo-clock-input"
                value={fixedNowInput}
                onChange={(e) => setFixedNowInput(e.target.value)}
                placeholder="2026-12-30T18:00:00+00:00"
              />
            </div>
            <Button type="submit" size="sm" disabled={setClockMutation.isPending}>
              {fixedNowInput.trim() ? "Set Clock" : "Reset Clock"}
            </Button>
          </form>
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="admin-health-heading">
          <div className="flex items-center justify-between">
            <h2 id="admin-health-heading" className="text-base font-semibold text-foreground">
              {t("system.health")}
            </h2>
            <Link
              href="/admin/system-health"
              className="text-xs font-semibold text-primary hover:underline"
            >
              Details
            </Link>
          </div>
          {healthQuery.isError ? (
            <ErrorBanner message={healthQuery.error.message} />
          ) : (
            <div className="space-y-1.5 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Status</span>
                <span className="font-semibold uppercase text-foreground">
                  {health?.status || "Unknown"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Database</span>
                <span className="font-medium text-foreground">
                  {health?.database || "Unknown"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">LLM Mode</span>
                <span className="font-mono text-xs text-foreground">
                  {health?.llm_mode || "Unknown"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Demo Mode</span>
                <span className="font-medium text-foreground">
                  {health?.demo_mode ? "Enabled" : "Disabled"}
                </span>
              </div>
            </div>
          )}
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="admin-cat-heading">
          <div className="flex items-center justify-between">
            <h2 id="admin-cat-heading" className="text-base font-semibold text-foreground">
              {t("categories")} ({categories.length})
            </h2>
            <Link
              href="/admin/categories"
              className="text-xs font-semibold text-primary hover:underline"
            >
              View all
            </Link>
          </div>
          {categories.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("no.data")}</p>
          ) : (
            <ul className="divide-y divide-border text-sm">
              {categories.slice(0, 5).map((c) => (
                <li key={c.id} className="flex justify-between py-2">
                  <span className="font-medium text-foreground">{c.name}</span>
                  <span className="text-muted-foreground">{c.sla_days}d SLA</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="admin-dept-heading">
          <div className="flex items-center justify-between">
            <h2 id="admin-dept-heading" className="text-base font-semibold text-foreground">
              {t("departments")} ({departments.length})
            </h2>
            <Link
              href="/admin/departments"
              className="text-xs font-semibold text-primary hover:underline"
            >
              View all
            </Link>
          </div>
          {departments.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("no.data")}</p>
          ) : (
            <ul className="divide-y divide-border text-sm">
              {departments.slice(0, 5).map((d) => (
                <li key={d.id} className="flex justify-between py-2">
                  <span className="font-medium text-foreground">{d.name}</span>
                  <span className="font-mono text-xs text-muted-foreground">{d.code}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
