import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";

export const metadata: Metadata = {
  title: "Terms and Conditions",
  description:
    "Terms governing use of the HackFusion civic grievance redressal portal, role access, and human decision accountability.",
};

export default function TermsPage() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
            <span className="text-base font-bold tracking-tight text-foreground">
              HackFusion
            </span>
          </Link>
          <Link
            href="/auth/login"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            Sign in
          </Link>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6">
        <article className="space-y-8 rounded-lg border border-border bg-card p-6 sm:p-8">
          <header className="border-b border-border pb-4">
            <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              Terms and Conditions
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Last updated: December 31, 2026
            </p>
          </header>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">1. Acceptance of terms</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              By accessing or using the HackFusion civic grievance redressal portal, you agree to
              follow these terms and any applicable departmental rules published by the operating
              authority.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">2. Responsible submissions</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Citizens agree to submit factual grievance descriptions and accurate location details
              to the best of their knowledge. Do not upload malicious files, attempt to manipulate
              automated prompts or routing rules, or submit unlawful content.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">3. Automated assistance and human authority</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Automated extraction, transcription, categorization, and risk indicators are advisory
              aids. Citizens can review and edit extracted fields before final confirmation.
              Automated systems do not reject grievances or issue final dispute or review decisions.
              Authorized human officers remain accountable for workflow outcomes.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">4. Accounts and role permissions</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Public sign-in accounts receive citizen access. Officer, senior reviewer, and
              administrator access is assigned server-side by the operating organization. Users must
              not attempt to access records outside their authorized role, ownership, department, or
              sensitivity scope.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">5. Service-level targets and demo mode</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Displayed deadlines and escalation schedules reflect the active policy version
              configured for the deployment. In evaluation environments, demo mode may be enabled
              with labeled test accounts and mock transcription or verification providers.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">6. Updates and availability</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              The operating organization may update these terms, policy rules, or portal features
              as needed for legal compliance, security, or service maintenance. Temporary outages
              may occur; when offline, citizens can queue submissions locally for retry on
              reconnect.
            </p>
          </section>
        </article>
      </main>

      <footer className="border-t border-border bg-card">
        <div className="mx-auto flex max-w-4xl flex-col gap-3 px-4 py-5 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <Link href="/" className="hover:text-foreground hover:underline">
            Back to Home
          </Link>
          <nav aria-label="Legal" className="flex flex-wrap items-center gap-4">
            <Link href="/privacy" className="hover:text-foreground hover:underline">
              Privacy Policy
            </Link>
            <Link href="/terms" className="font-medium text-foreground">
              Terms and Conditions
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
