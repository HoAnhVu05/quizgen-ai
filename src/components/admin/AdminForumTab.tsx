import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  Edit3,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  MessageSquare,
  Pin,
  Plus,
  Power,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  ThumbsUp,
  Trash2,
  Unlock,
  X,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { broadcastSystemConfig, getCachedSystemConfig } from '../../utils/systemConfig';

export interface AdminForumTabProps {
  actorEmail?: string;
  actorName?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

interface ParsedForumPost {
  title: string;
  body: string;
  plainPreview: string;
  metaHeader: string;
}

const stripInlineMarkdown = (text: string): string =>
  text
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/__([^_\n]+)__/g, '$1')
    .replace(/\*([^*\n]+)\*/g, '$1')
    .replace(/`([^`\n]+)`/g, '$1');

const parseAdminForumPost = (post: any): ParsedForumPost => {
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

const renderInlineMarkdown = (text: string): React.ReactNode => {
  const parts = text.split(/(\*\*[^*\n]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-bold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={idx} className="italic">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={idx} className="px-1 py-0.5 rounded bg-slate-200/70 text-slate-800 font-mono text-[11px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
};

export const AdminForumTab: React.FC<AdminForumTabProps> = ({
  actorEmail = 'quizgen.ai.team@gmail.com',
  actorName = 'Ban Quản Trị QuizGen AI',
  onShowToast,
}) => {
  const [posts, setPosts] = useState<any[]>([]);
  const [forumEnabled, setForumEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'pinned' | 'hidden' | 'locked'>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  // Create modal state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [newTag, setNewTag] = useState('Thông báo Quản trị');
  const [newPinned, setNewPinned] = useState(true);

  // Edit state
  const [isEditing, setIsEditing] = useState(false);
  const [editContent, setEditContent] = useState('');
  const [editTag, setEditTag] = useState('');

  // Admin comment composer
  const [commentText, setCommentText] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/overview`);
      if (res.ok) {
        const data = await res.json();
        const list = Array.isArray(data.forumPosts) ? data.forumPosts : [];
        setPosts(list);
        if (data.systemFlags && typeof data.systemFlags.forum_enabled === 'boolean') {
          setForumEnabled(data.systemFlags.forum_enabled);
        }
        if (list.length > 0 && (!selectedId || !list.some((p: any) => p.id === selectedId))) {
          setSelectedId(list[0].id);
        }
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    const onReload = () => void loadData();
    window.addEventListener('admin:reload-charts', onReload);
    return () => window.removeEventListener('admin:reload-charts', onReload);
  }, []);

  const filteredPosts = useMemo(() => {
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
  }, [posts, search, filter]);

  const selectedPost = useMemo(
    () => posts.find((p) => p.id === selectedId) || null,
    [posts, selectedId]
  );

  const selectedParsed = useMemo(
    () => (selectedPost ? parseAdminForumPost(selectedPost) : null),
    [selectedPost]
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
      const res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts/${encodeURIComponent(postId)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, actor_email: actorEmail }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể thực hiện thao tác.');
      setConfirmDeleteId(null);
      onShowToast?.('success', 'Cập nhật Diễn đàn', json.message || 'Thành công.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi thao tác Diễn đàn', err?.message || 'Lỗi server.');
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
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật phân hệ', err?.message || 'Vui lòng thử lại.');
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
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi đăng bài', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveEdit = async () => {
    if (!selectedPost || !editContent.trim()) return;
    setBusyKey('edit-post');
    try {
      const parsed = parseAdminForumPost(selectedPost);
      const nextContent = parsed.metaHeader
        ? `${parsed.metaHeader}${editContent.trim()}`
        : editContent.trim();
      const res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts/${encodeURIComponent(selectedPost.id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: nextContent, tag: editTag.trim(), actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể cập nhật bài viết.');
      setIsEditing(false);
      onShowToast?.('success', 'Đã sửa bài viết', 'Nội dung bài viết đã được lưu.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật', err?.message || 'Lỗi server.');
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
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi bình luận', err?.message || 'Lỗi server.');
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
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi xóa bình luận', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Top Command Toolbar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 shadow-2xs">
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-[#008689]" />
            <span>Quản Lý Diễn Đàn Học Thuật (Toàn Quyền Admin)</span>
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Đăng thông báo, chỉnh sửa, ghim bài, ẩn/hiện, khóa bình luận, gỡ bình luận vi phạm hoặc đóng/mở toàn bộ Diễn đàn.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="admin-forum-feature-toggle-btn"
            disabled={busyKey === 'toggle-forum-feature'}
            onClick={handleToggleForumFeature}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border transition-colors cursor-pointer ${
              forumEnabled
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
            }`}
          >
            <Power className="w-3.5 h-3.5" />
            <span>{forumEnabled ? 'Diễn đàn: Đang Mở' : 'Diễn đàn: Đang Đóng'}</span>
          </button>

          <button
            type="button"
            data-testid="admin-forum-refresh-btn"
            onClick={loadData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Làm mới</span>
          </button>

          <button
            type="button"
            data-testid="admin-forum-new-post-btn"
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#006e70] text-white text-xs font-bold shadow-xs cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Đăng bài / Thông báo</span>
          </button>
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[600px]">
        {/* Left List */}
        <div className="lg:col-span-5 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/40">
          <div className="p-3 bg-white border-b border-slate-100 space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
              <input
                type="text"
                data-testid="admin-forum-search-input"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm nội dung, tác giả, email, tag..."
                className="w-full pl-9 pr-8 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
              />
              {search && (
                <button
                  data-testid="admin-forum-search-clear-btn"
                  type="button"
                  onClick={() => setSearch('')}
                  title="Xóa nhanh từ khóa tìm kiếm"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
            <div className="flex gap-1 bg-slate-100 p-0.5 rounded-xl text-[11px]">
              {[
                { id: 'all' as const, label: `Tất cả (${posts.length})` },
                { id: 'pinned' as const, label: 'Đã ghim' },
                { id: 'hidden' as const, label: 'Đã ẩn' },
                { id: 'locked' as const, label: 'Khóa BL' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  data-testid={`admin-forum-filter-${tab.id}-btn`}
                  onClick={() => setFilter(tab.id)}
                  className={`flex-1 py-1 rounded-lg font-bold transition-all cursor-pointer ${
                    filter === tab.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100 max-h-[560px]">
            {loading && posts.length === 0 ? (
              <div className="py-16 flex items-center justify-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
                <span>Đang tải Diễn đàn...</span>
              </div>
            ) : filteredPosts.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-400">Không có bài viết nào khớp điều kiện.</p>
            ) : (
              filteredPosts.map((p) => {
                const isSel = selectedId === p.id;
                return (
                  <div
                    key={p.id}
                    data-post-id={p.id}
                    onClick={() => setSelectedId(p.id)}
                    className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${
                      isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'
                    }`}
                  >
                    {(() => {
                      const parsed = parseAdminForumPost(p);
                      return (
                        <>
                          <div className="flex items-center justify-between gap-2 mb-1">
                            <span className="text-xs font-bold text-slate-900 truncate">{p.authorName || p.authorEmail}</span>
                            <span className="text-[10px] text-slate-400 shrink-0">{p.tag || 'Học thuật'}</span>
                          </div>
                          {parsed.title && (
                            <p className="text-xs font-bold text-slate-900 line-clamp-1 mb-0.5">{parsed.title}</p>
                          )}
                          <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed">{parsed.plainPreview || parsed.title}</p>
                        </>
                      );
                    })()}
                    <div className="flex flex-wrap items-center justify-between gap-2 mt-2">
                      <div className="flex items-center gap-1 flex-wrap">
                        {p.isAnnouncement && (
                          <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[10px] font-bold">Ban Quản Trị</span>
                        )}
                        {p.isPinned && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-bold">Ghim</span>
                        )}
                        {p.isHidden && (
                          <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px] font-bold">Đã ẩn</span>
                        )}
                        {p.commentsLocked && (
                          <span className="px-1.5 py-0.5 rounded bg-slate-200 text-slate-700 text-[10px] font-bold">Khóa BL</span>
                        )}
                      </div>
                      <span className="text-[10px] text-slate-500 flex items-center gap-2">
                        <span className="inline-flex items-center gap-0.5"><ThumbsUp className="w-2.5 h-2.5" /> {p.likes || 0}</span>
                        <span className="inline-flex items-center gap-0.5"><MessageSquare className="w-2.5 h-2.5" /> {(p.comments || []).length}</span>
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right Detail & Full Controls */}
        <div className="lg:col-span-7 flex flex-col bg-white">
          {!selectedPost ? (
            <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
              <MessageSquare className="w-8 h-8 mb-2 text-slate-300" />
              <p>Chọn một bài viết bên trái để kiểm duyệt, chỉnh sửa hoặc bình luận.</p>
            </div>
          ) : (
            <>
              <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-[#008689]" />
                    <span className="text-xs font-extrabold text-slate-900 truncate">{selectedPost.authorName}</span>
                    <span className="text-[11px] text-slate-400 truncate">({selectedPost.authorEmail})</span>
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Tag: <strong>{selectedPost.tag}</strong> • {selectedPost.department || 'Khoa'}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="admin-forum-pin-btn"
                    onClick={() => runPostAction(selectedPost.id, selectedPost.isPinned ? 'unpin' : 'pin')}
                    className="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Pin className="w-3 h-3" />
                    <span>{selectedPost.isPinned ? 'Bỏ ghim' : 'Ghim'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid="admin-forum-hide-btn"
                    onClick={() => runPostAction(selectedPost.id, selectedPost.isHidden ? 'unhide' : 'hide')}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    {selectedPost.isHidden ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                    <span>{selectedPost.isHidden ? 'Hiện bài' : 'Ẩn bài'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid="admin-forum-lock-comments-btn"
                    onClick={() => runPostAction(selectedPost.id, selectedPost.commentsLocked ? 'unlock_comments' : 'lock_comments')}
                    className="px-2.5 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    {selectedPost.commentsLocked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                    <span>{selectedPost.commentsLocked ? 'Mở BL' : 'Khóa BL'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid="admin-forum-edit-btn"
                    onClick={() => setIsEditing((prev) => !prev)}
                    className="px-2.5 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Edit3 className="w-3 h-3" />
                    <span>Sửa</span>
                  </button>
                  {confirmDeleteId === selectedPost.id ? (
                    <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-2 py-1">
                      <button
                        type="button"
                        data-testid="admin-forum-confirm-del-btn"
                        onClick={() => runPostAction(selectedPost.id, 'delete')}
                        className="text-[11px] font-extrabold text-rose-700 hover:underline cursor-pointer"
                      >
                        Xác nhận xóa
                      </button>
                      <button
                        type="button"
                        data-testid="admin-forum-cancel-del-btn"
                        onClick={() => setConfirmDeleteId(null)}
                        className="text-[11px] text-slate-500 ml-1 cursor-pointer"
                      >
                        Hủy
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      data-testid="admin-forum-delete-btn"
                      onClick={() => setConfirmDeleteId(selectedPost.id)}
                      className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
                      title="Xóa bài viết vĩnh viễn"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[450px]">
                {isEditing ? (
                  <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                    <input
                      type="text"
                      data-testid="admin-forum-edit-tag-input"
                      value={editTag}
                      onChange={(e) => setEditTag(e.target.value)}
                      className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
                      placeholder="Tag chủ đề..."
                    />
                    <textarea
                      data-testid="admin-forum-edit-content-input"
                      rows={4}
                      value={editContent}
                      onChange={(e) => setEditContent(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-xs leading-relaxed"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        data-testid="admin-forum-edit-cancel-btn"
                        onClick={() => setIsEditing(false)}
                        className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-bold text-slate-600 cursor-pointer"
                      >
                        Hủy
                      </button>
                      <button
                        type="button"
                        data-testid="admin-forum-edit-save-btn"
                        onClick={handleSaveEdit}
                        className="px-3 py-1.5 rounded-lg bg-[#008689] text-white text-xs font-bold inline-flex items-center gap-1 cursor-pointer"
                      >
                        <Check className="w-3.5 h-3.5" /> Lưu chỉnh sửa
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80">
                    {selectedParsed?.title && (
                      <h3 className="text-sm font-bold text-slate-900 mb-2 leading-snug">
                        {selectedParsed.title}
                      </h3>
                    )}
                    <div className="text-xs text-slate-800 whitespace-pre-line leading-relaxed">
                      {renderInlineMarkdown(selectedParsed?.body || '')}
                    </div>
                  </div>
                )}

                <div className="space-y-2">
                  <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-500">
                    Bình luận ({(selectedPost.comments || []).length})
                  </h4>
                  {(selectedPost.comments || []).length === 0 ? (
                    <p className="text-xs text-slate-400 py-3">Chưa có bình luận nào.</p>
                  ) : (
                    (selectedPost.comments || []).map((c: any) => (
                      <div key={c.id} className="p-3 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 text-[11px]">
                            <span className="font-bold text-slate-800">{c.authorName || c.authorEmail}</span>
                            {c.authorRole === 'Ban Quản Trị' && (
                              <span className="px-1.5 py-0.2 rounded bg-teal-100 text-[#008689] text-[9px] font-bold">Admin</span>
                            )}
                            <span className="text-slate-400">• {c.timestamp || ''}</span>
                          </div>
                          <p className="text-xs text-slate-700 mt-1 whitespace-pre-line">{c.content}</p>
                        </div>
                        <button
                          type="button"
                          data-testid="admin-forum-del-comment-btn"
                          disabled={busyKey === `del-c-${c.id}`}
                          onClick={() => handleDeleteComment(c.id)}
                          className="p-1.5 rounded-lg hover:bg-rose-100 text-rose-600 shrink-0 cursor-pointer"
                          title="Xóa bình luận này"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <form onSubmit={handleSendAdminComment} className="p-3.5 border-t border-slate-100 flex items-center gap-2">
                <input
                  type="text"
                  data-testid="admin-forum-comment-input"
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  placeholder="Bình luận với vai trò Ban Quản Trị..."
                  className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
                />
                <button
                  type="submit"
                  data-testid="admin-forum-comment-send-btn"
                  disabled={!commentText.trim() || busyKey === 'send-comment'}
                  className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007072] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>Gửi</span>
                </button>
              </form>
            </>
          )}
        </div>
      </div>

      {/* Create Post Modal */}
      {showCreateModal && (
        <div
          data-testid="admin-forum-create-modal"
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <form onSubmit={handleCreatePost} className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-5 py-3.5 bg-[#008689] text-white flex items-center justify-between">
              <span className="text-sm font-extrabold">Đăng Bài / Thông Báo Chính Thức Từ Admin</span>
              <button
                type="button"
                data-testid="admin-forum-create-close-btn"
                onClick={() => setShowCreateModal(false)}
                className="p-1 rounded-lg hover:bg-white/15 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Chủ đề / Tag</label>
                <input
                  type="text"
                  data-testid="admin-forum-create-tag-input"
                  value={newTag}
                  onChange={(e) => setNewTag(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Nội dung bài viết</label>
                <textarea
                  data-testid="admin-forum-create-content-input"
                  rows={5}
                  value={newContent}
                  onChange={(e) => setNewContent(e.target.value)}
                  placeholder="Nhập thông báo hoặc bài thảo luận gửi tới toàn thể giảng viên..."
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                  required
                />
              </div>
              <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="admin-forum-create-pin-checkbox"
                  checked={newPinned}
                  onChange={(e) => setNewPinned(e.target.checked)}
                />
                <span>Ghim bài viết lên đầu Diễn đàn ngay</span>
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  data-testid="admin-forum-create-cancel-btn"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-600 font-bold cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  data-testid="admin-forum-create-submit-btn"
                  disabled={!newContent.trim() || busyKey === 'create-post'}
                  className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold cursor-pointer"
                >
                  Đăng bài ngay
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
