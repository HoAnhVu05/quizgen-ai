import type { QGroup } from '../../types';
import { getUserAvatarUrl } from '../../utils/avatarHelper';

// ─── Direct Partner Resolution for Dual-Sided DM Rooms ──────────────────────
export interface ResolvedChatInfo {
  displayName: string;
  displayEmail?: string;
  partnerEmail?: string;
  avatarUrl?: string;
  displayRoleOrMembers: string;
  isDirect: boolean;
  avatarInitials: string;
}

function resolveDirectRoleLabel(group: QGroup): string {
  const dept = String(group.department || '').trim();
  const lower = dept.toLowerCase();
  if (
    lower.includes('sinh viên') ||
    lower.includes('học sinh') ||
    lower.includes('học viên') ||
    lower.includes('hs/sv')
  ) {
    return 'Sinh viên • Tin nhắn 1-1';
  }
  if (group.id?.startsWith('sdm::') && !dept) {
    return 'Sinh viên • Tin nhắn 1-1';
  }
  if (
    lower.includes('giảng viên') ||
    lower.includes('trưởng bộ môn') ||
    /\b(ths|ts|pgs|gs|cn|ks)\b/i.test(lower)
  ) {
    return 'Giảng viên • Tin nhắn 1-1';
  }
  return 'Đồng nghiệp • Tin nhắn 1-1';
}

export function resolveChatDisplayInfo(group: QGroup, myEmail: string): ResolvedChatInfo {
  const isDirect = Boolean(group.isDirect || group.type === 'direct');
  if (!isDirect) {
    const memCount = group.memberCount || (group.members ? group.members.length : 1);
    return {
      displayName: group.name,
      displayEmail: group.ownerEmail,
      partnerEmail: group.ownerEmail,
      displayRoleOrMembers: `${memCount} thành viên`,
      isDirect: false,
      avatarInitials: (group.name || 'QG').slice(0, 2).toUpperCase(),
    };
  }

  // It's a Direct Message
  const cleanMyEmail = (myEmail || '').trim().toLowerCase();
  const cleanOwnerEmail = (group.ownerEmail || '').trim().toLowerCase();
  const cleanPartnerEmail = (group.directPartnerEmail || '').trim().toLowerCase();

  // If I am the creator/owner -> Partner is the directPartner
  if (cleanMyEmail === cleanOwnerEmail && cleanPartnerEmail) {
    const name = group.directPartnerName || cleanPartnerEmail.split('@')[0];
    const avt = (group as any).directPartnerAvatarUrl || getUserAvatarUrl(cleanPartnerEmail, name) || undefined;
    return {
      displayName: name,
      displayEmail: cleanPartnerEmail,
      partnerEmail: cleanPartnerEmail,
      avatarUrl: avt,
      displayRoleOrMembers: resolveDirectRoleLabel(group),
      isDirect: true,
      avatarInitials: name.slice(0, 2).toUpperCase(),
    };
  }

  // If I am the recipient -> Partner is the owner!
  if (cleanMyEmail !== cleanOwnerEmail && cleanOwnerEmail) {
    const name = group.ownerName || cleanOwnerEmail.split('@')[0];
    const avt = (group as any).ownerAvatarUrl || getUserAvatarUrl(cleanOwnerEmail, name) || undefined;
    return {
      displayName: name,
      displayEmail: cleanOwnerEmail,
      partnerEmail: cleanOwnerEmail,
      avatarUrl: avt,
      displayRoleOrMembers: resolveDirectRoleLabel(group),
      isDirect: true,
      avatarInitials: name.slice(0, 2).toUpperCase(),
    };
  }

  // Fallback: lookup in members list
  const otherEmail = (group.members || []).find(
    (m) => m.trim().toLowerCase() !== cleanMyEmail
  );
  if (otherEmail) {
    const name = group.directPartnerName && group.directPartnerName !== group.ownerName
      ? group.directPartnerName
      : otherEmail.split('@')[0];
    const avt = (group as any).directPartnerAvatarUrl || (group as any).ownerAvatarUrl || getUserAvatarUrl(otherEmail, name) || undefined;
    return {
      displayName: name,
      displayEmail: otherEmail,
      partnerEmail: otherEmail,
      avatarUrl: avt,
      displayRoleOrMembers: resolveDirectRoleLabel(group),
      isDirect: true,
      avatarInitials: name.slice(0, 2).toUpperCase(),
    };
  }

  const fbEmail = group.directPartnerEmail || group.ownerEmail;
  const avt = (group as any).directPartnerAvatarUrl || (group as any).ownerAvatarUrl || getUserAvatarUrl(fbEmail, group.name) || undefined;
  return {
    displayName: group.name,
    displayEmail: fbEmail,
    partnerEmail: fbEmail,
    avatarUrl: avt,
    displayRoleOrMembers: 'Tin nhắn riêng 1-1',
    isDirect: true,
    avatarInitials: (group.name || 'DM').slice(0, 2).toUpperCase(),
  };
}

/**
 * Flatten multi-attachment messages so each image/file acts as an independent message
 * with full Slack actions (reactions, reply, pin, delete) and clean per-item management.
 */
export function flattenGroupMessages(messages: any[]): any[] {
  if (!messages || !Array.isArray(messages)) return [];
  const flattened: any[] = [];
  for (const m of messages) {
    if (!m) continue;
    if (m.attachments && Array.isArray(m.attachments) && m.attachments.length > 1 && !m.isRecalled) {
      const hasText = !!(m.text && m.text.trim());
      if (hasText) {
        flattened.push({
          ...m,
          attachments: undefined,
          attachment: undefined,
        });
        m.attachments.forEach((att: any, idx: number) => {
          flattened.push({
            ...m,
            id: `${m.id}-att-${idx}`,
            text: '',
            replyTo: undefined,
            attachment: att,
            attachments: [att],
            reactions: undefined,
            isPinned: false,
          });
        });
      } else {
        m.attachments.forEach((att: any, idx: number) => {
          flattened.push({
            ...m,
            id: idx === 0 ? m.id : `${m.id}-att-${idx}`,
            text: '',
            attachment: att,
            attachments: [att],
            reactions: idx === 0 ? m.reactions : undefined,
            isPinned: idx === 0 ? m.isPinned : false,
          });
        });
      }
    } else {
      flattened.push(m);
    }
  }
  return flattened;
}

/**
 * Loại bỏ các thông báo hệ thống bị trộn nhầm từ chat 1-1 hoặc kênh khác khỏi danh sách tin nhắn kênh.
 */
export function scrubLeakedChannelMessages(groupName: string | undefined, messages: any[]): any[] {
  if (!Array.isArray(messages) || messages.length === 0) return [];
  const ownName = String(groupName || '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();
  return messages.filter((m) => {
    if (!m || !m.isSystem) return true;
    const txt = String(m.text || m.content || '').trim();
    const low = txt.toLowerCase();
    if (
      low.includes('đã trở thành bạn bè!') ||
      low.includes('đã hủy kết nối bạn bè') ||
      low.includes('đã kết nối lại bạn bè')
    ) {
      return false;
    }
    const chMatch = txt.match(/(?:vào kênh|tham gia kênh)\s+#([^\n\r.!]+)/i);
    if (chMatch && ownName) {
      const refName = chMatch[1].replace(/\s+/g, ' ').trim().toLowerCase();
      if (refName && refName !== 'kênh' && refName !== ownName) {
        return false;
      }
    }
    const initMatch = txt.match(/nhóm\s+"([^"]+)"\s+đã được khởi tạo bởi/i);
    if (initMatch && ownName) {
      const refName = initMatch[1].replace(/\s+/g, ' ').trim().toLowerCase();
      if (refName && refName !== ownName) {
        return false;
      }
    }
    return true;
  });
}

const CHANNEL_ONLY_DM_SYSTEM_PATTERNS = [
  'vào kênh #',
  'tham gia kênh',
  'tham gia nhóm qua mã phòng',
  'gửi yêu cầu tham gia phòng',
  'phê duyệt yêu cầu',
  'đã phê duyệt cho',
  'đã từ chối yêu cầu',
  'nhượng quyền trưởng nhóm',
  'rời khỏi nhóm',
  'giải tán nhóm',
];

function resolveDmPairEmails(group: Partial<QGroup>, fallbackMembers?: string[]): string[] {
  const owner = String(group.ownerEmail || '').trim().toLowerCase();
  const partner = String(group.directPartnerEmail || '').trim().toLowerCase();
  const explicit = Array.from(new Set([owner, partner].filter((e) => Boolean(e) && e !== 'system')));
  if (explicit.length === 2) return explicit;
  const mems = Array.from(
    new Set(
      (fallbackMembers || group.members || [])
        .map((m) => String(m || '').trim().toLowerCase())
        .filter((e) => Boolean(e) && e !== 'system')
    )
  );
  if (mems.length === 2) return mems;
  return explicit.length > 0 ? explicit : mems.slice(0, 2);
}

/**
 * Loại bỏ tin nhắn nhóm/người thứ 3 và thông báo kênh lọt nhầm vào phòng chat 1-1.
 */
export function scrubLeakedDMMessages(dmPair: string[], messages: any[]): any[] {
  if (!Array.isArray(messages) || messages.length === 0) return [];
  const pairSet = new Set(dmPair.map((e) => e.trim().toLowerCase()).filter(Boolean));
  return messages.filter((m) => {
    if (!m) return false;
    if (m.isJoinRequest || m.joinRequestId || m.joinUserEmail) return false;
    const sender = String(m.senderEmail || '').trim().toLowerCase();
    const isSys = Boolean(m.isSystem) || sender === 'system' || sender === 'hệ thống';
    if (isSys) {
      const low = String(m.text || m.content || '').trim().toLowerCase();
      if (CHANNEL_ONLY_DM_SYSTEM_PATTERNS.some((p) => low.includes(p))) return false;
      if (low.includes('đã loại ') && low.includes('khỏi nhóm')) return false;
      if (low.includes('đã được khởi tạo bởi') && (low.includes('mã phòng:') || low.includes('nhóm "'))) {
        return false;
      }
      return true;
    }
    if (pairSet.size === 2 && sender && !pairSet.has(sender)) {
      return false;
    }
    return true;
  });
}

function scrubCrossRoomDuplicatesFrontend(groups: QGroup[]): void {
  if (groups.length < 2) return;
  type Occ = { idx: number; msg: any; members: Set<string>; msgIds: Set<string> };
  const roomMeta = groups.map((g) => {
    const gid = String(g.id || '').trim().toLowerCase();
    const gcode = String(g.code || '').trim().toUpperCase();
    const isChan = gid.startsWith('qg-') || gid.startsWith('sgrp-') || gcode.startsWith('QGRP-') || Boolean((g as any).isStudyChannel);
    const isDm = !isChan && (gid.startsWith('dm-') || gid.startsWith('sdm::') || Boolean(g.isDirect) || g.type === 'direct');
    const members = isDm
      ? new Set(resolveDmPairEmails(g))
      : new Set(
          [g.ownerEmail, ...(g.members || [])]
            .map((e) => String(e || '').trim().toLowerCase())
            .filter((e) => Boolean(e) && e !== 'system')
        );
    const msgIds = new Set(
      (g.messages || []).map((m) => String(m?.id || '').trim()).filter(Boolean)
    );
    return { members, msgIds };
  });

  const occMap = new Map<string, Occ[]>();
  groups.forEach((g, idx) => {
    for (const m of g.messages || []) {
      const mid = String(m?.id || '').trim();
      const sender = String(m?.senderEmail || '').trim().toLowerCase();
      if (!mid || m?.isSystem || sender === 'system') continue;
      const txt = String(m?.text || (m as any)?.content || m?.attachment?.name || '')
        .replace(/\s+/g, ' ')
        .trim()
        .toLowerCase();
      const fp = `${mid}::${sender}::${txt}`;
      const list = occMap.get(fp) || [];
      list.push({ idx, msg: m, ...roomMeta[idx] });
      occMap.set(fp, list);
    }
  });

  const dropsByIdx = new Map<number, Set<string>>();
  for (const occs of occMap.values()) {
    const distinctRooms = new Set(occs.map((o) => o.idx));
    if (distinctRooms.size < 2) continue;

    const scored = occs.map((o) => {
      const sender = String(o.msg?.senderEmail || '').trim().toLowerCase();
      const inMembers = Boolean(sender && o.members.has(sender));
      const replyId = String(o.msg?.replyTo?.id || '').trim();
      const replyInRoom = Boolean(replyId && o.msgIds.has(replyId));
      const readBy: string[] = Array.isArray(o.msg?.readBy)
        ? o.msg.readBy
            .map((r: any) => String(r || '').trim().toLowerCase())
            .filter((r: string) => Boolean(r) && r !== 'system')
        : [];
      const outsideReaders =
        o.members.size > 0 && readBy.length > 0
          ? readBy.filter((r) => !o.members.has(r)).length
          : 0;
      return { o, inMembers, replyInRoom, outsideReaders };
    });

    const hasMemberOwner = scored.some((s) => s.inMembers);
    const hasReplyOwner = scored.some((s) => s.inMembers && s.replyInRoom);
    const hasCleanReadOwner = scored.some((s) => s.inMembers && s.outsideReaders === 0);

    for (const s of scored) {
      const shouldDrop =
        (hasMemberOwner && !s.inMembers) ||
        (hasReplyOwner && !s.replyInRoom) ||
        (hasCleanReadOwner && s.outsideReaders > 0);
      if (shouldDrop) {
        const mid = String(s.o.msg.id || '').trim();
        if (mid) {
          const set = dropsByIdx.get(s.o.idx) || new Set<string>();
          set.add(mid);
          dropsByIdx.set(s.o.idx, set);
        }
      }
    }
  }

  for (const [idx, dropIds] of dropsByIdx.entries()) {
    groups[idx] = {
      ...groups[idx],
      messages: (groups[idx].messages || []).filter(
        (m) => !dropIds.has(String(m?.id || '').trim())
      ),
    };
  }
}

/**
 * Deduplicates and merges direct messages between the same pair of participants.
 * Combines all messages from duplicate DM channels into a single room.
 */
export function deduplicateDMsAndChannels(groups: QGroup[]): QGroup[] {
  const result: QGroup[] = [];
  const seenChannels = new Set<string>();
  const dmMap = new Map<string, QGroup>();

  for (const g of groups) {
    if (!g) continue;
    const gid = String(g.id || '').trim().toLowerCase();
    const gcode = String(g.code || '').trim().toUpperCase();
    const isExplicitChannel =
      gid.startsWith('qg-') ||
      gid.startsWith('sgrp-') ||
      gcode.startsWith('QGRP-') ||
      Boolean((g as any).isStudyChannel);
    const isDM =
      !isExplicitChannel &&
      (gid.startsWith('dm-') || Boolean(g.isDirect) || g.type === 'direct');
    if (isDM) {
      const raw = g.members || [g.ownerEmail, g.directPartnerEmail];
      const participants = Array.from(
        new Set(raw.map((m) => String(m).trim().toLowerCase()).filter(Boolean))
      ).sort((a, b) => a.localeCompare(b));
      const p1 = (g.ownerEmail || '').trim().toLowerCase();
      const p2 = (g.directPartnerEmail || '').trim().toLowerCase();
      const keyParts = (p1 && p2) ? [p1, p2].sort((a, b) => a.localeCompare(b)) : participants;
      const pairKey = keyParts.join('<->');

      if (pairKey && dmMap.has(pairKey)) {
        const target = dmMap.get(pairKey)!;
        // Merge messages & retain latest info
        const existingIds = new Set((target.messages || []).map((m) => m.id));
        const newMsgs = [...(target.messages || [])];
        for (const m of g.messages || []) {
          if (m.id && !existingIds.has(m.id)) {
            newMsgs.push(m);
            existingIds.add(m.id);
          }
        }
        target.messages = flattenGroupMessages(scrubLeakedDMMessages(keyParts, newMsgs));
        target.updatedAt = Math.max(target.updatedAt || 0, g.updatedAt || 0);
      } else if (pairKey) {
        const clone = {
          ...g,
          isDirect: true,
          members: keyParts.length === 2 ? keyParts : g.members,
          messages: flattenGroupMessages(scrubLeakedDMMessages(keyParts, g.messages || [])),
        };
        dmMap.set(pairKey, clone);
        result.push(clone);
      } else {
        const pair = resolveDmPairEmails(g, participants);
        result.push({ ...g, messages: flattenGroupMessages(scrubLeakedDMMessages(pair, g.messages || [])) });
      }
    } else {
      const key = (g.id || g.code || '').trim();
      if (!key || seenChannels.has(key)) continue;
      seenChannels.add(key);
      const cleanChannel: QGroup = {
        ...g,
        isDirect: false,
        messages: flattenGroupMessages(scrubLeakedChannelMessages(g.name, g.messages || [])),
      };
      delete (cleanChannel as any).directPartnerEmail;
      delete (cleanChannel as any).directPartnerName;
      delete (cleanChannel as any).directPartnerAvatarUrl;
      if (gid.startsWith('qg-') || gcode.startsWith('QGRP-')) {
        delete (cleanChannel as any).isStudyChannel;
        delete (cleanChannel as any).isUnfriended;
      }
      result.push(cleanChannel);
    }
  }

  scrubCrossRoomDuplicatesFrontend(result);
  return result;
}

/**
 * Helper to identify Admin / Super Admin / System management accounts that should NEVER
 * be exposed in public teacher colleague suggestions, friend requests, or channel additions.
 */
export function isExcludedAdminAccount(
  email?: string | null,
  fullName?: string | null,
  academicTitle?: string | null,
  role?: string | null
): boolean {
  const e = (email || '').trim().toLowerCase();
  const n = (fullName || '').toLowerCase();
  const t = (academicTitle || '').toLowerCase();
  const r = (role || '').toLowerCase();

  if (
    e === 'quizgen.ai.team@gmail.com' ||
    e === 'admin@uth.edu.vn' ||
    e === 'admin@quizgen.ai' ||
    e.startsWith('admin@') ||
    e.includes('admin')
  ) {
    return true;
  }
  if (r === 'admin' || r === 'super_admin' || r === 'root_admin') return true;
  if (t === 'admin' || t === 'quản trị viên') return true;
  if (n.includes('ban quản trị') || n.includes('quản trị viên') || n.includes('admin')) return true;

  return false;
}

/**
 * Trả về tập khóa định danh ổn định để ẩn / hiện lại cuộc trò chuyện (kể cả khi trùng DM).
 */
export function getGroupHideTokens(group: QGroup, myEmail: string): string[] {
  const tokens: string[] = [];
  if (group.id) tokens.push(group.id);
  if (group.code) tokens.push(group.code);
  if (group.isDirect || group.type === 'direct' || (group.id && group.id.startsWith('dm-'))) {
    const info = resolveChatDisplayInfo(group, myEmail);
    const partner = (info.partnerEmail || group.directPartnerEmail || '').trim().toLowerCase();
    if (partner) tokens.push(`dm:${partner}`);
  }
  return tokens;
}

export function isGroupHidden(group: QGroup, myEmail: string, hiddenGroupIds?: Set<string>): boolean {
  if (!hiddenGroupIds || hiddenGroupIds.size === 0) return false;
  return getGroupHideTokens(group, myEmail).some((t) => hiddenGroupIds.has(t));
}

