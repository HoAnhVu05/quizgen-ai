import type { QGroup } from '../../../types';
import type { TargetHuddleSession } from '../../../utils/huddleRoomId';

export interface HuddlePeer {
  peerId: string;
  name: string;
  email?: string;
  avatarUrl?: string;
  isSpeaking?: boolean;
  isMuted?: boolean;
  audioLevel?: number;
}

export type HuddlePeerState = 'connecting' | 'connected' | 'disconnected';
export type HuddleConnectionStatus = 'connecting' | 'connected' | 'error';
export type HuddleTransportMode = 'livekit' | 'mesh';

export interface HuddleWaterRipple {
  id: number;
  x: number;
  y: number;
  tone: 'me' | 'peer';
}

export interface HuddleAudioDevice {
  deviceId: string;
  label: string;
}

export function resolveHuddlePartnerAndMembers(
  currentGroup: QGroup | null | undefined,
  currentSession: TargetHuddleSession | null | undefined,
  myEmail: string
): { actualPartnerEmail: string; allMembers: string[] } {
  const cleanMy = myEmail.trim().toLowerCase();
  const actualPartnerEmail =
    currentSession?.directPartnerEmail ||
    (currentGroup?.isDirect
      ? (currentGroup.ownerEmail || '').trim().toLowerCase() === cleanMy
        ? currentGroup.directPartnerEmail || ''
        : currentGroup.ownerEmail || ''
      : currentGroup?.directPartnerEmail || '');
  const allMembers = Array.from(
    new Set(
      [
        ...(currentSession?.members || []),
        ...(currentGroup?.members || [])
          .map((m: any) => (typeof m === 'string' ? m : m.email || ''))
          .filter(Boolean),
        currentGroup?.ownerEmail,
        currentGroup?.directPartnerEmail,
      ]
        .filter(Boolean)
        .map((e) => String(e).trim().toLowerCase())
    )
  );
  return { actualPartnerEmail, allMembers };
}
