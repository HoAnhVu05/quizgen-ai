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
    let mutated = false;
    const openStudy = (url.searchParams.get('openStudyGroup') || '').trim();
    if (openStudy) {
      sessionStorage.setItem('quizgen_pending_study_group_id', openStudy);
      url.searchParams.delete('openStudyGroup');
      url.searchParams.delete('openAssignment');
      mutated = true;
    }
    const rawDoc = url.searchParams.get('openDoc');
    if (rawDoc) {
      const clean = normalizeAscii(rawDoc.trim(), 128);
      if (clean) sessionStorage.setItem('quizgen_pending_open_doc_id', clean);
      url.searchParams.delete('openDoc');
      mutated = true;
    }
    if (mutated) window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
    const joinStudy = url.searchParams.get('joinStudyGroup');
    const joinQ = url.searchParams.get('joinGroup');
    if (joinStudy || joinQ) {
      return { kind: joinStudy ? 'study' : 'qgroup', code: (joinStudy || joinQ || '').trim() };
    }
  } catch {}
  return null;
}

export function syncUpdatedProfileToLocalCaches(updatedUser: UserProfile, serializedUser: string): void {
  try {
    let localMatchesEmail = false;
    const existingLocalRaw = localStorage.getItem('quizgen_user');
    if (existingLocalRaw) {
      const existingLocal = JSON.parse(existingLocalRaw);
      localMatchesEmail = String(existingLocal?.email || '').trim().toLowerCase() === String(updatedUser.email || '').trim().toLowerCase();
    }
    if (localMatchesEmail || (localStorage.getItem('quizgen_remember_me') === 'true' && sessionStorage.getItem('quizgen_remember_me') !== 'false')) {
      localStorage.setItem('quizgen_user', serializedUser);
    }
    if (!updatedUser.email) return;
    const rawProfiles = localStorage.getItem('quizgen_google_profiles') || '{}';
    const parsedProfiles = JSON.parse(rawProfiles);
    const profiles = parsedProfiles && typeof parsedProfiles === 'object' && !Array.isArray(parsedProfiles) ? parsedProfiles : {};
    const emailKey = sanitizeProfileText(updatedUser.email.toLowerCase(), 160);
    if (!emailKey) return;
    profiles[emailKey] = {
      fullName: updatedUser.fullName, academicTitle: updatedUser.academicTitle || '', staffId: updatedUser.staffId || '',
      academicPosition: updatedUser.academicPosition || '', department: updatedUser.department || '', faculty: updatedUser.faculty || '',
      university: updatedUser.university || '', phoneNumber: updatedUser.phoneNumber || '', officeRoom: updatedUser.officeRoom || '',
      primarySubjects: updatedUser.primarySubjects || '', researchInterests: updatedUser.researchInterests || '',
      bio: updatedUser.bio || '', avatarUrl: updatedUser.avatarUrl || '',
    };
    localStorage.setItem('quizgen_google_profiles', JSON.stringify(profiles));
  } catch {}
}

export function buildProfileChangeParts(prev: UserProfile, next: UserProfile, isAvatarChanged: boolean): string[] {
  const parts: string[] = [];
  if (next.fullName !== prev.fullName || (next.academicTitle || '') !== (prev.academicTitle || '')) {
    parts.push(`họ tên (${next.academicTitle ? next.academicTitle + ' ' : ''}${next.fullName})`);
  }
  if ((next.staffId || '') !== (prev.staffId || '')) parts.push('mã giảng viên');
  if ((next.phoneNumber || '') !== (prev.phoneNumber || '')) parts.push('số điện thoại');
  if ((next.officeRoom || '') !== (prev.officeRoom || '')) parts.push('phòng làm việc');
  if ((next.faculty || '') !== (prev.faculty || '') || (next.department || '') !== (prev.department || '')) parts.push('khoa / bộ môn');
  if ((next.primarySubjects || '') !== (prev.primarySubjects || '') || (next.researchInterests || '') !== (prev.researchInterests || '') || (next.bio || '') !== (prev.bio || '')) parts.push('thông tin giảng dạy & nghiên cứu');
  if (isAvatarChanged) parts.push(next.avatarUrl ? 'ảnh đại diện' : 'ảnh mặc định');
  return parts;
}
