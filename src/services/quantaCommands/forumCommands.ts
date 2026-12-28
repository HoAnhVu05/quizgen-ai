import { getCurrentUserFromStorage, resolveForumPostTarget } from './helpers';
import type { ForumActionCtx, RegisterFn } from './forumCommandsHelpers';
import { handleForumCreate, handleForumEdit } from './forumCommandsCreateEdit';
import { handleForumInteractAction } from './forumCommandsInteract';

/**
 * Đăng ký lệnh Diễn đàn Học thuật (`forum.managePost`).
 */
export function registerForumCommands(register: RegisterFn): void {
  register('forum.managePost', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const rawAction = String(params?.action || params?.operation || 'create').trim().toLowerCase();
    const action = rawAction === 'like' || rawAction === 'comment' ? 'like_comment' : rawAction;
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const delta = params?.deltaPayload;

    const ctx: ForumActionCtx = {
      user,
      params,
      rawAction,
      action,
      alreadyExecuted,
      skipVisual: Boolean(params?.skipVisual),
      skipNavigate: Boolean(params?.skipNavigate),
      silentSync: Boolean(params?.silentSync),
      draftOnly: !alreadyExecuted && (Boolean(params?.draftOnly) || params?.autoSubmit === false),
      delta,
    };

    if (action === 'create') {
      return await handleForumCreate(ctx);
    }

    const deltaPostId = String(delta?.deletedPostId || delta?.updatedPostId || delta?.interactedPostId || delta?.id || delta?.postId || params?.postId || params?.targetId || '').trim();
    const post =
      params?.post && params.post.id
        ? params.post
        : alreadyExecuted && deltaPostId
          ? { id: deltaPostId, ...(delta && typeof delta === 'object' ? delta : {}) }
          : await resolveForumPostTarget(params?.postId || params?.targetId, params?.postTitle || params?.title);
    if (!post) {
      return { ok: false, status: 'not_found', error: 'Không tìm thấy bài viết Diễn đàn mục tiêu.' };
    }

    if (action === 'edit') {
      return await handleForumEdit(ctx, post);
    }

    const interactRes = await handleForumInteractAction(ctx, post);
    if (interactRes) return interactRes;

    return {
      ok: false,
      status: 'invalid_params',
      error: `Hành động forum.managePost không hợp lệ: "${rawAction}".`,
    };
  });
}
