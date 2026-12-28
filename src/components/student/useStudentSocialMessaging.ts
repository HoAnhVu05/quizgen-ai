import { useCallback } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { QGroup, QGroupAttachment, QGroupMessage, UserProfile } from '../../types';
import { mapRawStudyOrDmMessage } from './studentQGroupHelpers';

export function useStudentSocialMessaging(params: {
  activeGroup: QGroup | null;
  assignmentsByGroupId: Record<string, any[]>;
  currentUser: UserProfile;
  myEmail: string;
  myName: string;
  replyingToMessage: QGroupMessage | null;
  setReplyingToMessage: (m: QGroupMessage | null) => void;
  setMessagesByKey: React.Dispatch<React.SetStateAction<Record<string, QGroupMessage[]>>>;
  setEditingMessageId: (id: string | null) => void;
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}) {
  const {
    activeGroup,
    assignmentsByGroupId,
    currentUser,
    myEmail,
    myName,
    replyingToMessage,
    setReplyingToMessage,
    setMessagesByKey,
    setEditingMessageId,
    onShowToast,
  } = params;

  const sendMessage = useCallback(
    async (text: string, sentAttachments: QGroupAttachment[] = []) => {
      if (!activeGroup) return;
      const cleanText = text.trim();
      if (!cleanText && sentAttachments.length === 0) return;

      const replyPayload = replyingToMessage
        ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: replyingToMessage.text || '' }
        : undefined;

      const itemsToSend: Array<{ text: string; att?: QGroupAttachment }> =
        sentAttachments.length > 0
          ? sentAttachments.map((att, idx) => ({ text: idx === 0 ? cleanText : '', att }))
          : [{ text: cleanText }];

      const targetGroupId = activeGroup.id;
      const isDirectChat = Boolean(activeGroup.isDirect && activeGroup.directPartnerEmail);
      const partnerEmail = isDirectChat ? String(activeGroup.directPartnerEmail || '').toLowerCase() : '';
      const partnerName = activeGroup.directPartnerName || activeGroup.name;
      const partnerTitle = activeGroup.department || 'Sinh viên';
      const partnerAvatarUrl = activeGroup.directPartnerAvatarUrl || '';
      setReplyingToMessage(null);

      for (const item of itemsToSend) {
        const clientMsgId = `opt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
        const optimisticMsg: QGroupMessage = {
          id: clientMsgId,
          groupId: targetGroupId,
          roomId: targetGroupId,
          senderEmail: myEmail,
          senderName: myName,
          senderTitle: 'Sinh viên',
          senderAvatarUrl: currentUser.avatarUrl || '',
          text: item.text,
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          attachment: item.att,
          attachments: item.att ? [item.att] : undefined,
          replyTo: replyPayload,
          deliveryStatus: 'sending',
          _clientSentAt: Date.now(),
        };
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: [...(prev[targetGroupId] || []), optimisticMsg],
        }));

        try {
          const url = isDirectChat
            ? `${API_BASE}/student/social/dm/${encodeURIComponent(partnerEmail)}/messages`
            : `${API_BASE}/student/groups/${encodeURIComponent(targetGroupId)}/messages`;
          const payload = isDirectChat
            ? {
                text: item.text,
                sender_name: myName,
                sender_title: 'Sinh viên',
                sender_avatar_url: currentUser.avatarUrl || '',
                partner_name: partnerName,
                partner_title: partnerTitle,
                partner_avatar_url: partnerAvatarUrl,
                attachment: item.att || null,
                reply_to: replyPayload || null,
              }
            : {
                text: item.text,
                sender_name: myName,
                sender_title: 'Sinh viên',
                sender_avatar_url: currentUser.avatarUrl || '',
                attachment: item.att || null,
                reply_to: replyPayload || null,
              };

          const res = await apiClient.fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          if (res.ok) {
            const data = await res.json();
            if (data?.message) {
              const asgMap = isDirectChat
                ? new Map<string, any>()
                : new Map<string, any>((assignmentsByGroupId[targetGroupId] || []).map((a: any) => [String(a.id), a]));
              const mapped: QGroupMessage = {
                ...mapRawStudyOrDmMessage(data.message, targetGroupId, asgMap),
                deliveryStatus: 'sent',
                _clientSentAt: Date.now(),
              };
              setMessagesByKey((prev) => {
                const cur = prev[targetGroupId] || [];
                const alreadyExists = cur.some((m) => m.id === mapped.id && m.id !== clientMsgId);
                const nextList = alreadyExists
                  ? cur
                      .filter((m) => m.id !== clientMsgId)
                      .map((m) => (m.id === mapped.id ? { ...m, deliveryStatus: 'sent' as const } : m))
                  : cur.map((m) => (m.id === clientMsgId ? mapped : m));
                return { ...prev, [targetGroupId]: nextList };
              });
            }
          } else {
            const err = await res.json().catch(() => ({}));
            const errMsg = err?.detail || 'Không gửi được tin nhắn.';
            setMessagesByKey((prev) => ({
              ...prev,
              [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
                m.id === clientMsgId ? { ...m, deliveryStatus: 'failed' as const, deliveryError: errMsg } : m
              ),
            }));
            onShowToast?.('error', 'Không gửi được tin nhắn', errMsg);
          }
        } catch {
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId
                ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Lỗi kết nối mạng' }
                : m
            ),
          }));
          onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi tin nhắn.');
        }
      }
    },
    [activeGroup, assignmentsByGroupId, currentUser.avatarUrl, myEmail, myName, onShowToast, replyingToMessage, setMessagesByKey, setReplyingToMessage]
  );

  const sendOptimisticAttachmentMessage = useCallback(
    async (opts: {
      text: string;
      optimisticAtt: QGroupAttachment;
      uploadFn: () => Promise<QGroupAttachment | null>;
      onScrollBottom?: () => void;
    }) => {
      if (!activeGroup) return;
      const targetGroupId = activeGroup.id;
      const isDirectChat = Boolean(activeGroup.isDirect && activeGroup.directPartnerEmail);
      const partnerEmail = isDirectChat ? String(activeGroup.directPartnerEmail || '').toLowerCase() : '';
      const partnerName = activeGroup.directPartnerName || activeGroup.name;
      const partnerTitle = activeGroup.department || 'Sinh viên';
      const partnerAvatarUrl = activeGroup.directPartnerAvatarUrl || '';
      const replyPayload = replyingToMessage
        ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: replyingToMessage.text || '' }
        : undefined;
      setReplyingToMessage(null);

      const clientMsgId = `opt-att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const localPreview = opts.optimisticAtt.localPreviewUrl || opts.optimisticAtt.fileUrl;
      const optimisticMsg: QGroupMessage = {
        id: clientMsgId,
        groupId: targetGroupId,
        roomId: targetGroupId,
        senderEmail: myEmail,
        senderName: myName,
        senderTitle: 'Sinh viên',
        senderAvatarUrl: currentUser.avatarUrl || '',
        text: opts.text,
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
        attachment: opts.optimisticAtt,
        attachments: [opts.optimisticAtt],
        replyTo: replyPayload,
        deliveryStatus: 'uploading',
        uploadStage: 'Đang gửi...',
        _clientSentAt: Date.now(),
      };

      setMessagesByKey((prev) => ({
        ...prev,
        [targetGroupId]: [...(prev[targetGroupId] || []), optimisticMsg],
      }));
      opts.onScrollBottom?.();

      try {
        const uploadedAtt = await opts.uploadFn();
        if (!uploadedAtt) {
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId
                ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Không tải được tệp lên máy chủ.' }
                : m
            ),
          }));
          return;
        }

        const finalAtt: QGroupAttachment = { ...uploadedAtt, localPreviewUrl: localPreview };
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
            m.id === clientMsgId ? { ...m, deliveryStatus: 'sending' as const, uploadStage: 'Đang gửi...' } : m
          ),
        }));

        const url = isDirectChat
          ? `${API_BASE}/student/social/dm/${encodeURIComponent(partnerEmail)}/messages`
          : `${API_BASE}/student/groups/${encodeURIComponent(targetGroupId)}/messages`;
        const payload = isDirectChat
          ? {
              text: opts.text,
              sender_name: myName,
              sender_title: 'Sinh viên',
              sender_avatar_url: currentUser.avatarUrl || '',
              partner_name: partnerName,
              partner_title: partnerTitle,
              partner_avatar_url: partnerAvatarUrl,
              attachment: uploadedAtt,
              reply_to: replyPayload || null,
            }
          : {
              text: opts.text,
              sender_name: myName,
              sender_title: 'Sinh viên',
              sender_avatar_url: currentUser.avatarUrl || '',
              attachment: uploadedAtt,
              reply_to: replyPayload || null,
            };

        const res = await apiClient.fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (res.ok) {
          const data = await res.json();
          if (data?.message) {
            const asgMap = isDirectChat
              ? new Map<string, any>()
              : new Map<string, any>((assignmentsByGroupId[targetGroupId] || []).map((a: any) => [String(a.id), a]));
            const baseMapped = mapRawStudyOrDmMessage(data.message, targetGroupId, asgMap);
            const mapped: QGroupMessage = {
              ...baseMapped,
              attachment: baseMapped.attachment ? { ...baseMapped.attachment, localPreviewUrl: localPreview } : finalAtt,
              deliveryStatus: 'sent',
              _clientSentAt: Date.now(),
            };
            setMessagesByKey((prev) => {
              const cur = prev[targetGroupId] || [];
              const alreadyExists = cur.some((m) => m.id === mapped.id && m.id !== clientMsgId);
              const nextList = alreadyExists
                ? cur
                    .filter((m) => m.id !== clientMsgId)
                    .map((m) => (m.id === mapped.id ? { ...m, deliveryStatus: 'sent' as const } : m))
                : cur.map((m) => (m.id === clientMsgId ? mapped : m));
              return { ...prev, [targetGroupId]: nextList };
            });
          }
        } else {
          const err = await res.json().catch(() => ({}));
          const errMsg = err?.detail || 'Không gửi được tin nhắn.';
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId ? { ...m, deliveryStatus: 'failed' as const, deliveryError: errMsg } : m
            ),
          }));
          onShowToast?.('error', 'Không gửi được tin nhắn', errMsg);
        }
      } catch {
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
            m.id === clientMsgId
              ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Lỗi kết nối mạng' }
              : m
          ),
        }));
        onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi tin nhắn.');
      }
    },
    [activeGroup, assignmentsByGroupId, currentUser.avatarUrl, myEmail, myName, onShowToast, replyingToMessage, setMessagesByKey, setReplyingToMessage]
  );

  const mutateActiveMessage = useCallback(
    async (kind: 'edit' | 'delete' | 'pin' | 'react', msgId: string, extra?: string) => {
      if (!activeGroup) return;
      const base = activeGroup.isDirect && activeGroup.directPartnerEmail
        ? `${API_BASE}/student/social/dm/${encodeURIComponent(activeGroup.directPartnerEmail)}/messages/${encodeURIComponent(msgId)}`
        : `${API_BASE}/student/groups/${encodeURIComponent(activeGroup.id)}/messages/${encodeURIComponent(msgId)}`;

      if (kind === 'delete') {
        const res = await apiClient.fetch(base, { method: 'DELETE' });
        if (res.ok) {
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).filter((m) => m.id !== msgId),
          }));
        }
      } else if (kind === 'edit' && extra !== undefined) {
        const res = await apiClient.fetch(base, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: extra }),
        });
        if (res.ok) {
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, text: extra, isEdited: true } : m
            ),
          }));
          setEditingMessageId(null);
        }
      } else if (kind === 'pin') {
        if (!activeGroup.isDirect) {
          onShowToast?.('info', 'Quyền hạn lớp học', 'Chỉ Giảng viên mới có quyền ghim tin nhắn chung của lớp.');
          return;
        }
        const res = await apiClient.fetch(`${base}/pin`, { method: 'POST' });
        if (res.ok) {
          const data = await res.json();
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, isPinned: Boolean(data?.isPinned) } : m
            ),
          }));
        }
      } else if (kind === 'react' && extra) {
        const res = await apiClient.fetch(`${base}/react`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ emoji: extra }),
        });
        if (res.ok) {
          const data = await res.json();
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, reactions: data?.reactions || {} } : m
            ),
          }));
        }
      }
    },
    [activeGroup, onShowToast, setEditingMessageId, setMessagesByKey]
  );

  return { sendMessage, sendOptimisticAttachmentMessage, mutateActiveMessage };
}
