import apiClient, { API_BASE } from '../apiClient';
import { ForumPost, serializeForServer } from '../../components/forum/forumTypesAndData';
import type { CommandHandler } from '../quantaCommandRegistry';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import type { VisualStep } from '../quantaVisualPlayer';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  resolveForumPostTarget,
  resolveQGroupTarget,
  spotlightIfVisible,
  waitForScreenReady,
} from './helpers';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;

function cleanForumMarkup(raw?: string): string {
  return String(raw || '')
    .replace(/!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$/g, '')
    .trim();
}

function deriveConciseForumTitle(rawTitle: string, rawContent: string): string {
  const cleanTitle = cleanForumMarkup(rawTitle);
  const cleanContent = cleanForumMarkup(rawContent);
  if (cleanTitle && cleanTitle.toLowerCase() !== cleanContent.toLowerCase()) {
    return cleanTitle;
  }
  const source = cleanTitle || cleanContent;
  if (!source) return 'Chia sẻ phương pháp học thuật & Khảo thí';
  const firstSentence = source.split(/[\n.!?]/)[0].trim();
  const base = firstSentence || source;
  if (base.length <= 72) return base;
  const sliced = base.slice(0, 72);
  const lastSpace = sliced.lastIndexOf(' ');
  return (lastSpace > 24 ? sliced.slice(0, lastSpace) : sliced).trim();
}

function extractForumMediaFields(params: any): Partial<ForumPost> {
  const att = params?.attachments;
  const firstAtt = Array.isArray(att) ? att[0] : att && typeof att === 'object' ? att : null;
  const rawImageUrl = params?.imageUrl ?? firstAtt?.imageUrl;
  const attachmentFileName =
    params?.attachmentFileName ?? firstAtt?.attachmentFileName ?? firstAtt?.fileName ?? firstAtt?.name;
  const attachmentFileSize =
    params?.attachmentFileSize ?? firstAtt?.attachmentFileSize ?? firstAtt?.fileSize ?? firstAtt?.size;
  const attachmentUrl =
    params?.attachmentUrl ?? firstAtt?.attachmentUrl ?? firstAtt?.fileUrl ?? firstAtt?.url;
  const linkUrl = params?.linkUrl ?? firstAtt?.linkUrl;
  const linkLabel = params?.linkLabel ?? firstAtt?.linkLabel;

  const out: Partial<ForumPost> = {};
  if (rawImageUrl && !String(rawImageUrl).includes('$IMAGE_')) {
    out.imageUrl = String(rawImageUrl).trim();
  }
  if (attachmentFileName) out.attachmentFileName = String(attachmentFileName).trim();
  if (attachmentFileSize) out.attachmentFileSize = String(attachmentFileSize).trim();
  if (attachmentUrl) out.attachmentUrl = String(attachmentUrl).trim();
  const docId = params?.documentId ?? firstAtt?.documentId;
  const lineageId = params?.lineageId ?? firstAtt?.lineageId;
  const verNum = params?.versionNumber ?? firstAtt?.versionNumber;
  if (docId) out.documentId = String(docId).trim();
  if (lineageId) out.lineageId = String(lineageId).trim();
  if (verNum !== undefined && verNum !== null && Number.isFinite(Number(verNum))) out.versionNumber = Number(verNum);
  if (linkUrl) out.linkUrl = String(linkUrl).trim();
  if (linkLabel) out.linkLabel = String(linkLabel).trim();
  return out;
}

async function ensureForumPostOnServer(post: any): Promise<void> {
  if (!post || !post.id || (!post.title && !post.content)) return;
  try {
    await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(serializeForServer(post as ForumPost)),
    });
  } catch {}
}

function patchForumPostsCache(updater: (posts: any[]) => any[]): void {
  if (typeof localStorage === 'undefined') return;
  try {
    const raw = localStorage.getItem('quizgen_academic_forum_posts_v3');
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return;
    localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(updater(parsed)));
  } catch {}
}

/**
 * Đăng ký lệnh Diễn đàn Học thuật (`forum.managePost`).
 */
export function registerForumCommands(register: RegisterFn): void {
  register('forum.managePost', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const rawAction = String(params?.action || params?.operation || 'create').trim().toLowerCase();
    const action =
      rawAction === 'like' || rawAction === 'comment' ? 'like_comment' : rawAction;
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const draftOnly = !alreadyExecuted && (Boolean(params?.draftOnly) || params?.autoSubmit === false);
    const delta = params?.deltaPayload;

    if (action === 'create') {
      const content = cleanForumMarkup(delta?.content || params?.content || params?.text || params?.title) || 'Chia sẻ phương pháp học thuật & Khảo thí';
      const explicitTitle = cleanForumMarkup(delta?.title || params?.title || '');
      const title =
        (skipVisual || params?.preserveTitle) && explicitTitle
          ? explicitTitle
          : deriveConciseForumTitle(explicitTitle, content);
      const rawCat = String(delta?.category || params?.category || 'qa').trim().toLowerCase();
      const safeCat: 'exam' | 'qa' | 'textbook' =
        rawCat === 'exam' || rawCat === 'textbook' ? rawCat : 'qa';
      const postTags = Array.isArray(params?.tags)
        ? params.tags.map((t: any) => String(t).trim()).filter(Boolean)
        : params?.tag
          ? [String(params.tag).trim()]
          : ['Thảo luận'];
      const mediaFields = extractForumMediaFields(params);
      const newPost: ForumPost = {
        id: String(delta?.id || delta?.postId || params?.id || `post-${Date.now()}`),
        authorEmail: params?.authorEmail ?? user.email,
        authorName: params?.authorName ?? user.fullName,
        authorTitle: params?.authorTitle ?? user.academicTitle,
        authorRole: params?.authorRole ?? 'Giảng viên',
        authorAvatarUrl: params?.authorAvatarUrl ?? user.avatarUrl,
        department: params?.department ?? user.department,
        category: safeCat,
        tags: postTags,
        title,
        content,
        createdAt: delta?.createdAt || params?.createdAt || new Date().toISOString(),
        likes: 0,
        hasLiked: false,
        comments: [],
        ...mediaFields,
      };
      const steps: VisualStep[] =
        params?.visualSteps ||
        (alreadyExecuted
          ? [
              ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'forum' as const, label: 'Mở Diễn đàn Học thuật' }]),
              { kind: 'sync_spotlight', testId: 'forum-main-feed', label: 'Đã đăng bài viết Diễn đàn' },
            ]
          : draftOnly
          ? [
              ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'forum' as const, label: 'Mở Diễn đàn Học thuật' }]),
              {
                kind: 'open_modal',
                triggerTestId: 'create-post-btn',
                modalTestId: 'forum-composer-title-input',
                label: 'Mở khung soạn bài viết',
              },
              { kind: 'sync_spotlight', testId: 'forum-composer-title-input', label: 'Đã điền sẵn nháp bài Diễn đàn' },
            ]
          : [
              ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'forum' as const, label: 'Mở Diễn đàn Học thuật' }]),
              {
                kind: 'open_modal',
                triggerTestId: 'create-post-btn',
                modalTestId: 'forum-composer-title-input',
                label: 'Mở khung soạn bài viết',
              },
              { kind: 'type', testId: 'forum-composer-title-input', text: title, mode: 'replace', label: 'Nhập tiêu đề bài viết' },
              { kind: 'type', testId: 'forum-composer-content-input', text: content, mode: 'replace', label: 'Nhập nội dung bài viết' },
              { kind: 'fake_click', testId: 'forum-post-submit', closeTestId: 'forum-composer-close-btn', label: 'Đăng bài lên Diễn đàn' },
              { kind: 'sync_spotlight', testId: 'forum-main-feed', label: 'Đã đăng bài viết Diễn đàn' },
            ]);

      return await playCommandWithReplay(
        steps,
        async () => {
          if (draftOnly) {
            if (!skipNavigate && (skipVisual || !QuantaDOMOperator.isVisualMode())) {
              navigateToScreen('forum');
              await waitForScreenReady('forum');
            }
            dispatchWindowEvent('quanta:forum-draft', {
              title,
              content,
              category: safeCat,
              tags: newPost.tags,
            });
            return {
              ok: true,
              status: 'draft_ready',
              data: { action: 'create', draftOnly: true, title, content, category: safeCat, tags: newPost.tags },
            };
          }
          let createdPost: Record<string, any> =
            delta && typeof delta === 'object' ? { ...newPost, ...delta, title, tags: newPost.tags } : { ...newPost };
          if (!alreadyExecuted) {
            const serverPayload = serializeForServer(newPost);
            const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(serverPayload),
            });
            if (!res.ok) {
              const errJson = await res.json().catch(() => null);
              return {
                ok: false,
                status: 'failed',
                error: errJson?.detail || `Không đăng được bài viết Diễn đàn (${res.status}).`,
              };
            }
            const resJson = await res.json().catch(() => null);
            if (resJson && typeof resJson === 'object') {
              createdPost = {
                ...createdPost,
                ...(resJson.post || resJson),
                ...mediaFields,
                title,
                content,
                tags: newPost.tags,
                category: safeCat,
                likes: typeof (resJson.post || resJson).likes === 'number' ? (resJson.post || resJson).likes : 0,
                hasLiked: Boolean((resJson.post || resJson).hasLiked),
                comments: Array.isArray((resJson.post || resJson).comments) ? (resJson.post || resJson).comments : [],
              };
            }
          }
          if (alreadyExecuted) {
            patchForumPostsCache((arr) => {
              const filtered = arr.filter((p: any) => p?.id !== createdPost.id);
              return [createdPost, ...filtered];
            });
          }
          if (!silentSync) {
            if (alreadyExecuted && !skipNavigate && typeof document !== 'undefined' && !document.querySelector('[data-testid="forum-main-feed"]')) {
              try {
                navigateToScreen('forum');
                await waitForScreenReady('forum', 1500);
              } catch {}
            }
            dispatchWindowEvent('quanta:forum-sync', { createdPostId: createdPost.id, createdPost });
          }
          return { ok: true, status: 'created', data: { action: 'create', postId: createdPost.id, title, createdPost } };
        },
        { skipVisual, alreadyExecuted, draftOnly, visualMode: draftOnly ? 'draft' : alreadyExecuted ? 'ghost' : undefined }
      );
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
      const mode = params?.mode === 'replace' ? 'replace' : 'append';
      const incoming = cleanForumMarkup(delta?.content || params?.content || params?.text);
      const nextContent =
        mode === 'append' && !alreadyExecuted && (post.content || '').trim() && incoming
          ? `${post.content.trimEnd()}\n\n${incoming}`
          : incoming || post.content;
      const nextTitle = cleanForumMarkup(delta?.title || params?.title) || post.title;
      const mediaFields = extractForumMediaFields(params);
      const payload = {
        ...post,
        ...(params?.category ? { category: params.category } : {}),
        ...(Array.isArray(params?.tags) ? { tags: params.tags } : {}),
        ...mediaFields,
        title: nextTitle,
        content: nextContent,
      };

      const postSelector = `[data-post-id="${post.id}"]`;
      const steps: VisualStep[] =
        params?.visualSteps ||
        (alreadyExecuted
          ? [
              ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'forum' as const, label: 'Mở Diễn đàn Học thuật' }]),
              { kind: 'sync_spotlight', testId: 'forum-main-feed', label: 'Đã cập nhật bài Diễn đàn' },
            ]
          : [
              ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'forum' as const, label: 'Mở Diễn đàn Học thuật' }]),
              {
                kind: 'open_modal',
                triggerTestId: 'post-options-btn',
                triggerSelector: `${postSelector} [data-testid="post-options-btn"]`,
                modalTestId: 'forum-post-edit-btn',
                label: 'Mở tùy chọn bài viết',
              },
              {
                kind: 'open_modal',
                triggerTestId: 'forum-post-edit-btn',
                triggerSelector: `${postSelector} [data-testid="forum-post-edit-btn"]`,
                modalTestId: 'forum-edit-title-input',
                label: 'Mở hộp thoại chỉnh sửa bài viết',
              },
              { kind: 'type', testId: 'forum-edit-title-input', text: String(nextTitle || ''), mode: 'replace', label: 'Sửa tiêu đề bài viết' },
              { kind: 'type', testId: 'forum-edit-content-input', text: String(nextContent || ''), mode: 'replace', label: 'Sửa nội dung bài viết' },
              { kind: 'fake_click', testId: 'forum-edit-save-btn', closeTestId: 'forum-edit-close-btn', label: 'Lưu chỉnh sửa bài viết' },
              { kind: 'sync_spotlight', testId: 'forum-main-feed', label: 'Đã cập nhật bài Diễn đàn' },
            ]);

      return await playCommandWithReplay(
        steps,
        async () => {
          let updatedPost = payload;
          if (!alreadyExecuted) {
            const serverPayload = serializeForServer({
              authorRole: 'Giảng viên',
              department: user.department,
              category: 'qa',
              tags: ['Thảo luận'],
              createdAt: new Date().toISOString(),
              likes: 0,
              comments: [],
              ...payload,
            } as ForumPost);
            const res = await apiClient.fetch(
              `${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}`,
              {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(serverPayload),
              }
            );
            if (!res.ok) {
              const errJson = await res.json().catch(() => null);
              return {
                ok: false,
                status: 'failed',
                error: errJson?.detail || `Cập nhật bài viết thất bại (${res.status}).`,
              };
            }
            const resJson = await res.json().catch(() => null);
            if (resJson && typeof resJson === 'object') {
              updatedPost = { ...updatedPost, ...(resJson.post || resJson), title: nextTitle, content: nextContent };
            }
          }
          if (alreadyExecuted) {
            patchForumPostsCache((arr) =>
              arr.map((p: any) => (p?.id === post.id ? { ...p, ...updatedPost } : p))
            );
          }
          dispatchWindowEvent('quanta:forum-sync', { updatedPostId: post.id, updatedPost });
          return { ok: true, status: 'updated', data: { action: 'edit', postId: post.id, updatedPost } };
        },
        { skipVisual, alreadyExecuted }
      );
    }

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

    return {
      ok: false,
      status: 'invalid_params',
      error: `Hành động forum.managePost không hợp lệ: "${rawAction}".`,
    };
  });
}
