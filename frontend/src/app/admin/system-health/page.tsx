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

export default function SystemHealthPage() {
  const [health, setHealth] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchWithToken("/api/v1/admin/system-health", data.session.access_token);
          if (mounted && res.success) setHealth(res.data);
        } catch (e) {
          console.error("Failed to load system health", e);
        }
      }
      setLoading(false);
    })();
    return () => { mounted = false; };
  }, []);

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;

  const providers = [
    { name: "Groq Chat", status: "mock", label: "Mock Mode" },
    { name: "Gemini Embeddings", status: "mock", label: "Mock Mode" },
    { name: "Groq Whisper STT", status: "mock", label: "Mock Mode" },
    { name: "Langfuse", status: "mock", label: "Mock Mode" },
    { name: "Database", status: "mock", label: "Mock Mode" },
    { name: "Socket.IO", status: "mock", label: "Mock Mode" },
  ];

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">System Health</h1>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {providers.map((p) => (
          <div key={p.name} className="bg-white p-4 rounded border shadow-sm flex items-center justify-between">
            <div>
              <h3 className="font-semibold">{p.name}</h3>
              <p className="text-sm text-gray-500">{p.label}</p>
            </div>
            <span
              className={`px-3 py-1 rounded-full text-xs font-medium ${
                p.status === "mock" ? "bg-yellow-100 text-yellow-800" : "bg-green-100 text-green-800"
              }`}
            >
              {p.status.toUpperCase()}
            </span>
          </div>
        ))}
      </div>
      <div className="bg-white p-6 rounded border shadow-sm mt-6">
        <h3 className="font-semibold mb-4">Configuration</h3>
        <div className="space-y-3 text-sm">
          <div className="flex justify-between">
            <span className="text-gray-600">LLM Mode</span>
            <span className="font-mono">mock</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-600">Demo Clock</span>
            <span className="font-mono">enabled</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-600">Phone OTP</span>
            <span className="font-mono">Supabase test numbers</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-600">Database</span>
            <span className="font-mono">Supabase (mock fallback)</span>
          </div>
        </div>
      </div>
    </div>
  );
}
