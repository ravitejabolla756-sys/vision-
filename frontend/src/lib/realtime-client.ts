import type { RealtimeMessage } from "@/types/domain";

export type RealtimeClientOptions = {
  onMessage: (message: RealtimeMessage) => void;
  onResync: () => void;
  onStatus?: (
    status: "connecting" | "connected" | "disconnected" | "failed",
  ) => void;
  wsUrl?: string;
};

const DEFAULT_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function defaultWsUrl(): string {
  const configured = process.env.NEXT_PUBLIC_WS_URL;
  if (configured) {
    return configured;
  }
  const url = new URL(DEFAULT_API_BASE_URL);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = "/api/v1/ws/events";
  url.search = "";
  return url.toString();
}

function parseMessage(value: string): RealtimeMessage | null {
  const parsed = JSON.parse(value) as unknown;
  if (!parsed || typeof parsed !== "object") {
    return null;
  }
  const candidate = parsed as Partial<RealtimeMessage>;
  if (
    candidate.version !== 1 ||
    typeof candidate.message_id !== "string" ||
    typeof candidate.type !== "string" ||
    typeof candidate.occurred_at !== "string" ||
    !candidate.payload ||
    typeof candidate.payload !== "object"
  ) {
    return null;
  }
  return candidate as RealtimeMessage;
}

export class RealtimeClient {
  private socket: WebSocket | null = null;
  private closedByUser = false;
  private attempts = 0;
  private reconnectTimer: number | null = null;
  private heartbeatTimer: number | null = null;
  private readonly seen = new Set<string>();
  private readonly options: RealtimeClientOptions;

  constructor(options: RealtimeClientOptions) {
    this.options = options;
  }

  connect(): void {
    if (this.socket || this.closedByUser) {
      return;
    }
    this.options.onStatus?.("connecting");
    const socket = new WebSocket(this.options.wsUrl ?? defaultWsUrl());
    this.socket = socket;

    socket.addEventListener("open", () => {
      this.attempts = 0;
      this.options.onStatus?.("connected");
    });
    socket.addEventListener("message", (event) => {
      if (typeof event.data !== "string") {
        return;
      }
      const message = parseMessage(event.data);
      if (!message || this.seen.has(message.message_id)) {
        return;
      }
      this.seen.add(message.message_id);
      if (this.seen.size > 500) {
        this.seen.clear();
      }
      if (
        (message.type === "connection.ready" ||
          message.type === "system.heartbeat") &&
        message.payload.resync_required === true
      ) {
        this.options.onResync();
      }
      this.options.onMessage(message);
    });
    socket.addEventListener("close", () => {
      this.socket = null;
      this.options.onStatus?.("disconnected");
      this.scheduleReconnect();
    });
    socket.addEventListener("error", () => {
      this.options.onStatus?.("failed");
    });
    this.heartbeatTimer = window.setInterval(() => {
      if (this.socket?.readyState === WebSocket.OPEN) {
        this.socket.send(JSON.stringify({ type: "client.pong" }));
      }
    }, 25000);
  }

  close(): void {
    this.closedByUser = true;
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.heartbeatTimer !== null) {
      window.clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    this.socket?.close();
    this.socket = null;
  }

  private scheduleReconnect(): void {
    if (this.closedByUser || this.reconnectTimer !== null) {
      return;
    }
    this.attempts += 1;
    if (this.attempts > 8) {
      this.options.onStatus?.("failed");
      return;
    }
    const base = Math.min(30000, 1000 * 2 ** (this.attempts - 1));
    const jitter = Math.floor(Math.random() * 500);
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, base + jitter);
  }
}
