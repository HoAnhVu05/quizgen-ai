/**
 * Optional zero-dependency Sentry Envelope reporter for QuizGen AI Frontend.
 * Completely inert (no-op, zero network calls) when VITE_SENTRY_DSN is empty.
 */

export interface ParsedSentryDsn {
  publicKey: string;
  envelopeUrl: string;
}

const SENSITIVE_KEY_PATTERN = /^(authorization|cookie|set-cookie|x-api-key|x-webhook-secret|x-internal-gateway-secret|password|passwd|secret|token|access_token|refresh_token|id_token)$/i;

const BEARER_PATTERN = /\b(Bearer|Basic)\s+[A-Za-z0-9._~+/-]+=*/gi;
const KV_SECRET_PATTERN = /\b(token|access_token|refresh_token|api_key|apikey|secret|password|authorization|cookie)\s*([=:])\s*([^\s&;,]+)/gi;

let activeConfig: {
  dsn: ParsedSentryDsn;
  release?: string;
  environment: string;
} | null = null;
let listenersInstalled = false;
let errorHandler: ((event: ErrorEvent) => void) | null = null;
let rejectionHandler: ((event: PromiseRejectionEvent) => void) | null = null;

export function parseSentryDsn(rawDsn: string | undefined | null): ParsedSentryDsn | null {
  const trimmed = (rawDsn || '').trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    const publicKey = parsed.username.trim();
    if (!publicKey) return null;
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return null;
    const segments = parsed.pathname.split('/').filter(Boolean);
    const projectId = segments.pop();
    if (!projectId) return null;
    const pathPrefix = segments.length > 0 ? `/${segments.join('/')}` : '';
    const envelopeUrl = `${parsed.protocol}//${parsed.host}${pathPrefix}/api/${projectId}/envelope/`;
    return { publicKey, envelopeUrl };
  } catch {
    return null;
  }
}

export function scrubSensitiveText(input: string): string {
  return input
    .replace(BEARER_PATTERN, '$1 [Filtered]')
    .replace(KV_SECRET_PATTERN, '$1$2[Filtered]');
}

export function scrubSensitiveObject(value: unknown, depth = 0): unknown {
  if (depth > 4 || value == null) return value;
  if (typeof value === 'string') return scrubSensitiveText(value);
  if (typeof value === 'number' || typeof value === 'boolean') return value;
  if (Array.isArray(value)) return value.slice(0, 20).map((item) => scrubSensitiveObject(item, depth + 1));
  if (typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      if (SENSITIVE_KEY_PATTERN.test(k)) {
        out[k] = '[Filtered]';
      } else {
        out[k] = scrubSensitiveObject(v, depth + 1);
      }
    }
    return out;
  }
  return String(value);
}

function buildEventId(): string {
  const bytes = new Uint8Array(16);
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

function sendSentryEvent(error: unknown, extra?: Record<string, unknown>, mechanism = 'generic'): void {
  if (!activeConfig || typeof fetch !== 'function') return;
  const errObj = error instanceof Error ? error : new Error(typeof error === 'string' ? error : 'Unknown frontend error');
  const eventId = buildEventId();
  const safeMessage = scrubSensitiveText(errObj.message || 'Frontend error');
  const safeStack = scrubSensitiveText(errObj.stack || '');
  const safeUrl =
    typeof window !== 'undefined' && window.location?.href
      ? scrubSensitiveText(window.location.href)
      : '';

  const eventPayload: Record<string, unknown> = {
    event_id: eventId,
    timestamp: Date.now() / 1000,
    level: 'error',
    platform: 'javascript',
    environment: activeConfig.environment,
    ...(activeConfig.release ? { release: activeConfig.release } : {}),
    exception: {
      values: [
        {
          type: errObj.name || 'Error',
          value: safeMessage,
          mechanism: { type: mechanism, handled: mechanism === 'react.error_boundary' },
          ...(safeStack ? { stacktrace: { frames: [{ filename: safeUrl || 'app', function: safeStack.slice(0, 1000) }] } } : {}),
        },
      ],
    },
    ...(safeUrl ? { request: { url: safeUrl } } : {}),
    ...(extra ? { extra: scrubSensitiveObject(extra) } : {}),
  };

  const envelopeHeader = {
    event_id: eventId,
    sent_at: new Date().toISOString(),
    dsn: `${activeConfig.dsn.envelopeUrl}?sentry_key=${encodeURIComponent(activeConfig.dsn.publicKey)}`,
  };
  const itemHeader = { type: 'event' };
  const body = `${JSON.stringify(envelopeHeader)}\n${JSON.stringify(itemHeader)}\n${JSON.stringify(eventPayload)}`;

  const targetUrl = new URL(activeConfig.dsn.envelopeUrl);
  targetUrl.searchParams.set('sentry_key', activeConfig.dsn.publicKey);
  targetUrl.searchParams.set('sentry_version', '7');

  void fetch(targetUrl.toString(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-sentry-envelope' },
    body,
    keepalive: true,
  }).catch(() => {});
}

export function initFrontendSentry(options?: { dsn?: string; release?: string; environment?: string }): boolean {
  const rawDsn = options?.dsn ?? import.meta.env.VITE_SENTRY_DSN;
  const parsed = parseSentryDsn(rawDsn);
  if (!parsed) {
    activeConfig = null;
    return false;
  }

  const release = (
    options?.release ??
    import.meta.env.VITE_SENTRY_RELEASE ??
    import.meta.env.VITE_APP_RELEASE ??
    ''
  ).trim();
  const environment = (options?.environment ?? import.meta.env.MODE ?? 'production').trim() || 'production';

  activeConfig = {
    dsn: parsed,
    release: release || undefined,
    environment,
  };

  if (typeof window !== 'undefined' && !listenersInstalled) {
    errorHandler = (event: ErrorEvent) => {
      sendSentryEvent(event.error ?? new Error(event.message || 'Unhandled window error'), {
        filename: event.filename ? scrubSensitiveText(event.filename) : undefined,
        lineno: event.lineno,
        colno: event.colno,
      }, 'window.error');
    };
    rejectionHandler = (event: PromiseRejectionEvent) => {
      sendSentryEvent(event.reason, { source: 'unhandledrejection' }, 'window.unhandledrejection');
    };
    window.addEventListener('error', errorHandler);
    window.addEventListener('unhandledrejection', rejectionHandler);
    listenersInstalled = true;
  }

  return true;
}

export function captureFrontendException(error: unknown, extra?: Record<string, unknown>): void {
  if (!activeConfig) return;
  sendSentryEvent(error, extra, 'react.error_boundary');
}

export function resetFrontendSentryForTests(): void {
  if (typeof window !== 'undefined' && listenersInstalled) {
    if (errorHandler) window.removeEventListener('error', errorHandler);
    if (rejectionHandler) window.removeEventListener('unhandledrejection', rejectionHandler);
  }
  errorHandler = null;
  rejectionHandler = null;
  listenersInstalled = false;
  activeConfig = null;
}
