import React, { useEffect, useState } from 'react';
import { CheckCircle2, LifeBuoy, Loader2, Send, X } from 'lucide-react';
import { API_BASE } from '../../services/apiClient';

export interface LockedAccountSupportModalProps {
  isOpen: boolean;
  initialEmail: string;
  lockReason?: string;
  onClose: () => void;
}

export const LockedAccountSupportModal: React.FC<LockedAccountSupportModalProps> = ({
  isOpen,
  initialEmail,
  lockReason,
  onClose,
}) => {
  const [email, setEmail] = useState(initialEmail);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [createdTicketCode, setCreatedTicketCode] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setEmail(initialEmail);
      setReason('');
      setErrorMsg('');
      setCreatedTicketCode(null);
    }
  }, [isOpen, initialEmail]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    if (!email.trim() || reason.trim().length < 10) {
      setErrorMsg('Vui lòng nhập email tài khoản và lý do giải trình tối thiểu 10 ký tự.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE}/support/tickets/account-unlock-request`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: email.trim(),
          reason: reason.trim(),
          error_context_json: lockReason ? JSON.stringify({ lockReason }) : undefined,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErrorMsg(data?.detail || 'Không thể gửi yêu cầu hỗ trợ mở khóa. Vui lòng thử lại sau.');
        return;
      }
      setCreatedTicketCode(data?.ticket_code || 'TK-2026-UNLOCK');
    } catch {
      setErrorMsg('Lỗi kết nối máy chủ hỗ trợ. Vui lòng kiểm tra lại mạng.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      data-testid="login-unlock-support-modal"
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-rose-50 text-[#da1c2d] flex items-center justify-center">
              <LifeBuoy className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">Hỗ trợ Mở khóa Tài khoản</h3>
              <p className="text-[11px] text-slate-500">Gửi phiếu trực tiếp tới Quản trị viên hệ thống</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="login-unlock-close-btn"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          {createdTicketCode ? (
            <div className="space-y-4 text-center py-2">
              <div className="w-12 h-12 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <div className="space-y-1">
                <p className="text-sm font-extrabold text-slate-900">Đã tiếp nhận yêu cầu hỗ trợ!</p>
                <p className="text-xs text-slate-600">
                  Mã phiếu hỗ trợ của bạn là{' '}
                  <strong className="font-mono text-[#008689]">{createdTicketCode}</strong>. Quản trị viên sẽ kiểm tra và phản hồi qua email.
                </p>
              </div>
              <button
                type="button"
                data-testid="login-unlock-done-btn"
                onClick={onClose}
                className="w-full py-2.5 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold cursor-pointer"
              >
                Đóng
              </button>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3.5">
              {lockReason && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[11px] text-rose-800 leading-relaxed">
                  <strong>Lý do khóa ghi nhận:</strong> {lockReason}
                </div>
              )}

              {errorMsg && (
                <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-[#da1c2d] font-medium">
                  {errorMsg}
                </div>
              )}

              <div className="space-y-1">
                <label className="block text-xs font-bold text-slate-700">Email tài khoản bị khóa</label>
                <input
                  type="email"
                  data-testid="login-unlock-email-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="giangvien@uth.edu.vn"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-900 focus:bg-white focus:border-[#008689] focus:outline-none"
                />
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-bold text-slate-700">Nội dung giải trình gửi Quản trị viên</label>
                <textarea
                  rows={4}
                  data-testid="login-unlock-reason-input"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Mô tả tài liệu bạn đã tải lên hoặc lý do bạn cho rằng hệ thống đã khóa nhầm..."
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-900 focus:bg-white focus:border-[#008689] focus:outline-none resize-none"
                />
              </div>

              <div className="flex items-center gap-2 pt-1">
                <button
                  type="button"
                  data-testid="login-unlock-cancel-btn"
                  onClick={onClose}
                  className="px-4 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  data-testid="login-unlock-submit-btn"
                  disabled={submitting}
                  className="flex-1 py-2.5 px-4 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
                >
                  {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                  <span>{submitting ? 'Đang gửi...' : 'Gửi phiếu hỗ trợ mở khóa'}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
