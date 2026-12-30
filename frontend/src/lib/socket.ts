/* Socket.IO client singleton with ref-counted rooms and auth token support. */

import { io, type Socket } from "socket.io-client";
import { getApiBaseUrl } from "@/lib/api-client";
import { getToken } from "@/lib/auth";
import type { SocketEvent } from "@/types";

let socket: Socket | null = null;
let currentToken: string | null = null;
const roomRefCounts = new Map<string, number>();

export function getSocket(): Socket | null {
  return socket;
}

export function connectSocket(tokenOverride?: string | null): Socket | null {
  const token = tokenOverride ?? getToken();
  if (!token) return null;

  if (socket && currentToken === token) {
    if (!socket.connected) {
      socket.connect();
    }
    return socket;
  }

  if (socket) {
    socket.disconnect();
    socket = null;
    roomRefCounts.clear();
  }

  currentToken = token;
  socket = io(getApiBaseUrl(), {
    autoConnect: true,
    transports: ["websocket", "polling"],
    auth: { token },
    reconnection: true,
    reconnectionDelay: 1500,
    reconnectionAttempts: 10,
  });

  socket.on("connect", () => {
    for (const [room, count] of roomRefCounts.entries()) {
      if (count > 0) {
        socket?.emit("join_room", { room });
      }
    }
  });

  return socket;
}

export function disconnectSocket(): void {
  if (socket) {
    socket.disconnect();
    socket = null;
    currentToken = null;
    roomRefCounts.clear();
  }
}

export function joinRoom(room: string): void {
  const prev = roomRefCounts.get(room) ?? 0;
  roomRefCounts.set(room, prev + 1);
  if (socket && prev === 0) {
    socket.emit("join_room", { room });
  }
}

export function leaveRoom(room: string): void {
  const prev = roomRefCounts.get(room) ?? 0;
  if (prev <= 1) {
    roomRefCounts.delete(room);
    if (socket && prev === 1) {
      socket.emit("leave_room", { room });
    }
  } else {
    roomRefCounts.set(room, prev - 1);
  }
}

export function onEvent(
  eventType: string,
  handler: (event: SocketEvent) => void
): void {
  if (socket) {
    socket.on(eventType, handler);
  }
}

export function offEvent(
  eventType: string,
  handler?: (event: SocketEvent) => void
): void {
  if (socket) {
    if (handler) {
      socket.off(eventType, handler);
    } else {
      socket.off(eventType);
    }
  }
}
