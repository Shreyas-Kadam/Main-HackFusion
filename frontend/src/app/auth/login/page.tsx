"use client";

import { Suspense, useEffect, useId, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { getRoleDashboardPath } from "@/lib/auth";
import { type Lang, useLang } from "@/lib/i18n";
import { isSupabaseConfigured } from "@/lib/supabase";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";

const DEMO_ENABLED = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

const DEMO_ACCOUNTS = [
  { label: "Citizen", email: "citizen@demo.in", token: "mock-dev-token" },
  { label: "Officer", email: "officer@demo.in", token: "mock-officer-token" },
  { label: "Senior Officer", email: "senior@demo.in", token: "mock-senior-token" },
  { label: "Admin", email: "admin@demo.in", token: "mock-admin-token" },
];

function LoginContent() {
  const {
    isAuthenticated,
    role,
    profile,
    signInWithGoogle,
    signInWithEmail,
    signUpWithEmail,
    signInWithDemoToken,
    logout,
    authError,
    loading: authLoading,
  } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { lang, setLang, t } = useLang();
  const router = useRouter();
  const searchParams = useSearchParams();

  const nameId = useId();
  const emailId = useId();
  const passwordId = useId();

  useEffect(() => {
    const callbackError = searchParams.get("error");
    if (callbackError) {
      setError(callbackError);
    }
  }, [searchParams]);

  const handleGoogleSignIn = async () => {
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await signInWithGoogle();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google sign-in failed");
      setSubmitting(false);
    }
  };

  const handleDemoSignIn = async (demoToken: string) => {
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await signInWithDemoToken(demoToken);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("network.error"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      if (mode === "signin") {
        await signInWithEmail(email.trim(), password);
      } else {
        const res = await signUpWithEmail(
          email.trim(),
          password,
          displayName.trim() || undefined
        );
        if (res.needsEmailConfirmation) {
          setNotice("Check your email to confirm your account before signing in.");
          setMode("signin");
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("network.error"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center bg-background p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-start justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-foreground">
                {t("app.name")}
              </h1>
              <p className="text-xs text-muted-foreground">
                Civic Grievance Redressal Portal
              </p>
            </div>
          </Link>

          <div
            className="flex items-center rounded-md border border-border bg-muted p-0.5"
            role="group"
            aria-label="Language"
          >
            {(["en", "hi", "mr"] as Lang[]).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLang(code)}
                aria-pressed={lang === code}
                className={`rounded px-2 py-1 text-xs font-semibold uppercase ${
                  lang === code
                    ? "bg-card text-primary"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {code}
              </button>
            ))}
          </div>
        </div>

        {!authLoading && isAuthenticated && role ? (
          <Card>
            <CardHeader>
              <CardTitle>Active Session</CardTitle>
              <CardDescription>
                Signed in as{" "}
                <span className="font-semibold text-foreground">
                  {profile?.display_name || profile?.email || role}
                </span>{" "}
                ({role})
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Button
                className="w-full"
                onClick={() => router.push(getRoleDashboardPath(role))}
              >
                Continue to {role} {t("dashboard")}
              </Button>
              <Button
                onClick={() => logout()}
                variant="outline"
                className="w-full"
              >
                {t("sign.out")}
              </Button>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>{mode === "signin" ? t("sign.in") : "Create Account"}</CardTitle>
              <CardDescription>
                Sign in with Google or your email account. Roles are verified strictly on the server.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {!isSupabaseConfigured && (
                <div
                  role="alert"
                  className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950"
                >
                  Supabase Auth environment variables are not configured.
                </div>
              )}

              <Button
                type="button"
                variant="outline"
                className="w-full"
                disabled={submitting || !isSupabaseConfigured}
                onClick={handleGoogleSignIn}
              >
                Continue with Google
              </Button>

              <div className="relative flex items-center py-1">
                <div className="grow border-t border-border" />
                <span className="mx-3 shrink text-xs uppercase text-muted-foreground">
                  or
                </span>
                <div className="grow border-t border-border" />
              </div>

              <form onSubmit={handleEmailSubmit} className="space-y-3">
                {mode === "signup" && (
                  <div>
                    <Label htmlFor={nameId}>Full Name</Label>
                    <Input
                      id={nameId}
                      type="text"
                      autoComplete="name"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder="Your name"
                    />
                  </div>
                )}

                <div>
                  <Label htmlFor={emailId}>{t("email")}</Label>
                  <Input
                    id={emailId}
                    type="email"
                    autoComplete="username"
                    autoCapitalize="none"
                    autoCorrect="off"
                    spellCheck={false}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                  />
                </div>

                <div>
                  <Label htmlFor={passwordId}>Password</Label>
                  <Input
                    id={passwordId}
                    type="password"
                    autoComplete={
                      mode === "signin" ? "current-password" : "new-password"
                    }
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </div>

                {notice && (
                  <div
                    role="status"
                    className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900"
                  >
                    {notice}
                  </div>
                )}

                {(error || authError) && (
                  <div
                    role="alert"
                    className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900"
                  >
                    {error || authError}
                  </div>
                )}

                <Button
                  type="submit"
                  disabled={submitting || !isSupabaseConfigured}
                  className="w-full"
                >
                  {submitting
                    ? t("loading")
                    : mode === "signin"
                    ? t("login")
                    : "Sign up"}
                </Button>
              </form>

              {DEMO_ENABLED && (
                <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
                  <p className="text-xs font-semibold text-amber-950">
                    {t("demo.notice")}
                  </p>
                  <p className="mt-1 text-xs text-amber-900">
                    Use a labeled test account (accepted only when the backend runs with APP_ENV=development and DEMO_MODE=true).
                  </p>
                  <div className="mt-3 grid grid-cols-2 gap-2">
                    {DEMO_ACCOUNTS.map((acct) => (
                      <Button
                        key={acct.token}
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={submitting}
                        onClick={() => handleDemoSignIn(acct.token)}
                        className="flex-col items-start gap-0.5 bg-card py-2 text-left"
                      >
                        <span className="text-xs font-semibold text-foreground">
                          {acct.label}
                        </span>
                        <span className="text-[11px] font-normal text-muted-foreground">
                          {acct.email}
                        </span>
                      </Button>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter className="flex-col gap-3">
              <button
                type="button"
                onClick={() => {
                  setMode(mode === "signin" ? "signup" : "signin");
                  setError(null);
                  setNotice(null);
                }}
                className="text-xs font-medium text-primary hover:underline"
              >
                {mode === "signin"
                  ? "New citizen? Create an account"
                  : "Already have an account? Sign in"}
              </button>
              <Link
                href="/"
                className="text-xs text-muted-foreground underline underline-offset-4 hover:text-foreground"
              >
                {t("back")}
              </Link>
            </CardFooter>
          </Card>
        )}
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background p-4">
          <p className="text-sm text-muted-foreground">Loading...</p>
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
