import DOMPurify from 'dompurify';
import type { UserProfile } from '../types';

/**
 * Shared client-side security sanitizers & origin validators (Phase 1/2 hardening).
 */

export function sanitizeStorageText(val: unknown, maxLen = 200): string {
  if (typeof val !== 'string') return '';
  const cleaned = DOMPurify.sanitize(val, { ALLOWED_TAGS: [], ALLOWED_ATTR: [] });
  return cleaned.replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, maxLen);
}

export function safeSerializeForStorage(payload: unknown): string {
  return DOMPurify.sanitize(JSON.stringify(payload), { ALLOWED_TAGS: [], ALLOWED_ATTR: [] });
}

export function sanitizeAvatarUri(val: unknown): string {
  if (typeof val !== 'string') return '';
  const trimmed = DOMPurify.sanitize(val.trim(), { ALLOWED_TAGS: [], ALLOWED_ATTR: [] }).trim();
  if (!trimmed) return '';
  if (
    /^https?:\/\//i.test(trimmed) ||
    trimmed.startsWith('/') ||
    /^data:image\/(?:png|jpeg|jpg|webp|gif);base64,[a-z0-9+/=]+$/i.test(trimmed)
  ) {
    return trimmed;
  }
  return '';
}

export function sanitizeTokenString(token: unknown): string {
  if (typeof token !== 'string') return '';
  const trimmed = token.trim();
  if (/^[A-Za-z0-9._~+/=-]{1,4096}$/.test(trimmed)) {
    return DOMPurify.sanitize(trimmed, { ALLOWED_TAGS: [], ALLOWED_ATTR: [] });
  }
  return DOMPurify.sanitize(trimmed.replace(/[\u0000-\u0020\u007f<>"'`]/g, '').slice(0, 4096), {
    ALLOWED_TAGS: [],
    ALLOWED_ATTR: [],
  });
}

export function sanitizeDeviceId(deviceId: unknown): string {
  if (typeof deviceId !== 'string') return '';
  const cleaned = deviceId.replace(/[^a-zA-Z0-9._:@/-]/g, '').slice(0, 256);
  return /^[a-zA-Z0-9._:@/-]+$/.test(cleaned)
    ? DOMPurify.sanitize(cleaned, { ALLOWED_TAGS: [], ALLOWED_ATTR: [] })
    : '';
}

export function sanitizeUserProfileForStorage(user: UserProfile): UserProfile {
  return {
    id: sanitizeStorageText(user.id, 128),
    email: sanitizeStorageText(user.email, 160).toLowerCase(),
    fullName: sanitizeStorageText(user.fullName, 120) || 'Giảng viên',
    role: user.role === 'admin' || user.role === 'head_of_department' ? user.role : 'lecturer',
    roleLabel: user.roleLabel ? sanitizeStorageText(user.roleLabel, 80) : undefined,
    academicTitle: user.academicTitle ? sanitizeStorageText(user.academicTitle, 60) : undefined,
    staffId: user.staffId ? sanitizeStorageText(user.staffId, 60) : undefined,
    academicPosition: user.academicPosition ? sanitizeStorageText(user.academicPosition, 120) : undefined,
    university: user.university ? sanitizeStorageText(user.university, 200) : undefined,
    faculty: user.faculty ? sanitizeStorageText(user.faculty, 160) : undefined,
    department: user.department ? sanitizeStorageText(user.department, 160) : undefined,
    phoneNumber: user.phoneNumber ? sanitizeStorageText(user.phoneNumber, 32) : undefined,
    officeRoom: user.officeRoom ? sanitizeStorageText(user.officeRoom, 80) : undefined,
    primarySubjects: user.primarySubjects ? sanitizeStorageText(user.primarySubjects, 240) : undefined,
    researchInterests: user.researchInterests ? sanitizeStorageText(user.researchInterests, 300) : undefined,
    bio: user.bio ? sanitizeStorageText(user.bio, 500) : undefined,
    avatarUrl: sanitizeAvatarUri(user.avatarUrl),
    status: user.status === 'locked' || user.status === 'deleted' ? user.status : 'active',
    planTier: user.planTier ? sanitizeStorageText(user.planTier, 40) : undefined,
    planExpiresAt: user.planExpiresAt ? sanitizeStorageText(user.planExpiresAt, 64) : undefined,
    createdAt: user.createdAt ? sanitizeStorageText(user.createdAt, 64) : undefined,
  };
}

function getAllowedBackendHosts(): Set<string> {
  const hosts = new Set<string>();
  if (typeof window !== 'undefined' && window.location?.host) {
    hosts.add(window.location.host.toLowerCase());
  }
  const rawBase = String((import.meta as any).env?.VITE_API_BASE_URL || '').trim();
  if (rawBase.startsWith('http://') || rawBase.startsWith('https://')) {
    try {
      hosts.add(new URL(rawBase).host.toLowerCase());
    } catch {}
  }
  return hosts;
}

export function validateTrustedWsUrl(rawUrl: string): string {
  const parsed = new URL(rawUrl, typeof window !== 'undefined' ? window.location.href : 'https://localhost');
  if (parsed.protocol !== 'ws:' && parsed.protocol !== 'wss:') {
    throw new Error(`Untrusted WebSocket protocol: ${parsed.protocol}`);
  }
  const allowedHosts = getAllowedBackendHosts();
  if (allowedHosts.size > 0 && !allowedHosts.has(parsed.host.toLowerCase())) {
    throw new Error(`Untrusted WebSocket host: ${parsed.host}`);
  }
  return parsed.toString();
}

export function validateTrustedApiInput(input: RequestInfo | URL): RequestInfo | URL {
  if (typeof input !== 'string' && !(input instanceof URL)) {
    return input;
  }
  const raw = typeof input === 'string' ? input.trim() : input.toString();
  if (raw.startsWith('/')) {
    return raw;
  }
  const parsed = new URL(raw);
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`Untrusted API protocol: ${parsed.protocol}`);
  }
  const allowedHosts = getAllowedBackendHosts();
  if (allowedHosts.size > 0 && !allowedHosts.has(parsed.host.toLowerCase())) {
    throw new Error(`Untrusted API host: ${parsed.host}`);
  }
  return parsed.toString();
}
