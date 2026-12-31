"use client";

import { useAuth } from "@/components/auth-provider";
import { useAdminUsers } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
} from "@/components/shared";

export default function UsersPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const usersQuery = useAdminUsers(token);

  if (usersQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (usersQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("users")}</h1>
        <ErrorBanner
          message={usersQuery.error.message}
          onRetry={() => usersQuery.refetch()}
        />
      </div>
    );
  }

  const users = usersQuery.data?.data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("users")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Server-controlled user directory from <code className="rounded bg-muted px-1">/api/v1/admin/users</code>.
        </p>
      </div>

      {users.length === 0 ? (
        <EmptyState
          title="No user records found"
          description="Registered profiles will appear here."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Users table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">Name</th>
                  <th scope="col" className="px-4 py-3">{t("email")}</th>
                  <th scope="col" className="px-4 py-3">{t("role")}</th>
                  <th scope="col" className="px-4 py-3">Verified</th>
                  <th scope="col" className="px-4 py-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-muted/40">
                    <td className="px-4 py-3 font-medium text-foreground">
                      {u.display_name || "Unnamed"}
                    </td>
                    <td className="px-4 py-3">{u.email}</td>
                    <td className="px-4 py-3 text-xs font-semibold uppercase">{u.role}</td>
                    <td className="px-4 py-3">{u.email_verified_at ? "Yes" : "No"}</td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">
                      {u.created_at ? new Date(u.created_at).toLocaleString() : "Not set"}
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
