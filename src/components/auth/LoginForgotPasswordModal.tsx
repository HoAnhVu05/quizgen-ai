import React from 'react';
import { AlertCircle, CheckCircle2, Eye, EyeOff, KeyRound, Mail, Send, X } from 'lucide-react';
import { evaluatePasswordCriteria, PASSWORD_CRITERIA_LABELS } from '../../utils/passwordValidation';

export interface LoginForgotPasswordModalProps {
  show: boolean;
  forgotStep: 1 | 2 | 3;
  setForgotStep: (step: 1 | 2 | 3) => void;
  forgotEmail: string;
  setForgotEmail: (v: string) => void;
  forgotOtp: string;
  setForgotOtp: (v: string) => void;
  forgotNewPass: string;
  setForgotNewPass: (v: string) => void;
  forgotConfirmPass: string;
  setForgotConfirmPass: (v: string) => void;
  showForgotNewPass: boolean;
  setShowForgotNewPass: (v: boolean) => void;
  forgotError: string;
  setForgotError: (v: string) => void;
  forgotLoading: boolean;
  isResendingOtp: boolean;
  isSubmittingReset: boolean;
  forgotResendTimer: number;
  onClose: () => void;
  onRequestResetOtp: (e: React.FormEvent) => void;
  onConfirmResetPassword: (e: React.FormEvent) => void;
}

export const LoginForgotPasswordModal: React.FC<LoginForgotPasswordModalProps> = ({
  show,
  forgotStep,
  setForgotStep,
  forgotEmail,
  setForgotEmail,
  forgotOtp,
  setForgotOtp,
  forgotNewPass,
  setForgotNewPass,
  forgotConfirmPass,
  setForgotConfirmPass,
  showForgotNewPass,
  setShowForgotNewPass,
  forgotError,
  setForgotError,
  forgotLoading,
  isResendingOtp,
  isSubmittingReset,
  forgotResendTimer,
  onClose,
  onRequestResetOtp,
  onConfirmResetPassword,
}) => {
  if (!show) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
      <div className="relative w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl space-y-4 animate-slideUp">
        <button
          type="button"
          data-testid="login-forgot-close-btn"
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-700 p-1.5 rounded-lg hover:bg-slate-100 transition-colors"
          title="Đóng"
        >
          <X className="w-4 h-4" />
        </button>

        <div className="space-y-1 pr-6">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-[#e0f7fa] border border-[#008689]/25 flex items-center justify-center text-[#008689] shrink-0">
              <KeyRound className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Khôi phục Mật khẩu Khảo thí
              </h3>
              <p className="text-[11px] text-slate-500">
                {forgotStep === 1 && 'Bước 1/2: Nhập email học thuật để nhận mã xác minh OTP'}
                {forgotStep === 2 && 'Bước 2/2: Nhập mã xác minh OTP và thiết lập mật khẩu mới'}
                {forgotStep === 3 && 'Hoàn tất đặt lại mật khẩu an toàn'}
              </p>
            </div>
          </div>
        </div>

        {forgotError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-[#da1c2d] mt-0.5" />
            <span>{forgotError}</span>
          </div>
        )}

        {/* BƯỚC 1: NHẬP EMAIL HỌC THUẬT */}
        {forgotStep === 1 && (
          <form onSubmit={onRequestResetOtp} className="space-y-3" noValidate>
            <div className="space-y-1.5">
              <label className="text-[11px] font-bold text-slate-700 uppercase tracking-wide">
                Email công tác đã đăng ký
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  data-testid="login-forgot-email-input"
                  type="email"
                  value={forgotEmail}
                  disabled={forgotLoading}
                  onChange={(e) => {
                    setForgotEmail(e.target.value);
                    setForgotError('');
                  }}
                  placeholder="giangvien@truong.edu.vn"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-10 pr-4 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20"
                />
              </div>
            </div>

            <button
              type="submit"
              data-testid="login-forgot-send-otp-btn"
              disabled={forgotLoading}
              className="w-full py-2.5 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#1d999d] transition-all flex items-center justify-center gap-2 shadow-md shadow-[#008689]/20 disabled:opacity-50"
            >
              {forgotLoading ? (
                <>
                  <div className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Đang kiểm tra email...</span>
                </>
              ) : (
                <>
                  <Send className="w-3.5 h-3.5" />
                  <span>Gửi mã xác minh OTP</span>
                </>
              )}
            </button>
          </form>
        )}

        {/* BƯỚC 2: NHẬP MÃ OTP & MẬT KHẨU MỚI */}
        {forgotStep === 2 && (
          <form onSubmit={onConfirmResetPassword} className="space-y-3" noValidate>
            <div className="p-3 rounded-xl bg-[#e0f7fa]/60 border border-[#008689]/25 text-xs text-slate-700 space-y-1.5">
              <div className="flex items-start gap-2">
                <Mail className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
                <div>
                  <p>
                    Mã xác minh 6 chữ số đã được gửi tự động từ <strong className="text-[#008689]">quizgen.ai.team@gmail.com</strong> tới <strong className="text-slate-900">{forgotEmail}</strong>.
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Vui lòng kiểm tra Hộp thư đến (hoặc thư mục Spam/Quảng cáo). Mã có hiệu lực trong 5 phút.
                  </p>
                </div>
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-slate-700 uppercase">Mã xác minh OTP (6 chữ số)</label>
                <button
                  type="button"
                  data-testid="login-forgot-resend-otp-btn"
                  disabled={forgotResendTimer > 0 || isResendingOtp || isSubmittingReset}
                  onClick={onRequestResetOtp}
                  className="text-[11px] font-semibold text-[#008689] hover:text-[#006062] disabled:text-slate-400 disabled:cursor-not-allowed transition-colors flex items-center gap-1 cursor-pointer"
                >
                  {isResendingOtp && <div className="w-2.5 h-2.5 border-2 border-[#008689]/30 border-t-[#008689] rounded-full animate-spin" />}
                  <span>{forgotResendTimer > 0 ? `Gửi lại sau (${forgotResendTimer}s)` : 'Gửi lại mã OTP'}</span>
                </button>
              </div>
              <input
                data-testid="login-forgot-otp-input"
                name="otp-code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={forgotOtp}
                disabled={isSubmittingReset}
                onChange={(e) => {
                  setForgotOtp(e.target.value.replace(/\D/g, ''));
                  setForgotError('');
                }}
                placeholder="••••••"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-base text-center font-mono tracking-[0.3em] font-bold text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20"
              />
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-bold text-slate-700 uppercase">Mật khẩu mới (tối thiểu 8 ký tự)</label>
              <div className="relative">
                <input
                  data-testid="login-forgot-newpass-input"
                  name="new-password"
                  type={showForgotNewPass ? 'text' : 'password'}
                  autoComplete="new-password"
                  value={forgotNewPass}
                  disabled={isSubmittingReset}
                  onChange={(e) => {
                    setForgotNewPass(e.target.value);
                    setForgotError('');
                  }}
                  placeholder="Nhập mật khẩu mới"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 pr-10 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20"
                />
                <button
                  type="button"
                  data-testid="login-forgot-toggle-pass-btn"
                  onClick={() => setShowForgotNewPass(!showForgotNewPass)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                >
                  {showForgotNewPass ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
              {(() => {
                const criteria = evaluatePasswordCriteria(forgotNewPass);
                return (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    {PASSWORD_CRITERIA_LABELS.map((item) => {
                      const ok = criteria[item.key];
                      return (
                        <span
                          key={item.key}
                          className={`px-2 py-0.5 rounded-md text-[10px] font-medium border transition-colors ${
                            ok
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-slate-50 text-slate-400 border-slate-200'
                          }`}
                        >
                          {ok ? '✓ ' : ''}
                          {item.label}
                        </span>
                      );
                    })}
                  </div>
                );
              })()}
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-bold text-slate-700 uppercase">Xác nhận lại mật khẩu mới</label>
              <input
                data-testid="login-forgot-confirmpass-input"
                name="confirm-new-password"
                type={showForgotNewPass ? 'text' : 'password'}
                autoComplete="new-password"
                value={forgotConfirmPass}
                disabled={isSubmittingReset}
                onChange={(e) => {
                  setForgotConfirmPass(e.target.value);
                  setForgotError('');
                }}
                placeholder="Nhập lại mật khẩu mới"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20"
              />
            </div>

            <div className="flex items-center gap-2 pt-1">
              <button
                type="button"
                data-testid="login-forgot-back-btn"
                onClick={() => {
                  setForgotStep(1);
                  setForgotError('');
                }}
                className="px-3 py-2.5 rounded-xl text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 transition-colors"
              >
                Quay lại
              </button>
              <button
                type="submit"
                data-testid="login-forgot-confirm-btn"
                disabled={isSubmittingReset}
                className="flex-1 py-2.5 rounded-xl font-bold text-xs text-white bg-emerald-600 hover:bg-emerald-500 transition-all flex items-center justify-center gap-2 shadow-md shadow-emerald-600/20 disabled:opacity-50 cursor-pointer"
              >
                {isSubmittingReset ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Đang lưu mật khẩu...</span>
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Xác nhận đặt lại mật khẩu</span>
                  </>
                )}
              </button>
            </div>
          </form>
        )}

        {/* BƯỚC 3: HOÀN TẤT */}
        {forgotStep === 3 && (
          <div className="space-y-4 text-center py-2">
            <div className="w-12 h-12 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-600 flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-6 h-6" />
            </div>
            <div className="space-y-1">
              <h4 className="text-sm font-bold text-slate-900">Đặt lại mật khẩu thành công!</h4>
              <p className="text-xs text-slate-500">
                Mật khẩu mới cho tài khoản <span className="text-slate-900 font-mono font-semibold">{forgotEmail}</span> đã được cập nhật.
              </p>
            </div>
            <button
              type="button"
              data-testid="login-forgot-done-btn"
              onClick={onClose}
              className="w-full py-2.5 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#1d999d] transition-colors shadow-md shadow-[#008689]/20"
            >
              Đăng nhập bằng mật khẩu mới ngay
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
