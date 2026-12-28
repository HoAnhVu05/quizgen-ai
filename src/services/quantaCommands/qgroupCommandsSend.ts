import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import type { VisualStep } from '../quantaVisualPlayer';
import { clearPendingRawFile } from '../../components/qgroup/qgroupDelivery';
import { sanitizeMessageForServer } from '../../components/qgroup/qgroupHelpers';
import {
  dispatchWindowEvent,
  fetchQGroupList,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';
import { filterStepsForOptions } from './qgroupCommandsPrefs';
import type { QGroupMsgCtx } from './qgroupCommandsMsgOps';
import { exportExamAttachmentForQGroup, uploadPayloadAttachmentIfNeeded } from './qgroupCommandsUpload';

export async function handleQGroupSendBody(ctx: QGroupMsgCtx): Promise<CommandResult> {
  const { user, params, skipVisual, skipNavigate, silentSync, alreadyExecuted, delta, explicitGroupId } = ctx;

  const scope = String(params?.scope || 'single').trim().toLowerCase();
  const messagePayload = params?.messagePayload;
  const messageText = String(params?.message || params?.text || params?.content || messagePayload?.text || '').trim();
  const hasAttachment = Boolean(
    params?.rawFile ||
      params?.attachment ||
      messagePayload?.attachment ||
      (Array.isArray(messagePayload?.attachments) && messagePayload.attachments.length > 0)
  );
  const hasExam = Boolean(
    params?.examId || params?.examTitle || (Array.isArray(params?.questions) && params.questions.length > 0)
  );

  if (!messageText && !hasExam && !hasAttachment && !messagePayload && !alreadyExecuted) {
    return { ok: false, status: 'invalid_params', error: 'Thiếu nội dung tin nhắn hoặc đề thi cần gửi.' };
  }

  if (scope === 'all' || scope === 'all_friends' || scope === 'all_groups') {
    const broadcastSteps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
    return await playCommandWithReplay(
      broadcastSteps,
      async () => {
        if (alreadyExecuted) {
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', { action: 'broadcast', scope, ...(delta || {}) });
          }
          return { ok: true, status: 'sent', data: { scope, ...(delta || {}) } };
        }
        const allGroups = await fetchQGroupList(user.email);
        const targets = allGroups.filter((g) => {
          const isDm = Boolean(g.isDirect || g.type === 'direct');
          if (scope === 'all_friends') return isDm;
          if (scope === 'all_groups') return !isDm;
          return true;
        });
        if (targets.length === 0) {
          return { ok: false, status: 'not_found', error: 'Không có phòng chat Q-Group nào phù hợp để phát sóng.' };
        }
        let sentCount = 0;
        for (const grp of targets) {
          const gid = grp.id || grp.code;
          if (!gid) continue;
          const msgPayload = {
            id: `msg-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            senderEmail: user.email,
            senderName: user.fullName,
            senderTitle: user.academicTitle,
            avatarColor: 'bg-teal-600',
            text: messageText,
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          };
          const postRes = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(gid)}/messages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(msgPayload),
          });
          if (postRes.ok) sentCount += 1;
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'broadcast', scope, sentCount });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-composer-send-btn', 'Phát sóng tin nhắn Q-Group', 800, { skipVisual });
        }
        return {
          ok: sentCount > 0,
          status: sentCount > 0 ? 'sent' : 'failed',
          data: { scope, sentCount, totalTargets: targets.length },
        };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  const deltaGroupId = String(delta?.targetId || delta?.targetGroupId || delta?.groupId || explicitGroupId || '').trim();
  const skipLookup = Boolean(alreadyExecuted && deltaGroupId) || Boolean(explicitGroupId && (messagePayload || skipVisual));
  const grp = skipLookup
    ? { id: deltaGroupId || explicitGroupId }
    : await resolveQGroupTarget(params?.targetId || params?.groupId, params?.targetName, params?.targetEmail);
  const targetGroupId = String(grp?.id || grp?.code || explicitGroupId || '').trim();
  if (!targetGroupId) {
    return {
      ok: false,
      status: 'not_found',
      error: `Không tìm thấy người nhận hoặc nhóm "${params?.targetName || params?.targetEmail || ''}" trong Q-Group.`,
    };
  }

  const defaultSteps: VisualStep[] = alreadyExecuted
    ? [
        ...(skipNavigate ? [] : [{ kind: 'navigate', screen: 'qgroup', label: 'Mở Q-Group' } as VisualStep]),
        { kind: 'sync_spotlight', testId: 'qgroup-composer-send-btn', label: 'Đã gửi tin nhắn Q-Group' },
      ]
    : messageText
    ? [
        ...(skipNavigate ? [] : [{ kind: 'navigate', screen: 'qgroup', label: 'Mở Q-Group' } as VisualStep]),
        { kind: 'type', testId: 'qgroup-composer-message-input', text: messageText, mode: 'replace', label: 'Soạn tin nhắn Q-Group' },
        { kind: 'fake_click', testId: 'qgroup-composer-send-btn', label: 'Gửi tin nhắn' },
        { kind: 'sync_spotlight', testId: 'qgroup-composer-send-btn', label: 'Đã gửi tin nhắn Q-Group' },
      ]
    : [];
  const steps: VisualStep[] = skipVisual
    ? []
    : params?.visualSteps
    ? filterStepsForOptions(params.visualSteps, skipVisual, skipNavigate)
    : defaultSteps;

  if (targetGroupId && !skipNavigate && typeof sessionStorage !== 'undefined') {
    try {
      sessionStorage.setItem('qgroup_selected_group_id', targetGroupId);
      sessionStorage.setItem('quizgen_direct_open_chat', 'true');
    } catch {}
  }

  return await playCommandWithReplay(
    steps,
    async () => {
      if (alreadyExecuted) {
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'send_message',
            targetId: targetGroupId,
            targetGroupId,
            ...(delta && typeof delta === 'object' ? delta : {}),
          });
        }
        return {
          ok: true,
          status: 'sent',
          data: {
            targetGroupId,
            ...(delta && typeof delta === 'object' ? delta : {}),
            ...(delta?.newMessage ? { newMessage: delta.newMessage } : {}),
          },
        };
      }

      if (messagePayload) {
        const upOutcome = await uploadPayloadAttachmentIfNeeded({ ...messagePayload }, params);
        if (!upOutcome.ok) return upOutcome.result;
        const currentMsg = upOutcome.message;

        const serverPayload = sanitizeMessageForServer(currentMsg);
        const postRes = await apiClient.fetch(
          `${API_BASE}/documents/qgroups/${encodeURIComponent(targetGroupId)}/messages`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(serverPayload),
          }
        );
        const postJson = await postRes.json().catch(() => null);
        if (!postRes.ok || postJson?.status === 'error') {
          return {
            ok: false,
            status: 'failed',
            data: { httpStatus: postRes.status, response: postJson },
            error: postJson?.detail || postJson?.message || `Lỗi lưu tin nhắn (Mã ${postRes.status}).`,
          };
        }

        if (currentMsg.id) {
          clearPendingRawFile(currentMsg.id);
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'send_message',
            targetId: targetGroupId,
            targetGroupId,
            newMessage: serverPayload,
          });
        }
        return {
          ok: true,
          status: 'sent',
          data: {
            targetGroupId,
            messageId: serverPayload.id,
            hasAttachment: Boolean(serverPayload.attachment || serverPayload.attachments?.length),
            message: currentMsg,
            httpStatus: postRes.status,
            response: postJson,
          },
        };
      }

      let attachment: any = params?.attachment || (Array.isArray(params?.attachments) ? params.attachments[0] : undefined);
      if (hasExam) {
        const expOutcome = await exportExamAttachmentForQGroup(params);
        if (!expOutcome.ok) return expOutcome.result;
        attachment = expOutcome.attachment;
      }

      const msgPayload: Record<string, any> = {
        id: params?.messageId || `msg-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        senderEmail: params?.senderEmail || user.email,
        senderName: params?.senderName || user.fullName,
        senderTitle: params?.senderTitle || user.academicTitle,
        avatarColor: params?.avatarColor || 'bg-teal-600',
        text: messageText || (attachment ? `Gửi tệp đề thi: ${attachment.name}` : ''),
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      };
      if (params?.replyTo) {
        msgPayload.replyTo = params.replyTo;
      }
      if (attachment || (Array.isArray(params?.attachments) && params.attachments.length > 0)) {
        const attList =
          Array.isArray(params?.attachments) && params.attachments.length > 0
            ? params.attachments
            : [attachment];
        msgPayload.attachment = attList[0];
        msgPayload.attachments = attList;
      }

      const postRes = await apiClient.fetch(
        `${API_BASE}/documents/qgroups/${encodeURIComponent(targetGroupId)}/messages`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(msgPayload),
        }
      );
      const postJson = await postRes.json().catch(() => null);
      if (!postRes.ok) {
        return {
          ok: false,
          status: 'failed',
          data: { httpStatus: postRes.status, response: postJson },
          error: `Không gửi được tin nhắn Q-Group (${postRes.status}).`,
        };
      }

      if (!silentSync) {
        dispatchWindowEvent('quanta:qgroup-sync', { action: 'send_message', targetId: targetGroupId, targetGroupId });
      }
      if (!skipVisual && !messageText && !params?.visualSteps) {
        await spotlightIfVisible('qgroup-composer-send-btn', 'Gửi tin nhắn Q-Group', 800, { skipVisual });
      }
      return {
        ok: true,
        status: 'sent',
        data: {
          targetGroupId,
          messageId: msgPayload.id,
          hasAttachment: Boolean(attachment),
          httpStatus: postRes.status,
          response: postJson,
        },
      };
    },
    { skipVisual, alreadyExecuted }
  );
}
