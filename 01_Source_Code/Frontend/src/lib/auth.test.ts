import { describe, it, expect, beforeEach } from "vitest";
import {
  ROLE_KEY,
  clearToken,
  getRole,
  getRoleDashboardPath,
  getToken,
  hasRole,
  isAuthenticated,
  setToken,
} from "@/lib/auth";

describe("auth helpers", () => {
  beforeEach(() => {
    clearToken();
  });

  it("stores and clears session tokens and roles", () => {
    expect(isAuthenticated()).toBe(false);
    setToken("jwt-citizen-token", "citizen");
    expect(isAuthenticated()).toBe(true);
    expect(getToken()).toBe("jwt-citizen-token");
    expect(getRole()).toBe("citizen");
    expect(hasRole(["citizen"])).toBe(true);
    expect(hasRole(["admin"])).toBe(false);

    setToken("jwt-admin-token", "admin");
    expect(getToken()).toBe("jwt-admin-token");
    expect(getRole()).toBe("admin");

    clearToken();
    expect(getToken()).toBeNull();
    expect(getRole()).toBeNull();
    expect(isAuthenticated()).toBe(false);
  });

  it("rejects unknown or tampered role values", () => {
    localStorage.setItem(ROLE_KEY, "superadmin");
    expect(getRole()).toBeNull();
    expect(hasRole(["admin", "officer", "citizen"])).toBe(false);
  });

  it("maps roles to their dashboard paths", () => {
    expect(getRoleDashboardPath("citizen")).toBe("/citizen/dashboard");
    expect(getRoleDashboardPath("officer")).toBe("/officer/dashboard");
    expect(getRoleDashboardPath("admin")).toBe("/admin/dashboard");
  });
});
