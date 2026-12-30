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

export default function AdminDashboard() {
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
      <h1 className="text-2xl font-bold mb-6">Admin Dashboard</h1>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="bg-blue-50 p-4 rounded">
          <h3 className="text-sm font-medium text-blue-900">Total Grievances</h3>
          <p className="text-2xl font-bold">{stats?.total_grievances || 0}</p>
        </div>
        <div className="bg-green-50 p-4 rounded">
          <h3 className="text-sm font-medium text-green-900">Open</h3>
          <p className="text-2xl font-bold">{stats?.open_grievances || 0}</p>
        </div>
        <div className="bg-yellow-50 p-4 rounded">
          <h3 className="text-sm font-medium text-yellow-900">Resolved</h3>
          <p className="text-2xl font-bold">{stats?.resolved_grievances || 0}</p>
        </div>
        <div className="bg-red-50 p-4 rounded">
          <h3 className="text-sm font-medium text-red-900">SLA Breached</h3>
          <p className="text-2xl font-bold">{stats?.breached_sla || 0}</p>
        </div>
      </div>
      <div className="bg-white p-6 rounded border shadow-sm">
        <h3 className="font-semibold mb-4">System Status</h3>
        <div className="flex items-center gap-4 text-sm">
          <span className="w-2 h-2 rounded-full bg-green-500"></span>
          <span>Backend API: Operational</span>
        </div>
        <div className="flex items-center gap-4 text-sm mt-2">
          <span className="w-2 h-2 rounded-full bg-yellow-500"></span>
          <span>Database: Mock mode (no live connection)</span>
        </div>
      </div>
    </div>
  );
}
