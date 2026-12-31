import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description:
    "How HackFusion handles grievance records, account details, sensitive case protections, and local browser storage.",
};

export default function PrivacyPolicyPage() {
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
              Privacy Policy
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Last updated: December 31, 2026
            </p>
          </header>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">1. Purpose of this portal</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              HackFusion is a civic grievance redressal portal used to submit complaints, route them
              to responsible departments, and record status updates through resolution. This policy
              explains what information is processed when you use the portal.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">2. Information we collect</h2>
            <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-muted-foreground">
              <li>
                Account details provided during sign-in, such as your display name, email address,
                verified phone number, and assigned role.
              </li>
              <li>
                Grievance submissions, including written descriptions, optional audio recordings
                uploaded for transcription, category selections, taluka or locality details, and
                submitted evidence references.
              </li>
              <li>
                Operational records, including status history, department assignments, work orders,
                escalation events, notifications, and audit logs.
              </li>
            </ul>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">3. How information is used</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Submitted information is used to validate complaints, assign them to authorized
              departments, track service-level timelines, prevent duplicate side effects through
              idempotency keys, and maintain an auditable record of actions taken. Automated tools
              may suggest categories, summaries, or priorities. Final decisions remain the
              responsibility of authorized human officers.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">4. Sensitive grievances</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Complaints classified as sensitive are restricted to authorized senior reviewers and
              permitted administrators. Sensitivity is designed as a one-way safeguard so ordinary
              updates cannot downgrade protection. Where identity hiding applies, complainant
              details are masked from unauthorized viewers.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">5. Access control and storage</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Access is enforced by role, ownership, department scope, and sensitivity permissions.
              Citizens can view only their own grievances and notifications. On your device, the
              portal uses browser storage for language preference, session handling, and an
              IndexedDB offline submission queue when you lose connectivity.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-foreground">6. Retention and inquiries</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Grievance and audit records are retained according to the operating organization and
              applicable public-record rules. In evaluation or demo environments, administrators may
              use seeded non-personal records. For privacy inquiries or correction requests, contact
              the portal administrator for your deployment.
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
            <Link href="/privacy" className="font-medium text-foreground">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-foreground hover:underline">
              Terms and Conditions
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
