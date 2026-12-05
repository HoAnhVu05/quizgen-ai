import React, { useEffect, useState } from 'react';
import {
  ShieldAlert,
  MessageSquare,
  Users,
  BookOpen,
  Pin,
  EyeOff,
  Eye,
  Trash2,
  Lock,
  Unlock,
  CheckCircle2,
  RefreshCw,
  Loader2,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';

export interface AdminModerationPanelProps {
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminModerationPanel: React.FC<AdminModerationPanelProps> = ({
  actorEmail,
  onShowToast,
}) => {
  const [subTab, setSubTab] = useState<'forum' | 'qgroups' | 'documents'>('forum');
  const [loading, setLoading] = useState(true);
  const [forumPosts, setForumPosts] = useState<any[]>([]);
  const [qgroups, setQgroups] = useState<any[]>([]);
  const [documents, setDocuments] = useState<any[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadModeration = async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/overview`);
      if (res.ok) {
        const data = await res.json();
        setForumPosts(data.forumPosts || []);
        setQgroups(data.qgroups || []);
        setDocuments(data.documents || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadModeration();
  }, []);

  const handleAction = async (kind: 'forum' | 'qgroups' | 'documents', id: string, action: string) => {
    setBusyId(`${kind}-${id}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/${kind}/${encodeURIComponent(id)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, actor_email: actorEmail || 'quizgen.ai.team@gmail.com' }),
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        onShowToast?.('success', 'Kiểm duyệt thành công', json.message || 'Đã cập nhật trạng thái.');
        await loadModeration();
      } else {
        onShowToast?.('error', 'Lỗi kiểm duyệt', json.detail || 'Không thể thực hiện thao tác.');
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#da1c2d]" />
            <span>Kiểm duyệt Nội dung Toàn Hệ thống (Forum, Q-Group, Giáo trình)</span>
          </h3>
          <p className="text-xs text-slate-500">
            Admin có quyền ghim bài thông báo, ẩn/xóa nội dung vi phạm, khóa nhóm chat và phê duyệt tài liệu.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex bg-slate-100 p-1 rounded-xl">
            <button
              type="button"
              data-testid="admin-mod-tab-forum-btn"
              onClick={() => setSubTab('forum')}
              className={`px-3 py-1 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                subTab === 'forum' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              <span>Diễn đàn ({forumPosts.length})</span>
            </button>
            <button
              type="button"
              data-testid="admin-mod-tab-qgroups-btn"
              onClick={() => setSubTab('qgroups')}
              className={`px-3 py-1 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                subTab === 'qgroups' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              <span>Q-Group ({qgroups.length})</span>
            </button>
            <button
              type="button"
              data-testid="admin-mod-tab-docs-btn"
              onClick={() => setSubTab('documents')}
              className={`px-3 py-1 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                subTab === 'documents' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>Giáo trình ({documents.length})</span>
            </button>
          </div>
          <button
            type="button"
            data-testid="admin-mod-refresh-btn"
            onClick={loadModeration}
            disabled={loading}
            className="p-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-600 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải danh sách kiểm duyệt...</span>
        </div>
      ) : subTab === 'forum' ? (
        <div className="divide-y divide-slate-100 max-h-96 overflow-y-auto">
          {forumPosts.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-400">Chưa có bài viết Diễn đàn.</p>
          ) : (
            forumPosts.map((p, idx) => (
              <div key={p.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    {p.isPinned && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-bold">Đã ghim</span>}
                    {p.isHidden && <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-bold">Đã ẩn</span>}
                    <p className="text-xs font-bold text-slate-900 truncate">{p.title}</p>
                  </div>
                  <p className="text-[11px] text-slate-500 truncate">
                    {p.authorName || p.authorEmail} • {p.tag || 'Chung'} • {(p.comments || []).length} bình luận
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    data-testid={`admin-mod-forum-pin-${idx}-btn`}
                    disabled={busyId === `forum-${p.id}`}
                    onClick={() => handleAction('forum', p.id, p.isPinned ? 'unpin' : 'pin')}
                    className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Pin className="w-3 h-3" />
                    <span>{p.isPinned ? 'Bỏ ghim' : 'Ghim'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-mod-forum-hide-${idx}-btn`}
                    disabled={busyId === `forum-${p.id}`}
                    onClick={() => handleAction('forum', p.id, p.isHidden ? 'unhide' : 'hide')}
                    className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    {p.isHidden ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                    <span>{p.isHidden ? 'Hiện' : 'Ẩn'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-mod-forum-del-${idx}-btn`}
                    disabled={busyId === `forum-${p.id}`}
                    onClick={() => handleAction('forum', p.id, 'delete')}
                    className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      ) : subTab === 'qgroups' ? (
        <div className="divide-y divide-slate-100 max-h-96 overflow-y-auto">
          {qgroups.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-400">Chưa có nhóm Q-Group.</p>
          ) : (
            qgroups.map((g, idx) => (
              <div key={g.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    {g.isLocked && <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-bold">Đã khóa</span>}
                    <p className="text-xs font-bold text-slate-900 truncate">{g.name}</p>
                    <span className="text-[10px] font-mono text-slate-400">{g.code}</span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Trưởng nhóm: {g.ownerName || g.ownerEmail} • {g.memberCount} thành viên • {g.messageCount} tin nhắn
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    data-testid={`admin-mod-qgroup-lock-${idx}-btn`}
                    disabled={busyId === `qgroups-${g.id}`}
                    onClick={() => handleAction('qgroups', g.id, g.isLocked ? 'unlock' : 'lock')}
                    className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    {g.isLocked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                    <span>{g.isLocked ? 'Mở nhóm' : 'Khóa nhóm'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-mod-qgroup-del-${idx}-btn`}
                    disabled={busyId === `qgroups-${g.id}`}
                    onClick={() => handleAction('qgroups', g.id, 'delete')}
                    className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="divide-y divide-slate-100 max-h-96 overflow-y-auto">
          {documents.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-400">Chưa có giáo trình.</p>
          ) : (
            documents.map((d, idx) => (
              <div key={d.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    {d.is_approved ? (
                      <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">Đã duyệt chung</span>
                    ) : (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-bold">Nội bộ</span>
                    )}
                    <p className="text-xs font-bold text-slate-900 truncate">{d.name}</p>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Người tải: {d.user_id} • {d.total_pages || 0} trang • Trạng thái: {d.status}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    data-testid={`admin-mod-doc-approve-${idx}-btn`}
                    disabled={busyId === `documents-${d.id}`}
                    onClick={() => handleAction('documents', d.id, d.is_approved ? 'unapprove' : 'approve')}
                    className="px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <CheckCircle2 className="w-3 h-3" />
                    <span>{d.is_approved ? 'Hủy duyệt chung' : 'Duyệt thư viện chung'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-mod-doc-del-${idx}-btn`}
                    disabled={busyId === `documents-${d.id}`}
                    onClick={() => handleAction('documents', d.id, 'delete')}
                    className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
