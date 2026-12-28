import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';
import { type MembershipCtx, resolveTargetEmailForFriend } from './qgroupMembershipHelpers';

export async function handleMembershipFriendAction(ctx: MembershipCtx): Promise<CommandResult | null> {
  const { user, params, action, skipVisual, silentSync, alreadyExecuted, delta, steps } = ctx;

  if (action === 'add_friend') {
    const rawTarget = String(
      delta?.targetEmail ||
        params?.requestPayload?.targetEmail ||
        params?.targetEmail ||
        params?.targetName ||
        ''
    ).trim();
    const targetEmail =
      (alreadyExecuted || params?.skipLookup || params?.requestPayload) && rawTarget.includes('@')
        ? rawTarget.toLowerCase()
        : await resolveTargetEmailForFriend(rawTarget);
    const senderEmail = String(params?.requestPayload?.senderEmail || user.email || '').trim();
    if (!alreadyExecuted && (!senderEmail || !targetEmail)) {
      return { ok: false, status: 'not_found', error: `Không tìm thấy email đồng nghiệp "${rawTarget}".` };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = null;
        let httpStatus: number | undefined;
        if (!alreadyExecuted) {
          const reqPayload = params?.requestPayload
            ? {
                ...params.requestPayload,
                recipientEmail: params.requestPayload.recipientEmail || targetEmail,
              }
            : {
                id: `fr-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                senderEmail: user.email,
                senderName: user.fullName,
                senderTitle: user.academicTitle,
                targetEmail,
                recipientEmail: targetEmail,
                status: 'pending',
                requestedAt: new Date().toISOString(),
              };
          const res = await apiClient.fetch(`${API_BASE}/documents/friend-requests`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(reqPayload),
          });
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Gửi lời mời kết bạn thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'add_friend', targetEmail, ...(delta || {}) });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-add-friend-btn', 'Gửi lời mời kết bạn', 800, { skipVisual });
        }
        return {
          ok: true,
          status: resData?.status || 'sent',
          data: {
            action: 'add_friend',
            targetEmail,
            httpStatus,
            response: resData,
            ...(resData && typeof resData === 'object' ? resData : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'respond_friend') {
    const decision =
      params?.decision === 'reject' || params?.decision === 'decline' ? 'reject' : 'accept';
    let requestId = String(delta?.requestId || params?.requestId || '').trim();
    if (!alreadyExecuted && !requestId && user.email) {
      const listRes = await apiClient.fetch(
        `${API_BASE}/documents/friend-requests?email=${encodeURIComponent(user.email)}&type=received`
      );
      if (listRes.ok) {
        const list = await listRes.json().catch(() => []);
        const pending = Array.isArray(list)
          ? list.filter((r: any) => !r?.status || r.status === 'pending')
          : [];
        const qEmail = String(params?.senderEmail || '').trim().toLowerCase();
        const qName = String(params?.senderName || '').trim().toLowerCase();
        const match = pending.find(
          (r: any) =>
            (qEmail && String(r.senderEmail || '').toLowerCase() === qEmail) ||
            (qName && String(r.senderName || '').toLowerCase().includes(qName))
        );
        requestId = String((match || pending[0])?.id || '').trim();
      }
    }
    if (!alreadyExecuted && !requestId) {
      return { ok: false, status: 'not_found', error: 'Không tìm thấy lời mời kết bạn đang chờ phản hồi.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = null;
        let httpStatus: number | undefined;
        if (!alreadyExecuted) {
          const bodyPayload: Record<string, any> = {
            action: decision,
            userEmail: params?.userEmail || user.email,
          };
          if (decision === 'accept' || params?.userName !== undefined) {
            bodyPayload.userName = params?.userName ?? user.fullName;
          }
          if (decision === 'accept' || params?.userAvatarUrl !== undefined) {
            bodyPayload.userAvatarUrl = params?.userAvatarUrl ?? user.avatarUrl;
          }
          const res = await apiClient.fetch(
            `${API_BASE}/documents/friend-requests/${encodeURIComponent(requestId)}/respond`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(bodyPayload),
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Phản hồi lời mời thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'respond_friend', decision, requestId, ...(delta || {}) });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-filter-invitations-btn', 'Phản hồi lời mời kết bạn', 800, { skipVisual });
        }
        return {
          ok: true,
          status: decision,
          data: { action: 'respond_friend', requestId, decision, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'cancel_friend_request') {
    const requestId = String(params?.requestId || delta?.requestId || '').trim();
    if (!requestId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu mã lời mời kết bạn cần thu hồi.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/friend-requests/${encodeURIComponent(requestId)}`,
            { method: 'DELETE' }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Không thể thu hồi lời mời kết bạn (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'cancel_friend_request', requestId });
        }
        return {
          ok: true,
          status: 'cancelled',
          data: { action: 'cancel_friend_request', requestId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'unfriend') {
    let targetEmail = String(delta?.targetEmail || params?.targetEmail || '').trim().toLowerCase();
    const myEmail = String(params?.myEmail || user.email || '').trim().toLowerCase();
    if (!alreadyExecuted && !targetEmail) {
      const grp = await resolveQGroupTarget(params?.targetId || params?.groupId, params?.targetName, params?.targetEmail);
      if (grp) {
        const cleanOwner = String(grp.ownerEmail || '').toLowerCase();
        const cleanPartner = String(grp.directPartnerEmail || '').toLowerCase();
        targetEmail = cleanPartner && cleanPartner !== myEmail ? cleanPartner : cleanOwner;
      }
    }
    if (!alreadyExecuted && (!myEmail || !targetEmail)) {
      return { ok: false, status: 'not_found', error: 'Không xác định được email bạn bè cần hủy kết bạn.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = null;
        let httpStatus: number | undefined;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/friends/unfriend`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ myEmail, targetEmail: params?.targetEmail || targetEmail }),
          });
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Hủy kết bạn thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'unfriend', targetEmail, ...(delta || {}) });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-chat-header', 'Hủy kết bạn Q-Group', 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'unfriended',
          data: { action: 'unfriend', targetEmail, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  return null;
}
