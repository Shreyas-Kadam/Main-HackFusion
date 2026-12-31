"use client";

import { useMemo } from "react";
import { useAuth } from "@/components/auth-provider";
import { useCategories, useDepartments } from "@/hooks";
import { useLang } from "@/lib/i18n";
import { EmptyState, ErrorBanner, PageLoadingSkeleton, PriorityBadge } from "@/components/shared";

export default function CategoriesPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const categoriesQuery = useCategories(token);
  const departmentsQuery = useDepartments(token);

  const deptMap = useMemo(() => {
    const items = departmentsQuery.data?.data?.items || [];
    return new Map(items.map((d) => [d.id, `${d.code}: ${d.name}`]));
  }, [departmentsQuery.data]);

  if (categoriesQuery.isLoading) {
    return <PageLoadingSkeleton rows={4} />;
  }

  if (categoriesQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("categories")}</h1>
        <ErrorBanner
          message={categoriesQuery.error.message}
          onRetry={() => categoriesQuery.refetch()}
        />
      </div>
    );
  }

  const categories = categoriesQuery.data?.data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          Category Master
        </h1>
        <p className="text-sm text-muted-foreground">
          Authoritative category, department, SLA, and sensitivity policy rules from{" "}
          <code className="rounded bg-muted px-1">/api/v1/categories</code>.
        </p>
      </div>

      {categories.length === 0 ? (
        <EmptyState title={t("no.data")} description="No active categories returned." />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-labelledby="categories-caption" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <caption id="categories-caption" className="sr-only">
                Category Master rules
              </caption>
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">ID</th>
                  <th scope="col" className="px-4 py-3">Name</th>
                  <th scope="col" className="px-4 py-3">{t("department")}</th>
                  <th scope="col" className="px-4 py-3">SLA Days</th>
                  <th scope="col" className="px-4 py-3">{t("priority")}</th>
                  <th scope="col" className="px-4 py-3">{t("sensitive")}</th>
                  <th scope="col" className="px-4 py-3">Auto Resolve</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {categories.map((c) => (
                  <tr key={c.id} className="hover:bg-muted/40">
                    <td className="px-4 py-3 font-mono font-semibold text-primary">
                      {c.id}
                    </td>
                    <td className="px-4 py-3 font-medium text-foreground">{c.name}</td>
                    <td className="px-4 py-3 text-muted-foreground">
                      {(c.department_id && deptMap.get(c.department_id)) ||
                        c.department_id ||
                        "None"}
                    </td>
                    <td className="px-4 py-3">{c.sla_days}</td>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={c.priority_default} />
                    </td>
                    <td className="px-4 py-3">{c.sensitive ? "Yes" : "No"}</td>
                    <td className="px-4 py-3">{c.allow_auto_resolve ? "Yes" : "No"}</td>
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
