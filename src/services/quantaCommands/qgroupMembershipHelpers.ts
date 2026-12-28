import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler, CommandResult } from '../quantaCommandRegistry';
import { resolveQGroupTarget } from './helpers';

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;
export type RunFn = (id: string, params?: any) => Promise<CommandResult>;

export interface MembershipCtx {
  user: {
    id: string;
    email: string;
    fullName: string;
    department?: string;
    academicTitle?: string;
    avatarUrl?: string;
  };
  params: any;
  action: string;
  skipVisual: boolean;
  skipNavigate: boolean;
  silentSync: boolean;
  alreadyExecuted: boolean;
  delta: any;
  steps: any[];
}

export function filterStepsForOptions(rawSteps: unknown, skipVisual: boolean, skipNavigate: boolean): any[] {
  if (skipVisual || !Array.isArray(rawSteps)) return [];
  if (!skipNavigate) return rawSteps;
  return rawSteps.filter((s: any) => s?.kind !== 'navigate' && s?.action !== 'navigate');
}

export async function resolveTargetEmailForFriend(query: string): Promise<string> {
  const clean = query.trim();
  if (!clean) return '';
  if (clean.includes('@')) return clean.toLowerCase();
  try {
    const res = await apiClient.fetch(
      `${API_BASE}/auth/users/lookup?query=${encodeURIComponent(clean)}`
    );
    if (res.ok) {
      const data = await res.json();
      const candidates = Array.isArray(data) ? data : data?.users || (data?.email ? [data] : []);
      if (candidates.length > 0 && candidates[0]?.email) {
        return String(candidates[0].email).trim().toLowerCase();
      }
    }
  } catch {}
  const grp = await resolveQGroupTarget(undefined, clean);
  if (grp?.directPartnerEmail) return String(grp.directPartnerEmail).trim().toLowerCase();
  return '';
}
