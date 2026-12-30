"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchWithToken(path: string, token: string, options?: RequestInit) {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    ...options,
  });
  if (!res.ok) throw new Error(`Failed to fetch ${path}`);
  return res.json();
}

export default function ReviewsPage() {
  const [reviews, setReviews] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const [deciding, setDeciding] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchWithToken("/api/v1/reviews", data.session.access_token);
          if (mounted && res.success) {
            setReviews(res.data.items || []);
          }
        } catch (e) {
          console.error("Failed to load reviews", e);
        }
      }
      setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const handleDecision = async (reviewId: string, decision: string) => {
    setDeciding(reviewId);
    try {
      const res = await fetchWithToken(`/api/v1/reviews/${reviewId}/decision`, token!, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      if (res.success) {
        setReviews(reviews.map((r) => (r.review_id === reviewId ? { ...r, status: decision } : r)));
      }
    } catch (e: any) {
      alert(e.message);
    } finally {
      setDeciding(null);
    }
  };

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Human Review Queue</h1>
      <div className="grid gap-4">
        {reviews.length === 0 ? (
          <p className="text-gray-500">No pending reviews.</p>
        ) : (
          reviews.map((r: any) => (
            <div key={r.review_id} className="border p-4 rounded flex justify-between items-start">
              <div>
                <h3 className="font-semibold">Review for Grievance {r.grievance_id}</h3>
                <p className="text-sm text-gray-600">{r.reason}</p>
                <p className="text-sm text-gray-500">Type: {r.review_type}</p>
              </div>
              <div className="flex gap-2">
                {deciding === r.review_id ? (
                  <span className="text-sm text-gray-500">Deciding...</span>
                ) : (
                  <>
                    <button
                      onClick={() => handleDecision(r.review_id, "APPROVED")}
                      className="px-4 py-2 bg-green-600 text-white rounded text-sm"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => handleDecision(r.review_id, "MODIFIED")}
                      className="px-4 py-2 bg-yellow-600 text-white rounded text-sm"
                    >
                      Modify
                    </button>
                    <button
                      onClick={() => handleDecision(r.review_id, "INFO_REQUESTED")}
                      className="px-4 py-2 bg-blue-600 text-white rounded text-sm"
                    >
                      Request Info
                    </button>
                  </>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
