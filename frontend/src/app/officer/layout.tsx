"use client";

import { RoleGuard } from "@/components/auth-provider";
import { PortalShell, type NavItem } from "@/components/portal-shell";
import { useLang } from "@/lib/i18n";

const OFFICER_NAV: NavItem[] = [
  { href: "/officer/dashboard", labelKey: "dashboard" },
  { href: "/officer/queue", labelKey: "queue" },
  { href: "/officer/reviews", labelKey: "reviews" },
  { href: "/officer/incidents", labelKey: "incidents" },
  { href: "/officer/sla-risks", labelKey: "sla.risks" },
];

export default function OfficerLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { t } = useLang();

  return (
    <RoleGuard allowedRoles={["officer", "admin"]}>
      <PortalShell portalLabel={t("officer")} navItems={OFFICER_NAV}>
        {children}
      </PortalShell>
    </RoleGuard>
  );
}
