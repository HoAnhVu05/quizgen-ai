import { getCurrentUserFromStorage } from './helpers';
import { registerQGroupMembershipCommand } from './qgroupMembershipCommands';
import { type RegisterFn, type RunFn, registerQGroupPreferenceCommands } from './qgroupCommandsPrefs';
import { handleQGroupMessageOp, type QGroupMsgCtx } from './qgroupCommandsMsgOps';
import { handleQGroupSendBody } from './qgroupCommandsSend';

/**
 * Đăng ký nhóm lệnh Q-Group (`qgroup.setPreference`, `qgroup.setMute`, `qgroup.setPin`, `qgroup.sendMessage`, `qgroup.membership`).
 */
export function registerQGroupCommands(register: RegisterFn, run: RunFn): void {
  registerQGroupPreferenceCommands(register, run);

  register('qgroup.sendMessage', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const ctx: QGroupMsgCtx = {
      user,
      params,
      action: String(params?.action || 'send_message').trim().toLowerCase(),
      skipVisual: Boolean(params?.skipVisual),
      skipNavigate: Boolean(params?.skipNavigate),
      silentSync: Boolean(params?.silentSync),
      alreadyExecuted: Boolean(params?.alreadyExecutedByBackend),
      delta: params?.deltaPayload,
      explicitGroupId: String(params?.groupId || params?.targetGroupId || params?.targetId || '').trim(),
    };

    const opRes = await handleQGroupMessageOp(ctx);
    if (opRes) return opRes;

    return await handleQGroupSendBody(ctx);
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
