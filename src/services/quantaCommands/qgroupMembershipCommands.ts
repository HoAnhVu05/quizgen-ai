import type { CommandResult } from '../quantaCommandRegistry';
import { getCurrentUserFromStorage } from './helpers';
import { filterStepsForOptions, type MembershipCtx, type RegisterFn, type RunFn } from './qgroupMembershipHelpers';
import { handleMembershipFriendAction } from './qgroupMembershipFriends';
import { handleMembershipLifecycleAction } from './qgroupMembershipLifecycle';
import { handleMembershipSettingsAction } from './qgroupMembershipSettings';
import { handleMembershipMembersAction } from './qgroupMembershipMembers';

/**
 * Đăng ký lệnh quản lý bạn bè & thành viên Q-Group (`qgroup.membership`).
 */
export function registerQGroupMembershipCommand(register: RegisterFn, run?: RunFn): void {
  register('qgroup.membership', async (params: any = {}): Promise<CommandResult> => {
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
    const ctx: MembershipCtx = {
      user,
      params,
      action,
      skipVisual,
      skipNavigate,
      silentSync: Boolean(params?.silentSync),
      alreadyExecuted: Boolean(params?.alreadyExecutedByBackend),
      delta: params?.deltaPayload,
      steps: filterStepsForOptions(params?.visualSteps, skipVisual, skipNavigate),
    };

    const friendRes = await handleMembershipFriendAction(ctx);
    if (friendRes) return friendRes;

    const lifecycleRes = await handleMembershipLifecycleAction(ctx);
    if (lifecycleRes) return lifecycleRes;

    const settingsRes = await handleMembershipSettingsAction(ctx);
    if (settingsRes) return settingsRes;

    const membersRes = await handleMembershipMembersAction(ctx);
    if (membersRes) return membersRes;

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
