"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, ArrowRight, FileText, Clock, Lock } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { getRoleDashboardPath } from "@/lib/auth";
import { type Lang, useLang } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function HomePage() {
  const { isAuthenticated, role, loading } = useAuth();
  const router = useRouter();
  const { lang, setLang, t } = useLang();

  useEffect(() => {
    if (!loading && isAuthenticated && role) {
      router.replace(getRoleDashboardPath(role));
    }
  }, [loading, isAuthenticated, role, router]);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight">{t("app.name")}</span>
              <p className="text-xs text-muted-foreground">{t("app.tagline")}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center rounded-md border border-border bg-muted p-0.5" role="group" aria-label="Language">
              {(["en", "hi", "mr"] as Lang[]).map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLang(code)}
                  aria-pressed={lang === code}
                  className={`rounded px-2.5 py-1 text-xs font-semibold uppercase ${
                    lang === code
                      ? "bg-card text-primary shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {code}
                </button>
              ))}
            </div>
            <Link href="/auth/login">
              <Button size="sm">{t("sign.in")}</Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid gap-8 lg:grid-cols-2 lg:items-center">
          <div className="space-y-5">
            <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-900">
              {t("demo.notice")}
            </span>
            <h1 className="text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
              Transparent, Policy-Verified Civic Grievance Redressal
            </h1>
            <p className="text-base text-muted-foreground">
              Submit complaints in English, Hindi, or Marathi with structured AI-assisted extraction,
              deterministic Category Master routing, real-time tracking, and accountable SLA escalation.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link href="/auth/login">
                <Button size="lg">
                  {t("sign.in")}
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Card>
              <CardHeader>
                <FileText className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Multilingual Intake</CardTitle>
                <CardDescription>
                  Guided intake in English, Hindi, and Marathi with citizen confirmation before submission.
                </CardDescription>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader>
                <Lock className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Policy & Safety Gate</CardTitle>
                <CardDescription>
                  Sensitive complaints are never auto-closed and route directly to authorised human review.
                </CardDescription>
              </CardHeader>
            </Card>
            <Card className="sm:col-span-2">
              <CardHeader>
                <Clock className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Live SLA & Escalation Tracking</CardTitle>
                <CardDescription>
                  Real-time Socket.IO status updates, offline submission queue, and full status timelines.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-muted-foreground">
                  Three role-scoped portals: Citizen Portal, Officer Workspace, and Admin Control Panel.
                </p>
              </CardContent>
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
}
