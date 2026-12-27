import apiClient, { API_BASE } from '../services/apiClient';
import { isQuantaReplayActive } from './quantaReplayState';

export interface UserPreferencesPayload {
  mutedGroups?: string[];
  pinnedGroups?: string[];
  showParticles?: boolean;
  visualMode?: boolean;
}

let hydratingPreferences = false;
let pendingPatch: UserPreferencesPayload = {};
let pushTimer: ReturnType<typeof setTimeout> | null = null;

export function isHydratingPreferences(): boolean {
  return hydratingPreferences;
}

function readStoredUserEmail(): string {
  try {
    const raw =
      (typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('quizgen_user') : null) ||
      (typeof localStorage !== 'undefined' ? localStorage.getItem('quizgen_user') : null);
    if (raw) {
      const parsed = JSON.parse(raw);
      return String(parsed?.email || '').trim().toLowerCase();
    }
  } catch {}
  return '';
}

function sanitizeStringList(list: unknown): string[] {
  if (!Array.isArray(list)) return [];
  return Array.from(new Set(list.map((x) => String(x || '').trim()).filter(Boolean)));
}

export async function hydrateUserPreferencesFromServer(): Promise<UserPreferencesPayload | null> {
  if (!apiClient.getAccessToken() || isQuantaReplayActive()) {
    return null;
  }

  try {
    const res = await apiClient.fetch(`${API_BASE}/auth/preferences`, {
      method: 'GET',
      headers: { 'X-Quanta-Silent': '1' },
    });
    if (!res || !res.ok) return null;

    const raw = await res.json().catch(() => null);
    if (!raw || typeof raw !== 'object') return null;

    const normalized: UserPreferencesPayload = {};
    if (Array.isArray(raw.mutedGroups)) normalized.mutedGroups = sanitizeStringList(raw.mutedGroups);
    if (Array.isArray(raw.pinnedGroups)) normalized.pinnedGroups = sanitizeStringList(raw.pinnedGroups);
    if (typeof raw.showParticles === 'boolean') normalized.showParticles = raw.showParticles;
    if (typeof raw.visualMode === 'boolean') normalized.visualMode = raw.visualMode;

    hydratingPreferences = true;
    try {
      const email = readStoredUserEmail();
      if (email && typeof localStorage !== 'undefined') {
        if (normalized.mutedGroups) {
          localStorage.setItem(`quizgen_muted_${email}`, JSON.stringify(normalized.mutedGroups));
        }
        if (normalized.pinnedGroups) {
          localStorage.setItem(`quizgen_pinned_${email}`, JSON.stringify(normalized.pinnedGroups));
        }
      }
      if (typeof normalized.showParticles === 'boolean') {
        if (typeof localStorage !== 'undefined') {
          localStorage.setItem('quizgen_show_particles', String(normalized.showParticles));
        }
        if (typeof window !== 'undefined') {
          window.dispatchEvent(
            new CustomEvent('quanta:set-particles', {
              detail: { enabled: normalized.showParticles, fromHydration: true },
            })
          );
        }
      }
      if (typeof normalized.visualMode === 'boolean' && typeof window !== 'undefined') {
        window.dispatchEvent(
          new CustomEvent('quanta:hydrate-visual-mode', {
            detail: { visualMode: normalized.visualMode },
          })
        );
      }
    } finally {
      hydratingPreferences = false;
    }

    return normalized;
  } catch {
    return null;
  }
}

export function pushUserPreferencesToServer(patch: UserPreferencesPayload): void {
  if (hydratingPreferences || isQuantaReplayActive() || !apiClient.getAccessToken()) {
    return;
  }

  pendingPatch = { ...pendingPatch, ...patch };
  if (pushTimer !== null) {
    clearTimeout(pushTimer);
  }
  pushTimer = setTimeout(() => {
    const payload = pendingPatch;
    pendingPatch = {};
    pushTimer = null;

    if (
      hydratingPreferences ||
      isQuantaReplayActive() ||
      !apiClient.getAccessToken() ||
      Object.keys(payload).length === 0
    ) {
      return;
    }

    try {
      void apiClient
        .fetch(`${API_BASE}/auth/preferences`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json', 'X-Quanta-Silent': '1' },
          body: JSON.stringify(payload),
        })
        .catch(() => {});
    } catch {
      // Silent fallback for offline/test environments
    }
  }, 180);
}
