import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { broadcastSystemConfig, getCachedSystemConfig } from '../../../utils/systemConfig';

export type AdminForumFilter = 'all' | 'pinned' | 'hidden' | 'locked';

export interface ParsedForumPost {
  title: string;
  body: string;
  plainPreview: string;
  metaHeader: string;
}

export const stripInlineMarkdown = (text: string): string =>
  text
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/__([^_\n]+)__/g, '$1')
    .replace(/\*([^*\n]+)\*/g, '$1')
    .replace(/`([^`\n]+)`/g, '$1');

export const parseAdminForumPost = (post: any): ParsedForumPost => {
  const rawContent = String(post?.content || '');
  const metaMatch = rawContent.match(/^(<!--FORUM_META:(.*?)-->\s*\n?)/);
  let meta: Record<string, any> = {};
  let bodyRaw = rawContent;
  let metaHeader = '';

  if (metaMatch) {
    metaHeader = metaMatch[1];
    bodyRaw = rawContent.slice(metaMatch[1].length);
    try {
      meta = JSON.parse(metaMatch[2]) || {};
    } catch {
      meta = {};
    }
  }

  const body = bodyRaw.replace(/\\r\\n/g, '\n').replace(/\\n/g, '\n').trim();
  const title = String(meta.title || post?.title || '').trim();
  const plainPreview = stripInlineMarkdown(body).replace(/\s+/g, ' ').trim();

  return { title, body, plainPreview, metaHeader };
};

export const filterAdminForumPosts = (
  posts: any[],
  filter: AdminForumFilter,
  search: string
): any[] => {
  const q = search.trim().toLowerCase();
  return posts.filter((p) => {
    if (filter === 'pinned' && !p.isPinned) return false;
    if (filter === 'hidden' && !p.isHidden) return false;
    if (filter === 'locked' && !p.commentsLocked) return false;
    if (!q) return true;
    const parsed = parseAdminForumPost(p);
    return (
      parsed.title.toLowerCase().includes(q) ||
      parsed.body.toLowerCase().includes(q) ||
      String(p.authorName || '').toLowerCase().includes(q) ||
      String(p.authorEmail || '').toLowerCase().includes(q) ||
      String(p.tag || '').toLowerCase().includes(q)
    );
  });
};

export interface UseAdminForumOptions {
  actorEmail: string;
  actorName: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useAdminForum({ actorEmail, actorName, onShowToast }: UseAdminForumOptions) {
  const [posts, setPosts] = useState<any[]>([]);
  const [forumEnabled, setForumEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<AdminForumFilter>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [newTag, setNewTag] = useState('Thông báo Quản trị');
  const [newPinned, setNewPinned] = useState(true);

  const [isEditing, setIsEditing] = useState(false);
  const [editContent, setEditContent] = useState('');
  const [editTag, setEditTag] = useState('');
  const [commentText, setCommentText] = useState('');

  const selectedIdRef = useRef<string | null>(null);
  selectedIdRef.current = selectedId;

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/overview`);
      if (!res.ok) {
        onShowToast?.('error', 'Lỗi tải Diễn đàn', `Không thể tải dữ liệu (HTTP ${res.status}).`);
        return;
      }
      const data = await res.json();
      const list = Array.isArray(data.forumPosts) ? data.forumPosts : [];
      setPosts(list);
      if (data.systemFlags && typeof data.systemFlags.forum_enabled === 'boolean') {
        setForumEnabled(data.systemFlags.forum_enabled);
      }
      const currentSelected = selectedIdRef.current;
      if (list.length > 0 && (!currentSelected || !list.some((p: any) => p.id === currentSelected))) {
        setSelectedId(list[0].id);
      } else if (list.length === 0) {
        setSelectedId(null);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi kết nối máy chủ.';
      onShowToast?.('error', 'Lỗi tải Diễn đàn', msg);
    } finally {
      setLoading(false);
    }
  }, [onShowToast]);

  useEffect(() => {
    void loadData();
    const onReload = () => void loadData();
    window.addEventListener('admin:reload-charts', onReload);
    return () => window.removeEventListener('admin:reload-charts', onReload);
  }, [loadData]);

  const filteredPosts = useMemo(
    () => filterAdminForumPosts(posts, filter, search),
    [posts, filter, search]
  );

  const selectedPost = useMemo(
    () => posts.find((p) => p.id === selectedId) || null,
    [posts, selectedId]
  );

  const selectedParsed = useMemo(
    () => (selectedPost ? parseAdminForumPost(selectedPost) : null),
    [selectedPost]
  );

  const confirmDeletePost = useMemo(
    () => (confirmDeleteId ? posts.find((p) => p.id === confirmDeleteId) || null : null),
    [posts, confirmDeleteId]
  );

  useEffect(() => {
    if (selectedPost) {
      const parsed = parseAdminForumPost(selectedPost);
      setIsEditing(false);
      setEditContent(parsed.body);
      setEditTag(String(selectedPost.tag || ''));
    }
  }, [selectedPost?.id]);

  const runPostAction = async (postId: string, action: string) => {
    setBusyKey(`${postId}-${action}`);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/forum/posts/${encodeURIComponent(postId)}/action`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action, actor_email: actorEmail }),
        }
      );
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể thực hiện thao tác.');
      setConfirmDeleteId(null);
      onShowToast?.('success', 'Cập nhật Diễn đàn', json.message || 'Thành công.');
      await loadData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi server.';
      onShowToast?.('error', 'Lỗi thao tác Diễn đàn', msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleToggleForumFeature = async () => {
    setBusyKey('toggle-forum-feature');
    try {
      const cur = getCachedSystemConfig();
      const nextVal = !forumEnabled;
      const nextCfg = {
        ...cur,
        feature_flags: { ...(cur.feature_flags || {}), forum_enabled: nextVal },
      };
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ feature_flags: nextCfg.feature_flags, actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể cập nhật trạng thái Diễn đàn.');
      setForumEnabled(nextVal);
      broadcastSystemConfig(nextCfg);
      onShowToast?.(
        nextVal ? 'success' : 'warning',
        nextVal ? 'Đã mở Diễn đàn' : 'Đã tạm đóng Diễn đàn',
        nextVal ? 'Giảng viên có thể truy cập Diễn đàn bình thường.' : 'Phân hệ Diễn đàn đã chuyển sang chế độ bảo trì.'
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Vui lòng thử lại.';
      onShowToast?.('error', 'Lỗi cập nhật phân hệ', msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleCreatePost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContent.trim()) return;
    setBusyKey('create-post');
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          content: newContent.trim(),
          tag: newTag.trim() || 'Thông báo Quản trị',
          isPinned: newPinned,
          isAnnouncement: true,
          actor_email: actorEmail,
          actor_name: actorName,
        }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể đăng bài.');
      setShowCreateModal(false);
      setNewContent('');
      onShowToast?.('success', 'Đã đăng bài quản trị', 'Bài viết đã xuất hiện trên Diễn đàn.');
      await loadData();
      if (json.post?.id) setSelectedId(json.post.id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi server.';
      onShowToast?.('error', 'Lỗi đăng bài', msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveEdit = async () => {
    if (!selectedPost || !editContent.trim()) return;
    setBusyKey('edit-post');
    try {
      const parsed = parseAdminForumPost(selectedPost);
      const nextContent = parsed.metaHeader ? `${parsed.metaHeader}${editContent.trim()}` : editContent.trim();
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/forum/posts/${encodeURIComponent(selectedPost.id)}`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: nextContent, tag: editTag.trim(), actor_email: actorEmail }),
        }
      );
      if (!res.ok) throw new Error('Không thể cập nhật bài viết.');
      setIsEditing(false);
      onShowToast?.('success', 'Đã sửa bài viết', 'Nội dung bài viết đã được lưu.');
      await loadData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi server.';
      onShowToast?.('error', 'Lỗi cập nhật', msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleSendAdminComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPost || !commentText.trim()) return;
    setBusyKey('send-comment');
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/forum/posts/${encodeURIComponent(selectedPost.id)}/comments`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: commentText.trim(), actor_email: actorEmail, actor_name: actorName }),
        }
      );
      if (!res.ok) throw new Error('Không thể gửi bình luận.');
      setCommentText('');
      onShowToast?.('success', 'Đã đăng bình luận Admin', 'Bình luận đã hiển thị công khai.');
      await loadData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi server.';
      onShowToast?.('error', 'Lỗi bình luận', msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleDeleteComment = async (commentId: string) => {
    if (!selectedPost) return;
    setBusyKey(`del-c-${commentId}`);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/forum/posts/${encodeURIComponent(selectedPost.id)}/comments/${encodeURIComponent(commentId)}?actor_email=${encodeURIComponent(actorEmail)}`,
        { method: 'DELETE' }
      );
      if (!res.ok) throw new Error('Không thể xóa bình luận.');
      onShowToast?.('info', 'Đã xóa bình luận', 'Bình luận đã được gỡ khỏi bài viết.');
      await loadData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Lỗi server.';
      onShowToast?.('error', 'Lỗi xóa bình luận', msg);
    } finally {
      setBusyKey(null);
    }
  };

  return {
    posts,
    filteredPosts,
    selectedPost,
    selectedParsed,
    confirmDeletePost,
    forumEnabled,
    loading,
    search,
    setSearch,
    filter,
    setFilter,
    selectedId,
    setSelectedId,
    confirmDeleteId,
    setConfirmDeleteId,
    busyKey,
    showCreateModal,
    setShowCreateModal,
    newContent,
    setNewContent,
    newTag,
    setNewTag,
    newPinned,
    setNewPinned,
    isEditing,
    setIsEditing,
    editContent,
    setEditContent,
    editTag,
    setEditTag,
    commentText,
    setCommentText,
    loadData,
    runPostAction,
    handleToggleForumFeature,
    handleCreatePost,
    handleSaveEdit,
    handleSendAdminComment,
    handleDeleteComment,
  };
}
