"use client";

import { useEffect } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "@/components/auth-provider";
import { Toaster, toaster } from "@/components/ui/sonner";
import { queryClient } from "@/lib/query-client";
import { flushQueuedGrievances } from "@/lib/offline-queue";
import { getToken } from "@/lib/auth";

function OfflineQueueSync() {
  useEffect(() => {
    const sync = async () => {
      if (typeof navigator !== "undefined" && !navigator.onLine) return;
      const token = getToken();
      if (!token) return;
      try {
        const result = await flushQueuedGrievances(token);
        if (result.sent > 0) {
          toaster.success(
            `Synced ${result.sent} queued submission${result.sent > 1 ? "s" : ""}`
          );
          queryClient.invalidateQueries({ queryKey: ["grievances"] });
          queryClient.invalidateQueries({ queryKey: ["analytics"] });
          queryClient.invalidateQueries({ queryKey: ["drafts"] });
        }
        if (result.failed > 0) {
          toaster.warning(
            `${result.failed} queued submission${result.failed > 1 ? "s" : ""} could not sync and remain saved locally.`
          );
        }
      } catch {
        // leave in queue for next reconnect
      }
    };

    sync();
    window.addEventListener("online", sync);
    return () => window.removeEventListener("online", sync);
  }, []);

  return null;
}

export function ClientShell({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <OfflineQueueSync />
        {children}
        <Toaster position="bottom-right" richColors />
      </AuthProvider>
    </QueryClientProvider>
  );
}
