import React, { useEffect, useState } from 'react';
import { CheckCircle2, Hash, Link2, Loader2, ShieldCheck, Users, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';

export interface InviteLinkTarget {
  kind: 'qgroup' | 'study';
  code: string;
}

interface GroupInviteLinkModalProps {
  target: InviteLinkTarget | null;
  currentUser: UserProfile | null;
  onClose: () => void;
  onJoined?: (kind: 'qgroup' | 'study', groupId?: string) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const GroupInviteLinkModal: React.FC<GroupInviteLinkModalProps> = ({
  target,
  currentUser,
  onClose,
  onJoined,
  onShowToast,
}) => {
  const [loading, setLoading] = useState(false);
  const [groupInfo, setGroupInfo] = useState<any | null>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [joining, setJoining] = useState(false);

  useEffect(() => {
    if (!target) {
      setGroupInfo(null);
      setErrorMsg('');
      return;
    }
    let active = true;
    setLoading(true);
    setErrorMsg('');
    const url =
      target.kind === 'study'
        ? `${API_BASE}/student/groups/preview/${encodeURIComponent(target.code)}`
        : `${API_BASE}/documents/qgroups/preview/${encodeURIComponent(target.code)}`;

    apiClient
      .fetch(url)
      .then(async (res) => {
        if (!active) return;
        const data = await res.json().catch(() => ({}));
        if (res.ok && data?.group) {
          setGroupInfo(data.group);
        } else {
          setErrorMsg(data?.detail || 'Không tìm thấy nhóm tương ứng với đường link mời.');
        }
      })
      .catch(() => {
        if (active) setErrorMsg('Không thể tải thông tin nhóm từ máy chủ.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [target]);

  if (!target) return null;

  const policy = String(groupInfo?.joinPolicy || (target.kind === 'study' ? 'auto' : 'open')).toLowerCase();
  const isDirectJoin = policy === 'open' || policy === 'auto';
  const isClosed = policy === 'closed' || policy === 'invite_only';
  const isStudentRole = currentUser?.role === 'student';
  const isStaffRole = currentUser?.role === 'lecturer' || currentUser?.role === 'head_of_department';
  const roleMismatchMsg =
    target.kind === 'study' && !isStudentRole && !isStaffRole
      ? 'Chỉ tài khoản Học sinh / Sinh viên hoặc Giảng viên mới có thể tham gia Lớp học tập này.'
      : target.kind === 'qgroup' && isStudentRole
      ? 'Đây là kênh học thuật nội bộ dành cho Giảng viên / Trưởng bộ môn. Tài khoản Sinh viên chỉ tham gia qua liên kết Lớp học tập (Study Group).'
      : '';

  const handleJoin = async () => {
    if (!groupInfo || !currentUser?.email) return;
    if (roleMismatchMsg) {
      onShowToast?.('warning', 'Không đúng phân hệ vai trò', roleMismatchMsg);
      return;
    }
    setJoining(true);
    try {
      if (target.kind === 'study') {
        const endpoint = isStaffRole ? `${API_BASE}/student/groups/join-as-lecturer` : `${API_BASE}/student/groups/join`;
        const payload = isStaffRole
          ? {
              join_code: groupInfo.joinCode || target.code,
              lecturer_id: currentUser.id,
              lecturer_email: currentUser.email,
              lecturer_name: currentUser.fullName,
            }
          : {
              join_code: groupInfo.joinCode || target.code,
              student_id: currentUser.id,
              student_email: currentUser.email,
              student_name: currentUser.fullName,
            };
        const res = await apiClient.fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          onShowToast?.('success', 'Tham gia nhóm', data?.message || 'Đã xử lý yêu cầu tham gia lớp.');
          onJoined?.('study', data?.group?.id || groupInfo.id);
          onClose();
        } else {
          onShowToast?.('warning', 'Không thể tham gia', data?.detail || 'Vui lòng thử lại.');
        }
      } else {
        const res = await apiClient.fetch(
          `${API_BASE}/documents/qgroups/${encodeURIComponent(groupInfo.code || groupInfo.id)}/join-by-code`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              userEmail: currentUser.email,
              userName: currentUser.fullName,
              userTitle: currentUser.academicTitle || (currentUser.role === 'student' ? 'HS/SV' : 'ThS.'),
            }),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          if (data?.status === 'invite_only') {
            onShowToast?.('warning', 'Nhóm riêng tư', data?.message || 'Nhóm chỉ vào khi được mời trực tiếp.');
          } else {
            onShowToast?.('success', 'Tham gia nhóm', data?.message || 'Đã gửi yêu cầu / tham gia nhóm.');
            onJoined?.('qgroup', data?.group?.id || groupInfo.id);
            onClose();
          }
        } else {
          onShowToast?.('warning', 'Không thể tham gia', data?.detail || 'Vui lòng thử lại.');
        }
      }
    } finally {
      setJoining(false);
    }
  };

  return (
    <div
      data-testid="group-invite-link-modal"
      onClick={onClose}
      className="fixed inset-0 z-[210] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-slate-100 bg-teal-50/70 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Link2 className="w-4 h-4 text-[#008689]" />
            <h3 className="text-sm font-extrabold text-slate-900">Lời mời tham gia Nhóm</h3>
          </div>
          <button
            type="button"
            data-testid="group-invite-close-btn"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-xs">
          {loading ? (
            <div className="py-8 text-center text-slate-500">
              <Loader2 className="w-5 h-5 animate-spin inline mr-1.5" />
              Đang tải thông tin nhóm...
            </div>
          ) : errorMsg ? (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-center">
              {errorMsg}
            </div>
          ) : groupInfo ? (
            <>
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2">
                <div className="flex items-center gap-2">
                  <div className="w-9 h-9 rounded-xl bg-[#008689] text-white flex items-center justify-center shrink-0">
                    <Hash className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <h4 className="text-sm font-extrabold text-slate-900 truncate">{groupInfo.name}</h4>
                    <p className="text-[11px] text-slate-500 truncate">
                      {groupInfo.subject || groupInfo.department || 'Nhóm học thuật'} ·{' '}
                      {groupInfo.lecturerName || groupInfo.ownerName || 'Chủ nhóm'}
                    </p>
                  </div>
                </div>
                {groupInfo.description && <p className="text-slate-600">{groupInfo.description}</p>}
                <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-slate-200 font-semibold text-slate-700">
                    <Users className="w-3 h-3 text-[#008689]" />
                    <span>{groupInfo.memberCount ?? 0} thành viên</span>
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-bold ${
                      isDirectJoin
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : isClosed
                        ? 'bg-rose-50 text-rose-700 border border-rose-200'
                        : 'bg-amber-50 text-amber-800 border border-amber-200'
                    }`}
                  >
                    <ShieldCheck className="w-3 h-3" />
                    <span>
                      {isDirectJoin
                        ? 'Vào thẳng không cần duyệt'
                        : isClosed
                        ? 'Nhóm đang khóa'
                        : 'Cần Trưởng nhóm duyệt'}
                    </span>
                  </span>
                </div>
              </div>

              {roleMismatchMsg && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 leading-relaxed">
                  {roleMismatchMsg}
                </div>
              )}

              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  data-testid="group-invite-cancel-btn"
                  onClick={onClose}
                  className="px-4 py-2 rounded-xl border border-slate-200 text-slate-600 font-semibold hover:bg-slate-50 cursor-pointer"
                >
                  Đóng
                </button>
                {!isClosed && (
                  <button
                    type="button"
                    data-testid="group-invite-join-btn"
                    disabled={joining || Boolean(roleMismatchMsg)}
                    onClick={() => void handleJoin()}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white font-bold shadow-xs cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {joining ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                    <span>{isDirectJoin ? 'Tham gia ngay' : 'Gửi yêu cầu tham gia'}</span>
                  </button>
                )}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
};
