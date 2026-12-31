/* IndexedDB-backed offline queue for grievance submissions (Extension 5). */

import { openDB, type IDBPDatabase } from "idb";
import { apiCreateGrievance } from "@/lib/api-client";
import type { GrievanceCreate, QueuedGrievanceSubmission } from "@/types";

const DB_NAME = "hackfusion-offline";
const DB_VERSION = 1;
const STORE_NAME = "grievance_queue";

async function getDb(): Promise<IDBPDatabase> {
  return openDB(DB_NAME, DB_VERSION, {
    upgrade(db) {
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "idempotency_key" });
      }
    },
  });
}

export async function enqueueGrievanceSubmission(
  payload: GrievanceCreate
): Promise<QueuedGrievanceSubmission> {
  const db = await getDb();
  const entry: QueuedGrievanceSubmission = {
    idempotency_key: payload.idempotency_key,
    payload,
    created_at: new Date().toISOString(),
    attempts: 0,
  };
  await db.put(STORE_NAME, entry);
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("hf:offline-queue-changed"));
  }
  return entry;
}

export async function listQueuedGrievances(): Promise<QueuedGrievanceSubmission[]> {
  if (typeof window === "undefined") return [];
  try {
    const db = await getDb();
    return await db.getAll(STORE_NAME);
  } catch {
    return [];
  }
}

export async function removeQueuedGrievance(idempotencyKey: string): Promise<void> {
  const db = await getDb();
  await db.delete(STORE_NAME, idempotencyKey);
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("hf:offline-queue-changed"));
  }
}

export async function flushQueuedGrievances(
  token: string
): Promise<{ sent: number; failed: number; trackingNumbers: string[] }> {
  const items = await listQueuedGrievances();
  let sent = 0;
  let failed = 0;
  const trackingNumbers: string[] = [];

  for (const item of items) {
    try {
      const res = await apiCreateGrievance(token, item.payload);
      if (!res.success) {
        failed += 1;
        try {
          const db = await getDb();
          await db.put(STORE_NAME, {
            ...item,
            attempts: item.attempts + 1,
            last_error: res.error?.message || "Submission rejected by server",
          });
        } catch {
          // ignore IndexedDB update failure
        }
        continue;
      }
      if (res.data?.tracking_no) {
        trackingNumbers.push(res.data.tracking_no);
      }
      await removeQueuedGrievance(item.idempotency_key);
      sent += 1;
    } catch (err) {
      failed += 1;
      try {
        const db = await getDb();
        await db.put(STORE_NAME, {
          ...item,
          attempts: item.attempts + 1,
          last_error: err instanceof Error ? err.message : "Sync failed",
        });
      } catch {
        // ignore IndexedDB update failure
      }
    }
  }

  return { sent, failed, trackingNumbers };
}
