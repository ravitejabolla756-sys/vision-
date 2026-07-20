import { RealtimeClient } from "@/lib/realtime-client";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  static OPEN = 1;

  readyState = FakeWebSocket.OPEN;
  sent: string[] = [];
  readonly listeners = new Map<
    string,
    ((event: { data?: string }) => void)[]
  >();

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  addEventListener(type: string, listener: (event: { data?: string }) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close() {
    this.emit("close", {});
  }

  send(value: string) {
    this.sent.push(value);
  }

  emit(type: string, event: { data?: string }) {
    for (const listener of this.listeners.get(type) ?? []) {
      listener(event);
    }
  }
}

describe("RealtimeClient", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("connects without query credentials and resyncs on connection.ready", () => {
    const onResync = vi.fn();
    const onMessage = vi.fn();
    const client = new RealtimeClient({
      onMessage,
      onResync,
      wsUrl: "ws://localhost:8000/api/v1/ws/events",
    });

    client.connect();
    const socket = FakeWebSocket.instances[0];
    socket.emit("message", {
      data: JSON.stringify({
        message_id: "msg-1",
        occurred_at: "2026-07-20T00:00:00Z",
        payload: { resync_required: true },
        type: "connection.ready",
        version: 1,
      }),
    });
    socket.emit("message", {
      data: JSON.stringify({
        message_id: "msg-1",
        occurred_at: "2026-07-20T00:00:00Z",
        payload: { resync_required: true },
        type: "connection.ready",
        version: 1,
      }),
    });

    expect(socket.url).toBe("ws://localhost:8000/api/v1/ws/events");
    expect(socket.url).not.toContain("token");
    expect(onResync).toHaveBeenCalledTimes(1);
    expect(onMessage).toHaveBeenCalledTimes(1);
    client.close();
  });
});
