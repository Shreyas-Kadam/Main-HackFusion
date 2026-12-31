"use client";

import { useMemo } from "react";
import { useAuth } from "@/components/auth-provider";
import { useInfiniteAuditLogs } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
} from "@/components/shared";
import { Button } from "@/components/ui/button";

export default function AuditLogsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const auditQuery = useInfiniteAuditLogs(token, 20);

  const logs = useMemo(() => {
    return auditQuery.data?.pages.flatMap((p) => p.data.items || []) || [];
  }, [auditQuery.data]);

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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("audit.logs")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Append-only system and automated execution audit trail.
        </p>
      </div>

      {logs.length === 0 ? (
        <EmptyState
          title="No audit records found"
          description="Audit rows recorded by backend actions will display here."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Audit logs table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Time</th>
                  <th scope="col" className="px-4 py-3">Actor</th>
                  <th scope="col" className="px-4 py-3">Action</th>
                  <th scope="col" className="px-4 py-3">Entity</th>
                  <th scope="col" className="px-4 py-3">Reason</th>
                  <th scope="col" className="px-4 py-3 text-right">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-muted/40">
                    <td className="px-4 py-3 text-xs text-muted-foreground">
                      {log.created_at
                        ? new Date(log.created_at).toLocaleString()
                        : "Not set"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-xs font-semibold text-foreground">
                        {log.actor_type || "SYSTEM"}
                      </div>
                      {log.actor_id && (
                        <div className="font-mono text-[11px] text-muted-foreground">
                          {log.actor_id}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 font-medium">{log.action || "Not set"}</td>
                    <td className="px-4 py-3">
                      <div>{log.entity_type || "Not set"}</div>
                      {log.entity_id && (
                        <div className="font-mono text-[11px] text-muted-foreground">
                          {log.entity_id}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-muted-foreground">
                      {log.reason || "None"}
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-semibold uppercase">
                      {log.outcome || (log.success === false ? "denied" : "ok")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {auditQuery.hasNextPage && (
        <div className="flex justify-center">
          <Button
            variant="outline"
            onClick={() => auditQuery.fetchNextPage()}
            disabled={auditQuery.isFetchingNextPage}
          >
            {auditQuery.isFetchingNextPage ? t("loading") : t("load.more")}
          </Button>
        </div>
      )}
    </div>
  );
}
