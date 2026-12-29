import React, { useEffect, useState } from 'react';
import { AlertTriangle, Trash2, X } from 'lucide-react';
import { UserProfile } from '../../types';
import { API_BASE, apiClient } from '../../services/apiClient';

export interface SelfDeleteAccountModalProps {
  isOpen: boolean;
  currentUser: UserProfile | null;
  onClose: () => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

const SESSION_KEYS_TO_CLEAR = [
  'quizgen_token',
  'quizgen_auth_token',
  'quizgen_refresh_token',
  'quizgen_user',
  'quizgen_active_screen',
  'quizgen_admin_tab',
];

export const SelfDeleteAccountModal: React.FC<SelfDeleteAccountModalProps> = ({
  isOpen,
  currentUser,
  onClose,
  onShowToast,
}) => {
  const [confirmEmail, setConfirmEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);
  const [forceShowPassword, setForceShowPassword] = useState(false);

  const accountEmail = (currentUser?.email || '').trim().toLowerCase();
  const isSsoOnly =
    currentUser?.authProvider === 'google' || String(currentUser?.id || '').startsWith('usr-mdl-');
  const requiresPassword = !isSsoOnly || forceShowPassword;
  const emailMatches = accountEmail.length > 0 && confirmEmail.trim().toLowerCase() === accountEmail;
  const canSubmit = !isDeleting && emailMatches && (!requiresPassword || password.length > 0);

  useEffect(() => {
    if (!isOpen) {
      setConfirmEmail('');
      setPassword('');
      setErrorMsg('');
      setIsDeleting(false);
      setForceShowPassword(false);
      return;
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isDeleting) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, isDeleting, onClose]);

  if (!isOpen) return null;

  const handleConfirmDelete = async () => {
    if (!canSubmit) return;
    setErrorMsg('');
    setIsDeleting(true);
    try {
      const payload: Record<string, string> = { confirm_email: confirmEmail.trim() };
      if (requiresPassword) payload.password = password;

      const res = await apiClient.fetch(`${API_BASE}/auth/me`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const msg =
          typeof data?.detail === 'string'
            ? data.detail
            : data?.message || 'Không thể xóa tài khoản. Vui lòng kiểm tra lại thông tin.';
        if (res.status === 400 && !requiresPassword && msg.toLowerCase().includes('mật khẩu')) {
          setForceShowPassword(true);
        }
        setErrorMsg(msg);
        onShowToast('error', 'Xóa tài khoản thất bại', msg);
        return;
      }

      apiClient.clearAuth();
      for (const key of SESSION_KEYS_TO_CLEAR) {
        try {
          localStorage.removeItem(key);
          sessionStorage.removeItem(key);
        } catch {
          // ignore storage cleanup errors
        }
      }
      onShowToast(
        'success',
        'Đã xóa & ẩn danh tài khoản',
        'Tài khoản và thông tin cá nhân đã được ẩn danh thành công.'
      );
      window.location.assign('/');
    } catch {
      const msg = 'Lỗi kết nối máy chủ khi xóa tài khoản. Vui lòng thử lại sau.';
      setErrorMsg(msg);
      onShowToast('error', 'Lỗi kết nối', msg);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[150] bg-slate-900/65 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={() => { if (!isDeleting) onClose(); }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="self-delete-account-title"
        data-testid="profile-delete-account-modal"
        className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-xl overflow-hidden animate-in fade-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 bg-white border-b border-slate-100 flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-xl bg-slate-100 text-slate-600 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-4 h-4" />
            </div>
            <div>
              <h4 id="self-delete-account-title" className="text-sm font-bold text-slate-900">
                Xác nhận xóa vĩnh viễn tài khoản
              </h4>
              <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">
                Thao tác này không thể hoàn tác theo Nghị định 13/2023/NĐ-CP.
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="profile-delete-close-btn"
            disabled={isDeleting}
            onClick={onClose}
            aria-label="Đóng hộp thoại xóa tài khoản"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <p className="text-xs text-slate-600 leading-relaxed">
            Ngay sau khi xác nhận, toàn bộ phiên đăng nhập trên mọi thiết bị sẽ bị thu hồi lập tức;
            họ tên, email, ảnh đại diện và các dữ liệu định danh cá nhân (PII) của bạn sẽ bị ẩn danh
            vĩnh viễn trên hệ thống.
          </p>

          <div className="space-y-1.5">
            <label className="block text-[11px] font-bold text-slate-700">
              Nhập chính xác email tài khoản để xác nhận ({currentUser?.email})
            </label>
            <input
              type="email"
              data-testid="profile-delete-confirm-email-input"
              value={confirmEmail}
              onChange={(e) => setConfirmEmail(e.target.value)}
              disabled={isDeleting}
              autoComplete="off"
              placeholder={currentUser?.email || 'email@example.com'}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs text-slate-800 focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/15 outline-none transition-colors"
            />
          </div>

          {requiresPassword ? (
            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-slate-700">
                Mật khẩu hiện tại
              </label>
              <input
                type="password"
                data-testid="profile-delete-password-input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={isDeleting}
                autoComplete="current-password"
                placeholder="Nhập mật khẩu hiện tại để xác thực"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs text-slate-800 focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/15 outline-none transition-colors"
              />
            </div>
          ) : (
            <div className="text-[11px] text-slate-600 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 leading-relaxed">
              Tài khoản đăng nhập qua Google/SSO không yêu cầu mật khẩu cục bộ; chỉ cần nhập khớp chính xác email ở trên để xác nhận xóa.
            </div>
          )}

          {errorMsg && (
            <div className="text-[11px] text-red-600 bg-red-50/70 border border-red-200/80 rounded-xl px-3 py-2 leading-relaxed">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              data-testid="profile-delete-cancel-btn"
              disabled={isDeleting}
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-white border border-slate-200 hover:bg-slate-50 transition-colors cursor-pointer disabled:opacity-50"
            >
              Hủy
            </button>
            <button
              type="button"
              data-testid="profile-delete-confirm-btn"
              disabled={!canSubmit}
              onClick={() => { void handleConfirmDelete(); }}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-slate-900 hover:bg-red-600 disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>{isDeleting ? 'Đang xóa tài khoản...' : 'Xác nhận xóa vĩnh viễn'}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
