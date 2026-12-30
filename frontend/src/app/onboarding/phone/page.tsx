"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { apiPhoneStart, apiPhoneVerify } from "@/lib/api-client";
import { getRoleDashboardPath } from "@/lib/auth";
import { useLang } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";

export default function PhoneOnboardingPage() {
  const { token, role, isAuthenticated, loading: authLoading, refreshProfile } = useAuth();
  const router = useRouter();
  const { t } = useLang();
  const [phone, setPhone] = useState("+91");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const phoneId = useId();
  const phoneHelpId = useId();
  const otpId = useId();
  const otpHelpId = useId();
  const otpAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace("/auth/login");
    }
  }, [authLoading, isAuthenticated, router]);

  useEffect(() => {
    if (step !== "otp" || typeof window === "undefined" || !("OTPCredential" in window)) {
      return;
    }
    const ac = new AbortController();
    otpAbortRef.current = ac;
    (async () => {
      try {
        const cred = (await navigator.credentials.get({
          otp: { transport: ["sms"] },
          signal: ac.signal,
        } as CredentialRequestOptions)) as { code?: string } | null;
        if (cred?.code) {
          setOtp(cred.code);
        }
      } catch {
        // aborted or unsupported
      }
    })();
    return () => {
      ac.abort();
    };
  }, [step]);

  async function startVerification(e: React.FormEvent) {
    e.preventDefault();
    if (!phone.trim() || !token) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiPhoneStart(token, phone.trim());
      if (res.success) {
        setStep("otp");
        toaster.success(`OTP sent (mock mode OTP: 123456)`);
      } else {
        setError(res.error?.message || t("error"));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("network.error"));
    } finally {
      setSubmitting(false);
    }
  }

  async function verifyOtp(e: React.FormEvent) {
    e.preventDefault();
    if (!otp.trim() || !token) return;
    otpAbortRef.current?.abort();
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiPhoneVerify(token, phone.trim(), otp.trim());
      if (res.success) {
        await refreshProfile();
        toaster.success("Phone number verified");
        router.replace(role ? getRoleDashboardPath(role) : "/citizen/dashboard");
      } else {
        setError(res.error?.message || t("error"));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("network.error"));
    } finally {
      setSubmitting(false);
    }
  }

  if (authLoading || !isAuthenticated) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-4">
        <p className="text-sm text-muted-foreground">{t("loading")}</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Phone Verification</CardTitle>
          <CardDescription>
            A unique verified E.164 phone number is required before submitting grievances.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {step === "phone" ? (
            <form onSubmit={startVerification} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor={phoneId}>{t("phone")}</Label>
                <p id={phoneHelpId} className="text-xs text-muted-foreground">
                  Enter E.164 format, e.g. +919876543210
                </p>
                <Input
                  id={phoneId}
                  name="phone_e164"
                  type="tel"
                  autoComplete="tel"
                  aria-describedby={phoneHelpId}
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+919876543210"
                  required
                />
              </div>
              {error && (
                <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                  {error}
                </div>
              )}
              <Button type="submit" disabled={submitting} className="w-full">
                {submitting ? t("loading") : "Send OTP"}
              </Button>
            </form>
          ) : (
            <form onSubmit={verifyOtp} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor={otpId}>Verification Code</Label>
                <p id={otpHelpId} className="text-xs text-muted-foreground">
                  Enter the 6-digit OTP sent to {phone} (demo OTP: 123456).
                </p>
                <Input
                  id={otpId}
                  name="otp"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  pattern="\d{6}"
                  maxLength={6}
                  aria-describedby={otpHelpId}
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  placeholder="123456"
                  required
                />
              </div>
              {error && (
                <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                  {error}
                </div>
              )}
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setStep("phone")}
                  disabled={submitting}
                >
                  {t("back")}
                </Button>
                <Button type="submit" disabled={submitting} className="flex-1">
                  {submitting ? t("loading") : "Verify"}
                </Button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
