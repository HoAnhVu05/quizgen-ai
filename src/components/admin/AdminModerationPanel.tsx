import React, { useEffect, useState } from 'react';
import {
  ShieldAlert,
  Trash2,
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
  const [loading, setLoading] = useState(true);
  const [documents, setDocuments] = useState<any[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadModeration = async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/overview`);
      if (res.ok) {
        const data = await res.json();
        setDocuments(data.documents || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadModeration();
  }, []);

  const handleAction = async (id: string, action: string) => {
    setBusyId(id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/documents/${encodeURIComponent(id)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, actor_email: actorEmail || 'quizgen.ai.team@gmail.com' }),
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        onShowToast?.('success', 'Kiểm duyệt thành công', json.message || 'Đã cập nhật trạng thái giáo trình.');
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
            <span>Kiểm duyệt Giáo trình &amp; Tài liệu Dùng Chung ({documents.length})</span>
          </h3>
          <p className="text-xs text-slate-500">
            Admin phê duyệt đưa giáo trình lên thư viện dùng chung toàn trường hoặc gỡ bỏ tài liệu không phù hợp.
          </p>
        </div>

        <button
          type="button"
          data-testid="admin-mod-refresh-btn"
          onClick={loadModeration}
          disabled={loading}
          className="p-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-600 cursor-pointer"
          title="Làm mới danh sách giáo trình"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {loading ? (
        <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải danh sách giáo trình...</span>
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
                    <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-bold font-mono shrink-0">
                      v{d.version_number || 1}{d.is_active_version ? ' · Mặc định' : ''}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Người tải: {d.user_id} • {d.total_pages || 0} trang • Trạng thái: {d.status}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    data-testid={`admin-mod-doc-approve-${idx}-btn`}
                    disabled={busyId === d.id}
                    onClick={() => handleAction(d.id, d.is_approved ? 'unapprove' : 'approve')}
                    className="px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <CheckCircle2 className="w-3 h-3" />
                    <span>{d.is_approved ? 'Hủy duyệt chung' : 'Duyệt thư viện chung'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-mod-doc-del-${idx}-btn`}
                    disabled={busyId === d.id}
                    onClick={() => handleAction(d.id, 'delete')}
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
