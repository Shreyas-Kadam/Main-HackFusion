"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useDecideReview, useOfficers, useReviews } from "@/hooks";
import { useLang } from "@/lib/i18n";
import { useRealtime } from "@/hooks/realtime";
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
  const { token, role, profile } = useAuth();
  const { t } = useLang();
  const reviewsQuery = useReviews(token);
  const officersQuery = useOfficers(token);
  const decideMutation = useDecideReview(token);
  const [notesById, setNotesById] = useState<Record<string, string>>({});

  useRealtime(
    profile?.id ? [`staff:${profile.id}`] : [],
    [["reviews", token]]
  );

  const { meOfficer, knownSensitiveFlag, canReviewSensitive } = useMemo(() => {
    if (role === "admin") {
      return { meOfficer: null, knownSensitiveFlag: true, canReviewSensitive: true };
    }
    if (!officersQuery.isSuccess) {
      return { meOfficer: null, knownSensitiveFlag: false, canReviewSensitive: true };
    }
    const officers = officersQuery.data?.data?.items || [];
    const me = officers.find((o) => o.profile_id === profile?.id) || null;
    if (!me) {
      return { meOfficer: null, knownSensitiveFlag: false, canReviewSensitive: true };
    }
    return {
      meOfficer: me,
      knownSensitiveFlag: true,
      canReviewSensitive: Boolean(me.can_review_sensitive),
    };
  }, [role, officersQuery.isSuccess, officersQuery.data, profile?.id]);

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
          Sensitive, policy-gated, and low-confidence cases awaiting authorized human review.
        </p>
      </div>

      {knownSensitiveFlag && !canReviewSensitive && meOfficer && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
          Your account does not have senior sensitive-review permission. Sensitive reviews are filtered and restricted server-side to authorized senior reviewers and administrators.
        </div>
      )}

      {reviews.length === 0 ? (
        <EmptyState
          title="No review requests"
          description="Human review items created by the policy gate will appear here."
        />
      ) : (
        <div className="space-y-4">
          {reviews.map((r) => {
            const isPending = r.status === "PENDING";
            const isSensitiveReview = r.review_type === "SENSITIVE_REVIEW";
            const deniedSensitive = isSensitiveReview && knownSensitiveFlag && !canReviewSensitive;
            return (
              <div key={r.review_id} className="card space-y-3 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-foreground">
                        {r.review_type}
                      </span>
                      <StatusBadge status={r.status} />
                      {isSensitiveReview && (
                        <span className="rounded border border-red-300 bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-900">
                          Senior Only
                        </span>
                      )}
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
                  deniedSensitive ? (
                    <p className="border-t border-border pt-2 text-xs font-medium text-red-800">
                      Senior reviewer permission required to decide this sensitive review.
                    </p>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2">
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
                  )
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
