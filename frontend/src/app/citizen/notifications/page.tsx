"use client";

import { Bell, Check } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useMarkNotificationRead, useNotifications } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  StubNotice,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { toaster } from "@/components/ui/sonner";

export default function NotificationsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const notificationsQuery = useNotifications(token);
  const markReadMutation = useMarkNotificationRead(token);

  if (notificationsQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (notificationsQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("notifications")}</h1>
        <ErrorBanner
          message={notificationsQuery.error.message}
          onRetry={() => notificationsQuery.refetch()}
        />
      </div>
    );
  }

  const page = notificationsQuery.data?.data;
  const notifications = page?.items || [];
  const stubMessage = page?.message;

  const handleMarkRead = async (id: string) => {
    try {
      const res = await markReadMutation.mutateAsync(id);
      if (res.data?.message?.includes("stub")) {
        toaster.info(res.data.message);
      } else {
        toaster.success("Notification marked as read");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("notifications")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Updates on your submitted grievances and review requests.
        </p>
      </div>

      {stubMessage && (
        <StubNotice
          title="Notifications Endpoint (Backend Stub)"
          message={`${stubMessage} — no database persistence is wired on /api/v1/notifications yet.`}
        />
      )}

      {notifications.length === 0 ? (
        <EmptyState
          title="No notifications"
          description="Status changes and reminders will appear here when issued by the backend."
        />
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => (
            <div
              key={n.id}
              className="card flex flex-wrap items-start justify-between gap-4 p-4"
            >
              <div className="flex items-start gap-3">
                <Bell className="mt-1 h-4 w-4 text-primary" aria-hidden="true" />
                <div>
                  <p className="text-sm font-semibold text-foreground">
                    {n.title || "Notification"}
                  </p>
                  {n.body && (
                    <p className="mt-0.5 text-sm text-muted-foreground">{n.body}</p>
                  )}
                  {n.created_at && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {new Date(n.created_at).toLocaleString()}
                    </p>
                  )}
                </div>
              </div>
              {!n.read_at && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleMarkRead(n.id)}
                  disabled={markReadMutation.isPending}
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  Mark read
                </Button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
