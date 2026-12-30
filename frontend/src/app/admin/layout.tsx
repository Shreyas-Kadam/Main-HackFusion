"use client";

import { RoleGuard } from "@/components/auth-provider";
import { PortalShell, type NavItem } from "@/components/portal-shell";
import { useLang } from "@/lib/i18n";

const ADMIN_NAV: NavItem[] = [
  { href: "/admin/dashboard", labelKey: "dashboard" },
  { href: "/admin/users", labelKey: "users" },
  { href: "/admin/departments", labelKey: "departments" },
  { href: "/admin/categories", labelKey: "categories" },
  { href: "/admin/analytics", labelKey: "analytics" },
  { href: "/admin/audit-logs", labelKey: "audit.logs" },
  { href: "/admin/policy", labelKey: "policy" },
  { href: "/admin/system-health", labelKey: "system.health" },
];

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { t } = useLang();

  return (
    <RoleGuard allowedRoles={["admin"]}>
      <PortalShell portalLabel={t("admin")} navItems={ADMIN_NAV}>
        {children}
      </PortalShell>
    </RoleGuard>
  );
}
