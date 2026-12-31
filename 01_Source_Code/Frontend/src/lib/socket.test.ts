import { describe, it, expect, vi, beforeEach } from "vitest";

type Handler = (...args: unknown[]) => void;

const mockSocket = {
  connected: false,
  handlers: new Map<string, Handler[]>(),
  on(event: string, fn: Handler) {
    const list = this.handlers.get(event) || [];
    list.push(fn);
    this.handlers.set(event, list);
  },
  off(event: string, fn?: Handler) {
    if (!fn) {
      this.handlers.delete(event);
      return;
    }
    const list = (this.handlers.get(event) || []).filter((h) => h !== fn);
    this.handlers.set(event, list);
  },
  emit: vi.fn(),
  connect: vi.fn(() => {
    mockSocket.connected = true;
    for (const fn of mockSocket.handlers.get("connect") || []) fn();
  }),
  disconnect: vi.fn(() => {
    mockSocket.connected = false;
  }),
};

vi.mock("socket.io-client", () => ({
  io: vi.fn(() => mockSocket),
}));

import {
  connectSocket,
  disconnectSocket,
  getRoomStatus,
  joinRoom,
  leaveRoom,
} from "./socket";
import { resetEventDedup, shouldProcessEvent } from "@/hooks/realtime";

describe("socket room ack handling", () => {
  beforeEach(() => {
    disconnectSocket();
    mockSocket.connected = false;
    mockSocket.handlers.clear();
    mockSocket.emit.mockReset();
    mockSocket.connect.mockClear();
    mockSocket.disconnect.mockClear();
  });

  it("defers join_room until connected and avoids double emit", () => {
    connectSocket("tok-1");
    joinRoom("citizen:u1");
    expect(mockSocket.emit).not.toHaveBeenCalled();
    expect(getRoomStatus("citizen:u1")).toBe("pending");

    mockSocket.connect();
    expect(mockSocket.emit).toHaveBeenCalledTimes(1);
    const [eventName, payload, ackFn] = mockSocket.emit.mock.calls[0] as [
      string,
      { room: string },
      (ack: { ok: boolean; room: string }) => void,
    ];
    expect(eventName).toBe("join_room");
    expect(payload).toEqual({ room: "citizen:u1" });

    ackFn({ ok: true, room: "citizen:u1" });
    expect(getRoomStatus("citizen:u1")).toBe("joined");
  });

  it("marks denied rooms and emits hf:room-denied on { ok: false }", () => {
    const deniedSpy = vi.fn();
    window.addEventListener("hf:room-denied", deniedSpy);

    connectSocket("tok-2");
    mockSocket.connected = true;
    joinRoom("staff:other");

    const [, , ackFn] = mockSocket.emit.mock.calls[0] as [
      string,
      { room: string },
      (ack: { ok: boolean; room: string }) => void,
    ];
    ackFn({ ok: false, room: "staff:other" });

    expect(getRoomStatus("staff:other")).toBe("denied");
    expect(deniedSpy).toHaveBeenCalledTimes(1);
    window.removeEventListener("hf:room-denied", deniedSpy);
  });

  it("ref-counts leaveRoom before emitting leave_room", () => {
    connectSocket("tok-3");
    mockSocket.connected = true;
    joinRoom("grievance:g1");
    joinRoom("grievance:g1");
    expect(mockSocket.emit).toHaveBeenCalledTimes(1);

    leaveRoom("grievance:g1");
    expect(mockSocket.emit).toHaveBeenCalledTimes(1);

    leaveRoom("grievance:g1");
    expect(mockSocket.emit).toHaveBeenCalledTimes(2);
    expect(mockSocket.emit.mock.calls[1][0]).toBe("leave_room");
  });
});

describe("realtime event deduplication", () => {
  beforeEach(() => {
    resetEventDedup();
    window.sessionStorage.clear();
  });

  it("deduplicates repeated event_ids and persists in sessionStorage", () => {
    expect(shouldProcessEvent("evt-100")).toBe(true);
    expect(shouldProcessEvent("evt-100")).toBe(false);

    resetEventDedup();
    expect(shouldProcessEvent("evt-100")).toBe(false);
    expect(shouldProcessEvent("evt-101")).toBe(true);
  });

  it("allows events without event_id", () => {
    expect(shouldProcessEvent(undefined)).toBe(true);
    expect(shouldProcessEvent(undefined)).toBe(true);
  });
});
