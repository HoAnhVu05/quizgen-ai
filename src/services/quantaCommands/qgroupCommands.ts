import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler, CommandResult } from '../quantaCommandRegistry';
import type { VisualStep } from '../quantaVisualPlayer';
import {
  isConversationPinned,
  isGroupMuted,
  setConversationPinned,
  setGroupMuted,
} from '../../utils/notificationPrefs';
import {
  clearPendingRawFile,
  getPendingRawFile,
  registerPendingRawFile,
} from '../../components/qgroup/qgroupDelivery';
import { sanitizeMessageForServer } from '../../components/qgroup/qgroupHelpers';
import {
  dispatchWindowEvent,
  fetchQGroupList,
  getCurrentUserFromStorage,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';
import { registerQGroupMembershipCommand } from './qgroupMembershipCommands';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;
type RunFn = (id: string, params?: any) => Promise<CommandResult>;

function filterStepsForOptions(rawSteps: unknown, skipVisual: boolean, skipNavigate: boolean): any[] {
  if (skipVisual || !Array.isArray(rawSteps)) return [];
  if (!skipNavigate) return rawSteps;
  return rawSteps.filter((s: any) => s?.kind !== 'navigate' && s?.action !== 'navigate');
}

function sanitizeFilenameBase(raw: string): string {
  return (
    raw
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-zA-Z0-9_-]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 60) || 'De_Thi_QuizGen_AI'
  );
}

/**
 * Đăng ký nhóm lệnh Q-Group (`qgroup.setPreference`, `qgroup.setMute`, `qgroup.setPin`, `qgroup.sendMessage`, `qgroup.membership`).
 */
export function registerQGroupCommands(register: RegisterFn, run: RunFn): void {
  register('qgroup.setPreference', async (params: any = {}) => {
    const action = String(params?.action || 'mute').trim().toLowerCase();
    const groupId = String(params?.groupId || params?.targetGroupId || params?.targetId || '').trim();
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);

    if (!groupId) {
      return {
        ok: false,
        status: 'invalid_params',
        error: 'Thiếu groupId để cập nhật tùy chọn hội thoại Q-Group.',
      };
    }
    const userEmail = String(params?.userEmail || getCurrentUserFromStorage().email || '')
      .trim()
      .toLowerCase();
    if (!userEmail) {
      return {
        ok: false,
        status: 'unauthorized',
        error: 'Không xác định được tài khoản người dùng để lưu tùy chọn Q-Group.',
      };
    }

    const applyPreference = async (): Promise<CommandResult> => {
      if (action === 'pin') {
        const remotePinnedBy = Array.isArray(params?.currentRemotePinnedBy)
          ? params.currentRemotePinnedBy
          : undefined;
        const desiredPinned = Boolean(params?.toggle)
          ? !isConversationPinned(groupId, userEmail, remotePinnedBy)
          : params?.value !== undefined
          ? Boolean(params.value)
          : params?.pinned !== undefined
          ? Boolean(params.pinned)
          : true;

        const res = setConversationPinned(groupId, desiredPinned, userEmail, remotePinnedBy);

        let nextPinnedBy: string[] | undefined;
        let httpStatus: number | undefined;
        if (params?.syncToServer) {
          const currentList = Array.isArray(remotePinnedBy)
            ? remotePinnedBy.map((e: string) => String(e).toLowerCase())
            : [];
          nextPinnedBy = Array.isArray(params?.pinnedBy)
            ? params.pinnedBy
            : res.isPinned
            ? Array.from(new Set([...currentList, userEmail]))
            : currentList.filter((e: string) => e !== userEmail);

          try {
            const patchRes = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}`,
              {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ pinnedBy: nextPinnedBy }),
              }
            );
            httpStatus = patchRes.status;
          } catch {}
        }

        if (!silentSync && res.changed) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'pin', targetId: groupId, pinned: res.isPinned });
        }
        return {
          ok: true,
          status: res.changed ? 'updated' : 'unchanged',
          data: {
            groupId,
            isPinned: res.isPinned,
            changed: res.changed,
            ...(nextPinnedBy !== undefined ? { pinnedBy: nextPinnedBy } : {}),
            ...(httpStatus !== undefined ? { httpStatus } : {}),
          },
        };
      }

      const desiredMuted = Boolean(params?.toggle)
        ? !isGroupMuted(groupId, userEmail)
        : params?.value !== undefined
        ? Boolean(params.value)
        : params?.muted !== undefined
        ? Boolean(params.muted)
        : true;
      const res = setGroupMuted(groupId, desiredMuted, userEmail);
      if (!silentSync && res.changed) {
        dispatchWindowEvent('quanta:qgroup-sync', { action: 'mute', targetId: groupId, muted: res.isMuted });
      }
      return {
        ok: true,
        status: res.changed ? 'updated' : 'unchanged',
        data: { groupId, isMuted: res.isMuted, changed: res.changed },
      };
    };

    const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
    if (!skipVisual && steps.length > 0) {
      return await playCommandWithReplay(steps, applyPreference, { skipVisual });
    }
    return await applyPreference();
  });

  register('qgroup.setMute', (params: any = {}) =>
    run('qgroup.setPreference', {
      action: 'mute',
      groupId: params?.groupId || params?.targetGroupId || params?.targetId,
      value: params?.muted !== undefined ? Boolean(params.muted) : params?.value ?? true,
      toggle: params?.toggle,
      userEmail: params?.userEmail,
      skipVisual: params?.skipVisual,
      skipNavigate: params?.skipNavigate,
      silentSync: params?.silentSync,
      visualSteps: params?.visualSteps,
    })
  );

  register('qgroup.setPin', (params: any = {}) =>
    run('qgroup.setPreference', {
      action: 'pin',
      groupId: params?.groupId || params?.targetGroupId || params?.targetId,
      value: params?.pinned !== undefined ? Boolean(params.pinned) : params?.value ?? true,
      toggle: params?.toggle,
      userEmail: params?.userEmail,
      currentRemotePinnedBy: params?.currentRemotePinnedBy,
      pinnedBy: params?.pinnedBy,
      syncToServer: params?.syncToServer,
      skipVisual: params?.skipVisual,
      skipNavigate: params?.skipNavigate,
      silentSync: params?.silentSync,
      visualSteps: params?.visualSteps,
    })
  );

  register('qgroup.sendMessage', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const action = String(params?.action || 'send_message').trim().toLowerCase();
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const delta = params?.deltaPayload;

    const explicitGroupId = String(
      params?.groupId || params?.targetGroupId || params?.targetId || ''
    ).trim();

    if (action === 'edit_message') {
      const messageId = String(params?.messageId || params?.msgId || '').trim();
      if (!explicitGroupId || !messageId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc messageId để chỉnh sửa tin nhắn.' };
      }
      const patchBody: Record<string, any> = {};
      if (params?.attachments !== undefined) {
        patchBody.attachments = params.attachments;
      }
      if (params?.text !== undefined || params?.message !== undefined || params?.content !== undefined) {
        patchBody.text = String(params?.text ?? params?.message ?? params?.content ?? '').trim();
      }
      if (Object.keys(patchBody).length === 0 || (patchBody.text !== undefined && !patchBody.text && patchBody.attachments === undefined)) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu nội dung chỉnh sửa tin nhắn.' };
      }

      const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
      return await playCommandWithReplay(
        steps,
        async () => {
          let resData: any = delta && typeof delta === 'object' ? delta : null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(explicitGroupId)}/messages/${encodeURIComponent(messageId)}`,
              {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(patchBody),
              }
            );
            httpStatus = res.status;
            resData = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { httpStatus: res.status, response: resData },
                error: resData?.detail || resData?.message || `Không thể chỉnh sửa tin nhắn (${res.status}).`,
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', {
              action: 'edit_message',
              targetId: explicitGroupId,
              groupId: explicitGroupId,
              messageId,
            });
          }
          return {
            ok: true,
            status: 'updated',
            data: {
              action: 'edit_message',
              groupId: explicitGroupId,
              messageId,
              httpStatus,
              response: resData,
              ...(resData && typeof resData === 'object' ? resData : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'delete_message' || action === 'recall_message') {
      const messageId = String(params?.messageId || params?.msgId || '').trim();
      if (!explicitGroupId || !messageId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc messageId để xóa/thu hồi tin nhắn.' };
      }
      const isRecall = action === 'recall_message' || Boolean(params?.recall) || params?.mode === 'recall';
      const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
      return await playCommandWithReplay(
        steps,
        async () => {
          let resData: any = delta && typeof delta === 'object' ? delta : null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const endpoint = isRecall
              ? `${API_BASE}/documents/qgroups/${encodeURIComponent(explicitGroupId)}/messages/${encodeURIComponent(messageId)}/recall`
              : `${API_BASE}/documents/qgroups/${encodeURIComponent(explicitGroupId)}/messages/${encodeURIComponent(messageId)}`;
            const res = await apiClient.fetch(endpoint, { method: isRecall ? 'POST' : 'DELETE' });
            httpStatus = res.status;
            resData = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { httpStatus: res.status, response: resData, recall: isRecall },
                error: resData?.detail || resData?.message || `Không thể ${isRecall ? 'thu hồi' : 'xóa'} tin nhắn (${res.status}).`,
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', {
              action: 'delete_message',
              targetId: explicitGroupId,
              groupId: explicitGroupId,
              messageId,
              recall: isRecall,
            });
          }
          return {
            ok: true,
            status: isRecall ? 'recalled' : 'deleted',
            data: {
              action: 'delete_message',
              recall: isRecall,
              groupId: explicitGroupId,
              messageId,
              httpStatus,
              response: resData,
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'pin_message') {
      const messageId = String(params?.messageId || params?.msgId || '').trim();
      if (!explicitGroupId || !messageId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc messageId để ghim tin nhắn.' };
      }
      const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
      return await playCommandWithReplay(
        steps,
        async () => {
          let resData: any = delta && typeof delta === 'object' ? delta : null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(explicitGroupId)}/messages/${encodeURIComponent(messageId)}/pin`,
              { method: 'POST' }
            );
            httpStatus = res.status;
            resData = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { httpStatus: res.status, response: resData },
                error: resData?.detail || resData?.message || `Không thể ghim tin nhắn (${res.status}).`,
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', {
              action: 'pin_message',
              targetId: explicitGroupId,
              groupId: explicitGroupId,
              messageId,
            });
          }
          return {
            ok: true,
            status: 'pinned',
            data: {
              action: 'pin_message',
              groupId: explicitGroupId,
              messageId,
              httpStatus,
              response: resData,
              ...(resData && typeof resData === 'object' ? resData : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'react_message') {
      const messageId = String(params?.messageId || params?.msgId || '').trim();
      const emoji = String(params?.emoji || '').trim();
      const userEmail = String(params?.userEmail || user.email || '').trim();
      if (!explicitGroupId || !messageId || !emoji) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu thông tin phản hồi cảm xúc tin nhắn.' };
      }
      const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
      return await playCommandWithReplay(
        steps,
        async () => {
          let resData: any = delta && typeof delta === 'object' ? { ...delta } : null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(explicitGroupId)}/messages/${encodeURIComponent(messageId)}/reaction`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ emoji, userEmail }),
              }
            );
            httpStatus = res.status;
            resData = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { httpStatus: res.status, response: resData },
                error: resData?.detail || resData?.message || `Không thể thả cảm xúc (${res.status}).`,
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', {
              action: 'react_message',
              targetId: explicitGroupId,
              groupId: explicitGroupId,
              messageId,
              emoji,
            });
          }
          return {
            ok: true,
            status: 'reacted',
            data: {
              action: 'react_message',
              groupId: explicitGroupId,
              messageId,
              emoji,
              httpStatus,
              response: resData,
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'mark_read') {
      const resolvedGid = String(explicitGroupId || delta?.groupId || delta?.targetId || '').trim();
      if (alreadyExecuted) {
        if (!silentSync && resolvedGid) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'mark_read',
            targetId: resolvedGid,
            groupId: resolvedGid,
            ...(delta && typeof delta === 'object' ? delta : {}),
          });
        }
        return {
          ok: true,
          status: 'marked_read',
          data: {
            action: 'mark_read',
            groupId: resolvedGid,
            alreadyExecutedByBackend: true,
          },
        };
      }
      const userEmail = String(params?.userEmail || user.email || '').trim();
      if (!resolvedGid || !userEmail) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc userEmail để đánh dấu đã đọc.' };
      }
      const res = await apiClient.fetch(
        `${API_BASE}/documents/qgroups/${encodeURIComponent(resolvedGid)}/read`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Quanta-Silent': '1' },
          body: JSON.stringify({ userEmail }),
        }
      );
      const resData = await res.json().catch(() => null);
      if (!res.ok) {
        return {
          ok: false,
          status: 'failed',
          data: { action: 'mark_read', groupId: resolvedGid, httpStatus: res.status, response: resData },
          error: resData?.detail || `Đánh dấu đã đọc thất bại (${res.status}).`,
        };
      }
      if (!silentSync) {
        dispatchWindowEvent('quanta:qgroup-sync', { action: 'mark_read', targetId: resolvedGid, groupId: resolvedGid });
      }
      return {
        ok: true,
        status: 'read',
        data: {
          action: 'mark_read',
          groupId: resolvedGid,
          httpStatus: res.status,
          response: resData,
        },
      };
    }

    if (action === 'share_forum_post') {
      const targetIdFromResolve =
        explicitGroupId ||
        String(
          (
            await resolveQGroupTarget(
              params?.targetId || params?.groupId,
              params?.targetName,
              params?.targetEmail
            )
          )?.id || ''
        ).trim();
      if (!targetIdFromResolve) {
        return { ok: false, status: 'not_found', error: 'Không tìm thấy cuộc trò chuyện Q-Group để chia sẻ bài viết.' };
      }
      const shareMsg: Record<string, any> = params?.messagePayload
        ? { ...params.messagePayload }
        : {
            id: String(params?.messageId || `msg-share-${Date.now()}`),
            senderEmail: params?.senderEmail || user.email,
            senderName: params?.senderName || user.fullName,
            senderTitle: params?.senderTitle || user.academicTitle || 'TS.',
            avatarColor: params?.avatarColor || 'bg-slate-700',
            text: params?.text || params?.note || undefined,
            timestamp:
              params?.timestamp ||
              new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            sharedPost: params?.sharedPost,
          };
      if (!shareMsg.sharedPost && !shareMsg.text) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu thông tin bài viết diễn đàn cần chia sẻ.' };
      }

      const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);
      return await playCommandWithReplay(
        steps,
        async () => {
          let resData: any = delta && typeof delta === 'object' ? { ...delta } : null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(targetIdFromResolve)}/messages`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(shareMsg),
              }
            );
            httpStatus = res.status;
            resData = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { httpStatus: res.status, response: resData },
                error: resData?.detail || resData?.message || `Chia sẻ bài viết thất bại (${res.status}).`,
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qgroup-sync', {
              action: 'share_forum_post',
              targetId: targetIdFromResolve,
              targetGroupId: targetIdFromResolve,
              newMessage: shareMsg,
            });
          }
          return {
            ok: true,
            status: 'sent',
            data: {
              action: 'share_forum_post',
              targetGroupId: targetIdFromResolve,
              messageId: shareMsg.id,
              message: shareMsg,
              httpStatus,
              response: resData,
            },
          };
        },
        { skipVisual }
      );
    }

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
          let currentMsg = { ...messagePayload };
          const fileToUpload: File | undefined =
            params?.rawFile || (currentMsg.id ? getPendingRawFile(currentMsg.id) : undefined);
          if (params?.rawFile && currentMsg.id) {
            registerPendingRawFile(currentMsg.id, params.rawFile);
          }

          const att = currentMsg.attachment || currentMsg.attachments?.[0];
          const needsUpload =
            Boolean(fileToUpload) &&
            (!att?.fileUrl || att.fileUrl.startsWith('blob:') || att.fileUrl.startsWith('data:'));

          if (needsUpload && fileToUpload) {
            const isVideo = fileToUpload.type.startsWith('video/');
            const formData = new FormData();
            formData.append('file', fileToUpload);

            const resp = await apiClient.uploadWithProgress(
              '/documents/qgroups/upload-attachment',
              formData,
              (pct) => {
                const stage = isVideo && pct >= 95 ? 'Đang tối ưu video...' : undefined;
                params?.onUploadProgress?.(pct, stage);
              }
            );

            const rawText = await resp.text().catch(() => '');
            let upRes: any = null;
            if (rawText) {
              try {
                upRes = JSON.parse(rawText);
              } catch {
                upRes = null;
              }
            }
            if (upRes === null) {
              const errMsg =
                resp.status === 413
                  ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB của máy chủ.`
                  : `Lỗi tải tệp (Mã ${resp.status}): ${rawText.slice(0, 80) || 'Không phản hồi'}`;
              return {
                ok: false,
                status: 'upload_failed',
                data: { httpStatus: resp.status },
                error: errMsg,
              };
            }

            if (!resp.ok || !upRes?.fileUrl) {
              const errMsg =
                upRes?.detail ||
                (resp.status === 413
                  ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB.`
                  : `Không thể tải lên tệp "${fileToUpload.name}" (Mã ${resp.status}).`);
              return {
                ok: false,
                status: 'upload_failed',
                data: { httpStatus: resp.status, response: upRes },
                error: errMsg,
              };
            }

            const prevAtt = currentMsg.attachment || currentMsg.attachments?.[0];
            const isVoiceAudio = (upRes.type || prevAtt?.type) === 'audio';
            const hasFriendlyPrevName =
              Boolean(prevAtt?.name) &&
              !/^voice_\d+\.(?:webm|wav|ogg|mp3|m4a|aac)$/i.test(String(prevAtt?.name || '').trim());
            const resolvedAttName =
              isVoiceAudio && hasFriendlyPrevName ? prevAtt!.name : upRes.name || prevAtt?.name;
            const nextAtt = prevAtt
              ? {
                  ...prevAtt,
                  type: (upRes.type || prevAtt.type) as any,
                  name: resolvedAttName,
                  size: upRes.size || prevAtt.size,
                  fileType: upRes.fileType || prevAtt.fileType,
                  fileUrl: upRes.fileUrl,
                  localPreviewUrl:
                    prevAtt.localPreviewUrl ||
                    (prevAtt.fileUrl?.startsWith('blob:') ? prevAtt.fileUrl : undefined),
                }
              : undefined;

            currentMsg = {
              ...currentMsg,
              deliveryStatus: 'sending',
              uploadProgress: 100,
              uploadStage: undefined,
              attachment: nextAtt,
              attachments: nextAtt ? [nextAtt] : undefined,
            };
            params?.onAttachmentUploaded?.(currentMsg);
          }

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
          let qs = Array.isArray(params?.questions) ? params.questions : [];
          let examTitle = params?.examTitle || params?.examSubject || 'De_Thi_QuizGen_AI';
          if (qs.length === 0 && params?.examId) {
            const exRes = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(params.examId)}`);
            if (exRes.ok) {
              const exData = await exRes.json();
              qs = Array.isArray(exData?.questions) ? exData.questions : [];
              examTitle = exData?.title || examTitle;
            }
          }
          if (qs.length === 0) {
            return { ok: false, status: 'invalid_params', error: 'Bộ đề thi chưa có câu hỏi để xuất tệp gửi qua Q-Group.' };
          }

          const fmt = String(params?.format || 'docx').toLowerCase() === 'pdf' ? 'pdf' : 'docx';
          const expRes = await apiClient.fetch(`${API_BASE}/exams/export`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              examTitle,
              title: examTitle,
              subjectName: params?.examSubject || examTitle,
              subject: params?.examSubject || examTitle,
              format: fmt,
              questions: qs,
              includeAnswerKey: true,
              includeOmrSheet: true,
            }),
          });
          if (!expRes.ok) {
            return { ok: false, status: 'export_failed', error: `Không thể xuất tệp đề (${expRes.status}).` };
          }
          const blob = await expRes.blob();
          const mimeType =
            fmt === 'pdf'
              ? 'application/pdf'
              : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
          const fileName = `${sanitizeFilenameBase(examTitle)}.${fmt}`;
          const formData = new FormData();
          formData.append('file', new Blob([blob], { type: mimeType }), fileName);

          const upRes = await apiClient.fetch(`${API_BASE}/documents/qgroups/upload-attachment`, {
            method: 'POST',
            body: formData,
          });
          const upJson = await upRes.json().catch(() => null);
          if (!upRes.ok || !upJson?.fileUrl) {
            return { ok: false, status: 'upload_failed', error: 'Không thể tải tệp đề thi lên máy chủ Q-Group.' };
          }
          attachment = {
            id: `att-${Date.now()}`,
            type: upJson.type || 'file',
            name: upJson.name || fileName,
            size: upJson.size || '',
            fileType: upJson.fileType || mimeType,
            fileUrl: upJson.fileUrl,
          };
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
  });

  register('qgroup.chatManage', async (params: any = {}) => {
    const rawAct = String(params?.operation || params?.action || '').trim().toLowerCase();
    if (rawAct === 'start_huddle') {
      const targetGroupId = String(params?.targetId || params?.groupId || '').trim();
      const targetName = String(params?.targetName || params?.groupName || targetGroupId || '').trim();
      const targetEmail = String(params?.targetEmail || '').trim().toLowerCase();
      if (!targetGroupId && !targetName && !targetEmail) {
        return {
          ok: false,
          status: 'invalid_params',
          error: 'MISSING_QGROUP_TARGET',
        };
      }
      await run('ui.openView', { screen: 'qgroup' });
      const selRes = await run('ui.interact', {
        targetScreen: 'qgroup',
        actionType: 'select_item',
        elementId: 'qgroup-conversation-item',
        selector: 'qgroup-conversation-item',
        itemId: targetGroupId || targetEmail || targetName,
        targetGroupId: targetGroupId || undefined,
        targetPartnerEmail: targetEmail || undefined,
        targetGroupName: targetName || undefined,
        targetName: targetName || undefined,
      });
      let openedViaEventFallback = false;
      if (!selRes.ok) {
        if (!targetGroupId) return selRes;
        window.dispatchEvent(new CustomEvent('quizgen:open-group', { detail: { groupId: targetGroupId } }));
        openedViaEventFallback = true;
      }
      const waitRes = await run('ui.interact', {
        targetScreen: 'qgroup',
        actionType: 'wait_for',
        selector: '[data-testid="qgroup-header-huddle-btn"]',
        timeoutMs: 3500,
      });
      if (!waitRes.ok) return selRes.ok ? waitRes : selRes;
      const clickRes = await run('ui.interact', {
        targetScreen: 'qgroup',
        actionType: 'click',
        elementId: 'qgroup-header-huddle-btn',
        targetName: 'qgroup-header-huddle-btn',
      });
      if (!clickRes.ok) return clickRes;
      return {
        ok: true,
        status: 'huddle_started',
        data: { targetGroupId, targetName, ...(openedViaEventFallback ? { openedViaEventFallback: true } : {}) },
      };
    }
    if (rawAct === 'mute' || rawAct === 'unmute' || rawAct === 'set_mute') {
      return run('qgroup.setPreference', {
        ...params,
        action: 'mute',
        value: rawAct === 'unmute' ? false : params?.value ?? params?.muted ?? true,
      });
    }
    if (rawAct === 'pin' || rawAct === 'unpin' || rawAct === 'set_pin') {
      return run('qgroup.setPreference', {
        ...params,
        action: 'pin',
        value: rawAct === 'unpin' ? false : params?.value ?? params?.pinned ?? true,
      });
    }
    if (rawAct === 'hide_chat' || rawAct === 'hide_group' || rawAct === 'hide_dm' || rawAct === 'delete_dm') {
      return run('qgroup.membership', {
        ...params,
        action: 'hide_chat',
      });
    }
    if (rawAct === 'clear_messages' || rawAct === 'delete_messages' || rawAct === 'delete_group') {
      return run('qgroup.membership', {
        ...params,
        action: rawAct,
      });
    }
    return run('qgroup.sendMessage', {
      ...params,
      action: rawAct || 'send_message',
    });
  });

  registerQGroupMembershipCommand(register, run);
}
