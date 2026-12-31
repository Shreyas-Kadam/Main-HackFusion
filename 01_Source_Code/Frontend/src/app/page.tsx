"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Clock, FileText, Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { getRoleDashboardPath } from "@/lib/auth";
import { type Lang, useLang } from "@/lib/i18n";
import { buttonVariants } from "@/components/ui/button";

const WORKFLOW_STEPS = [
  { name: "Intake", detail: "Text or audio grievance entry in English, Hindi, or Marathi." },
  { name: "Validate", detail: "Citizen reviews and confirms extracted details before submission." },
  { name: "Retrieve", detail: "Matches related complaints and applicable department policy rules." },
  { name: "Analyze", detail: "Flags sensitive cases, priority, and SLA targets for officer review." },
  { name: "Act", detail: "Authorized officers assign departments, issue work orders, and review evidence." },
  { name: "Track", detail: "Status timeline, escalations, and notifications remain visible to the citizen." },
];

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
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-foreground">
                {t("app.name")}
              </span>
              <p className="text-xs text-muted-foreground">
                Civic Grievance Redressal Portal
              </p>
            </div>
          </Link>

          <div className="flex items-center gap-3">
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
                  className={`rounded px-2.5 py-1 text-xs font-semibold uppercase ${
                    lang === code
                      ? "bg-card text-primary"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {code}
                </button>
              ))}
            </div>
            <Link href="/auth/login" className={buttonVariants({ size: "sm" })}>
              {t("sign.in")}
            </Link>
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-10 sm:px-6">
        <section className="max-w-3xl space-y-4">
          <h1 className="text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
            Civic Grievance Redressal Portal
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            Submit civic complaints, review extracted details before filing, and track departmental
            progress with recorded status timelines and service-level deadlines.
          </p>
          <p className="text-sm text-muted-foreground">
            Automated tools assist with intake extraction, classification, and prioritization. They do
            not reject complaints or make final review decisions. Human officers remain responsible
            for outcomes.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link href="/auth/login" className={buttonVariants()}>
              {t("sign.in")}
            </Link>
            <Link
              href="/privacy"
              className="text-sm font-medium text-primary underline-offset-4 hover:underline"
            >
              Read Privacy Policy
            </Link>
          </div>
        </section>

        <section aria-labelledby="portals-heading" className="mt-12">
          <h2 id="portals-heading" className="text-lg font-semibold text-foreground">
            Role-based portals
          </h2>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-border bg-card p-5">
              <FileText className="h-5 w-5 text-primary" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-foreground">Citizen Portal</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">
                File grievances in English, Hindi, or Marathi, confirm submitted fields, view offline
                queued items, and track timelines and notifications.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-card p-5">
              <Clock className="h-5 w-5 text-primary" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-foreground">Officer Workspace</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">
                Manage department-scoped queues, update statuses, issue work orders, review evidence,
                handle SLA risks, and resolve escalations.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-card p-5">
              <Lock className="h-5 w-5 text-primary" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-foreground">Admin Panel</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">
                Inspect users, departments, categories, audit logs, system health, and versioned
                policy validation and activation.
              </p>
            </div>
          </div>
        </section>

        <section aria-labelledby="workflow-heading" className="mt-12">
          <h2 id="workflow-heading" className="text-lg font-semibold text-foreground">
            Grievance workflow
          </h2>
          <ol className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {WORKFLOW_STEPS.map((step, index) => (
              <li
                key={step.name}
                className="rounded-lg border border-border bg-card p-4"
              >
                <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                  Step {index + 1}: {step.name}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">{step.detail}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="border-t border-border bg-card">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>
            HackFusion Civic Grievance Redressal Portal. Evaluation environments may run in demo mode
            with labeled test accounts.
          </p>
          <nav aria-label="Legal" className="flex flex-wrap items-center gap-4">
            <Link href="/privacy" className="hover:text-foreground hover:underline">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-foreground hover:underline">
              Terms and Conditions
            </Link>
            <Link href="/auth/login" className="hover:text-foreground hover:underline">
              Sign in
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
