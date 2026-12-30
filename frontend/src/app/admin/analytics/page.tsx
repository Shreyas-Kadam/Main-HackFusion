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

export default function AnalyticsPage() {
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchWithToken("/api/v1/analytics/summary", data.session.access_token);
          if (mounted && res.success) setStats(res.data);
        } catch (e) {
          console.error("Failed to load analytics", e);
        }
      }
      setLoading(false);
    })();
    return () => { mounted = false; };
  }, []);

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Analytics</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded border shadow-sm">
          <h3 className="font-semibold mb-3">Overview</h3>
          <div className="space-y-3">
            <div className="flex justify-between">
              <span className="text-gray-600">Total Grievances</span>
              <span className="font-bold">{stats?.total_grievances || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-600">Open</span>
              <span className="font-bold text-blue-600">{stats?.open_grievances || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-600">Resolved</span>
              <span className="font-bold text-green-600">{stats?.resolved_grievances || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-600">SLA Breached</span>
              <span className="font-bold text-red-600">{stats?.breached_sla || 0}</span>
            </div>
          </div>
        </div>
        <div className="bg-white p-6 rounded border shadow-sm">
          <h3 className="font-semibold mb-3">Chart Placeholder</h3>
          <div className="h-40 bg-gray-100 rounded flex items-center justify-center">
            <span className="text-gray-400">Grievance volume chart</span>
          </div>
        </div>
        <div className="bg-white p-6 rounded border shadow-sm">
          <h3 className="font-semibold mb-3">Department Workload</h3>
          <div className="h-40 bg-gray-100 rounded flex items-center justify-center">
            <span className="text-gray-400">Department workload chart</span>
          </div>
        </div>
      </div>
    </div>
  );
}
