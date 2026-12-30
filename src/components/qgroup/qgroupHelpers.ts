import React from 'react';
import { FileText, File as FileIcon } from 'lucide-react';
import type { QGroup, QGroupMessage } from '../../types';

// ─── Legacy Forum Share Parser ──────────────────────────────────────────────
export const parseLegacyForumShare = (text: string) => {
  if (!text || !text.includes('[DIỄN ĐÀN HỌC THUẬT UTH]')) return null;
  const tagMatch = text.match(/#(\S+)/);
  const authorMatch = text.match(/Tác giả:\s*([^\n\r]+)/);
  const lines = text
    .split('\n')
    .map((l) => l.trim())
    .filter(
      (l) =>
        l &&
        !l.includes('[DIỄN ĐÀN HỌC THUẬT UTH]') &&
        !l.startsWith('Tác giả:') &&
        !l.startsWith('Đính kèm:') &&
        !l.startsWith('Video:')
    );
  const content = lines.join(' ').slice(0, 180);
  return {
    id: undefined,
    tag: tagMatch ? tagMatch[1] : 'HọcThuật',
    authorName: authorMatch ? authorMatch[1].trim() : 'Giảng viên',
    authorTitle: undefined,
    department: 'Khoa Công nghệ Thông tin',
    content: content || 'Bài viết trao đổi học thuật trên diễn đàn.',
    attachmentFileName: text.includes('Đính kèm:') ? text.split('Đính kèm:')[1]?.split('\n')[0]?.trim() : undefined,
    attachmentFileSize: undefined,
  };
};

export const initials = (name?: string | null) =>
  String(name || 'QG')
    .trim()
    .slice(0, 2)
    .toUpperCase();

export const formatTime = (ts: number): string => {
  if (!ts) return '';
  const d = new Date(ts);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  if (diff < 60_000) return 'Vừa xong';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} ph`;
  if (diff < 86_400_000)
    return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
};

/**
 * Resolve a reliable Date instance from createdAt (UTC ISO), _clientSentAt, or a 13-digit epoch inside msg.id.
 */
export const resolveMessageDate = (
  msg: Pick<QGroupMessage, 'createdAt' | '_clientSentAt' | 'id'>
): Date | null => {
  if (msg.createdAt) {
    const parsed = new Date(msg.createdAt);
    if (!Number.isNaN(parsed.getTime())) return parsed;
  }
  if (typeof msg._clientSentAt === 'number' && Number.isFinite(msg._clientSentAt)) {
    const parsed = new Date(msg._clientSentAt);
    if (!Number.isNaN(parsed.getTime())) return parsed;
  }
  if (msg.id) {
    const match = /(?:^|[^\d])(1\d{12})(?:[^\d]|$)/.exec(String(msg.id));
    if (match) {
      const ms = Number(match[1]);
      if (Number.isFinite(ms)) {
        const parsed = new Date(ms);
        if (!Number.isNaN(parsed.getTime())) return parsed;
      }
    }
  }
  return null;
};

/**
 * Format message clock time in the user's local timezone (self-heals legacy UTC timestamps when createdAt/id epoch exists).
 */
export const formatMessageTime = (
  msg: Pick<QGroupMessage, 'createdAt' | '_clientSentAt' | 'id' | 'timestamp'>
): string => {
  const dt = resolveMessageDate(msg);
  if (dt) {
    return dt.toLocaleTimeString('vi-VN', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
  }
  return msg.timestamp || '';
};

export const getGroupSortTime = (g: QGroup): number => {
  let best = 0;
  const nowCap = Date.now() + 60000;
  const msgs = g.messages || [];
  if (msgs.length > 0) {
    const last = msgs[msgs.length - 1];
    if (last?.id && last.id.startsWith('msg-')) {
      const parsed = parseInt(last.id.replace('msg-', ''), 10);
      if (!isNaN(parsed) && parsed > 0 && parsed <= nowCap) {
        best = Math.max(best, parsed);
      }
    }
  }
  const up = Number(g.updatedAt) || 0;
  if (up > 0 && up <= nowCap) {
    best = Math.max(best, up);
  }
  return best;
};

// ─── Blacklist helpers ──────────────────────────────────────────────────────
export const getBlacklistKey = (email: string) =>
  `quizgen_deleted_qgroups_${(email || 'global').toLowerCase()}`;

export const getBlacklist = (email: string): Set<string> => {
  try {
    const saved = localStorage.getItem(getBlacklistKey(email));
    if (saved) return new Set(JSON.parse(saved) as string[]);
  } catch {}
  return new Set();
};

export const addToBlacklist = (email: string, ...ids: string[]) => {
  const bl = getBlacklist(email);
  ids.forEach((id) => id && bl.add(id));
  try {
    localStorage.setItem(getBlacklistKey(email), JSON.stringify([...bl]));
  } catch {}
};

export const removeFromBlacklist = (email: string, ...ids: string[]) => {
  const bl = getBlacklist(email);
  let changed = false;
  ids.forEach((id) => {
    if (id && bl.has(id)) {
      bl.delete(id);
      changed = true;
    }
  });
  if (changed) {
    try {
      localStorage.setItem(getBlacklistKey(email), JSON.stringify([...bl]));
    } catch {}
  }
};

export const isGroupMemberOrOwner = (g: QGroup, email: string): boolean => {
  if (!email || !g) return false;
  const clean = email.trim().toLowerCase();
  const owner = (g.ownerEmail || '').trim().toLowerCase();
  const partner = (g.directPartnerEmail || '').trim().toLowerCase();
  const members = (g.members || []).map((m) => String(m).trim().toLowerCase());
  return owner === clean || partner === clean || members.includes(clean);
};

export const flattenGroups = (arr: unknown[]): QGroup[] => {
  const out: QGroup[] = [];
  for (const it of arr) {
    if (it && typeof it === 'object') {
      const obj = it as Record<string, unknown>;
      if (Array.isArray(obj.groups)) out.push(...flattenGroups(obj.groups));
      else if (obj.id && obj.name) out.push(obj as unknown as QGroup);
    }
  }
  return out;
};

export const dedupMessages = (msgs: QGroupMessage[]): QGroupMessage[] => {
  const seen = new Set<string>();
  const out: QGroupMessage[] = [];
  for (const m of msgs || []) {
    const mid = String(m?.id || '').trim();
    if (mid) {
      if (seen.has(mid)) continue;
      seen.add(mid);
    }
    const rawContent = typeof (m as any)?.content === 'string' ? (m as any).content : '';
    const normalizedText = m?.text || rawContent;
    out.push(m?.text === normalizedText ? m : { ...m, text: normalizedText });
  }
  return out;
};

export const getFileIcon = (fileName: string) => {
  const lower = fileName.toLowerCase();
  if (lower.endsWith('.doc') || lower.endsWith('.docx')) {
    return React.createElement(FileText, { className: 'w-5 h-5 text-blue-600' });
  }
  if (lower.endsWith('.pdf')) {
    return React.createElement(FileText, { className: 'w-5 h-5 text-rose-600' });
  }
  if (lower.endsWith('.xls') || lower.endsWith('.xlsx') || lower.endsWith('.csv')) {
    return React.createElement(FileText, { className: 'w-5 h-5 text-emerald-600' });
  }
  if (lower.endsWith('.ppt') || lower.endsWith('.pptx')) {
    return React.createElement(FileText, { className: 'w-5 h-5 text-amber-600' });
  }
  if (lower.endsWith('.zip') || lower.endsWith('.rar') || lower.endsWith('.7z')) {
    return React.createElement(FileIcon, { className: 'w-5 h-5 text-indigo-600' });
  }
  return React.createElement(FileIcon, { className: 'w-5 h-5 text-slate-600' });
};

const stripTransientAttFields = (att?: any) => {
  if (!att || typeof att !== 'object') return att;
  const { localPreviewUrl: _lp, rawFile: _rf, rawBytes: _rb, ...rest } = att;
  return rest;
};

/**
 * Loại bỏ các trường trạng thái tạm (blob preview, tiến độ gửi...) trước khi gửi lên backend hoặc lưu localStorage.
 */
export const sanitizeMessageForServer = (msg: QGroupMessage): QGroupMessage => {
  const {
    deliveryStatus: _ds,
    uploadProgress: _up,
    uploadStage: _us,
    deliveryError: _de,
    _clientSentAt: _cs,
    roomId: _rmId,
    ...rest
  } = msg;
  return {
    ...rest,
    attachment: msg.attachment ? stripTransientAttFields(msg.attachment) : undefined,
    attachments: Array.isArray(msg.attachments)
      ? msg.attachments.map(stripTransientAttFields)
      : undefined,
  };
};

export const sanitizeGroupForStorage = (group: QGroup): QGroup => ({
  ...group,
  messages: (group.messages || []).map((m) => ({
    ...m,
    attachment: m.attachment ? stripTransientAttFields(m.attachment) : undefined,
    attachments: Array.isArray(m.attachments)
      ? m.attachments.map(stripTransientAttFields)
      : undefined,
  })),
});

/** Lưu metadata phòng vào localStorage, không ôm mảng messages[] để tránh rò/trộn tin cũ. */
export const sanitizeGroupMetadataForStorage = (group: QGroup): QGroup => ({
  ...group,
  messages: [],
});

const isDirectRoomLike = (g?: Pick<QGroup, 'id' | 'isDirect' | 'type'> | null): boolean => {
  if (!g) return false;
  const gid = String(g.id || '').trim().toLowerCase();
  if (gid.startsWith('qg-') || gid.startsWith('sgrp-')) return false;
  return Boolean(g.isDirect || g.type === 'direct' || gid.startsWith('dm-') || gid.startsWith('sdm::'));
};

export const isSameQGroup = (
  a?: Pick<QGroup, 'id' | 'code' | 'isDirect' | 'type'> | null,
  bOrId?: string | Pick<QGroup, 'id' | 'code' | 'isDirect' | 'type'> | null
): boolean => {
  if (!a || !bOrId) return false;
  if (typeof bOrId === 'string') {
    const key = bOrId.trim();
    if (!key) return false;
    const aid = String(a.id || '').trim();
    return Boolean(aid && aid === key);
  }
  const aid = String(a.id || '').trim();
  const bid = String(bOrId.id || '').trim();
  if (aid && bid) {
    return aid === bid;
  }
  const acode = String(a.code || '').trim().toUpperCase();
  const bcode = String(bOrId.code || '').trim().toUpperCase();
  if (acode && bcode && acode === bcode) {
    return !isDirectRoomLike(a) && !isDirectRoomLike(bOrId);
  }
  return false;
};

export const upsertMessageInGroups = (
  groups: QGroup[],
  groupId: string,
  msg: QGroupMessage,
  nowMs = Date.now()
): QGroup[] =>
  groups.map((g) => {
    if (!isSameQGroup(g, groupId)) return g;
    const msgs = g.messages || [];
    const idx = msgs.findIndex((m) => m.id === msg.id);
    const nextMsgs =
      idx >= 0 ? msgs.map((m, i) => (i === idx ? msg : m)) : [...msgs, msg];
    return {
      ...g,
      updatedAt: Math.max(Number(g.updatedAt) || 0, nowMs),
      messages: nextMsgs,
    };
  });

/**
 * Hợp nhất tin nhắn từ server với các tin nhắn lạc quan đang gửi / gửi lỗi hoặc vừa gửi xong trên máy khách,
 * đồng thời giữ nguyên localPreviewUrl đang phát mượt trên phiên hiện tại.
 */
export const mergeServerAndLocalMessages = (
  remoteMsgs: QGroupMessage[],
  localMsgs: QGroupMessage[] = [],
  nowMs = Date.now(),
  targetGroupId?: string
): QGroupMessage[] => {
  const localById = new Map<string, QGroupMessage>();
  for (const lm of localMsgs) {
    if (!lm?.id) continue;
    const msgRoom = String(lm.roomId || lm.groupId || '').trim();
    if (targetGroupId && msgRoom && msgRoom !== targetGroupId) continue;
    localById.set(lm.id, lm);
  }

  const mergedRemote = remoteMsgs.map((rm) => {
    const lm = rm.id ? localById.get(rm.id) : undefined;
    if (!lm) return rm;
    const preservePreviewAtt = (rAtt: any, lAtt: any) =>
      rAtt && lAtt?.localPreviewUrl
        ? { ...rAtt, localPreviewUrl: lAtt.localPreviewUrl }
        : rAtt;
    return {
      ...rm,
      deliveryStatus: lm.deliveryStatus === 'sent' ? ('sent' as const) : rm.deliveryStatus,
      attachment: preservePreviewAtt(rm.attachment, lm.attachment),
      attachments: Array.isArray(rm.attachments)
        ? rm.attachments.map((ra, idx) =>
            preservePreviewAtt(ra, Array.isArray(lm.attachments) ? lm.attachments[idx] : undefined)
          )
        : rm.attachments,
    };
  });

  const remoteIds = new Set(mergedRemote.map((m) => m.id).filter(Boolean));
  const pendingLocal = localMsgs.filter((lm) => {
    if (!lm?.id || remoteIds.has(lm.id)) return false;
    const msgRoom = String(lm.roomId || lm.groupId || '').trim();
    if (targetGroupId && msgRoom && msgRoom !== targetGroupId) return false;
    if (
      lm.deliveryStatus === 'preparing' ||
      lm.deliveryStatus === 'uploading' ||
      lm.deliveryStatus === 'sending' ||
      lm.deliveryStatus === 'failed'
    ) {
      return true;
    }
    return Boolean(lm._clientSentAt && nowMs - lm._clientSentAt < 12000);
  });

  return [...mergedRemote, ...pendingLocal];
};
