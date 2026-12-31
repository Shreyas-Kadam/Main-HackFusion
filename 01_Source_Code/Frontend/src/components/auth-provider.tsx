"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiMe } from "@/lib/api-client";
import {
  clearToken,
  getRole,
  getRoleDashboardPath,
  getToken,
  setToken as storeToken,
} from "@/lib/auth";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";
import { disconnectSocket } from "@/lib/socket";
import type { UserProfile, UserRole } from "@/types";

interface AuthContextType {
  token: string | null;
  role: UserRole | null;
  profile: UserProfile | null;
  needsPhoneVerification: boolean;
  isAuthenticated: boolean;
  loading: boolean;
  authError: string | null;
  signInWithGoogle: () => Promise<void>;
  signInWithEmail: (email: string, password: string) => Promise<void>;
  signUpWithEmail: (email: string, password: string, displayName?: string) => Promise<{
    needsEmailConfirmation: boolean;
  }>;
  signInWithDemoToken: (demoToken: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  hasRole: (allowed: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(null);
  const [role, setRoleState] = useState<UserRole | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [needsPhoneVerification, setNeedsPhoneVerification] = useState(false);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const router = useRouter();

  const resolveSession = useCallback(
    async (candidateToken: string, opts?: { skipUnauthorizedEvent?: boolean }) => {
      const res = await apiMe(candidateToken, opts);
      if (res.success && res.data?.profile) {
        const serverProfile = res.data.profile;
        storeToken(candidateToken, serverProfile.role);
        setTokenState(candidateToken);
        setRoleState(serverProfile.role);
        setProfile(serverProfile);
        setNeedsPhoneVerification(Boolean(res.data.needs_phone_verification));
        setAuthError(null);
        return res.data;
      }
      throw new Error(res.error?.message || "Failed to resolve profile");
    },
    []
  );

  const clearAuthState = useCallback(() => {
    clearToken();
    disconnectSocket();
    setTokenState(null);
    setRoleState(null);
    setProfile(null);
    setNeedsPhoneVerification(false);
  }, []);

  useEffect(() => {
    let active = true;

    const bootstrap = async () => {
      try {
        let candidate: string | null = null;
        if (isSupabaseConfigured) {
          const { data } = await supabase.auth.getSession();
          candidate = data?.session?.access_token ?? null;
        }
        if (!candidate) {
          candidate = getToken();
        }
        if (candidate) {
          try {
            await resolveSession(candidate, { skipUnauthorizedEvent: true });
          } catch (err) {
            if (active) {
              const fallbackRole = getRole();
              if (
                err instanceof Error &&
                err.message.includes("Network failure") &&
                fallbackRole
              ) {
                setTokenState(candidate);
                setRoleState(fallbackRole);
                setAuthError(err.message);
              } else {
                clearAuthState();
                setAuthError(
                  err instanceof Error ? err.message : "Authentication error"
                );
              }
            }
          }
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    bootstrap();

    let subscription: { unsubscribe: () => void } | null = null;
    if (isSupabaseConfigured) {
      const { data } = supabase.auth.onAuthStateChange(async (event, session) => {
        if (!active) return;
        if (event === "SIGNED_OUT") {
          clearAuthState();
          return;
        }
        if (
          (event === "SIGNED_IN" || event === "TOKEN_REFRESHED") &&
          session?.access_token
        ) {
          try {
            await resolveSession(session.access_token, {
              skipUnauthorizedEvent: true,
            });
          } catch (err) {
            setAuthError(
              err instanceof Error ? err.message : "Authentication error"
            );
          }
        }
      });
      subscription = data.subscription;
    }

    const handleUnauthorized = () => {
      clearAuthState();
      setAuthError("Your session has expired. Please sign in again.");
      router.replace("/auth/login");
    };

    window.addEventListener("hf:unauthorized", handleUnauthorized);
    return () => {
      active = false;
      subscription?.unsubscribe();
      window.removeEventListener("hf:unauthorized", handleUnauthorized);
    };
  }, [resolveSession, clearAuthState, router]);

  const signInWithGoogle = useCallback(async () => {
    if (!isSupabaseConfigured) {
      throw new Error("Supabase Auth is not configured in frontend environment.");
    }
    setAuthError(null);
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo: `${window.location.origin}/auth/callback`,
      },
    });
    if (error) {
      setAuthError(error.message);
      throw error;
    }
  }, []);

  const signInWithEmail = useCallback(
    async (email: string, password: string) => {
      if (!isSupabaseConfigured) {
        throw new Error("Supabase Auth is not configured in frontend environment.");
      }
      setLoading(true);
      setAuthError(null);
      try {
        const { data, error } = await supabase.auth.signInWithPassword({
          email,
          password,
        });
        if (error) throw error;
        const accessToken = data.session?.access_token;
        if (!accessToken) {
          throw new Error("No access token returned from Supabase.");
        }
        const me = await resolveSession(accessToken, { skipUnauthorizedEvent: true });
        if (me.profile.role === "citizen" && me.needs_phone_verification) {
          router.push("/onboarding/phone");
        } else {
          router.push(getRoleDashboardPath(me.profile.role));
        }
      } catch (err) {
        clearAuthState();
        const msg = err instanceof Error ? err.message : "Sign-in failed";
        setAuthError(msg);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [resolveSession, clearAuthState, router]
  );

  const signUpWithEmail = useCallback(
    async (email: string, password: string, displayName?: string) => {
      if (!isSupabaseConfigured) {
        throw new Error("Supabase Auth is not configured in frontend environment.");
      }
      setAuthError(null);
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: {
          emailRedirectTo: `${window.location.origin}/auth/callback`,
          data: displayName ? { full_name: displayName } : undefined,
        },
      });
      if (error) {
        setAuthError(error.message);
        throw error;
      }
      if (data.session?.access_token) {
        const me = await resolveSession(data.session.access_token, {
          skipUnauthorizedEvent: true,
        });
        if (me.profile.role === "citizen" && me.needs_phone_verification) {
          router.push("/onboarding/phone");
        } else {
          router.push(getRoleDashboardPath(me.profile.role));
        }
        return { needsEmailConfirmation: false };
      }
      return { needsEmailConfirmation: true };
    },
    [resolveSession, router]
  );

  const signInWithDemoToken = useCallback(
    async (demoToken: string) => {
      setLoading(true);
      setAuthError(null);
      try {
        const me = await resolveSession(demoToken, { skipUnauthorizedEvent: true });
        if (me.profile.role === "citizen" && me.needs_phone_verification) {
          router.push("/onboarding/phone");
        } else {
          router.push(getRoleDashboardPath(me.profile.role));
        }
      } catch (err) {
        clearAuthState();
        const msg = err instanceof Error ? err.message : "Demo sign-in failed";
        setAuthError(msg);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [resolveSession, clearAuthState, router]
  );

  const logout = useCallback(async () => {
    clearAuthState();
    if (isSupabaseConfigured) {
      try {
        await supabase.auth.signOut();
      } catch {
        // ignore if supabase session absent
      }
    }
    setAuthError(null);
    router.replace("/auth/login");
  }, [clearAuthState, router]);

  const refreshProfile = useCallback(async () => {
    if (!token) return;
    await resolveSession(token);
  }, [token, resolveSession]);

  const checkHasRole = useCallback(
    (allowed: UserRole[]) => (role ? allowed.includes(role) : false),
    [role]
  );

  return (
    <AuthContext.Provider
      value={{
        token,
        role,
        profile,
        needsPhoneVerification,
        isAuthenticated: !!token && !!role,
        loading,
        authError,
        signInWithGoogle,
        signInWithEmail,
        signUpWithEmail,
        signInWithDemoToken,
        logout,
        refreshProfile,
        hasRole: checkHasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextType {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}

export function RoleGuard({
  children,
  allowedRoles,
}: {
  children: ReactNode;
  allowedRoles: UserRole[];
}) {
  const { isAuthenticated, role, loading, authError } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !isAuthenticated) {
      router.replace("/auth/login");
    }
  }, [loading, isAuthenticated, router]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <div className="text-sm text-muted-foreground">Verifying session...</div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  if (authError && !role) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <div className="max-w-md rounded-lg border border-destructive/30 bg-destructive/10 p-6 text-center">
          <h1 className="text-lg font-semibold text-destructive">Authentication Error</h1>
          <p className="mt-2 text-sm text-muted-foreground">{authError}</p>
        </div>
      </div>
    );
  }

  if (!role || !allowedRoles.includes(role)) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <div className="max-w-md rounded-lg border border-border bg-card p-6 text-center">
          <h1 className="text-lg font-semibold text-destructive">Access Denied</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Your role ({role || "unknown"}) does not have permission to view this section.
          </p>
          <button
            type="button"
            onClick={() => router.replace(role ? getRoleDashboardPath(role) : "/auth/login")}
            className="mt-4 inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
          >
            Go to My Dashboard
          </button>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
