"use client";

import { useState } from "react";
import { supabase } from "@/lib/supabase";

export default function LoginPage() {
  const [loading, setLoading] = useState(false);

  async function signInWithGoogle() {
    setLoading(true);
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo: `${window.location.origin}/auth/callback`,
      },
    });
    if (error) alert(error.message);
    setLoading(false);
  }

  return (
    <div className="max-w-md mx-auto">
      <h2 className="text-2xl font-bold mb-6">Sign in with Google</h2>
      <button
        onClick={signInWithGoogle}
        disabled={loading}
        className="w-full py-3 bg-blue-600 text-white rounded disabled:opacity-50"
      >
        {loading ? "Signing in..." : "Continue with Google"}
      </button>
    </div>
  );
}
