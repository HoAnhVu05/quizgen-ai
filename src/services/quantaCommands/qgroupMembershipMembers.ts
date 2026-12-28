import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import { dispatchWindowEvent, playCommandWithReplay } from './helpers';
import type { MembershipCtx } from './qgroupMembershipHelpers';

export async function handleMembershipMembersAction(ctx: MembershipCtx): Promise<CommandResult | null> {
  const { user, params, action, skipVisual, silentSync, alreadyExecuted, delta, steps } = ctx;

  if (action === 'send_invitation') {
    const invPayload = params?.invitationPayload || {
      id: params?.invitationId || `inv-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      groupId: params?.groupId,
      groupCode: params?.groupCode,
      groupName: params?.groupName,
      department: params?.department || 'Khoa Công nghệ Thông tin',
      inviterEmail: params?.inviterEmail || user.email,
      inviterName: params?.inviterName || user.fullName,
      targetEmail: String(params?.targetEmail || '').trim().toLowerCase(),
      targetName: params?.targetName,
      status: 'pending',
      invitedAt: new Date().toISOString(),
    };
    if (!invPayload.groupId || !invPayload.targetEmail) {
      if (!alreadyExecuted) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu thông tin nhóm hoặc email người nhận lời mời.' };
      }
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/qgroups/invitations`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(invPayload),
          });
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Không thể gửi lời mời nhóm (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'send_invitation',
            groupId: invPayload.groupId || delta?.groupId,
            targetEmail: invPayload.targetEmail || delta?.targetEmail,
          });
        }
        return {
          ok: true,
          status: 'sent',
          data: {
            action: 'send_invitation',
            invitation: invPayload,
            httpStatus,
            response: resData,
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'respond_invitation') {
    const invitationId = String(delta?.invitationId || params?.invitationId || params?.invId || '').trim();
    const decision =
      params?.decision === 'reject' || params?.decision === 'decline' ? 'reject' : 'accept';
    if (!invitationId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu mã lời mời tham gia nhóm.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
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
            `${API_BASE}/documents/qgroups/invitations/${encodeURIComponent(invitationId)}/respond`,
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
              error: resData?.detail || resData?.message || `Phản hồi lời mời nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'respond_invitation', invitationId, decision });
        }
        return {
          ok: true,
          status: decision,
          data: {
            action: 'respond_invitation',
            invitationId,
            decision,
            httpStatus,
            response: resData,
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'cancel_invitation') {
    const invitationId = String(delta?.invitationId || params?.invitationId || params?.invId || '').trim();
    if (!invitationId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu mã lời mời nhóm cần thu hồi.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/invitations/${encodeURIComponent(invitationId)}`,
            { method: 'DELETE' }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Không thể thu hồi lời mời nhóm (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'cancel_invitation', invitationId });
        }
        return {
          ok: true,
          status: 'cancelled',
          data: { action: 'cancel_invitation', invitationId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'kick_member') {
    const groupId = String(delta?.groupId || params?.groupId || params?.targetId || '').trim();
    const targetEmail = String(delta?.targetEmail || params?.targetEmail || '').trim();
    if ((!groupId || !targetEmail) && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc targetEmail để loại thành viên.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/kick-member`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                targetEmail,
                targetName: params?.targetName,
                adminName: params?.adminName || user.fullName,
              }),
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Không thể loại thành viên (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'kick_member', groupId, targetEmail });
        }
        return {
          ok: true,
          status: resData?.status || 'kicked',
          data: {
            action: 'kick_member',
            groupId,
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

  if (action === 'respond_join_request') {
    const groupId = String(delta?.groupId || params?.groupId || params?.targetId || '').trim();
    const requestId = String(delta?.requestId || params?.requestId || '').trim();
    const targetEmail = String(delta?.targetEmail || params?.targetEmail || '').trim().toLowerCase();
    const decision =
      params?.decision === 'reject' || params?.joinAction === 'reject' ? 'reject' : 'approve';
    if ((!groupId || !targetEmail) && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc targetEmail để duyệt yêu cầu tham gia.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/respond-join-request`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                requestId,
                targetEmail,
                action: decision,
                adminName: params?.adminName || user.fullName,
              }),
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Phê duyệt yêu cầu thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'respond_join_request',
            groupId,
            requestId,
            targetEmail,
            decision,
          });
        }
        return {
          ok: true,
          status: resData?.status || decision,
          data: {
            action: 'respond_join_request',
            groupId,
            requestId,
            targetEmail,
            decision,
            httpStatus,
            response: resData,
            ...(resData && typeof resData === 'object' ? resData : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'add_member') {
    const groupId = String(delta?.groupId || params?.groupId || params?.targetId || '').trim();
    const email = String(delta?.targetEmail || params?.email || params?.targetEmail || '').trim().toLowerCase();
    if ((!groupId || !email) && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc email thành viên cần thêm.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/members`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                email,
                name: params?.name || email,
                inviterName: params?.inviterName || user.fullName,
                group: params?.group,
              }),
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Thêm thành viên thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'add_member', groupId, targetEmail: email });
        }
        return {
          ok: true,
          status: 'added',
          data: { action: 'add_member', groupId, email, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  return null;
}
