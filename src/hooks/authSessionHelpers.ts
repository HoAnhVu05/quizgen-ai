import { UserProfile, UserRole } from '../types';
import { isMockAuthAllowedClient } from '../services/apiClient';
import { sanitizeStorageProfile } from '../utils/safeStorageValue';

export const INACTIVITY_TIMEOUT_MS = 12 * 60 * 60 * 1000;

export const getInitialAuthSession = (): { user: UserProfile | null; isAuth: boolean; wasExpired: boolean } => {
  try {
    const now = Date.now();
    const isRemembered = localStorage.getItem('quizgen_remember_me') === 'true';
    const sessionUserStr = sessionStorage.getItem('quizgen_user');
    const sessionToken = sessionStorage.getItem('quizgen_token') || sessionStorage.getItem('quizgen_auth_token');
    if (sessionUserStr && sessionToken) {
      if (!isMockAuthAllowedClient() && sessionToken.startsWith('mock-jwt-')) {
        sessionStorage.clear();
        return { user: null, isAuth: false, wasExpired: true };
      }
      const lastActive = parseInt(sessionStorage.getItem('quizgen_last_active') || String(now), 10);
      if (now - lastActive > INACTIVITY_TIMEOUT_MS) {
        sessionStorage.clear();
        return { user: null, isAuth: false, wasExpired: true };
      }
      sessionStorage.setItem('quizgen_last_active', now.toString());
      return { user: sanitizeStorageProfile<UserProfile>(JSON.parse(sessionUserStr)), isAuth: true, wasExpired: false };
    }
    if (isRemembered) {
      const localUserStr = localStorage.getItem('quizgen_user');
      const localToken = localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token');
      if (localUserStr && localToken) {
        if (!isMockAuthAllowedClient() && localToken.startsWith('mock-jwt-')) {
          ['quizgen_token', 'quizgen_auth_token', 'quizgen_refresh_token', 'quizgen_user', 'quizgen_remember_me', 'quizgen_last_active'].forEach((k) => localStorage.removeItem(k));
          return { user: null, isAuth: false, wasExpired: true };
        }
        const lastActive = parseInt(localStorage.getItem('quizgen_last_active') || '0', 10);
        if (now - lastActive > INACTIVITY_TIMEOUT_MS) {
          ['quizgen_token', 'quizgen_auth_token', 'quizgen_user', 'quizgen_remember_me', 'quizgen_last_active'].forEach((k) => localStorage.removeItem(k));
          return { user: null, isAuth: false, wasExpired: true };
        }
        localStorage.setItem('quizgen_last_active', now.toString());
        sessionStorage.setItem('quizgen_last_active', now.toString());
        return { user: sanitizeStorageProfile<UserProfile>(JSON.parse(localUserStr)), isAuth: true, wasExpired: false };
      }
    }
    return { user: null, isAuth: false, wasExpired: false };
  } catch {
    return { user: null, isAuth: false, wasExpired: false };
  }
};

export const sanitizeProfileText = (val: unknown, maxLen = 160): string =>
  typeof val === 'string' ? val.replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, maxLen) : '';

export const sanitizeAvatarUri = (val: unknown): string => {
  if (typeof val !== 'string') return '';
  const t = val.trim();
  if (!t) return '';
  if (/^https?:\/\//i.test(t) || t.startsWith('/') || /^data:image\/(?:png|jpeg|jpg|webp|gif);base64,[a-z0-9+/=]+$/i.test(t)) return t;
  return '';
};

export const roleLabelOf = (role: UserRole): string =>
  role === 'head_of_department' ? 'Trưởng bộ môn' : role === 'admin' ? 'Quản trị Hệ thống' : role === 'student' ? 'Học sinh / Sinh viên' : 'Giảng viên';

export function consumeStartupUrlParams(normalizeAscii: (raw: string, maxLen: number) => string): { kind: 'study' | 'qgroup'; code: string } | null {
  try {
    const url = new URL(window.location.href);
    const rawDoc = url.searchParams.get('openDoc');
    if (rawDoc) {
      const clean = normalizeAscii(rawDoc.trim(), 128);
      if (clean) sessionStorage.setItem('quizgen_pending_open_doc_id', clean);
      url.searchParams.delete('openDoc');
      window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
    }
    const joinStudy = url.searchParams.get('joinStudyGroup');
    const joinQ = url.searchParams.get('joinGroup');
    if (joinStudy || joinQ) {
      return { kind: joinStudy ? 'study' : 'qgroup', code: (joinStudy || joinQ || '').trim() };
    }
  } catch {}
  return null;
}
