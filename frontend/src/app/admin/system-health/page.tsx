"use client";

import { useAuth } from "@/components/auth-provider";
import { useAdminSystemHealth, useBackendHealth } from "@/hooks";
import { useLang } from "@/lib/i18n";
import { ErrorBanner, PageLoadingSkeleton, StubNotice } from "@/components/shared";

export default function SystemHealthPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const adminHealthQuery = useAdminSystemHealth(token);
  const publicHealthQuery = useBackendHealth();

  if (adminHealthQuery.isLoading && publicHealthQuery.isLoading) {
    return <PageLoadingSkeleton rows={2} />;
  }

  const adminHealth = adminHealthQuery.data?.data;
  const publicHealth = publicHealthQuery.data?.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("system.health")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Live responses reported directly from <code className="rounded bg-muted px-1">/health</code> and{" "}
          <code className="rounded bg-muted px-1">/api/v1/admin/system-health</code>.
        </p>
      </div>

      {adminHealth?.message && (
        <StubNotice
          title="/api/v1/admin/system-health (Backend Stub)"
          message={`${adminHealth.message} — detailed provider and database telemetry is not yet exposed by this endpoint.`}
        />
      )}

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

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="card p-5 space-y-2">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Backend API (/health)
          </p>
          <p className="text-lg font-bold text-foreground">
            {publicHealth?.status || (publicHealthQuery.isError ? "Unreachable" : "Unknown")}
          </p>
          <p className="text-xs text-muted-foreground">
            Service: {publicHealth?.service || "—"}
          </p>
        </div>

        <div className="card p-5 space-y-2">
          <p className="text-xs font-semibold uppercase text-muted-foreground">
            Admin Health (/api/v1/admin/system-health)
          </p>
          <p className="text-lg font-bold text-foreground">
            {adminHealth?.status || (adminHealthQuery.isError ? "Error" : "Unknown")}
          </p>
          <p className="text-xs text-muted-foreground">
            {adminHealth?.message || "No extra diagnostics returned"}
          </p>
        </div>
      </div>
    </div>
  );
}
