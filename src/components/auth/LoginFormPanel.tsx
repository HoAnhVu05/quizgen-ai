import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Clock,
  ExternalLink,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Send,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { AuthSeasonalCardWave } from './AuthShowcasePanel';
import { MAX_FAILED_ATTEMPTS } from './authHelpers';

const GoogleLogo: React.FC<{ className?: string }> = ({ className = 'w-5 h-5' }) => (
  <svg className={className} viewBox="0 0 24 24" aria-hidden="true">
    <path
      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      fill="#4285F4"
    />
    <path
      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      fill="#34A853"
    />
    <path
      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      fill="#FBBC05"
    />
    <path
      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      fill="#EA4335"
    />
  </svg>
);

export interface LoginFormPanelProps {
  email: string;
  setEmail: (v: string) => void;
  password: string;
  setPassword: (v: string) => void;
  showPassword: boolean;
  setShowPassword: (v: boolean) => void;
  rememberMe: boolean;
  setRememberMe: (v: boolean) => void;
  isLoading: boolean;
  isLocked: boolean;
  lockoutSeconds: number;
  failedAttempts: number;
  errors: { email?: string; password?: string; general?: string };
  setErrors: React.Dispatch<React.SetStateAction<{ email?: string; password?: string; general?: string }>>;
  lockedAccountReason: string;
  onOpenUnlockSupport: () => void;
  onOpenForgotPassword: () => void;
  onSubmit: (e: React.FormEvent) => void;
  googleLoading: boolean;
  googleError: string;
  googlePopupBlocked: boolean;
  activeGoogleClientId: string;
  onStartGoogleOAuth: () => void;
  onRedirectGoogleOAuth: () => void;
  onNavigateRegister: () => void;
}

export const LoginFormPanel: React.FC<LoginFormPanelProps> = ({
  email,
  setEmail,
  password,
  setPassword,
  showPassword,
  setShowPassword,
  rememberMe,
  setRememberMe,
  isLoading,
  isLocked,
  lockoutSeconds,
  failedAttempts,
  errors,
  setErrors,
  lockedAccountReason,
  onOpenUnlockSupport,
  onOpenForgotPassword,
  onSubmit,
  googleLoading,
  googleError,
  googlePopupBlocked,
  activeGoogleClientId,
  onStartGoogleOAuth,
  onRedirectGoogleOAuth,
  onNavigateRegister,
}) => {
  const { currentTheme, brandLogoUrl } = useTheme();

  return (
    <div
      className="relative overflow-hidden w-full h-full flex-1 flex flex-col justify-start lg:justify-between bg-white/90 backdrop-blur-md rounded-2xl border px-4 py-5 sm:p-7 space-y-4 sm:space-y-5 transition-all duration-500 [&>*:not([aria-hidden='true'])]:relative [&>*:not([aria-hidden='true'])]:z-10"
      style={{
        borderColor: `${currentTheme.colors.primary}30`,
        boxShadow: `0 12px 34px -14px ${currentTheme.colors.primary}35`,
      }}
    >
      <AuthSeasonalCardWave
        primaryColor={currentTheme.colors.primary}
        accentColor={currentTheme.colors.accent}
      />
      <div className="relative z-10 text-center pb-1 space-y-2.5">
        <div className="flex items-center justify-center gap-2.5">
          <img
            src={brandLogoUrl || '/logo.png'}
            alt="QuizGen AI Logo"
            className="w-11 h-11 object-contain shrink-0"
          />
          <span
            className="text-lg font-extrabold tracking-tight uppercase"
            style={{ color: currentTheme.colors.primary }}
          >
            QuizGen AI
          </span>
        </div>
        <div>
          <h2 className="text-base font-extrabold uppercase tracking-wide text-[#da1c2d]">
            Đăng nhập hệ thống
          </h2>
          <p className="text-[11px] text-slate-500 mt-1">
            Cổng xác thực tập trung tự động nhận diện Giảng viên &amp; Quản trị viên (2FA)
          </p>
        </div>
      </div>

      {/* Alerts */}
      {isLocked && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2.5">
          <Clock className="w-4 h-4 shrink-0 text-[#da1c2d] mt-0.5" />
          <div>
            <span className="font-bold text-[#da1c2d]">Tạm khóa đăng nhập: </span>
            Vui lòng thử lại sau <strong className="font-mono">{lockoutSeconds}s</strong>.
          </div>
        </div>
      )}

      {!isLocked && failedAttempts >= 3 && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
          <span>
            Đã nhập sai <strong>{failedAttempts}/{MAX_FAILED_ATTEMPTS}</strong> lần.
          </span>
        </div>
      )}

      {errors.general && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs space-y-2">
          <div className="flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-[#da1c2d] mt-0.5" />
            <span>{errors.general}</span>
          </div>
          {(isLocked || lockedAccountReason || /khóa|locked/i.test(errors.general)) && (
            <button
              type="button"
              data-testid="login-locked-support-btn"
              onClick={onOpenUnlockSupport}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-rose-300 text-[#da1c2d] hover:bg-rose-100 font-bold text-[11px] cursor-pointer shadow-sm"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Gửi hỗ trợ mở khóa tài khoản</span>
            </button>
          )}
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-4 lg:space-y-5" noValidate>
        {/* Email Field */}
        <div className="space-y-1.5">
          <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700">
            Email tài khoản
          </label>
          <div className="relative">
            <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              id="login-email"
              data-testid="login-email-input"
              type="email"
              disabled={isLocked || isLoading}
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                setErrors((p) => ({ ...p, email: undefined, general: undefined }));
              }}
              placeholder="giangvien@truong.edu.vn"
              style={{
                backgroundColor: `${currentTheme.colors.primary}12`,
                borderColor: errors.email ? '#da1c2d' : `${currentTheme.colors.primary}33`,
              }}
              className="w-full border rounded-xl pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white focus:ring-2 focus:ring-slate-900/10"
            />
          </div>
          {errors.email && (
            <p className="text-[11px] text-[#da1c2d] font-medium">{errors.email}</p>
          )}
        </div>

        {/* Password Field */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <label htmlFor="login-password" className="text-xs font-semibold text-slate-700">
              Mật khẩu
            </label>
            <button
              id="forgot-password-trigger"
              data-testid="login-forgot-password-btn"
              type="button"
              onClick={onOpenForgotPassword}
              style={{ color: currentTheme.colors.primary }}
              className="text-xs hover:underline font-medium"
            >
              Quên mật khẩu?
            </button>
          </div>
          <div className="relative">
            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              id="login-password"
              data-testid="login-password-input"
              type={showPassword ? 'text' : 'password'}
              disabled={isLocked || isLoading}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setErrors((p) => ({ ...p, password: undefined, general: undefined }));
              }}
              placeholder="••••••••"
              style={{
                backgroundColor: `${currentTheme.colors.primary}12`,
                borderColor: errors.password ? '#da1c2d' : `${currentTheme.colors.primary}33`,
              }}
              className="w-full border rounded-xl pl-10 pr-10 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white focus:ring-2 focus:ring-slate-900/10"
            />
            <button
              type="button"
              data-testid="login-toggle-password-btn"
              disabled={isLocked}
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>
          {errors.password && (
            <p className="text-[11px] text-[#da1c2d] font-medium">{errors.password}</p>
          )}
        </div>

        {/* Remember Session */}
        <div className="flex items-center justify-between text-xs text-slate-600">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              data-testid="login-remember-checkbox"
              type="checkbox"
              checked={rememberMe}
              disabled={isLocked}
              onChange={(e) => setRememberMe(e.target.checked)}
              style={{ accentColor: currentTheme.colors.primary }}
              className="w-4 h-4 rounded border-slate-300 cursor-pointer"
            />
            <span>Ghi nhớ đăng nhập</span>
          </label>
        </div>

        {/* Submit Button */}
        <button
          id="login-submit-btn"
          data-testid="login-submit-btn"
          type="submit"
          disabled={isLoading || isLocked}
          style={{ backgroundColor: currentTheme.colors.primary }}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white hover:brightness-95 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
        >
          {isLoading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Đang đăng nhập...</span>
            </>
          ) : isLocked ? (
            <span>Tạm khóa ({lockoutSeconds}s)</span>
          ) : (
            <>
              <span>Đăng nhập</span>
              <ArrowRight className="w-4 h-4" />
            </>
          )}
        </button>
      </form>

      {/* Divider */}
      <div className="flex items-center gap-3">
        <div className="flex-1 h-px bg-slate-200" />
        <span className="text-[11px] text-slate-400 font-medium">hoặc</span>
        <div className="flex-1 h-px bg-slate-200" />
      </div>

      {/* Clean Google Sign-In */}
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <button
            id="google-oauth-btn"
            data-testid="login-google-oauth-btn"
            type="button"
            disabled={isLocked || isLoading || googleLoading}
            onClick={onStartGoogleOAuth}
            className="flex-1 py-2.5 px-4 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 hover:border-slate-300 text-slate-700 transition-colors flex items-center justify-center gap-2.5 disabled:opacity-50"
          >
            {googleLoading ? (
              <span className="w-4 h-4 rounded-full border-2 border-[#008689] border-t-transparent animate-spin" />
            ) : (
              <GoogleLogo className="w-4 h-4" />
            )}
            <span className="text-xs font-semibold text-slate-700">
              {googleLoading ? 'Đang kết nối Google...' : 'Đăng nhập với Google'}
            </span>
          </button>
        </div>

        {googleError && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-[#da1c2d] space-y-1.5">
            <div className="flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-[#da1c2d] shrink-0 mt-0.5" />
              <span>{googleError}</span>
            </div>
            {(googlePopupBlocked || activeGoogleClientId) && (
              <button
                type="button"
                data-testid="login-google-redirect-btn"
                onClick={onRedirectGoogleOAuth}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#008689] hover:underline"
              >
                <span>Mở trang đăng nhập Google</span>
                <ExternalLink className="w-3 h-3" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Register Link */}
      <div className="text-center text-xs text-slate-500 pt-2 border-t border-slate-100">
        Chưa có tài khoản?{' '}
        <button
          type="button"
          id="go-to-register-btn"
          data-testid="login-go-register-btn"
          onClick={onNavigateRegister}
          style={{ color: currentTheme.colors.primary }}
          className="font-bold hover:underline"
        >
          Đăng ký tài khoản
        </button>
      </div>
    </div>
  );
};
