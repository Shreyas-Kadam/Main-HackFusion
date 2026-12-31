"use client";

import Link from "next/link";
import { Suspense, useEffect, useId, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Mic, MicOff, Upload, WifiOff } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useCategories } from "@/hooks";
import {
  apiConfirmIntake,
  apiCreateIntakeSession,
  apiSendIntakeMessage,
  apiTranscribe,
  ApiError,
} from "@/lib/api-client";
import { enqueueGrievanceSubmission } from "@/lib/offline-queue";
import { type Lang, useLang } from "@/lib/i18n";
import { AiSuggestionBanner } from "@/components/shared";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input, Label, Textarea } from "@/components/ui/input";
import { toaster } from "@/components/ui/sonner";
import type { IntakeExtraction } from "@/types";

type Step = "intake" | "confirm" | "success";

const MAX_AUDIO_BYTES = 25 * 1024 * 1024;

interface EditedDraft {
  category_id: string;
  taluka: string;
  locality: string;
  original_text: string;
}

function NewGrievanceContent() {
  const { token } = useAuth();
  const { lang: appLang, t } = useLang();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const categoriesQuery = useCategories(token);
  const categories = categoriesQuery.data?.data?.items || [];

  const resumeSession = searchParams.get("session");

  const [step, setStep] = useState<Step>("intake");
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<Lang>(appLang);
  const [sessionId, setSessionId] = useState<string | null>(resumeSession);
  const [extracted, setExtracted] = useState<IntakeExtraction | null>(null);
  const [edited, setEdited] = useState<EditedDraft>({
    category_id: "",
    taluka: "",
    locality: "",
    original_text: "",
  });
  const [idempotencyKey] = useState<string>(
    () => `intake-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  );
  const [submitting, setSubmitting] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcriptReady, setTranscriptReady] = useState(false);
  const [transcriptNotice, setTranscriptNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [trackingNo, setTrackingNo] = useState<string | null>(null);
  const [createdId, setCreatedId] = useState<string | null>(null);
  const [queuedOffline, setQueuedOffline] = useState(false);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const langId = useId();
  const textId = useId();
  const catId = useId();
  const talukaId = useId();
  const localityId = useId();
  const confirmTextId = useId();

  useEffect(() => {
    if (resumeSession) {
      setSessionId(resumeSession);
    }
  }, [resumeSession]);

  useEffect(() => {
    if (!token || sessionId) return;
    if (typeof navigator !== "undefined" && !navigator.onLine) return;
    let active = true;
    (async () => {
      try {
        const res = await apiCreateIntakeSession(token, language);
        if (active && res.success && res.data?.session_id) {
          setSessionId(res.data.session_id);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : t("network.error"));
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [token, sessionId, language, t]);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  const ensureSession = async (): Promise<string | null> => {
    if (sessionId) return sessionId;
    if (!token) return null;
    const res = await apiCreateIntakeSession(token, language);
    if (res.success && res.data?.session_id) {
      setSessionId(res.data.session_id);
      return res.data.session_id;
    }
    return null;
  };

  const skipToManualForm = () => {
    setExtracted({
      language,
      category_id: "",
      location: {},
      missing_fields: [],
    });
    setEdited({
      category_id: "",
      taluka: "",
      locality: "",
      original_text: text.trim(),
    });
    setError(null);
    setStep("confirm");
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !text.trim()) return;
    setSubmitting(true);
    setError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      skipToManualForm();
      setSubmitting(false);
      return;
    }

    try {
      const sid = await ensureSession();
      if (!sid) throw new Error("Unable to initialize intake session");
      const res = await apiSendIntakeMessage(token, sid, text.trim(), language);
      if (res.success) {
        const ext = res.data || {};
        setExtracted(ext);
        setEdited({
          category_id: ext.category_id || "",
          taluka: ext.location?.taluka || "",
          locality: ext.location?.locality || "",
          original_text: text.trim(),
        });
        setStep("confirm");
      } else {
        setError(res.error?.message || t("error"));
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) {
        skipToManualForm();
      } else {
        setError(err instanceof Error ? err.message : t("network.error"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const processAudioFile = async (file: File) => {
    if (!token) return;
    if (file.size === 0) {
      setError("Selected audio file is empty.");
      return;
    }
    if (file.size > MAX_AUDIO_BYTES) {
      setError("Audio file exceeds the 25 MB limit.");
      return;
    }
    setTranscribing(true);
    setError(null);
    setTranscriptNotice(null);
    setTranscriptReady(false);
    try {
      const res = await apiTranscribe(token, file);
      const data = res.data;
      if (data.transcript && data.transcript.trim()) {
        setText(data.transcript);
        setTranscriptReady(true);
        if (
          data.detected_language === "hi" ||
          data.detected_language === "mr" ||
          data.detected_language === "en"
        ) {
          setLanguage(data.detected_language);
        }
        toaster.success("Audio transcribed. Review and edit the text before submitting.");
      } else {
        setTranscriptNotice(
          data.message ||
            "Transcription returned no text. Please type your complaint directly."
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("network.error"));
    } finally {
      setTranscribing(false);
    }
  };

  const startRecording = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const rec = new MediaRecorder(stream);
      mediaRecorderRef.current = rec;
      audioChunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        const file = new File([blob], "recording.webm", { type: "audio/webm" });
        setRecording(false);
        await processAudioFile(file);
      };
      rec.start();
      setRecording(true);
    } catch (err) {
      setError(
        `Microphone unavailable: ${err instanceof Error ? err.message : "permission denied"}`
      );
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && recording) {
      mediaRecorderRef.current.stop();
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
  };

  const handleConfirm = async () => {
    if (!token) return;
    setSubmitting(true);
    setError(null);

    const offlinePayload = {
      idempotency_key: idempotencyKey,
      category_id: edited.category_id || undefined,
      original_text: edited.original_text.trim() || text.trim(),
      original_language: language,
      taluka: edited.taluka.trim() || undefined,
      locality: edited.locality.trim() || undefined,
    };

    const queueOffline = async () => {
      await enqueueGrievanceSubmission(offlinePayload);
      setQueuedOffline(true);
      setStep("success");
      toaster.info("Saved offline. Will submit automatically when connection returns.");
    };

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      await queueOffline();
      setSubmitting(false);
      return;
    }

    try {
      const sid = await ensureSession();
      if (!sid) throw new Error("Missing intake session");
      const res = await apiConfirmIntake(token, sid, {
        idempotency_key: idempotencyKey,
        category_id: edited.category_id || undefined,
        taluka: edited.taluka.trim() || undefined,
        locality: edited.locality.trim() || undefined,
        original_text: edited.original_text.trim() || text.trim(),
      });
      if (res.success && res.data?.tracking_no) {
        setTrackingNo(res.data.tracking_no);
        setCreatedId(res.data.id || null);
        setStep("success");
        queryClient.invalidateQueries({ queryKey: ["grievances"] });
        queryClient.invalidateQueries({ queryKey: ["analytics"] });
        queryClient.invalidateQueries({ queryKey: ["drafts"] });
        toaster.success("Grievance submitted");
      } else {
        setError(res.error?.message || t("error"));
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) {
        await queueOffline();
      } else {
        setError(err instanceof Error ? err.message : t("network.error"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {t("new.grievance")}
        </h1>
        <p className="text-sm text-muted-foreground">
          Step {step === "intake" ? "1 of 3" : step === "confirm" ? "2 of 3" : "3 of 3"}:{" "}
          {step === "intake"
            ? "Describe your issue"
            : step === "confirm"
            ? "Review and confirm fields"
            : "Submission recorded"}
        </p>
        {resumeSession && step === "intake" && (
          <p className="mt-1 text-xs text-muted-foreground">
            Resuming draft session <span className="font-mono">{resumeSession}</span>
          </p>
        )}
      </div>

      {step === "intake" && (
        <Card>
          <form onSubmit={handleSendMessage}>
            <CardHeader>
              <CardTitle>{t("describe")}</CardTitle>
              <CardDescription>
                Write in English, Hindi, or Marathi, or upload audio for transcription. No grievance is filed until you confirm in Step 2.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
                <div className="space-y-1">
                  <p className="font-semibold">Sensitive complaint notice</p>
                  <p>
                    For sensitive matters (harassment, corruption, safety threats, or protected personal issues), you can skip automated extraction and enter details directly in the manual confirmation form. Sensitive cases route to authorized senior reviewers and are never auto-closed.
                  </p>
                  <button
                    type="button"
                    onClick={skipToManualForm}
                    className="font-semibold text-amber-950 underline underline-offset-2 hover:text-foreground"
                  >
                    Use manual form directly
                  </button>
                </div>
              </div>

              <div>
                <Label htmlFor={langId}>{t("language")}</Label>
                <select
                  id={langId}
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as Lang)}
                  className="select max-w-xs"
                >
                  <option value="en">{t("english")}</option>
                  <option value="hi">{t("hindi")}</option>
                  <option value="mr">{t("marathi")}</option>
                </select>
              </div>

              <div>
                <Label htmlFor={textId}>
                  {transcriptReady ? "Editable Transcript / Complaint Text" : t("describe")}
                </Label>
                <Textarea
                  id={textId}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="Describe the location, problem, and urgency in English, Hindi, or Marathi..."
                  rows={6}
                  required
                />
                {transcriptReady && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Transcript loaded above. Edit any errors before continuing.
                  </p>
                )}
              </div>

              <div className="space-y-2 rounded-lg border border-border bg-muted/50 p-3">
                <p className="text-xs font-medium text-foreground">
                  Voice Input (multipart upload to /intake/transcribe, max 25 MB)
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant={recording ? "destructive" : "outline"}
                    size="sm"
                    disabled={transcribing}
                    onClick={recording ? stopRecording : startRecording}
                  >
                    {recording ? (
                      <>
                        <MicOff className="h-4 w-4" aria-hidden="true" />
                        Stop Recording
                      </>
                    ) : (
                      <>
                        <Mic className="h-4 w-4" aria-hidden="true" />
                        Record Voice
                      </>
                    )}
                  </Button>
                  <label className="inline-flex min-h-9 cursor-pointer items-center gap-2 rounded-md border border-border bg-card px-3 text-xs font-medium text-foreground hover:bg-muted">
                    <Upload className="h-4 w-4" aria-hidden="true" />
                    <span>{transcribing ? "Transcribing..." : "Upload Audio"}</span>
                    <input
                      type="file"
                      accept="audio/*"
                      className="sr-only"
                      disabled={transcribing}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) processAudioFile(f);
                      }}
                    />
                  </label>
                </div>
                {transcriptNotice && (
                  <p className="text-xs text-amber-800">{transcriptNotice}</p>
                )}
              </div>

              {error && (
                <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                  {error}
                </div>
              )}
            </CardContent>
            <CardFooter className="justify-between gap-3">
              <Link
                href="/citizen/grievances"
                className={buttonVariants({ variant: "outline" })}
              >
                {t("cancel")}
              </Link>
              <Button type="submit" disabled={submitting || !text.trim()}>
                {submitting ? t("loading") : t("submit")}
              </Button>
            </CardFooter>
          </form>
        </Card>
      )}

      {step === "confirm" && extracted && (
        <Card>
          <CardHeader>
            <CardTitle>Confirm Your Grievance</CardTitle>
            <CardDescription>
              Review and edit all fields before submitting your official grievance.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {extracted.summary && <AiSuggestionBanner text={extracted.summary} />}

            {(extracted.sensitive || extracted.sensitivity_signal) && (
              <div className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
                <span>
                  This complaint was flagged as potentially sensitive. It will route to authorized human review and will never be auto-closed.
                </span>
              </div>
            )}

            {extracted.missing_fields && extracted.missing_fields.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                <p className="font-semibold">Suggested clarifications:</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  {extracted.missing_fields.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <Label htmlFor={catId}>{t("category")}</Label>
              <select
                id={catId}
                value={edited.category_id}
                onChange={(e) => setEdited({ ...edited, category_id: e.target.value })}
                className="select"
              >
                <option value="">Auto-route / Unspecified</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id}: {c.name} ({c.sla_days}d SLA)
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor={talukaId}>{t("taluka")}</Label>
                <Input
                  id={talukaId}
                  value={edited.taluka}
                  onChange={(e) => setEdited({ ...edited, taluka: e.target.value })}
                  placeholder="e.g. Nanded"
                />
              </div>
              <div>
                <Label htmlFor={localityId}>{t("locality")}</Label>
                <Input
                  id={localityId}
                  value={edited.locality}
                  onChange={(e) => setEdited({ ...edited, locality: e.target.value })}
                  placeholder="e.g. Shivaji Chowk"
                />
              </div>
            </div>

            <div>
              <Label htmlFor={confirmTextId}>{t("describe")}</Label>
              <Textarea
                id={confirmTextId}
                value={edited.original_text}
                onChange={(e) => setEdited({ ...edited, original_text: e.target.value })}
                rows={4}
              />
            </div>

            <p className="text-xs text-muted-foreground">
              Idempotency key: <code className="rounded bg-muted px-1 py-0.5 font-mono">{idempotencyKey}</code>
            </p>

            {error && (
              <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                {error}
              </div>
            )}
          </CardContent>
          <CardFooter className="justify-between gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setStep("intake")}
              disabled={submitting}
            >
              {t("edit")}
            </Button>
            <Button
              type="button"
              onClick={handleConfirm}
              disabled={submitting || !edited.original_text.trim()}
            >
              {submitting ? t("loading") : "Confirm & Submit"}
            </Button>
          </CardFooter>
        </Card>
      )}

      {step === "success" && (
        <Card className="text-center">
          <CardContent className="space-y-4 py-10">
            {queuedOffline ? (
              <>
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-amber-100 text-amber-800">
                  <WifiOff className="h-7 w-7" aria-hidden="true" />
                </div>
                <h2 className="text-xl font-bold text-foreground">
                  Queued for Submission
                </h2>
                <p className="mx-auto max-w-md text-sm text-muted-foreground">
                  You are currently offline. Your grievance is stored locally in IndexedDB with idempotency key{" "}
                  <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs">
                    {idempotencyKey}
                  </code>{" "}
                  and will submit automatically when connectivity returns.
                </p>
              </>
            ) : (
              <>
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-800">
                  <CheckCircle2 className="h-8 w-8" aria-hidden="true" />
                </div>
                <h2 className="text-xl font-bold text-foreground">
                  {t("tracking.number")}
                </h2>
                <p className="text-sm text-muted-foreground">
                  Save this tracking number to follow your grievance status and timeline.
                </p>
                <div className="mx-auto inline-block rounded-md border border-border bg-muted px-5 py-3 font-mono text-lg font-bold text-primary">
                  {trackingNo}
                </div>
              </>
            )}

            <div className="flex flex-wrap justify-center gap-3 pt-4">
              {createdId && (
                <Link
                  href={`/citizen/grievances/${createdId}`}
                  className={buttonVariants()}
                >
                  View Grievance Details
                </Link>
              )}
              <Link
                href="/citizen/grievances"
                className={buttonVariants({ variant: createdId ? "outline" : "default" })}
              >
                {t("my.grievances")}
              </Link>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function NewGrievancePage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-sm text-muted-foreground">Loading form...</div>
      }
    >
      <NewGrievanceContent />
    </Suspense>
  );
}
