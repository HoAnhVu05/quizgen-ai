import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import { dispatchWindowEvent, playCommandWithReplay, resolveQGroupTarget } from './helpers';
import type { MembershipCtx } from './qgroupMembershipHelpers';

export async function handleMembershipSettingsAction(ctx: MembershipCtx): Promise<CommandResult | null> {
  const { user, params, action, skipVisual, silentSync, alreadyExecuted, delta, steps } = ctx;

  if (action === 'update_group') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    if (!groupId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để cập nhật nhóm Q-Group.' };
    }
    const patchBody = params?.patch || params?.updates || {
      ...(params?.name !== undefined ? { name: params.name } : {}),
      ...(params?.department !== undefined ? { department: params.department } : {}),
      ...(params?.description !== undefined ? { description: params.description } : {}),
      ...(params?.joinPolicy !== undefined ? { joinPolicy: params.joinPolicy } : {}),
      ...(params?.members !== undefined ? { members: params.members } : {}),
      ...(params?.memberCount !== undefined ? { memberCount: params.memberCount } : {}),
      ...(params?.pinnedBy !== undefined ? { pinnedBy: params.pinnedBy } : {}),
    };
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}`,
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
              error: resData?.detail || resData?.message || `Cập nhật nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'update_group', targetId: groupId, groupId });
        }
        return {
          ok: true,
          status: 'updated',
          data: { action: 'update_group', groupId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'update_settings') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    if (!groupId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để lưu cài đặt nhóm.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/settings`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                name: params?.name,
                department: params?.department,
                description: params?.description,
                joinPolicy: params?.joinPolicy,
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
              error: resData?.detail || resData?.message || `Lưu cài đặt nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'update_settings', targetId: groupId, groupId });
        }
        return {
          ok: true,
          status: resData?.status || 'updated',
          data: {
            action: 'update_settings',
            groupId,
            httpStatus,
            response: resData,
            ...(resData && typeof resData === 'object' ? resData : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'join_qgroup' || action === 'join_by_code') {
    let code = String(delta?.code || params?.code || params?.joinCode || '').trim().toUpperCase();
    if (!alreadyExecuted && !code && (params?.targetId || params?.groupId || params?.targetName)) {
      const matched = await resolveQGroupTarget(params?.targetId || params?.groupId, params?.targetName);
      code = String(matched?.code || '').trim().toUpperCase();
    }
    if (!code && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu mã phòng Q-Group cần tham gia.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(code)}/join-by-code`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                userEmail: params?.userEmail || user.email,
                userName: params?.userName || user.fullName,
                userTitle: params?.userTitle || user.academicTitle || 'ThS.',
              }),
            }
          );
          httpStatus = res.status;
          if (res.status === 404) {
            const notFoundBody = {
              status: 'not_found',
              message: `Không tìm thấy kênh học thuật Giảng viên với mã ${code}.`,
            };
            return {
              ok: false,
              status: 'not_found',
              data: {
                action: 'join_by_code',
                code,
                httpStatus: 404,
                response: notFoundBody,
                ...notFoundBody,
              },
              error: notFoundBody.message,
            };
          }
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { action: 'join_by_code', code, httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Tham gia nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync && (alreadyExecuted || resData?.status === 'joined' || resData?.status === 'pending')) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'join_by_code',
            groupId: resData?.group?.id || delta?.groupId,
            targetId: resData?.group?.id || delta?.groupId,
          });
        }
        return {
          ok: true,
          status: resData?.status || 'joined',
          data: {
            action: 'join_by_code',
            code,
            httpStatus,
            response: resData,
            ...(resData && typeof resData === 'object' ? resData : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'clear_messages') {
    const rawGroupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    const matched = rawGroupId
      ? { id: rawGroupId }
      : await resolveQGroupTarget(undefined, params?.targetName, params?.targetEmail);
    const groupId = String(matched?.id || rawGroupId || '').trim();
    if (!groupId) {
      return { ok: false, status: 'not_found', error: 'Không tìm thấy cuộc trò chuyện cần xóa tin nhắn.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/messages`,
            {
              method: 'DELETE',
              headers: { 'X-User-Email': String(params?.userEmail || user.email || '') },
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus, response: resData },
              error: resData?.detail || resData?.message || `Không thể xóa tin nhắn (${httpStatus}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'clear_messages',
            groupId,
            targetId: groupId,
          });
        }
        return {
          ok: true,
          status: 'cleared',
          data: { action: 'clear_messages', groupId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'transfer_owner') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    const newOwnerEmail = String(delta?.newOwnerEmail || params?.newOwnerEmail || '').trim();
    if ((!groupId || !newOwnerEmail) && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc newOwnerEmail để chuyển quyền.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/transfer-owner`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                currentOwnerEmail: params?.currentOwnerEmail || user.email,
                currentOwnerName: params?.currentOwnerName || user.fullName,
                newOwnerEmail,
                newOwnerName: params?.newOwnerName || newOwnerEmail.split('@')[0],
                alsoLeave: Boolean(params?.alsoLeave),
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
              error: resData?.detail || resData?.message || `Chuyển quyền trưởng nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', { action: 'transfer_owner', groupId, newOwnerEmail });
        }
        return {
          ok: true,
          status: 'transferred',
          data: { action: 'transfer_owner', groupId, newOwnerEmail, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  return null;
}
