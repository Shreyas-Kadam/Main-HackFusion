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

export default function CategoriesPage() {
  const [categories, setCategories] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchWithToken("/api/v1/categories", data.session.access_token);
          if (mounted && res.success) setCategories(res.data.items || []);
        } catch (e) {
          console.error("Failed to load categories", e);
        }
      }
      setLoading(false);
    })();
    return () => { mounted = false; };
  }, []);

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;

  const defaultCategories = [
    { id: "C001", name: "Pothole / Road Damage", department: "Road Inspection Cell", sla: "5 days" },
    { id: "C002", name: "Water Leak / Pipe Burst", department: "Water Supply", sla: "3 days" },
    { id: "C003", name: "Streetlight Fault", department: "Electricity Board", sla: "4 days" },
    { id: "C004", name: "Garbage Not Collected", department: "Garbage Collection", sla: "2 days" },
    { id: "C005", name: "Drainage Blockage", department: "Water Supply", sla: "2 days" },
    { id: "C006", name: "Public Health Hazard", department: "Health & Sanitation", sla: "1 day" },
  ];

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Category Master</h1>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            <tr className="border-b text-left text-sm font-semibold text-gray-600">
              <th className="pb-3">ID</th>
              <th className="pb-3">Category</th>
              <th className="pb-3">Department</th>
              <th className="pb-3">SLA</th>
              <th className="pb-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {categories.length > 0 ? (
              categories.map((c: any) => (
                <tr key={c.id} className="border-b hover:bg-gray-50">
                  <td className="p-3 font-mono">{c.id}</td>
                  <td className="p-3">{c.name}</td>
                  <td className="p-3">{c.department_id || "N/A"}</td>
                  <td className="p-3">{c.sla_days || "N/A"} days</td>
                  <td className="p-3 text-right">
                    <button className="text-blue-600 underline text-sm">Edit</button>
                  </td>
                </tr>
              ))
            ) : (
              defaultCategories.map((c) => (
                <tr key={c.id} className="border-b hover:bg-gray-50">
                  <td className="p-3 font-mono">{c.id}</td>
                  <td className="p-3">{c.name}</td>
                  <td className="p-3">{c.department}</td>
                  <td className="p-3">{c.sla}</td>
                  <td className="p-3 text-right">
                    <button className="text-blue-600 underline text-sm">Edit</button>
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
