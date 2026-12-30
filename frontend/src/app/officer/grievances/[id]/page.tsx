"use client";
import Link from "next/link";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { StatusBadge, PriorityBadge, SlaRiskBadge } from "@/components/shared";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchWithToken(path: string, token: string) {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`Failed to fetch ${path}`);
  return res.json();
}

export default function OfficerCaseDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const [grievance, setGrievance] = useState<any>(null);
  const [timeline, setTimeline] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const idPromise = params;

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { id } = await idPromise;
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const [detailRes, timelineRes] = await Promise.all([
            fetchWithToken(`/api/v1/grievances/${id}`, data.session.access_token),
            fetchWithToken(`/api/v1/grievances/${id}/timeline`, data.session.access_token),
          ]);
          if (mounted) {
            if (detailRes.success) setGrievance(detailRes.data);
            if (timelineRes.success) setTimeline(timelineRes.data.timeline || []);
          }
        } catch (e) {
          console.error("Failed to load case detail", e);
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
  if (!grievance) return <div className="p-4">Case not found.</div>;

  return (
    <div className="p-4">
      <nav className="mb-6">
        <Link href="/officer/queue" className="text-blue-600 hover:underline">← Back to Queue</Link>
      </nav>
      <h1 className="text-2xl font-bold mb-4">Case Details</h1>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
        <div className="bg-gray-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider">Tracking</h3>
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
        <div className="bg-gray-50 p-4 rounded">
          <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider">SLA Risk</h3>
          <SlaRiskBadge risk={grievance.breach_risk ? (grievance.breach_risk > 0.7 ? "BREACHED" : "AT_RISK") : "LOW"} />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <h3 className="font-semibold mb-3">Complaint Details</h3>
          <div className="bg-gray-50 p-4 rounded mb-6">
            <p className="text-gray-700 whitespace-pre-line">{grievance.original_text}</p>
          </div>
          {grievance.ai_summary && (
            <div className="bg-blue-50 p-4 rounded mb-6">
              <h3 className="font-semibold text-sm text-blue-800 uppercase tracking-wider mb-2">AI Summary</h3>
              <p className="text-blue-700">{grievance.ai_summary}</p>
            </div>
          )}
          <div className="mb-6">
            <h3 className="font-semibold text-sm text-gray-500 uppercase tracking-wider mb-3">AI Analysis</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="bg-white p-3 rounded border">
                <p className="text-sm font-medium">Category:</p>
                <p className="text-gray-700">{grievance.category_id || "Not classified"}</p>
              </div>
              <div className="bg-white p-3 rounded border">
                <p className="text-sm font-medium">Sentiment:</p>
                <p className="text-gray-700">{grievance.sentiment || "Neutral"}</p>
              </div>
              <div className="bg-white p-3 rounded border">
                <p className="text-sm font-medium">Sensitive:</p>
                <p className="text-gray-700">{grievance.sensitive ? "Yes" : "No"}</p>
              </div>
              <div className="bg-white p-3 rounded border">
                <p className="text-sm font-medium">Department:</p>
                <p className="text-gray-700">{grievance.current_department_id || "Not assigned"}</p>
              </div>
            </div>
          </div>
        </div>

        <div className="lg:col-span-1">
          <div className="bg-white p-4 rounded border shadow-sm">
            <h3 className="font-semibold mb-3">Timeline</h3>
            <div className="space-y-3">
              {timeline.length === 0 ? (
                <p className="text-sm text-gray-500">No timeline entries yet.</p>
              ) : (
                timeline.map((event: any, idx: number) => (
                  <div key={idx} className="flex gap-3">
                    <div className="w-2 h-2 rounded-full bg-blue-500 mt-1"></div>
                    <div>
                      <p className="text-sm font-medium">{event.to_status}</p>
                      <p className="text-xs text-gray-500">{event.note || ""}</p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
