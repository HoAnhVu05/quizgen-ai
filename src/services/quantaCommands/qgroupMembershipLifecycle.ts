import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';
import type { MembershipCtx } from './qgroupMembershipHelpers';

export async function handleMembershipLifecycleAction(ctx: MembershipCtx): Promise<CommandResult | null> {
  const { user, params, action, skipVisual, skipNavigate, silentSync, alreadyExecuted, delta, steps } = ctx;

  if (action === 'create_group') {
    const groupPayload = params?.groupPayload;
    const groupName =
      String(delta?.name || groupPayload?.name || params?.groupName || params?.name || '').trim() ||
      'Nhóm học thuật mới';
    return await playCommandWithReplay(
      steps,
      async () => {
        let finalId = String(delta?.id || delta?.groupId || groupPayload?.id || `qg-${Date.now()}`);
        let createdGroup: any = undefined;
        let createdRaw: any = null;
        let httpStatus: number | undefined;

        if (!alreadyExecuted) {
          const now = new Date().toISOString();
          const payload = groupPayload || {
            id: finalId,
            code: `QG-${Math.random().toString(36).slice(2, 8).toUpperCase()}`,
            name: groupName,
            department: params?.department || user.department || 'Khoa Chuyên Ngành',
            description: params?.description || '',
            ownerEmail: user.email,
            ownerName: user.fullName,
            joinPolicy: 'approval_required',
            memberCount: 1,
            members: user.email ? [user.email] : [],
            pendingRequests: [],
            isDirect: false,
            updatedAt: now,
          };

          const maxAttempts = Math.max(1, Number(params?.retryCount) || 1);
          let lastErr = '';
          let succeeded = false;
          for (let attempt = 0; attempt < maxAttempts; attempt++) {
            try {
              const res = await apiClient.fetch(`${API_BASE}/documents/qgroups`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
              });
              httpStatus = res.status;
              createdRaw = await res.json().catch(() => null);
              if (res.ok && createdRaw?.status !== 'error') {
                createdGroup = createdRaw?.group;
                finalId = createdGroup?.id || finalId;
                succeeded = true;
                break;
              }
              lastErr = createdRaw?.detail || createdRaw?.message || `HTTP ${res.status}`;
            } catch (err: any) {
              lastErr = err?.message || 'Lỗi kết nối máy chủ.';
            }
          }
          if (!succeeded) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus, response: createdRaw },
              error: lastErr || `Tạo nhóm Q-Group thất bại (${httpStatus || 'network'}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'create_group',
            targetId: finalId,
            groupId: finalId,
            createdGroup: createdGroup ||
              delta?.group || {
                id: finalId,
                code: params?.groupPayload?.code || `QG-${String(finalId).slice(-6).toUpperCase()}`,
                name: groupName,
                department: params?.department || user.department || 'Khoa Chuyên Ngành',
                description: params?.description || '',
                ownerEmail: user.email,
                ownerName: user.fullName,
                members: user.email ? [user.email] : [],
                messages: [],
                isDirect: false,
                ...(params?.isStudyChannel ? { isStudyChannel: true } : {}),
              },
            ...(delta || {}),
          });
          if (!skipNavigate) {
            dispatchWindowEvent('quizgen:open-group', { groupId: finalId });
          }
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-create-group-btn', 'Tạo nhóm Q-Group', 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'created',
          data: {
            action: 'create_group',
            groupId: finalId,
            groupName,
            group: createdGroup,
            httpStatus,
            response: createdRaw,
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'leave_group') {
    const explicitGroupId = String(params?.groupId || params?.targetId || '').trim();
    const deltaGroupId = String(delta?.groupId || delta?.targetId || '').trim();
    const grp =
      alreadyExecuted && deltaGroupId
        ? { id: deltaGroupId }
        : explicitGroupId && skipVisual
        ? { id: explicitGroupId }
        : await resolveQGroupTarget(explicitGroupId, params?.groupName || params?.targetName);
    const groupId = String(grp?.id || explicitGroupId || '').trim();
    if (!groupId) {
      return { ok: false, status: 'not_found', error: 'Không tìm thấy nhóm Q-Group cần rời.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = null;
        let httpStatus: number | undefined;
        if (!alreadyExecuted) {
          const isSoleOwner =
            !params?.forceLeave &&
            grp &&
            String((grp as any).ownerEmail || '').toLowerCase() === user.email &&
            ((grp as any).members || []).filter((m: string) => String(m).toLowerCase() !== user.email).length === 0;
          if (isSoleOwner) {
            return {
              ok: false,
              status: 'confirmation_required',
              error: 'Thầy/Cô đang là trưởng nhóm duy nhất. Vui lòng dùng thao tác giải tán nhóm (disband_group) và xác nhận trước khi hủy nhóm vĩnh viễn.',
            };
          }
          const endpoint = `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/leave`;
          const body = { userEmail: params?.userEmail || user.email, userName: params?.userName || user.fullName };

          const res = await apiClient.fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
          });
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Rời nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'leave_group',
            targetId: groupId,
            groupId,
            ...(delta || {}),
          });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-chat-header', 'Rời nhóm Q-Group', 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'left',
          data: { action: 'leave_group', groupId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'disband_group') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    if (!groupId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để giải tán nhóm.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/disband`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ ownerEmail: params?.ownerEmail || user.email }),
            }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Giải tán nhóm thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'disband_group',
            deletedGroupId: groupId,
            groupId,
          });
        }
        return {
          ok: true,
          status: 'disbanded',
          data: { action: 'disband_group', groupId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'hide_chat') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    if (!groupId) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để ẩn cuộc trò chuyện.' };
    }
    const hidden = params?.hidden !== false;
    const myEmail = String(params?.userEmail || user.email || '').trim().toLowerCase();
    return await playCommandWithReplay(
      steps,
      async () => {
        if (typeof window !== 'undefined' && typeof localStorage !== 'undefined') {
          try {
            const storageKey = `quizgen_hidden_qgroups_${myEmail}`;
            const rawList = localStorage.getItem(storageKey);
            const parsed = rawList ? JSON.parse(rawList) : [];
            const next = new Set<string>(Array.isArray(parsed) ? parsed.map((v) => String(v)) : []);
            if (hidden) {
              next.add(groupId);
            } else {
              next.delete(groupId);
            }
            localStorage.setItem(storageKey, JSON.stringify([...next]));
          } catch {}
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'hide_chat',
            hiddenGroupId: groupId,
            groupId,
            hidden,
            ...(delta && typeof delta === 'object' ? delta : {}),
          });
        }
        return {
          ok: true,
          status: hidden ? 'hidden' : 'unhidden',
          data: { action: 'hide_chat', groupId, hidden, ...(delta && typeof delta === 'object' ? delta : {}) },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'delete_group') {
    const groupId = String(delta?.targetId || delta?.groupId || params?.groupId || params?.targetId || '').trim();
    if (!groupId && !alreadyExecuted) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để xóa cuộc trò chuyện.' };
    }
    return await playCommandWithReplay(
      steps,
      async () => {
        let resData: any = delta && typeof delta === 'object' ? delta : null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}`,
            { method: 'DELETE' }
          );
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus: res.status, response: resData },
              error: resData?.detail || resData?.message || `Xóa cuộc trò chuyện thất bại (${res.status}).`,
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:qgroup-sync', {
            action: 'delete_group',
            deletedGroupId: groupId,
            groupId,
          });
        }
        return {
          ok: true,
          status: 'deleted',
          data: { action: 'delete_group', groupId, httpStatus, response: resData },
        };
      },
      { skipVisual }
    );
  }

  return null;
}
