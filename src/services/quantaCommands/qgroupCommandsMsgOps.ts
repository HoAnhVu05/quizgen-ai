import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  playCommandWithReplay,
  resolveQGroupTarget,
} from './helpers';
import { filterStepsForOptions } from './qgroupCommandsPrefs';

export interface QGroupMsgCtx {
  user: ReturnType<typeof getCurrentUserFromStorage>;
  params: any;
  action: string;
  skipVisual: boolean;
  skipNavigate: boolean;
  silentSync: boolean;
  alreadyExecuted: boolean;
  delta: any;
  explicitGroupId: string;
}

export async function handleQGroupMessageOp(ctx: QGroupMsgCtx): Promise<CommandResult | null> {
  const { user, params, action, skipVisual, skipNavigate, silentSync, alreadyExecuted, delta, explicitGroupId } = ctx;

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

  return null;
}
