"use client";

import { useAuth } from "@/components/auth-provider";
import { useAdminAuditLogs } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  StubNotice,
} from "@/components/shared";

export default function AuditLogsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const auditQuery = useAdminAuditLogs(token);

  if (auditQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (auditQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("audit.logs")}</h1>
        <ErrorBanner
          message={auditQuery.error.message}
          onRetry={() => auditQuery.refetch()}
        />
      </div>
    );
  }

  const data = auditQuery.data?.data;
  const logs = data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("audit.logs")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Append-only system & AI execution audit trail.
        </p>
      </div>

      {data?.message && (
        <StubNotice
          title="Audit Logs Endpoint (Backend Stub)"
          message={`${data.message} — /api/v1/admin/audit-logs currently returns an empty stub list.`}
        />
      )}

      {logs.length === 0 ? (
        <EmptyState
          title="No audit records returned"
          description="Audit rows will display here once /api/v1/admin/audit-logs queries the audit_logs table."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Audit logs table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Actor</th>
                  <th scope="col" className="px-4 py-3">Action</th>
                  <th scope="col" className="px-4 py-3">Entity</th>
                  <th scope="col" className="px-4 py-3">Entity ID</th>
                  <th scope="col" className="px-4 py-3">Reason</th>
                  <th scope="col" className="px-4 py-3 text-right">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="px-4 py-3">{log.actor_type || "SYSTEM"}</td>
                    <td className="px-4 py-3">{log.action || "—"}</td>
                    <td className="px-4 py-3">{log.entity_type || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs">{log.entity_id || "—"}</td>
                    <td className="px-4 py-3 text-muted-foreground">{log.reason || "—"}</td>
                    <td className="px-4 py-3 text-right">
                      {log.success !== false ? "Success" : "Denied"}
                    </td>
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
