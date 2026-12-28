import apiClient, { API_BASE } from '../apiClient';
import { ForumPost, serializeForServer } from '../../components/forum/forumTypesAndData';
import type { CommandResult } from '../quantaCommandRegistry';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import type { VisualStep } from '../quantaVisualPlayer';
import {
  dispatchWindowEvent,
  navigateToScreen,
  playCommandWithReplay,
  waitForScreenReady,
} from './helpers';
import {
  cleanForumMarkup,
  deriveConciseForumTitle,
  extractForumMediaFields,
  type ForumActionCtx,
  patchForumPostsCache,
} from './forumCommandsHelpers';

export async function handleForumCreate(ctx: ForumActionCtx): Promise<CommandResult> {
  const { user, params, alreadyExecuted, skipVisual, skipNavigate, silentSync, draftOnly, delta } = ctx;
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

export async function handleForumEdit(ctx: ForumActionCtx, post: any): Promise<CommandResult> {
  const { user, params, alreadyExecuted, skipVisual, skipNavigate, delta } = ctx;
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
