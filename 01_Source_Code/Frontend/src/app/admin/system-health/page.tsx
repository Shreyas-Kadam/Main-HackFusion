"use client";

import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import {
  useAdminSystemHealth,
  useBackendHealth,
  useDemoClock,
  useSetDemoClock,
} from "@/hooks";
import { useLang } from "@/lib/i18n";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";

export default function SystemHealthPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const adminHealthQuery = useAdminSystemHealth(token);
  const publicHealthQuery = useBackendHealth();
  const clockQuery = useDemoClock(token);
  const setClockMutation = useSetDemoClock(token);
  const [fixedNowInput, setFixedNowInput] = useState("");

  if (adminHealthQuery.isLoading && publicHealthQuery.isLoading) {
    return <PageLoadingSkeleton rows={2} />;
  }

  const adminHealth = adminHealthQuery.data?.data;
  const publicHealth = publicHealthQuery.data?.data;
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
          {t("system.health")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Live status from <code className="rounded bg-muted px-1">/health</code>,{" "}
          <code className="rounded bg-muted px-1">/api/v1/admin/system-health</code>, and demo clock controls.
        </p>
      </div>

      {publicHealthQuery.isError && (
        <ErrorBanner
          message={`Public /health check failed: ${publicHealthQuery.error.message}`}
          onRetry={() => publicHealthQuery.refetch()}
        />
      )}

      {adminHealthQuery.isError && (
        <ErrorBanner
          message={`Admin health check failed: ${adminHealthQuery.error.message}`}
          onRetry={() => adminHealthQuery.refetch()}
        />
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card space-y-1 p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            API (/health)
          </p>
          <p className="text-lg font-bold uppercase text-foreground">
            {publicHealth?.status || (publicHealthQuery.isError ? "Unreachable" : "Unknown")}
          </p>
          <p className="text-xs text-muted-foreground">
            Service: {publicHealth?.service || "Not reported"}
          </p>
        </div>

        <div className="card space-y-1 p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Database
          </p>
          <p className="text-lg font-bold capitalize text-foreground">
            {adminHealth?.database || "Unknown"}
          </p>
          <p className="text-xs text-muted-foreground">
            Admin check: {adminHealth?.status || "Unknown"}
          </p>
        </div>

        <div className="card space-y-1 p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            LLM Mode
          </p>
          <p className="font-mono text-lg font-bold text-foreground">
            {adminHealth?.llm_mode || "Unknown"}
          </p>
          <p className="text-xs text-muted-foreground">
            Configured provider mode
          </p>
        </div>

        <div className="card space-y-1 p-5">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Demo Mode
          </p>
          <p className="text-lg font-bold text-foreground">
            {adminHealth?.demo_mode === undefined
              ? "Unknown"
              : adminHealth.demo_mode
              ? "Enabled"
              : "Disabled"}
          </p>
          <p className="text-xs text-muted-foreground">
            Evaluation auth flag
          </p>
        </div>
      </div>

      <section className="card space-y-3 p-6" aria-labelledby="sys-clock-heading">
        <h2 id="sys-clock-heading" className="text-base font-semibold text-foreground">
          {t("demo.clock")}
        </h2>
        <p className="text-sm text-muted-foreground">
          Effective application time:{" "}
          <span className="font-mono font-medium text-foreground">
            {demoClock?.now || "Unavailable"}
          </span>
        </p>
        <form onSubmit={handleSetClock} className="flex flex-wrap items-end gap-3">
          <div className="min-w-[240px] flex-1">
            <Label htmlFor="sys-demo-clock-input">
              Fixed ISO Timestamp (leave empty to reset to live UTC)
            </Label>
            <Input
              id="sys-demo-clock-input"
              value={fixedNowInput}
              onChange={(e) => setFixedNowInput(e.target.value)}
              placeholder="2026-12-30T18:00:00+00:00"
            />
          </div>
          <Button type="submit" disabled={setClockMutation.isPending}>
            {fixedNowInput.trim() ? "Set Clock" : "Reset Clock"}
          </Button>
        </form>
      </section>
    </div>
  );
}
