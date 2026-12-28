import React, { useEffect, useState } from 'react';
import { ArrowRight, Eye, EyeOff, Info, Lock, Mail, User } from 'lucide-react';
import { API_BASE } from '../../services/apiClient';
import { PASSWORD_CRITERIA_LABELS, PasswordCriteriaResult } from '../../utils/passwordValidation';
import { FormErrors, RegisterForm } from './registerHelpers';

interface LinkedInstitution {
  domain: string;
  name: string;
  moodleUrl: string;
}

export interface RegisterStep1FormProps {
  form: RegisterForm;
  setField: (field: keyof RegisterForm, value: any) => void;
  errors: FormErrors;
  primaryColor: string;
  showPassword: boolean;
  setShowPassword: (v: boolean) => void;
  showConfirmPassword: boolean;
  setShowConfirmPassword: (v: boolean) => void;
  passwordCriteria: PasswordCriteriaResult;
  agreedToTerms: boolean;
  setAgreedToTerms: (v: boolean) => void;
  allowRegistration: boolean;
  isLoading: boolean;
  isPasswordSecure: boolean;
  onSubmit: (e: React.FormEvent) => void;
}

export const RegisterStep1Form: React.FC<RegisterStep1FormProps> = ({
  form,
  setField,
  errors,
  primaryColor,
  showPassword,
  setShowPassword,
  showConfirmPassword,
  setShowConfirmPassword,
  passwordCriteria,
  agreedToTerms,
  setAgreedToTerms,
  allowRegistration,
  isLoading,
  isPasswordSecure,
  onSubmit,
}) => {
  const [institutions, setInstitutions] = useState<LinkedInstitution[]>([]);
  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/auth/moodle-institutions`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (active && Array.isArray(d?.institutions)) setInstitutions(d.institutions);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  const emailDomain = form.email.includes('@') ? form.email.split('@').pop()!.trim().toLowerCase() : '';
  const matchedInst = emailDomain ? institutions.find((i) => i.domain.toLowerCase() === emailDomain) : undefined;

  return (
  <form
    onSubmit={onSubmit}
    style={
      {
        '--auth-input-bg': `${primaryColor}12`,
        '--auth-input-border': `${primaryColor}33`,
      } as React.CSSProperties
    }
    className="space-y-3.5 [&_input:not([type='checkbox'])]:bg-[var(--auth-input-bg)] [&_select]:bg-[var(--auth-input-bg)]"
    noValidate
  >
    {/* 1. Họ và tên */}
    <div className="space-y-1">
      <label className="text-xs font-semibold text-slate-700">Họ và tên</label>
      <div className="relative">
        <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          data-testid="register-fullname-input"
          type="text"
          value={form.fullName}
          onChange={(e) => setField('fullName', e.target.value)}
          placeholder="Nguyễn Văn An"
          className={`w-full bg-slate-50 border rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
            errors.fullName ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
          }`}
        />
      </div>
      {errors.fullName && (
        <p className="text-[11px] text-[#da1c2d]">{errors.fullName}</p>
      )}
    </div>

    {/* 2. Email */}
    <div className="space-y-1">
      <label className="text-xs font-semibold text-slate-700">Email tài khoản</label>
      <div className="relative">
        <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          data-testid="register-email-input"
          type="email"
          value={form.email}
          onChange={(e) => setField('email', e.target.value)}
          placeholder="ten@gmail.com hoặc email@truong.edu.vn"
          className={`w-full bg-slate-50 border rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
            errors.email ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
          }`}
        />
      </div>
      {errors.email && (
        <p className="text-[11px] text-[#da1c2d]">{errors.email}</p>
      )}
      {matchedInst && (
        <div
          data-testid="register-moodle-hint-banner"
          className="mt-1.5 p-2.5 rounded-xl bg-teal-50 border border-teal-200 text-[11px] text-teal-900 flex items-start gap-2 leading-snug"
        >
          <Info className="w-3.5 h-3.5 text-[#008689] shrink-0 mt-0.5" />
          <span>
            Trường của bạn đã liên kết QuizGen AI — Thầy/Cô có thể quay lại trang Đăng nhập và dùng luôn tài khoản{' '}
            <strong>{matchedInst.name}</strong> mà không cần đăng ký mới.
          </span>
        </div>
      )}
    </div>

    {/* 5. Mật khẩu & Xác nhận */}
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
      <div className="space-y-1">
        <label className="text-xs font-semibold text-slate-700">Mật khẩu</label>
        <div className="relative">
          <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            data-testid="register-password-input"
            type={showPassword ? 'text' : 'password'}
            value={form.password}
            onChange={(e) => setField('password', e.target.value)}
            placeholder="Tối thiểu 8 ký tự"
            className={`w-full bg-slate-50 border rounded-xl pl-9 pr-9 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
              errors.password ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
            }`}
          />
          <button
            type="button"
            data-testid="register-toggle-password-btn"
            onClick={() => setShowPassword(!showPassword)}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
          >
            {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      <div className="space-y-1">
        <label className="text-xs font-semibold text-slate-700">Xác nhận mật khẩu</label>
        <div className="relative">
          <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            data-testid="register-confirm-password-input"
            type={showConfirmPassword ? 'text' : 'password'}
            value={form.confirmPassword}
            onChange={(e) => setField('confirmPassword', e.target.value)}
            placeholder="Nhập lại mật khẩu"
            className={`w-full bg-slate-50 border rounded-xl pl-9 pr-9 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
              errors.confirmPassword
                ? 'border-[#da1c2d]'
                : form.confirmPassword && form.password === form.confirmPassword
                ? 'border-emerald-500'
                : 'border-slate-200 focus:border-[#008689]'
            }`}
          />
          <button
            type="button"
            data-testid="register-toggle-confirm-password-btn"
            onClick={() => setShowConfirmPassword(!showConfirmPassword)}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
          >
            {showConfirmPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>
    </div>

    {/* Compact Password Criteria Pills */}
    <div className="flex flex-wrap items-center gap-1.5">
      {PASSWORD_CRITERIA_LABELS.map((item) => {
        const ok = passwordCriteria[item.key];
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

    {(errors.password || errors.confirmPassword) && (
      <p className="text-[11px] text-[#da1c2d]">
        {errors.password || errors.confirmPassword}
      </p>
    )}

    {/* 6. Terms */}
    <label className="flex items-center gap-2 cursor-pointer pt-1">
      <input
        data-testid="register-terms-checkbox"
        type="checkbox"
        checked={agreedToTerms}
        onChange={(e) => setAgreedToTerms(e.target.checked)}
        style={{ accentColor: primaryColor }}
        className="w-4 h-4 rounded border-slate-300 cursor-pointer shrink-0"
      />
      <span className="text-xs text-slate-600">
        Tôi đồng ý tuân thủ <strong style={{ color: primaryColor }}>Quy chế Khảo thí & Bảo mật Đề thi</strong>.
      </span>
    </label>

    {/* Submit Button */}
    <button
      id="register-submit-btn"
      data-testid="register-submit-btn"
      type="submit"
      disabled={!allowRegistration || isLoading || !agreedToTerms || !isPasswordSecure}
      style={{ backgroundColor: primaryColor }}
      className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white hover:brightness-95 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
    >
      {isLoading ? (
        <>
          <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
          <span>Đang gửi mã OTP...</span>
        </>
      ) : (
        <>
          <span>Lấy mã OTP</span>
          <ArrowRight className="w-4 h-4" />
        </>
      )}
    </button>
  </form>
  );
};
