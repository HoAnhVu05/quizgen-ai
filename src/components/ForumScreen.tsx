import React, { useState, useEffect } from 'react';
import {
  Search,
  X,
  Plus,
  FileText,
  HelpCircle,
  BookOpen,
  Paperclip,
  MessageSquare,
} from 'lucide-react';
import { UserProfile, ScreenId } from '../types';
import { resolveApiUrl } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import { ImageLightboxModal } from './ImageLightboxModal';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import {
  ForumPost,
  removeVietnameseTones,
  splitCamelCase,
  VIETNAMESE_HONORIFICS,
  DEFAULT_POSTS,
  parseServerPost,
  sortPostsNewestFirst,
  getPostSortTimeMs,
} from './forum/forumTypesAndData';
import { ForumComposerModal, type ForumComposerDraft } from './forum/ForumComposerModal';
import { ForumEditPostModal } from './forum/ForumEditPostModal';
import { ForumShareModal } from './forum/ForumShareModal';
import { ForumPostCard } from './forum/ForumPostCard';

interface ForumScreenProps {
  currentUser?: UserProfile | null;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export type { ForumPost };
export { removeVietnameseTones };

export const ForumScreen: React.FC<ForumScreenProps> = ({
  currentUser,
  onShowToast,
}) => {
  const [posts, setPosts] = useState<ForumPost[]>(() => {
    try {
      const saved = localStorage.getItem('quizgen_academic_forum_posts_v3');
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

  useEffect(() => {
    if (!highlightedPostId) return;
    const t = window.setTimeout(() => {
      setHighlightedPostId(null);
    }, 4000);
    return () => window.clearTimeout(t);
  }, [highlightedPostId]);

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
            // Chỉ giữ lại bài vừa đăng optimistically trong 10 giây gần đây nếu server chưa phản hồi xong
            prevPosts.forEach((p) => {
              if (!map.has(p.id) && nowMs - getPostSortTimeMs(p) < 10000) {
                map.set(p.id, p);
              }
            });

            const merged = sortPostsNewestFirst(Array.from(map.values()));

            try {
              localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(merged));
            } catch {}

            return merged;
          });
        }
      }
    } catch (err) {
      console.warn('Lỗi đồng bộ bài viết diễn đàn từ server:', err);
    }
  };

  useEffect(() => {
    void fetchServerPosts();

    // Real-time SSE stream: nhận tức thời tim, bình luận và bài đăng mới từ các trình duyệt khác
    let es: EventSource | null = null;
    try {
      es = new EventSource(resolveApiUrl('/api/v1/documents/forum/stream'));
      es.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'post_deleted' && msg.postId) {
            setPosts((prev) => {
              const next = prev.filter((p) => p.id !== msg.postId);
              try {
                localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(next));
              } catch {}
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
              try {
                localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(sorted));
              } catch {}
              return sorted;
            });
          }
        } catch {}
      };
    } catch {}

    // BroadcastChannel đồng bộ tức thời giữa các tab trên cùng trình duyệt
    let bc: BroadcastChannel | null = null;
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        bc = new BroadcastChannel('quizgen_forum_sync');
        bc.onmessage = () => {
          void fetchServerPosts();
        };
      }
    } catch {}

    // Polling dự phòng mỗi 5 giây khi đang xem tab (trường hợp proxy ngắt SSE)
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
    const persistPostsCache = (nextPosts: ForumPost[]) => {
      try {
        localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(nextPosts));
      } catch {}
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
      setComposerDraft({
        title: typeof detail.title === 'string' ? detail.title : '',
        content: typeof detail.content === 'string' ? detail.content : '',
        category: cat,
        tags: Array.isArray(detail.tags) ? detail.tags.map(String) : undefined,
        nonce: Date.now(),
      });
      setIsComposerOpen(true);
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

  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<'all' | 'exam' | 'qa' | 'textbook'>('all');
  const [filterWithFileOnly, setFilterWithFileOnly] = useState(false);

  // Focus Deep-link & Lightbox State
  const [lightboxImage, setLightboxImage] = useState<{ url: string; title?: string } | null>(null);
  const [deleteConfirmPostId, setDeleteConfirmPostId] = useState<string | null>(null);
  const [deleteConfirmComment, setDeleteConfirmComment] = useState<{ postId: string; commentId: string } | null>(null);
  const handledFocusPostIdRef = React.useRef<string | null>(null);

  // Sao chép liên kết trực tiếp tới bài viết trên diễn đàn
  const handleCopyPostLink = (post: ForumPost) => {
    const origin = window.location.origin;
    const pathname = window.location.pathname;
    const postLink = `${origin}${pathname}?post=${encodeURIComponent(post.id)}#${encodeURIComponent(post.id)}`;

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(postLink)
        .then(() => {
          onShowToast('success', 'Đã sao chép liên kết bài viết', 'Bạn có thể gửi liên kết này cho đồng nghiệp để vào xem trực tiếp bài thảo luận.');
        })
        .catch(() => {
          onShowToast('info', 'Liên kết bài viết', postLink);
        });
    } else {
      onShowToast('info', 'Liên kết bài viết', postLink);
    }
  };

  // Tự động kiểm tra và cuộn tới bài viết được điều hướng từ Q-Group hoặc Deep-link URL (?post=... hoặc #post-...)
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search);
    const urlPostId = urlParams.get('post') || urlParams.get('postId') || urlParams.get('focus_post');
    const hashPostId = window.location.hash ? window.location.hash.replace(/^#/, '') : null;
    const focusPostId = sessionStorage.getItem('quizgen_focus_post_id') || urlPostId || hashPostId;

    if (!focusPostId) return;
    if (handledFocusPostIdRef.current === focusPostId) return;
    handledFocusPostIdRef.current = focusPostId;

    setSelectedCategory('all');
    setSearchQuery('');
    setFilterWithFileOnly(false);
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

  // Comments Visibility State (Mặc định ẩn, bấm vào mới sổ ra)
  const [expandedComments, setExpandedComments] = useState<Record<string, boolean>>({});
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [editingComment, setEditingComment] = useState<{ postId: string; commentId: string; text: string } | null>(null);

  // Modals & Menu State
  const [isComposerOpen, setIsComposerOpen] = useState(false);
  const [composerDraft, setComposerDraft] = useState<ForumComposerDraft | null>(null);
  const [editingPost, setEditingPost] = useState<ForumPost | null>(null);
  const [sharingPost, setSharingPost] = useState<ForumPost | null>(null);
  const [activeMenuId, setActiveMenuId] = useState<string | null>(null);

  const notifyForumTabSync = () => {
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        const ch = new BroadcastChannel('quizgen_forum_sync');
        ch.postMessage({ ts: Date.now() });
        ch.close();
      }
    } catch {}
  };

  const savePosts = (updated: ForumPost[]) => {
    const sorted = sortPostsNewestFirst(updated);
    setPosts(sorted);
    try {
      localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(sorted));
    } catch {}
  };

  // Create Post (API đã được xử lý đồng nhất qua forum.managePost trong ForumComposerModal)
  const handlePostCreated = (newPost: ForumPost) => {
    setPosts((prev) => {
      const exists = prev.some((p) => p.id === newPost.id);
      const next = sortPostsNewestFirst(
        exists ? prev.map((p) => (p.id === newPost.id ? newPost : p)) : [newPost, ...prev]
      );
      try {
        localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(next));
      } catch {}
      return next;
    });
    notifyForumTabSync();
  };

  // Save Edit Post
  const handleSaveEditPost = async (updatedPost: ForumPost) => {
    const previousPosts = posts;
    const updated = posts.map((p) => (p.id === updatedPost.id ? updatedPost : p));
    savePosts(updated);
    try {
      const res = await runCommand('forum.managePost', {
        action: 'edit',
        postId: updatedPost.id,
        post: updatedPost,
        mode: 'replace',
        title: updatedPost.title,
        content: updatedPost.content,
        category: updatedPost.category,
        tags: updatedPost.tags,
        imageUrl: updatedPost.imageUrl,
        attachmentFileName: updatedPost.attachmentFileName,
        attachmentFileSize: updatedPost.attachmentFileSize,
        attachmentUrl: updatedPost.attachmentUrl,
        linkUrl: updatedPost.linkUrl,
        linkLabel: updatedPost.linkLabel,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      if (!res.ok) {
        savePosts(previousPosts);
        onShowToast('error', 'Không thể chỉnh sửa', res.error || 'Bạn chỉ có thể sửa bài viết do chính mình đăng.');
        return;
      }
      notifyForumTabSync();
    } catch (err) {
      console.warn('Lỗi cập nhật bài lên server:', err);
    }
  };

  // Delete Post (mở Dialog xác nhận trong ứng dụng để Bàn tay ảo Synthetic Event có thể tương tác)
  const handleDeletePost = (postId: string) => {
    setActiveMenuId(null);
    setDeleteConfirmPostId(postId);
  };

  const handleConfirmDeletePost = async () => {
    if (!deleteConfirmPostId) return;
    const postId = deleteConfirmPostId;
    const previousPosts = posts;
    const targetPost = previousPosts.find((p) => p.id === postId);
    savePosts(posts.filter((p) => p.id !== postId));
    setDeleteConfirmPostId(null);
    try {
      const res = await runCommand('forum.managePost', {
        action: 'delete',
        postId,
        post: targetPost,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      if (!res.ok) {
        savePosts(previousPosts);
        onShowToast('error', 'Không có quyền xóa', res.error || 'Bạn chỉ có thể xóa bài viết do chính mình đăng.');
        return;
      }
      notifyForumTabSync();
      onShowToast('success', 'Đã xóa', 'Chủ đề đã được gỡ bỏ khỏi Diễn đàn.');
    } catch (err) {
      console.warn('Lỗi xóa bài trên server:', err);
      savePosts(previousPosts);
      onShowToast('error', 'Xóa bài viết thất bại', 'Không thể xóa bài viết lúc này. Vui lòng thử lại.');
    }
  };

  // Download File Safe
  const handleDownloadFile = async (fileName: string, fileUrl?: string) => {
    await downloadFileSafely(fileName, fileUrl, onShowToast);
  };

  // Like Toggle (đồng bộ tức thời lên Server qua forum.managePost)
  const handleToggleLike = async (postId: string) => {
    const prevSnapshot = posts;
    const targetPost = posts.find((p) => p.id === postId);
    const updated = posts.map((p) => {
      if (p.id === postId) {
        const next = !p.hasLiked;
        return {
          ...p,
          hasLiked: next,
          likes: next ? p.likes + 1 : Math.max(0, p.likes - 1),
        };
      }
      return p;
    });
    savePosts(updated);

    try {
      const res = await runCommand('forum.managePost', {
        action: 'like',
        postId,
        post: targetPost,
        toggleLike: true,
        doLike: true,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      if (!res.ok) {
        savePosts(prevSnapshot);
        return;
      }
      if (res.data) {
        notifyForumTabSync();
        setPosts((curr) => {
          const synced = curr.map((p) =>
            p.id === postId
              ? {
                  ...p,
                  likes: typeof res.data.likes === 'number' ? res.data.likes : p.likes,
                  hasLiked: typeof res.data.hasLiked === 'boolean' ? res.data.hasLiked : p.hasLiked,
                }
              : p
          );
          try {
            localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(synced));
          } catch {}
          return synced;
        });
      }
    } catch (err) {
      console.warn('Lỗi đồng bộ lượt thích:', err);
    }
  };

  // Add Comment (đồng bộ lên Server qua forum.managePost)
  const handleAddComment = async (postId: string) => {
    const draft = replyDrafts[postId]?.trim();
    if (!draft) return;

    const targetPost = posts.find((p) => p.id === postId);
    const tempId = `c-${Date.now()}`;
    const newC = {
      id: tempId,
      authorEmail: currentUser?.email,
      authorName: currentUser?.fullName || 'TS. Hồ Anh Vũ',
      authorAvatarUrl: currentUser?.avatarUrl || '',
      authorTitle: currentUser?.academicTitle || 'TS.',
      content: draft,
      createdAt: new Date().toISOString(),
    };

    const updated = posts.map((p) =>
      p.id === postId ? { ...p, comments: [...p.comments, newC] } : p
    );
    savePosts(updated);
    setReplyDrafts({ ...replyDrafts, [postId]: '' });
    onShowToast('success', 'Đã phản hồi', 'Bình luận của Thầy/Cô đã được gửi.');

    try {
      const res = await runCommand('forum.managePost', {
        action: 'comment',
        postId,
        post: targetPost,
        doLike: false,
        commentText: draft,
        authorEmail: (currentUser?.email || '').toLowerCase(),
        authorName: newC.authorName,
        authorAvatarUrl: newC.authorAvatarUrl,
        authorTitle: newC.authorTitle,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });

      if (res.ok && res.data?.comment) {
        notifyForumTabSync();
        setPosts((curr) => {
          const synced = curr.map((p) =>
            p.id === postId
              ? {
                  ...p,
                  comments: p.comments.map((c) =>
                    c.id === tempId ? { ...res.data.comment, authorAvatarUrl: newC.authorAvatarUrl } : c
                  ),
                }
              : p
          );
          try {
            localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(synced));
          } catch {}
          return synced;
        });
      }
    } catch (err) {
      console.warn('Lỗi đồng bộ bình luận lên server:', err);
    }
  };

  // Save Edit Comment (đồng bộ lên Server qua forum.managePost)
  const handleSaveEditComment = async () => {
    if (!editingComment || !editingComment.text.trim()) return;
    const { postId, commentId, text } = editingComment;
    const trimmed = text.trim();

    const updated = posts.map((p) => {
      if (p.id === postId) {
        const newComments = p.comments.map((c) =>
          c.id === commentId ? { ...c, content: trimmed } : c
        );
        return { ...p, comments: newComments };
      }
      return p;
    });

    const previousPosts = posts;
    const targetPost = previousPosts.find((p) => p.id === postId);
    savePosts(updated);
    setEditingComment(null);

    try {
      const res = await runCommand('forum.managePost', {
        action: 'edit_comment',
        postId,
        commentId,
        post: targetPost,
        content: trimmed,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      if (!res.ok) {
        savePosts(previousPosts);
        onShowToast('error', 'Không có quyền sửa', res.error || 'Bạn chỉ có thể sửa phản hồi của chính mình.');
        return;
      }
      notifyForumTabSync();
      onShowToast('success', 'Cập nhật thành công', 'Phản hồi đã được chỉnh sửa.');
    } catch (err) {
      console.warn('Lỗi cập nhật bình luận lên server:', err);
      onShowToast('error', 'Cập nhật thất bại', 'Không thể kết nối máy chủ để lưu chỉnh sửa bình luận.');
    }
  };

  // Delete Comment (mở React Confirm Modal đồng bộ, không dùng window.confirm)
  const handleDeleteComment = (postId: string, commentId: string) => {
    setDeleteConfirmComment({ postId, commentId });
  };

  const handleConfirmDeleteComment = async () => {
    if (!deleteConfirmComment) return;
    const { postId, commentId } = deleteConfirmComment;
    setDeleteConfirmComment(null);
    const previousPosts = posts;
    const targetPost = previousPosts.find((p) => p.id === postId);
    const updated = posts.map((p) => {
      if (p.id === postId) {
        return { ...p, comments: p.comments.filter((c) => c.id !== commentId) };
      }
      return p;
    });
    savePosts(updated);

    try {
      const res = await runCommand('forum.managePost', {
        action: 'delete_comment',
        postId,
        commentId,
        post: targetPost,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      if (!res.ok) {
        savePosts(previousPosts);
        onShowToast('error', 'Không có quyền xóa', res.error || 'Bạn chỉ có thể xóa phản hồi của chính mình.');
        return;
      }
      notifyForumTabSync();
      onShowToast('success', 'Đã xóa phản hồi', 'Phản hồi đã được gỡ bỏ.');
    } catch (err) {
      savePosts(previousPosts);
      console.warn('Lỗi xóa bình luận trên server:', err);
      onShowToast('error', 'Xóa thất bại', 'Không thể kết nối máy chủ để xóa phản hồi.');
    }
  };

  // Filter Logic (Danh mục + Từ khóa hoạt động đồng thời theo AND)
  const filteredPosts = posts.filter((p) => {
    if (selectedCategory !== 'all' && p.category !== selectedCategory) {
      return false;
    }

    if (filterWithFileOnly && !p.attachmentFileName && !p.imageUrl && !p.videoUrl && !p.linkUrl) {
      return false;
    }

    if (searchQuery.trim()) {
      const qNorm = removeVietnameseTones(searchQuery);
      const rawTokens = qNorm.split(' ').filter(Boolean);
      if (rawTokens.length === 0) return true;

      let searchTokens = rawTokens;
      const meaningfulTokens = rawTokens.filter((t) => !VIETNAMESE_HONORIFICS.has(t));
      if (meaningfulTokens.length > 0) {
        searchTokens = meaningfulTokens;
      }

      const authorNorm = removeVietnameseTones(`${p.authorTitle || ''} ${p.authorName || ''} ${p.authorRole || ''}`);
      const authorWords = authorNorm.split(' ').filter(Boolean);

      const titleNorm = removeVietnameseTones(p.title || '');
      const titleWords = titleNorm.split(' ').filter(Boolean);

      const tagsExpanded = (p.tags || []).map((t) => splitCamelCase(t)).join(' ');
      const tagsNorm = removeVietnameseTones(tagsExpanded);
      const tagsWords = tagsNorm.split(' ').filter(Boolean);

      const contentNorm = removeVietnameseTones(p.content || '');
      const contentWords = contentNorm.split(' ').filter(Boolean);

      const deptNorm = removeVietnameseTones(p.department || '');
      const deptWords = deptNorm.split(' ').filter(Boolean);

      const commentsNorm = removeVietnameseTones(
        (p.comments || []).map((c) => `${c.authorTitle || ''} ${c.authorName || ''} ${c.content || ''}`).join(' ')
      );
      const commentsWords = commentsNorm.split(' ').filter(Boolean);

      const fullTextNorm = `${authorNorm} ${titleNorm} ${contentNorm} ${deptNorm} ${tagsNorm} ${commentsNorm}`;

      if (
        fullTextNorm.includes(` ${qNorm} `) ||
        fullTextNorm.startsWith(`${qNorm} `) ||
        fullTextNorm.endsWith(` ${qNorm}`) ||
        fullTextNorm === qNorm
      ) {
        return true;
      }

      const allTokensMatch = searchTokens.every((tok) => {
        if (authorWords.includes(tok)) return true;
        if (titleWords.includes(tok) || tagsWords.includes(tok)) return true;
        if (commentsWords.includes(tok) || deptWords.includes(tok)) return true;
        if (contentWords.includes(tok)) return true;
        if ((p.tags || []).some((t) => removeVietnameseTones(t) === tok)) return true;
        if (tok.length >= 5 && fullTextNorm.includes(tok)) return true;
        return false;
      });

      if (!allTokensMatch) {
        return false;
      }
    }

    return true;
  });

  return (
    <div
      onClick={() => {
        if (activeMenuId) setActiveMenuId(null);
      }}
      className="flex-1 flex flex-col h-full overflow-hidden bg-[#f8fafc] text-slate-800"
    >
      {/* ─── 1. TOP EXECUTIVE HEADER ─────────── */}
      <header className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2 sm:py-2.5 shrink-0 shadow-2xs">
        <div className="flex items-center justify-between gap-2 sm:gap-3 max-w-5xl mx-auto w-full">
          <div className="shrink-0">
            <div className="hidden sm:flex items-center gap-2">
              <span className="text-[10px] font-bold tracking-wider uppercase text-slate-400">Không Gian Trao Đổi</span>
            </div>
            <h1 className="text-sm sm:text-base font-bold text-slate-900 tracking-tight leading-tight">
              Diễn Đàn Chuyên Môn
            </h1>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 flex-1 justify-end max-w-md">
            {/* Search Input */}
            <div className="relative flex-1 max-w-[200px] sm:max-w-xs">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                data-testid="forum-search-input"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm môn, tác giả, đề..."
                className="w-full pl-8 pr-7 py-1 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:bg-white focus:border-slate-800 text-slate-800 placeholder-slate-400 transition-all"
              />
              {searchQuery && (
                <button
                  data-testid="forum-search-clear-btn"
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2 top-1.5 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>

            {/* New Discussion Button */}
            <button
              type="button"
              data-action="create-post"
              data-testid="create-post-btn"
              onClick={() => setIsComposerOpen(true)}
              className="px-2.5 sm:px-3 py-1 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg shadow-2xs transition-all flex items-center gap-1.5 cursor-pointer active:scale-95 shrink-0"
              title="Tạo chủ đề thảo luận mới"
            >
              <Plus className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Tạo thảo luận</span>
            </button>
          </div>
        </div>

        {/* Categories Bar & Filter Chips */}
        <div className="flex items-center gap-1.5 overflow-x-auto pt-1.5 mt-1.5 border-t border-slate-100 max-w-5xl mx-auto w-full text-xs scrollbar-none whitespace-nowrap">
          <button
            data-testid="forum-category-all-btn"
            type="button"
            onClick={() => setSelectedCategory('all')}
            className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-semibold transition-all cursor-pointer shrink-0 ${
              selectedCategory === 'all'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
            title="Xem tất cả các bài viết"
          >
            Tất cả
          </button>

          <button
            data-testid="forum-category-exam-btn"
            type="button"
            onClick={() => setSelectedCategory('exam')}
            className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
              selectedCategory === 'exam'
                ? 'bg-slate-900 text-white font-semibold'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
            title="Đề thi & Ma trận Bloom"
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Đề thi &amp; Ma trận</span>
          </button>

          <button
            data-testid="forum-category-qa-btn"
            type="button"
            onClick={() => setSelectedCategory('qa')}
            className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
              selectedCategory === 'qa'
                ? 'bg-slate-900 text-white font-semibold'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
            title="Hỏi đáp Khảo thí & Nghiệp vụ"
          >
            <HelpCircle className="w-3.5 h-3.5" />
            <span>Hỏi đáp Khảo thí</span>
          </button>

          <button
            data-testid="forum-category-textbook-btn"
            type="button"
            onClick={() => setSelectedCategory('textbook')}
            className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
              selectedCategory === 'textbook'
                ? 'bg-slate-900 text-white font-semibold'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
            title="Giáo trình & Học liệu RAG"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>Giáo trình &amp; Học liệu</span>
          </button>

          <div className="h-3.5 w-[1px] bg-slate-200 mx-0.5 shrink-0"></div>

          <button
            type="button"
            data-testid="forum-filter-file-btn"
            onClick={() => setFilterWithFileOnly(!filterWithFileOnly)}
            className={`px-2.5 py-0.5 sm:py-1 rounded-md text-xs transition-all flex items-center gap-1 font-medium cursor-pointer shrink-0 border ${
              filterWithFileOnly
                ? 'bg-slate-900 border-slate-900 text-white font-semibold shadow-2xs'
                : 'bg-white border-slate-200 text-slate-600 hover:text-slate-900 hover:border-slate-300'
            }`}
            title="Bấm để lọc chỉ bài có đính kèm file"
          >
            <Paperclip className="w-3 h-3" />
            <span>{filterWithFileOnly ? 'Đang lọc: Có file' : 'Lọc bài có tệp'}</span>
            {filterWithFileOnly && (
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 inline-block animate-pulse"></span>
            )}
          </button>
        </div>
      </header>

      {/* ─── 2. MAIN DISCUSSION FEED ───────────────────────────────────────── */}
      <section
        data-testid="forum-main-feed"
        aria-label="Bảng tin Diễn đàn"
        className="flex-1 overflow-y-auto p-3 sm:p-6 space-y-3 sm:space-y-3.5 max-w-5xl mx-auto w-full"
      >
        {/* COMPOSER MODAL */}
        <ForumComposerModal
          isOpen={isComposerOpen}
          onClose={() => {
            setIsComposerOpen(false);
            setComposerDraft(null);
          }}
          currentUser={currentUser}
          onShowToast={onShowToast}
          onPostCreated={handlePostCreated}
          initialDraft={composerDraft}
        />

        {/* POSTS STREAM */}
        {filteredPosts.length === 0 ? (
          <div className="bg-white rounded-xl p-10 text-center border border-slate-200 text-slate-400 space-y-2 shadow-2xs">
            <MessageSquare className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-xs font-semibold text-slate-600">Không tìm thấy chủ đề nào phù hợp.</p>
            <p className="text-[11px]">Thử tìm với từ khóa khác hoặc bấm nút "+ Tạo thảo luận" ở trên.</p>
          </div>
        ) : (
          filteredPosts.map((post) => (
            <ForumPostCard
              key={post.id}
              post={post}
              currentUser={currentUser}
              isHighlighted={highlightedPostId === post.id}
              highlightedPostId={highlightedPostId}
              highlightBadgeText={highlightBadgeText}
              activeMenuId={activeMenuId}
              setActiveMenuId={setActiveMenuId}
              isCommentsExpanded={Boolean(expandedComments[post.id])}
              onToggleComments={() =>
                setExpandedComments((prev) => ({
                  ...prev,
                  [post.id]: !prev[post.id],
                }))
              }
              replyDraft={replyDrafts[post.id] || ''}
              onChangeReplyDraft={(text) => setReplyDrafts({ ...replyDrafts, [post.id]: text })}
              onAddComment={() => handleAddComment(post.id)}
              editingComment={editingComment}
              setEditingComment={setEditingComment}
              onSaveEditComment={handleSaveEditComment}
              onDeleteComment={(commentId) => handleDeleteComment(post.id, commentId)}
              onToggleLike={() => handleToggleLike(post.id)}
              onStartEdit={() => setEditingPost(post)}
              onDeletePost={() => handleDeletePost(post.id)}
              onOpenShareModal={() => setSharingPost(post)}
              onCopyPostLink={() => handleCopyPostLink(post)}
              onDownloadFile={handleDownloadFile}
              onOpenLightbox={(img) => setLightboxImage(img)}
            />
          ))
        )}
      </section>

      {/* ─── 3. MODAL CHỈNH SỬA CHỦ ĐỀ ─────────────────────────────────────── */}
      <ForumEditPostModal
        post={editingPost}
        onClose={() => setEditingPost(null)}
        currentUser={currentUser}
        onShowToast={onShowToast}
        onSaveEdit={handleSaveEditPost}
      />

      {/* ─── 4. MODAL CHIA SẺ VÀO QGROUP ───────────────────────────────────── */}
      <ForumShareModal
        post={sharingPost}
        onClose={() => setSharingPost(null)}
        currentUser={currentUser}
        onShowToast={onShowToast}
      />

      {/* Lightbox Modal Xem Ảnh Đầy Đủ Nội Bộ */}
      {lightboxImage && (
        <ImageLightboxModal
          isOpen={Boolean(lightboxImage)}
          imageUrl={lightboxImage.url}
          title={lightboxImage.title || 'Xem ảnh'}
          onClose={() => setLightboxImage(null)}
        />
      )}

      {/* ─── 5. MODAL XÁC NHẬN XÓA BÀI VIẾT / BÌNH LUẬN ──────────────────── */}
      {(deleteConfirmPostId || deleteConfirmComment) && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs animate-fade-in"
          role="dialog"
          aria-modal="true"
        >
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-100 space-y-4">
            <h3 className="text-base font-bold text-slate-800">
              {deleteConfirmComment ? 'Xác nhận xóa phản hồi' : 'Xác nhận xóa chủ đề'}
            </h3>
            <p className="text-sm text-slate-600">
              {deleteConfirmComment
                ? 'Thầy/Cô có chắc chắn muốn xóa phản hồi này không? Hành động này không thể hoàn tác.'
                : 'Thầy/Cô có chắc chắn muốn xóa chủ đề thảo luận này không? Hành động này không thể hoàn tác.'}
            </p>
            <div className="flex justify-end items-center gap-2 pt-2">
              <button
                data-testid="forum-confirm-cancel-btn"
                type="button"
                onClick={() => {
                  setDeleteConfirmPostId(null);
                  setDeleteConfirmComment(null);
                }}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                Hủy bỏ
              </button>
              <button
                type="button"
                data-testid="forum-confirm-delete-btn"
                onClick={() => {
                  if (deleteConfirmComment) void handleConfirmDeleteComment();
                  else void handleConfirmDeletePost();
                }}
                className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 transition-colors shadow-sm cursor-pointer"
              >
                {deleteConfirmComment ? 'Xóa phản hồi' : 'Xóa chủ đề'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
