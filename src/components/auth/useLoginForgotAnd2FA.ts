import React, { useEffect, useMemo, useState } from 'react';
import { UserProfile } from '../../types';
import { isPasswordStrong, PASSWORD_COMPLEXITY_ERROR } from '../../utils/passwordValidation';
import apiClient, { isMockAuthAllowedClient } from '../../services/apiClient';
import { normalizeAllowlistedAscii, serializeSafeStorageObject } from '../../utils/safeStorageValue';
import {
  appendSecurityAuditLog,
  clearSavedForgotSession,
  FORGOT_PW_STORAGE_KEY,
  loadSavedForgotSession,
  LOCKOUT_DURATION_SECONDS,
  ROLES,
  saveUserSession,
  writeStoredLockoutEntry,
} from './authHelpers';

interface UseLoginForgotAnd2FAOptions {
  rememberMe: boolean;
  onLogin: (user: UserProfile) => void;
  setEmail: (v: string) => void;
  setPassword: (v: string) => void;
  setErrors: (e: { email?: string; password?: string; general?: string }) => void;
  setFailedAttempts: (n: number) => void;
  setLockoutUntilMs: (ms: number) => void;
  setLockoutSeconds: (s: number) => void;
}

export function useLoginForgotAnd2FA(opts: UseLoginForgotAnd2FAOptions) {
  const {
    rememberMe,
    onLogin,
    setEmail,
    setPassword,
    setErrors,
    setFailedAttempts,
    setLockoutUntilMs,
    setLockoutSeconds,
  } = opts;

  // ─── Admin 2FA Security Shield States ────────────────────────────────────
  const [showAdmin2FAModal, setShowAdmin2FAModal] = useState(false);
  const [pendingAdminUser, setPendingAdminUser] = useState<UserProfile | null>(null);
  const [pendingAdminTokens, setPendingAdminTokens] = useState<{ accessToken: string; refreshToken: string } | null>(null);
  const [admin2FAPersonalEmail, setAdmin2FAPersonalEmail] = useState('');
  const [admin2FAStep, setAdmin2FAStep] = useState<'email' | 'otp'>('email');
  const [admin2FAPin, setAdmin2FAPin] = useState('');
  const [admin2FAError, setAdmin2FAError] = useState('');
  const [admin2FAInfo, setAdmin2FAInfo] = useState('');
  const [admin2FAFailedCount, setAdmin2FAFailedCount] = useState(0);
  const [admin2FASendingOtp, setAdmin2FASendingOtp] = useState(false);
  const [admin2FAVerifying, setAdmin2FAVerifying] = useState(false);
  const [admin2FAResendTimer, setAdmin2FAResendTimer] = useState(0);

  useEffect(() => {
    if (admin2FAResendTimer <= 0) return;
    const t = setTimeout(() => setAdmin2FAResendTimer((v) => Math.max(0, v - 1)), 1000);
    return () => clearTimeout(t);
  }, [admin2FAResendTimer]);

  // ─── Forgot Password Modal States ────────────────────────────────────────
  const savedForgotSession = useMemo(() => loadSavedForgotSession(), []);
  const [showForgotModal, setShowForgotModal] = useState<boolean>(() => savedForgotSession?.showModal ?? false);
  const [forgotStep, setForgotStep] = useState<1 | 2 | 3>(() => (savedForgotSession?.step as 1 | 2 | 3) || 1);
  const [forgotEmail, setForgotEmail] = useState<string>(() => savedForgotSession?.email || '');
  const [forgotOtp, setForgotOtp] = useState('');
  const [forgotDevOtp, setForgotDevOtp] = useState<string>(() => savedForgotSession?.devOtp || '');
  const [forgotNewPass, setForgotNewPass] = useState('');
  const [forgotConfirmPass, setForgotConfirmPass] = useState('');
  const [showForgotNewPass, setShowForgotNewPass] = useState(false);
  const [forgotError, setForgotError] = useState('');
  const [forgotLoading, setForgotLoading] = useState(false);
  const [isResendingOtp, setIsResendingOtp] = useState(false);
  const [isSubmittingReset, setIsSubmittingReset] = useState(false);
  const [forgotResendTimer, setForgotResendTimer] = useState<number>(() => {
    if (savedForgotSession?.resendTimerExpiresAt) {
      return Math.max(0, Math.round((savedForgotSession.resendTimerExpiresAt - Date.now()) / 1000));
    }
    return 0;
  });

  useEffect(() => {
    if (showForgotModal && (forgotStep === 1 || forgotStep === 2) && forgotEmail) {
      try {
        const payload: Record<string, unknown> = {
          showModal: true,
          step: Number(forgotStep),
          email: normalizeAllowlistedAscii(forgotEmail, 160),
          devOtp: normalizeAllowlistedAscii(forgotDevOtp, 32),
          expiresAt: Date.now() + 15 * 60 * 1000,
        };
        if (forgotResendTimer > 0) {
          payload.resendTimerExpiresAt = Date.now() + Number(forgotResendTimer) * 1000;
        }
        const str = serializeSafeStorageObject(payload);
        sessionStorage.setItem(FORGOT_PW_STORAGE_KEY, str);
        localStorage.setItem(FORGOT_PW_STORAGE_KEY, str);
      } catch {}
    } else if (!showForgotModal || forgotStep === 3) {
      clearSavedForgotSession();
    }
  }, [showForgotModal, forgotStep, forgotEmail, forgotDevOtp, forgotResendTimer]);

  useEffect(() => {
    if (forgotResendTimer <= 0) return;
    const timer = setInterval(() => setForgotResendTimer((prev) => (prev > 0 ? prev - 1 : 0)), 1000);
    return () => clearInterval(timer);
  }, [forgotResendTimer]);

  const openAdmin2FAModal = (
    user: UserProfile,
    tokens: { accessToken: string; refreshToken: string } | null
  ) => {
    setPendingAdminUser(user);
    setPendingAdminTokens(tokens);
    setAdmin2FAStep('email');
    setAdmin2FAPersonalEmail('');
    setAdmin2FAPin('');
    setAdmin2FAError('');
    setAdmin2FAInfo('');
    setAdmin2FAFailedCount(0);
    setAdmin2FAResendTimer(0);
    setShowAdmin2FAModal(true);
  };

  const closeAdmin2FAModal = () => {
    setShowAdmin2FAModal(false);
    setPendingAdminUser(null);
    setPendingAdminTokens(null);
  };

  const openForgotPasswordModal = (initialEmail: string) => {
    setForgotEmail(initialEmail.trim());
    setForgotStep(1);
    setForgotError('');
    setForgotOtp('');
    setForgotDevOtp('');
    setForgotNewPass('');
    setForgotConfirmPass('');
    setShowForgotNewPass(false);
    setShowForgotModal(true);
  };

  const closeForgotPasswordModal = () => {
    setShowForgotModal(false);
    setForgotStep(1);
    clearSavedForgotSession();
  };

  const handleRequestResetOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetEmail = forgotEmail.trim().toLowerCase();
    setForgotError('');
    if (!targetEmail) return setForgotError('Vui lòng nhập địa chỉ email học thuật của bạn.');
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(targetEmail)) {
      return setForgotError('Định dạng email không hợp lệ (ví dụ: canbo@vnu.edu.vn).');
    }
    if (targetEmail.includes('@gamil.') || targetEmail.includes('@gmial.') || targetEmail.includes('@gmai.')) {
      return setForgotError('Bạn đã nhập nhầm đuôi hòm thư (ví dụ: gamil.com thay vì gmail.com). Vui lòng sửa lại chính xác!');
    }

    const isResend = forgotStep === 2;
    if (isResend) setIsResendingOtp(true);
    else setForgotLoading(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      try {
        const res = await fetch(`${API_BASE}/auth/forgot-password`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: targetEmail }),
        });
        if (res.ok) {
          const data = await res.json();
          if (data.email_sent === false) {
            setForgotError(data.message || 'Máy chủ chưa gửi được email OTP. Vui lòng kiểm tra cấu hình SMTP.');
            return;
          }
          setForgotDevOtp(data.dev_otp || '');
          setForgotResendTimer(60);
          setForgotStep(2);
          return;
        }
        const errData = await res.json().catch(() => ({}));
        setForgotError(
          errData.detail ||
            errData.message ||
            (res.status === 404
              ? 'Email này chưa được đăng ký trong hệ thống.'
              : 'Không thể gửi mã OTP lúc này. Vui lòng kiểm tra cấu hình SMTP hoặc thử lại sau.')
        );
        return;
      } catch {
        // Fallback cục bộ khi backend offline
      }

      const registeredUsers: Array<UserProfile> = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
      const existsLocal =
        registeredUsers.some((u) => u.email.toLowerCase() === targetEmail) ||
        ROLES.some((r) => r.defaultEmail.toLowerCase() === targetEmail) ||
        targetEmail.endsWith('@gmail.com') ||
        targetEmail.endsWith('@ut.edu.vn') ||
        targetEmail.endsWith('.edu.vn');
      if (!existsLocal) {
        setForgotError('Tài khoản email này chưa được đăng ký trong hệ thống Khảo thí ĐHQG.');
        return;
      }
      setForgotDevOtp(String(Math.floor(100000 + Math.random() * 900000)));
      setForgotResendTimer(60);
      setForgotStep(2);
    } catch (err: any) {
      setForgotError(err.message || 'Không thể xử lý yêu cầu khôi phục mật khẩu.');
    } finally {
      setForgotLoading(false);
      setIsResendingOtp(false);
    }
  };

  const handleConfirmResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setForgotError('');
    const targetEmail = forgotEmail.trim().toLowerCase();
    const trimmedOtp = forgotOtp.trim();
    if (!trimmedOtp || trimmedOtp.length < 6) return setForgotError('Vui lòng nhập đầy đủ mã xác minh OTP 6 chữ số.');
    if (!isPasswordStrong(forgotNewPass)) return setForgotError(PASSWORD_COMPLEXITY_ERROR);
    if (forgotNewPass !== forgotConfirmPass) return setForgotError('Mật khẩu xác nhận không trùng khớp.');

    setIsSubmittingReset(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      let updatedViaBackend = false;
      try {
        const res = await fetch(`${API_BASE}/auth/reset-password`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: targetEmail, otp: trimmedOtp, new_password: forgotNewPass }),
        });
        if (res.ok) updatedViaBackend = true;
        else if (res.status === 400 || res.status === 404) {
          const errData = await res.json().catch(() => ({}));
          setForgotError(errData.detail || 'Mã OTP không chính xác hoặc đã hết hạn.');
          return;
        }
      } catch {}

      if (!updatedViaBackend && forgotDevOtp && trimmedOtp !== forgotDevOtp) {
        setForgotError('Mã xác minh OTP không chính xác. Vui lòng kiểm tra lại.');
        return;
      }

      try {
        const registeredUsers: Array<UserProfile & { password?: string }> = JSON.parse(
          localStorage.getItem('quizgen_registered_users') || '[]'
        );
        localStorage.setItem(
          'quizgen_registered_users',
          JSON.stringify(registeredUsers.map((u) => (u.email.toLowerCase() === targetEmail ? { ...u, password: forgotNewPass } : u)))
        );
        const overrides = JSON.parse(localStorage.getItem('quizgen_password_overrides') || '{}');
        overrides[targetEmail] = forgotNewPass;
        localStorage.setItem('quizgen_password_overrides', JSON.stringify(overrides));
      } catch {}

      setEmail(targetEmail);
      setPassword('');
      setErrors({});
      setFailedAttempts(0);
      setLockoutUntilMs(0);
      setLockoutSeconds(0);
      writeStoredLockoutEntry(targetEmail, null);
      setForgotStep(3);
    } catch (err: any) {
      setForgotError(err.message || 'Lỗi đặt lại mật khẩu.');
    } finally {
      setIsSubmittingReset(false);
    }
  };

  const handleSendAdmin2FAOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!pendingAdminUser) return;
    const cleanPersonal = admin2FAPersonalEmail.trim().toLowerCase();
    setAdmin2FAError('');
    setAdmin2FAInfo('');
    if (!cleanPersonal || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanPersonal)) {
      return setAdmin2FAError('Vui lòng nhập địa chỉ email cá nhân hợp lệ của Quản trị viên.');
    }
    setAdmin2FASendingOtp(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/admin/2fa/send-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ admin_email: pendingAdminUser.email, personal_email: cleanPersonal }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.email_sent === false) {
        setAdmin2FAError(data.detail || data.message || 'Không thể gửi mã OTP về email cá nhân.');
        return;
      }
      setAdmin2FAStep('otp');
      setAdmin2FAPin('');
      setAdmin2FAResendTimer(60);
      setAdmin2FAInfo(data.message || `Đã gửi mã OTP 6 chữ số về ${cleanPersonal}. Vui lòng kiểm tra hòm thư.`);
    } catch (err: any) {
      setAdmin2FAError(err?.message || 'Lỗi kết nối tới dịch vụ xác thực OTP.');
    } finally {
      setAdmin2FASendingOtp(false);
    }
  };

  const handleVerifyAdmin2FA = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pendingAdminUser) return;
    const cleanPin = admin2FAPin.trim();
    const cleanPersonal = admin2FAPersonalEmail.trim().toLowerCase();
    if (cleanPin.length !== 6) {
      return setAdmin2FAError('Vui lòng nhập đủ 6 chữ số mã OTP đã gửi về email cá nhân.');
    }
    setAdmin2FAVerifying(true);
    setAdmin2FAError('');
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/admin/2fa/verify-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ admin_email: pendingAdminUser.email, personal_email: cleanPersonal, otp: cleanPin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const nextCount = admin2FAFailedCount + 1;
        setAdmin2FAFailedCount(nextCount);
        if (nextCount >= 3) {
          closeAdmin2FAModal();
          setLockoutSeconds(LOCKOUT_DURATION_SECONDS);
          appendSecurityAuditLog(pendingAdminUser.email, 'ADMIN_2FA_BRUTEFORCE_LOCKOUT', 'CẢNH BÁO ĐỎ: Nhập sai OTP 2FA Admin 3 lần liên tiếp — Khóa phiên 60 giây!', 'critical');
          setErrors({ general: 'CẢNH BÁO AN NINH: Nhập sai OTP 2FA quá 3 lần. Cổng đăng nhập tạm khóa 60 giây.' });
        } else {
          appendSecurityAuditLog(pendingAdminUser.email, 'ADMIN_2FA_PIN_FAILED', `Nhập sai OTP 2FA Admin (${nextCount}/3) tới ${cleanPersonal}.`, 'warning');
          setAdmin2FAError(data.detail || `Mã OTP không chính xác! Còn ${3 - nextCount} lần thử.`);
        }
        return;
      }
      if (!pendingAdminTokens?.accessToken && !isMockAuthAllowedClient()) {
        setAdmin2FAError('Máy chủ xác thực không cấp JWT Admin hợp lệ. Vui lòng đăng nhập lại.');
        return;
      }
      const realAccess = pendingAdminTokens?.accessToken || `mock-jwt-access-admin-${Date.now()}`;
      const realRefresh = pendingAdminTokens?.refreshToken || (isMockAuthAllowedClient() ? `mock-jwt-refresh-admin-${Date.now()}` : '');
      apiClient.setTokens(realAccess, realRefresh || null, rememberMe);
      if (rememberMe) {
        localStorage.setItem('quizgen_token', realAccess);
        localStorage.setItem('quizgen_auth_token', realAccess);
      }
      const verifiedAdmin: UserProfile = {
        ...pendingAdminUser,
        role: 'admin',
        roleLabel: 'Quản trị Hệ thống',
        twoFactorVerified: true,
      };
      saveUserSession(verifiedAdmin, realAccess, rememberMe, realRefresh);
      appendSecurityAuditLog(verifiedAdmin.email, 'ADMIN_2FA_LOGIN_VERIFIED', `Xác thực 2FA qua email cá nhân (${cleanPersonal}) thành công — Mở Cổng Quản Trị.`, 'info');
      closeAdmin2FAModal();
      onLogin(verifiedAdmin);
    } catch (err: any) {
      setAdmin2FAError(err?.message || 'Lỗi xác minh mã OTP.');
    } finally {
      setAdmin2FAVerifying(false);
    }
  };

  return {
    showAdmin2FAModal, pendingAdminUser, admin2FAPersonalEmail, setAdmin2FAPersonalEmail,
    admin2FAStep, setAdmin2FAStep, admin2FAPin, setAdmin2FAPin,
    admin2FAError, setAdmin2FAError, admin2FAInfo, setAdmin2FAInfo,
    admin2FAFailedCount, admin2FASendingOtp, admin2FAVerifying, admin2FAResendTimer,
    openAdmin2FAModal, closeAdmin2FAModal, handleSendAdmin2FAOtp, handleVerifyAdmin2FA,
    showForgotModal, forgotStep, setForgotStep, forgotEmail, setForgotEmail,
    forgotOtp, setForgotOtp, forgotNewPass, setForgotNewPass,
    forgotConfirmPass, setForgotConfirmPass, showForgotNewPass, setShowForgotNewPass,
    forgotError, setForgotError, forgotLoading, isResendingOtp, isSubmittingReset,
    forgotResendTimer, openForgotPasswordModal, closeForgotPasswordModal,
    handleRequestResetOtp, handleConfirmResetPassword,
  };
}
