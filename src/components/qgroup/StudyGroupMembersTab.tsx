import React, { useCallback, useEffect, useState } from 'react';
import { Check, Loader2, Trash2, UserPlus, Users, XCircle } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { StudyGroupMemberItem } from './studyGroupTypes';

interface StudyGroupMembersTabProps {
  groupId: string;
  joinCode?: string;
  pendingCount?: number;
  isStudent?: boolean;
  onMembersChanged?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyGroupMembersTab: React.FC<StudyGroupMembersTabProps> = ({
  groupId,
  joinCode,
  pendingCount = 0,
  isStudent = false,
  onMembersChanged,
  onShowToast,
}) => {
  const [members, setMembers] = useState<StudyGroupMemberItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviting, setInviting] = useState(false);

  const loadMembers = useCallback(async () => {
    if (!groupId) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/members`);
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        setMembers(Array.isArray(data?.members) ? data.members : []);
      }
    } catch {
      onShowToast?.('error', 'Lỗi tải dữ liệu', 'Không thể tải danh sách thành viên lớp.');
    } finally {
      setLoading(false);
    }
  }, [groupId, onShowToast]);

  useEffect(() => {
    void loadMembers();
  }, [loadMembers]);

  useEffect(() => {
    const onStudySync = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (!detail?.groupId || detail.groupId === groupId) {
        void loadMembers();
      }
    };
    window.addEventListener('quanta:study-groups-sync', onStudySync);
    return () => window.removeEventListener('quanta:study-groups-sync', onStudySync);
  }, [groupId, loadMembers]);

  const handleMemberAction = async (
    memberId: string,
    action: 'approve' | 'reject' | 'remove' | 'approve_all'
  ) => {
    if (isStudent) return;
    const res = await apiClient.fetch(
      `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(memberId)}/action`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      }
    );
    if (res.ok) {
      onShowToast?.(
        'success',
        'Đã cập nhật thành viên',
        action === 'approve_all' ? 'Đã duyệt toàn bộ yêu cầu tham gia lớp.' : 'Thao tác thành công.'
      );
      window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { groupId, select: false } }));
      onMembersChanged?.();
      await loadMembers();
    } else {
      const err = await res.json().catch(() => ({}));
      onShowToast?.('error', 'Không thể cập nhật', err?.detail || 'Vui lòng thử lại.');
    }
  };

  const handleInviteCoLecturer = async (e: React.FormEvent) => {
    e.preventDefault();
    const email = inviteEmail.trim().toLowerCase();
    if (!email || inviting || isStudent) return;
    setInviting(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/invite-lecturer`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ lecturer_email: email }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setInviteEmail('');
        onShowToast?.('success', 'Đã mời Đồng Giảng Viên', data?.message || `Đã thêm ${email} vào lớp.`);
        window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { groupId, select: false } }));
        onMembersChanged?.();
        await loadMembers();
      } else {
        onShowToast?.('warning', 'Không thể mời giảng viên', data?.detail || 'Vui lòng kiểm tra lại email.');
      }
    } finally {
      setInviting(false);
    }
  };

  const effectivePendingCount = Math.max(
    pendingCount,
    members.filter((m) => m.status === 'pending').length
  );

  return (
    <div className="space-y-4">
      {!isStudent && (
        <form
          onSubmit={handleInviteCoLecturer}
          className="p-3.5 bg-slate-50/90 border border-slate-200 rounded-xl space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-xs text-slate-800">Mời Giảng viên đồng giảng dạy:</span>
            <span className="text-[10px] text-slate-400">Nhập email GV cùng hệ thống</span>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="email"
              data-testid="qgroup-study-member-invite-email-input"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="Nhập email giảng viên cần mời (@ut.edu.vn, @gmail.com)..."
              className="flex-1 px-3 py-2 bg-white border border-slate-300 rounded-xl outline-none focus:border-slate-900 text-xs font-medium"
            />
            <button
              type="submit"
              data-testid="qgroup-study-member-invite-submit-btn"
              disabled={inviting || !inviteEmail.trim()}
              className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50 whitespace-nowrap"
            >
              {inviting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
              <span>{inviting ? 'Đang mời...' : 'Mời GV'}</span>
            </button>
          </div>
        </form>
      )}

      {!isStudent && effectivePendingCount > 0 && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-between gap-2">
          <span className="text-xs font-bold text-amber-900">
            Có {effectivePendingCount} học sinh/sinh viên đang chờ duyệt vào lớp.
          </span>
          <button
            type="button"
            data-testid="qgroup-study-member-approve-all-btn"
            onClick={() => void handleMemberAction('all', 'approve_all')}
            className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold cursor-pointer shrink-0"
          >
            Duyệt tất cả
          </button>
        </div>
      )}

      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-slate-500">
          <span className="flex items-center gap-1.5">
            <Users className="w-3.5 h-3.5 text-slate-500" />
            <span>Thành viên lớp ({members.length})</span>
          </span>
        </div>

        {loading && members.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            <Loader2 className="w-4 h-4 animate-spin inline mr-1.5" />
            Đang tải danh sách thành viên...
          </div>
        ) : members.length === 0 ? (
          <div className="p-6 rounded-xl bg-slate-50 border border-dashed border-slate-200 text-center text-xs text-slate-500">
            Chưa có học sinh/sinh viên nào tham gia. Hãy gửi mã lớp{' '}
            <strong className="font-mono text-slate-800">{joinCode || groupId}</strong> cho sinh viên.
          </div>
        ) : (
          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-white">
            {members.map((m) => (
              <div key={m.id} className="p-3 flex items-center justify-between gap-2 text-xs hover:bg-slate-50/70">
                <div className="min-w-0">
                  <div className="font-bold text-slate-900 flex items-center gap-1.5 flex-wrap">
                    <span>
                      {m.studentName}{' '}
                      {m.studentCode && m.memberRole !== 'co_lecturer' ? `(${m.studentCode})` : ''}
                    </span>
                    {m.memberRole === 'co_lecturer' && (
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-bold">
                        Đồng giảng viên
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-500 truncate">{m.studentEmail}</div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {m.status === 'pending' && !isStudent ? (
                    <>
                      <button
                        type="button"
                        data-testid={`qgroup-study-member-approve-btn-${m.id}`}
                        onClick={() => void handleMemberAction(m.id, 'approve')}
                        className="p-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 cursor-pointer"
                        title="Duyệt vào lớp"
                      >
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        data-testid={`qgroup-study-member-reject-btn-${m.id}`}
                        onClick={() => void handleMemberAction(m.id, 'reject')}
                        className="p-1.5 rounded-lg bg-rose-50 text-rose-700 hover:bg-rose-100 cursor-pointer"
                        title="Từ chối"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                      </button>
                    </>
                  ) : (
                    <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">
                      {m.status === 'approved' ? 'Đã vào lớp' : m.status === 'pending' ? 'Chờ duyệt' : m.status}
                    </span>
                  )}
                  {!isStudent && m.status === 'approved' && (
                    <button
                      type="button"
                      data-testid={`qgroup-study-member-remove-btn-${m.id}`}
                      onClick={() => void handleMemberAction(m.id, 'remove')}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                      title="Xóa khỏi lớp"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
