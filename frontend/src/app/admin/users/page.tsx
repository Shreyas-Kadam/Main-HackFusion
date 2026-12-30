"use client";

import { useAuth } from "@/components/auth-provider";
import { useAdminUsers } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  StubNotice,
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

  const data = usersQuery.data?.data;
  const users = data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("users")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Server-controlled user directory (admin-scoped).
        </p>
      </div>

      {data?.message && (
        <StubNotice
          title="Users Endpoint (Backend Stub)"
          message={`${data.message} — /api/v1/admin/users currently returns an empty stub list.`}
        />
      )}

      {users.length === 0 ? (
        <EmptyState
          title="No user records returned"
          description="User listing will populate once /api/v1/admin/users queries the profiles table."
        />
      ) : (
        <div className="card overflow-hidden">
          <div tabIndex={0} role="region" aria-label="Users table" className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs font-semibold uppercase text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3">ID</th>
                  <th scope="col" className="px-4 py-3">{t("email")}</th>
                  <th scope="col" className="px-4 py-3">{t("role")}</th>
                  <th scope="col" className="px-4 py-3">Verified</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="px-4 py-3 font-mono text-xs">{u.id}</td>
                    <td className="px-4 py-3">{u.email}</td>
                    <td className="px-4 py-3 uppercase text-xs font-semibold">{u.role}</td>
                    <td className="px-4 py-3">{u.email_verified_at ? "Yes" : "No"}</td>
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
