import React, { useState } from 'react';
import {
  X,
  KeyRound,
  Eye,
  EyeOff,
  Sparkles,
  LogOut,
  ShieldCheck,
  Check,
  Copy,
  AlertTriangle,
  Loader2,
} from 'lucide-react';
import { UserProfile } from '../../types';
import { UserAvatar } from '../common/UserAvatar';

export interface ResetPasswordPayload {
  userId: string;
  userEmail: string;
  newPassword: string;
  revokeOtherSessions: boolean;
}

export interface AdminResetPasswordModalProps {
  user: UserProfile;
  currentUser: UserProfile | null;
  isOpen: boolean;
  onClose: () => void;
  onResetPassword: (payload: ResetPasswordPayload) => Promise<void>;
}

export const AdminResetPasswordModal: React.FC<AdminResetPasswordModalProps> = ({
  user,
  currentUser,
  isOpen,
  onClose,
  onResetPassword,
}) => {
  const [newPassword, setNewPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [revokeOtherSessions, setRevokeOtherSessions] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [copied, setCopied] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  if (!isOpen) return null;

  const isSelf =
    currentUser &&
    (currentUser.id === user.id ||
      currentUser.email?.toLowerCase() === user.email?.toLowerCase());

  // Sinh mật khẩu ngẫu nhiên an toàn bằng Web Crypto CSPRNG
  const generateRandomPassword = () => {
    const chars = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%';
    const randomInts = new Uint32Array(4);
    window.crypto.getRandomValues(randomInts);
    let randomSuffix = '';
    for (let i = 0; i < randomInts.length; i++) {
      randomSuffix += chars.charAt(randomInts[i] % chars.length);
    }
    const generated = `UTH@2026#${randomSuffix}`;
    setNewPassword(generated);
    setShowPassword(true);
    setValidationError(null);

    // Tự động copy vào clipboard
    if (navigator.clipboard) {
      void navigator.clipboard.writeText(generated).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2500);
      }).catch(() => {});
    }
  };

  const handleCopy = () => {
    if (!newPassword) return;
    if (navigator.clipboard) {
      void navigator.clipboard.writeText(newPassword).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2500);
      }).catch(() => {});
    }
  };

  // Tính toán độ mạnh mật khẩu
  const getPasswordStrength = (pwd: string) => {
    if (!pwd) return { label: 'Chưa nhập', color: 'bg-slate-200', text: 'text-slate-400', percent: 0 };
    if (pwd.length < 6) return { label: 'Quá ngắn (≥ 6 ký tự)', color: 'bg-rose-500', text: 'text-rose-600', percent: 25 };
    let score = 0;
    if (pwd.length >= 8) score += 1;
    if (/[A-Z]/.test(pwd)) score += 1;
    if (/[0-9]/.test(pwd)) score += 1;
    if (/[^A-Za-z0-9]/.test(pwd)) score += 1;

    if (score <= 1) return { label: 'Yếu', color: 'bg-amber-500', text: 'text-amber-600', percent: 50 };
    if (score === 2 || score === 3) return { label: 'Trung bình', color: 'bg-blue-500', text: 'text-blue-600', percent: 75 };
    return { label: 'Rất mạnh', color: 'bg-emerald-500', text: 'text-emerald-600', percent: 100 };
  };

  const strength = getPasswordStrength(newPassword);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPassword || newPassword.trim().length < 6) {
      setValidationError('Mật khẩu mới phải có tối thiểu 6 ký tự.');
      return;
    }

    setValidationError(null);
    setIsSubmitting(true);
    try {
      await onResetPassword({
        userId: user.id || user.email,
        userEmail: user.email,
        newPassword: newPassword.trim(),
        revokeOtherSessions,
      });
      onClose();
    } catch (err: any) {
      setValidationError(err?.message || 'Có lỗi xảy ra khi đặt lại mật khẩu.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-200">
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 bg-gradient-to-r from-teal-50/70 via-white to-slate-50">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-teal-600 text-white shadow-md shadow-teal-600/20">
              <KeyRound className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Đặt lại mật khẩu tài khoản
              </h3>
              <p className="text-xs text-slate-500">
                {isSelf
                  ? 'Cập nhật mật khẩu quản trị viên cho chính tài khoản của bạn'
                  : `Tùy biến mật khẩu truy cập cho ${user.fullName || user.email}`}
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-reset-pwd-close-btn"
            onClick={onClose}
            disabled={isSubmitting}
            className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Form */}
        <form onSubmit={handleSubmit} className="p-6 space-y-5 overflow-y-auto">
          {/* Target User Info Card */}
          <div className={`p-3.5 rounded-xl border flex items-center gap-3.5 ${
            isSelf
              ? 'bg-amber-50/60 border-amber-200'
              : 'bg-slate-50 border-slate-200/80'
          }`}>
            <UserAvatar
              avatarUrl={user.avatarUrl}
              name={user.fullName}
              email={user.email}
              size="md"
              className="ring-2 ring-white shadow-sm"
            />
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-sm font-bold text-slate-800 truncate">
                  {user.fullName || 'Chưa cập nhật tên'}
                </p>
                {isSelf && (
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-200 text-amber-900 border border-amber-300">
                    Tài khoản của bạn
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 font-mono truncate">{user.email}</p>
              <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-600">
                <span className="font-medium text-teal-700 bg-teal-50 px-2 py-0.5 rounded border border-teal-200">
                  {user.role === 'admin'
                    ? 'Quản trị viên'
                    : user.role === 'head_of_department'
                    ? 'Trưởng bộ môn'
                    : 'Giảng viên'}
                </span>
                <span className="text-slate-400">•</span>
                <span className="truncate">{user.department || 'Khoa Công nghệ Thông tin'}</span>
              </div>
            </div>
          </div>

          {/* New Password Input */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                <span>Mật khẩu mới</span>
                <span className="text-rose-500">*</span>
              </label>

              <button
                type="button"
                data-testid="admin-reset-pwd-generate-btn"
                onClick={generateRandomPassword}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-teal-700 bg-teal-50 hover:bg-teal-100 rounded-lg border border-teal-200 transition-colors cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                <span>Tạo ngẫu nhiên</span>
              </button>
            </div>

            <div className="relative">
              <input
                type={showPassword ? 'text' : 'password'}
                data-testid="admin-reset-pwd-input"
                value={newPassword}
                onChange={(e) => {
                  setNewPassword(e.target.value);
                  setValidationError(null);
                }}
                placeholder="Nhập mật khẩu mới (tối thiểu 6 ký tự)..."
                disabled={isSubmitting}
                className="w-full px-3.5 py-2.5 pr-20 text-sm font-mono bg-white border border-slate-300 rounded-xl focus:ring-2 focus:ring-teal-500 focus:border-teal-500 transition-all text-slate-800 placeholder-slate-400 shadow-sm"
                autoFocus
              />

              <div className="absolute right-2 top-1/2 -translate-y-1/2 flex items-center gap-1">
                {newPassword && (
                  <button
                    type="button"
                    data-testid="admin-reset-pwd-copy-btn"
                    onClick={handleCopy}
                    title="Sao chép mật khẩu"
                    className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition-colors cursor-pointer"
                  >
                    {copied ? (
                      <Check className="w-4 h-4 text-emerald-600" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                  </button>
                )}
                <button
                  type="button"
                  data-testid="admin-reset-pwd-toggle-visibility-btn"
                  onClick={() => setShowPassword(!showPassword)}
                  title={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                  className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition-colors cursor-pointer"
                >
                  {showPassword ? (
                    <EyeOff className="w-4 h-4" />
                  ) : (
                    <Eye className="w-4 h-4" />
                  )}
                </button>
              </div>
            </div>

            {/* Strength Bar */}
            {newPassword && (
              <div className="space-y-1 pt-1">
                <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${strength.color}`}
                    style={{ width: `${strength.percent}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-500">Độ an toàn:</span>
                  <span className={`font-semibold ${strength.text}`}>{strength.label}</span>
                </div>
              </div>
            )}

            {copied && (
              <p className="text-[11px] text-emerald-600 flex items-center gap-1 font-medium">
                <Check className="w-3.5 h-3.5" />
                Đã sao chép mật khẩu vào bộ nhớ tạm!
              </p>
            )}
          </div>

          {/* Option: Revoke other sessions (Đăng xuất khỏi các thiết bị khác) */}
          <div className="p-3.5 rounded-xl border border-teal-100 bg-teal-50/40 space-y-2">
            <label className="flex items-start gap-3 cursor-pointer select-none">
              <input
                type="checkbox"
                data-testid="admin-reset-pwd-revoke-sessions-checkbox"
                checked={revokeOtherSessions}
                onChange={(e) => setRevokeOtherSessions(e.target.checked)}
                disabled={isSubmitting}
                className="mt-0.5 w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500 cursor-pointer"
              />
              <div className="flex-1 text-xs">
                <span className="font-bold text-slate-800 flex items-center gap-1.5">
                  <LogOut className="w-3.5 h-3.5 text-teal-600" />
                  Đăng xuất tài khoản khỏi tất cả các thiết bị khác
                </span>
                <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">
                  {isSelf
                    ? 'Thu hồi toàn bộ phiên đăng nhập trên các thiết bị khác (máy tính phòng thi, điện thoại). Phiên hiện tại trên máy này vẫn duy trì an toàn.'
                    : 'Buộc đăng xuất tài khoản này trên tất cả các trình duyệt và thiết bị đã đăng nhập trước đó để bảo vệ an toàn thông tin.'}
                </p>
              </div>
            </label>
          </div>

          {/* Validation Error Message */}
          {validationError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
              <span>{validationError}</span>
            </div>
          )}

          {/* Actions Footer */}
          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              data-testid="admin-reset-pwd-cancel-btn"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl transition-colors cursor-pointer"
            >
              Hủy bỏ
            </button>
            <button
              type="submit"
              data-testid="admin-reset-pwd-submit-btn"
              disabled={isSubmitting || !newPassword}
              className="inline-flex items-center gap-2 px-5 py-2 text-xs font-bold text-white bg-gradient-to-r from-teal-600 to-[#008689] hover:from-teal-700 hover:to-teal-800 rounded-xl shadow-md shadow-teal-600/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Đang lưu...</span>
                </>
              ) : (
                <>
                  <ShieldCheck className="w-4 h-4" />
                  <span>Lưu mật khẩu mới</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
