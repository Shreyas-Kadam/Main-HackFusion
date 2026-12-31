/* Socket.IO client singleton with ref-counted rooms, ack handling, and auth. */

import { io, type Socket } from "socket.io-client";
import { getApiBaseUrl } from "@/lib/api-client";
import { getToken } from "@/lib/auth";
import type { SocketEvent } from "@/types";

export interface JoinRoomAck {
  ok?: boolean;
  room?: string;
}

export type RoomStatus = "pending" | "joined" | "denied";

let socket: Socket | null = null;
let currentToken: string | null = null;
const roomRefCounts = new Map<string, number>();
const roomStatuses = new Map<string, RoomStatus>();

function emitJoinRoom(targetSocket: Socket, room: string): void {
  roomStatuses.set(room, "pending");
  targetSocket.emit("join_room", { room }, (ack?: JoinRoomAck) => {
    if (!roomRefCounts.has(room)) return;
    if (ack && ack.ok === true) {
      roomStatuses.set(room, "joined");
      if (typeof window !== "undefined") {
        window.dispatchEvent(
          new CustomEvent("hf:room-joined", { detail: { room: ack.room || room } })
        );
      }
      return;
    }
    roomStatuses.set(room, "denied");
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("hf:room-denied", { detail: { room: ack?.room || room } })
      );
    }
  });
}

export function getSocket(): Socket | null {
  return socket;
}

export function getRoomStatus(room: string): RoomStatus | undefined {
  return roomStatuses.get(room);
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
    roomStatuses.clear();
  }

  currentToken = token;
  const nextSocket = io(getApiBaseUrl(), {
    autoConnect: true,
    transports: ["websocket", "polling"],
    auth: { token },
    reconnection: true,
    reconnectionDelay: 1500,
    reconnectionAttempts: 10,
  });

  nextSocket.on("connect", () => {
    for (const [room, count] of roomRefCounts.entries()) {
      if (count > 0) {
        emitJoinRoom(nextSocket, room);
      }
    }
  });

  socket = nextSocket;
  return socket;
}

export function disconnectSocket(): void {
  if (socket) {
    socket.disconnect();
    socket = null;
    currentToken = null;
    roomRefCounts.clear();
    roomStatuses.clear();
  }
}

export function joinRoom(room: string): void {
  if (!room) return;
  const prev = roomRefCounts.get(room) ?? 0;
  roomRefCounts.set(room, prev + 1);
  if (socket && socket.connected && prev === 0) {
    emitJoinRoom(socket, room);
  } else if (prev === 0) {
    roomStatuses.set(room, "pending");
  }
}

export function leaveRoom(room: string): void {
  if (!room) return;
  const prev = roomRefCounts.get(room) ?? 0;
  if (prev <= 1) {
    roomRefCounts.delete(room);
    roomStatuses.delete(room);
    if (socket && socket.connected && prev === 1) {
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
