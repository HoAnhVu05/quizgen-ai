import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  captureFrontendException,
  initFrontendSentry,
  parseSentryDsn,
  resetFrontendSentryForTests,
  scrubSensitiveObject,
  scrubSensitiveText,
} from '../../src/utils/sentryClient';

describe('KT-6A optional frontend Sentry reporter', () => {
  afterEach(() => {
    resetFrontendSentryForTests();
    vi.restoreAllMocks();
  });

  it('is a complete no-op when DSN is empty or invalid', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('', { status: 200 }));
    expect(initFrontendSentry({ dsn: '' })).toBe(false);
    expect(initFrontendSentry({ dsn: 'not-a-valid-dsn' })).toBe(false);
    expect(parseSentryDsn('https://example.com/123')).toBeNull();

    captureFrontendException(new Error('ignored error'));
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('scrubs Authorization, Cookie, and Bearer tokens from text and extra payloads', () => {
    const scrubbed = scrubSensitiveText('GET /api?token=abc123 Authorization: Bearer my-jwt-secret');
    expect(scrubbed).not.toContain('abc123');
    expect(scrubbed).not.toContain('my-jwt-secret');
    expect(scrubbed).toContain('[Filtered]');

    const obj = scrubSensitiveObject({
      Authorization: 'Bearer xyz',
      Cookie: 'session=secret',
      nested: { password: 'pw', safe: 'ok' },
    }) as Record<string, unknown>;
    expect(obj.Authorization).toBe('[Filtered]');
    expect(obj.Cookie).toBe('[Filtered]');
    expect((obj.nested as Record<string, unknown>).password).toBe('[Filtered]');
    expect((obj.nested as Record<string, unknown>).safe).toBe('ok');
  });

  it('sends a valid Sentry v7 envelope with release when DSN is configured', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }));
    const ok = initFrontendSentry({
      dsn: 'https://publickey123@o123.ingest.sentry.io/456',
      release: 'sha-test-999',
      environment: 'production',
    });
    expect(ok).toBe(true);

    captureFrontendException(new Error('Boom with Bearer secret-token-value'), {
      Authorization: 'Bearer should-be-scrubbed',
      componentStack: 'in TestComp',
    });

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toContain('https://o123.ingest.sentry.io/api/456/envelope/');
    expect(String(url)).toContain('sentry_key=publickey123');
    expect(String(url)).toContain('sentry_version=7');
    const body = String((init as RequestInit).body);
    expect(body).toContain('sha-test-999');
    expect(body).not.toContain('secret-token-value');
    expect(body).not.toContain('should-be-scrubbed');
    const lines = body.split('\n');
    expect(lines).toHaveLength(3);
    expect(() => JSON.parse(lines[0])).not.toThrow();
    expect(() => JSON.parse(lines[1])).not.toThrow();
    expect(JSON.parse(lines[2]).environment).toBe('production');
  });

  it('forwards unhandledrejection events when initialized', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }));
    initFrontendSentry({
      dsn: 'https://key@sentry.example.com/99',
      release: 'rel-1',
    });

    const evt = new Event('unhandledrejection') as Event & { reason?: unknown };
    evt.reason = new Error('Promise rejected cleanly');
    window.dispatchEvent(evt);

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const body = String((fetchSpy.mock.calls[0][1] as RequestInit).body);
    expect(body).toContain('Promise rejected cleanly');
    expect(body).toContain('window.unhandledrejection');
  });
});
