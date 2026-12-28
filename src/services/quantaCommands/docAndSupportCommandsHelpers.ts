import type { CommandHandler } from '../quantaCommandRegistry';
import { getCurrentUserFromStorage } from './helpers';

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;

export interface DocActionCtx {
  user: ReturnType<typeof getCurrentUserFromStorage>;
  params: any;
  action: string;
  effectiveIsShared: boolean | undefined;
  alreadyExecuted: boolean;
  skipVisual: boolean;
  skipNavigate: boolean;
  silentSync: boolean;
  delta: any;
  docId: string;
  docName: string;
}

export function buildUserHeaders(
  user: ReturnType<typeof getCurrentUserFromStorage>,
  params: any,
  opts?: { lowercase?: boolean; includeContentType?: boolean }
): Record<string, string> {
  const headers: Record<string, string> = {};
  if (opts?.includeContentType) {
    headers['Content-Type'] = 'application/json';
  }
  const uid = params?.userId ?? user.id;
  const email = params?.userEmail ?? user.email;
  const role = params?.userRole;
  const tier = params?.userTier;
  if (opts?.lowercase) {
    if (uid) headers['x-user-id'] = String(uid);
    if (email) headers['x-user-email'] = String(email);
    if (role) headers['x-user-role'] = String(role).toUpperCase();
    if (tier) headers['x-user-tier'] = String(tier);
  } else {
    if (uid) headers['X-User-Id'] = String(uid);
    if (email) headers['X-User-Email'] = String(email);
    if (role) headers['X-User-Role'] = String(role);
  }
  return headers;
}

export async function parseJsonSafe(res: Response): Promise<any> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

export function extractApiError(errJson: any, fallback: string): string {
  if (!errJson || typeof errJson !== 'object') return fallback;
  if (typeof errJson.detail === 'string' && errJson.detail.trim()) return errJson.detail;
  if (typeof errJson.message === 'string' && errJson.message.trim()) return errJson.message;
  return fallback;
}
