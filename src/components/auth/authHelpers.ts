import React from 'react';
import { Award, GraduationCap, ShieldCheck } from 'lucide-react';
import { UserProfile, UserRole } from '../../types';
import apiClient, { isMockAuthAllowedClient } from '../../services/apiClient';
import { saveUserAvatarSync } from '../../utils/avatarHelper';
import { sanitizeTokenString, sanitizeUserProfileForStorage } from '../../utils/securitySanitizer';
import { normalizeAllowlistedAscii, serializeSafeStorageObject } from '../../utils/safeStorageValue';

export const GOOGLE_GSI_SRC = 'https://accounts.google.com/gsi/client';
export const FORGOT_PW_STORAGE_KEY = 'quizgen_forgot_password_session';
export const DEFAULT_GOOGLE_CLIENT_ID = '708161334303-c6jbro8vtddica1cl37ob718q67tlbd4.apps.googleusercontent.com';
export const MAX_FAILED_ATTEMPTS = 5;
export const LOCKOUT_DURATION_SECONDS = 60;
export const LOGIN_LOCKOUT_STORAGE_KEY = 'quizgen_login_lockout_v1';

export type StoredLockoutEntry = { lockoutUntilMs: number; failedAttempts: number };

export interface RoleConfig {
  id: UserRole;
  title: string;
  badge: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  accentColor: string;
  glowColor: string;
  borderActive: string;
  bgActive: string;
  badgeClass: string;
  defaultEmail: string;
  defaultPass: string;
  defaultName: string;
  defaultTitle: string;
  defaultDept: string;
}

export const ROLES: RoleConfig[] = [
  {
    id: 'lecturer',
    title: 'Giảng viên',
    badge: 'Soạn thảo & Sinh đề AI',
    description: 'Tải giáo trình, cấu hình ma trận Bloom và sinh câu hỏi trắc nghiệm chuẩn giáo trình',
    icon: GraduationCap,
    accentColor: 'from-[#008689] to-[#1d999d]',
    glowColor: 'rgba(0, 134, 137, 0.14)',
    borderActive: 'border-[#008689] ring-2 ring-[#008689]/20',
    bgActive: 'bg-[#e0f7fa]/60',
    badgeClass: 'bg-[#e0f7fa] text-[#008689] border-[#008689]/30',
    defaultEmail: '',
    defaultPass: '',
    defaultName: 'Giảng viên UTH',
    defaultTitle: 'ThS.',
    defaultDept: 'Khoa Công nghệ Thông tin',
  },
  {
    id: 'head_of_department',
    title: 'Trưởng bộ môn',
    badge: 'Kiểm duyệt & Thẩm định',
    description: 'Phê duyệt đề thi, kiểm soát chất lượng ngân hàng câu hỏi và chỉ tiêu',
    icon: Award,
    accentColor: 'from-indigo-600 to-[#008689]',
    glowColor: 'rgba(79, 70, 229, 0.14)',
    borderActive: 'border-indigo-500 ring-2 ring-indigo-500/20',
    bgActive: 'bg-indigo-50/80',
    badgeClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    defaultEmail: '',
    defaultPass: '',
    defaultName: 'Trưởng bộ môn UTH',
    defaultTitle: 'PGS. TS.',
    defaultDept: 'Bộ môn Hệ thống Thông tin',
  },
  {
    id: 'admin',
    title: 'Quản trị Hệ thống',
    badge: 'Quản trị toàn hệ thống',
    description: 'Quản lý hạn mức Token AI, kiểm toán đề thi, logs và tài khoản',
    icon: ShieldCheck,
    accentColor: 'from-[#da1c2d] to-rose-700',
    glowColor: 'rgba(218, 28, 45, 0.14)',
    borderActive: 'border-[#da1c2d] ring-2 ring-[#da1c2d]/20',
    bgActive: 'bg-rose-50/80',
    badgeClass: 'bg-rose-50 text-[#da1c2d] border-rose-200',
    defaultEmail: 'quizgen.ai.team@gmail.com',
    defaultPass: '',
    defaultName: 'Ban Quản trị QuizGen AI',
    defaultTitle: 'Admin',
    defaultDept: 'Ban Quản trị Hệ thống QuizGen AI',
  },
];

export const loadSavedForgotSession = () => {
  try {
    const raw = sessionStorage.getItem(FORGOT_PW_STORAGE_KEY) || localStorage.getItem(FORGOT_PW_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.expiresAt && Date.now() < parsed.expiresAt) {
      return parsed;
    }
  } catch {}
  return null;
};

export const clearSavedForgotSession = () => {
  try {
    sessionStorage.removeItem(FORGOT_PW_STORAGE_KEY);
    localStorage.removeItem(FORGOT_PW_STORAGE_KEY);
  } catch {}
};

export const isValidGoogleClientId = (clientId: string): boolean => {
  const trimmed = clientId.trim();
  return trimmed.length > 20 && !/\s/.test(trimmed) && trimmed.endsWith('.apps.googleusercontent.com');
};

export const loadGoogleIdentityServices = (): Promise<void> => {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) {
      resolve();
      return;
    }
    const existingScript = document.querySelector(`script[src="${GOOGLE_GSI_SRC}"]`) as HTMLScriptElement | null;
    if (existingScript) {
      const startedAt = Date.now();
      const pollTimer = window.setInterval(() => {
        if (window.google?.accounts?.oauth2) {
          window.clearInterval(pollTimer);
          resolve();
        } else if (Date.now() - startedAt > 8000) {
          window.clearInterval(pollTimer);
          reject(new Error('Không thể tải thư viện xác thực từ Google (accounts.google.com/gsi/client).'));
        }
      }, 100);
      return;
    }
    const script = document.createElement('script');
    script.src = GOOGLE_GSI_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => {
      if (window.google?.accounts?.oauth2) {
        resolve();
      } else {
        reject(new Error('Google Identity Services đã tải nhưng thiếu module OAuth 2.0.'));
      }
    };
    script.onerror = () => {
      reject(new Error('Không thể kết nối tới Google Identity Services (accounts.google.com).'));
    };
    document.head.appendChild(script);
  });
};

export const appendSecurityAuditLog = (
  actorEmail: string,
  action: string,
  detail: string,
  severity: 'info' | 'warning' | 'critical'
) => {
  try {
    const existing = JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]');
    existing.unshift({
      id: `audit-${Date.now()}-${window.crypto.randomUUID().slice(0, 8)}`,
      timestamp: new Date().toLocaleString('vi-VN'),
      actorEmail,
      action,
      detail,
      severity,
      ipAddress: '127.0.0.1 (Browser Client)',
    });
    localStorage.setItem('quizgen_security_audit_logs', JSON.stringify(existing.slice(0, 100)));
  } catch {
    // Ignore storage error
  }
};

export const readStoredLockoutMap = (): Record<string, StoredLockoutEntry> => {
  try {
    const raw = sessionStorage.getItem(LOGIN_LOCKOUT_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
};

export const writeStoredLockoutEntry = (normalizedEmail: string, entry: StoredLockoutEntry | null) => {
  if (!normalizedEmail) return;
  try {
    const map = readStoredLockoutMap();
    if (!entry || (entry.lockoutUntilMs <= Date.now() && entry.failedAttempts <= 0)) {
      delete map[normalizedEmail];
    } else {
      map[normalizedEmail] = entry;
    }
    sessionStorage.setItem(LOGIN_LOCKOUT_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // Ignore storage error
  }
};

export const mapBackendUserToProfile = (
  u: Record<string, any>,
  fallback: Partial<UserProfile> & { email: string; role: UserRole; roleLabel: string }
): UserProfile => ({
  id: u.id || fallback.id || `usr-${Date.now()}`,
  fullName: fallback.fullName || u.full_name || u.fullName || fallback.email.split('@')[0],
  email: fallback.email,
  academicTitle: fallback.academicTitle ?? u.academic_title ?? u.academicTitle ?? '',
  staffId: u.staff_id || u.staffId || fallback.staffId || '',
  academicPosition: u.academic_position || u.academicPosition || fallback.academicPosition || '',
  department: fallback.department || u.department || u.faculty || '',
  faculty: fallback.faculty || u.faculty || u.department || '',
  university: fallback.university ?? u.university ?? '',
  phoneNumber: u.phone_number || u.phoneNumber || fallback.phoneNumber || '',
  officeRoom: u.office_room || u.officeRoom || fallback.officeRoom || '',
  primarySubjects: u.primary_subjects || u.primarySubjects || fallback.primarySubjects || '',
  researchInterests: u.research_interests || u.researchInterests || fallback.researchInterests || '',
  bio: u.bio || fallback.bio || '',
  role: fallback.role,
  roleLabel: fallback.roleLabel,
  status: u.status || fallback.status || 'active',
  avatarUrl: u.avatar_url ?? u.avatarUrl ?? fallback.avatarUrl ?? '',
  authProvider: u.auth_provider || u.authProvider || fallback.authProvider,
  planTier: u.plan_tier ? String(u.plan_tier).toUpperCase() : fallback.planTier,
});

export const saveUserSession = (user: UserProfile, token: string, remember: boolean, refreshToken?: string) => {
  const now = Date.now().toString();
  const safeToken = normalizeAllowlistedAscii(sanitizeTokenString(token), 4096);
  const safeUser = sanitizeUserProfileForStorage(user);
  const safeUserJson = serializeSafeStorageObject(safeUser as unknown as Record<string, unknown>);
  sessionStorage.setItem('quizgen_last_active', now);
  const existingRefresh =
    normalizeAllowlistedAscii(sanitizeTokenString(refreshToken), 4096) ||
    normalizeAllowlistedAscii(sanitizeTokenString(apiClient.getRefreshToken()), 4096) ||
    (isMockAuthAllowedClient()
      ? `mock-jwt-refresh-${safeUser.role || 'lecturer'}-${safeUser.id || 'usr'}-${Date.now()}`
      : '');
  apiClient.setTokens(safeToken, existingRefresh || null, remember);

  sessionStorage.setItem('quizgen_token', safeToken);
  sessionStorage.setItem('quizgen_auth_token', safeToken);
  sessionStorage.setItem('quizgen_user', safeUserJson);
  sessionStorage.setItem('quizgen_remember_me', remember ? 'true' : 'false');

  if (remember) {
    localStorage.setItem('quizgen_token', safeToken);
    localStorage.setItem('quizgen_auth_token', safeToken);
    localStorage.setItem('quizgen_user', safeUserJson);
    localStorage.setItem('quizgen_remember_me', 'true');
    localStorage.setItem('quizgen_last_active', now);
  } else {
    localStorage.removeItem('quizgen_token');
    localStorage.removeItem('quizgen_auth_token');
    localStorage.removeItem('quizgen_refresh_token');
    localStorage.removeItem('quizgen_user');
    localStorage.removeItem('quizgen_remember_me');
    localStorage.removeItem('quizgen_last_active');
  }
  if (safeUser.avatarUrl && safeUser.email) {
    saveUserAvatarSync(safeUser.email, safeUser.avatarUrl);
  }
};
