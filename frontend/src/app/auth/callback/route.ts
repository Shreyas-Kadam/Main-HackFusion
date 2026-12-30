/* OAuth callback route. */

import { createClient } from "@/lib/supabase";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function GET(request: Request) {
  const requestUrl = new URL(request.url);
  const code = requestUrl.searchParams.get("code");

  if (code) {
    const cookieStore = await cookies();
    const supabase = createClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL!,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
    );
    await supabase.auth.exchangeCodeForSession(code);
    const { data: { session } } = await supabase.auth.getSession();
    if (session) {
      cookieStore.set("sb-access-token", session.access_token, {
        path: "/",
        sameSite: "lax",
        secure: false,
      });
    }
  }

  return NextResponse.redirect(`${requestUrl.origin}/citizen/dashboard`);
}
