import React from 'react';
import { UserProfile } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import { ForumPost, sortPostsNewestFirst } from './forumTypesAndData';
import { notifyForumTabSync } from './useForumFeedSync';

interface UseForumPostActionsParams {
  posts: ForumPost[];
  setPosts: React.Dispatch<React.SetStateAction<ForumPost[]>>;
  savePosts: (updated: ForumPost[]) => void;
  currentUser?: UserProfile | null;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  setActiveMenuId: React.Dispatch<React.SetStateAction<string | null>>;
  deleteConfirmPostId: string | null;
  setDeleteConfirmPostId: React.Dispatch<React.SetStateAction<string | null>>;
  deleteConfirmComment: { postId: string; commentId: string } | null;
  setDeleteConfirmComment: React.Dispatch<React.SetStateAction<{ postId: string; commentId: string } | null>>;
  replyDrafts: Record<string, string>;
  setReplyDrafts: React.Dispatch<React.SetStateAction<Record<string, string>>>;
  editingComment: { postId: string; commentId: string; text: string } | null;
  setEditingComment: React.Dispatch<React.SetStateAction<{ postId: string; commentId: string; text: string } | null>>;
}

export function useForumPostActions({
  posts,
  setPosts,
  savePosts,
  currentUser,
  onShowToast,
  setActiveMenuId,
  deleteConfirmPostId,
  setDeleteConfirmPostId,
  deleteConfirmComment,
  setDeleteConfirmComment,
  replyDrafts,
  setReplyDrafts,
  editingComment,
  setEditingComment,
}: UseForumPostActionsParams) {
  // Sao chép liên kết trực tiếp tới bài viết trên diễn đàn
  const handleCopyPostLink = (post: ForumPost) => {
    const origin = window.location.origin;
    const pathname = window.location.pathname;
    const postLink = `${origin}${pathname}?post=${encodeURIComponent(post.id)}#${encodeURIComponent(post.id)}`;

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard
        .writeText(postLink)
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

  return {
    handleCopyPostLink,
    handlePostCreated,
    handleSaveEditPost,
    handleDeletePost,
    handleConfirmDeletePost,
    handleDownloadFile,
    handleToggleLike,
    handleAddComment,
    handleSaveEditComment,
    handleDeleteComment,
    handleConfirmDeleteComment,
  };
}
