"use client";

import { useState, useEffect } from "react";
import { supabase } from "@/lib/supabase";
import {
  createIntakeSession,
  sendIntakeMessage,
  confirmIntakeSession,
} from "@/lib/api-client";
import Link from "next/link";

type Step = "intake" | "confirm" | "success";

export default function NewGrievancePage() {
  const [step, setStep] = useState<Step>("intake");
  const [text, setText] = useState("");
  const [language, setLanguage] = useState("en");
  const [extracted, setExtracted] = useState<any>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [trackingNo, setTrackingNo] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (data?.session && mounted) {
        setToken(data.session.access_token);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const handleCreateSession = async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await createIntakeSession(token);
      if (res.success) {
        setSessionId(res.data.session_id);
      } else {
        setError("Failed to create intake session");
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSendMessage = async () => {
    if (!sessionId || !token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await sendIntakeMessage(token, sessionId, text, language);
      if (res.success) {
        setExtracted(res.data);
        setStep("confirm");
      } else {
        setError("Failed to process message");
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async () => {
    if (!sessionId || !token) return;
    setLoading(true);
    setError(null);
    try {
      const key = `intake-${Date.now()}`;
      const res = await confirmIntakeSession(token, sessionId, key);
      if (res.success) {
        setTrackingNo(res.data.tracking_no);
        setStep("success");
      } else {
        setError("Failed to confirm submission");
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto p-4">
      {step === "intake" && (
        <div>
          <h1 className="text-2xl font-bold mb-4">New Grievance</h1>
          <p className="text-gray-600 mb-6">
            Describe your complaint in English, Hindi, or Marathi. You can also use voice input.
          </p>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="p-2 border rounded mb-4 w-48"
          >
            <option value="en">English</option>
            <option value="hi">हिंदी (Hindi)</option>
            <option value="mr">मराठी (Marathi)</option>
          </select>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Describe your complaint..."
            className="w-full p-2 border rounded mb-4 h-48"
            rows={6}
          />
          {error && <div className="text-red-500 mb-4">{error}</div>}
          <button
            onClick={handleCreateSession}
            disabled={loading || !sessionId}
            className="py-3 bg-blue-600 text-white rounded w-full disabled:opacity-50"
          >
            {loading ? "Starting..." : "Start Intake"}
          </button>
          {sessionId && !loading && (
            <button
              onClick={handleSendMessage}
              disabled={loading || !text.trim()}
              className="py-3 bg-green-600 text-white rounded w-full mt-2 disabled:opacity-50"
            >
              {loading ? "Processing..." : "Extract Complaint Details"}
            </button>
          )}
        </div>
      )}
      {step === "confirm" && extracted && (
        <div>
          <h1 className="text-2xl font-bold mb-4">Confirm Your Grievance</h1>
          <p className="text-gray-600 mb-6">Review the extracted details before submitting.</p>
          <div className="bg-gray-50 p-4 rounded mb-6">
            <h3 className="font-semibold mb-2">Extracted Details</h3>
            <p><strong>Category:</strong> {extracted.category_id || "Not detected"}</p>
            <p><strong>Summary:</strong> {extracted.summary || text.substring(0, 100)}</p>
            <p><strong>Sensitivity:</strong> {extracted.sensitive ? "Yes" : "No"}</p>
            <p><strong>Sentiment:</strong> {extracted.sentiment || "Neutral"}</p>
            {extracted.location && (
              <p>
                <strong>Location:</strong> {extracted.location.taluka || ""}, {extracted.location.locality || ""}
              </p>
            )}
            {extracted.missing_fields && extracted.missing_fields.length > 0 && (
              <div className="mt-2 p-2 bg-yellow-50 rounded border border-yellow-200">
                <p className="text-sm text-yellow-800 font-medium">Missing information:</p>
                <ul className="text-sm text-yellow-700 ml-4">
                  {extracted.missing_fields.map((f: string, i: number) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {error && <div className="text-red-500 mb-4">{error}</div>}
          <button
            onClick={handleConfirm}
            disabled={loading}
            className="py-3 bg-green-600 text-white rounded w-full disabled:opacity-50"
          >
            {loading ? "Submitting..." : "Confirm & Submit Grievance"}
          </button>
          <button
            onClick={() => setStep("intake")}
            className="py-3 bg-gray-200 text-gray-700 rounded w-full mt-2"
          >
            Edit
          </button>
        </div>
      )}
      {step === "success" && trackingNo && (
        <div className="text-center py-10">
          <div className="bg-green-100 p-6 rounded-lg inline-block">
            <span className="text-green-600 text-4xl">✓</span>
          </div>
          <h1 className="text-2xl font-bold mt-4">Grievance Submitted</h1>
          <p className="text-gray-600 mt-2">Your tracking number is:</p>
          <div className="bg-gray-100 p-3 rounded mt-2 font-mono font-bold text-lg">
            {trackingNo}
          </div>
          <p className="text-sm text-gray-500 mt-4">
            Save this tracking number to check your grievance status.
          </p>
          <Link
            href="/citizen/grievances"
            className="text-blue-600 underline mt-4 inline-block"
          >
            View My Grievances
          </Link>
        </div>
      )}
    </div>
  );
}
