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

const REALTIME_EVENT_TYPES = [
  "grievance:updated",
  "status:changed",
  "agent:completed",
  "action:completed",
  "review:required",
  "policy_gate:completed",
  "notification:new",
  "workflow:completed",
] as const;

const seenEvents = new Set<string>();

export function useRealtime(rooms: string[], queryKeys: readonly (readonly unknown[])[] = []) {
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

    activeRooms.forEach((room) => joinRoom(room));

    const invalidateAll = () => {
      for (const qk of queryKeysRef.current) {
        queryClient.invalidateQueries({ queryKey: [...qk] });
      }
    };

    const handleEvent = (event: SocketEvent) => {
      if (event?.event_id) {
        if (seenEvents.has(event.event_id)) return;
        seenEvents.add(event.event_id);
        if (typeof window !== "undefined") {
          const storageKey = `hf_evt:${event.event_id}`;
          if (sessionStorage.getItem(storageKey)) return;
          sessionStorage.setItem(storageKey, "1");
        }
      }
      invalidateAll();
    };

    const handleReconnect = () => {
      invalidateAll();
    };

    REALTIME_EVENT_TYPES.forEach((et) => onEvent(et, handleEvent));
    sock.on("connect", handleReconnect);

    return () => {
      activeRooms.forEach((room) => leaveRoom(room));
      REALTIME_EVENT_TYPES.forEach((et) => offEvent(et, handleEvent));
      sock.off("connect", handleReconnect);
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
