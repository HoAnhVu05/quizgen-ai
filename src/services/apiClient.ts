/**
 * QuizGen AI - Centralized HTTP & Authentication Client
 * - Tự động đính kèm Bearer Access Token vào mọi yêu cầu
 * - Tự động phát hiện lỗi 401 (Token Expired) và kích hoạt Auto Token Refresh
 * - Cơ chế Mutex Queue ngăn chặn spam nhiều lượt refresh khi có các yêu cầu đồng thời
 * - Đồng bộ phiên đăng nhập đa vai trò (Lecturer, Head of Department, Admin)
 */

import { classifyEndpointIncidentSource, quantaRecoveryBus } from './quantaRecoveryBus';
import { validateTrustedApiInput } from '../utils/securitySanitizer';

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

  // Data URI base64, Blob URL hoặc URL đầy đủ
  if (
    trimmed.startsWith('data:') ||
    trimmed.startsWith('blob:') ||
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://')
  ) {
    return trimmed;
  }

  // Loại bỏ các tiền tố trùng lặp /api/v1 hoặc api/v1 ở đầu chuỗi rawUrl
  let cleanPath = trimmed.replace(/^\/?api\/v1\/?/, '');

  // Nếu chuỗi chỉ là tên tệp (vd: tb-055_p13_img1.jpeg) không có dấu gạch chéo
  if (!cleanPath.includes('/')) {
    cleanPath = `documents/images/${cleanPath}`;
  }

  // Lấy base URL từ môi trường hoặc fallback về /api/v1
  const rawBase = ((import.meta as any).env?.VITE_API_BASE_URL || '/api/v1').trim();
  const baseNormalized = rawBase.replace(/\/+$/, '');

  // Tránh nối lặp /api/v1 nếu base đã có /api/v1 và cleanPath cũng bắt đầu bằng api/v1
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

class ApiClient {
  private isRefreshing = false;
  private refreshPromise: Promise<string | null> | null = null;
  private onAuthExpiredListeners: Array<() => void> = [];
  private lastRevokeTime = 0;
  private lastRefreshSuccessAt = 0;
  private pendingRequests = 0;
  private activeEndpoints: Set<string> = new Set();

  public getPendingRequestCount(): number {
    return this.pendingRequests;
  }

  public getActiveEndpoints(): string[] {
    return Array.from(this.activeEndpoints);
  }

  public getAccessToken(): string | null {
    try {
      return (
        sessionStorage.getItem('quizgen_auth_token') ||
        sessionStorage.getItem('quizgen_token') ||
        localStorage.getItem('quizgen_auth_token') ||
        localStorage.getItem('quizgen_token')
      );
    } catch {
      return null;
    }
  }

  public getRefreshToken(): string | null {
    try {
      return (
        sessionStorage.getItem('quizgen_refresh_token') ||
        localStorage.getItem('quizgen_refresh_token')
      );
    } catch {
      return null;
    }
  }

  public setTokens(accessToken: string, refreshToken?: string | null, persistLocal = true): void {
    try {
      if (accessToken) {
        sessionStorage.setItem('quizgen_auth_token', accessToken);
        sessionStorage.setItem('quizgen_token', accessToken);
        if (persistLocal) {
          localStorage.setItem('quizgen_auth_token', accessToken);
          localStorage.setItem('quizgen_token', accessToken);
        }
      }
      if (refreshToken) {
        sessionStorage.setItem('quizgen_refresh_token', refreshToken);
        if (persistLocal) {
          localStorage.setItem('quizgen_refresh_token', refreshToken);
        }
      }
      if (accessToken && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quizgen:auth-tokens-updated'));
      }
    } catch (e) {
      console.warn('[API Client] Không thể lưu token:', e);
    }
  }

  public clearAuth(): void {
    try {
      localStorage.removeItem('quizgen_auth_token');
      localStorage.removeItem('quizgen_token');
      localStorage.removeItem('quizgen_refresh_token');
      localStorage.removeItem('quizgen_user');
      localStorage.removeItem('quizgen_remember_me');
      localStorage.removeItem('quizgen_last_active');
      sessionStorage.clear();
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quizgen:auth-cleared'));
      }
    } catch (e) {
      console.warn('[API Client] Không thể xóa phiên đăng nhập:', e);
    }
  }

  public async revokeOtherSessions(): Promise<{ status: string; revoked_count: number; message: string }> {
    const refreshToken = this.getRefreshToken();
    const res = await this.fetch(`${API_BASE}/auth/revoke-other-sessions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken || '' }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Không thể đăng xuất các thiết bị khác.');
    }
    return await res.json();
  }

  public onAuthExpired(callback: () => void): () => void {
    this.onAuthExpiredListeners.push(callback);
    return () => {
      this.onAuthExpiredListeners = this.onAuthExpiredListeners.filter((cb) => cb !== callback);
    };
  }

  public notifyAuthRevoked(detail?: string): void {
    const now = Date.now();
    // Chặn bắn liên tiếp nhiều thông báo thu hồi phiên trùng lặp trong vòng 3 giây
    if (now - this.lastRevokeTime < 3000) return;
    this.lastRevokeTime = now;

    this.clearAuth();
    this.onAuthExpiredListeners.forEach((cb) => {
      try {
        cb();
      } catch (err) {
        console.error('[API Client] Lỗi khi kích hoạt callback đăng xuất:', err);
      }
    });

    if (typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent('quizgen:auth-revoked', {
          detail: detail || 'Phiên làm việc đã bị thu hồi do tài khoản không còn tồn tại trên hệ thống.',
        })
      );
    }
  }

  private notifyAuthExpired(): void {
    const now = Date.now();
    if (now - this.lastRevokeTime < 3000) return;
    this.lastRevokeTime = now;

    this.clearAuth();
    this.onAuthExpiredListeners.forEach((cb) => {
      try {
        cb();
      } catch (err) {
        console.error('[API Client] Lỗi khi kích hoạt callback đăng xuất:', err);
      }
    });

    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quizgen:auth-expired'));
    }
  }

  /**
   * Tái cấp token tự động với cơ chế Singleton Promise (Mutex Queue)
   */
  public async refreshAccessToken(): Promise<string | null> {
    const currentToken = this.getAccessToken();
    // 1. Chỉ tự gia hạn token mock ở localhost dev; trên Production phải đăng nhập lại bằng JWT thật
    if (currentToken && currentToken.startsWith('mock-jwt-')) {
      if (!isMockAuthAllowedClient()) {
        this.notifyAuthRevoked('Phiên đăng nhập tạm (mock token) không hợp lệ trên Production. Vui lòng đăng nhập lại.');
        return null;
      }
      let role = 'lecturer';
      try {
        const u = JSON.parse(localStorage.getItem('quizgen_user') || '{}');
        if (u && u.role) role = u.role;
      } catch {}
      const refreshedAccess = `mock-jwt-access-${role}-${Date.now()}`;
      const refreshedRefresh = `mock-jwt-refresh-${role}-${Date.now()}`;
      this.setTokens(refreshedAccess, refreshedRefresh);
      return refreshedAccess;
    }

    const refreshToken = this.getRefreshToken();
    const hasSavedUser = () =>
      typeof window !== 'undefined' &&
      Boolean(localStorage.getItem('quizgen_user') || sessionStorage.getItem('quizgen_user'));

    if (!refreshToken || refreshToken.startsWith('mock-jwt-')) {
      return null;
    }

    if (this.isRefreshing && this.refreshPromise) {
      return this.refreshPromise;
    }

    this.isRefreshing = true;
    this.refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${refreshToken}`,
          },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });

        if (res.ok) {
          const data: TokenPayload = await res.json();
          if (data.access_token) {
            const shouldPersistLocal =
              sessionStorage.getItem('quizgen_remember_me') !== 'false' &&
              localStorage.getItem('quizgen_remember_me') === 'true';
            this.setTokens(data.access_token, data.refresh_token || refreshToken, shouldPersistLocal);
            if (data.user) {
              const currentSaved = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
              const prev = currentSaved ? JSON.parse(currentSaved) : {};
              const merged = JSON.stringify({ ...prev, ...data.user });
              if (sessionStorage.getItem('quizgen_user')) sessionStorage.setItem('quizgen_user', merged);
              if (shouldPersistLocal && localStorage.getItem('quizgen_user')) {
                localStorage.setItem('quizgen_user', merged);
              }
            }
            this.lastRefreshSuccessAt = Date.now();
            return data.access_token;
          }
        }

        // Nếu tab khác vừa rotate refresh token thành công trong lúc request này chạy -> dùng token mới từ storage
        const latestToken = this.getAccessToken();
        if (latestToken && latestToken !== currentToken && !latestToken.startsWith('mock-jwt-')) {
          return latestToken;
        }

        // Nếu server xác nhận phiên bị thu hồi hoặc refresh token không hợp lệ (401/403) -> đăng xuất ngay
        if (res.status === 401 || res.status === 403) {
          let revokeReason = 'Phiên đăng nhập trên thiết bị này đã hết hạn hoặc bị đăng xuất từ xa.';
          try {
            const errJson = await res.json();
            if (errJson?.detail) revokeReason = String(errJson.detail);
          } catch {}
          this.notifyAuthRevoked(revokeReason);
          return null;
        }

        // Nếu máy chủ tạm gián đoạn (5xx) nhưng còn user cục bộ -> giữ phiên chờ hồi phục
        if (hasSavedUser()) {
          console.warn('[API Client] Tái cấp token thất bại tạm thời, duy trì phiên làm việc hiện tại.');
          return null;
        }

        this.notifyAuthExpired();
        return null;
      } catch (err) {
        console.warn('[API Client] Lỗi kết nối khi làm mới token:', err);
        return null;
      } finally {
        this.isRefreshing = false;
        this.refreshPromise = null;
      }
    })();

    return this.refreshPromise;
  }

  /**
   * Wrapper chính cho Fetch có tự động đính kèm JWT và Auto Refresh khi gặp 401
   */
  public async fetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    const urlStr = typeof input === 'string' ? input : input.toString();
    const isAuthEndpoint = urlStr.includes('/auth/login') || urlStr.includes('/auth/refresh');

    const headers = new Headers(init?.headers || {});
    const isSilentQuanta = headers.get('X-Quanta-Silent') === '1';
    if (isSilentQuanta) {
      headers.delete('X-Quanta-Silent');
    }
    const token = this.getAccessToken();

    if (!isAuthEndpoint && token && token.startsWith('mock-jwt-') && !isMockAuthAllowedClient()) {
      this.notifyAuthRevoked('Phiên đăng nhập cũ (mock token) bị vô hiệu hóa ở môi trường Production. Vui lòng đăng nhập lại.');
      return new Response(
        JSON.stringify({ detail: 'Mock token bị vô hiệu hóa ở môi trường Production.' }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (token && !headers.has('Authorization') && !isAuthEndpoint) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const sentAuthHeader = headers.get('Authorization') || '';

    try {
      const userStr = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
      if (userStr) {
        const u = JSON.parse(userStr);
        if (u?.email && !headers.has('X-User-Email')) {
          headers.set('X-User-Email', u.email);
        }
        if (u?.id && !headers.has('X-User-Id')) {
          headers.set('X-User-Id', u.id);
        }
        if (u?.role && !headers.has('X-User-Role')) {
          headers.set('X-User-Role', u.role);
        }
      }
    } catch {}

    const modifiedInit: RequestInit = {
      ...init,
      headers,
    };

    const reqMethod = (modifiedInit.method || init?.method || 'GET').toUpperCase();
    const isCopilotChatStream = urlStr.includes('/ai/chat');
    if (!isCopilotChatStream) {
      this.pendingRequests += 1;
      this.activeEndpoints.add(urlStr.split('?')[0]);
    }
    const safeFetchInput = validateTrustedApiInput(input);
    let res: Response;
    try {
      res = await fetch(safeFetchInput, modifiedInit);
    } catch (networkError: any) {
      const cleanEp = urlStr.split('?')[0];
      const incSource = classifyEndpointIncidentSource(cleanEp, reqMethod);
      if (!isSilentQuanta && incSource && networkError?.name !== 'AbortError') {
        quantaRecoveryBus.reportIncident({
          source: incSource,
          operationLabel: `Kết nối tới ${cleanEp}`,
          endpoint: cleanEp,
          errorMessage: networkError?.message || 'Lỗi kết nối mạng tới máy chủ.',
        });
      }
      throw networkError;
    } finally {
      if (!isCopilotChatStream) {
        this.pendingRequests = Math.max(0, this.pendingRequests - 1);
        this.activeEndpoints.delete(urlStr.split('?')[0]);
      }
    }

    // Nếu vượt hạn mức Token AI của gói (HTTP 429 TOKEN_QUOTA_EXCEEDED)
    if (res.status === 429) {
      try {
        const cloned = res.clone();
        const data = await cloned.json();
        const quotaInfo =
          data?.detail && typeof data.detail === 'object' ? data.detail : data;
        if (quotaInfo?.code === 'TOKEN_QUOTA_EXCEEDED' && typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('quizgen:token-quota-exceeded', { detail: quotaInfo }));
        }
      } catch {}
    }

    // Nếu tài khoản bị khóa (HTTP 403 Forbidden)
    if (res.status === 403 && !isAuthEndpoint) {
      try {
        const cloned = res.clone();
        const data = await cloned.json();
        const msg = data?.detail || '';
        if (
          typeof msg === 'string' &&
          (msg.includes('bị tạm khóa') || msg.includes('bị khóa') || msg.includes('khóa vĩnh viễn'))
        ) {
          this.clearAuth();
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new CustomEvent('quizgen:account-locked', { detail: msg }));
          }
        }
      } catch {}
    }

    // Nếu gặp 401 Unauthorized và không phải endpoint đăng nhập/làm mới
    if (res.status === 401 && !isAuthEndpoint) {
      try {
        const cloned = res.clone();
        const data = await cloned.json();
        const msg = String(data?.detail || '');
        if (
          msg.includes('ACCOUNT_REVOKED') ||
          msg.includes('SESSION_REVOKED') ||
          msg.includes('bị đăng xuất từ xa') ||
          msg.includes('đã bị thu hồi') ||
          msg.includes('không còn tồn tại') ||
          msg.includes('đã bị xóa') ||
          msg.toLowerCase().includes('mock token')
        ) {
          this.notifyAuthRevoked(msg);
          return res;
        }
      } catch {}

      if (Date.now() - this.lastRefreshSuccessAt < 5000) {
        const latestAccess = this.getAccessToken();
        if (latestAccess && `Bearer ${latestAccess}` !== sentAuthHeader) {
          const retryHeaders = new Headers(init?.headers || {});
          retryHeaders.set('Authorization', `Bearer ${latestAccess}`);
          return await fetch(safeFetchInput, { ...init, headers: retryHeaders });
        }
        return res;
      }

      const newToken = await this.refreshAccessToken();
      if (newToken) {
        // Thử lại yêu cầu ban đầu với Access Token vừa tái cấp (xây dựng lại URL an toàn theo origin cho phép)
        const retryHeaders = new Headers(init?.headers || {});
        retryHeaders.set('Authorization', `Bearer ${newToken}`);
        const retryInit: RequestInit = {
          ...init,
          headers: retryHeaders,
        };
        const baseOrigin =
          typeof window !== 'undefined' ? window.location.origin : 'https://quizgenai.hoanhvu.id.vn';
        return await fetch(safeFetchInput, retryInit);
      } else {
        // Chỉ thu hồi phiên nếu người dùng không còn dữ liệu tài khoản cục bộ hợp lệ
        const hasSavedUser =
          typeof window !== 'undefined' &&
          Boolean(localStorage.getItem('quizgen_user') || sessionStorage.getItem('quizgen_user'));
        if (!hasSavedUser) {
          this.notifyAuthRevoked();
        }
      }
    }

    if (res.status >= 400 && res.status !== 401 && !isAuthEndpoint && !isSilentQuanta) {
      const cleanEp = urlStr.split('?')[0];
      const incSource = classifyEndpointIncidentSource(cleanEp, reqMethod);
      const statusFallbackMap: Record<number, string> = {
        502: `502 Bad Gateway — dịch vụ đích tạm gián đoạn tại ${cleanEp}`,
        503: `503 Service Unavailable — máy chủ tạm quá tải tại ${cleanEp}`,
        504: `504 Gateway Timeout — máy chủ phản hồi quá lâu tại ${cleanEp}`,
      };
      let detailMsg = statusFallbackMap[res.status] || `${res.status} ${res.statusText || ''}`.trim();
      let detailCode = '';
      try {
        const clonedErr = res.clone();
        const errJson = await clonedErr.json();
        if (errJson?.detail && typeof errJson.detail === 'object') {
          detailCode = String(errJson.detail.code || '');
          detailMsg = String(errJson.detail.message || errJson.detail.error || detailMsg);
        } else if (errJson?.detail) {
          detailMsg = String(errJson.detail);
        } else if (errJson?.message) {
          detailMsg = String(errJson.message);
        }
      } catch {}

      const isTokenQuota429 = res.status === 429 && detailCode === 'TOKEN_QUOTA_EXCEEDED';

      if (isTokenQuota429) {
        // TokenQuotaExceededModal handles quota exhaustion cleanly without triggering redundant AI calls
      } else if (incSource) {
        quantaRecoveryBus.reportIncident({
          source: incSource,
          operationLabel: `Tác vụ ${cleanEp}`,
          endpoint: cleanEp,
          httpStatus: res.status,
          errorMessage: detailMsg,
        });
      }
    }

    return res;
  }

  private async throwHttpError(res: Response): Promise<never> {
    let detail = res.statusText || '';
    try {
      const payload = await res.clone().json();
      if (typeof payload?.detail === 'string' && payload.detail.trim()) {
        detail = payload.detail.trim();
      } else if (typeof payload?.message === 'string' && payload.message.trim()) {
        detail = payload.message.trim();
      }
    } catch {}
    throw new Error(detail ? `HTTP ${res.status}: ${detail}` : `HTTP ${res.status}`);
  }

  public resolveEndpointUrl(endpoint: string): string {
    const trimmed = String(endpoint || '').trim();
    if (/^https?:\/\//i.test(trimmed)) {
      return trimmed;
    }
    const base = API_BASE.replace(/\/+$/, '');
    const ep = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
    if (
      (base && (ep === base || ep.startsWith(`${base}/`))) ||
      ep === '/api/v1' ||
      ep.startsWith('/api/v1/')
    ) {
      return ep;
    }
    return `${base}${ep}`;
  }

  public async get<T = any>(endpoint: string, init?: RequestInit): Promise<T> {
    const url = this.resolveEndpointUrl(endpoint);
    const res = await this.fetch(url, { ...init, method: 'GET' });
    if (!res.ok) {
      await this.throwHttpError(res);
    }
    return (await res.json()) as T;
  }

  public async post<T = any>(endpoint: string, body?: any, init?: RequestInit): Promise<T> {
    const url = this.resolveEndpointUrl(endpoint);
    const headers = new Headers(init?.headers || {});
    if (body && !(body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const res = await this.fetch(url, {
      ...init,
      method: 'POST',
      headers,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });

    if (!res.ok) {
      await this.throwHttpError(res);
    }
    return (await res.json()) as T;
  }

  public async patch<T = any>(endpoint: string, body?: any, init?: RequestInit): Promise<T> {
    const url = this.resolveEndpointUrl(endpoint);
    const headers = new Headers(init?.headers || {});
    if (body && !(body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const res = await this.fetch(url, {
      ...init,
      method: 'PATCH',
      headers,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });

    if (!res.ok) {
      await this.throwHttpError(res);
    }
    return (await res.json()) as T;
  }

  public async delete<T = any>(endpoint: string, init?: RequestInit): Promise<T> {
    const url = this.resolveEndpointUrl(endpoint);
    const res = await this.fetch(url, { ...init, method: 'DELETE' });
    if (!res.ok) {
      await this.throwHttpError(res);
    }
    return (await res.json()) as T;
  }

  /**
   * Tải FormData lên máy chủ bằng XMLHttpRequest để theo dõi tiến độ thực tế (0-100%),
   * tự động gắn JWT/headers và tự refresh token 1 lần nếu gặp 401.
   */
  public async uploadWithProgress(
    endpoint: string,
    formData: FormData,
    onProgress?: (percent: number) => void
  ): Promise<Response> {
    const rawUrl = this.resolveEndpointUrl(endpoint);
    const safeUrl = validateTrustedApiInput(rawUrl);
    if (typeof safeUrl !== 'string') {
      throw new Error('URL tải tệp không hợp lệ.');
    }

    const executeXhr = (bearerToken: string | null): Promise<Response> =>
      new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', safeUrl, true);
        if (bearerToken) {
          xhr.setRequestHeader('Authorization', `Bearer ${bearerToken}`);
        }
        try {
          const userStr = localStorage.getItem('quizgen_user') || sessionStorage.getItem('quizgen_user');
          if (userStr) {
            const u = JSON.parse(userStr);
            if (u?.email) xhr.setRequestHeader('X-User-Email', u.email);
            if (u?.id) xhr.setRequestHeader('X-User-Id', u.id);
            if (u?.role) xhr.setRequestHeader('X-User-Role', u.role);
          }
        } catch {}

        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable && ev.total > 0) {
            const pct = Math.min(95, Math.max(1, Math.round((ev.loaded / ev.total) * 95)));
            onProgress?.(pct);
          }
        };

        xhr.onload = () => {
          onProgress?.(100);
          const contentType = xhr.getResponseHeader('content-type') || 'application/json';
          resolve(
            new Response(xhr.responseText || '', {
              status: xhr.status || 500,
              statusText: xhr.statusText || '',
              headers: { 'Content-Type': contentType },
            })
          );
        };
        xhr.onerror = () => reject(new Error('Lỗi kết nối mạng khi tải tệp lên máy chủ.'));
        xhr.ontimeout = () => reject(new Error('Quá thời gian tải tệp lên máy chủ.'));
        xhr.timeout = 240000;
        xhr.send(formData);
      });

    let token = this.getAccessToken();
    if (token && token.startsWith('mock-jwt-') && !isMockAuthAllowedClient()) {
      this.notifyAuthRevoked('Phiên đăng nhập cũ (mock token) bị vô hiệu hóa ở môi trường Production. Vui lòng đăng nhập lại.');
      return new Response(
        JSON.stringify({ detail: 'Mock token bị vô hiệu hóa ở môi trường Production.' }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    }

    let res = await executeXhr(token);
    if (res.status === 401) {
      const refreshed = await this.refreshAccessToken();
      if (refreshed) {
        res = await executeXhr(refreshed);
      }
    }
    return res;
  }
}

export const apiClient = new ApiClient();
export default apiClient;

