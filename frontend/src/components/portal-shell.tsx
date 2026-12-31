"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { LogOut, Menu, ShieldCheck, Wifi, WifiOff, X } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { listQueuedGrievances } from "@/lib/offline-queue";
import { type Lang, useLang } from "@/lib/i18n";
import { Button } from "@/components/ui/button";

export interface NavItem {
  href: string;
  labelKey: string;
}

export function PortalShell({
  portalLabel,
  navItems,
  children,
}: {
  portalLabel: string;
  navItems: NavItem[];
  children: ReactNode;
}) {
  const pathname = usePathname();
  const { profile, role, logout } = useAuth();
  const { lang, setLang, t } = useLang();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isOnline, setIsOnline] = useState(true);
  const [queuedCount, setQueuedCount] = useState(0);

  useEffect(() => {
    const updateOnline = () => setIsOnline(navigator.onLine);
    const refreshQueue = async () => {
      const items = await listQueuedGrievances();
      setQueuedCount(items.length);
    };

    updateOnline();
    refreshQueue();

    window.addEventListener("online", updateOnline);
    window.addEventListener("offline", updateOnline);
    window.addEventListener("hf:offline-queue-changed", refreshQueue);
    return () => {
      window.removeEventListener("online", updateOnline);
      window.removeEventListener("offline", updateOnline);
      window.removeEventListener("hf:offline-queue-changed", refreshQueue);
    };
  }, []);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileMenuOpen]);

  const isNavActive = (href: string) => {
    if (href === pathname) return true;
    if (href.endsWith("/dashboard")) return pathname === href;
    if (href === "/citizen/grievances") {
      return (
        pathname === "/citizen/grievances" ||
        (pathname.startsWith("/citizen/grievances/") &&
          pathname !== "/citizen/grievances/new")
      );
    }
    return pathname.startsWith(`${href}/`);
  };

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-border bg-card">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-expanded={mobileMenuOpen}
              aria-controls="portal-nav"
              aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
              className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-border bg-card text-foreground hover:bg-muted lg:hidden"
            >
              {mobileMenuOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Menu className="h-5 w-5" aria-hidden="true" />
              )}
            </button>
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-primary-foreground">
                <ShieldCheck className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-base font-bold tracking-tight text-foreground">
                    {t("app.name")}
                  </span>
                  <span className="rounded border border-border bg-accent px-2 py-0.5 text-xs font-semibold text-accent-foreground">
                    {portalLabel}
                  </span>
                </div>
                <p className="hidden text-xs text-muted-foreground sm:block">
                  Civic Grievance Redressal Portal
                </p>
              </div>
            </Link>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <div
              className={`hidden items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium sm:inline-flex ${
                isOnline
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-amber-300 bg-amber-50 text-amber-900"
              }`}
            >
              {isOnline ? (
                <Wifi className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{isOnline ? "Online" : "Offline"}</span>
              {queuedCount > 0 && <span>({queuedCount} queued)</span>}
            </div>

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

            <div className="hidden text-right md:block">
              <p className="text-xs font-semibold text-foreground">
                {profile?.display_name || profile?.email || "User"}
              </p>
              <p className="text-[11px] uppercase tracking-wide text-muted-foreground">
                {role}
              </p>
            </div>

            <Button onClick={() => logout()} variant="outline" size="sm">
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{t("sign.out")}</span>
            </Button>
          </div>
        </div>
      </header>

      {(!isOnline || queuedCount > 0) && (
        <div
          role="status"
          aria-live="polite"
          className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs font-medium text-amber-950"
        >
          {!isOnline
            ? "Offline. New submissions are queued locally until connection returns."
            : `${queuedCount} queued grievance submission(s) awaiting sync.`}
        </div>
      )}

      <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 px-4 py-6 sm:px-6 lg:flex-row">
        <aside className="lg:w-60 lg:shrink-0">
          <nav
            id="portal-nav"
            aria-label="Primary"
            className={`${
              mobileMenuOpen ? "block" : "hidden"
            } rounded-lg border border-border bg-card p-3 lg:sticky lg:top-20 lg:block`}
          >
            <ul className="space-y-1">
              {navItems.map((item) => {
                const active = isNavActive(item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={`flex min-h-10 items-center rounded-md px-3 py-2 text-sm font-medium ${
                        active
                          ? "bg-primary text-primary-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground"
                      }`}
                    >
                      {t(item.labelKey)}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </aside>

        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1">
          {children}
        </main>
      </div>

      <footer className="border-t border-border bg-card">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-5 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>
            HackFusion Civic Grievance Redressal Portal. Human officers retain final decision authority.
          </p>
          <nav aria-label="Legal" className="flex flex-wrap items-center gap-4">
            <Link href="/" className="hover:text-foreground hover:underline">
              Home
            </Link>
            <Link href="/privacy" className="hover:text-foreground hover:underline">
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
