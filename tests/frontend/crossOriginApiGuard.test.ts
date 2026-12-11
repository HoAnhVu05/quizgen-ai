import fs from 'node:fs';
import path from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import apiClient, {
  AUTH_SERVER_UNAVAILABLE_MSG,
  buildApiUrl,
  decodeJwtEmailClient,
  formatAuthNetworkErrorMessage,
  isMockAuthAllowedClient,
  resolveApiUrl,
} from '../../src/services/apiClient';

function collectSourceFiles(dir: string): string[] {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectSourceFiles(fullPath));
    } else if (entry.isFile() && /\.(ts|tsx)$/.test(entry.name)) {
      files.push(fullPath);
    }
  }
  return files.sort((a, b) => a.localeCompare(b));
}

describe('Cross-origin API & Production Auth Guard', () => {
  const originalLocation = window.location;

  afterEach(() => {
    vi.unstubAllEnvs();
    Object.defineProperty(window, 'location', {
      value: originalLocation,
      configurable: true,
      writable: true,
    });
  });

  it('preserves cross-origin API domain in resolveApiUrl and buildApiUrl on Production', () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api-quizgenai.hoanhvu.id.vn/api/v1');
    Object.defineProperty(window, 'location', {
      value: new URL('https://quizgenai.hoanhvu.id.vn/'),
      configurable: true,
      writable: true,
    });

    expect(isMockAuthAllowedClient()).toBe(false);
    expect(resolveApiUrl('/payment/subscription/my')).toBe(
      'https://api-quizgenai.hoanhvu.id.vn/api/v1/payment/subscription/my'
    );
    expect(resolveApiUrl('/api/v1/documents/1/download')).toBe(
      'https://api-quizgenai.hoanhvu.id.vn/api/v1/documents/1/download'
    );
    expect(resolveApiUrl('blob:https://quizgenai.hoanhvu.id.vn/temp-id')).toBe(
      'blob:https://quizgenai.hoanhvu.id.vn/temp-id'
    );
    expect(
      buildApiUrl('/payment/subscription/my', {
        email: 'avanimechannel@gmail.com',
        emptyParam: '',
        skippedParam: undefined,
      })
    ).toBe(
      'https://api-quizgenai.hoanhvu.id.vn/api/v1/payment/subscription/my?email=avanimechannel%40gmail.com'
    );
  });

  it('allows mock auth only on localhost / 127.0.0.1', () => {
    Object.defineProperty(window, 'location', {
      value: new URL('http://localhost:3000/'),
      configurable: true,
      writable: true,
    });
    expect(isMockAuthAllowedClient()).toBe(true);

    Object.defineProperty(window, 'location', {
      value: new URL('http://127.0.0.1:3000/'),
      configurable: true,
      writable: true,
    });
    expect(isMockAuthAllowedClient()).toBe(true);

    Object.defineProperty(window, 'location', {
      value: new URL('https://quizgenai.hoanhvu.id.vn/'),
      configurable: true,
      writable: true,
    });
    expect(isMockAuthAllowedClient()).toBe(false);
  });

  it('forbids stripping API_BASE URLs via .pathname or concatenating window.location.origin to backend URLs', () => {
    const srcRoot = path.resolve(process.cwd(), 'src');
    const files = collectSourceFiles(srcRoot);
    const violations: string[] = [];

    const newApiUrlRegex = /const\s+(\w+)\s*=\s*new\s+URL\(\s*`?\$\{API_BASE\}/g;
    const forbiddenOriginConcatRegex =
      /\$\{window\.location\.origin\}\$\{(?:API_BASE|fileUrl|resolvedFileUrl)\}/;

    for (const filePath of files) {
      const content = fs.readFileSync(filePath, 'utf8');
      const relPath = path.relative(process.cwd(), filePath).replaceAll('\\', '/');

      let match: RegExpExecArray | null;
      while ((match = newApiUrlRegex.exec(content)) !== null) {
        const varName = match[1];
        const pathnameAccessRegex = new RegExp(`\\b${varName}\\.pathname\\b`);
        if (pathnameAccessRegex.test(content)) {
          violations.push(`${relPath}: ${varName}.pathname strips cross-origin API domain`);
        }
      }

      if (forbiddenOriginConcatRegex.test(content)) {
        violations.push(`${relPath}: concatenates window.location.origin with backend/file URL`);
      }
    }

    expect(violations).toEqual([]);
  });

  it('requires every mock-jwt token creation site in src/ to stay gated behind isMockAuthAllowedClient()', () => {
    const srcRoot = path.resolve(process.cwd(), 'src');
    const files = collectSourceFiles(srcRoot);
    const violations: string[] = [];

    // Matches template literals or quotes constructing a mock-jwt token, e.g. `mock-jwt-access-...`
    const mockCreationRegex = /[`']mock-jwt-[a-z0-9_-]*\$\{/i;

    for (const filePath of files) {
      const lines = fs.readFileSync(filePath, 'utf8').split(/\r?\n/);
      const relPath = path.relative(process.cwd(), filePath).replaceAll('\\', '/');

      lines.forEach((line, idx) => {
        if (!mockCreationRegex.test(line)) return;
        const start = Math.max(0, idx - 12);
        const end = Math.min(lines.length, idx + 4);
        const contextWindow = lines.slice(start, end).join('\n');
        if (!contextWindow.includes('isMockAuthAllowedClient')) {
          violations.push(`${relPath}:${idx + 1}: mock-jwt construction without isMockAuthAllowedClient() guard`);
        }
      });
    }

    expect(violations).toEqual([]);
  });

  it('maps raw browser fetch and Cloudflare 5xx errors to friendly Vietnamese auth maintenance copy', () => {
    expect(formatAuthNetworkErrorMessage('Failed to fetch')).toBe(AUTH_SERVER_UNAVAILABLE_MSG);
    expect(formatAuthNetworkErrorMessage('NetworkError when attempting to fetch resource.')).toBe(
      AUTH_SERVER_UNAVAILABLE_MSG
    );
    expect(formatAuthNetworkErrorMessage('HTTP 502')).toBe(AUTH_SERVER_UNAVAILABLE_MSG);
    expect(formatAuthNetworkErrorMessage('HTTP 530')).toBe(AUTH_SERVER_UNAVAILABLE_MSG);
    expect(formatAuthNetworkErrorMessage('Tài khoản Google chưa xác minh email hợp lệ.')).toBe(
      'Tài khoản Google chưa xác minh email hợp lệ.'
    );
  });

  it('prefers per-tab sessionStorage tokens over localStorage and decodes JWT email safely', () => {
    sessionStorage.clear();
    localStorage.clear();
    const hdr = btoa(JSON.stringify({ alg: 'HS256' }));
    const payAdmin = btoa(JSON.stringify({ sub: 'quizgen.ai.team@gmail.com', role: 'admin' }));
    const payUser = btoa(JSON.stringify({ sub: 'nguyencuongpy2005@gmail.com', role: 'lecturer' }));
    const tokAdmin = `${hdr}.${payAdmin}.sig`;
    const tokUser = `${hdr}.${payUser}.sig`;

    localStorage.setItem('quizgen_auth_token', tokAdmin);
    sessionStorage.setItem('quizgen_auth_token', tokUser);

    expect(apiClient.getAccessToken()).toBe(tokUser);
    expect(decodeJwtEmailClient(apiClient.getAccessToken())).toBe('nguyencuongpy2005@gmail.com');

    // Tab-only setTokens(..., false) must not overwrite localStorage
    sessionStorage.clear();
    localStorage.setItem('quizgen_auth_token', tokAdmin);
    apiClient.setTokens(tokUser, 'rf-tab-only', false);
    expect(sessionStorage.getItem('quizgen_auth_token')).toBe(tokUser);
    expect(localStorage.getItem('quizgen_auth_token')).toBe(tokAdmin);
    sessionStorage.clear();
    localStorage.clear();
  });
});
