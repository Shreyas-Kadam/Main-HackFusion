"use client";
import Link from "next/link";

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

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [profile, setProfile] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        try {
          const res = await fetch(`${API_URL}/api/v1/me`, {
            headers: { Authorization: `Bearer ${data.session.access_token}` },
          });
          if (mounted && res.ok) {
            const data2 = await res.json();
            if (data2.success) setProfile(data2.data.profile);
          }
        } catch (e) {
          console.error("Failed to load profile", e);
        }
      }
      setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  if (loading) return <div className="p-4">Loading...</div>;
  if (!profile) return <div className="p-4">Please sign in.</div>;
  if (profile.role !== "admin") return (
    <div className="p-4 text-center">
      <h1 className="text-xl font-bold text-red-600">Access Denied</h1>
      <p className="text-gray-600">Admin role required.</p>
    </div>
  );

  return (
    <div className="p-4">
      <nav className="flex gap-4 mb-6 border-b pb-4">
        <Link href="/admin/dashboard" className="text-blue-600 hover:underline font-medium">
          Dashboard
        </Link>
        <Link href="/admin/users" className="text-blue-600 hover:underline font-medium">
          Users
        </Link>
        <Link href="/admin/departments" className="text-blue-600 hover:underline font-medium">
          Departments
        </Link>
        <Link href="/admin/categories" className="text-blue-600 hover:underline font-medium">
          Categories
        </Link>
        <Link href="/admin/analytics" className="text-blue-600 hover:underline font-medium">
          Analytics
        </Link>
        <Link href="/admin/audit-logs" className="text-blue-600 hover:underline font-medium">
          Audit Logs
        </Link>
        <Link href="/admin/policy" className="text-blue-600 hover:underline font-medium">
          Policy
        </Link>
        <Link href="/admin/system-health" className="text-blue-600 hover:underline font-medium">
          System Health
        </Link>
        <span className="ml-auto text-sm text-gray-600">
          {profile.display_name} ({profile.role})
        </span>
      </nav>
      {children}
    </div>
  );
}
