"use client";

import { useId, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useMe } from "@/hooks";
import { apiPhoneStart, apiPhoneVerify } from "@/lib/api-client";
import { type Lang, useLang } from "@/lib/i18n";
import { ErrorBanner, PageLoadingSkeleton } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";

const E164_PATTERN = /^\+[1-9]\d{6,14}$/;

export default function ProfilePage() {
  const { token, refreshProfile } = useAuth();
  const { lang, setLang, t } = useLang();
  const meQuery = useMe(token);

  const [phone, setPhone] = useState("+91");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [isMockProvider, setIsMockProvider] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const phoneId = useId();
  const otpId = useId();
  const langId = useId();

  if (meQuery.isLoading) {
    return <PageLoadingSkeleton rows={2} />;
  }

  if (meQuery.isError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{t("profile")}</h1>
        <ErrorBanner
          message={meQuery.error.message}
          onRetry={() => meQuery.refetch()}
        />
      </div>
    );
  }

  const me = meQuery.data?.data;
  const profile = me?.profile;
  const needsPhone = me?.needs_phone_verification ?? true;

  const handleStartPhone = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = phone.trim();
    if (!cleaned || !token) return;
    if (!E164_PATTERN.test(cleaned)) {
      toaster.error("Enter a valid phone number in E.164 format, for example +919876543210.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiPhoneStart(token, cleaned);
      if (res.success) {
        const mock = res.data?.provider === "mock";
        setIsMockProvider(mock);
        setStep("otp");
        toaster.info(mock ? "OTP sent (demo OTP: 123456)" : "OTP sent");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyPhone = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedOtp = otp.trim();
    if (!cleanedOtp || !token) return;
    if (!/^\d{6}$/.test(cleanedOtp)) {
      toaster.error("Enter the 6-digit numeric verification code.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiPhoneVerify(token, phone.trim(), cleanedOtp);
      if (res.success) {
        await refreshProfile();
        await meQuery.refetch();
        toaster.success("Phone verified");
        setStep("phone");
        setOtp("");
      }
    } catch (err) {
      toaster.error(err instanceof Error ? err.message : t("error"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("profile")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Account verification state and language preferences.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Account Details</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex justify-between border-b border-border pb-2">
            <span className="text-muted-foreground">Display Name</span>
            <span className="font-medium text-foreground">
              {profile?.display_name || "Not set"}
            </span>
          </div>
          <div className="flex justify-between border-b border-border pb-2">
            <span className="text-muted-foreground">{t("email")}</span>
            <span className="font-medium text-foreground">{profile?.email || "Not set"}</span>
          </div>
          <div className="flex justify-between border-b border-border pb-2">
            <span className="text-muted-foreground">{t("role")}</span>
            <span className="font-medium uppercase text-foreground">
              {profile?.role || "Unknown"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Phone Verification</span>
            <span
              className={`font-semibold ${
                needsPhone ? "text-amber-700" : "text-emerald-700"
              }`}
            >
              {needsPhone ? "Pending" : "Verified"}
            </span>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("language")}</CardTitle>
          <CardDescription>
            Interface language is saved in your browser.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Label htmlFor={langId}>{t("language")}</Label>
          <select
            id={langId}
            value={lang}
            onChange={(e) => setLang(e.target.value as Lang)}
            className="select max-w-xs"
          >
            <option value="en">{t("english")}</option>
            <option value="hi">{t("hindi")}</option>
            <option value="mr">{t("marathi")}</option>
          </select>
        </CardContent>
      </Card>

      {needsPhone && (
        <Card>
          <CardHeader>
            <CardTitle>Verify Phone Number</CardTitle>
            <CardDescription>
              Required to claim a unique E.164 phone number for your citizen profile.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {step === "phone" ? (
              <form onSubmit={handleStartPhone} className="space-y-3">
                <div>
                  <Label htmlFor={phoneId}>{t("phone")} (E.164)</Label>
                  <Input
                    id={phoneId}
                    type="tel"
                    autoComplete="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+919999999999"
                    required
                  />
                </div>
                <Button type="submit" disabled={submitting}>
                  {submitting ? t("loading") : "Send OTP"}
                </Button>
              </form>
            ) : (
              <form onSubmit={handleVerifyPhone} className="space-y-3">
                <div>
                  <Label htmlFor={otpId}>
                    6-digit OTP{isMockProvider ? " (demo: 123456)" : ""}
                  </Label>
                  <Input
                    id={otpId}
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="\d{6}"
                    maxLength={6}
                    value={otp}
                    onChange={(e) => setOtp(e.target.value)}
                    placeholder="123456"
                    required
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setStep("phone")}
                    disabled={submitting}
                  >
                    {t("back")}
                  </Button>
                  <Button type="submit" disabled={submitting}>
                    {submitting ? t("loading") : "Verify OTP"}
                  </Button>
                </div>
              </form>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
