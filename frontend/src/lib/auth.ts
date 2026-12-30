/* Client auth session helpers (no seeded demo roles). */

import type { UserRole } from "@/types";

export type DevRole = UserRole;

export const TOKEN_KEY = "hf_access_token";
export const ROLE_KEY = "hf_user_role";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string, role: UserRole): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(ROLE_KEY, role);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(ROLE_KEY);
}

export function getRole(): UserRole | null {
  if (typeof window === "undefined") return null;
  const r = localStorage.getItem(ROLE_KEY);
  if (r === "citizen" || r === "officer" || r === "admin") return r;
  return null;
}

export function isAuthenticated(): boolean {
  return !!getToken();
}

export function hasRole(allowed: UserRole[]): boolean {
  const role = getRole();
  return role ? allowed.includes(role) : false;
}

export function getRoleDashboardPath(role: UserRole): string {
  if (role === "admin") return "/admin/dashboard";
  if (role === "officer") return "/officer/dashboard";
  return "/citizen/dashboard";
}
