"use client";

import { useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useActivatePolicy, usePolicyVersions, useValidatePolicy } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";
import type { PolicyValidationError } from "@/types";

async function readCsvFiles(fileList: FileList): Promise<{
  files: Record<string, string>;
  hash: string;
}> {
  const files: Record<string, string> = {};
  for (const file of Array.from(fileList)) {
    files[file.name] = await file.text();
  }
  const combined = Object.keys(files)
    .sort()
    .map((k) => `${k}:${files[k]}`)
    .join("\n");

  let hash = `hash-${combined.length}`;
  if (typeof crypto !== "undefined" && crypto.subtle) {
    const encoded = new TextEncoder().encode(combined);
    const digest = await crypto.subtle.digest("SHA-256", encoded);
    hash = Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }
  return { files, hash };
}

export default function PolicyPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const versionsQuery = usePolicyVersions(token);
  const validateMutation = useValidatePolicy(token);
  const activateMutation = useActivatePolicy(token);

  const [selectedFiles, setSelectedFiles] = useState<FileList | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [validationState, setValidationState] = useState<{
    valid: boolean;
    errors: PolicyValidationError[];
    contentHash?: string;
  } | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  if (versionsQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (versionsQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("policy")}</h1>
        <ErrorBanner
          message={versionsQuery.error.message}
          onRetry={() => versionsQuery.refetch()}
        />
      </div>
    );
  }

  const versions = versionsQuery.data?.data?.items || [];

  const handleValidate = async () => {
    if (!selectedFiles || selectedFiles.length === 0) return;
    try {
      const { files } = await readCsvFiles(selectedFiles);
      const res = await validateMutation.mutateAsync(files);
      setValidationState({
        valid: Boolean(res.data?.valid),
        errors: res.data?.errors || [],
        contentHash: res.data?.content_hash,
      });
      if (res.data?.valid) {
        toaster.success("Policy validation passed");
      } else {
        toaster.error("Policy validation failed. See errors below.");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  const handleActivate = async () => {
    setConfirmOpen(false);
    if (!selectedFiles || selectedFiles.length === 0) return;
    try {
      const { files, hash } = await readCsvFiles(selectedFiles);
      const res = await activateMutation.mutateAsync({
        files,
        content_hash: validationState?.contentHash || hash,
      });
      if (res.data?.activated) {
        toaster.success(`Policy activated (${res.data.version || "updated"})`);
        setValidationState(null);
        setSelectedFiles(null);
        if (fileInputRef.current) fileInputRef.current.value = "";
      } else {
        setValidationState({
          valid: false,
          errors: res.data?.errors || [],
        });
        toaster.error(res.data?.reason || "Activation failed");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("policy")} Management
        </h1>
        <p className="text-sm text-muted-foreground">
          Validate and atomically activate policy CSV bundles (departments.csv, fields.csv, rules.csv).
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Upload and Validate Policy CSV Files</CardTitle>
          <CardDescription>
            Select one or more policy CSV files. Validation runs before activation is permitted.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <Label htmlFor="policy-csv-input">Policy CSV Files</Label>
            <input
              ref={fileInputRef}
              id="policy-csv-input"
              type="file"
              accept=".csv,text/csv"
              multiple
              onChange={(e) => {
                setSelectedFiles(e.target.files);
                setValidationState(null);
              }}
              className="block w-full text-sm text-muted-foreground file:mr-4 file:rounded-md file:border file:border-border file:bg-muted file:px-4 file:py-2 file:text-xs file:font-semibold file:text-foreground hover:file:bg-secondary"
            />
            {selectedFiles && selectedFiles.length > 0 && (
              <p className="mt-2 text-xs text-muted-foreground">
                Selected:{" "}
                {Array.from(selectedFiles)
                  .map((f) => f.name)
                  .join(", ")}
              </p>
            )}
          </div>

          {validationState && (
            <div
              className={`rounded-lg border p-3 text-xs ${
                validationState.valid
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                  : "border-red-200 bg-red-50 text-red-900"
              }`}
            >
              <p className="font-semibold">
                {validationState.valid
                  ? "Validation succeeded. Ready to activate."
                  : "Validation rejected:"}
              </p>
              {validationState.contentHash && (
                <p className="mt-1 font-mono text-[11px]">
                  Content hash: {validationState.contentHash}
                </p>
              )}
              {validationState.errors.length > 0 && (
                <ul className="mt-1.5 list-disc space-y-1 pl-4">
                  {validationState.errors.map((err, i) => (
                    <li key={i}>
                      <span className="font-mono">{err.file}</span> (line {err.line}):{" "}
                      {err.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <Button
              variant="outline"
              onClick={handleValidate}
              disabled={!selectedFiles?.length || validateMutation.isPending}
            >
              {validateMutation.isPending ? t("loading") : "Validate"}
            </Button>
            <Button
              onClick={() => setConfirmOpen(true)}
              disabled={
                !selectedFiles?.length ||
                !validationState?.valid ||
                activateMutation.isPending
              }
            >
              {activateMutation.isPending ? t("loading") : "Activate"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {versions.length === 0 ? (
        <EmptyState
          title="No policy versions recorded"
          description="Activated policy snapshots from /api/v1/policy/versions will appear here."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Policy version history" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Version</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Content Hash</th>
                  <th scope="col" className="px-4 py-3">Activated At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {versions.map((v) => (
                  <tr key={v.version_id || v.version_label} className="hover:bg-muted/40">
                    <td className="px-4 py-3 font-mono font-semibold">{v.version_label}</td>
                    <td className="px-4 py-3 text-xs font-semibold uppercase">{v.status}</td>
                    <td className="px-4 py-3 font-mono text-xs text-muted-foreground">
                      {v.content_hash}
                    </td>
                    <td className="px-4 py-3 text-muted-foreground">
                      {v.activated_at
                        ? new Date(v.activated_at).toLocaleString()
                        : "Not activated"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="Activate Policy Bundle?"
        description="Activating a policy snapshot re-evaluates open grievances against the new rules while preserving completed cases."
        confirmLabel="Activate"
        loading={activateMutation.isPending}
        onConfirm={handleActivate}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
