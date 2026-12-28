import { useState, useEffect, useRef, useCallback } from 'react';
import { UserProfile } from '../../types';
import { resolveApiUrl } from '../../services/apiClient';
import {
  ForumPost,
  DEFAULT_POSTS,
  parseServerPost,
  sortPostsNewestFirst,
  getPostSortTimeMs,
} from './forumTypesAndData';
import type { ForumComposerDraft } from './ForumComposerModal';

const STORAGE_KEY = 'quizgen_academic_forum_posts_v3';

function persistPostsCache(nextPosts: ForumPost[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(nextPosts));
  } catch {}
}

export function notifyForumTabSync(): void {
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      const ch = new BroadcastChannel('quizgen_forum_sync');
      ch.postMessage({ ts: Date.now() });
      ch.close();
    }
  } catch {}
}

interface UseForumFeedSyncParams {
  currentUser?: UserProfile | null;
  onOpenComposerDraft: (draft: ForumComposerDraft) => void;
  onResetFiltersForDeepLink: () => void;
}

export function useForumFeedSync({
  currentUser,
  onOpenComposerDraft,
  onResetFiltersForDeepLink,
}: UseForumFeedSyncParams) {
  const [posts, setPosts] = useState<ForumPost[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return sortPostsNewestFirst(
            parsed.map((p: any) => ({
              ...p,
              category: p.category === 'general' ? 'qa' : p.category,
              tags: Array.isArray(p.tags) ? p.tags.filter((t: string) => t && t !== 'Chung') : [],
            }))
          );
        }
      }
    } catch {}
    return sortPostsNewestFirst(DEFAULT_POSTS);
  });

  const [highlightedPostId, setHighlightedPostId] = useState<string | null>(null);
  const [highlightBadgeText, setHighlightBadgeText] = useState<string>('Đang xem bài viết được chia sẻ');
  const handledFocusPostIdRef = useRef<string | null>(null);
  const onOpenDraftRef = useRef(onOpenComposerDraft);
  onOpenDraftRef.current = onOpenComposerDraft;
  const onResetFiltersRef = useRef(onResetFiltersForDeepLink);
  onResetFiltersRef.current = onResetFiltersForDeepLink;

  const savePosts = useCallback((updated: ForumPost[]) => {
    const sorted = sortPostsNewestFirst(updated);
    setPosts(sorted);
    persistPostsCache(sorted);
  }, []);

  useEffect(() => {
    if (!highlightedPostId) return;
    const t = window.setTimeout(() => {
      setHighlightedPostId(null);
    }, 4000);
    return () => window.clearTimeout(t);
  }, [highlightedPostId]);

  useEffect(() => {
    // Đồng bộ danh sách bài viết từ Backend Server (sắp xếp chuẩn mới nhất lên đầu, tôn trọng bản server)
    const fetchServerPosts = async () => {
      try {
        const res = await fetch(resolveApiUrl(`/api/v1/documents/forum/posts?_ts=${Date.now()}`), { cache: 'no-store' });
        if (res.ok) {
          const serverData = await res.json();
          if (Array.isArray(serverData)) {
            const parsedServerPosts = serverData.map((sp) => parseServerPost(sp, currentUser?.email));

            setPosts((prevPosts) => {
              const nowMs = Date.now();
              const map = new Map<string, ForumPost>();
              if (parsedServerPosts.length === 0) {
                DEFAULT_POSTS.forEach((p) => map.set(p.id, p));
              }
              parsedServerPosts.forEach((p) => map.set(p.id, p));
              prevPosts.forEach((p) => {
                if (!map.has(p.id) && nowMs - getPostSortTimeMs(p) < 10000) {
                  map.set(p.id, p);
                }
              });

              const merged = sortPostsNewestFirst(Array.from(map.values()));
              persistPostsCache(merged);
              return merged;
            });
          }
        }
      } catch (err) {
        console.warn('Lỗi đồng bộ bài viết diễn đàn từ server:', err);
      }
    };

    void fetchServerPosts();

    // Real-time SSE stream
    let es: EventSource | null = null;
    try {
      es = new EventSource(resolveApiUrl('/api/v1/documents/forum/stream'));
      es.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'post_deleted' && msg.postId) {
            setPosts((prev) => {
              const next = prev.filter((p) => p.id !== msg.postId);
              persistPostsCache(next);
              return next;
            });
          } else if ((msg.type === 'post_created' || msg.type === 'post_updated') && msg.post) {
            const parsed = parseServerPost(msg.post, currentUser?.email);
            setPosts((prev) => {
              const exists = prev.some((p) => p.id === parsed.id);
              const nextList = exists
                ? prev.map((p) => (p.id === parsed.id ? parsed : p))
                : [parsed, ...prev];
              const sorted = sortPostsNewestFirst(nextList);
              persistPostsCache(sorted);
              return sorted;
            });
          }
        } catch {}
      };
    } catch {}

    // BroadcastChannel đồng bộ tức thời giữa các tab
    let bc: BroadcastChannel | null = null;
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        bc = new BroadcastChannel('quizgen_forum_sync');
        bc.onmessage = () => {
          void fetchServerPosts();
        };
      }
    } catch {}

    // Polling dự phòng mỗi 5 giây khi đang xem tab
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void fetchServerPosts();
      }
    }, 5000);

    const handleWindowFocus = () => void fetchServerPosts();
    const parseDeltaPost = (raw: any): ForumPost => {
      const parsed = parseServerPost(raw, currentUser?.email);
      if (raw?.likedByEmails === undefined && typeof raw?.hasLiked === 'boolean') {
        parsed.hasLiked = raw.hasLiked;
      }
      if (raw?.bookmarkedByEmails === undefined && typeof raw?.isBookmarked === 'boolean') {
        parsed.isBookmarked = raw.isBookmarked;
      }
      return parsed;
    };

    const handleQuantaForumSync = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      let handledDelta = false;
      if (detail?.updatedCommentId && detail?.postId && typeof detail?.content === 'string') {
        handledDelta = true;
        const targetPostId = String(detail.postId);
        const updCommentId = String(detail.updatedCommentId);
        setPosts((prev) => {
          const next = prev.map((p) =>
            p.id === targetPostId
              ? {
                  ...p,
                  comments: (p.comments || []).map((c) =>
                    c.id === updCommentId ? { ...c, content: detail.content } : c
                  ),
                }
              : p
          );
          persistPostsCache(next);
          return next;
        });
      }
      if (detail?.deletedCommentId && detail?.postId) {
        handledDelta = true;
        const targetPostId = String(detail.postId);
        const delCommentId = String(detail.deletedCommentId);
        setPosts((prev) => {
          const next = prev.map((p) =>
            p.id === targetPostId
              ? { ...p, comments: (p.comments || []).filter((c) => c.id !== delCommentId) }
              : p
          );
          persistPostsCache(next);
          return next;
        });
        setHighlightBadgeText('Đã xóa bình luận');
        setHighlightedPostId(targetPostId);
      }
      if (detail?.deletedPostId) {
        handledDelta = true;
        const deletedId = String(detail.deletedPostId);
        setPosts((prev) => {
          const next = prev.filter((p) => p.id !== deletedId);
          persistPostsCache(next);
          return next;
        });
      }
      if (detail?.createdPost && detail.createdPost.id) {
        handledDelta = true;
        const parsed = parseDeltaPost(detail.createdPost);
        setPosts((prev) => {
          const exists = prev.some((p) => p.id === parsed.id);
          const next = sortPostsNewestFirst(
            exists ? prev.map((p) => (p.id === parsed.id ? parsed : p)) : [parsed, ...prev]
          );
          persistPostsCache(next);
          return next;
        });
        setHighlightBadgeText('Vừa đăng bài viết mới');
        setHighlightedPostId(parsed.id);
      }
      if (detail?.updatedPost && detail.updatedPost.id) {
        handledDelta = true;
        const parsed = parseDeltaPost(detail.updatedPost);
        setPosts((prev) => {
          const exists = prev.some((p) => p.id === parsed.id);
          const next = sortPostsNewestFirst(
            exists ? prev.map((p) => (p.id === parsed.id ? parsed : p)) : [parsed, ...prev]
          );
          persistPostsCache(next);
          return next;
        });
        setHighlightBadgeText('Bài viết vừa được cập nhật');
        setHighlightedPostId(parsed.id);
      }
      if (detail?.fromUi) {
        handledDelta = true;
      }
      const targetHighlightId =
        detail?.createdPostId || detail?.updatedPostId || (!detail?.fromUi ? detail?.interactedPostId : undefined);
      if (targetHighlightId) {
        if (detail?.createdPostId) setHighlightBadgeText('Vừa đăng bài viết mới');
        else if (detail?.updatedPostId) setHighlightBadgeText('Bài viết vừa được cập nhật');
        else setHighlightBadgeText('Vừa tương tác bài viết');
        setHighlightedPostId(String(targetHighlightId));
      }
      if (!handledDelta) {
        void fetchServerPosts();
      }
    };

    const handleQuantaForumDraft = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (!detail || typeof detail !== 'object') return;
      const cat = detail.category === 'qa' || detail.category === 'textbook' ? detail.category : 'exam';
      onOpenDraftRef.current({
        title: typeof detail.title === 'string' ? detail.title : '',
        content: typeof detail.content === 'string' ? detail.content : '',
        category: cat,
        tags: Array.isArray(detail.tags) ? detail.tags.map(String) : undefined,
        nonce: Date.now(),
      });
    };

    window.addEventListener('focus', handleWindowFocus);
    window.addEventListener('quanta:forum-sync', handleQuantaForumSync);
    window.addEventListener('quanta:forum-draft', handleQuantaForumDraft);

    return () => {
      if (es) es.close();
      if (bc) bc.close();
      window.clearInterval(intervalId);
      window.removeEventListener('focus', handleWindowFocus);
      window.removeEventListener('quanta:forum-sync', handleQuantaForumSync);
      window.removeEventListener('quanta:forum-draft', handleQuantaForumDraft);
    };
  }, [currentUser?.email]);

  // Tự động kiểm tra và cuộn tới bài viết được điều hướng từ Q-Group hoặc Deep-link URL
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search);
    const urlPostId = urlParams.get('post') || urlParams.get('postId') || urlParams.get('focus_post');
    const hashPostId = window.location.hash ? window.location.hash.replace(/^#/, '') : null;
    const focusPostId = sessionStorage.getItem('quizgen_focus_post_id') || urlPostId || hashPostId;

    if (!focusPostId) return;
    if (handledFocusPostIdRef.current === focusPostId) return;
    handledFocusPostIdRef.current = focusPostId;

    onResetFiltersRef.current();
    setHighlightBadgeText('Đang xem bài viết được chia sẻ');
    setHighlightedPostId(focusPostId);

    const clearDeepLinkParams = () => {
      try {
        sessionStorage.removeItem('quizgen_focus_post_id');
        if (urlPostId || hashPostId) {
          const cleanUrl = new URL(window.location.href);
          cleanUrl.searchParams.delete('post');
          cleanUrl.searchParams.delete('postId');
          cleanUrl.searchParams.delete('focus_post');
          cleanUrl.hash = '';
          window.history.replaceState({}, '', cleanUrl.pathname + cleanUrl.search);
        }
      } catch {
        // Ignore history API restrictions in embedded contexts
      }
    };

    const scrollToTarget = () => {
      const cleanId = focusPostId.replace(/^forum-post-/, '').replace(/^post-/, '');
      const el =
        document.getElementById(focusPostId) ||
        document.getElementById(`post-${focusPostId}`) ||
        document.getElementById(`forum-post-${focusPostId}`) ||
        document.getElementById(`post-${cleanId}`) ||
        document.getElementById(cleanId);

      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        clearDeepLinkParams();
        return true;
      }
      return false;
    };

    if (!scrollToTarget()) {
      const t1 = setTimeout(scrollToTarget, 300);
      const t2 = setTimeout(() => {
        scrollToTarget();
        clearDeepLinkParams();
      }, 800);
      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
      };
    }

    const tHighlight = setTimeout(() => {
      setHighlightedPostId(null);
    }, 6000);

    return () => clearTimeout(tHighlight);
  }, [posts]);

  return {
    posts,
    setPosts,
    savePosts,
    highlightedPostId,
    highlightBadgeText,
  };
}
