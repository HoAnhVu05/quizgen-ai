import React, { useEffect, useCallback, useRef } from 'react';
import type { QGroup, QGroupMessage, UserProfile } from '../../../types';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { runCommand } from '../../../services/quantaCommandRegistry';
import { isSameQGroup, upsertMessageInGroups } from '../qgroupHelpers';
import { getPendingRawFile } from '../qgroupDelivery';
import { isQuantaReplayActive } from '../../../utils/quantaReplayState';
import type { SystemUserSummary } from '../useQGroupLookup';

interface UseQGroupDraftAndSendArgs {
  myEmail: string;
  myName: string;
  isStudent: boolean;
  currentUser?: UserProfile | null;
  selectedGroupId: string;
  activeGroup: QGroup | null;
  activeInfo: { partnerEmail?: string; displayName?: string } | null;
  isCurrentUserMember: boolean;
  isStudyChannelActive: boolean;
  chatInput: string;
  setChatInput: (v: string) => void;
  selectedAttachments: any[];
  setSelectedAttachments: React.Dispatch<React.SetStateAction<any[]>>;
  replyingToMessage: QGroupMessage | null;
  setReplyingToMessage: (m: QGroupMessage | null) => void;
  chatEndRef: React.RefObject<HTMLDivElement | null>;
  systemUsersList: SystemUserSummary[];
  studentDmGroups: QGroup[];
  studentPeers: Array<{ email: string; role?: string }>;
  friendLookedUpUser: { email?: string; role?: string } | null;
  sendStudentDmMessage: (partner: string, text: string, replyTo?: any, attachment?: any) => Promise<any>;
  updateGroups: (fn: (prev: QGroup[]) => QGroup[]) => void;
  fetchStudyChannelMessages: (groupId: string) => Promise<void> | void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupDraftAndSend({
  myEmail,
  myName,
  isStudent,
  currentUser,
  selectedGroupId,
  activeGroup,
  activeInfo,
  isCurrentUserMember,
  isStudyChannelActive,
  chatInput,
  setChatInput,
  selectedAttachments,
  setSelectedAttachments,
  replyingToMessage,
  setReplyingToMessage,
  chatEndRef,
  systemUsersList,
  studentDmGroups,
  studentPeers,
  friendLookedUpUser,
  sendStudentDmMessage,
  updateGroups,
  fetchStudyChannelMessages,
  onShowToast,
}: UseQGroupDraftAndSendArgs) {
  const activeDraftRoomKeyRef = useRef<string>('');

  // Draft restore/save (reset sạch trước khi khôi phục để không rò nội dung/file/reply khi đổi phòng nhanh)
  useEffect(() => {
    setChatInput('');
    setSelectedAttachments([]);
    setReplyingToMessage(null);
    if (!selectedGroupId) {
      activeDraftRoomKeyRef.current = '';
      return;
    }
    const key = `quizgen_draft_${myEmail}_${selectedGroupId}`;
    activeDraftRoomKeyRef.current = key;
    try {
      const saved = sessionStorage.getItem(key);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed.text) setChatInput(parsed.text);
        if (Array.isArray(parsed.attachments)) {
          const validSavedAtts = parsed.attachments.filter(
            (a: any) => a?.fileUrl && !String(a.fileUrl).startsWith('blob:')
          );
          if (validSavedAtts.length > 0) setSelectedAttachments(validSavedAtts);
        }
      }
    } catch {}
  }, [selectedGroupId, myEmail]);

  useEffect(() => {
    if (!selectedGroupId || isQuantaReplayActive()) return;
    const key = `quizgen_draft_${myEmail}_${selectedGroupId}`;
    if (activeDraftRoomKeyRef.current !== key) return;
    try {
      const persistableAtts = selectedAttachments
        .filter((a) => a.fileUrl && !a.fileUrl.startsWith('blob:'))
        .map(({ rawFile: _rf, localPreviewUrl: _lp, rawBytes: _rb, ...rest }) => rest);
      if (chatInput || persistableAtts.length > 0) {
        sessionStorage.setItem(key, JSON.stringify({ text: chatInput, attachments: persistableAtts }));
      } else {
        sessionStorage.removeItem(key);
      }
    } catch {}
  }, [selectedGroupId, myEmail, chatInput, selectedAttachments]);

  useEffect(() => {
    const handleReplayReset = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.targetDomain && detail.targetDomain !== 'qgroup') return;
      let restoredText = '';
      if (activeDraftRoomKeyRef.current) {
        try {
          const saved = sessionStorage.getItem(activeDraftRoomKeyRef.current);
          if (saved) {
            const parsed = JSON.parse(saved);
            if (typeof parsed?.text === 'string') restoredText = parsed.text;
          }
        } catch {}
      }
      setChatInput(restoredText);
    };
    window.addEventListener('quanta:replay-reset', handleReplayReset);
    return () => window.removeEventListener('quanta:replay-reset', handleReplayReset);
  }, [setChatInput]);

  const isStudentTargetEmail = useCallback(
    (email: string) => {
      const clean = email.trim().toLowerCase();
      if (!clean) return false;
      if (studentDmGroups.some((g) => g.directPartnerEmail?.toLowerCase() === clean)) return true;
      if (studentPeers.some((p) => p.email.toLowerCase() === clean && p.role === 'student')) return true;
      const sysU = systemUsersList.find((u) => u.email.toLowerCase() === clean);
      if (sysU && String(sysU.role || '').toLowerCase() === 'student') return true;
      if (
        friendLookedUpUser?.email?.toLowerCase() === clean &&
        String(friendLookedUpUser?.role || '').toLowerCase() === 'student'
      ) {
        return true;
      }
      return false;
    },
    [friendLookedUpUser, studentDmGroups, studentPeers, systemUsersList]
  );

  const deliverMessageViaCommand = useCallback(
    async (targetGroupId: string, msg: QGroupMessage, rawFile?: File) => {
      const patchMsg = (patch: (curr: QGroupMessage) => QGroupMessage) => {
        updateGroups((prev) =>
          prev.map((g) =>
            isSameQGroup(g, targetGroupId)
              ? { ...g, messages: (g.messages || []).map((m) => (m.id === msg.id ? patch(m) : m)) }
              : g
          )
        );
      };

      const cmdRes = await runCommand('qgroup.sendMessage', {
        action: 'send_message',
        groupId: targetGroupId,
        targetId: targetGroupId,
        messagePayload: msg,
        rawFile,
        onUploadProgress: (pct: number, stage?: string) => {
          patchMsg((curr) => ({ ...curr, deliveryStatus: 'uploading', uploadProgress: pct, uploadStage: stage }));
        },
        onAttachmentUploaded: (updatedMsg: QGroupMessage) => {
          patchMsg(() => updatedMsg);
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (cmdRes.ok) {
        patchMsg((curr) => ({
          ...curr,
          deliveryStatus: 'sent',
          uploadProgress: undefined,
          uploadStage: undefined,
          deliveryError: undefined,
        }));
      } else {
        const errMsg = cmdRes.error || 'Không thể gửi tin nhắn. Bấm Thử lại.';
        patchMsg((curr) => ({ ...curr, deliveryStatus: 'failed', uploadStage: undefined, deliveryError: errMsg }));
        onShowToast('error', 'Gửi chưa thành công', errMsg);
      }
    },
    [updateGroups, onShowToast]
  );

  const handleSend = () => {
    if ((!chatInput.trim() && selectedAttachments.length === 0) || !activeGroup) return;
    const dmPartner = (activeGroup.directPartnerEmail || activeInfo?.partnerEmail || '').trim().toLowerCase();
    if (dmPartner && (activeGroup.id.startsWith('sdm::') || (activeGroup.isDirect && isStudentTargetEmail(dmPartner)))) {
      const textVal = chatInput.trim();
      const replyVal = replyingToMessage
        ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: (replyingToMessage.text || '').slice(0, 80) }
        : undefined;
      if (textVal) void sendStudentDmMessage(dmPartner, textVal, replyVal);
      if (selectedAttachments.length > 0) {
        selectedAttachments.forEach((att, idx) => {
          void (async () => {
            const rawF = (att as any).rawFile as File | undefined;
            if (rawF) {
              const fd = new FormData();
              fd.append('file', rawF);
              const upRes = await apiClient.fetch(`${API_BASE}/student/social/upload`, { method: 'POST', body: fd });
              const upData = await upRes.json().catch(() => ({}));
              if (upRes.ok && upData?.fileUrl) {
                const isVoiceAudio = att.type === 'audio' && !/^voice_\d+\./i.test(att.name || '');
                await sendStudentDmMessage(dmPartner, '', !textVal && idx === 0 ? replyVal : undefined, {
                  type: att.type, id: att.id, name: isVoiceAudio ? att.name : upData.name || att.name,
                  size: att.size, fileUrl: upData.fileUrl, fileType: att.fileType,
                });
              }
            } else if (att.fileUrl) {
              await sendStudentDmMessage(dmPartner, '', !textVal && idx === 0 ? replyVal : undefined, {
                type: att.type, id: att.id, name: att.name, size: att.size, fileUrl: att.fileUrl, fileType: att.fileType,
              });
            }
          })();
        });
      }
      setChatInput('');
      setSelectedAttachments([]);
      setReplyingToMessage(null);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
      return;
    }

    if (!activeGroup.isDirect && !isCurrentUserMember) {
      onShowToast('warning', 'Không thể gửi tin', 'Thầy/Cô không còn là thành viên của kênh này.');
      return;
    }

    const now = Date.now();
    const pendingItems: Array<{ msg: QGroupMessage; rawFile?: File }> = [];
    const timeStr = new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const replyPayload = replyingToMessage
      ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: (replyingToMessage.text || 'Tệp đính kèm').slice(0, 80) }
      : undefined;
    const groupId = activeGroup.id;

    if (chatInput.trim()) {
      pendingItems.push({
        msg: {
          id: `msg-${now}`, groupId, roomId: groupId, senderEmail: myEmail, senderName: myName,
          senderTitle: currentUser?.academicTitle || 'GV', senderAvatarUrl: currentUser?.avatarUrl || '',
          avatarColor: 'bg-slate-700', text: chatInput.trim(), replyTo: replyPayload, timestamp: timeStr,
          createdAt: new Date(now).toISOString(), readBy: [myEmail], deliveryStatus: 'sending', _clientSentAt: now,
        },
      });
    }
    selectedAttachments.forEach((att, idx) => {
      const { rawFile, rawBytes: _rb, ...cleanAtt } = att as any;
      const hasRawUpload = Boolean(rawFile);
      pendingItems.push({
        rawFile,
        msg: {
          id: `msg-${now + (chatInput.trim() ? idx + 1 : idx)}`, groupId, roomId: groupId,
          senderEmail: myEmail, senderName: myName, senderTitle: currentUser?.academicTitle || 'GV',
          senderAvatarUrl: currentUser?.avatarUrl || '', avatarColor: 'bg-slate-700', text: '',
          attachment: cleanAtt, attachments: [cleanAtt],
          replyTo: !chatInput.trim() && idx === 0 ? replyPayload : undefined,
          timestamp: timeStr, createdAt: new Date(now).toISOString(), readBy: [myEmail],
          deliveryStatus: hasRawUpload ? 'uploading' : 'sending', uploadProgress: hasRawUpload ? 0 : undefined, _clientSentAt: now,
        },
      });
    });

    updateGroups((prev) => pendingItems.reduce((acc, item) => upsertMessageInGroups(acc, groupId, item.msg, now), prev));
    setChatInput('');
    setSelectedAttachments([]);
    setReplyingToMessage(null);
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);

    pendingItems.forEach((item) => {
      if (isStudyChannelActive) {
        void (async () => {
          try {
            const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                text: item.msg.text || '', sender_name: myName,
                sender_title: isStudent ? 'Sinh viên' : currentUser?.academicTitle || 'Giảng viên',
                sender_avatar_url: currentUser?.avatarUrl || '',
                attachment: item.msg.attachment || null, reply_to: item.msg.replyTo || null,
              }),
            });
            if (res.ok) await fetchStudyChannelMessages(groupId);
          } catch {}
        })();
        return;
      }
      void deliverMessageViaCommand(groupId, item.msg, item.rawFile);
    });
  };

  const handleRetryMessage = useCallback(
    (failedMsg: QGroupMessage) => {
      if (!activeGroup) return;
      const targetId = activeGroup.id;
      const rawFile = getPendingRawFile(failedMsg.id);
      const resetMsg: QGroupMessage = {
        ...failedMsg, groupId: targetId, roomId: targetId,
        deliveryStatus: rawFile ? 'uploading' : 'sending',
        uploadProgress: rawFile ? 0 : undefined,
        uploadStage: undefined, deliveryError: undefined, _clientSentAt: Date.now(),
      };
      updateGroups((prev) => upsertMessageInGroups(prev, activeGroup.id, resetMsg));
      void deliverMessageViaCommand(targetId, resetMsg, rawFile);
    },
    [activeGroup, updateGroups, deliverMessageViaCommand]
  );

  return { isStudentTargetEmail, handleSend, handleRetryMessage };
}
