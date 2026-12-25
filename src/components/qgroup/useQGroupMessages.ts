import { useState, useCallback } from 'react';
import type { QGroup, QGroupMessage } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';
import { isConversationPinned } from '../../utils/notificationPrefs';
import { isSameQGroup } from './qgroupHelpers';

interface UseQGroupMessagesParams {
  activeGroup: QGroup | null;
  qgroups: QGroup[];
  myEmail: string;
  applyGroups: (groups: QGroup[]) => void;
  syncGroupsToBackend: (groups: QGroup[]) => Promise<boolean | void>;
  textareaRef: React.RefObject<HTMLTextAreaElement>;
  setConfirmDialog: (dialog: {
    isOpen: boolean;
    title: string;
    message: string;
    confirmText?: string;
    variant?: 'danger' | 'warning' | 'info';
    onConfirm: () => void;
  } | null) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupMessages({
  activeGroup,
  qgroups,
  myEmail,
  applyGroups,
  syncGroupsToBackend,
  textareaRef,
  setConfirmDialog,
  onShowToast,
}: UseQGroupMessagesParams) {
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [replyingToMessage, setReplyingToMessage] = useState<QGroupMessage | null>(null);
  const [highlightedMsgId, setHighlightedMsgId] = useState<string | null>(null);
  const [activePinnedIdx, setActivePinnedIdx] = useState(0);

  const handleToggleReaction = useCallback(
    async (msgId: string, emoji: string) => {
      if (!activeGroup) return;
      const updated = qgroups.map((g) => {
        if (g.id !== activeGroup.id) return g;
        const msgs = (g.messages || []).map((m) => {
          if (m.id !== msgId) return m;
          const currentReactions = { ...(m.reactions || {}) };
          const userList = currentReactions[emoji] || [];
          if (userList.includes(myEmail)) {
            currentReactions[emoji] = userList.filter((u) => u !== myEmail);
            if (currentReactions[emoji].length === 0) {
              delete currentReactions[emoji];
            }
          } else {
            currentReactions[emoji] = [...userList, myEmail];
          }
          return { ...m, reactions: currentReactions };
        });
        return { ...g, messages: msgs };
      });
      applyGroups(updated);

      try {
        const cmdRes = await runCommand('qgroup.sendMessage', {
          action: 'react_message',
          groupId: activeGroup.id,
          messageId: msgId,
          emoji,
          userEmail: myEmail,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) {
          console.error('Failed to sync message reaction to backend:', cmdRes.error);
        }
      } catch (err) {
        console.error('Failed to sync message reaction to backend:', err);
      }
    },
    [activeGroup, qgroups, myEmail, applyGroups]
  );

  const handleStartReply = useCallback((msg: QGroupMessage) => {
    setReplyingToMessage(msg);
    textareaRef.current?.focus();
  }, [textareaRef]);

  const handleJumpToMessage = useCallback(
    (msgId?: string) => {
      if (!msgId) return;
      const el = document.getElementById(`chat-msg-${msgId}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        setHighlightedMsgId(msgId);
        setTimeout(() => {
          setHighlightedMsgId((curr) => (curr === msgId ? null : curr));
        }, 2500);
      } else {
        onShowToast('info', 'Không tìm thấy tin nhắn gốc', 'Tin nhắn có thể ở kênh khác hoặc đã bị xóa.');
      }
    },
    [onShowToast]
  );

  const handleStartEditMessage = useCallback((msg: QGroupMessage) => {
    setEditingMessageId(msg.id);
    setEditText(msg.text || '');
  }, []);

  const handleSaveEditMessage = useCallback(
    async (msgId: string) => {
      if (!activeGroup || !editText.trim()) return;
      const textToSave = editText.trim();
      const updated = qgroups.map((g) => {
        if (g.id !== activeGroup.id) return g;
        const msgs = (g.messages || []).map((m) => {
          if (m.id !== msgId) return m;
          return { ...m, text: textToSave, isEdited: true };
        });
        return { ...g, messages: msgs };
      });
      applyGroups(updated);
      setEditingMessageId(null);
      setEditText('');
      onShowToast('success', 'Đã cập nhật', 'Nội dung tin nhắn đã được chỉnh sửa.');

      try {
        const cmdRes = await runCommand('qgroup.sendMessage', {
          action: 'edit_message',
          groupId: activeGroup.id,
          messageId: msgId,
          text: textToSave,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) {
          console.error('Failed to sync edited message to backend:', cmdRes.error);
        }
      } catch (err) {
        console.error('Failed to sync edited message to backend:', err);
      }
    },
    [activeGroup, qgroups, editText, applyGroups, onShowToast]
  );

  const handleRecallMessage = useCallback(
    (msgId: string) => {
      if (!activeGroup) return;
      const baseMsgId = String(msgId || '').replace(/-att-\d+$/, '');
      setConfirmDialog({
        isOpen: true,
        title: 'Thu hồi tin nhắn',
        message: 'Tin nhắn và tệp đính kèm này sẽ được thu hồi đối với tất cả thành viên trong cuộc trò chuyện.',
        confirmText: 'Thu hồi tin nhắn',
        variant: 'warning',
        onConfirm: async () => {
          const updated = qgroups.map((g) => {
            if (g.id !== activeGroup.id) return g;
            const msgs = (g.messages || []).map((m) => {
              if (m.id !== msgId && m.id !== baseMsgId) return m;
              return {
                ...m,
                text: 'Tin nhắn đã được thu hồi',
                isRecalled: true,
                attachment: undefined,
                attachments: undefined,
                sharedPost: undefined,
                reactions: undefined,
                isPinned: false,
              };
            });
            return { ...g, messages: msgs };
          });
          applyGroups(updated);
          onShowToast('info', 'Đã thu hồi tin nhắn', 'Tin nhắn đã được thu hồi đối với mọi người trong phòng chat.');

          try {
            const cmdRes = await runCommand('qgroup.sendMessage', {
              action: 'delete_message',
              recall: true,
              groupId: activeGroup.id,
              messageId: baseMsgId || msgId,
              skipVisual: true,
              skipNavigate: true,
              silentSync: true,
            });
            if (!cmdRes.ok) {
              console.error('Failed to sync recalled message to backend:', cmdRes.error);
            }
          } catch (err) {
            console.error('Failed to sync recalled message to backend:', err);
          }
        },
      });
    },
    [activeGroup, qgroups, applyGroups, setConfirmDialog, onShowToast]
  );

  const handleDeleteMessage = useCallback(
    (msgId: string) => {
      if (!activeGroup) return;
      setConfirmDialog({
        isOpen: true,
        title: 'Xóa tin nhắn',
        message: 'Bạn có chắc chắn muốn xóa tin nhắn này vĩnh viễn khỏi cuộc trò chuyện?',
        confirmText: 'Xóa tin nhắn',
        variant: 'danger',
        onConfirm: async () => {
          const updated = qgroups.map((g) => {
            if (g.id !== activeGroup.id) return g;
            const msgs = (g.messages || []).filter((m) => m.id !== msgId);
            return { ...g, messages: msgs };
          });
          applyGroups(updated);
          onShowToast('info', 'Đã xóa tin nhắn', 'Tin nhắn đã được xóa khỏi cuộc trò chuyện.');
          try {
            const cmdRes = await runCommand('qgroup.sendMessage', {
              action: 'delete_message',
              recall: false,
              groupId: activeGroup.id,
              messageId: msgId,
              skipVisual: true,
              skipNavigate: true,
              silentSync: true,
            });
            if (!cmdRes.ok) {
              console.error('Failed to sync deleted message to backend:', cmdRes.error);
            }
          } catch (err) {
            console.error('Failed to sync deleted message to backend:', err);
          }
        },
      });
    },
    [activeGroup, qgroups, applyGroups, syncGroupsToBackend, setConfirmDialog, onShowToast]
  );

  const handleDeleteSingleAttachment = useCallback(
    (msgId: string, attIdentifier: string | number) => {
      if (!activeGroup) return;
      const targetMsg = (activeGroup.messages || []).find((m) => m.id === msgId);
      if (!targetMsg) return;

      const currentAttachments: any[] =
        targetMsg.attachments && targetMsg.attachments.length > 0
          ? targetMsg.attachments
          : targetMsg.attachment
          ? [targetMsg.attachment]
          : [];

      const targetAtt = currentAttachments.find(
        (att, idx) =>
          att.id === attIdentifier ||
          idx === attIdentifier ||
          `${targetMsg.id}-att-${idx}` === attIdentifier
      );
      const attName = targetAtt?.name || 'tệp này';

      setConfirmDialog({
        isOpen: true,
        title: 'Xóa tệp đính kèm',
        message: `Bạn có chắc chắn muốn xóa "${attName}" khỏi tin nhắn này?`,
        confirmText: 'Xóa tệp',
        variant: 'danger',
        onConfirm: async () => {
          const remaining = currentAttachments.filter(
            (att, idx) =>
              att.id !== attIdentifier &&
              idx !== attIdentifier &&
              `${targetMsg.id}-att-${idx}` !== attIdentifier
          );

          const shouldRecall =
            remaining.length === 0 && (!targetMsg.text || targetMsg.text.trim() === '');

          const updated = qgroups.map((g) => {
            if (g.id !== activeGroup.id) return g;
            const msgs = (g.messages || []).map((m) => {
              if (m.id !== msgId) return m;
              if (shouldRecall) {
                return {
                  ...m,
                  text: 'Tin nhắn đã được thu hồi',
                  isRecalled: true,
                  attachment: undefined,
                  attachments: undefined,
                };
              }
              return {
                ...m,
                attachments: remaining,
                attachment: remaining[0] || undefined,
              };
            });
            return { ...g, messages: msgs };
          });

          applyGroups(updated);
          onShowToast('info', 'Đã xóa tệp', `Đã xóa 1 tệp đính kèm khỏi tin nhắn.`);

          try {
            if (shouldRecall) {
              const cmdRes = await runCommand('qgroup.sendMessage', {
                action: 'delete_message',
                recall: true,
                groupId: activeGroup.id,
                messageId: msgId,
                skipVisual: true,
                skipNavigate: true,
                silentSync: true,
              });
              if (!cmdRes.ok) {
                console.error('Failed to sync deleted attachment to server:', cmdRes.error);
              }
            } else {
              const cmdRes = await runCommand('qgroup.sendMessage', {
                action: 'edit_message',
                groupId: activeGroup.id,
                messageId: msgId,
                attachments: remaining,
                skipVisual: true,
                skipNavigate: true,
                silentSync: true,
              });
              if (!cmdRes.ok) {
                console.error('Failed to sync deleted attachment to server:', cmdRes.error);
              }
            }
          } catch (err) {
            console.error('Failed to sync deleted attachment to server:', err);
          }
        },
      });
    },
    [activeGroup, qgroups, applyGroups, syncGroupsToBackend, setConfirmDialog, onShowToast]
  );

  const handleTogglePinMessage = useCallback(
    async (msgId: string) => {
      if (!activeGroup) return;
      let nowPinned = false;
      const updated = qgroups.map((g) => {
        if (g.id !== activeGroup.id) return g;
        const msgs = (g.messages || []).map((m) => {
          if (m.id !== msgId) return m;
          nowPinned = !m.isPinned;
          return { ...m, isPinned: nowPinned };
        });
        return { ...g, messages: msgs };
      });
      applyGroups(updated);
      onShowToast(
        'info',
        nowPinned ? 'Đã ghim tin nhắn' : 'Đã bỏ ghim',
        nowPinned
          ? 'Tin nhắn đã được ghim lên đầu cuộc trò chuyện'
          : 'Đã bỏ ghim tin nhắn'
      );

      try {
        const cmdRes = await runCommand('qgroup.sendMessage', {
          action: 'pin_message',
          groupId: activeGroup.id,
          messageId: msgId,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) {
          console.error('Failed to sync pin status to backend:', cmdRes.error);
        }
      } catch (err) {
        console.error('Failed to sync pin status to backend:', err);
      }
    },
    [activeGroup, qgroups, applyGroups, onShowToast]
  );

  const handleTogglePinConversation = useCallback(
    (group: QGroup) => {
      const cleanMyEmail = myEmail.toLowerCase().trim();
      const nowPinned = !isConversationPinned(group.id, cleanMyEmail, group.pinnedBy);
      const updated = qgroups.map((g) => {
        if (!isSameQGroup(g, group)) return g;
        const currentList = (g.pinnedBy || []).map((e) => e.toLowerCase());
        let nextPinnedBy: string[];
        if (nowPinned) {
          nextPinnedBy = Array.from(new Set([...currentList, cleanMyEmail]));
        } else {
          nextPinnedBy = currentList.filter((e) => e !== cleanMyEmail);
        }
        return {
          ...g,
          isPinned: nowPinned,
          pinnedBy: nextPinnedBy,
        };
      });
      applyGroups(updated);
      const pinnedGroup = updated.find((g) => isSameQGroup(g, group.id));
      void runCommand('qgroup.setPin', {
        groupId: group.id,
        pinned: nowPinned,
        userEmail: cleanMyEmail,
        currentRemotePinnedBy: group.pinnedBy,
        pinnedBy: pinnedGroup?.pinnedBy || [],
        syncToServer: true,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      }).catch(() => {});
      onShowToast(
        'info',
        nowPinned ? 'Đã ghim hội thoại' : 'Đã bỏ ghim hội thoại',
        nowPinned
          ? `"${group.name || group.directPartnerName}" được ghim lên đầu danh sách`
          : `Đã bỏ ghim "${group.name || group.directPartnerName}"`
      );
    },
    [qgroups, myEmail, applyGroups, onShowToast]
  );

  return {
    editingMessageId,
    setEditingMessageId,
    editText,
    setEditText,
    replyingToMessage,
    setReplyingToMessage,
    highlightedMsgId,
    activePinnedIdx,
    setActivePinnedIdx,
    handleToggleReaction,
    handleStartReply,
    handleJumpToMessage,
    handleStartEditMessage,
    handleSaveEditMessage,
    handleRecallMessage,
    handleDeleteMessage,
    handleDeleteSingleAttachment,
    handleTogglePinMessage,
    handleTogglePinConversation,
  };
}
