"use client";
import Link from "next/link";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { getMe, getGrievances } from "@/lib/api-client";
import { StatusBadge } from "@/components/shared";

export default function CitizenLayout({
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
          const res = await getMe(data.session.access_token);
          if (mounted && res.success) {
            setProfile(res.data.profile);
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
        <Link href="/citizen/dashboard" className="text-blue-600 hover:underline font-medium">
          Dashboard
        </Link>
        <Link href="/citizen/grievances/new" className="text-blue-600 hover:underline font-medium">
          New Grievance
        </Link>
        <Link href="/citizen/grievances" className="text-blue-600 hover:underline font-medium">
          My Grievances
        </Link>
        <Link href="/citizen/notifications" className="text-blue-600 hover:underline font-medium">
          Notifications
        </Link>
        <Link href="/citizen/profile" className="text-blue-600 hover:underline font-medium">
          Profile
        </Link>
        <span className="ml-auto text-sm text-gray-600">
          {profile.display_name} ({profile.role})
        </span>
      </nav>
      {children}
    </div>
  );
}
