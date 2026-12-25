import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler, CommandResult } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;
type RunFn = (id: string, params?: any) => Promise<CommandResult>;

function filterStepsForOptions(rawSteps: unknown, skipVisual: boolean, skipNavigate: boolean): any[] {
  if (skipVisual || !Array.isArray(rawSteps)) return [];
  if (!skipNavigate) return rawSteps;
  return rawSteps.filter((s: any) => s?.kind !== 'navigate' && s?.action !== 'navigate');
}

async function resolveTargetEmailForFriend(query: string): Promise<string> {
  const clean = query.trim();
  if (!clean) return '';
  if (clean.includes('@')) return clean.toLowerCase();
  try {
    const res = await apiClient.fetch(
      `${API_BASE}/auth/users/lookup?query=${encodeURIComponent(clean)}`
    );
    if (res.ok) {
      const data = await res.json();
      const candidates = Array.isArray(data) ? data : data?.users || (data?.email ? [data] : []);
      if (candidates.length > 0 && candidates[0]?.email) {
        return String(candidates[0].email).trim().toLowerCase();
      }
    }
  } catch {}
  const grp = await resolveQGroupTarget(undefined, clean);
  if (grp?.directPartnerEmail) return String(grp.directPartnerEmail).trim().toLowerCase();
  return '';
}

/**
 * Đăng ký lệnh quản lý bạn bè & thành viên Q-Group (`qgroup.membership`).
 */
export function registerQGroupMembershipCommand(register: RegisterFn, run?: RunFn): void {
  register('qgroup.membership', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const rawAction = String(params?.operation || params?.action || '').trim().toLowerCase();
    const actionAlias: Record<string, string> = {
      create_qgroup: 'create_group',
      create_channel: 'create_group',
      join_group: 'join_qgroup',
      disband: 'disband_group',
      delete_messages: 'clear_messages',
    };
    const action = actionAlias[rawAction] || rawAction;
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const delta = params?.deltaPayload;
    const steps = filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate);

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

    return {
      ok: false,
      status: 'invalid_params',
      error: `Hành động qgroup.membership không hợp lệ: "${action}".`,
    };
  });

  if (run) {
    register('qgroup.group', (params: any = {}) => {
      const rawAct = String(params?.operation || params?.action || 'create_group').trim().toLowerCase();
      const groupAlias: Record<string, string> = {
        create: 'create_group',
        join: 'join_qgroup',
        leave: 'leave_group',
        disband: 'disband_group',
        delete: 'delete_group',
        update: 'update_group',
        settings: 'update_settings',
        invite: 'send_invitation',
        invite_member: 'send_invitation',
        add_member: 'add_member',
        respond_invite: 'respond_invitation',
        cancel_invite: 'cancel_invitation',
        kick: 'kick_member',
        respond_join: 'respond_join_request',
        transfer: 'transfer_owner',
      };
      return run('qgroup.membership', { ...params, action: groupAlias[rawAct] || rawAct });
    });

    register('qgroup.friend', (params: any = {}) => {
      const rawAct = String(params?.operation || params?.action || 'add_friend').trim().toLowerCase();
      const friendAlias: Record<string, string> = {
        add: 'add_friend',
        send_request: 'add_friend',
        respond: 'respond_friend',
        respond_request: 'respond_friend',
        respond_friend_request: 'respond_friend',
        accept: 'respond_friend',
        reject: 'respond_friend',
        decline: 'respond_friend',
        cancel: 'cancel_friend_request',
        cancel_request: 'cancel_friend_request',
        remove: 'unfriend',
      };
      const inferredDecision =
        rawAct === 'reject' || rawAct === 'decline'
          ? 'reject'
          : rawAct === 'accept'
          ? 'accept'
          : params?.decision;
      return run('qgroup.membership', {
        ...params,
        action: friendAlias[rawAct] || rawAct,
        ...(inferredDecision ? { decision: inferredDecision } : {}),
      });
    });
  }
}
