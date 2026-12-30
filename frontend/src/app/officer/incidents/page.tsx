"use client";

import { useAuth } from "@/components/auth-provider";
import { useIncidents } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  StubNotice,
} from "@/components/shared";

export default function IncidentsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const incidentsQuery = useIncidents(token);

  if (incidentsQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (incidentsQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("incidents")}</h1>
        <ErrorBanner
          message={incidentsQuery.error.message}
          onRetry={() => incidentsQuery.refetch()}
        />
      </div>
    );
  }

  const page = incidentsQuery.data?.data;
  const incidents = page?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("incidents")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Duplicate grievance clusters grouped under incident records.
        </p>
      </div>

      {page?.message && (
        <StubNotice
          title="Incidents Endpoint (Backend Stub)"
          message={`${page.message} — incident listing/linking persistence is not yet implemented on /api/v1/incidents.`}
        />
      )}

      {incidents.length === 0 ? (
        <EmptyState
          title="No incidents returned"
          description="Linked duplicate grievance groups will display here once persisted by the backend."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Incidents table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Incident ID</th>
                  <th scope="col" className="px-4 py-3">Grievances</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {incidents.map((inc) => (
                  <tr key={inc.id}>
                    <td className="px-4 py-3 font-mono">{inc.id}</td>
                    <td className="px-4 py-3">{inc.grievance_count ?? 0}</td>
                    <td className="px-4 py-3">{inc.status || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
