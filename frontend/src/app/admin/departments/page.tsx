"use client";

import { useAuth } from "@/components/auth-provider";
import { useDepartments } from "@/hooks";
import { useLang } from "@/lib/i18n";
import { EmptyState, ErrorBanner, PageLoadingSkeleton } from "@/components/shared";

export default function DepartmentsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const departmentsQuery = useDepartments(token);

  if (departmentsQuery.isLoading) {
    return <PageLoadingSkeleton rows={4} />;
  }

  if (departmentsQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("departments")}</h1>
        <ErrorBanner
          message={departmentsQuery.error.message}
          onRetry={() => departmentsQuery.refetch()}
        />
      </div>
    );
  }

  const departments = departmentsQuery.data?.data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("departments")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Active departments from <code className="rounded bg-muted px-1">/api/v1/departments</code>.
        </p>
      </div>

      {departments.length === 0 ? (
        <EmptyState title={t("no.data")} description="No active departments returned." />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-labelledby="departments-caption" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <caption id="departments-caption" className="sr-only">
                Active departments
              </caption>
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Code</th>
                  <th scope="col" className="px-4 py-3">Name</th>
                  <th scope="col" className="px-4 py-3">Jurisdiction</th>
                  <th scope="col" className="px-4 py-3">Active</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {departments.map((d) => (
                  <tr key={d.id} className="hover:bg-muted/40">
                    <td className="px-4 py-3 font-mono font-semibold text-primary">
                      {d.code}
                    </td>
                    <td className="px-4 py-3 font-medium text-foreground">{d.name}</td>
                    <td className="px-4 py-3 text-muted-foreground">
                      {d.jurisdiction || "Not set"}
                    </td>
                    <td className="px-4 py-3">{d.is_active ? "Yes" : "No"}</td>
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
