import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler, CommandResult } from '../quantaCommandRegistry';
import {
  isConversationPinned,
  isGroupMuted,
  setConversationPinned,
  setGroupMuted,
} from '../../utils/notificationPrefs';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  playCommandWithReplay,
} from './helpers';

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;
export type RunFn = (id: string, params?: any) => Promise<CommandResult>;

export function filterStepsForOptions(rawSteps: unknown, skipVisual: boolean, skipNavigate: boolean): any[] {
  if (skipVisual || !Array.isArray(rawSteps)) return [];
  if (!skipNavigate) return rawSteps;
  return rawSteps.filter((s: any) => s?.kind !== 'navigate' && s?.action !== 'navigate');
}

export function sanitizeFilenameBase(raw: string): string {
  return (
    raw
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-zA-Z0-9_-]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 60) || 'De_Thi_QuizGen_AI'
  );
}

export function registerQGroupPreferenceCommands(register: RegisterFn, run: RunFn): void {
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
}
