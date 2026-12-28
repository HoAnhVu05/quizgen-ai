import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  playCommandWithReplay,
  resolveQGroupTarget,
  spotlightIfVisible,
} from './helpers';
import {
  cleanForumMarkup,
  ensureForumPostOnServer,
  type ForumActionCtx,
  patchForumPostsCache,
} from './forumCommandsHelpers';

export async function handleForumInteractAction(ctx: ForumActionCtx, post: any): Promise<CommandResult | null> {
  const { user, params, rawAction, action, alreadyExecuted, skipVisual, silentSync, delta } = ctx;

  if (action === 'delete') {
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}`,
            { method: 'DELETE' }
          );
          if (!res.ok) {
            const errJson = await res.json().catch(() => null);
            return {
              ok: false,
              status: 'failed',
              error: errJson?.detail || `Xóa bài viết thất bại (${res.status}).`,
            };
          }
        }
        patchForumPostsCache((arr) => arr.filter((p: any) => p?.id !== post.id));
        if (!silentSync) {
          dispatchWindowEvent('quanta:forum-sync', { deletedPostId: post.id });
        }
        if (!params?.visualSteps && !skipVisual) {
          await spotlightIfVisible('forum-main-feed', 'Xóa bài Diễn đàn', 800, { skipVisual });
        }
        return { ok: true, status: 'deleted', data: { action: 'delete', postId: post.id } };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  if (action === 'like_comment') {
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let likeData: { likes?: number; hasLiked?: boolean } = {};
        let createdComment: any = null;

        if (!alreadyExecuted) {
          const doLike = params?.doLike !== false && rawAction !== 'comment';
          if (doLike) {
            const alreadyLiked =
              !params?.toggleLike &&
              Array.isArray(post.likedBy) &&
              user.email
                ? post.likedBy.some((e: string) => String(e).toLowerCase() === user.email)
                : false;
            if (!alreadyLiked) {
              const likePayload = JSON.stringify({ userEmail: user.email });
              let likeRes = await apiClient.fetch(
                `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/like`,
                {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: likePayload,
                }
              );
              if (likeRes.status === 404 && post.title && post.content) {
                await ensureForumPostOnServer(post);
                likeRes = await apiClient.fetch(
                  `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/like`,
                  {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: likePayload,
                  }
                );
              }
              if (likeRes.ok) {
                const likeJson = await likeRes.json().catch(() => null);
                if (likeJson && typeof likeJson === 'object') {
                  if (typeof likeJson.likes === 'number') likeData.likes = likeJson.likes;
                  if (typeof likeJson.hasLiked === 'boolean') likeData.hasLiked = likeJson.hasLiked;
                }
              } else {
                return {
                  ok: false,
                  status: 'failed',
                  error: `Thả cảm xúc bài viết thất bại (${likeRes.status}).`,
                };
              }
            }
          }
          const commentText = cleanForumMarkup(params?.commentText || params?.content || params?.text);
          if (commentText) {
            const commentPayload = JSON.stringify({
              authorEmail: params?.authorEmail ?? user.email,
              authorName: params?.authorName ?? user.fullName,
              authorAvatarUrl: params?.authorAvatarUrl ?? user.avatarUrl,
              authorTitle: params?.authorTitle ?? user.academicTitle,
              content: commentText,
            });
            let cRes = await apiClient.fetch(
              `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/comments`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: commentPayload,
              }
            );
            if (cRes.status === 404 && post.title && post.content) {
              await ensureForumPostOnServer(post);
              cRes = await apiClient.fetch(
                `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/comments`,
                {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: commentPayload,
                }
              );
            }
            if (!cRes.ok) {
              return { ok: false, status: 'failed', error: `Gửi bình luận thất bại (${cRes.status}).` };
            }
            const cJson = await cRes.json().catch(() => null);
            if (cJson && typeof cJson === 'object') {
              createdComment = cJson.comment || null;
            }
          }
        }
        if (alreadyExecuted) {
          patchForumPostsCache((arr) =>
            arr.map((p: any) => {
              if (p?.id !== post.id) return p;
              const next = { ...p };
              if (typeof delta?.likes === 'number') next.likes = delta.likes;
              if (typeof delta?.hasLiked === 'boolean') next.hasLiked = delta.hasLiked;
              if (Array.isArray(delta?.likedByEmails)) next.likedByEmails = delta.likedByEmails;
              if (delta?.comment && delta.comment.id) {
                const prevCmts = Array.isArray(p.comments) ? p.comments : [];
                if (!prevCmts.some((c: any) => c?.id === delta.comment.id)) {
                  next.comments = [...prevCmts, delta.comment];
                }
              }
              return next;
            })
          );
        }
        dispatchWindowEvent('quanta:forum-sync', {
          interactedPostId: post.id,
          ...(params?.fromUi ? { fromUi: true } : {}),
          ...(delta && typeof delta === 'object' ? delta : {}),
        });
        if (!params?.visualSteps && !skipVisual) {
          await spotlightIfVisible('forum-main-feed', 'Tương tác bài Diễn đàn', 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'interacted',
          data: {
            action: 'like_comment',
            postId: post.id,
            ...likeData,
            ...(createdComment ? { comment: createdComment } : {}),
          },
        };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  if (action === 'edit_comment') {
    const commentId = String(delta?.commentId || params?.commentId || '').trim();
    const trimmed = cleanForumMarkup(delta?.content || params?.content || params?.text);
    if (!commentId || !trimmed) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu mã bình luận hoặc nội dung để chỉnh sửa.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/comments/${encodeURIComponent(commentId)}`,
            {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ content: trimmed }),
            }
          );
          if (!res.ok) {
            const errJson = await res.json().catch(() => null);
            return {
              ok: false,
              status: 'failed',
              error: errJson?.detail || `Cập nhật bình luận thất bại (${res.status}).`,
            };
          }
        }
        dispatchWindowEvent('quanta:forum-sync', {
          updatedCommentId: commentId,
          postId: post.id,
          content: trimmed,
        });
        return {
          ok: true,
          status: 'updated_comment',
          data: { action: 'edit_comment', postId: post.id, commentId, content: trimmed },
        };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  if (action === 'delete_comment') {
    const comments = Array.isArray(post.comments) ? post.comments : [];
    let commentId = String(delta?.deletedCommentId || delta?.commentId || params?.commentId || '').trim();
    if (!commentId && comments.length > 0) {
      const targetEmail = String(params?.userEmail || user.email || '').trim().toLowerCase();
      const mine = targetEmail
        ? comments.filter((c: any) => String(c.authorEmail || '').toLowerCase() === targetEmail)
        : comments;
      const picked = mine[mine.length - 1] || comments[comments.length - 1];
      commentId = String(picked?.id || '').trim();
    }
    if (!commentId) {
      return { ok: false, status: 'not_found', error: 'Không tìm thấy bình luận mục tiêu để xóa.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/comments/${encodeURIComponent(commentId)}`,
            { method: 'DELETE' }
          );
          if (!res.ok) {
            const errJson = await res.json().catch(() => null);
            return {
              ok: false,
              status: 'failed',
              error: errJson?.detail || `Xóa bình luận thất bại (${res.status}).`,
            };
          }
        }
        if (alreadyExecuted) {
          patchForumPostsCache((arr) =>
            arr.map((p: any) =>
              p?.id === post.id
                ? { ...p, comments: (Array.isArray(p.comments) ? p.comments : []).filter((c: any) => c?.id !== commentId) }
                : p
            )
          );
        }
        dispatchWindowEvent('quanta:forum-sync', { deletedCommentId: commentId, postId: post.id });
        if (!params?.visualSteps && !skipVisual) {
          await spotlightIfVisible('forum-main-feed', 'Xóa bình luận Diễn đàn', 800, { skipVisual });
        }
        return { ok: true, status: 'deleted_comment', data: { action: 'delete_comment', postId: post.id, commentId } };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  if (action === 'share') {
    let targetId = String(delta?.targetId || params?.recipientId || params?.targetId || '').trim();
    if (!alreadyExecuted) {
      const grp = await resolveQGroupTarget(
        params?.recipientId || params?.targetId,
        params?.recipientName || params?.targetName,
        params?.recipientEmail || params?.targetEmail
      );
      if (!grp) {
        return { ok: false, status: 'not_found', error: 'Không tìm thấy người nhận/nhóm Q-Group để chia sẻ bài viết.' };
      }
      targetId = grp.id || grp.code;
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!alreadyExecuted) {
          const msg = {
            id: `msg-share-${Date.now()}`,
            senderEmail: user.email,
            senderName: user.fullName,
            senderTitle: user.academicTitle,
            avatarColor: 'bg-slate-700',
            text: params?.note?.trim() || undefined,
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            sharedPost: {
              id: post.id,
              tag: (post.tags && post.tags[0]) || 'Chuyên môn',
              title: post.title,
              authorName: post.authorName || user.fullName,
              department: post.department || user.department,
              content: String(post.content || '').slice(0, 150) + '...',
              fullContent: post.content,
              timestamp: 'Vừa xong',
              note: params?.note?.trim() || undefined,
            },
          };
          const res = await apiClient.fetch(
            `${API_BASE}/documents/qgroups/${encodeURIComponent(targetId)}/messages`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(msg),
            }
          );
          if (!res.ok) {
            return { ok: false, status: 'failed', error: `Chia sẻ bài viết thất bại (${res.status}).` };
          }
        }
        dispatchWindowEvent('quanta:qgroup-sync', {
          action: 'share_post',
          targetId,
          postId: post.id,
          ...(delta?.newMessage ? { newMessage: delta.newMessage } : {}),
        });
        if (!params?.visualSteps && !skipVisual) {
          await spotlightIfVisible('forum-main-feed', 'Chia sẻ bài Diễn đàn', 800, { skipVisual });
        }
        return { ok: true, status: 'shared', data: { action: 'share', postId: post.id, targetId } };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  if (action === 'bookmark') {
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let isBookmarked = Boolean(delta?.isBookmarked ?? params?.isBookmarked ?? true);
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(
            `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/bookmark`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ userEmail: user.email }),
            }
          );
          if (!res.ok) {
            return { ok: false, status: 'failed', error: `Lưu bài viết thất bại (${res.status}).` };
          }
          const resJson = await res.json().catch(() => null);
          if (resJson && typeof resJson.isBookmarked === 'boolean') {
            isBookmarked = resJson.isBookmarked;
          }
        }
        patchForumPostsCache((arr) =>
          arr.map((p: any) => {
            if (p?.id !== post.id) return p;
            const prevBm = Array.isArray(p.bookmarkedByEmails) ? p.bookmarkedByEmails : [];
            const nextBm = user.email
              ? isBookmarked
                ? Array.from(new Set([...prevBm, user.email]))
                : prevBm.filter((e: string) => String(e).toLowerCase() !== user.email)
              : prevBm;
            return { ...p, bookmarkedByEmails: nextBm };
          })
        );
        dispatchWindowEvent('quanta:forum-sync', { interactedPostId: post.id, postId: post.id, isBookmarked });
        return { ok: true, status: 'bookmarked', data: { action: 'bookmark', postId: post.id, isBookmarked } };
      },
      { skipVisual, alreadyExecuted }
    );
  }

  return null;
}
