"use client";

import { useMemo } from "react";
import { Bell, Check } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useInfiniteNotifications, useMarkNotificationRead } from "@/hooks";
import { useRealtime } from "@/hooks/realtime";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { toaster } from "@/components/ui/sonner";

export default function NotificationsPage() {
  const { token, profile } = useAuth();
  const { t } = useLang();
  const notificationsQuery = useInfiniteNotifications(token, 20);
  const markReadMutation = useMarkNotificationRead(token);

  useRealtime(
    profile?.id ? [`citizen:${profile.id}`] : [],
    [["notifications", token]]
  );

  const notifications = useMemo(() => {
    return notificationsQuery.data?.pages.flatMap((p) => p.data.items || []) || [];
  }, [notificationsQuery.data]);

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

  const handleMarkRead = async (id: string) => {
    try {
      await markReadMutation.mutateAsync(id);
      toaster.success("Notification marked as read");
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

      {notifications.length === 0 ? (
        <EmptyState
          title="No notifications"
          description="Status changes and reminders will appear here when issued."
        />
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => {
            const notifId = n.notification_id || n.id;
            return (
              <div
                key={notifId}
                className={`card flex flex-wrap items-start justify-between gap-4 p-4 ${
                  n.read_at ? "opacity-80" : "border-primary/40"
                }`}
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
                {n.read_at ? (
                  <span className="text-xs font-medium text-muted-foreground">
                    Read
                  </span>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => handleMarkRead(notifId)}
                    disabled={markReadMutation.isPending}
                  >
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    Mark read
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}

      {notificationsQuery.hasNextPage && (
        <div className="flex justify-center">
          <Button
            variant="outline"
            onClick={() => notificationsQuery.fetchNextPage()}
            disabled={notificationsQuery.isFetchingNextPage}
          >
            {notificationsQuery.isFetchingNextPage ? t("loading") : t("load.more")}
          </Button>
        </div>
      )}
    </div>
  );
}
