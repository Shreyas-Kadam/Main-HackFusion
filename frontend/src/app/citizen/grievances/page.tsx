"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { getGrievances } from "@/lib/api-client";
import { StatusBadge } from "@/components/shared";

export default function GrievancesListPage() {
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
          const res = await getGrievances(data.session.access_token);
          if (mounted && res.success) {
            setGrievances(res.data.items || []);
          }
        } catch (e) {
          console.error("Failed to load grievances", e);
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
      <h1 className="text-2xl font-bold mb-4">My Grievances</h1>
      <div className="grid gap-4">
        {grievances.length === 0 ? (
          <p className="text-gray-500">No grievances found.</p>
        ) : (
          grievances.map((g: any) => (
            <div key={g.id} className="border p-4 rounded hover:shadow-md cursor-pointer transition-shadow" onClick={() => {}}>
              <div className="flex justify-between items-start">
                <div>
                  <h3 className="font-semibold">{g.tracking_no}</h3>
                  <p className="text-sm text-gray-600">{g.category_id || "Uncategorized"}</p>
                </div>
                <div className="text-right">
                  <StatusBadge status={g.status} />
                  <p className="text-xs text-gray-500 mt-1">{new Date(g.submitted_at).toLocaleDateString()}</p>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
