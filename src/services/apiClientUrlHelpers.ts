/**
 * Pure URL, JWT & network error helpers extracted from `apiClient.ts`.
 */

export interface TokenPayload {
  access_token: string;
  refresh_token?: string;
  token_type?: string;
  expires_in?: number;
  user?: any;
}

export const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';

/**
 * Chỉ cho phép mock-jwt-* khi chạy dev trên localhost/127.0.0.1.
 * Trên môi trường Production (Cloudflare/Azure VM), ALLOW_MOCK_AUTH luôn bị tắt ở Gateway.
 */
export function isMockAuthAllowedClient(): boolean {
  if (typeof window === 'undefined') return false;
  const host = String(window.location?.hostname || '').toLowerCase();
  return host === 'localhost' || host === '127.0.0.1';
}

export const AUTH_SERVER_UNAVAILABLE_MSG =
  'Máy chủ xác thực hiện không phản hồi hoặc đang bảo trì. Vui lòng thử lại sau giây lát.';

/**
 * Chuẩn hóa lỗi mạng thô từ trình duyệt ("Failed to fetch", HTTP 5xx/530 Cloudflare...)
 * thành thông báo tiếng Việt thân thiện cho người dùng màn hình đăng nhập.
 */
export function formatAuthNetworkErrorMessage(
  rawMessage?: string,
  fallback = AUTH_SERVER_UNAVAILABLE_MSG
): string {
  const clean = String(rawMessage || '').trim();
  if (!clean) return fallback;
  if (
    /^(?:failed to fetch|load failed|networkerror|network request failed|the internet connection appears to be offline|http\s*5\d{2})$/i.test(clean) ||
    /failed to fetch|err_connection|econnrefused|networkerror when attempting to fetch|timeout|http\s*(?:500|502|503|504|530)/i.test(clean)
  ) {
    return AUTH_SERVER_UNAVAILABLE_MSG;
  }
  return clean;
}

/**
 * Chuẩn hóa URL API đầy đủ theo VITE_API_BASE_URL (hỗ trợ cả Same-Origin '/api/v1'
 * lẫn Subdomain Cloudflare/Azure như 'https://api.quizgenai.hoanhvu.id.vn/api/v1').
 */
export function resolveApiUrl(path: string, baseOverride?: string): string {
  const clean = (path || '').trim();
  const envBase =
    (globalThis as any).process?.env?.VITE_API_BASE_URL ||
    (import.meta as any).env?.VITE_API_BASE_URL ||
    '/api/v1';
  const rawBase = String(baseOverride ?? envBase).trim().replace(/\/+$/, '');
  if (!clean) return rawBase || API_BASE.replace(/\/+$/, '');
  if (
    clean.startsWith('http://') ||
    clean.startsWith('https://') ||
    clean.startsWith('blob:') ||
    clean.startsWith('data:')
  ) {
    return clean;
  }

  if (clean.startsWith('/api/v1/')) {
    return `${rawBase}/${clean.slice(8)}`;
  }
  if (clean === '/api/v1') {
    return rawBase;
  }
  return `${rawBase}/${clean.replace(/^\/+/, '')}`;
}

/**
 * Dựng URL API hoàn chỉnh kèm query params (an toàn cho cả Same-Origin '/api/v1'
 * lẫn Cross-Origin 'https://api-quizgenai...'; tuyệt đối không cắt .pathname).
 */
export function buildApiUrl(
  path: string,
  params?: Record<string, string | number | boolean | null | undefined>,
  baseOverride?: string
): string {
  const resolved = resolveApiUrl(path, baseOverride);
  const fallbackOrigin =
    typeof window !== 'undefined' && window.location?.origin
      ? window.location.origin
      : 'http://localhost';
  const url = new URL(resolved, fallbackOrigin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && String(value) !== '') {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

/**
 * Chuẩn hóa URL WebSocket theo VITE_API_BASE_URL (tự chuyển http->ws, https->wss).
 */
export function resolveWsUrl(wsPath: string): string {
  const cleanPath = wsPath.startsWith('/') ? wsPath : `/${wsPath}`;
  const rawBase = ((import.meta as any).env?.VITE_API_BASE_URL || '').trim();
  if (rawBase.startsWith('http://') || rawBase.startsWith('https://')) {
    const parsed = new URL(rawBase);
    const proto = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${parsed.host}${cleanPath}`;
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}${cleanPath}`;
}

/**
 * Chuẩn hóa URL hình ảnh an toàn tuyệt đối, loại trừ hoàn toàn lỗi nối chuỗi kép /api/v1/api/v1
 * Hỗ trợ Data URI base64, Blob URL, HTTP/HTTPS bên ngoài và đường dẫn nội bộ (/documents/images/...)
 */
export function resolveImageUrl(rawUrl?: string | null): string {
  if (!rawUrl || typeof rawUrl !== 'string') return '';
  const trimmed = rawUrl.trim();
  if (!trimmed) return '';

  if (
    trimmed.startsWith('data:') ||
    trimmed.startsWith('blob:') ||
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://')
  ) {
    return trimmed;
  }

  let cleanPath = trimmed.replace(/^\/?api\/v1\/?/, '');
  if (!cleanPath.includes('/')) {
    cleanPath = `documents/images/${cleanPath}`;
  }

  const rawBase = ((import.meta as any).env?.VITE_API_BASE_URL || '/api/v1').trim();
  const baseNormalized = rawBase.replace(/\/+$/, '');
  if (cleanPath.startsWith('api/v1/')) {
    cleanPath = cleanPath.substring(7);
  }

  return `${baseNormalized}/${cleanPath.replace(/^\/+/, '')}`;
}

export function decodeJwtClaimsClient(rawToken?: string | null): Record<string, any> | null {
  try {
    const clean = String(rawToken || '').trim();
    if (!clean || clean.startsWith('mock-jwt-')) return null;
    const parts = clean.split('.');
    if (parts.length !== 3) return null;
    const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const pad = '='.repeat((4 - (b64.length % 4)) % 4);
    const jsonStr = atob(b64 + pad);
    const payload = JSON.parse(jsonStr);
    return payload && typeof payload === 'object' ? payload : null;
  } catch {
    return null;
  }
}

export function decodeJwtEmailClient(rawToken?: string | null): string {
  const payload = decodeJwtClaimsClient(rawToken);
  return String(payload?.sub || payload?.email || '').trim().toLowerCase();
}
