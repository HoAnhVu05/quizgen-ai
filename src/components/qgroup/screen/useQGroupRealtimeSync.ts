import React, { useEffect, useCallback, useRef } from 'react';
import type { QGroup } from '../../../types';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { runCommand } from '../../../services/quantaCommandRegistry';
import { realtimeClient, type RealtimeEvent } from '../../../services/realtimeClient';
import { getGroupHideTokens, resolveChatDisplayInfo } from '../chatUtils';
import { isSameQGroup, upsertMessageInGroups, sanitizeGroupMetadataForStorage } from '../qgroupHelpers';
import type { ConfirmDialogState } from './useQGroupStudyGroups';

interface UseQGroupRealtimeSyncArgs {
  myEmail: string;
  qgroups: QGroup[];
  qgroupsRef: React.MutableRefObject<QGroup[]>;
  selectedGroupId: string;
  selectedGroupIdRef: React.MutableRefObject<string>;
  activeGroupId?: string;
  isStudyChannelActive: boolean;
  setQgroups: React.Dispatch<React.SetStateAction<QGroup[]>>;
  updateGroups: (fn: (prev: QGroup[]) => QGroup[]) => void;
  fetchQGroups: () => Promise<void> | void;
  fetchStudyGroups: () => Promise<void> | void;
  fetchStudyChannelMessages: (groupId: string) => Promise<void> | void;
  fetchGroupInvitations: () => Promise<void> | void;
  fetchFriendRequests: () => Promise<void> | void;
  applyActiveHuddleRooms: (rooms: any) => void;
  fetchActiveHuddles: () => Promise<void> | void;
  setSelectedGroupId: (id: string) => void;
  setSelectedStudyGroupId: (id: string) => void;
  setOpenCreateStudyModal: (open: boolean) => void;
  setShowMobileChat: (show: boolean) => void;
  setMenuGroupId: (id: string | null) => void;
  setHiddenGroupIds: React.Dispatch<React.SetStateAction<Set<string>>>;
  setConfirmDialog: React.Dispatch<React.SetStateAction<ConfirmDialogState | null>>;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupRealtimeSync(args: UseQGroupRealtimeSyncArgs) {
  const {
    myEmail,
    qgroups,
    qgroupsRef,
    selectedGroupId,
    selectedGroupIdRef,
    activeGroupId,
    isStudyChannelActive,
    setQgroups,
    updateGroups,
    fetchQGroups,
    fetchStudyGroups,
    fetchStudyChannelMessages,
    fetchGroupInvitations,
    fetchFriendRequests,
    applyActiveHuddleRooms,
    fetchActiveHuddles,
    setSelectedGroupId,
    setSelectedStudyGroupId,
    setOpenCreateStudyModal,
    setShowMobileChat,
    setMenuGroupId,
    setHiddenGroupIds,
    setConfirmDialog,
    onShowToast,
  } = args;

  const handleClearChatMessages = useCallback(
    (group: QGroup) => {
      if (!group?.id) return;
      const info = resolveChatDisplayInfo(group, myEmail);
      setConfirmDialog({
        isOpen: true,
        title: 'Xóa toàn bộ tin nhắn đoạn chat',
        message: `Thầy/Cô có chắc muốn xóa toàn bộ tin nhắn trong cuộc trò chuyện với "${info.displayName || group.name}"? Thao tác này không thể hoàn tác.`,
        confirmText: 'Xóa toàn bộ tin nhắn',
        variant: 'danger',
        onConfirm: async () => {
          setConfirmDialog(null);
          try {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(group.id)}/messages`,
              { method: 'DELETE', headers: { 'X-User-Email': myEmail } }
            );
            if (!res.ok) {
              onShowToast('error', 'Không thể xóa tin nhắn', 'Máy chủ từ chối thao tác xóa lịch sử trò chuyện.');
              return;
            }
            updateGroups((prev) => prev.map((g) => (isSameQGroup(g, group.id) ? { ...g, messages: [] } : g)));
            onShowToast('success', 'Đã xóa tin nhắn', 'Toàn bộ tin nhắn trong cuộc trò chuyện đã được xóa.');
          } catch {
            onShowToast('error', 'Lỗi kết nối', 'Không thể kết nối máy chủ để xóa tin nhắn.');
          }
        },
      });
    },
    [myEmail, setConfirmDialog, updateGroups, onShowToast]
  );

  const handleHideGroup = useCallback(
    (groupOrId: QGroup | string) => {
      const targetGroup =
        typeof groupOrId === 'string'
          ? qgroups.find((g) => g.id === groupOrId || g.code === groupOrId)
          : groupOrId;
      const targetId = typeof groupOrId === 'string' ? groupOrId : groupOrId.id;
      const tokens = targetGroup ? getGroupHideTokens(targetGroup, myEmail) : [targetId];

      setHiddenGroupIds((prev) => {
        const next = new Set(prev);
        tokens.forEach((t) => next.add(t));
        try {
          localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...next]));
        } catch {}
        return next;
      });
      if (selectedGroupId && tokens.includes(selectedGroupId)) {
        setSelectedGroupId('');
        setShowMobileChat(false);
      }
      setMenuGroupId(null);
      onShowToast('info', 'Đã ẩn đoạn chat', 'Bạn có thể mở lại bất cứ lúc nào từ mục Cuộc trò chuyện đã ẩn ở cột trái.');
    },
    [qgroups, myEmail, selectedGroupId, setHiddenGroupIds, setSelectedGroupId, setShowMobileChat, setMenuGroupId, onShowToast]
  );

  const handleUnhideGroup = useCallback(
    (groupId: string) => {
      const targetGroup = qgroups.find((g) => g.id === groupId || g.code === groupId);
      const tokensToRemove = new Set<string>([
        groupId,
        ...(targetGroup ? getGroupHideTokens(targetGroup, myEmail) : []),
      ]);
      setHiddenGroupIds((prev) => {
        const next = new Set(prev);
        tokensToRemove.forEach((t) => next.delete(t));
        try {
          localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...next]));
        } catch {}
        return next;
      });
      onShowToast('success', 'Đã hiện lại đoạn chat', 'Đoạn chat đã xuất hiện trở lại trong danh sách.');
    },
    [qgroups, myEmail, setHiddenGroupIds, onShowToast]
  );

  const handleHideGroupRef = useRef(handleHideGroup);
  handleHideGroupRef.current = handleHideGroup;
  const handleUnhideGroupRef = useRef(handleUnhideGroup);
  handleUnhideGroupRef.current = handleUnhideGroup;

  const markGroupAsRead = useCallback(
    (groupId: string) => {
      if (!groupId || !myEmail) return;
      setQgroups((prev) => {
        let changed = false;
        const next = prev.map((g) => {
          if (!isSameQGroup(g, groupId)) return g;
          const msgs = (g.messages || []).map((m) => {
            const readBy = m.readBy || [];
            if (!readBy.some((r) => r.toLowerCase() === myEmail)) {
              changed = true;
              return { ...m, readBy: [...readBy, myEmail] };
            }
            return m;
          });
          return changed ? { ...g, messages: msgs } : g;
        });
        if (changed) {
          try {
            localStorage.setItem(`quizgen_qgroups_${myEmail}`, JSON.stringify(next.map(sanitizeGroupMetadataForStorage)));
          } catch {}
        }
        return changed ? next : prev;
      });
      void runCommand('qgroup.sendMessage', {
        action: 'mark_read', groupId, userEmail: myEmail, skipVisual: true, skipNavigate: true, silentSync: true,
      }).catch(() => {});
    },
    [myEmail, setQgroups]
  );

  useEffect(() => {
    const onOpenGroup = (ev: Event) => {
      const gid = String((ev as CustomEvent)?.detail?.groupId || '').trim();
      if (!gid) return;
      setOpenCreateStudyModal(false);
      setSelectedStudyGroupId('');
      setSelectedGroupId(gid);
      setShowMobileChat(true);
    };
    window.addEventListener('quizgen:open-group', onOpenGroup);
    return () => window.removeEventListener('quizgen:open-group', onOpenGroup);
  }, [setOpenCreateStudyModal, setSelectedStudyGroupId, setSelectedGroupId, setShowMobileChat]);

  useEffect(() => {
    const onMuteToggled = (ev: Event) => {
      const detail = (ev as CustomEvent<{ groupId?: string; isNowMuted?: boolean }>)?.detail;
      const gid = String(detail?.groupId || '').trim();
      if (!gid || typeof detail?.isNowMuted !== 'boolean') return;
      updateGroups((prev) => prev.map((g) => (g.id === gid ? { ...g, muted: detail.isNowMuted } : g)));
    };
    const onPinToggled = (ev: Event) => {
      const detail = (ev as CustomEvent<{ groupId?: string; isNowPinned?: boolean }>)?.detail;
      const gid = String(detail?.groupId || '').trim();
      if (!gid || typeof detail?.isNowPinned !== 'boolean') return;
      const nextPinned = detail.isNowPinned;
      const cleanMyEmail = myEmail.toLowerCase().trim();
      updateGroups((prev) =>
        prev.map((g) => {
          if (g.id !== gid) return g;
          const currentList = (g.pinnedBy || []).map((e) => e.toLowerCase());
          const nextPinnedBy = nextPinned
            ? Array.from(new Set([...currentList, ...(cleanMyEmail ? [cleanMyEmail] : [])]))
            : currentList.filter((e) => e !== cleanMyEmail);
          return { ...g, isPinned: nextPinned, pinnedBy: nextPinnedBy };
        })
      );
    };
    window.addEventListener('quizgen:mute-toggled', onMuteToggled);
    window.addEventListener('quizgen:pin-toggled', onPinToggled);
    return () => {
      window.removeEventListener('quizgen:mute-toggled', onMuteToggled);
      window.removeEventListener('quizgen:pin-toggled', onPinToggled);
    };
  }, [updateGroups, myEmail]);

  useEffect(() => {
    try {
      if (selectedGroupId) {
        sessionStorage.setItem('qgroup_selected_group_id', selectedGroupId);
        localStorage.setItem('qgroup_selected_group_id', selectedGroupId);
      } else {
        sessionStorage.removeItem('qgroup_selected_group_id');
        localStorage.removeItem('qgroup_selected_group_id');
      }
    } catch {}
  }, [selectedGroupId]);

  useEffect(() => {
    void fetchQGroups();
    void fetchGroupInvitations();
    void fetchFriendRequests();
    void fetchActiveHuddles();

    let lastSyncAt = Date.now();
    let groupTimer: number | null = null;
    let inviteTimer: number | null = null;
    let friendTimer: number | null = null;

    const scheduleGroupsSync = () => {
      if (groupTimer !== null) window.clearTimeout(groupTimer);
      groupTimer = window.setTimeout(() => { groupTimer = null; lastSyncAt = Date.now(); void fetchQGroups(); }, 150);
    };
    const scheduleInviteSync = () => {
      if (inviteTimer !== null) window.clearTimeout(inviteTimer);
      inviteTimer = window.setTimeout(() => { inviteTimer = null; void fetchGroupInvitations(); void fetchQGroups(); }, 150);
    };
    const scheduleFriendSync = () => {
      if (friendTimer !== null) window.clearTimeout(friendTimer);
      friendTimer = window.setTimeout(() => { friendTimer = null; void fetchFriendRequests(); void fetchQGroups(); }, 150);
    };

    const handleSync = (ev?: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.domain === 'study_groups' || detail?.domain === 'studyGroup') { void fetchStudyGroups(); return; }
      if (detail?.muted !== undefined && detail?.targetId) {
        updateGroups((prev) => prev.map((g) => (isSameQGroup(g, detail.targetId) ? { ...g, muted: Boolean(detail.muted) } : g)));
        return;
      }
      if (detail?.createdGroup && detail.createdGroup.id) {
        const created = detail.createdGroup as QGroup;
        updateGroups((prev) => (prev.some((g) => isSameQGroup(g, created)) ? prev.map((g) => (isSameQGroup(g, created) ? { ...g, ...created } : g)) : [created, ...prev]));
        if (detail?.select !== false) setSelectedGroupId(created.id);
        return;
      }
      if (detail?.action === 'clear_messages' && (detail?.groupId || detail?.targetId)) {
        const clrId = String(detail.groupId || detail.targetId);
        updateGroups((prev) => prev.map((g) => (isSameQGroup(g, clrId) ? { ...g, messages: [] } : g)));
        return;
      }
      if (detail?.deletedGroupId) {
        const delId = String(detail.deletedGroupId);
        updateGroups((prev) => prev.filter((g) => !isSameQGroup(g, delId)));
        if (selectedGroupIdRef.current === delId) setSelectedGroupId('');
        return;
      }
      if (detail?.hiddenGroupId || (detail?.action === 'hide_chat' && (detail?.groupId || detail?.targetId))) {
        const targetHideId = String(detail.hiddenGroupId || detail.groupId || detail.targetId);
        if (detail?.hidden === false) handleUnhideGroupRef.current(targetHideId);
        else handleHideGroupRef.current(targetHideId);
        return;
      }
      if ((detail?.newMessage && detail?.targetId) || (detail?.action === 'send_message' && (detail?.targetId || detail?.groupId))) {
        const msgTargetId = String(detail.targetId || detail.groupId || '').trim();
        if (detail?.newMessage && qgroupsRef.current.some((g) => isSameQGroup(g, msgTargetId))) {
          updateGroups((prev) => upsertMessageInGroups(prev, msgTargetId, detail.newMessage));
        } else {
          scheduleGroupsSync();
        }
        if (detail?.select !== false && msgTargetId) {
          setOpenCreateStudyModal(false);
          setSelectedStudyGroupId('');
          setSelectedGroupId(msgTargetId);
          setShowMobileChat(true);
        }
        return;
      }
      scheduleGroupsSync();
      void fetchStudyGroups();
      void fetchGroupInvitations();
      void fetchFriendRequests();
    };

    const handleRealtimeEvent = (evt: RealtimeEvent) => {
      if (!evt?.type) return;
      if (evt.type === 'connected') { if (evt.payload?.rooms) applyActiveHuddleRooms(evt.payload.rooms); return; }
      if (evt.type === 'huddle.updated') {
        if (evt.payload?.rooms) applyActiveHuddleRooms(evt.payload.rooms);
        else void fetchActiveHuddles();
        return;
      }
      if (evt.type === 'qgroup.message' || evt.type === 'qgroup.read') scheduleGroupsSync();
      else if (evt.type === 'qgroup.updated') {
        scheduleGroupsSync();
        void fetchStudyGroups();
        const evtGid = String(evt.payload?.groupId || '').trim();
        if (evtGid && evtGid === activeGroupId && isStudyChannelActive) void fetchStudyChannelMessages(evtGid);
        else if (activeGroupId && isStudyChannelActive) void fetchStudyChannelMessages(activeGroupId);
      } else if (evt.type === 'invitation.updated') scheduleInviteSync();
      else if (evt.type === 'friend_request.updated') scheduleFriendSync();
    };

    const handleVisibility = () => {
      if (document.visibilityState === 'visible' && Date.now() - lastSyncAt > 10000) {
        lastSyncAt = Date.now();
        void fetchQGroups();
        void fetchGroupInvitations();
        void fetchFriendRequests();
        void fetchActiveHuddles();
      }
    };

    realtimeClient.connect(myEmail, apiClient.getAccessToken());
    const unsubRealtime = realtimeClient.subscribe(handleRealtimeEvent);
    window.addEventListener('quanta:qgroup-sync', handleSync);
    document.addEventListener('visibilitychange', handleVisibility);

    const iv = setInterval(() => {
      if (realtimeClient.isConnected() || document.visibilityState !== 'visible') return;
      lastSyncAt = Date.now();
      void fetchQGroups();
      void fetchGroupInvitations();
      void fetchFriendRequests();
      void fetchActiveHuddles();
    }, 30000);

    return () => {
      unsubRealtime();
      window.removeEventListener('quanta:qgroup-sync', handleSync);
      document.removeEventListener('visibilitychange', handleVisibility);
      if (groupTimer !== null) window.clearTimeout(groupTimer);
      if (inviteTimer !== null) window.clearTimeout(inviteTimer);
      if (friendTimer !== null) window.clearTimeout(friendTimer);
      clearInterval(iv);
    };
  }, [myEmail, fetchQGroups, fetchGroupInvitations, fetchFriendRequests, applyActiveHuddleRooms, fetchActiveHuddles, updateGroups]);

  return {
    handleClearChatMessages,
    handleHideGroup,
    handleUnhideGroup,
    markGroupAsRead,
  };
}
