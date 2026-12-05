/**
 * Canonical Huddle Room ID & Session Types
 * Ensures caller and callee resolve to the exact same signaling room ID across screens.
 */

export interface TargetHuddleSession {
  roomId: string;
  groupId: string;
  groupName: string;
  isDirect: boolean;
  directPartnerEmail?: string;
  directPartnerName?: string;
  directPartnerAvatarUrl?: string;
  peerAvatars?: Record<string, string>;
  members?: string[];
  callerEmail?: string;
  callerName?: string;
  callId?: string;
  isJoiningExisting?: boolean;
}

export function sanitizeHuddleId(raw: string): string {
  return String(raw || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_]/g, '_');
}

export function getCanonicalHuddleRoomId(input: {
  roomId?: string;
  id?: string;
  code?: string;
  isDirect?: boolean;
  type?: string;
  ownerEmail?: string;
  directPartnerEmail?: string;
  members?: Array<string | { email?: string }>;
  callerEmail?: string;
}): string {
  const isDirect = Boolean(input.isDirect || input.type === 'direct');
  if (isDirect) {
    const memberEmails = (input.members || []).map((m) =>
      typeof m === 'string' ? m : m?.email || ''
    );
    const emailSet = Array.from(
      new Set(
        [input.callerEmail, input.ownerEmail, input.directPartnerEmail, ...memberEmails]
          .map((e) => String(e || '').trim().toLowerCase())
          .filter((e) => e.includes('@'))
      )
    );
    if (emailSet.length >= 2) {
      const sanitized = emailSet.map(sanitizeHuddleId).sort((a, b) => a.localeCompare(b));
      return `dm_${sanitized.join('_')}`;
    }
  }

  const candidate = sanitizeHuddleId(input.roomId || input.id || input.code || 'huddle_room');
  return candidate || 'huddle_room';
}
