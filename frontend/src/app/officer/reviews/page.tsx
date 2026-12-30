"use client";

import Link from "next/link";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useDecideReview, useReviews } from "@/hooks";
import { useLang } from "@/lib/i18n";
import {
  EmptyState,
  ErrorBanner,
  PageLoadingSkeleton,
  StatusBadge,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";
import type { ReviewDecisionType } from "@/types";

export default function ReviewsPage() {
  const { token } = useAuth();
  const { t } = useLang();
  const reviewsQuery = useReviews(token);
  const decideMutation = useDecideReview(token);
  const [notesById, setNotesById] = useState<Record<string, string>>({});

  if (reviewsQuery.isLoading) {
    return <PageLoadingSkeleton rows={3} />;
  }

  if (reviewsQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("reviews")}</h1>
        <ErrorBanner
          message={reviewsQuery.error.message}
          onRetry={() => reviewsQuery.refetch()}
        />
      </div>
    );
  }

  const reviews = reviewsQuery.data?.data?.items || [];

  const handleDecision = async (reviewId: string, decision: ReviewDecisionType) => {
    try {
      await decideMutation.mutateAsync({
        reviewId,
        decision,
        notes: notesById[reviewId]?.trim() || undefined,
      });
      toaster.success(`Review marked ${decision}`);
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          Human Review Queue
        </h1>
        <p className="text-sm text-muted-foreground">
          Sensitive, policy-gated, and low-confidence cases awaiting authorised review.
        </p>
      </div>

      {reviews.length === 0 ? (
        <EmptyState
          title="No review requests"
          description="Human review items created by the policy gate will appear here."
        />
      ) : (
        <div className="space-y-4">
          {reviews.map((r) => {
            const isPending = r.status === "PENDING";
            return (
              <div key={r.review_id} className="card p-5 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-foreground">
                        {r.review_type}
                      </span>
                      <StatusBadge status={r.status} />
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">{r.reason}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Grievance:{" "}
                      <Link
                        href={`/officer/grievances/${r.grievance_id}`}
                        className="font-mono text-primary hover:underline"
                      >
                        {r.grievance_id}
                      </Link>
                    </p>
                  </div>
                </div>

                {isPending && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border">
                    <Input
                      aria-label={`Decision notes for review ${r.review_id}`}
                      value={notesById[r.review_id] || ""}
                      onChange={(e) =>
                        setNotesById((prev) => ({
                          ...prev,
                          [r.review_id]: e.target.value,
                        }))
                      }
                      placeholder="Decision notes (optional)"
                      className="max-w-xs"
                    />
                    <Button
                      size="sm"
                      disabled={decideMutation.isPending}
                      onClick={() => handleDecision(r.review_id, "APPROVED")}
                    >
                      {t("approve")}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={decideMutation.isPending}
                      onClick={() => handleDecision(r.review_id, "MODIFIED")}
                    >
                      {t("modify")}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={decideMutation.isPending}
                      onClick={() => handleDecision(r.review_id, "INFO_REQUESTED")}
                    >
                      {t("request.info")}
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
