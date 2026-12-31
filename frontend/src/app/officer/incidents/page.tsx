"use client";

import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useIncidents, useLinkIncident, useUnlinkIncident } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";

export default function IncidentsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const incidentsQuery = useIncidents(token);
  const linkMutation = useLinkIncident(token);
  const unlinkMutation = useUnlinkIncident(token);
  const [grievanceInputs, setGrievanceInputs] = useState<Record<string, string>>({});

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

  const incidents = incidentsQuery.data?.data?.items || [];

  const handleLink = async (incidentId: string) => {
    const gid = (grievanceInputs[incidentId] || "").trim();
    if (!gid) return;
    try {
      await linkMutation.mutateAsync({ incidentId, grievanceId: gid });
      setGrievanceInputs((prev) => ({ ...prev, [incidentId]: "" }));
      toaster.success("Grievance linked to incident");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleUnlink = async (incidentId: string) => {
    const gid = (grievanceInputs[incidentId] || "").trim();
    if (!gid) return;
    try {
      await unlinkMutation.mutateAsync({ incidentId, grievanceId: gid });
      setGrievanceInputs((prev) => ({ ...prev, [incidentId]: "" }));
      toaster.success("Grievance unlinked from incident");
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("incidents")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Duplicate grievance clusters grouped under incident records. Linking never deletes or merges individual grievances.
        </p>
      </div>

      {incidents.length === 0 ? (
        <EmptyState
          title="No incidents found"
          description="Linked duplicate grievance groups appear here when created."
        />
      ) : (
        <div className="space-y-4">
          {incidents.map((inc) => {
            const incId = inc.incident_id || inc.id;
            return (
              <div key={incId} className="card space-y-3 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-foreground">
                      {inc.title || "Incident Group"}
                    </h2>
                    <p className="font-mono text-xs text-muted-foreground">{incId}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {[inc.category_id, inc.locality, inc.taluka].filter(Boolean).join(" | ") ||
                        "No location metadata"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="rounded border border-border bg-muted px-2 py-0.5 font-semibold text-foreground">
                      {inc.grievance_count ?? 0} linked
                    </span>
                    <span className="rounded border border-border bg-card px-2 py-0.5 font-medium text-muted-foreground">
                      {inc.status || "OPEN"}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
                  <div className="min-w-[240px] flex-1">
                    <Label htmlFor={`inc-grievance-${incId}`}>Grievance UUID</Label>
                    <Input
                      id={`inc-grievance-${incId}`}
                      value={grievanceInputs[incId] || ""}
                      onChange={(e) =>
                        setGrievanceInputs((prev) => ({ ...prev, [incId]: e.target.value }))
                      }
                      placeholder="Paste grievance UUID..."
                    />
                  </div>
                  <Button
                    size="sm"
                    disabled={!(grievanceInputs[incId] || "").trim() || linkMutation.isPending}
                    onClick={() => handleLink(incId)}
                  >
                    Link
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!(grievanceInputs[incId] || "").trim() || unlinkMutation.isPending}
                    onClick={() => handleUnlink(incId)}
                  >
                    Unlink
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
