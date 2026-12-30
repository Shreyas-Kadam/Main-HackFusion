"use client";

import { RoleGuard } from "@/components/auth-provider";
import { PortalShell, type NavItem } from "@/components/portal-shell";
import { useLang } from "@/lib/i18n";

const CITIZEN_NAV: NavItem[] = [
  { href: "/citizen/dashboard", labelKey: "dashboard" },
  { href: "/citizen/grievances/new", labelKey: "new.grievance" },
  { href: "/citizen/grievances", labelKey: "my.grievances" },
  { href: "/citizen/notifications", labelKey: "notifications" },
  { href: "/citizen/profile", labelKey: "profile" },
];

export default function CitizenLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { t } = useLang();

  return (
    <RoleGuard allowedRoles={["citizen"]}>
      <PortalShell portalLabel={t("citizen")} navItems={CITIZEN_NAV}>
        {children}
      </PortalShell>
    </RoleGuard>
  );
}
