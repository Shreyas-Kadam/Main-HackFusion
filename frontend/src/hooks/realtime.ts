"use client";

import { useEffect, useMemo, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  connectSocket,
  disconnectSocket,
  joinRoom,
  leaveRoom,
  onEvent,
  offEvent,
} from "@/lib/socket";
import { useAuth } from "@/components/auth-provider";
import type { SocketEvent } from "@/types";

export const REALTIME_EVENT_TYPES = [
  "grievance:updated",
  "status:changed",
  "agent:completed",
  "action:completed",
  "review:required",
  "policy_gate:completed",
  "notification:new",
  "workflow:completed",
] as const;

const MAX_SEEN_EVENTS = 500;
const seenEvents = new Set<string>();

export function resetEventDedup(): void {
  seenEvents.clear();
}

export function shouldProcessEvent(eventId?: string): boolean {
  if (!eventId) return true;
  if (seenEvents.has(eventId)) return false;

  if (typeof window !== "undefined") {
    try {
      const storageKey = `hf_evt:${eventId}`;
      if (window.sessionStorage.getItem(storageKey)) {
        seenEvents.add(eventId);
        return false;
      }
      window.sessionStorage.setItem(storageKey, "1");
    } catch {
      // sessionStorage may be unavailable in restricted contexts
    }
  }

  seenEvents.add(eventId);
  if (seenEvents.size > MAX_SEEN_EVENTS) {
    const oldest = seenEvents.values().next().value;
    if (oldest) seenEvents.delete(oldest);
  }
  return true;
}

export function useRealtime(
  rooms: string[],
  queryKeys: readonly (readonly unknown[])[] = []
) {
  const { token } = useAuth();
  const queryClient = useQueryClient();

  const roomsKey = useMemo(() => rooms.filter(Boolean).sort().join("|"), [rooms]);
  const queryKeysRef = useRef(queryKeys);
  queryKeysRef.current = queryKeys;

  useEffect(() => {
    if (!token || !roomsKey) return;

    const activeRooms = roomsKey.split("|").filter(Boolean);
    const sock = connectSocket(token);
    if (!sock) return;

    let hasConnectedOnce = sock.connected;
    activeRooms.forEach((room) => joinRoom(room));

    const invalidateAll = () => {
      for (const qk of queryKeysRef.current) {
        queryClient.invalidateQueries({ queryKey: [...qk] });
      }
    };

    const handleEvent = (event: SocketEvent) => {
      if (!shouldProcessEvent(event?.event_id)) return;
      invalidateAll();
    };

    const handleConnect = () => {
      if (hasConnectedOnce) {
        invalidateAll();
      } else {
        hasConnectedOnce = true;
      }
    };

    REALTIME_EVENT_TYPES.forEach((et) => onEvent(et, handleEvent));
    sock.on("connect", handleConnect);

    return () => {
      activeRooms.forEach((room) => leaveRoom(room));
      REALTIME_EVENT_TYPES.forEach((et) => offEvent(et, handleEvent));
      sock.off("connect", handleConnect);
    };
  }, [token, roomsKey, queryClient]);
}

export function useSocketConnection() {
  const { token } = useAuth();

  useEffect(() => {
    if (!token) {
      disconnectSocket();
      return;
    }
    const sock = connectSocket(token);
    return () => {
      if (!sock) disconnectSocket();
    };
  }, [token]);
}
