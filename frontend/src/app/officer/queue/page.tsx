"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { StatusBadge, PriorityBadge, SlaRiskBadge } from "@/components/shared";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchGrievances(token: string) {
  const res = await fetch(`${API_URL}/api/v1/grievances`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to load grievances");
  return res.json();
}

export default function QueuePage() {
  const [grievances, setGrievances] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchGrievances(data.session.access_token);
          if (mounted && res.success) {
            setGrievances(res.data.items || []);
          }
        } catch (e) {
          console.error("Failed to load queue", e);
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

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Officer Queue</h1>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            <tr className="border-b text-left text-sm font-semibold text-gray-600">
              <th className="pb-3">Tracking No.</th>
              <th className="pb-3">Status</th>
              <th className="pb-3">Priority</th>
              <th className="pb-3">SLA Risk</th>
              <th className="pb-3">Sensitive</th>
              <th className="pb-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {grievances.length === 0 ? (
              <tr>
                <td colSpan={6} className="p-4 text-center text-gray-500">
                  No grievances in queue.
                </td>
              </tr>
            ) : (
              grievances.map((g: any) => (
                <tr key={g.id} className="border-b hover:bg-gray-50">
                  <td className="p-3 font-mono">{g.tracking_no}</td>
                  <td className="p-3"><StatusBadge status={g.status} /></td>
                  <td className="p-3"><PriorityBadge priority={g.priority || "MEDIUM"} /></td>
                  <td className="p-3"><SlaRiskBadge risk={g.breach_risk ? (g.breach_risk > 0.7 ? "BREACHED" : "AT_RISK") : "LOW"} /></td>
                  <td className="p-3">{g.sensitive ? "Yes" : "No"}</td>
                  <td className="p-3 text-right">
                    <a
                      href={`/officer/grievances/${g.id}`}
                      className="text-blue-600 underline text-sm"
                    >
                      View
                    </a>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
