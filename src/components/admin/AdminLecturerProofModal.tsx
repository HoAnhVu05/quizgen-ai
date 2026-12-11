import React, { useState } from 'react';
import { CheckCircle2, FileCheck, Loader2, X, XCircle } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';

interface AdminLecturerProofModalProps {
  user: (UserProfile & {
    proofFileUrl?: string;
    proofFileName?: string;
    proofNote?: string;
    verificationStatus?: string;
    rejectReason?: string;
  }) | null;
  actorEmail: string;
  onClose: () => void;
  onDone: () => Promise<void> | void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminLecturerProofModal: React.FC<AdminLecturerProofModalProps> = ({
  user,
  actorEmail,
  onClose,
  onDone,
  onShowToast,
}) => {
  const [rejectReason, setRejectReason] = useState('');
  const [submitting, setSubmitting] = useState<'approve' | 'reject' | null>(null);

  if (!user) return null;

  const handleAction = async (action: 'approve' | 'reject') => {
    setSubmitting(action);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(user.id)}/review-proof`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action,
          reason: rejectReason.trim(),
          actor_email: actorEmail,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Lỗi duyệt minh chứng', err?.detail || 'Không thể cập nhật trạng thái minh chứng.');
        return;
      }
      onShowToast?.(
        'success',
        action === 'approve' ? 'Đã phê duyệt Giảng viên' : 'Đã từ chối hồ sơ',
        action === 'approve'
          ? `Tài khoản ${user.email} đã được kích hoạt đăng nhập.`
          : `Đã từ chối hồ sơ minh chứng của ${user.email}.`
      );
      await onDone();
      onClose();
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể kết nối đến Admin Service.');
    } finally {
      setSubmitting(null);
    }
  };

  const proofUrl = user.proofFileUrl || '';
  const isPdf = proofUrl.startsWith('data:application/pdf') || (user.proofFileName || '').toLowerCase().endsWith('.pdf');

  return (
    <div
      data-testid="admin-lecturer-proof-modal"
      onClick={onClose}
      className="fixed inset-0 z-[130] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg overflow-hidden flex flex-col max-h-[90vh]"
      >
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between bg-amber-50/70">
          <div className="flex items-center gap-2.5">
            <FileCheck className="w-5 h-5 text-amber-600" />
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">Duyệt Minh Chứng Giảng Viên</h3>
              <p className="text-[11px] text-slate-500">{user.fullName} ({user.email})</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-proof-modal-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-xs">
          <div className="grid grid-cols-2 gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <div>
              <span className="text-slate-400 block text-[10px]">Trường / Đơn vị</span>
              <span className="font-semibold text-slate-800">{user.university || 'Chưa rõ'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px]">Khoa / Bộ môn</span>
              <span className="font-semibold text-slate-800">{user.department || 'Chưa rõ'}</span>
            </div>
          </div>

          {user.proofNote && (
            <div className="p-3 rounded-xl bg-amber-50/60 border border-amber-200/80">
              <span className="text-[10px] font-bold text-amber-800 uppercase block mb-1">Ghi chú xác minh</span>
              <p className="text-slate-800 whitespace-pre-wrap">{user.proofNote}</p>
            </div>
          )}

          {proofUrl ? (
            <div className="space-y-1.5">
              <span className="text-[11px] font-bold text-slate-700 block">
                Tệp minh chứng: {user.proofFileName || 'minh-chung'}
              </span>
              {isPdf ? (
                <iframe
                  src={proofUrl}
                  title="Minh chứng PDF"
                  className="w-full h-64 rounded-xl border border-slate-200"
                />
              ) : (
                <img
                  src={proofUrl}
                  alt="Minh chứng Giảng viên"
                  className="w-full max-h-72 object-contain rounded-xl border border-slate-200 bg-slate-50"
                />
              )}
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-slate-500 text-center">
              Người dùng không đính kèm tệp ảnh/PDF (chỉ gửi ghi chú xác minh).
            </div>
          )}

          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Lý do từ chối (nếu không duyệt)
            </label>
            <textarea
              data-testid="admin-proof-reject-reason-textarea"
              rows={2}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="VD: Ảnh thẻ giảng viên bị mờ, vui lòng chụp rõ họ tên và đơn vị..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:border-[#008689]"
            />
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-slate-100 bg-slate-50 flex items-center justify-end gap-2">
          <button
            type="button"
            data-testid="admin-proof-reject-btn"
            disabled={Boolean(submitting)}
            onClick={() => void handleAction('reject')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold cursor-pointer disabled:opacity-50"
          >
            {submitting === 'reject' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <XCircle className="w-3.5 h-3.5" />}
            <span>Từ chối</span>
          </button>

          <button
            type="button"
            data-testid="admin-proof-approve-btn"
            disabled={Boolean(submitting)}
            onClick={() => void handleAction('approve')}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-50"
          >
            {submitting === 'approve' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
            <span>Phê duyệt &amp; Mở đăng nhập</span>
          </button>
        </div>
      </div>
    </div>
  );
};
