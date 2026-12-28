/**
 * QuizGen AI - Centralized HTTP & Authentication Client
 * - Tự động đính kèm Bearer Access Token vào mọi yêu cầu
 * - Tự động phát hiện lỗi 401 (Token Expired) và kích hoạt Auto Token Refresh
 * - Cơ chế Mutex Queue ngăn chặn spam nhiều lượt refresh khi có các yêu cầu đồng thời
 * - Đồng bộ phiên đăng nhập đa vai trò (Lecturer, Head of Department, Admin)
 */

import { classifyEndpointIncidentSource, quantaRecoveryBus } from './quantaRecoveryBus';
import { validateTrustedApiInput } from '../utils/securitySanitizer';
import {
  API_BASE,
  AUTH_SERVER_UNAVAILABLE_MSG,
  buildApiUrl,
  decodeJwtClaimsClient,
  decodeJwtEmailClient,
  formatAuthNetworkErrorMessage,
  isMockAuthAllowedClient,
  resolveApiUrl,
  resolveImageUrl,
  resolveWsUrl,
  type TokenPayload,
} from './apiClientUrlHelpers';
import { executeUploadWithProgress, resolveEndpointUrl, throwHttpError } from './apiClientTransport';
import { handleHttpStatusSideEffects, isRevoked401Message } from './apiClientResponseHandlers';
import {
  attachStoredUserHeaders,
  clearStoredAuth,
  getStoredAccessToken,
  getStoredRefreshToken,
  storeAuthTokens,
} from './apiClientAuthStorage';

export {
  API_BASE,
  AUTH_SERVER_UNAVAILABLE_MSG,
  buildApiUrl,
  decodeJwtClaimsClient,
  decodeJwtEmailClient,
  formatAuthNetworkErrorMessage,
  isMockAuthAllowedClient,
  resolveApiUrl,
  resolveImageUrl,
  resolveWsUrl,
  type TokenPayload,
};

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
    return getStoredAccessToken();
  }

  public getRefreshToken(): string | null {
    return getStoredRefreshToken();
  }

  public setTokens(accessToken: string, refreshToken?: string | null, persistLocal = true): void {
    storeAuthTokens(accessToken, refreshToken, persistLocal);
  }

  public clearAuth(): void {
    clearStoredAuth();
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

  public async refreshAccessToken(): Promise<string | null> {
    const currentToken = this.getAccessToken();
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

        const latestToken = this.getAccessToken();
        if (latestToken && latestToken !== currentToken && !latestToken.startsWith('mock-jwt-')) {
          return latestToken;
        }

        if (res.status === 401 || res.status === 403) {
          let revokeReason = 'Phiên đăng nhập trên thiết bị này đã hết hạn hoặc bị đăng xuất từ xa.';
          try {
            const errJson = await res.json();
            if (errJson?.detail) revokeReason = String(errJson.detail);
          } catch {}
          this.notifyAuthRevoked(revokeReason);
          return null;
        }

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

    attachStoredUserHeaders(headers);

    const modifiedInit: RequestInit = { ...init, headers };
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

    if (res.status === 401 && !isAuthEndpoint) {
      const revokeMsg = await isRevoked401Message(res);
      if (revokeMsg) {
        this.notifyAuthRevoked(revokeMsg);
        return res;
      }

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
        const retryHeaders = new Headers(init?.headers || {});
        retryHeaders.set('Authorization', `Bearer ${newToken}`);
        return await fetch(safeFetchInput, { ...init, headers: retryHeaders });
      }
      const hasSavedUser =
        typeof window !== 'undefined' &&
        Boolean(localStorage.getItem('quizgen_user') || sessionStorage.getItem('quizgen_user'));
      if (!hasSavedUser) {
        this.notifyAuthRevoked();
      }
      return res;
    }

    await handleHttpStatusSideEffects(res, urlStr, reqMethod, isAuthEndpoint, isSilentQuanta, () => this.clearAuth());
    return res;
  }

  public resolveEndpointUrl(endpoint: string): string {
    return resolveEndpointUrl(endpoint);
  }

  public async get<T = any>(endpoint: string, init?: RequestInit): Promise<T> {
    const res = await this.fetch(this.resolveEndpointUrl(endpoint), { ...init, method: 'GET' });
    if (!res.ok) await throwHttpError(res);
    return (await res.json()) as T;
  }

  public async post<T = any>(endpoint: string, body?: any, init?: RequestInit): Promise<T> {
    const headers = new Headers(init?.headers || {});
    if (body && !(body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    const res = await this.fetch(this.resolveEndpointUrl(endpoint), {
      ...init,
      method: 'POST',
      headers,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) await throwHttpError(res);
    return (await res.json()) as T;
  }

  public async patch<T = any>(endpoint: string, body?: any, init?: RequestInit): Promise<T> {
    const headers = new Headers(init?.headers || {});
    if (body && !(body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    const res = await this.fetch(this.resolveEndpointUrl(endpoint), {
      ...init,
      method: 'PATCH',
      headers,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) await throwHttpError(res);
    return (await res.json()) as T;
  }

  public async delete<T = any>(endpoint: string, init?: RequestInit): Promise<T> {
    const res = await this.fetch(this.resolveEndpointUrl(endpoint), { ...init, method: 'DELETE' });
    if (!res.ok) await throwHttpError(res);
    return (await res.json()) as T;
  }

  public async uploadWithProgress(
    endpoint: string,
    formData: FormData,
    onProgress?: (percent: number) => void
  ): Promise<Response> {
    return executeUploadWithProgress(
      endpoint,
      formData,
      {
        getAccessToken: () => this.getAccessToken(),
        refreshAccessToken: () => this.refreshAccessToken(),
        notifyAuthRevoked: (detail) => this.notifyAuthRevoked(detail),
      },
      onProgress
    );
  }
}

export const apiClient = new ApiClient();
export default apiClient;
