import { useEffect, useState, useCallback, useRef } from 'react';
import apiClient, { API_BASE } from '../services/apiClient';

export interface FriendPresenceEntry {
  isOnline: boolean;
  lastActiveAt: string | null;
  hidden: boolean;
}

export type PresenceMap = Record<string, FriendPresenceEntry>;

const HEARTBEAT_INTERVAL_MS = 35_000;
const PRESENCE_POLL_MS = 35_000;

export async function sendOfflinePresence(): Promise<void> {
  const token = apiClient.getAccessToken();
  if (!token) return;
  try {
    await apiClient.fetch(`${API_BASE}/presence/offline`, {
      method: 'POST',
      headers: { 'X-Quanta-Silent': '1' },
    });
  } catch {
    // Best-effort offline signal on logout
  }
}

export function formatLastActiveLabel(entry?: FriendPresenceEntry | null): string {
  if (!entry || entry.hidden) return '';
  if (entry.isOnline) return 'Đang hoạt động';
  if (!entry.lastActiveAt) return 'Ngoại tuyến';
  const ts = Date.parse(entry.lastActiveAt);
  if (!Number.isFinite(ts)) return 'Ngoại tuyến';
  const diffMin = Math.floor((Date.now() - ts) / 60_000);
  if (diffMin < 1) return 'Vừa truy cập';
  if (diffMin < 60) return `Hoạt động ${diffMin} phút trước`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `Hoạt động ${diffHours} giờ trước`;
  const diffDays = Math.floor(diffHours / 24);
  return `Hoạt động ${diffDays} ngày trước`;
}

export function usePresenceHeartbeat(enabled: boolean): void {
  useEffect(() => {
    if (!enabled) return;
    const sendBeat = () => {
      if (document.visibilityState === 'hidden') return;
      if (!apiClient.getAccessToken()) return;
      void apiClient
        .fetch(`${API_BASE}/presence/heartbeat`, {
          method: 'POST',
          headers: { 'X-Quanta-Silent': '1' },
        })
        .catch(() => {});
    };

    sendBeat();
    const timer = window.setInterval(sendBeat, HEARTBEAT_INTERVAL_MS);
    const onVis = () => {
      if (document.visibilityState === 'visible') sendBeat();
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [enabled]);
}

export function useFriendsPresence(enabled: boolean, friendEmails: string[]): PresenceMap {
  const [presenceMap, setPresenceMap] = useState<PresenceMap>({});
  const key = friendEmails
    .map((e) => e.trim().toLowerCase())
    .filter(Boolean)
    .sort((a, b) => a.localeCompare(b))
    .join(',');
  const keyRef = useRef(key);
  keyRef.current = key;

  const fetchPresence = useCallback(async () => {
    if (!enabled || !apiClient.getAccessToken()) return;
    try {
      const url = new URL(`${API_BASE}/presence/friends`, window.location.origin);
      if (keyRef.current) {
        url.searchParams.set('emails', keyRef.current);
      }
      const res = await apiClient.fetch(url.toString(), {
        headers: { 'X-Quanta-Silent': '1' },
      });
      if (!res.ok) return;
      const data = await res.json().catch(() => null);
      if (data?.presence && typeof data.presence === 'object') {
        setPresenceMap(data.presence as PresenceMap);
      }
    } catch {
      // Presence polling is non-blocking
    }
  }, [enabled]);

  useEffect(() => {
    if (!enabled) {
      setPresenceMap({});
      return;
    }
    void fetchPresence();
    const timer = window.setInterval(() => void fetchPresence(), PRESENCE_POLL_MS);
    return () => window.clearInterval(timer);
  }, [enabled, key, fetchPresence]);

  return presenceMap;
}
