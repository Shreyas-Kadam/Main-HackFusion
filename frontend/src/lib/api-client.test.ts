import { describe, it, expect, vi, afterEach } from "vitest";
import {
  ApiError,
  apiAdminDashboard,
  apiAnalyticsSummary,
  apiGetCategories,
  apiGetNotifications,
  apiLinkIncident,
  apiListIncidents,
  apiListOfficers,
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

  it("dispatches unauthorized event on 401 by default", async () => {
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

  it("suppresses unauthorized event when skipUnauthorizedEvent is true", async () => {
    const unauthSpy = vi.fn();
    window.addEventListener("hf:unauthorized", unauthSpy);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "invalid_token" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        })
      )
    );

    await expect(
      apiMe("bad-demo-token", { skipUnauthorizedEvent: true })
    ).rejects.toBeInstanceOf(ApiError);
    expect(unauthSpy).toHaveBeenCalledTimes(0);
    window.removeEventListener("hf:unauthorized", unauthSpy);
  });

  it("throws clean network error without em dashes on fetch failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new TypeError("Failed")));
    try {
      await apiMe("token");
      expect.fail("expected rejection");
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).message).not.toContain("—");
      expect((err as ApiError).message).toContain("Network failure");
    }
  });

  it("normalizes notification_id, incident_id, and officer_id to id", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              success: true,
              data: {
                items: [{ notification_id: "n-1", title: "Update" }],
                next_cursor: null,
                has_more: false,
              },
              error: null,
              meta: {},
            }),
            { status: 200, headers: { "content-type": "application/json" } }
          )
        )
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              success: true,
              data: {
                items: [{ incident_id: "inc-1", title: "Water Main" }],
                next_cursor: null,
                has_more: false,
              },
              error: null,
              meta: {},
            }),
            { status: 200, headers: { "content-type": "application/json" } }
          )
        )
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              success: true,
              data: {
                items: [{ officer_id: "off-1", profile_id: "p-1", officer_level: "duty" }],
                next_cursor: null,
                has_more: false,
              },
              error: null,
              meta: {},
            }),
            { status: 200, headers: { "content-type": "application/json" } }
          )
        )
    );

    const notifs = await apiGetNotifications("t");
    expect(notifs.data.items[0].id).toBe("n-1");
    expect(notifs.data.items[0].notification_id).toBe("n-1");

    const incidents = await apiListIncidents("t");
    expect(incidents.data.items[0].id).toBe("inc-1");
    expect(incidents.data.items[0].incident_id).toBe("inc-1");

    const officers = await apiListOfficers("t");
    expect(officers.data.items[0].id).toBe("off-1");
    expect(officers.data.items[0].officer_id).toBe("off-1");
  });

  it("sends grievance_id in body for incident linking and reads admin KPIs", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: { incident_id: "inc-1", grievance_id: "g-1", linked: true },
            error: null,
            meta: {},
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            total_grievances: 12,
            open_grievances: 7,
            resolved_grievances: 4,
            sensitive_grievances: 2,
            breached_sla: 1,
            total_users: 5,
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      );
    vi.stubGlobal("fetch", fetchMock);

    await apiLinkIncident("t", "inc-1", "g-1");
    const [, linkInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(JSON.parse(String(linkInit.body))).toEqual({ grievance_id: "g-1" });

    const dash = await apiAdminDashboard("t");
    expect(dash.data.total_users).toBe(5);
    expect(dash.data.sensitive_grievances).toBe(2);
  });
});
