export function getStoredAccessToken(): string | null {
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

export function getStoredRefreshToken(): string | null {
  try {
    return (
      sessionStorage.getItem('quizgen_refresh_token') ||
      localStorage.getItem('quizgen_refresh_token')
    );
  } catch {
    return null;
  }
}

export function storeAuthTokens(accessToken: string, refreshToken?: string | null, persistLocal = true): void {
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

export function clearStoredAuth(): void {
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

export function attachStoredUserHeaders(headers: Headers): void {
  try {
    const userStr = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
    if (userStr) {
      const u = JSON.parse(userStr);
      if (u?.email && !headers.has('X-User-Email')) headers.set('X-User-Email', u.email);
      if (u?.id && !headers.has('X-User-Id')) headers.set('X-User-Id', u.id);
      if (u?.role && !headers.has('X-User-Role')) headers.set('X-User-Role', u.role);
    }
  } catch {}
}
