import { useState, useRef, useCallback, useMemo, useEffect } from 'react';
import type { QGroup } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { deduplicateDMsAndChannels, isGroupHidden } from './chatUtils';
import {
  getBlacklist,
  removeFromBlacklist,
  isGroupMemberOrOwner,
  flattenGroups,
  dedupMessages,
  getGroupSortTime,
  isSameQGroup,
  mergeServerAndLocalMessages,
  sanitizeGroupForStorage,
  sanitizeGroupMetadataForStorage,
} from './qgroupHelpers';
import { isGroupMuted, isConversationPinned } from '../../utils/notificationPrefs';
import { saveUserAvatarSync } from '../../utils/avatarHelper';

interface UseQGroupSyncParams {
  myEmail: string;
  myName: string;
  selectedGroupId: string;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  onOpenGroupFromToast?: (groupId: string) => void;
  hiddenGroupIds: Set<string>;
  filterTab: 'all' | 'unread' | 'groups' | 'friends' | 'invitations';
  searchQuery: string;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupSync({
  myEmail,
  myName,
  selectedGroupId,
  setSelectedGroupId,
  setShowMobileChat,
  onOpenGroupFromToast,
  hiddenGroupIds,
  filterTab,
  searchQuery,
  onShowToast,
}: UseQGroupSyncParams) {
  const [qgroups, setQgroups] = useState<QGroup[]>([]);
  const notifiedMsgIdsRef = useRef<Set<string>>(new Set());
  const hasSeededNotifsRef = useRef<boolean>(false);
  const selectedGroupIdRef = useRef<string>(selectedGroupId);
  const hiddenGroupIdsRef = useRef<Set<string>>(hiddenGroupIds);
  const qgroupsRef = useRef<QGroup[]>(qgroups);
  const onOpenGroupFromToastRef = useRef(onOpenGroupFromToast);
  const onShowToastRef = useRef(onShowToast);
  const fetchInFlightRef = useRef<Promise<void> | null>(null);

  useEffect(() => {
    selectedGroupIdRef.current = selectedGroupId;
  }, [selectedGroupId]);

  useEffect(() => {
    hiddenGroupIdsRef.current = hiddenGroupIds;
  }, [hiddenGroupIds]);

  useEffect(() => {
    qgroupsRef.current = qgroups;
  }, [qgroups]);

  useEffect(() => {
    onOpenGroupFromToastRef.current = onOpenGroupFromToast;
  }, [onOpenGroupFromToast]);

  useEffect(() => {
    onShowToastRef.current = onShowToast;
  }, [onShowToast]);

  useEffect(() => {
    notifiedMsgIdsRef.current.clear();
    hasSeededNotifsRef.current = false;
  }, [myEmail]);

  const playBeep = useCallback(() => {
    try {
      const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(780, ctx.currentTime);
      gain.gain.setValueAtTime(0.06, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.14);
    } catch {}
  }, []);

  const playMentionChime = useCallback(() => {
    try {
      const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
      const osc1 = ctx.createOscillator();
      const osc2 = ctx.createOscillator();
      const gain = ctx.createGain();
      osc1.type = 'triangle';
      osc2.type = 'triangle';
      osc1.frequency.setValueAtTime(880, ctx.currentTime);
      osc2.frequency.setValueAtTime(1174.66, ctx.currentTime + 0.08);
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
      osc1.connect(gain);
      osc2.connect(gain);
      gain.connect(ctx.destination);
      osc1.start(ctx.currentTime);
      osc1.stop(ctx.currentTime + 0.15);
      osc2.start(ctx.currentTime + 0.08);
      osc2.stop(ctx.currentTime + 0.35);
    } catch {}
  }, []);

  const syncGroupsToBackend = useCallback(async (groups: QGroup[]) => {
    try {
      // Chỉ gửi metadata phòng lên POST /documents/qgroups, TUYỆT ĐỐI không đẩy mảng messages[]
      const cleaned = groups.map((g) => {
        const { _localCreatedAt: _lc, messages: _msgs, ...metaOnly } = sanitizeGroupForStorage(g) as any;
        return metaOnly;
      });
      const res = await apiClient.fetch(`${API_BASE}/documents/qgroups`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ groups: cleaned }),
      });
      return res.ok;
    } catch {
      return false;
    }
  }, []);

  const syncSingleGroupToBackend = useCallback(
    async (group: QGroup): Promise<{ ok: boolean; group?: QGroup; error?: string }> => {
      const { _localCreatedAt: _lc, ...rest } = sanitizeGroupForStorage(group) as any;
      const cleanPayload = {
        ...rest,
        messages: Array.isArray(rest.messages) ? rest.messages.filter((m: any) => Boolean(m?.isSystem)) : [],
      };
      for (let attempt = 0; attempt < 2; attempt++) {
        try {
          const res = await apiClient.fetch(`${API_BASE}/documents/qgroups`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(cleanPayload),
          });
          const data = await res.json().catch(() => null);
          if (res.ok && data?.status !== 'error') {
            return { ok: true, group: (data?.group as QGroup) || group };
          }
          if (attempt === 1) {
            return { ok: false, error: data?.detail || data?.message || `HTTP ${res.status}` };
          }
        } catch (err: any) {
          if (attempt === 1) {
            return { ok: false, error: err?.message || 'Lỗi kết nối máy chủ.' };
          }
        }
      }
      return { ok: false, error: 'Không thể đồng bộ nhóm lên máy chủ.' };
    },
    []
  );

  const persistCleanGroups = useCallback(
    (groups: QGroup[]) => {
      const bl = getBlacklist(myEmail);
      const filtered = groups.filter((g) => !bl.has(g.id) && !bl.has(g.code));
      const cleanList = deduplicateDMsAndChannels(filtered).map((g) => ({
        ...g,
        updatedAt: getGroupSortTime(g),
      }));
      try {
        const storageKey = myEmail ? `quizgen_qgroups_${myEmail}` : 'quizgen_qgroups';
        localStorage.setItem(
          storageKey,
          JSON.stringify(cleanList.map(sanitizeGroupMetadataForStorage))
        );
      } catch {}
      return cleanList;
    },
    [myEmail]
  );

  const applyGroups = useCallback(
    (groups: QGroup[]) => {
      const cleanList = persistCleanGroups(groups);
      setQgroups(cleanList);
    },
    [persistCleanGroups]
  );

  const updateGroups = useCallback(
    (updater: (prev: QGroup[]) => QGroup[]) => {
      setQgroups((prev) => persistCleanGroups(updater(prev)));
    },
    [persistCleanGroups]
  );

  const fetchQGroups = useCallback(async () => {
    if (fetchInFlightRef.current) {
      return fetchInFlightRef.current;
    }
    const runFetch = (async () => {
    try {
      const url = myEmail
        ? `${API_BASE}/documents/qgroups?email=${encodeURIComponent(myEmail)}`
        : `${API_BASE}/documents/qgroups`;
      const res = await apiClient.fetch(url);
      if (!res.ok) return;
      const remote = await res.json();
      if (!Array.isArray(remote)) return;

      const bl = getBlacklist(myEmail);
      const remoteClean = flattenGroups(remote).filter((g) => {
        if (isGroupMemberOrOwner(g, myEmail)) {
          removeFromBlacklist(myEmail, g.id, g.code);
          return true;
        }
        return false;
      });

      const merged = deduplicateDMsAndChannels([...remoteClean]);
      const seen = new Set<string>();
      const deduped: QGroup[] = [];

      for (const g of merged) {
        if ((g as any).ownerAvatarUrl && g.ownerEmail) {
          saveUserAvatarSync(g.ownerEmail, (g as any).ownerAvatarUrl);
        }
        if ((g as any).directPartnerAvatarUrl && g.directPartnerEmail) {
          saveUserAvatarSync(g.directPartnerEmail, (g as any).directPartnerAvatarUrl);
        }
        (g.messages || []).forEach((m) => {
          if (m.senderEmail && m.senderAvatarUrl) {
            saveUserAvatarSync(m.senderEmail, m.senderAvatarUrl);
          }
        });

        const key = (g.id || g.code || '').trim();
        const isActiveMember = isGroupMemberOrOwner(g, myEmail);
        if (!key || !isActiveMember || bl.has(key)) continue;
        if (seen.has(key)) continue;
        seen.add(key);

        const cleanMsgs = dedupMessages(g.messages || []);
        const localGroup = qgroupsRef.current.find((lg) => isSameQGroup(lg, g));
        if (localGroup) {
          const localReadMsgIds = new Set<string>();
          (localGroup.messages || []).forEach((lm) => {
            if ((lm.readBy || []).some((r) => r.toLowerCase() === myEmail)) {
              if (lm.id) localReadMsgIds.add(lm.id);
            }
          });
          cleanMsgs.forEach((cm) => {
            if (cm.id && localReadMsgIds.has(cm.id)) {
              const currentReadBy = cm.readBy || [];
              if (!currentReadBy.some((r) => r.toLowerCase() === myEmail)) {
                cm.readBy = [...currentReadBy, myEmail];
              }
            }
          });
        }

        const activeSelectedId = selectedGroupIdRef.current;
        if (activeSelectedId && isSameQGroup(g, activeSelectedId)) {
          cleanMsgs.forEach((cm) => {
            const currentReadBy = cm.readBy || [];
            if (!currentReadBy.some((r) => r.toLowerCase() === myEmail)) {
              cm.readBy = [...currentReadBy, myEmail];
            }
          });
        }

        const calculatedTime = getGroupSortTime({ ...g, messages: cleanMsgs });
        const isMuted = isGroupMuted(g.id, myEmail);
        const isPinned = isConversationPinned(g.id, myEmail, g.pinnedBy);
        deduped.push({ ...g, messages: cleanMsgs, updatedAt: calculatedTime, muted: isMuted, isPinned });
      }

      const activeSelectedIdNow = selectedGroupIdRef.current;
      const isInitialSeed = !hasSeededNotifsRef.current;
      const cleanMyEmail = myEmail.toLowerCase();
      const cleanMyName = (myName || '').toLowerCase();

      deduped.forEach((g) => {
        const msgs = g.messages || [];
        if (isInitialSeed) {
          msgs.forEach((m) => {
            if (m?.id) notifiedMsgIdsRef.current.add(m.id);
          });
          return;
        }

        const unseenIncoming = msgs.filter((m) => {
          if (!m?.id || m.isSystem) return false;
          if (notifiedMsgIdsRef.current.has(m.id)) return false;
          notifiedMsgIdsRef.current.add(m.id);
          if ((m.senderEmail || '').trim().toLowerCase() === cleanMyEmail) return false;
          const readBy = (m.readBy || []).map((r) => String(r).trim().toLowerCase());
          return !readBy.includes(cleanMyEmail);
        });

        if (unseenIncoming.length === 0) return;
        if (activeSelectedIdNow && isSameQGroup(g, activeSelectedIdNow)) return;
        if (isGroupHidden(g, myEmail, hiddenGroupIdsRef.current)) return;

        const latestUnseen = unseenIncoming[unseenIncoming.length - 1];
        const lastText = (latestUnseen.text || '').toLowerCase();
        const isMentioned = Boolean(
          (cleanMyName && lastText.includes(`@${cleanMyName}`)) ||
            lastText.includes(`@${cleanMyEmail.split('@')[0]}`) ||
            lastText.includes('@all') ||
            lastText.includes('@everyone') ||
            lastText.includes('@kênh')
        );

        const isMuted = isGroupMuted(g.id, myEmail);
        const isDirectChat = Boolean(g.isDirect || g.type === 'direct');
        const categoryTag = isDirectChat
          ? '[Bạn bè]'
          : `[Nhóm #${g.name || 'Kênh học thuật'}]`;
        const senderDisplay = latestUnseen.senderName || 'Đồng nghiệp';

        const openThisGroup = () => {
          if (onOpenGroupFromToastRef.current) {
            onOpenGroupFromToastRef.current(g.id);
          } else {
            setSelectedGroupId(g.id);
            setShowMobileChat(true);
          }
        };

        if (isMentioned) {
          playMentionChime();
          onShowToastRef.current(
            'warning',
            `🔔 ${categoryTag} ${senderDisplay} đã nhắc đến bạn!`,
            latestUnseen.text || '[Tệp đính kèm]',
            openThisGroup
          );
        } else {
          if (!isMuted) playBeep();
          onShowToastRef.current(
            'info',
            `${categoryTag} Tin nhắn mới từ ${senderDisplay}`,
            latestUnseen.text || '[Tệp đính kèm]',
            openThisGroup
          );
        }
      });

      hasSeededNotifsRef.current = true;

      updateGroups((prevGroups) => {
        const nowMs = Date.now();
        const nextList = deduped.map((rg) => {
          const localMatch = prevGroups.find((lg) => isSameQGroup(lg, rg.id));
          if (!localMatch) return rg;
          const mergedMsgs = mergeServerAndLocalMessages(
            rg.messages || [],
            localMatch.messages || [],
            nowMs,
            rg.id
          );
          return {
            ...rg,
            messages: mergedMsgs,
            updatedAt: getGroupSortTime({ ...rg, messages: mergedMsgs }),
          };
        });

        // Bảo vệ các nhóm mới vừa tạo optimistically trên client trong vòng 25 giây
        // khỏi bị fetchQGroups() chạy song song ghi đè làm biến mất.
        const pendingCreatedLocal = prevGroups.filter((lg) => {
          if (deduped.some((rg) => isSameQGroup(lg, rg))) return false;
          if (bl.has(lg.id) || (lg.code && bl.has(lg.code))) return false;
          const createdTs = Number((lg as any)._localCreatedAt || 0);
          return createdTs > 0 && nowMs - createdTs < 25000;
        });

        return [...pendingCreatedLocal, ...nextList];
      });
    } catch {}
    })();
    fetchInFlightRef.current = runFetch;
    try {
      await runFetch;
    } finally {
      if (fetchInFlightRef.current === runFetch) {
        fetchInFlightRef.current = null;
      }
    }
  }, [myEmail, myName, updateGroups, playBeep, playMentionChime, setSelectedGroupId, setShowMobileChat]);

  const sortedGroups = useMemo(() => {
    return qgroups
      .filter((g) => {
        const matchesSearch =
          !searchQuery ||
          g.name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
          g.code?.toLowerCase().includes(searchQuery.toLowerCase()) ||
          g.directPartnerName?.toLowerCase().includes(searchQuery.toLowerCase()) ||
          g.directPartnerEmail?.toLowerCase().includes(searchQuery.toLowerCase());
        if (!matchesSearch) return false;
        if (filterTab === 'groups') return !g.isDirect;
        if (filterTab === 'friends') return g.isDirect;
        if (filterTab === 'unread') {
          const msgs = g.messages || [];
          const last = msgs[msgs.length - 1];
          return Boolean(
            last &&
              last.senderEmail?.toLowerCase() !== myEmail &&
              !(last.readBy || []).some((r) => r.toLowerCase() === myEmail)
          );
        }
        return true;
      })
      .sort((a, b) => {
        const aPinned = Boolean(a.isPinned || isConversationPinned(a.id, myEmail, a.pinnedBy));
        const bPinned = Boolean(b.isPinned || isConversationPinned(b.id, myEmail, b.pinnedBy));
        if (aPinned && !bPinned) return -1;
        if (!aPinned && bPinned) return 1;
        return getGroupSortTime(b) - getGroupSortTime(a);
      });
  }, [qgroups, searchQuery, filterTab, myEmail, hiddenGroupIds]);

  const unreadCount = useMemo(() => {
    return qgroups
      .filter((g) => !isGroupHidden(g, myEmail, hiddenGroupIds))
      .filter((g) => {
        const msgs = g.messages || [];
        const last = msgs[msgs.length - 1];
        return Boolean(
          last &&
            last.senderEmail?.toLowerCase() !== myEmail &&
            !(last.readBy || []).some((r) => r.toLowerCase() === myEmail)
        );
      }).length;
  }, [qgroups, myEmail, hiddenGroupIds]);

  return {
    qgroups,
    setQgroups,
    applyGroups,
    updateGroups,
    syncGroupsToBackend,
    syncSingleGroupToBackend,
    fetchQGroups,
    sortedGroups,
    unreadCount,
  };
}
