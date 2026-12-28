import { validateTrustedApiInput } from '../utils/securitySanitizer';
import { API_BASE, isMockAuthAllowedClient } from './apiClientUrlHelpers';

export async function throwHttpError(res: Response): Promise<never> {
  let detail = res.statusText || '';
  try {
    const payload = await res.clone().json();
    if (typeof payload?.detail === 'string' && payload.detail.trim()) {
      detail = payload.detail.trim();
    } else if (typeof payload?.message === 'string' && payload.message.trim()) {
      detail = payload.message.trim();
    }
  } catch (err) {
    console.warn('[apiClientTransport] Failed to parse HTTP error body:', err);
  }
  throw new Error(detail ? `HTTP ${res.status}: ${detail}` : `HTTP ${res.status}`);
}

export function resolveEndpointUrl(endpoint: string): string {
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

export async function executeUploadWithProgress(
  endpoint: string,
  formData: FormData,
  deps: {
    getAccessToken: () => string | null;
    refreshAccessToken: () => Promise<string | null>;
    notifyAuthRevoked: (detail?: string) => void;
  },
  onProgress?: (percent: number) => void
): Promise<Response> {
  const rawUrl = resolveEndpointUrl(endpoint);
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
      } catch (err) {
        console.warn('[apiClientTransport] Failed to read user identity headers from storage:', err);
      }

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

  let token = deps.getAccessToken();
  if (token && token.startsWith('mock-jwt-') && !isMockAuthAllowedClient()) {
    deps.notifyAuthRevoked('Phiên đăng nhập cũ (mock token) bị vô hiệu hóa ở môi trường Production. Vui lòng đăng nhập lại.');
    return new Response(
      JSON.stringify({ detail: 'Mock token bị vô hiệu hóa ở môi trường Production.' }),
      { status: 401, headers: { 'Content-Type': 'application/json' } }
    );
  }

  let res = await executeXhr(token);
  if (res.status === 401) {
    const refreshed = await deps.refreshAccessToken();
    if (refreshed) {
      res = await executeXhr(refreshed);
    }
  }
  return res;
}
