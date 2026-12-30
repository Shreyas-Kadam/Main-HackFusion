"use client";
import Link from "next/link";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { getGrievanceDetail, getGrievanceTimeline } from "@/lib/api-client";
import { StatusBadge, PriorityBadge, SlaRiskBadge } from "@/components/shared";

export default function GrievanceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const [grievance, setGrievance] = useState<any>(null);
  const [timeline, setTimeline] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { id } = await params;
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const [detailRes, timelineRes] = await Promise.all([
            getGrievanceDetail(data.session.access_token, id),
            getGrievanceTimeline(data.session.access_token, id),
          ]);
          if (mounted) {
            if (detailRes.success) setGrievance(detailRes.data);
            if (timelineRes.success) setTimeline(timelineRes.data.timeline || []);
          }
        } catch (e) {
          console.error("Failed to load grievance detail", e);
        }
      }
      setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;
  if (!grievance) return <div className="p-4">Grievance not found.</div>;

  return (
    <div className="p-4">
      <nav className="mb-6">
        <Link href="/citizen/grievances" className="text-blue-600 hover:underline">← Back to My Grievances</Link>
      </nav>
      <h1 className="text-2xl font-bold mb-4">Grievance Details</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
        <div className="bg-gray-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider">Tracking Number</h3>
          <p className="font-mono font-bold">{grievance.tracking_no}</p>
        </div>
        <div className="bg-gray-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider">Status</h3>
          <StatusBadge status={grievance.status} />
        </div>
        <div className="bg-gray-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider">Priority</h3>
          <PriorityBadge priority={grievance.priority || "MEDIUM"} />
        </div>
      </div>
      <div className="mb-6">
        <h3 className="font-semibold mb-2">Complaint</h3>
        <p className="text-gray-700 whitespace-pre-line">{grievance.original_text}</p>
      </div>
      {grievance.ai_summary && (
        <div className="mb-6 bg-blue-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-blue-800 uppercase tracking-wider">AI Summary</h3>
          <p className="text-blue-700">{grievance.ai_summary}</p>
        </div>
      )}
      <div className="mb-6">
        <h3 className="font-semibold mb-2">Status Timeline</h3>
        <div className="space-y-3">
          {timeline.length === 0 ? (
            <p className="text-gray-500">No timeline entries yet.</p>
          ) : (
            timeline.map((event, idx) => (
              <div key={idx} className="flex gap-3">
                <div className="w-2 h-2 rounded-full bg-blue-500 mt-1"></div>
                <div>
                  <p className="text-sm font-medium">{event.to_status}</p>
                  <p className="text-xs text-gray-500">
                    {event.actor_type} • {event.note || ""}
                  </p>
                  <p className="text-xs text-gray-400">{event.created_at ? new Date(event.created_at).toLocaleString() : ""}</p>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
