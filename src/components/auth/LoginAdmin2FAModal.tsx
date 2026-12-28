import React from 'react';
import { AlertTriangle, CheckCircle2, Mail, Send, ShieldCheck, X } from 'lucide-react';
import { UserProfile } from '../../types';

export interface LoginAdmin2FAModalProps {
  show: boolean;
  pendingAdminUser: UserProfile | null;
  admin2FAPersonalEmail: string;
  setAdmin2FAPersonalEmail: (v: string) => void;
  admin2FAStep: 'email' | 'otp';
  setAdmin2FAStep: (v: 'email' | 'otp') => void;
  admin2FAPin: string;
  setAdmin2FAPin: (v: string) => void;
  admin2FAError: string;
  setAdmin2FAError: (v: string) => void;
  admin2FAInfo: string;
  setAdmin2FAInfo: (v: string) => void;
  admin2FAFailedCount: number;
  admin2FASendingOtp: boolean;
  admin2FAVerifying: boolean;
  admin2FAResendTimer: number;
  onClose: () => void;
  onSendOtp: (e?: React.FormEvent) => void;
  onVerifyOtp: (e: React.FormEvent) => void;
}

export const LoginAdmin2FAModal: React.FC<LoginAdmin2FAModalProps> = ({
  show,
  pendingAdminUser,
  admin2FAPersonalEmail,
  setAdmin2FAPersonalEmail,
  admin2FAStep,
  setAdmin2FAStep,
  admin2FAPin,
  setAdmin2FAPin,
  admin2FAError,
  setAdmin2FAError,
  admin2FAInfo,
  setAdmin2FAInfo,
  admin2FAFailedCount,
  admin2FASendingOtp,
  admin2FAVerifying,
  admin2FAResendTimer,
  onClose,
  onSendOtp,
  onVerifyOtp,
}) => {
  if (!show || !pendingAdminUser) return null;

  return (
    <div className="fixed inset-0 z-[110] flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
      <div className="relative w-full max-w-md rounded-2xl border-2 border-[#008689] bg-white p-6 shadow-2xl space-y-4">
        <button
          type="button"
          data-testid="login-2fa-close-btn"
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-700 p-1.5 rounded-lg hover:bg-slate-100 transition-colors"
          title="Hủy đăng nhập Admin"
        >
          <X className="w-4 h-4" />
        </button>

        <div className="flex items-center gap-3 pr-6">
          <div className="w-11 h-11 rounded-xl bg-rose-50 border border-rose-200 flex items-center justify-center text-[#da1c2d] shrink-0">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <span className="inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-rose-50 text-[#da1c2d] border border-rose-200 mb-0.5">
              Khiên Bảo Mật Kép (2FA Email OTP)
            </span>
            <h3 className="text-base font-extrabold text-slate-900">
              Xác thực Quản trị viên Cấp 2
            </h3>
          </div>
        </div>

        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600 space-y-1">
          <p>
            Tài khoản quản trị: <strong className="text-slate-900">{pendingAdminUser.email}</strong>
          </p>
          <p>
            {admin2FAStep === 'email'
              ? 'Nhập email cá nhân của bạn để hệ thống gửi mã xác thực OTP 6 chữ số bảo mật.'
              : `Vui lòng nhập mã OTP 6 chữ số đã được gửi tới email cá nhân ${admin2FAPersonalEmail}.`}
          </p>
        </div>

        {admin2FAInfo && (
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 mt-0.5" />
            <span>{admin2FAInfo}</span>
          </div>
        )}

        {admin2FAError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-[#da1c2d] mt-0.5" />
            <span>{admin2FAError}</span>
          </div>
        )}

        {admin2FAStep === 'email' ? (
          <form onSubmit={onSendOtp} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label className="text-[11px] font-bold text-slate-700 uppercase">
                Email cá nhân của Admin nhận OTP
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  data-testid="login-2fa-personal-email-input"
                  type="email"
                  autoFocus
                  value={admin2FAPersonalEmail}
                  onChange={(e) => {
                    setAdmin2FAPersonalEmail(e.target.value);
                    setAdmin2FAError('');
                  }}
                  placeholder="email.canhan@gmail.com"
                  className="w-full bg-slate-50 border-2 border-slate-200 rounded-xl pl-10 pr-4 py-2.5 text-xs text-slate-900 outline-none focus:bg-white focus:border-[#008689]"
                />
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                data-testid="login-2fa-email-cancel-btn"
                onClick={onClose}
                className="px-4 py-2.5 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
              >
                Hủy bỏ
              </button>
              <button
                type="submit"
                data-testid="login-2fa-send-otp-btn"
                disabled={admin2FASendingOtp}
                className="flex-1 py-2.5 px-4 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#006d70] transition-colors flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
              >
                <Send className="w-4 h-4" />
                <span>{admin2FASendingOtp ? 'Đang gửi OTP...' : 'Gửi mã OTP về Email'}</span>
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={onVerifyOtp} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-slate-700 uppercase">
                  Mã OTP 6 chữ số từ Email
                </label>
                <span className="text-[11px] text-slate-400">
                  Số lần thử: {admin2FAFailedCount}/3
                </span>
              </div>
              <input
                data-testid="login-2fa-pin-input"
                type="text"
                inputMode="numeric"
                autoFocus
                maxLength={6}
                value={admin2FAPin}
                onChange={(e) => {
                  setAdmin2FAPin(e.target.value.replace(/\D/g, ''));
                  setAdmin2FAError('');
                }}
                placeholder="• • • • • •"
                className="w-full bg-slate-50 border-2 border-slate-200 rounded-xl px-4 py-3 text-center text-lg font-mono font-bold tracking-[0.5em] text-slate-900 outline-none focus:bg-white focus:border-[#008689]"
              />
              <div className="flex items-center justify-between text-[11px] pt-1">
                <button
                  type="button"
                  data-testid="login-2fa-change-email-btn"
                  onClick={() => {
                    setAdmin2FAStep('email');
                    setAdmin2FAError('');
                    setAdmin2FAInfo('');
                  }}
                  className="text-slate-500 hover:text-slate-800 underline"
                >
                  Đổi email cá nhân
                </button>
                <button
                  type="button"
                  data-testid="login-2fa-resend-otp-btn"
                  disabled={admin2FAResendTimer > 0 || admin2FASendingOtp}
                  onClick={() => onSendOtp()}
                  className="text-[#008689] font-semibold hover:underline disabled:opacity-50"
                >
                  {admin2FAResendTimer > 0 ? `Gửi lại (${admin2FAResendTimer}s)` : 'Gửi lại mã OTP'}
                </button>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                data-testid="login-2fa-cancel-btn"
                onClick={onClose}
                className="px-4 py-2.5 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
              >
                Hủy bỏ
              </button>
              <button
                type="submit"
                data-testid="login-2fa-submit-btn"
                disabled={admin2FAVerifying}
                className="flex-1 py-2.5 px-4 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#006d70] transition-colors flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>{admin2FAVerifying ? 'Đang xác minh...' : 'Xác minh OTP & Mở Cổng Admin'}</span>
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
