import React, { useCallback, useEffect, useState } from 'react';
import { Loader2, Megaphone, Send } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import type { StudyGroupAnnouncementItem } from './studyGroupTypes';

interface StudyGroupAnnouncementsTabProps {
  groupId: string;
  currentUser: UserProfile;
  isStudent: boolean;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyGroupAnnouncementsTab: React.FC<StudyGroupAnnouncementsTabProps> = ({
  groupId,
  currentUser,
  isStudent,
  onShowToast,
}) => {
  const [announcements, setAnnouncements] = useState<StudyGroupAnnouncementItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadAnnouncements = useCallback(async () => {
    if (!groupId) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/announcements`);
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        setAnnouncements(Array.isArray(data?.announcements) ? data.announcements : []);
      }
    } catch {
      onShowToast?.('error', 'Lỗi tải dữ liệu', 'Không thể tải thông báo lớp học.');
    } finally {
      setLoading(false);
    }
  }, [groupId, onShowToast]);

  useEffect(() => {
    void loadAnnouncements();
  }, [loadAnnouncements]);

  useEffect(() => {
    const onStudySync = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (!detail?.groupId || detail.groupId === groupId) {
        void loadAnnouncements();
      }
    };
    window.addEventListener('quanta:study-groups-sync', onStudySync);
    return () => window.removeEventListener('quanta:study-groups-sync', onStudySync);
  }, [groupId, loadAnnouncements]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || submitting) return;
    setSubmitting(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/announcements`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          author_email: currentUser.email,
          author_name: currentUser.fullName,
          title: title.trim(),
          content: content.trim(),
          is_pinned: true,
        }),
      });
      if (res.ok) {
        setTitle('');
        setContent('');
        onShowToast?.('success', 'Đã đăng thông báo lớp', 'Thông báo đã hiển thị cho toàn bộ học sinh/sinh viên.');
        window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { groupId, select: false } }));
        await loadAnnouncements();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể đăng thông báo', err?.detail || 'Vui lòng thử lại.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      {!isStudent && (
        <form onSubmit={handleSubmit} className="p-3.5 rounded-xl bg-slate-50/90 border border-slate-200 space-y-2.5">
          <div className="font-bold text-xs text-slate-800 flex items-center gap-1.5">
            <Megaphone className="w-3.5 h-3.5 text-slate-600" />
            <span>Đăng thông báo ghim cho lớp</span>
          </div>
          <input
            data-testid="qgroup-study-ann-title-input"
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Tiêu đề thông báo cho lớp..."
            className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-xs outline-none focus:border-slate-900"
          />
          <textarea
            data-testid="qgroup-study-ann-content-textarea"
            rows={2}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Nội dung dặn dò ôn tập, lịch thi thử..."
            className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-xs outline-none focus:border-slate-900 resize-none"
          />
          <div className="flex justify-end">
            <button
              type="submit"
              data-testid="qgroup-study-ann-submit-btn"
              disabled={submitting || !title.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              <span>{submitting ? 'Đang đăng...' : 'Đăng thông báo'}</span>
            </button>
          </div>
        </form>
      )}

      <div className="space-y-2">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
          <Megaphone className="w-3.5 h-3.5 text-slate-500" />
          <span>Danh sách thông báo ({announcements.length})</span>
        </div>

        {loading && announcements.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            <Loader2 className="w-4 h-4 animate-spin inline mr-1.5" />
            Đang tải thông báo...
          </div>
        ) : announcements.length === 0 ? (
          <div className="p-6 rounded-xl bg-slate-50 border border-dashed border-slate-200 text-center text-xs text-slate-400">
            Chưa có thông báo nào từ Giảng viên.
          </div>
        ) : (
          <div className="space-y-2">
            {announcements.map((ann) => (
              <div key={ann.id} className="p-3.5 rounded-xl border border-amber-200/80 bg-amber-50/40 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-amber-900">
                    <Megaphone className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                    <span>{ann.title}</span>
                  </div>
                  {ann.createdAt && (
                    <span className="text-[10px] text-slate-400 shrink-0">
                      {new Date(ann.createdAt).toLocaleString('vi-VN')}
                    </span>
                  )}
                </div>
                {ann.content && <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">{ann.content}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
