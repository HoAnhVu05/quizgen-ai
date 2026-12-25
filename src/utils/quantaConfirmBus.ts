/**
 * Quanta Confirmation Modal Event Bus
 * Bridges confirmation_required actions from Copilot hooks to the always-mounted QuantaConfirmModal.
 */

export type QuantaDangerLevel = 'danger' | 'payment';

export interface QuantaConfirmRequest {
  sessionId: string;
  title: string;
  summary: string;
  targetLabel?: string;
  dangerLevel: QuantaDangerLevel;
  confirmLabel?: string;
  cancelLabel?: string;
}

interface InternalConfirmEntry {
  request: QuantaConfirmRequest;
  promise: Promise<boolean>;
  resolve: (confirmed: boolean) => void;
}

type ConfirmListener = (request: QuantaConfirmRequest | null) => void;

const listeners = new Set<ConfirmListener>();
const settledSessionIds = new Set<string>();
const MAX_SETTLED_SESSIONS = 50;
let activeEntry: InternalConfirmEntry | null = null;

function rememberSettled(sessionId: string): void {
  const sid = (sessionId || '').trim();
  if (!sid) return;
  if (settledSessionIds.size >= MAX_SETTLED_SESSIONS) {
    const oldest = settledSessionIds.values().next().value;
    if (oldest) settledSessionIds.delete(oldest);
  }
  settledSessionIds.add(sid);
}

function notify(): void {
  const current = activeEntry ? activeEntry.request : null;
  for (const listener of listeners) {
    try {
      listener(current);
    } catch {}
  }
}

export function subscribeQuantaConfirm(listener: ConfirmListener): () => void {
  listeners.add(listener);
  listener(activeEntry ? activeEntry.request : null);
  return () => {
    listeners.delete(listener);
  };
}

export function requestQuantaConfirmation(request: QuantaConfirmRequest): Promise<boolean> {
  const sid = (request.sessionId || '').trim();
  if (sid && settledSessionIds.has(sid)) {
    return Promise.resolve(false);
  }
  if (activeEntry) {
    if (sid && activeEntry.request.sessionId === sid) {
      return activeEntry.promise;
    }
    const prev = activeEntry;
    activeEntry = null;
    if (prev.request.sessionId) rememberSettled(prev.request.sessionId);
    try {
      prev.resolve(false);
    } catch {}
  }

  let resolveFn!: (confirmed: boolean) => void;
  const promise = new Promise<boolean>((resolve) => {
    resolveFn = resolve;
  });
  activeEntry = { request, promise, resolve: resolveFn };
  notify();
  return promise;
}

export function resolveQuantaConfirmation(confirmed: boolean): void {
  const entry = activeEntry;
  if (!entry) return;
  activeEntry = null;
  if (entry.request.sessionId) rememberSettled(entry.request.sessionId);
  notify();
  entry.resolve(confirmed);
}
