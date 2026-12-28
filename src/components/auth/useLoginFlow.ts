import React, { useEffect, useState } from 'react';
import { UserProfile, UserRole } from '../../types';
import {
  LOCKOUT_DURATION_SECONDS,
  MAX_FAILED_ATTEMPTS,
  readStoredLockoutMap,
  ROLES,
  writeStoredLockoutEntry,
} from './authHelpers';
import { performCredentialLogin } from './loginSubmitHelper';
import { useLoginForgotAnd2FA } from './useLoginForgotAnd2FA';
import { useLoginGoogleOAuth } from './useLoginGoogleOAuth';

export function useLoginFlow(onLogin: (user: UserProfile) => void) {
  const [selectedRole] = useState<UserRole>('lecturer');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errors, setErrors] = useState<{ email?: string; password?: string; general?: string }>({});

  const [failedAttempts, setFailedAttempts] = useState<number>(0);
  const [lockoutUntilMs, setLockoutUntilMs] = useState<number>(0);
  const [lockoutSeconds, setLockoutSeconds] = useState<number>(0);
  const [lockedAccountReason, setLockedAccountReason] = useState<string>('');
  const [lockedAccountEmail, setLockedAccountEmail] = useState<string>('');
  const [showUnlockSupportModal, setShowUnlockSupportModal] = useState<boolean>(false);

  const currentRoleConfig = ROLES.find((r) => r.id === selectedRole) || ROLES[0];
  const isLocked = lockoutSeconds > 0;

  useEffect(() => {
    const norm = email.trim().toLowerCase();
    const map = readStoredLockoutMap();
    const entry = norm ? map[norm] : undefined;
    if (entry && entry.lockoutUntilMs > Date.now()) {
      setLockoutUntilMs(entry.lockoutUntilMs);
      setLockoutSeconds(Math.max(1, Math.ceil((entry.lockoutUntilMs - Date.now()) / 1000)));
      setFailedAttempts(Math.max(MAX_FAILED_ATTEMPTS, Number(entry.failedAttempts || MAX_FAILED_ATTEMPTS)));
    } else if (entry) {
      setLockoutUntilMs(0);
      setLockoutSeconds(0);
      setFailedAttempts(Number(entry.failedAttempts || 0));
    } else if (!norm) {
      const latest = Object.values(map).find((item) => item && item.lockoutUntilMs > Date.now());
      if (latest) {
        setLockoutUntilMs(latest.lockoutUntilMs);
        setLockoutSeconds(Math.max(1, Math.ceil((latest.lockoutUntilMs - Date.now()) / 1000)));
        setFailedAttempts(MAX_FAILED_ATTEMPTS);
      }
    }
  }, [email]);

  useEffect(() => {
    if (lockoutUntilMs <= Date.now()) return;
    const tick = () => {
      const rem = Math.max(0, Math.ceil((lockoutUntilMs - Date.now()) / 1000));
      setLockoutSeconds(rem);
      if (rem <= 0) {
        setLockoutUntilMs(0);
        setFailedAttempts(0);
        const norm = email.trim().toLowerCase();
        if (norm) writeStoredLockoutEntry(norm, null);
      }
    };
    tick();
    const timer = setInterval(tick, 500);
    return () => clearInterval(timer);
  }, [lockoutUntilMs, email]);

  const validate = () => {
    const newErrors: { email?: string; password?: string } = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      newErrors.email = 'Vui lòng nhập email học thuật / công tác.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      newErrors.email = 'Định dạng email không hợp lệ (ví dụ: canbo@vnu.edu.vn).';
    }
    if (!password) {
      newErrors.password = 'Vui lòng nhập mật khẩu tài khoản.';
    } else if (password.length < 6) {
      newErrors.password = 'Mật khẩu phải có tối thiểu 6 ký tự.';
    }
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const recordFailedAttempt = (customErrorMessage?: string, overrideRemaining?: number | null) => {
    const norm = email.trim().toLowerCase();
    const newCount =
      typeof overrideRemaining === 'number' && Number.isFinite(overrideRemaining)
        ? Math.max(0, MAX_FAILED_ATTEMPTS - overrideRemaining)
        : failedAttempts + 1;
    setFailedAttempts(newCount);

    if (newCount >= MAX_FAILED_ATTEMPTS) {
      const until = Date.now() + LOCKOUT_DURATION_SECONDS * 1000;
      setLockoutUntilMs(until);
      setLockoutSeconds(LOCKOUT_DURATION_SECONDS);
      writeStoredLockoutEntry(norm, { lockoutUntilMs: until, failedAttempts: newCount });
      setErrors({
        general: `Tài khoản tạm thời bị khóa trong ${LOCKOUT_DURATION_SECONDS} giây do nhập sai thông tin ${MAX_FAILED_ATTEMPTS} lần liên tiếp.`,
      });
    } else {
      const remaining = MAX_FAILED_ATTEMPTS - newCount;
      writeStoredLockoutEntry(norm, { lockoutUntilMs: 0, failedAttempts: newCount });
      setErrors({
        general:
          customErrorMessage ||
          `Email hoặc mật khẩu không chính xác. Bạn còn ${remaining} lần thử trước khi bị khóa tạm thời.`,
      });
    }
  };

  const forgotAnd2FA = useLoginForgotAnd2FA({
    rememberMe,
    onLogin,
    setEmail,
    setPassword,
    setErrors,
    setFailedAttempts,
    setLockoutUntilMs,
    setLockoutSeconds,
  });

  const googleOAuth = useLoginGoogleOAuth({
    selectedRole,
    rememberMe,
    onLogin,
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLocked) return;
    if (!validate()) return;
    setIsLoading(true);
    setErrors({});
    await performCredentialLogin({
      normalizedEmail: email.trim().toLowerCase(),
      password,
      selectedRole,
      currentRoleConfig,
      rememberMe,
      setIsLoading,
      setErrors,
      setFailedAttempts,
      setLockoutUntilMs,
      setLockoutSeconds,
      setLockedAccountEmail,
      setLockedAccountReason,
      recordFailedAttempt,
      openAdmin2FAModal: forgotAnd2FA.openAdmin2FAModal,
      onLogin,
    });
  };

  return {
    email, setEmail, password, setPassword, showPassword, setShowPassword,
    rememberMe, setRememberMe, isLoading, errors, setErrors,
    failedAttempts, lockoutSeconds, isLocked,
    lockedAccountReason, lockedAccountEmail,
    showUnlockSupportModal, setShowUnlockSupportModal,
    handleSubmit,
    forgotAnd2FA,
    googleOAuth,
  };
}
