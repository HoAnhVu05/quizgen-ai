import React, { useMemo, useState } from 'react';
import { Eye, EyeOff, Key, CheckCircle2, AlertCircle, ShieldCheck } from 'lucide-react';
import { UserProfile } from '../../types';
import { apiClient } from '../../services/apiClient';

interface ChangePasswordSectionProps {
  currentUser: UserProfile | null;
  onShowToast?: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
}

const SPECIAL_CHAR_RE = /[!@#$%^&*()_+\-=[\]{};':"\\|,.<>/?]/;

export const ChangePasswordSection: React.FC<ChangePasswordSectionProps> = ({
  currentUser,
  onShowToast,
}) => {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const strength = useMemo(() => {
    const checks = {
      length: newPassword.length >= 8,
      upper: /[A-Z]/.test(newPassword),
      digit: /[0-9]/.test(newPassword),
      special: SPECIAL_CHAR_RE.test(newPassword),
    };
    const score = Object.values(checks).filter(Boolean).length;
    return { checks, score };
  }, [newPassword]);

  const isGoogleOnly = currentUser?.authProvider === 'google';

  const handleSubmit = async () => {
    if (isSaving) return;
    setErrorMsg('');
    setSuccessMsg('');

    if (!currentPassword) {
      setErrorMsg('Vui lòng nhập mật khẩu hiện tại.');
      return;
    }
    if (strength.score < 4) {
      setErrorMsg('Mật khẩu mới cần tối thiểu 8 ký tự, gồm chữ hoa, chữ số và ký tự đặc biệt.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMsg('Xác nhận mật khẩu mới không khớp.');
      return;
    }
    if (newPassword === currentPassword) {
      setErrorMsg('Mật khẩu mới không được trùng với mật khẩu hiện tại.');
      return;
    }

    setIsSaving(true);
    try {
      const apiBase = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await apiClient.fetch(`${apiBase}/auth/change-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const msg =
          typeof data?.detail === 'string'
            ? data.detail
            : data?.message || 'Không thể đổi mật khẩu. Vui lòng thử lại.';
        setErrorMsg(msg);
        onShowToast?.('error', 'Đổi mật khẩu thất bại', msg);
        return;
      }

      const okMsg =
        data?.message ||
        'Đổi mật khẩu thành công. Các phiên đăng nhập cũ trên thiết bị khác đã được thu hồi.';
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setSuccessMsg(okMsg);
      onShowToast?.('success', 'Đã đổi mật khẩu', okMsg);
    } catch {
      const msg = 'Lỗi kết nối máy chủ khi đổi mật khẩu. Vui lòng thử lại.';
      setErrorMsg(msg);
      onShowToast?.('error', 'Lỗi kết nối', msg);
    } finally {
      setIsSaving(false);
    }
  };

  const strengthColor =
    strength.score <= 1
      ? 'bg-rose-500'
      : strength.score === 2
      ? 'bg-amber-500'
      : strength.score === 3
      ? 'bg-sky-500'
      : 'bg-emerald-500';

  return (
    <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Key className="w-5 h-5 text-[#008689]" />
          <span className="text-xs font-bold text-slate-800">Đổi mật khẩu tài khoản</span>
        </div>
        {isGoogleOnly && (
          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-200">
            Tài khoản Google
          </span>
        )}
      </div>

      {isGoogleOnly && (
        <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 leading-relaxed">
          Tài khoản đăng nhập bằng Google nếu chưa đặt mật khẩu cục bộ có thể dùng mục Quên mật khẩu (OTP qua email) để thiết lập lần đầu.
        </p>
      )}

      <div className="space-y-2.5">
        <div className="space-y-1">
          <label className="block text-[11px] font-semibold text-slate-600">Mật khẩu hiện tại</label>
          <div className="relative">
            <input
              type={showCurrent ? 'text' : 'password'}
              data-testid="profile-security-current-password-input"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              autoComplete="current-password"
              placeholder="Nhập mật khẩu hiện tại"
              className="w-full px-3 py-2 pr-9 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-[#008689]"
            />
            <button
              type="button"
              data-testid="profile-security-current-password-toggle-btn"
              onClick={() => setShowCurrent((v) => !v)}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600 cursor-pointer"
              aria-label={showCurrent ? 'Ẩn mật khẩu hiện tại' : 'Hiện mật khẩu hiện tại'}
            >
              {showCurrent ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <div className="space-y-1">
            <label className="block text-[11px] font-semibold text-slate-600">Mật khẩu mới</label>
            <div className="relative">
              <input
                type={showNew ? 'text' : 'password'}
                data-testid="profile-security-new-password-input"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                autoComplete="new-password"
                placeholder="Ít nhất 8 ký tự mạnh"
                className="w-full px-3 py-2 pr-9 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-[#008689]"
              />
              <button
                type="button"
                data-testid="profile-security-new-password-toggle-btn"
                onClick={() => setShowNew((v) => !v)}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600 cursor-pointer"
                aria-label={showNew ? 'Ẩn mật khẩu mới' : 'Hiện mật khẩu mới'}
              >
                {showNew ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>

          <div className="space-y-1">
            <label className="block text-[11px] font-semibold text-slate-600">Xác nhận mật khẩu mới</label>
            <div className="relative">
              <input
                type={showConfirm ? 'text' : 'password'}
                data-testid="profile-security-confirm-password-input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                placeholder="Nhập lại mật khẩu mới"
                className="w-full px-3 py-2 pr-9 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-[#008689]"
              />
              <button
                type="button"
                data-testid="profile-security-confirm-password-toggle-btn"
                onClick={() => setShowConfirm((v) => !v)}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600 cursor-pointer"
                aria-label={showConfirm ? 'Ẩn xác nhận mật khẩu' : 'Hiện xác nhận mật khẩu'}
              >
                {showConfirm ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>
        </div>

        {newPassword.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex gap-1">
              {[1, 2, 3, 4].map((idx) => (
                <div
                  key={idx}
                  className={`h-1.5 flex-1 rounded-full transition-colors ${
                    strength.score >= idx ? strengthColor : 'bg-slate-200'
                  }`}
                />
              ))}
            </div>
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-[10px]">
              <span className={strength.checks.length ? 'text-emerald-600 font-semibold' : 'text-slate-400'}>
                • Tối thiểu 8 ký tự
              </span>
              <span className={strength.checks.upper ? 'text-emerald-600 font-semibold' : 'text-slate-400'}>
                • Chữ in hoa
              </span>
              <span className={strength.checks.digit ? 'text-emerald-600 font-semibold' : 'text-slate-400'}>
                • Chữ số
              </span>
              <span className={strength.checks.special ? 'text-emerald-600 font-semibold' : 'text-slate-400'}>
                • Ký tự đặc biệt
              </span>
            </div>
          </div>
        )}
      </div>

      {errorMsg && (
        <div className="flex items-start gap-2 text-[11px] text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
          <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
          <span>{errorMsg}</span>
        </div>
      )}
      {successMsg && (
        <div className="flex items-start gap-2 text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
          <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />
          <span>{successMsg}</span>
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200/60">
        <span className="text-[11px] text-slate-500 flex items-center gap-1">
          <ShieldCheck className="w-3.5 h-3.5 text-[#008689]" />
          <span>Tự động thu hồi phiên trên thiết bị khác</span>
        </span>
        <button
          type="button"
          data-testid="profile-security-change-password-btn"
          onClick={() => void handleSubmit()}
          disabled={isSaving}
          className="px-3.5 py-2 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006d70] shadow-2xs transition-all cursor-pointer disabled:opacity-50"
        >
          {isSaving ? 'Đang cập nhật...' : 'Cập nhật mật khẩu'}
        </button>
      </div>
    </div>
  );
};
