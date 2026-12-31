import { describe, it, expect, vi, beforeEach } from "vitest";

const store = new Map<string, Record<string, unknown>>();

vi.mock("idb", () => ({
  openDB: vi.fn(async () => ({
    put: async (_store: string, value: Record<string, unknown>) => {
      store.set(String(value.idempotency_key), value);
    },
    getAll: async () => Array.from(store.values()),
    delete: async (_store: string, key: string) => {
      store.delete(key);
    },
  })),
}));

vi.mock("@/lib/api-client", () => ({
  apiCreateGrievance: vi.fn(),
}));

import { apiCreateGrievance } from "@/lib/api-client";
import {
  enqueueGrievanceSubmission,
  flushQueuedGrievances,
  listQueuedGrievances,
} from "./offline-queue";

describe("offline queue", () => {
  beforeEach(() => {
    store.clear();
    vi.clearAllMocks();
  });

  it("keeps queued item when server returns success=false", async () => {
    await enqueueGrievanceSubmission({
      idempotency_key: "idem-fail-1",
      original_text: "Water leak near school",
      original_language: "en",
    });

    vi.mocked(apiCreateGrievance).mockResolvedValueOnce({
      success: false,
      data: null as never,
      error: { message: "Temporary failure" },
      meta: {},
    });

    const result = await flushQueuedGrievances("citizen-token");
    expect(result.sent).toBe(0);
    expect(result.failed).toBe(1);

    const remaining = await listQueuedGrievances();
    expect(remaining).toHaveLength(1);
    expect(remaining[0].attempts).toBe(1);
    expect(remaining[0].last_error).toBe("Temporary failure");
  });

  it("removes queued item and returns tracking number on success=true", async () => {
    await enqueueGrievanceSubmission({
      idempotency_key: "idem-ok-1",
      original_text: "Street light outage",
      original_language: "en",
    });

    vi.mocked(apiCreateGrievance).mockResolvedValueOnce({
      success: true,
      data: {
        id: "g-1",
        tracking_no: "HF-2026-0001",
      } as never,
      error: null,
      meta: {},
    });

    const result = await flushQueuedGrievances("citizen-token");
    expect(result.sent).toBe(1);
    expect(result.failed).toBe(0);
    expect(result.trackingNumbers).toEqual(["HF-2026-0001"]);
    expect(await listQueuedGrievances()).toHaveLength(0);
  });
});
