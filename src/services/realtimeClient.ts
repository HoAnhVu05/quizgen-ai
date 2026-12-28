/**
 * QuizGen AI - Shared Realtime Event Client (Slack/Discord-style Gateway WebSocket)
 * Maintains ONE persistent WebSocket (/ws/events) per logged-in session with
 * heartbeat keepalive and exponential-backoff reconnect, eliminating 2s HTTP polling spam.
 */

import { resolveWsUrl } from './apiClient';
import { validateTrustedWsUrl } from '../utils/securitySanitizer';

export interface RealtimeEvent {
  type: string;
  payload?: Record<string, any>;
  targets?: string[] | null;
  actor?: string | null;
  ts?: number;
}

type EventListener = (event: RealtimeEvent) => void;
type StatusListener = (connected: boolean) => void;

class RealtimeClient {
  private ws: WebSocket | null = null;
  private email = '';
  private token: string | null = null;
  private intentionalClose = false;
  private reconnectDelayMs = 1000;
  private reconnectTimer: number | null = null;
  private heartbeatTimer: number | null = null;
  private eventListeners = new Set<EventListener>();
  private statusListeners = new Set<StatusListener>();
  private connected = false;
  private visibilityListenerAttached = false;
  private lastActivityAt = 0;
  private pongWatchdogTimer: number | null = null;

  public isConnected(): boolean {
    return this.connected && this.ws?.readyState === WebSocket.OPEN;
  }

  public connect(email: string, token?: string | null): void {
    const cleanEmail = (email || '').trim().toLowerCase();
    const cleanToken = token ? String(token).trim() : null;
    if (!cleanEmail) return;

    const alreadySameSocket =
      this.email === cleanEmail &&
      this.token === cleanToken &&
      this.ws &&
      (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING);
    if (alreadySameSocket) return;

    this.disconnect(false);
    this.email = cleanEmail;
    this.token = cleanToken;
    this.intentionalClose = false;
    this.ensureVisibilityListener();
    this.openSocket();
  }

  public disconnect(clearIdentity: boolean = true): void {
    this.intentionalClose = true;
    this.clearTimers();
    if (clearIdentity) {
      this.email = '';
      this.token = null;
    }
    this.setConnected(false);
    if (this.ws) {
      try {
        this.ws.onopen = null;
        this.ws.onmessage = null;
        this.ws.onerror = null;
        this.ws.onclose = null;
        this.ws.close();
      } catch (err) {
        console.warn('[realtimeClient] Failed to close WebSocket cleanly:', err);
      }
      this.ws = null;
    }
  }

  public subscribe(listener: EventListener): () => void {
    this.eventListeners.add(listener);
    return () => {
      this.eventListeners.delete(listener);
    };
  }

  public onStatusChange(listener: StatusListener): () => void {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  }

  private setConnected(next: boolean): void {
    if (this.connected === next) return;
    this.connected = next;
    this.statusListeners.forEach((cb) => {
      try {
        cb(next);
      } catch (err) {
        console.warn('[realtimeClient] Status listener threw an error:', err);
      }
    });
  }

  private clearTimers(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.heartbeatTimer !== null) {
      window.clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    if (this.pongWatchdogTimer !== null) {
      window.clearTimeout(this.pongWatchdogTimer);
      this.pongWatchdogTimer = null;
    }
  }

  private ensureVisibilityListener(): void {
    if (this.visibilityListenerAttached || typeof document === 'undefined') return;
    this.visibilityListenerAttached = true;
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState !== 'visible' || this.intentionalClose || !this.email) return;

      if (!this.isConnected() && (!this.ws || this.ws.readyState === WebSocket.CLOSED)) {
        this.reconnectDelayMs = 500;
        this.openSocket();
        return;
      }

      // Mobile browsers often keep half-open WebSocket state=OPEN after screen wake; verify with 2s ping/pong watchdog
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        const sentAt = Date.now();
        try {
          this.ws.send(JSON.stringify({ type: 'ping' }));
        } catch (err) {
          console.warn('[realtimeClient] Failed sending wake-up ping:', err);
          this.reconnectDelayMs = 500;
          this.openSocket();
          return;
        }
        if (this.pongWatchdogTimer !== null) window.clearTimeout(this.pongWatchdogTimer);
        this.pongWatchdogTimer = window.setTimeout(() => {
          this.pongWatchdogTimer = null;
          if (this.lastActivityAt < sentAt && !this.intentionalClose && this.email) {
            try {
              this.ws?.close();
            } catch (err) {
              console.warn('[realtimeClient] Failed closing stale half-open socket:', err);
            }
            this.reconnectDelayMs = 500;
            this.openSocket();
          }
        }, 2000);
      }
    });
  }

  private openSocket(): void {
    if (!this.email || this.intentionalClose) return;
    this.clearTimers();

    const params = new URLSearchParams({ email: this.email });
    if (this.token) {
      params.set('token', this.token);
    }
    const wsUrl = validateTrustedWsUrl(resolveWsUrl(`/ws/events?${params.toString()}`));

    try {
      const ws = new WebSocket(wsUrl);
      this.ws = ws;

      ws.onopen = () => {
        if (this.ws !== ws) return;
        this.reconnectDelayMs = 1000;
        this.setConnected(true);
        this.heartbeatTimer = window.setInterval(() => {
          if (this.ws === ws && ws.readyState === WebSocket.OPEN) {
            try {
              ws.send(JSON.stringify({ type: 'ping' }));
            } catch (err) {
              console.warn('[realtimeClient] Failed sending heartbeat ping:', err);
            }
          }
        }, 20000);
      };

      ws.onmessage = (msgEvent) => {
        this.lastActivityAt = Date.now();
        if (this.pongWatchdogTimer !== null) {
          window.clearTimeout(this.pongWatchdogTimer);
          this.pongWatchdogTimer = null;
        }
        try {
          const parsed: RealtimeEvent = JSON.parse(msgEvent.data);
          if (!parsed || !parsed.type || parsed.type === 'ping' || parsed.type === 'pong') {
            if (parsed?.type === 'ping' && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: 'pong' }));
            }
            return;
          }
          this.eventListeners.forEach((cb) => {
            try {
              cb(parsed);
            } catch (err) {
              console.warn('[realtimeClient] Event listener threw an error:', err);
            }
          });
        } catch (err) {
          console.warn('[realtimeClient] Failed to handle incoming WebSocket message:', err);
        }
      };

      ws.onerror = () => {
        // Reconnect handled cleanly in onclose
      };

      ws.onclose = () => {
        if (this.ws === ws) {
          this.ws = null;
        }
        this.clearTimers();
        this.setConnected(false);
        if (!this.intentionalClose && this.email) {
          const delay = this.reconnectDelayMs;
          this.reconnectDelayMs = Math.min(this.reconnectDelayMs * 2, 15000);
          this.reconnectTimer = window.setTimeout(() => {
            this.reconnectTimer = null;
            if (!this.intentionalClose && typeof document !== 'undefined' && document.visibilityState !== 'hidden') {
              this.openSocket();
            }
          }, delay);
        }
      };
    } catch (err) {
      console.warn('[realtimeClient] Failed to open WebSocket connection:', err);
      this.setConnected(false);
    }
  }
}

export const realtimeClient = new RealtimeClient();
export default realtimeClient;
