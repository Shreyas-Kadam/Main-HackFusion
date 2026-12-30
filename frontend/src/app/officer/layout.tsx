"use client";
import Link from "next/link";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { getGrievances } from "@/lib/api-client";
import { StatusBadge, PriorityBadge, SlaRiskBadge } from "@/components/shared";

export default function OfficerLayout({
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
          const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/v1/me`, {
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

  return (
    <div className="p-4">
      <nav className="flex gap-4 mb-6 border-b pb-4">
        <Link href="/officer/dashboard" className="text-blue-600 hover:underline font-medium">
          Dashboard
        </Link>
        <Link href="/officer/queue" className="text-blue-600 hover:underline font-medium">
          Queue
        </Link>
        <Link href="/officer/reviews" className="text-blue-600 hover:underline font-medium">
          Reviews
        </Link>
        <Link href="/officer/incidents" className="text-blue-600 hover:underline font-medium">
          Incidents
        </Link>
        <Link href="/officer/sla-risks" className="text-blue-600 hover:underline font-medium">
          SLA Risks
        </Link>
        <span className="ml-auto text-sm text-gray-600">
          {profile.display_name} ({profile.role})
        </span>
      </nav>
      {children}
    </div>
  );
}
