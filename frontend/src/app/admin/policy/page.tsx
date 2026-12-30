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

export default function PolicyPage() {
  const [versions, setVersions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState("");
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session) {
        setToken(data.session.access_token);
        try {
          const res = await fetchWithToken("/api/v1/policy/versions", data.session.access_token);
          if (mounted && res.success) setVersions(res.data.items || []);
        } catch (e) {
          console.error("Failed to load policy versions", e);
        }
      }
      setLoading(false);
    })();
    return () => { mounted = false; };
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setUploading(true);
    try {
      const res = await fetchWithToken(
        "/api/v1/policy/activate",
        token,
        {
          method: "POST",
          body: JSON.stringify({ files: {}, content_hash: "upload-" + Date.now() }),
        },
      );
      if (res.success) {
        alert("Policy activated successfully: " + JSON.stringify(res.data));
        setFileContent("");
      } else {
        alert("Policy activation failed: " + JSON.stringify(res.data.errors || res.data));
      }
    } catch (err: any) {
      alert("Error: " + err.message);
    } finally {
      setUploading(false);
    }
  };

  if (loading) return <div className="p-4">Loading...</div>;
  if (!token) return <div className="p-4">Please sign in.</div>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Policy Management</h1>
      <div className="bg-white p-6 rounded border shadow-sm mb-6">
        <h3 className="font-semibold mb-4">Upload Policy Update</h3>
        <form onSubmit={handleUpload} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Policy CSV Content
            </label>
            <textarea
              value={fileContent}
              onChange={(e) => setFileContent(e.target.value)}
              placeholder="Paste CSV content for departments, fields, and rules..."
              className="w-full p-3 border rounded font-mono text-sm h-48"
            />
          </div>
          <button
            type="submit"
            disabled={uploading || !fileContent.trim()}
            className={`w-full py-3 rounded font-medium ${
              uploading || !fileContent.trim()
                ? "bg-gray-400 text-gray-600 cursor-not-allowed"
                : "bg-blue-600 text-white hover:bg-blue-700"
            }`}
          >
            {uploading ? "Activating..." : "Validate & Activate"}
          </button>
        </form>
      </div>
      <div className="bg-white p-6 rounded border shadow-sm">
        <h3 className="font-semibold mb-4">Policy Version History</h3>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse">
            <thead>
              <tr className="border-b text-left text-sm font-semibold text-gray-600">
                <th className="pb-3">Version</th>
                <th className="pb-3">Status</th>
                <th className="pb-3">Activated At</th>
                <th className="pb-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {versions.length === 0 ? (
                <tr>
                  <td colSpan={4} className="p-4 text-center text-gray-500">
                    No policy versions found.
                  </td>
                </tr>
              ) : (
                versions.map((v: any) => (
                  <tr key={v.version_label} className="border-b hover:bg-gray-50">
                    <td className="p-3 font-mono">{v.version_label}</td>
                    <td className="p-3">
                      <span className={`px-2 py-1 rounded text-xs font-medium ${
                        v.status === "active"
                          ? "bg-green-100 text-green-800"
                          : "bg-gray-100 text-gray-800"
                      }`}>
                        {v.status}
                      </span>
                    </td>
                    <td className="p-3">{v.activated_at || "N/A"}</td>
                    <td className="p-3 text-right">
                      <button className="text-blue-600 underline text-sm">View</button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
