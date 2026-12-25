// Quản lý cấu hình chuông thông báo & Ghim hội thoại độc lập theo từng tài khoản (Per-User Preferences)
// Tránh việc tài khoản A thao tác làm ảnh hưởng hoặc xung đột với tài khoản B.

import { pushUserPreferencesToServer } from './userPreferencesSync';

export const isGroupMuted = (groupId?: string, userEmail?: string): boolean => {
  if (!userEmail || !groupId) return false;
  try {
    const key = `quizgen_muted_${userEmail.trim().toLowerCase()}`;
    const raw = localStorage.getItem(key);
    if (!raw) return false;
    const list = JSON.parse(raw);
    return Array.isArray(list) && list.includes(groupId);
  } catch {
    return false;
  }
};

export const setGroupMuted = (
  groupId: string,
  muted: boolean,
  userEmail?: string
): { changed: boolean; isMuted: boolean } => {
  if (!userEmail || !groupId) return { changed: false, isMuted: false };
  try {
    const key = `quizgen_muted_${userEmail.trim().toLowerCase()}`;
    const raw = localStorage.getItem(key);
    let list: string[] = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(list)) list = [];

    const wasMuted = list.includes(groupId);
    if (muted) {
      if (!wasMuted) list.push(groupId);
    } else {
      list = list.filter((id) => id !== groupId);
    }

    const changed = wasMuted !== muted;
    localStorage.setItem(key, JSON.stringify(list));
    window.dispatchEvent(
      new CustomEvent('quizgen:mute-toggled', { detail: { groupId, isNowMuted: muted } })
    );
    if (changed) {
      pushUserPreferencesToServer({ mutedGroups: list });
    }
    return { changed, isMuted: muted };
  } catch {
    return { changed: false, isMuted: false };
  }
};

export const toggleGroupMute = (groupId: string, userEmail?: string): boolean => {
  if (!userEmail || !groupId) return false;
  const currentlyMuted = isGroupMuted(groupId, userEmail);
  return setGroupMuted(groupId, !currentlyMuted, userEmail).isMuted;
};

export const isConversationPinned = (
  groupId?: string,
  userEmail?: string,
  remotePinnedBy?: string[]
): boolean => {
  if (!userEmail || !groupId) return false;
  const cleanEmail = userEmail.trim().toLowerCase();
  try {
    const key = `quizgen_pinned_${cleanEmail}`;
    const raw = localStorage.getItem(key);
    if (raw) {
      const list = JSON.parse(raw);
      if (Array.isArray(list)) {
        return list.includes(groupId);
      }
    }
  } catch {}
  if (Array.isArray(remotePinnedBy)) {
    return remotePinnedBy.some((e) => e.trim().toLowerCase() === cleanEmail);
  }
  return false;
};

export const setConversationPinned = (
  groupId: string,
  pinned: boolean,
  userEmail?: string,
  currentRemotePinnedBy?: string[]
): { changed: boolean; isPinned: boolean } => {
  if (!userEmail || !groupId) return { changed: false, isPinned: false };
  const cleanEmail = userEmail.trim().toLowerCase();
  try {
    const key = `quizgen_pinned_${cleanEmail}`;
    const raw = localStorage.getItem(key);
    let list: string[] = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(list)) list = [];

    // Nếu chưa từng lưu localStorage nhưng remote đã ghim, seed vào list
    if (
      !raw &&
      Array.isArray(currentRemotePinnedBy) &&
      currentRemotePinnedBy.some((e) => e.trim().toLowerCase() === cleanEmail)
    ) {
      list.push(groupId);
    }

    const wasPinned = list.includes(groupId);
    if (pinned) {
      list = Array.from(new Set([...list, groupId]));
    } else {
      list = list.filter((id) => id !== groupId);
    }

    const changed = wasPinned !== pinned;
    localStorage.setItem(key, JSON.stringify(list));
    window.dispatchEvent(
      new CustomEvent('quizgen:pin-toggled', { detail: { groupId, isNowPinned: pinned } })
    );
    if (changed) {
      pushUserPreferencesToServer({ pinnedGroups: list });
    }
    return { changed, isPinned: pinned };
  } catch {
    return { changed: false, isPinned: false };
  }
};

export const toggleConversationPin = (
  groupId: string,
  userEmail?: string,
  currentRemotePinnedBy?: string[]
): boolean => {
  if (!userEmail || !groupId) return false;
  const currentlyPinned = isConversationPinned(groupId, userEmail, currentRemotePinnedBy);
  return setConversationPinned(groupId, !currentlyPinned, userEmail, currentRemotePinnedBy).isPinned;
};

export const hydrateNotificationPrefsFromServer = (
  mutedGroups?: unknown,
  pinnedGroups?: unknown,
  email?: string
): void => {
  let cleanEmail = String(email || '').trim().toLowerCase();
  if (!cleanEmail) {
    try {
      const rawUser =
        (typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('quizgen_user') : null) ||
        (typeof localStorage !== 'undefined' ? localStorage.getItem('quizgen_user') : null);
      if (rawUser) {
        cleanEmail = String(JSON.parse(rawUser)?.email || '').trim().toLowerCase();
      }
    } catch {}
  }
  if (!cleanEmail || typeof localStorage === 'undefined') return;

  try {
    let updated = false;
    if (Array.isArray(mutedGroups)) {
      const cleanMuted = Array.from(new Set(mutedGroups.map((x) => String(x || '').trim()).filter(Boolean)));
      localStorage.setItem(`quizgen_muted_${cleanEmail}`, JSON.stringify(cleanMuted));
      updated = true;
    }
    if (Array.isArray(pinnedGroups)) {
      const cleanPinned = Array.from(new Set(pinnedGroups.map((x) => String(x || '').trim()).filter(Boolean)));
      localStorage.setItem(`quizgen_pinned_${cleanEmail}`, JSON.stringify(cleanPinned));
      updated = true;
    }
    if (updated && typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quanta:qgroup-sync', { detail: { action: 'prefs_hydrated' } }));
    }
  } catch {}
};

