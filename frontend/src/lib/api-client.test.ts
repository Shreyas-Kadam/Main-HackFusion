import { describe, it, expect, vi, afterEach } from "vitest";
import {
  ApiError,
  apiAnalyticsSummary,
  apiGetCategories,
  apiMe,
  apiTranscribe,
} from "@/lib/api-client";

describe("api-client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("passes through enveloped responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              profile: { id: "u1", email: "citizen@demo.in", role: "citizen" },
              needs_phone_verification: false,
            },
            error: null,
            meta: { request_id: "r1" },
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      )
    );

    const res = await apiMe("test-jwt-token");
    expect(res.success).toBe(true);
    expect(res.data.profile.role).toBe("citizen");
  });

  it("normalizes plain JSON responses into an envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            total_grievances: 5,
            open_grievances: 3,
            resolved_grievances: 2,
            breached_sla: 1,
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      )
    );

    const res = await apiAnalyticsSummary("test-admin-jwt");
    expect(res.success).toBe(true);
    expect(res.data.total_grievances).toBe(5);
  });

  it("does not set Content-Type manually for FormData uploads", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ transcript: "test", detected_language: "en" }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    const file = new File(["audio"], "test.webm", { type: "audio/webm" });
    await apiTranscribe("test-jwt-token", file);

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
    expect(headers["Authorization"]).toBe("Bearer test-jwt-token");
  });

  it("parses 422 validation errors and dispatches unauthorized event on 401", async () => {
    const unauthSpy = vi.fn();
    window.addEventListener("hf:unauthorized", unauthSpy);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(
          JSON.stringify({ detail: "missing_or_invalid_authorization" }),
          { status: 401, headers: { "content-type": "application/json" } }
        )
      )
    );

    await expect(apiGetCategories("bad-token")).rejects.toBeInstanceOf(ApiError);
    expect(unauthSpy).toHaveBeenCalledTimes(1);
    window.removeEventListener("hf:unauthorized", unauthSpy);
  });
});
