import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  GraduationCap,
  Mail,
  Lock,
  Eye,
  EyeOff,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  HelpCircle,
  X,
  Send,
  Building2,
  Award,
  UserCheck,
  AlertTriangle,
  AlertCircle,
  Clock,
  KeyRound,
  ExternalLink,
  Copy,
  Check,
  Settings,
} from 'lucide-react';
import { UserProfile, UserRole } from '../types';
import {
  evaluatePasswordCriteria,
  isPasswordStrong,
  PASSWORD_COMPLEXITY_ERROR,
  PASSWORD_CRITERIA_LABELS,
} from '../utils/passwordValidation';
import apiClient, {
  formatAuthNetworkErrorMessage,
  isMockAuthAllowedClient,
} from '../services/apiClient';
import { useTheme } from '../context/ThemeContext';
import { AuthSeasonalCardWave, AuthShowcasePanel } from './auth/AuthShowcasePanel';
import { LockedAccountSupportModal } from './auth/LockedAccountSupportModal';
import { saveUserAvatarSync } from '../utils/avatarHelper';
import {
  safeSerializeForStorage,
  sanitizeStorageText,
  sanitizeTokenString,
  sanitizeUserProfileForStorage,
} from '../utils/securitySanitizer';
import {
  normalizeAllowlistedAscii,
  serializeSafeStorageObject,
} from '../utils/safeStorageValue';

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (config: {
            client_id: string;
            scope: string;
            prompt?: string;
            callback: (response: {
              access_token?: string;
              error?: string;
              error_description?: string;
              expires_in?: number;
              scope?: string;
              token_type?: string;
            }) => void;
            error_callback?: (error: { type?: string; message?: string }) => void;
          }) => {
            requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
          };
        };
      };
    };
  }
}

const GOOGLE_GSI_SRC = 'https://accounts.google.com/gsi/client';

const FORGOT_PW_STORAGE_KEY = 'quizgen_forgot_password_session';

const loadSavedForgotSession = () => {
  try {
    const raw = sessionStorage.getItem(FORGOT_PW_STORAGE_KEY) || localStorage.getItem(FORGOT_PW_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.expiresAt && Date.now() < parsed.expiresAt) {
      return parsed;
    }
  } catch {}
  return null;
};

const clearSavedForgotSession = () => {
  try {
    sessionStorage.removeItem(FORGOT_PW_STORAGE_KEY);
    localStorage.removeItem(FORGOT_PW_STORAGE_KEY);
  } catch {}
};

const isValidGoogleClientId = (clientId: string): boolean => {
  const trimmed = clientId.trim();
  return trimmed.length > 20 && !/\s/.test(trimmed) && trimmed.endsWith('.apps.googleusercontent.com');
};

const loadGoogleIdentityServices = (): Promise<void> => {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) {
      resolve();
      return;
    }

    const existingScript = document.querySelector(`script[src="${GOOGLE_GSI_SRC}"]`) as HTMLScriptElement | null;
    if (existingScript) {
      const startedAt = Date.now();
      const pollTimer = window.setInterval(() => {
        if (window.google?.accounts?.oauth2) {
          window.clearInterval(pollTimer);
          resolve();
        } else if (Date.now() - startedAt > 8000) {
          window.clearInterval(pollTimer);
          reject(new Error('Không thể tải thư viện xác thực từ Google (accounts.google.com/gsi/client).'));
        }
      }, 100);
      return;
    }

    const script = document.createElement('script');
    script.src = GOOGLE_GSI_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => {
      if (window.google?.accounts?.oauth2) {
        resolve();
      } else {
        reject(new Error('Google Identity Services đã tải nhưng thiếu module OAuth 2.0.'));
      }
    };
    script.onerror = () => {
      reject(new Error('Không thể kết nối tới Google Identity Services (accounts.google.com).'));
    };
    document.head.appendChild(script);
  });
};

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

interface LoginScreenProps {
  onLogin: (user: UserProfile) => void;
  onNavigateRegister: () => void;
}

interface RoleConfig {
  id: UserRole;
  title: string;
  badge: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  accentColor: string;
  glowColor: string;
  borderActive: string;
  bgActive: string;
  badgeClass: string;
  defaultEmail: string;
  defaultPass: string;
  defaultName: string;
  defaultTitle: string;
  defaultDept: string;
}

const ROLES: RoleConfig[] = [
  {
    id: 'lecturer',
    title: 'Giảng viên',
    badge: 'Soạn thảo & Sinh đề AI',
    description: 'Tải giáo trình, cấu hình ma trận Bloom và sinh câu hỏi trắc nghiệm chuẩn giáo trình',
    icon: GraduationCap,
    accentColor: 'from-[#008689] to-[#1d999d]',
    glowColor: 'rgba(0, 134, 137, 0.14)',
    borderActive: 'border-[#008689] ring-2 ring-[#008689]/20',
    bgActive: 'bg-[#e0f7fa]/60',
    badgeClass: 'bg-[#e0f7fa] text-[#008689] border-[#008689]/30',
    defaultEmail: '',
    defaultPass: '',
    defaultName: 'Giảng viên UTH',
    defaultTitle: 'ThS.',
    defaultDept: 'Khoa Công nghệ Thông tin',
  },
  {
    id: 'head_of_department',
    title: 'Trưởng bộ môn',
    badge: 'Kiểm duyệt & Thẩm định',
    description: 'Phê duyệt đề thi, kiểm soát chất lượng ngân hàng câu hỏi và chỉ tiêu',
    icon: Award,
    accentColor: 'from-indigo-600 to-[#008689]',
    glowColor: 'rgba(79, 70, 229, 0.14)',
    borderActive: 'border-indigo-500 ring-2 ring-indigo-500/20',
    bgActive: 'bg-indigo-50/80',
    badgeClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    defaultEmail: '',
    defaultPass: '',
    defaultName: 'Trưởng bộ môn UTH',
    defaultTitle: 'PGS. TS.',
    defaultDept: 'Bộ môn Hệ thống Thông tin',
  },
  {
    id: 'admin',
    title: 'Quản trị Hệ thống',
    badge: 'Quản trị toàn hệ thống',
    description: 'Quản lý hạn mức Token AI, kiểm toán đề thi, logs và tài khoản',
    icon: ShieldCheck,
    accentColor: 'from-[#da1c2d] to-rose-700',
    glowColor: 'rgba(218, 28, 45, 0.14)',
    borderActive: 'border-[#da1c2d] ring-2 ring-[#da1c2d]/20',
    bgActive: 'bg-rose-50/80',
    badgeClass: 'bg-rose-50 text-[#da1c2d] border-rose-200',
    defaultEmail: 'quizgen.ai.team@gmail.com',
    defaultPass: 'Admin@123456',
    defaultName: 'Ban Quản trị QuizGen AI',
    defaultTitle: 'Admin',
    defaultDept: 'Ban Quản trị Hệ thống QuizGen AI',
  },
];

const appendSecurityAuditLog = (
  actorEmail: string,
  action: string,
  detail: string,
  severity: 'info' | 'warning' | 'critical'
) => {
  try {
    const existing = JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]');
    existing.unshift({
      id: `audit-${Date.now()}-${window.crypto.randomUUID().slice(0, 8)}`,
      timestamp: new Date().toLocaleString('vi-VN'),
      actorEmail,
      action,
      detail,
      severity,
      ipAddress: '127.0.0.1 (Browser Client)',
    });
    localStorage.setItem('quizgen_security_audit_logs', JSON.stringify(existing.slice(0, 100)));
  } catch {
    // Ignore storage error
  }
};

const MAX_FAILED_ATTEMPTS = 5;
const LOCKOUT_DURATION_SECONDS = 60;

export const LoginScreen: React.FC<LoginScreenProps> = ({ onLogin, onNavigateRegister }) => {
  const { currentTheme, activeThemeId, brandLogoUrl } = useTheme();
  const [selectedRole, setSelectedRole] = useState<UserRole>('lecturer');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errors, setErrors] = useState<{ email?: string; password?: string; general?: string }>({});

  // ─── Brute-Force Protection & Lockout States ──────────────────────────────
  const [failedAttempts, setFailedAttempts] = useState<number>(0);
  const [lockoutSeconds, setLockoutSeconds] = useState<number>(0);

  // ─── Admin 2FA Security Shield States (OTP qua Email cá nhân của Admin) ────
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

  // ─── Forgot Password Modal States (2-Step OTP Flow) ───────────────────────
  const savedForgotSession = useMemo(() => loadSavedForgotSession(), []);

  const [showForgotModal, setShowForgotModal] = useState<boolean>(() => {
    return savedForgotSession?.showModal ?? false;
  });
  const [forgotStep, setForgotStep] = useState<1 | 2 | 3>(() => {
    return (savedForgotSession?.step as 1 | 2 | 3) || 1;
  });
  const [forgotEmail, setForgotEmail] = useState<string>(() => {
    return savedForgotSession?.email || '';
  });
  const [forgotOtp, setForgotOtp] = useState('');
  const [forgotDevOtp, setForgotDevOtp] = useState<string>(() => {
    return savedForgotSession?.devOtp || '';
  });
  const [forgotNewPass, setForgotNewPass] = useState('');
  const [forgotConfirmPass, setForgotConfirmPass] = useState('');
  const [showForgotNewPass, setShowForgotNewPass] = useState(false);
  const [forgotError, setForgotError] = useState('');
  const [forgotLoading, setForgotLoading] = useState(false);
  const [isResendingOtp, setIsResendingOtp] = useState(false);
  const [isSubmittingReset, setIsSubmittingReset] = useState(false);
  const [forgotResendTimer, setForgotResendTimer] = useState<number>(() => {
    if (savedForgotSession?.resendTimerExpiresAt) {
      const remaining = Math.round((savedForgotSession.resendTimerExpiresAt - Date.now()) / 1000);
      return Math.max(0, remaining);
    }
    return 0;
  });

  // Tự động lưu và đồng bộ tiến trình nhập OTP để không bị mất khi người dùng chuyển sang Gmail xem mã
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
    let timer: any = null;
    if (forgotResendTimer > 0) {
      timer = setInterval(() => {
        setForgotResendTimer((prev) => (prev > 0 ? prev - 1 : 0));
      }, 1000);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [forgotResendTimer]);

  // ─── Real Google OAuth 2.0 (GIS) Sign-In States ───────────────────────────
  const DEFAULT_GOOGLE_CLIENT_ID = '708161334303-c6jbro8vtddica1cl37ob718q67tlbd4.apps.googleusercontent.com';
  const envGoogleClientId = String((import.meta as any).env?.VITE_GOOGLE_CLIENT_ID || DEFAULT_GOOGLE_CLIENT_ID).trim();
  const [customGoogleClientId, setCustomGoogleClientId] = useState<string>(() => {
    try {
      return (localStorage.getItem('quizgen_google_client_id') || '').trim();
    } catch {
      return '';
    }
  });
  const activeGoogleClientId = (envGoogleClientId || customGoogleClientId).trim();
  const [showGoogleSetupModal, setShowGoogleSetupModal] = useState(false);
  const [googleClientIdDraft, setGoogleClientIdDraft] = useState('');
  const [googleSetupError, setGoogleSetupError] = useState('');
  const [googleError, setGoogleError] = useState('');
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googlePopupBlocked, setGooglePopupBlocked] = useState(false);
  const [copiedOrigin, setCopiedOrigin] = useState(false);
  const [lockedAccountReason, setLockedAccountReason] = useState<string>('');
  const [lockedAccountEmail, setLockedAccountEmail] = useState<string>('');
  const [showUnlockSupportModal, setShowUnlockSupportModal] = useState<boolean>(false);

  // ─── Google Post-Login Profile & Role Onboarding Modal ────────────────────
  const [showGoogleOnboardingModal, setShowGoogleOnboardingModal] = useState(false);
  const [pendingGoogleUser, setPendingGoogleUser] = useState<UserProfile | null>(null);
  const [googleNeedsRoleSelection, setGoogleNeedsRoleSelection] = useState(false);
  const [googleRoleDraft, setGoogleRoleDraft] = useState<'student' | 'lecturer'>('student');
  const [googleStudentCodeDraft, setGoogleStudentCodeDraft] = useState('');
  const [googleUniversityDraft, setGoogleUniversityDraft] = useState('');
  const [googleProofFileName, setGoogleProofFileName] = useState('');
  const [googleProofFileData, setGoogleProofFileData] = useState('');
  const [googleProofNote, setGoogleProofNote] = useState('');
  const [googleOnboardingSubmitting, setGoogleOnboardingSubmitting] = useState(false);
  const googleProofInputRef = useRef<HTMLInputElement>(null);
  const [googleFullNameDraft, setGoogleFullNameDraft] = useState('');
  const [googleAcademicTitleDraft, setGoogleAcademicTitleDraft] = useState('');
  const [googleDepartmentDraft, setGoogleDepartmentDraft] = useState('Khoa Công nghệ Thông tin');
  const [googleOnboardingError, setGoogleOnboardingError] = useState('');

  const currentRoleConfig = ROLES.find((r) => r.id === selectedRole) || ROLES[0];
  const isLocked = lockoutSeconds > 0;

  // ─── Countdown Timer for Lockout ──────────────────────────────────────────
  useEffect(() => {
    let timer: any = null;
    if (lockoutSeconds > 0) {
      timer = setInterval(() => {
        setLockoutSeconds((prev) => {
          if (prev <= 1) {
            setFailedAttempts(0);
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [lockoutSeconds]);

  const handleSelectRole = (role: RoleConfig) => {
    setSelectedRole(role.id);
    setErrors({});
  };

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

  const recordFailedAttempt = (customErrorMessage?: string) => {
    const newCount = failedAttempts + 1;
    setFailedAttempts(newCount);

    if (newCount >= MAX_FAILED_ATTEMPTS) {
      setLockoutSeconds(LOCKOUT_DURATION_SECONDS);
      setErrors({
        general: `Tài khoản tạm thời bị khóa trong ${LOCKOUT_DURATION_SECONDS} giây do nhập sai thông tin ${MAX_FAILED_ATTEMPTS} lần liên tiếp.`,
      });
    } else {
      const remaining = MAX_FAILED_ATTEMPTS - newCount;
      setErrors({
        general:
          customErrorMessage ||
          `Email hoặc mật khẩu không chính xác. Bạn còn ${remaining} lần thử trước khi bị khóa tạm thời.`,
      });
    }
  };

  const saveUserSession = (user: UserProfile, token: string, remember: boolean, refreshToken?: string) => {
    const now = Date.now().toString();
    const safeToken = normalizeAllowlistedAscii(sanitizeTokenString(token), 4096);
    const safeUser = sanitizeUserProfileForStorage(user);
    const safeUserJson = serializeSafeStorageObject(
      safeUser as unknown as Record<string, unknown>
    );
    sessionStorage.setItem('quizgen_last_active', now);
    const existingRefresh =
      normalizeAllowlistedAscii(sanitizeTokenString(refreshToken), 4096) ||
      normalizeAllowlistedAscii(sanitizeTokenString(apiClient.getRefreshToken()), 4096) ||
      (isMockAuthAllowedClient()
        ? `mock-jwt-refresh-${safeUser.role || 'lecturer'}-${safeUser.id || 'usr'}-${Date.now()}`
        : '');
    apiClient.setTokens(safeToken, existingRefresh || null, remember);

    // Luôn lưu vào sessionStorage cho tab hiện tại
    sessionStorage.setItem('quizgen_token', safeToken);
    sessionStorage.setItem('quizgen_auth_token', safeToken);
    sessionStorage.setItem('quizgen_user', safeUserJson);
    sessionStorage.setItem('quizgen_remember_me', remember ? 'true' : 'false');

    // CHỈ lưu vào localStorage khi người dùng chủ động tích "Ghi nhớ đăng nhập"
    if (remember) {
      localStorage.setItem('quizgen_token', safeToken);
      localStorage.setItem('quizgen_auth_token', safeToken);
      localStorage.setItem('quizgen_user', safeUserJson);
      localStorage.setItem('quizgen_remember_me', 'true');
      localStorage.setItem('quizgen_last_active', now);
    } else {
      localStorage.removeItem('quizgen_token');
      localStorage.removeItem('quizgen_auth_token');
      localStorage.removeItem('quizgen_user');
      localStorage.removeItem('quizgen_remember_me');
      localStorage.removeItem('quizgen_last_active');
    }
    if (safeUser.avatarUrl && safeUser.email) {
      saveUserAvatarSync(safeUser.email, safeUser.avatarUrl);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLocked) return;
    if (!validate()) return;

    setIsLoading(true);
    setErrors({});

    const normalizedEmail = email.trim().toLowerCase();

    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      let authenticatedUser: UserProfile | null = null;
      let backendFailed = false;
      let backendAccessToken = '';
      let backendRefreshToken = '';

      // ─── 1. Gửi xác thực tới Backend Auth Service ─────────────────────────
      try {
        const formData = new URLSearchParams();
        formData.append('username', normalizedEmail);
        formData.append('password', password);

        const res = await fetch(`${API_BASE}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: formData.toString(),
        });

        if (res.ok) {
          const data = await res.json();
          if (data.access_token) {
            backendAccessToken = data.access_token;
            backendRefreshToken = data.refresh_token || '';
            if (data.user) {
              const emailPrefix = (data.user.email || normalizedEmail).split('@')[0];
              authenticatedUser = {
                id: data.user.id || `usr-${Date.now()}`,
                fullName: data.user.full_name || emailPrefix || currentRoleConfig.defaultName,
                email: data.user.email || normalizedEmail,
                academicTitle: data.user.academic_title || currentRoleConfig.defaultTitle,
                department: data.user.department || currentRoleConfig.defaultDept,
                faculty: data.user.department || currentRoleConfig.defaultDept,
                university: data.user.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
                role: (data.user.role as UserRole) || selectedRole,
                roleLabel:
                  data.user.role === 'head_of_department'
                    ? 'Trưởng bộ môn'
                    : data.user.role === 'admin'
                    ? 'Quản trị Khảo thi'
                    : 'Giảng viên',
              };
            }
          }
        } else if (res.status >= 500 || res.status === 530) {
          backendFailed = true;
        } else {
          // Backend từ chối xác thực (4xx)
          const errData = await res.json().catch(() => ({}));
          const errMsg = errData.detail || 'Email hoặc mật khẩu không chính xác.';

          if (res.status === 403) {
            // Tài khoản đã bị tạm khóa hoặc khóa vĩnh viễn bởi Quản trị viên
            setLockedAccountEmail(normalizedEmail);
            setLockedAccountReason(errMsg);
            setErrors({ general: errMsg });
            setIsLoading(false);
            appendSecurityAuditLog(
              normalizedEmail,
              'BLOCKED_LOCKED_USER_LOGIN',
              errMsg,
              'critical'
            );
            return;
          }

          // Backend từ chối xác thực (sai mật khẩu hoặc không tồn tại) — Tuyệt đối không fallback sang mật khẩu cũ
          setErrors({ general: errMsg });
          setIsLoading(false);
          recordFailedAttempt(errMsg);
          return;
        }
      } catch (netErr) {
        // Chỉ fallback khi không thể kết nối mạng tới máy chủ
        backendFailed = true;
      }

      // ─── 2. Fallback Xác thực Nghiêm ngặt (Chỉ cho phép Localhost Dev khi Backend tắt) ─
      if (!authenticatedUser && backendFailed) {
        if (!isMockAuthAllowedClient()) {
          setIsLoading(false);
          setErrors({
            general: formatAuthNetworkErrorMessage(),
          });
          return;
        }
        // A. Kiểm tra trong danh sách người dùng đã đăng ký
        const registeredUsers: Array<UserProfile & { password?: string }> = JSON.parse(
          localStorage.getItem('quizgen_registered_users') || '[]'
        );

        const foundUser = registeredUsers.find(
          (u) => u.email.toLowerCase() === normalizedEmail
        );

        if (foundUser) {
          if (foundUser.status === 'locked') {
            setIsLoading(false);
            appendSecurityAuditLog(
              normalizedEmail,
              'BLOCKED_LOCKED_USER_LOGIN',
              'Từ chối đăng nhập do tài khoản đã bị Quản trị viên khóa.',
              'warning'
            );
            setErrors({
              general: 'Tài khoản này đã bị Quản trị viên tạm khóa. Vui lòng liên hệ Phòng CNTT.',
            });
            return;
          }
          if (!foundUser.password || foundUser.password !== password) {
            setIsLoading(false);
            recordFailedAttempt('Mật khẩu học thuật không chính xác.');
            return;
          }

          authenticatedUser = {
            id: foundUser.id,
            fullName: foundUser.fullName,
            email: foundUser.email,
            academicTitle: foundUser.academicTitle || currentRoleConfig.defaultTitle,
            department: foundUser.department || foundUser.faculty || currentRoleConfig.defaultDept,
            faculty: foundUser.faculty || foundUser.department || currentRoleConfig.defaultDept,
            university: foundUser.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
            role: foundUser.role || 'lecturer',
            roleLabel: foundUser.role === 'admin' ? 'Quản trị Hệ thống' : 'Giảng viên',
          };
        } else {
          // B. Kiểm tra tài khoản Quản trị viên hệ thống (quizgen.ai.team@gmail.com)
          const isAdminAccount = normalizedEmail === 'quizgen.ai.team@gmail.com';
          const matchedRole = isAdminAccount ? ROLES[2] : undefined;

          if (matchedRole) {
            let expectedPass = matchedRole.defaultPass;
            try {
              const overrides = JSON.parse(localStorage.getItem('quizgen_password_overrides') || '{}');
              if (overrides[normalizedEmail]) {
                expectedPass = overrides[normalizedEmail];
              }
            } catch {}

            if (expectedPass !== password) {
              setIsLoading(false);
              appendSecurityAuditLog(
                normalizedEmail,
                'LOGIN_PASSWORD_FAILED',
                `Nhập sai mật khẩu cho tài khoản Quản trị viên.`,
                'warning'
              );
              recordFailedAttempt(`Mật khẩu không chính xác cho tài khoản Quản trị viên.`);
              return;
            }

            authenticatedUser = {
              id: `usr-admin-quizgen`,
              fullName: matchedRole.defaultName,
              email: normalizedEmail,
              academicTitle: matchedRole.defaultTitle,
              department: matchedRole.defaultDept,
              faculty: matchedRole.defaultDept,
              university: 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
              role: 'admin',
              roleLabel: 'Quản trị Hệ thống',
            };
          } else {
            // C. Không tìm thấy tài khoản hợp lệ nào -> TỪ CHỐI ĐĂNG NHẬP
            setIsLoading(false);
            recordFailedAttempt('Tài khoản email này chưa được đăng ký trong hệ thống QuizGen AI.');
            return;
          }
        }
      }

      // Kiểm tra nếu tài khoản bị Admin khóa trong danh sách localStorage
      if (authenticatedUser) {
        try {
          const registeredUsers: Array<UserProfile> = JSON.parse(
            localStorage.getItem('quizgen_registered_users') || '[]'
          );
          const localMatch = registeredUsers.find(
            (u) => u.email.toLowerCase() === authenticatedUser!.email.toLowerCase()
          );
          if (localMatch?.status === 'locked') {
            setIsLoading(false);
            setErrors({
              general: 'Tài khoản này đang bị tạm khóa bởi Quản trị viên Hệ thống.',
            });
            return;
          }
          if (localMatch?.role) {
            authenticatedUser.role = localMatch.role;
            authenticatedUser.roleLabel =
              localMatch.role === 'admin' ? 'Quản trị Hệ thống' : 'Giảng viên';
          }
        } catch {}
      }

      // ─── Bước 1 thành công -> Kiểm tra nếu là Tài khoản ADMIN thì bật KHIÊN BẢO MẬT 2FA CẤP 2 ─
      setFailedAttempts(0);
      setIsLoading(false);

      if (authenticatedUser) {
        if (authenticatedUser.role === 'admin') {
          setPendingAdminUser(authenticatedUser);
          setPendingAdminTokens(
            backendAccessToken
              ? { accessToken: backendAccessToken, refreshToken: backendRefreshToken }
              : null
          );
          setAdmin2FAStep('email');
          setAdmin2FAPersonalEmail('');
          setAdmin2FAPin('');
          setAdmin2FAError('');
          setAdmin2FAInfo('');
          setAdmin2FAFailedCount(0);
          setAdmin2FAResendTimer(0);
          setShowAdmin2FAModal(true);
          appendSecurityAuditLog(
            authenticatedUser.email,
            'ADMIN_STEP1_PASSED',
            'Xác thực mật khẩu Admin Bước 1 thành công — Đang chờ xác thực OTP qua email cá nhân.',
            'info'
          );
          return;
        }

        // Lưu phiên đăng nhập theo tùy chọn "Ghi nhớ đăng nhập" (rememberMe)
        const curRole: UserRole = authenticatedUser.role || selectedRole || 'lecturer';
        const userIdentifier = authenticatedUser.id || authenticatedUser.email || 'usr-lec';
        if (!backendAccessToken && !isMockAuthAllowedClient()) {
          setIsLoading(false);
          setErrors({
            general: 'Máy chủ xác thực không trả về JWT hợp lệ. Vui lòng thử đăng nhập lại.',
          });
          return;
        }
        const tokenToSave = backendAccessToken || `mock-jwt-user-${userIdentifier}-${curRole}-${Date.now()}`;
        const finalUser: UserProfile = {
          ...authenticatedUser,
          role: curRole,
          roleLabel:
            authenticatedUser.roleLabel ||
            (curRole === 'head_of_department'
              ? 'Trưởng bộ môn'
              : (curRole as string) === 'admin'
              ? 'Quản trị Khảo thi'
              : 'Giảng viên'),
        };
        saveUserSession(finalUser, tokenToSave, rememberMe, backendRefreshToken);
        appendSecurityAuditLog(
          finalUser.email,
          'USER_LOGIN_SUCCESS',
          `${finalUser.roleLabel} ${finalUser.fullName} đăng nhập thành công.`,
          'info'
        );
        onLogin(finalUser);
      }
    } catch (err: any) {
      setIsLoading(false);
      setErrors({ general: formatAuthNetworkErrorMessage(err?.message) });
    }
  };

  // ─── Forgot Password Step 1: Yêu cầu mã OTP khôi phục ────────────────────
  const handleRequestResetOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetEmail = forgotEmail.trim().toLowerCase();
    setForgotError('');

    if (!targetEmail) {
      setForgotError('Vui lòng nhập địa chỉ email học thuật của bạn.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(targetEmail)) {
      setForgotError('Định dạng email không hợp lệ (ví dụ: canbo@vnu.edu.vn).');
      return;
    }
    if (targetEmail.includes('@gamil.') || targetEmail.includes('@gmial.') || targetEmail.includes('@gmai.')) {
      setForgotError('Bạn đã nhập nhầm đuôi hòm thư (ví dụ: gamil.com thay vì gmail.com). Vui lòng sửa lại chính xác!');
      return;
    }

    const isResend = forgotStep === 2;
    if (isResend) {
      setIsResendingOtp(true);
    } else {
      setForgotLoading(true);
    }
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
            setForgotError(
              data.message || 'Máy chủ chưa gửi được email OTP. Vui lòng kiểm tra cấu hình SMTP.'
            );
            setForgotLoading(false);
            setIsResendingOtp(false);
            return;
          }
          setForgotDevOtp(data.dev_otp || '');
          setForgotResendTimer(60);
          setForgotStep(2);
          setForgotLoading(false);
          setIsResendingOtp(false);
          return;
        } else {
          const errData = await res.json().catch(() => ({}));
          setForgotError(
            errData.detail ||
              errData.message ||
              (res.status === 404
                ? 'Email này chưa được đăng ký trong hệ thống.'
                : 'Không thể gửi mã OTP lúc này. Vui lòng kiểm tra cấu hình SMTP hoặc thử lại sau.')
          );
          setForgotLoading(false);
          setIsResendingOtp(false);
          return;
        }
      } catch {
        // Backend offline hoặc chưa có route -> Kiểm tra fallback cục bộ
      }

      // Kiểm tra cục bộ trong localStorage và danh sách tài khoản hệ thống
      const registeredUsers: Array<UserProfile> = JSON.parse(
        localStorage.getItem('quizgen_registered_users') || '[]'
      );
      const existsLocal =
        registeredUsers.some((u) => u.email.toLowerCase() === targetEmail) ||
        ROLES.some((r) => r.defaultEmail.toLowerCase() === targetEmail) ||
        targetEmail.endsWith('@gmail.com') ||
        targetEmail.endsWith('@ut.edu.vn') ||
        targetEmail.endsWith('.edu.vn');

      if (!existsLocal) {
        setForgotError('Tài khoản email này chưa được đăng ký trong hệ thống Khảo thí ĐHQG.');
        setForgotLoading(false);
        setIsResendingOtp(false);
        return;
      }

      const generatedOtp = String(Math.floor(100000 + Math.random() * 900000));
      setForgotDevOtp(generatedOtp);
      setForgotResendTimer(60);
      setForgotStep(2);
    } catch (err: any) {
      setForgotError(err.message || 'Không thể xử lý yêu cầu khôi phục mật khẩu.');
    } finally {
      setForgotLoading(false);
      setIsResendingOtp(false);
    }
  };

  // ─── Forgot Password Step 2: Xác minh OTP và Đặt lại Mật khẩu mới ─────────
  const handleConfirmResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setForgotError('');
    const targetEmail = forgotEmail.trim().toLowerCase();
    const trimmedOtp = forgotOtp.trim();

    if (!trimmedOtp || trimmedOtp.length < 6) {
      setForgotError('Vui lòng nhập đầy đủ mã xác minh OTP 6 chữ số.');
      return;
    }
    if (!isPasswordStrong(forgotNewPass)) {
      setForgotError(PASSWORD_COMPLEXITY_ERROR);
      return;
    }
    if (forgotNewPass !== forgotConfirmPass) {
      setForgotError('Mật khẩu xác nhận không trùng khớp.');
      return;
    }

    setIsSubmittingReset(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      let updatedViaBackend = false;

      try {
        const res = await fetch(`${API_BASE}/auth/reset-password`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: targetEmail,
            otp: trimmedOtp,
            new_password: forgotNewPass,
          }),
        });

        if (res.ok) {
          updatedViaBackend = true;
        } else if (res.status === 400 || res.status === 404) {
          const errData = await res.json().catch(() => ({}));
          setForgotError(errData.detail || 'Mã OTP không chính xác hoặc đã hết hạn.');
          setIsSubmittingReset(false);
          return;
        }
      } catch {
        // Fallback cục bộ khi backend offline
      }

      if (!updatedViaBackend) {
        if (forgotDevOtp && trimmedOtp !== forgotDevOtp) {
          setForgotError('Mã xác minh OTP không chính xác. Vui lòng kiểm tra lại.');
          setIsSubmittingReset(false);
          return;
        }
      }

      // Cập nhật mật khẩu vào localStorage (để đồng bộ nếu offline hoặc F5)
      try {
        const registeredUsers: Array<UserProfile & { password?: string }> = JSON.parse(
          localStorage.getItem('quizgen_registered_users') || '[]'
        );
        const updatedList = registeredUsers.map((u) =>
          u.email.toLowerCase() === targetEmail ? { ...u, password: forgotNewPass } : u
        );
        localStorage.setItem('quizgen_registered_users', JSON.stringify(updatedList));

        const overrides = JSON.parse(localStorage.getItem('quizgen_password_overrides') || '{}');
        overrides[targetEmail] = forgotNewPass;
        localStorage.setItem('quizgen_password_overrides', JSON.stringify(overrides));
      } catch {}

      // Đặt lại trạng thái thành công
      setEmail(targetEmail);
      setPassword('');
      setErrors({});
      setFailedAttempts(0);
      setLockoutSeconds(0);
      setForgotStep(3);
    } catch (err: any) {
      setForgotError(err.message || 'Lỗi đặt lại mật khẩu.');
    } finally {
      setIsSubmittingReset(false);
    }
  };

  // ─── Real Google OAuth 2.0 Authentication Handlers ────────────────────────
  const exchangeGoogleTokenWithBackend = async (
    googleAccessToken: string,
    targetRole: UserRole,
    clientIdUsed: string
  ) => {
    setGoogleError('');
    setGooglePopupBlocked(false);
    setGoogleLoading(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const roleObj = ROLES.find((r) => r.id === targetRole) || ROLES[0];
      let authenticatedUser: UserProfile | null = null;
      let realJwtToken = '';
      let backendOffline = false;

      let hardAuthError = '';

      try {
        const res = await fetch(`${API_BASE}/auth/google`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            google_access_token: googleAccessToken,
            client_id: clientIdUsed,
            university: 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
            department: roleObj.defaultDept,
            academic_title: '',
            role: targetRole,
          }),
        });

        let serverNeedsRoleSelection = false;
        if (res.ok) {
          const data = await res.json();
          serverNeedsRoleSelection = Boolean(data.needs_role_selection || data.user?.status === 'pending_role_selection');
          setGoogleNeedsRoleSelection(serverNeedsRoleSelection);
          if (data.access_token) {
            realJwtToken = data.access_token;
            apiClient.setTokens(
              data.access_token,
              data.refresh_token || (isMockAuthAllowedClient() ? `mock-jwt-refresh-${targetRole}-${Date.now()}` : null)
            );
            localStorage.setItem('quizgen_token', data.access_token);
            localStorage.setItem('quizgen_auth_token', data.access_token);
          }

          const u = data.user || {};
          const userEmail = String(u.email || '').toLowerCase();
          const isProjectAdmin = userEmail === 'quizgen.ai.team@gmail.com';
          const resolvedRole: UserRole = isProjectAdmin ? 'admin' : ((u.role as UserRole) || 'student');

          authenticatedUser = {
            id: u.id || `gg-${Date.now().toString(36)}`,
            fullName: isProjectAdmin ? 'Ban Quản trị QuizGen AI' : (u.full_name || 'Người dùng Google'),
            email: userEmail,
            academicTitle: isProjectAdmin ? 'Admin' : (u.academic_title ?? ''),
            department: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : (u.department || ''),
            faculty: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : (u.department || ''),
            university: u.university || '',
            role: resolvedRole,
            roleLabel:
              resolvedRole === 'admin'
                ? 'Quản trị Hệ thống'
                : resolvedRole === 'student'
                ? 'Học sinh / Sinh viên'
                : resolvedRole === 'head_of_department'
                ? 'Trưởng bộ môn'
                : 'Giảng viên',
            status: u.status || 'active',
            avatarUrl: u.avatar_url || '',
            authProvider: 'google',
          };
        } else if (res.status === 400 || res.status === 401 || res.status === 403) {
          const errJson = await res.json().catch(() => ({}));
          hardAuthError = String(errJson?.detail || 'Tài khoản đang chờ Admin duyệt minh chứng hoặc đã bị khóa.');
        } else {
          console.warn('[Google OAuth] Máy chủ phản hồi mã', res.status, '- chuyển sang tự động xác thực trực tiếp với Google UserInfo API từ trình duyệt...');
          backendOffline = true;
        }
      } catch (err: any) {
        console.warn('[Google OAuth] Máy chủ offline hoặc lỗi kết nối:', err?.message, '- chuyển sang tự động xác thực trực tiếp với Google UserInfo API từ trình duyệt...');
        backendOffline = true;
      }

      if (hardAuthError) {
        throw new Error(hardAuthError);
      }

      // Nếu Backend offline hoặc gặp lỗi kết nối/từ chối do môi trường mạng, đối soát trực tiếp với Google UserInfo API bằng token thật vừa nhận
      if (!authenticatedUser) {
        const googleProfileRes = await fetch('https://www.googleapis.com/oauth2/v3/userinfo', {
          headers: { Authorization: `Bearer ${googleAccessToken}` },
        });
        if (!googleProfileRes.ok) {
          throw new Error('Không thể lấy thông tin hồ sơ từ Google UserInfo API. Vui lòng thử đăng nhập lại.');
        }
        const gUser = await googleProfileRes.json();
        if (!gUser?.email || gUser?.email_verified === false) {
          throw new Error('Tài khoản Google chưa xác minh email hợp lệ.');
        }

        const userEmail = String(gUser.email).toLowerCase();
        const isProjectAdmin = userEmail === 'quizgen.ai.team@gmail.com';
        const resolvedRole: UserRole = isProjectAdmin ? 'admin' : targetRole;

        // Tra cứu tài khoản hiện có trong auth-service để giữ nguyên ID và học vị chuẩn
        let existingUser: any = null;
        try {
          const lookupRes = await fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(userEmail)}`);
          if (lookupRes.ok) {
            const lookupData = await lookupRes.json();
            if (lookupData?.exists && lookupData?.user) {
              existingUser = lookupData.user;
            }
          }
        } catch {}

        const realUserId = existingUser?.id || `usr-gg-${Date.now().toString(36)}`;
        const realAcademicTitle = existingUser?.academicTitle || existingUser?.academic_title || '';
        const realFullName = existingUser?.fullName || existingUser?.full_name || (
          gUser.family_name && gUser.given_name
            ? `${gUser.family_name} ${gUser.given_name}`.trim()
            : (gUser.name || gUser.given_name || userEmail.split('@')[0])
        );
        const realDepartment = existingUser?.department || roleObj.defaultDept;
        const realUniversity = existingUser?.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)';
        const realRole: UserRole = isProjectAdmin ? 'admin' : ((existingUser?.role as UserRole) || resolvedRole);

        authenticatedUser = {
          id: realUserId,
          fullName: isProjectAdmin ? 'Ban Quản trị QuizGen AI' : realFullName,
          email: userEmail,
          academicTitle: isProjectAdmin ? 'Admin' : realAcademicTitle,
          department: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : realDepartment,
          faculty: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : realDepartment,
          university: realUniversity,
          role: realRole,
          roleLabel: realRole === 'admin' ? 'Quản trị Hệ thống' : roleObj.title,
          avatarUrl: gUser.picture || '',
          authProvider: 'google',
        };

        // Đồng bộ ngay lập tức về backend auth-service để lưu user vào auth.db và lấy Access Token JWT thật
        let syncErrDetail = '';
        try {
          const syncRes = await fetch(`${API_BASE}/auth/google`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              google_access_token: googleAccessToken,
              client_id: clientIdUsed,
              email: userEmail,
              full_name: realFullName,
              academic_title: realAcademicTitle,
              avatar_url: gUser.picture || '',
              university: realUniversity,
              department: realDepartment,
              role: realRole,
            }),
          });
          if (syncRes.ok) {
            const syncData = await syncRes.json();
            if (syncData.access_token) {
              realJwtToken = syncData.access_token;
              apiClient.setTokens(syncData.access_token, syncData.refresh_token || null, rememberMe);
              sessionStorage.setItem('quizgen_token', syncData.access_token);
              sessionStorage.setItem('quizgen_auth_token', syncData.access_token);
              if (syncData.user?.id) {
                authenticatedUser.id = syncData.user.id;
              }
            }
          } else if (syncRes.status === 400 || syncRes.status === 401 || syncRes.status === 403) {
            const errJson = await syncRes.json().catch(() => ({}));
            hardAuthError = String(errJson?.detail || 'Tài khoản đang chờ Admin duyệt minh chứng hoặc đã bị khóa.');
          } else {
            const errJson = await syncRes.json().catch(() => ({}));
            const rawDetail = String(errJson?.detail || `HTTP ${syncRes.status}`);
            syncErrDetail =
              syncRes.status >= 500 || syncRes.status === 530
                ? formatAuthNetworkErrorMessage(rawDetail)
                : rawDetail;
          }
        } catch (netErr: any) {
          syncErrDetail = formatAuthNetworkErrorMessage(netErr?.message);
        }

        if (hardAuthError) {
          throw new Error(hardAuthError);
        }

        if (!realJwtToken) {
          if (!isMockAuthAllowedClient()) {
            throw new Error(formatAuthNetworkErrorMessage(syncErrDetail));
          }
          const mockAccess = `mock-jwt-${realUserId}-${Date.now()}`;
          const mockRefresh = `mock-jwt-refresh-${realRole}-${Date.now()}`;
          apiClient.setTokens(mockAccess, mockRefresh, rememberMe);
          sessionStorage.setItem('quizgen_token', mockAccess);
          sessionStorage.setItem('quizgen_auth_token', mockAccess);
        }
      }

      if (authenticatedUser) {
        setShowGoogleSetupModal(false);

        if (authenticatedUser.role !== 'admin') {
          let savedProfile: { fullName?: string; academicTitle?: string; department?: string } | null = null;
          try {
            const profiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
            savedProfile = profiles[authenticatedUser.email.toLowerCase()] || null;
          } catch {}

          const mustSelectRole = authenticatedUser.status === 'pending_role_selection';
          // Nếu đã có học vị/vai trò xác nhận từ trước, đăng nhập trực tiếp không hỏi lại
          if (!mustSelectRole && (savedProfile || (authenticatedUser.academicTitle && authenticatedUser.academicTitle.trim() !== ''))) {
            const mergedUser: UserProfile = {
              ...authenticatedUser,
              fullName: savedProfile?.fullName || authenticatedUser.fullName,
              academicTitle: savedProfile?.academicTitle ?? authenticatedUser.academicTitle ?? '',
              department: savedProfile?.department || authenticatedUser.department,
              faculty: savedProfile?.department || authenticatedUser.faculty,
            };
            const cachedToken = sessionStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_auth_token') || '';
            const validCached = (!isMockAuthAllowedClient() && cachedToken.startsWith('mock-jwt-')) ? '' : cachedToken;
            const gToken = realJwtToken || validCached || (isMockAuthAllowedClient() ? `mock-jwt-google-${mergedUser.id || 'usr'}-${Date.now()}` : '');
            if (!gToken) {
              throw new Error('Không thể cấp JWT hợp lệ cho tài khoản Google. Vui lòng thử lại.');
            }
            saveUserSession(mergedUser, gToken, rememberMe);
            onLogin(mergedUser);
          } else {
            // Chưa từng xác nhận vai trò/học vị -> Mở popup chọn HS/SV hoặc Giảng viên (kèm minh chứng)
            setPendingGoogleUser(authenticatedUser);
            setGoogleFullNameDraft(authenticatedUser.fullName);
            setGoogleRoleDraft('student');
            setGoogleStudentCodeDraft('');
            setGoogleUniversityDraft(authenticatedUser.university || '');
            setGoogleAcademicTitleDraft('ThS.');
            setGoogleDepartmentDraft(authenticatedUser.department || 'Khoa Công nghệ Thông tin');
            setGoogleProofFileName('');
            setGoogleProofFileData('');
            setGoogleProofNote('');
            setGoogleOnboardingError('');
            setShowGoogleOnboardingModal(true);
          }
        } else {
          const cachedAdmin = sessionStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_auth_token') || '';
          const validAdminCached = (!isMockAuthAllowedClient() && cachedAdmin.startsWith('mock-jwt-')) ? '' : cachedAdmin;
          const adminToken = realJwtToken || validAdminCached || (isMockAuthAllowedClient() ? `mock-jwt-admin-${authenticatedUser.id || 'admin'}-${Date.now()}` : '');
          if (!adminToken) {
            throw new Error('Không thể cấp JWT hợp lệ cho tài khoản Quản trị viên. Vui lòng thử lại.');
          }
          saveUserSession(authenticatedUser, adminToken, rememberMe);
          onLogin(authenticatedUser);
        }
      }
    } catch (err: any) {
      setGoogleError(formatAuthNetworkErrorMessage(err?.message, 'Xác thực Google OAuth 2.0 thất bại.'));
    } finally {
      setGoogleLoading(false);
    }
  };

  // Xử lý callback nếu trình duyệt quay lại từ trang OAuth redirect (accounts.google.com/o/oauth2/v2/auth)
  useEffect(() => {
    const rawHash = window.location.hash || '';
    if (!rawHash.includes('access_token=') && !rawHash.includes('error=')) return;

    const hashParams = new URLSearchParams(rawHash.replace(/^#/, ''));
    const accessToken = hashParams.get('access_token');
    const returnedState = hashParams.get('state');
    const oauthError = hashParams.get('error');
    const expectedState = sessionStorage.getItem('quizgen_google_oauth_state');
    const storedRole = (sessionStorage.getItem('quizgen_google_oauth_role') as UserRole) || 'lecturer';

    if (!expectedState || returnedState !== expectedState) {
      return;
    }

    sessionStorage.removeItem('quizgen_google_oauth_state');
    sessionStorage.removeItem('quizgen_google_oauth_role');
    window.history.replaceState(null, '', window.location.pathname + window.location.search);

    if (oauthError) {
      setGoogleError(
        oauthError === 'access_denied'
          ? 'Bạn đã hủy cấp quyền đăng nhập bằng tài khoản Google.'
          : `Google OAuth trả về lỗi: ${oauthError}`
      );
      return;
    }

    if (accessToken) {
      void exchangeGoogleTokenWithBackend(accessToken, storedRole, activeGoogleClientId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const redirectToGoogleOAuthPage = (clientIdOverride?: string) => {
    const cid = (clientIdOverride ?? activeGoogleClientId).trim();
    if (!isValidGoogleClientId(cid)) {
      setGoogleSetupError('');
      setGoogleClientIdDraft(cid);
      setShowGoogleSetupModal(true);
      return;
    }

    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    const csrfState = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    const ROLE_SAFE_MAP: Record<string, string> = {
      lecturer: 'lecturer',
      head_of_department: 'head_of_department',
      admin: 'admin',
    };
    const safeOAuthRole = ROLE_SAFE_MAP[String(selectedRole)] || 'lecturer';
    sessionStorage.setItem('quizgen_google_oauth_state', csrfState);
    sessionStorage.setItem('quizgen_google_oauth_role', safeOAuthRole);

    const authUrl = new URL('https://accounts.google.com/o/oauth2/v2/auth');
    authUrl.searchParams.set('client_id', cid);
    authUrl.searchParams.set('redirect_uri', window.location.origin);
    authUrl.searchParams.set('response_type', 'token');
    authUrl.searchParams.set('scope', 'openid email profile');
    authUrl.searchParams.set('prompt', 'select_account');
    authUrl.searchParams.set('include_granted_scopes', 'true');
    authUrl.searchParams.set('state', csrfState);

    window.location.assign(authUrl.toString());
  };

  const startGoogleOAuthFlow = async (clientIdOverride?: string) => {
    const cid = (clientIdOverride ?? activeGoogleClientId).trim();
    setGoogleError('');
    setGooglePopupBlocked(false);

    if (!isValidGoogleClientId(cid)) {
      setGoogleSetupError('');
      setGoogleClientIdDraft(cid);
      setShowGoogleSetupModal(true);
      return;
    }

    setGoogleLoading(true);
    // Timeout tự động phục hồi nút sau 20s nếu popup bị đóng hoặc mạng chậm
    const safetyTimeout = setTimeout(() => {
      setGoogleLoading(false);
    }, 20000);

    try {
      await loadGoogleIdentityServices();
      const oauth2 = window.google?.accounts?.oauth2;
      if (!oauth2) {
        clearTimeout(safetyTimeout);
        throw new Error('Không thể khởi tạo Google OAuth 2.0 Client.');
      }

      const tokenClient = oauth2.initTokenClient({
        client_id: cid,
        scope: 'openid email profile',
        prompt: 'select_account',
        callback: (tokenResponse) => {
          clearTimeout(safetyTimeout);
          if (tokenResponse?.error) {
            setGoogleLoading(false);
            setGoogleError(
              tokenResponse.error === 'access_denied'
                ? 'Bạn đã từ chối cấp quyền truy cập tài khoản Google.'
                : tokenResponse.error_description || `Google từ chối đăng nhập (${tokenResponse.error}).`
            );
            return;
          }
          if (tokenResponse?.access_token) {
            void exchangeGoogleTokenWithBackend(tokenResponse.access_token, selectedRole, cid);
          } else {
            setGoogleLoading(false);
            setGoogleError('Google không trả về Access Token hợp lệ.');
          }
        },
        error_callback: (err) => {
          clearTimeout(safetyTimeout);
          setGoogleLoading(false);
          if (err?.type === 'popup_failed_to_open') {
            setGooglePopupBlocked(true);
            setGoogleError(
              'Trình duyệt đã chặn cửa sổ bật lên (popup) của Google. Hãy cho phép popup hoặc chuyển hướng sang accounts.google.com.'
            );
          } else if (err?.type === 'popup_closed') {
            setGoogleError('Cửa sổ đăng nhập Google đã được đóng trước khi hoàn tất.');
          } else {
            setGoogleError(err?.message || 'Không thể mở cửa sổ xác thực Google OAuth 2.0.');
          }
        },
      });

      tokenClient.requestAccessToken({ prompt: 'select_account' });
    } catch (err: any) {
      clearTimeout(safetyTimeout);
      setGoogleLoading(false);
      setGoogleError(err?.message || 'Không thể kết nối tới Google Identity Services.');
    }
  };

  const handleSaveGoogleClientId = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = googleClientIdDraft.trim();
    setGoogleSetupError('');

    if (!isValidGoogleClientId(cleaned)) {
      setGoogleSetupError(
        'Google OAuth Client ID chưa đúng định dạng (ví dụ: 1234567890-abcdef.apps.googleusercontent.com).'
      );
      return;
    }

    const safeClientId = normalizeAllowlistedAscii(cleaned, 200);
    try {
      localStorage.setItem('quizgen_google_client_id', safeClientId);
    } catch {
      // Ignore storage error
    }
    setCustomGoogleClientId(safeClientId);
    setShowGoogleSetupModal(false);
    void startGoogleOAuthFlow(safeClientId);
  };

  // ─── Xác nhận Học vị & Họ tên sau khi đăng nhập bằng Google ─────────────
  const handleConfirmGoogleOnboarding = async (skipTitle = false) => {
    if (!pendingGoogleUser) return;

    const finalName = googleFullNameDraft.trim();
    if (!finalName) {
      setGoogleOnboardingError('Vui lòng nhập họ và tên hiển thị của bạn.');
      return;
    }

    const finalRole: UserRole = googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection'
      ? googleRoleDraft
      : pendingGoogleUser.role;
    const finalTitle = finalRole === 'student' ? 'Sinh viên' : (skipTitle ? '' : googleAcademicTitleDraft.trim());
    const finalDept = googleDepartmentDraft.trim() || pendingGoogleUser.department || 'Khoa Công nghệ Thông tin';

    if (finalRole === 'lecturer' && (googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection')) {
      if (!googleProofFileData && googleProofNote.trim().length < 5) {
        setGoogleOnboardingError('Với vai trò Giảng viên, vui lòng tải lên ảnh/PDF minh chứng hoặc ghi chú xác minh công tác.');
        return;
      }
    }

    setGoogleOnboardingSubmitting(true);
    setGoogleOnboardingError('');
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      if (googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection') {
        const res = await fetch(`${API_BASE}/auth/google/complete-role`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: pendingGoogleUser.email,
            role: finalRole,
            full_name: finalName,
            student_code: googleStudentCodeDraft.trim(),
            academic_title: finalTitle,
            university: googleUniversityDraft.trim(),
            department: finalDept,
            proof_file_data: finalRole === 'lecturer' ? googleProofFileData : undefined,
            proof_file_name: finalRole === 'lecturer' ? googleProofFileName : undefined,
            proof_note: finalRole === 'lecturer' ? googleProofNote.trim() : undefined,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          setGoogleOnboardingError(data?.detail || 'Không thể hoàn tất đăng ký vai trò.');
          return;
        }
        if (data.pending_approval || data.status === 'pending_approval') {
          // Tự động đăng xuất và quay về màn hình đăng nhập chờ duyệt
          apiClient.clearAuth();
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_user');
          sessionStorage.removeItem('quizgen_user');
          setShowGoogleOnboardingModal(false);
          setPendingGoogleUser(null);
          setGoogleError(
            data.message ||
              'Đã gửi minh chứng Giảng viên. Tài khoản tạm đăng xuất cho đến khi được Quanta AI / Admin phê duyệt.'
          );
          return;
        }
        if (data.access_token) {
          apiClient.setTokens(data.access_token, data.refresh_token || null);
          localStorage.setItem('quizgen_token', data.access_token);
          localStorage.setItem('quizgen_auth_token', data.access_token);
        }
      }
    } finally {
      setGoogleOnboardingSubmitting(false);
    }

    const finalizedUser: UserProfile = {
      ...pendingGoogleUser,
      role: finalRole,
      roleLabel:
        finalRole === 'student'
          ? 'Học sinh / Sinh viên'
          : finalRole === 'head_of_department'
          ? 'Trưởng bộ môn'
          : 'Giảng viên',
      fullName: finalName,
      academicTitle: finalTitle,
      university: googleUniversityDraft.trim() || pendingGoogleUser.university,
      department: finalDept,
      faculty: finalDept,
      status: 'active',
    };

    try {
      const profiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
      profiles[finalizedUser.email.toLowerCase()] = {
        fullName: finalName,
        academicTitle: finalTitle,
        department: finalDept,
      };
      localStorage.setItem('quizgen_google_profiles', JSON.stringify(profiles));
    } catch {}

    const storedRaw = localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token') || '';
    const storedAuthToken = (!isMockAuthAllowedClient() && storedRaw.startsWith('mock-jwt-')) ? '' : storedRaw;

    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      await fetch(`${API_BASE}/auth/profile`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          ...(storedAuthToken ? { Authorization: `Bearer ${storedAuthToken}` } : {}),
        },
        body: JSON.stringify({
          email: finalizedUser.email,
          full_name: finalName,
          academic_title: finalTitle,
          department: finalDept,
          university: finalizedUser.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
        }),
      });
    } catch {}

    const sesRaw = sessionStorage.getItem('quizgen_auth_token') || sessionStorage.getItem('quizgen_token') || '';
    const validSes = (!isMockAuthAllowedClient() && sesRaw.startsWith('mock-jwt-')) ? '' : sesRaw;
    const gToken =
      storedAuthToken ||
      validSes ||
      (isMockAuthAllowedClient() ? `mock-jwt-google-${finalizedUser.id || 'usr'}-${Date.now()}` : '');
    if (!gToken) {
      setGoogleOnboardingError('Phiên đăng nhập Google chưa nhận được JWT hợp lệ từ máy chủ. Vui lòng đăng nhập lại.');
      return;
    }
    saveUserSession(finalizedUser, gToken, rememberMe);
    appendSecurityAuditLog(
      finalizedUser.email,
      'GOOGLE_PROFILE_CONFIRMED',
      `Xác nhận hồ sơ Google: ${finalTitle ? finalTitle + ' ' : ''}${finalName} (${finalDept})`,
      'info'
    );
    setShowGoogleOnboardingModal(false);
    setPendingGoogleUser(null);
    onLogin(finalizedUser);
  };

  // ─── Xác thực Bước 2A: Gửi mã OTP 6 số về Email cá nhân của Admin ────────
  const handleSendAdmin2FAOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!pendingAdminUser) return;

    const cleanPersonal = admin2FAPersonalEmail.trim().toLowerCase();
    setAdmin2FAError('');
    setAdmin2FAInfo('');

    if (!cleanPersonal || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanPersonal)) {
      setAdmin2FAError('Vui lòng nhập địa chỉ email cá nhân hợp lệ của Quản trị viên.');
      return;
    }

    setAdmin2FASendingOtp(true);
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/admin/2fa/send-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          admin_email: pendingAdminUser.email,
          personal_email: cleanPersonal,
        }),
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

  // ─── Xác thực Bước 2B: Kiểm tra mã OTP đã gửi về Email cá nhân của Admin ─
  const handleVerifyAdmin2FA = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pendingAdminUser) return;

    const cleanPin = admin2FAPin.trim();
    const cleanPersonal = admin2FAPersonalEmail.trim().toLowerCase();

    if (cleanPin.length !== 6) {
      setAdmin2FAError('Vui lòng nhập đủ 6 chữ số mã OTP đã gửi về email cá nhân.');
      return;
    }

    setAdmin2FAVerifying(true);
    setAdmin2FAError('');
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/admin/2fa/verify-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          admin_email: pendingAdminUser.email,
          personal_email: cleanPersonal,
          otp: cleanPin,
        }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        const nextCount = admin2FAFailedCount + 1;
        setAdmin2FAFailedCount(nextCount);
        if (nextCount >= 3) {
          setShowAdmin2FAModal(false);
          setPendingAdminUser(null);
          setPendingAdminTokens(null);
          setLockoutSeconds(LOCKOUT_DURATION_SECONDS);
          appendSecurityAuditLog(
            pendingAdminUser.email,
            'ADMIN_2FA_BRUTEFORCE_LOCKOUT',
            'CẢNH BÁO ĐỎ: Nhập sai OTP 2FA Admin 3 lần liên tiếp — Khóa phiên 60 giây!',
            'critical'
          );
          setErrors({
            general:
              'CẢNH BÁO AN NINH: Nhập sai OTP 2FA quá 3 lần. Cổng đăng nhập tạm khóa 60 giây.',
          });
        } else {
          appendSecurityAuditLog(
            pendingAdminUser.email,
            'ADMIN_2FA_PIN_FAILED',
            `Nhập sai OTP 2FA Admin (${nextCount}/3) tới ${cleanPersonal}.`,
            'warning'
          );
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
      apiClient.setTokens(realAccess, realRefresh || null);
      localStorage.setItem('quizgen_token', realAccess);
      localStorage.setItem('quizgen_auth_token', realAccess);

      const verifiedAdmin: UserProfile = {
        ...pendingAdminUser,
        role: 'admin',
        roleLabel: 'Quản trị Hệ thống',
        twoFactorVerified: true,
      };

      saveUserSession(verifiedAdmin, realAccess, rememberMe, realRefresh);
      appendSecurityAuditLog(
        verifiedAdmin.email,
        'ADMIN_2FA_LOGIN_VERIFIED',
        `Xác thực 2FA qua email cá nhân (${cleanPersonal}) thành công — Mở Cổng Quản Trị.`,
        'info'
      );
      setShowAdmin2FAModal(false);
      setPendingAdminUser(null);
      setPendingAdminTokens(null);
      onLogin(verifiedAdmin);
    } catch (err: any) {
      setAdmin2FAError(err?.message || 'Lỗi xác minh mã OTP.');
    } finally {
      setAdmin2FAVerifying(false);
    }
  };

  return (
    <div className="w-full min-h-full bg-[#f4f7f9] text-slate-800 flex flex-col justify-between selection:bg-[#008689]/20 selection:text-[#006d70] relative overflow-x-hidden">
      {/* Crisp Seasonal Background */}
      {currentTheme?.cardImage && (
        <div className="fixed inset-0 pointer-events-none select-none z-0 overflow-hidden" aria-hidden="true">
          <img
            src={currentTheme.cardImage}
            alt=""
            className="w-full h-full object-cover object-center opacity-75"
          />
          <div
            className="absolute inset-0"
            style={{
              background: 'radial-gradient(circle at center, rgba(244,247,249,0.28) 0%, rgba(244,247,249,0.16) 65%, rgba(244,247,249,0.08) 100%)',
            }}
          />
        </div>
      )}

      {/* Two-Column Equal-Height Container: Showcase Left + Login Card Right */}
      <div className="flex-1 flex items-center justify-center px-3 sm:px-6 py-4 sm:py-8 relative z-10">
        <div className="w-full max-w-6xl grid grid-cols-1 lg:grid-cols-12 gap-4 lg:gap-6 items-stretch">
          <div className="lg:col-span-7 flex order-2 lg:order-1">
            <AuthShowcasePanel
              accentColor={currentTheme.colors.primary}
              secondaryColor={currentTheme.colors.accent}
              seasonLabel={activeThemeId !== 'default' ? currentTheme.seasonLabel : undefined}
            />
          </div>

          <div className="lg:col-span-5 flex flex-col order-1 lg:order-2">
            {/* Login Card */}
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

            {!isLocked && errors.general && failedAttempts < 3 && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs space-y-2">
                <div className="flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-[#da1c2d] mt-0.5" />
                  <span>{errors.general}</span>
                </div>
                {(lockedAccountReason || errors.general.toLowerCase().includes('khóa')) && (
                  <button
                    type="button"
                    data-testid="login-locked-support-btn"
                    onClick={() => setShowUnlockSupportModal(true)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-rose-300 text-[#da1c2d] hover:bg-rose-100 font-bold text-[11px] cursor-pointer shadow-2xs"
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span>Gửi hỗ trợ mở khóa tài khoản</span>
                  </button>
                )}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4 lg:space-y-5" noValidate>
              {/* Email Field */}
              <div className="space-y-1.5">
                <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700">
                  Email tài khoản
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="login-email"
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
                    onClick={() => {
                      setForgotEmail(email.trim());
                      setForgotStep(1);
                      setForgotError('');
                      setForgotOtp('');
                      setForgotDevOtp('');
                      setForgotNewPass('');
                      setForgotConfirmPass('');
                      setShowForgotNewPass(false);
                      setShowForgotModal(true);
                    }}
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
                  onClick={() => void startGoogleOAuthFlow()}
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

                {!envGoogleClientId && (
                  <button
                    type="button"
                    data-testid="login-google-setup-btn"
                    onClick={() => {
                      setGoogleSetupError('');
                      setGoogleClientIdDraft(customGoogleClientId);
                      setShowGoogleSetupModal(true);
                    }}
                    title="Cấu hình Google OAuth Client ID"
                    className="p-2.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-500 hover:text-[#008689] transition-colors shrink-0"
                  >
                    <Settings className="w-4 h-4" />
                  </button>
                )}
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
                      onClick={() => redirectToGoogleOAuthPage()}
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
          </div>
        </div>
      </div>

      {/* Forgot Password Modal (2-Step OTP & Password Reset) */}
      {showForgotModal && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl space-y-4 animate-slideUp">
            <button
              type="button"
              data-testid="login-forgot-close-btn"
              onClick={() => {
                setShowForgotModal(false);
                setForgotStep(1);
                clearSavedForgotSession();
              }}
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
              <form onSubmit={handleRequestResetOtp} className="space-y-3" noValidate>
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
              <form onSubmit={handleConfirmResetPassword} className="space-y-3" noValidate>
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
                      onClick={handleRequestResetOtp}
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
                  onClick={() => {
                    setShowForgotModal(false);
                    setForgotStep(1);
                    clearSavedForgotSession();
                  }}
                  className="w-full py-2.5 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#1d999d] transition-colors shadow-md shadow-[#008689]/20"
                >
                  Đăng nhập bằng mật khẩu mới ngay
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Google OAuth 2.0 Client ID Configuration Modal (Only when Client ID not yet configured) */}
      {showGoogleSetupModal && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-slideUp"
          onClick={() => setShowGoogleSetupModal(false)}
        >
          <div
            className="w-full max-w-lg rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-6 py-4 bg-[#f8fbfc] border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-white border border-slate-200 flex items-center justify-center shadow-sm shrink-0">
                  <GoogleLogo className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900 leading-tight">
                    Liên kết Google OAuth 2.0 Client ID
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    Kết nối trực tiếp trang xác thực chính thức accounts.google.com
                  </p>
                </div>
              </div>
              <button
                type="button"
                data-testid="login-google-modal-close-btn"
                onClick={() => setShowGoogleSetupModal(false)}
                aria-label="Đóng cửa sổ cấu hình Google"
                className="w-8 h-8 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSaveGoogleClientId} className="p-6 space-y-4 max-h-[82vh] overflow-y-auto">
              <div className="p-3.5 rounded-xl bg-[#e0f7fa]/50 border border-[#008689]/25 text-xs text-slate-700 space-y-2 leading-relaxed">
                <p className="font-bold text-slate-900">
                  Vì lý do bảo mật OAuth 2.0, Google yêu cầu đăng ký Client ID gắn với tên miền ứng dụng:
                </p>
                <ol className="list-decimal list-inside space-y-1 text-[11px] text-slate-600">
                  <li>
                    Mở{' '}
                    <a
                      href="https://console.cloud.google.com/apis/credentials"
                      target="_blank"
                      rel="noreferrer"
                      className="text-[#008689] hover:text-[#1d999d] font-semibold underline inline-flex items-center gap-1"
                    >
                      Google Cloud Console → Credentials
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </li>
                  <li>
                    Chọn <strong className="text-slate-900">Create Credentials → OAuth client ID</strong> → Loại{' '}
                    <strong className="text-slate-900">Web application</strong>.
                  </li>
                  <li>
                    Trong cả <strong className="text-slate-900">Authorized JavaScript origins</strong> và{' '}
                    <strong className="text-slate-900">Authorized redirect URIs</strong>, thêm origin hiện tại:
                  </li>
                </ol>

                <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-white border border-slate-200">
                  <code className="text-xs font-mono text-[#008689] font-semibold truncate">
                    {typeof window !== 'undefined' ? window.location.origin : ''}
                  </code>
                  <button
                    type="button"
                    data-testid="login-google-copy-origin-btn"
                    onClick={() => {
                      const originStr =
                        typeof window !== 'undefined' ? window.location.origin : '';
                      void navigator.clipboard?.writeText(originStr);
                      setCopiedOrigin(true);
                      window.setTimeout(() => setCopiedOrigin(false), 1800);
                    }}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-100 hover:bg-[#e0f7fa] text-[11px] font-semibold text-slate-700 hover:text-[#008689] transition-colors shrink-0"
                  >
                    {copiedOrigin ? (
                      <>
                        <Check className="w-3 h-3 text-emerald-600" />
                        <span>Đã chép</span>
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3" />
                        <span>Sao chép</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              {googleSetupError && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-[#da1c2d] flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 text-[#da1c2d] shrink-0 mt-0.5" />
                  <span>{googleSetupError}</span>
                </div>
              )}

              <div className="space-y-1.5">
                <label className="block text-xs font-bold text-slate-700">
                  Google OAuth 2.0 Client ID <span className="text-[#da1c2d]">*</span>
                </label>
                <input
                  data-testid="login-google-client-id-input"
                  type="text"
                  autoFocus
                  value={googleClientIdDraft}
                  onChange={(e) => {
                    setGoogleClientIdDraft(e.target.value);
                    if (googleSetupError) setGoogleSetupError('');
                  }}
                  placeholder="1234567890-xxxxxxxx.apps.googleusercontent.com"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20 text-xs font-mono text-slate-900 placeholder-slate-400 outline-none transition-all"
                />
                <p className="text-[11px] text-slate-500">
                  Mẹo: Bạn cũng có thể cấu hình cố định biến{' '}
                  <code className="text-slate-700 font-semibold">VITE_GOOGLE_CLIENT_ID</code> trong file{' '}
                  <code className="text-slate-700 font-semibold">.env</code> ở thư mục gốc.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                {customGoogleClientId && (
                  <button
                    type="button"
                    data-testid="login-google-clear-id-btn"
                    onClick={() => {
                      try {
                        localStorage.removeItem('quizgen_google_client_id');
                      } catch {
                        // Ignore storage errors
                      }
                      setCustomGoogleClientId('');
                      setGoogleClientIdDraft('');
                      setShowGoogleSetupModal(false);
                    }}
                    className="px-3 py-2.5 rounded-xl text-xs font-semibold text-[#da1c2d] bg-rose-50 hover:bg-rose-100 border border-rose-200 transition-colors"
                  >
                    Xóa Client ID
                  </button>
                )}
                <button
                  type="button"
                  data-testid="login-google-cancel-btn"
                  onClick={() => setShowGoogleSetupModal(false)}
                  className="px-4 py-2.5 rounded-xl text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 transition-colors"
                >
                  Đóng
                </button>
                <button
                  type="submit"
                  data-testid="login-google-save-btn"
                  className="flex-1 py-2.5 px-4 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#1d999d] shadow-md shadow-[#008689]/20 transition-all flex items-center justify-center gap-2"
                >
                  <GoogleLogo className="w-4 h-4 bg-white rounded-full p-0.5" />
                  <span>Lưu & Kết nối Google ngay</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Admin 2-Factor Authentication (OTP via Admin Personal Email) Shield Modal */}
      {showAdmin2FAModal && pendingAdminUser && (
        <div className="fixed inset-0 z-[110] flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-2xl border-2 border-[#008689] bg-white p-6 shadow-2xl space-y-4">
            <button
              type="button"
              data-testid="login-2fa-close-btn"
              onClick={() => {
                setShowAdmin2FAModal(false);
                setPendingAdminUser(null);
                setPendingAdminTokens(null);
              }}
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
              <form onSubmit={handleSendAdmin2FAOtp} className="space-y-4" noValidate>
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
                    onClick={() => {
                      setShowAdmin2FAModal(false);
                      setPendingAdminUser(null);
                      setPendingAdminTokens(null);
                    }}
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
              <form onSubmit={handleVerifyAdmin2FA} className="space-y-4" noValidate>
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
                      onClick={() => handleSendAdmin2FAOtp()}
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
                    onClick={() => {
                      setShowAdmin2FAModal(false);
                      setPendingAdminUser(null);
                      setPendingAdminTokens(null);
                    }}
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
      )}

      {/* Google Post-Login Academic Title & Name Confirmation Modal */}
      {showGoogleOnboardingModal && pendingGoogleUser && (
        <div className="fixed inset-0 z-[115] flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-sm animate-slideUp">
          <div className="relative w-full max-w-lg max-h-[92vh] flex flex-col overflow-hidden rounded-2xl border-2 border-[#008689] bg-white shadow-2xl">
            <div className="flex items-center gap-3 px-5 py-3.5 border-b border-slate-100 shrink-0 bg-white">
              {pendingGoogleUser.avatarUrl ? (
                <img
                  src={pendingGoogleUser.avatarUrl}
                  alt={pendingGoogleUser.fullName}
                  referrerPolicy="no-referrer"
                  className="w-10 h-10 rounded-xl object-cover border border-slate-200 shrink-0"
                />
              ) : (
                <div className="w-10 h-10 rounded-xl bg-[#e0f7fa] border border-[#008689]/25 text-[#008689] flex items-center justify-center shrink-0">
                  <GraduationCap className="w-5 h-5" />
                </div>
              )}
              <div className="min-w-0">
                <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 mb-0.5">
                  <CheckCircle2 className="w-3 h-3" />
                  Đã đăng nhập Google
                </span>
                <h3 className="text-sm sm:text-base font-extrabold text-slate-900 leading-tight">
                  Chọn Học vị &amp; Tên hiển thị
                </h3>
                <p className="text-[11px] text-slate-500 truncate">{pendingGoogleUser.email}</p>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void handleConfirmGoogleOnboarding(false);
              }}
              className="flex flex-col flex-1 min-h-0 overflow-hidden"
            >
              <div className="flex-1 overflow-y-auto px-5 py-3.5 space-y-3">
                {googleOnboardingError && (
                  <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{googleOnboardingError}</span>
                  </div>
                )}

                {/* Chọn vai trò lần đầu đăng nhập Google */}
                {(googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection') && (
                  <div className="space-y-1">
                    <label className="block text-xs font-bold text-slate-700">
                      Bạn đăng ký sử dụng với vai trò nào?
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        data-testid="login-onboarding-role-student-btn"
                        onClick={() => {
                          setGoogleRoleDraft('student');
                          setGoogleOnboardingError('');
                        }}
                        className={`p-2 rounded-xl border-2 text-left transition-all cursor-pointer ${
                          googleRoleDraft === 'student'
                            ? 'border-[#008689] bg-teal-50/80'
                            : 'border-slate-200 bg-white'
                        }`}
                      >
                        <div className="text-xs font-extrabold text-slate-900">Học sinh / Sinh viên</div>
                        <div className="text-[10px] text-emerald-700 font-semibold mt-0.5">Miễn phí 100% · Vào ngay</div>
                      </button>
                      <button
                        type="button"
                        data-testid="login-onboarding-role-lecturer-btn"
                        onClick={() => {
                          setGoogleRoleDraft('lecturer');
                          setGoogleOnboardingError('');
                        }}
                        className={`p-2 rounded-xl border-2 text-left transition-all cursor-pointer ${
                          googleRoleDraft === 'lecturer'
                            ? 'border-[#008689] bg-teal-50/80'
                            : 'border-slate-200 bg-white'
                        }`}
                      >
                        <div className="text-xs font-extrabold text-slate-900">Giảng viên</div>
                        <div className="text-[10px] text-amber-700 font-semibold mt-0.5">Nộp minh chứng · Duyệt AI</div>
                      </button>
                    </div>
                  </div>
                )}

                {googleRoleDraft === 'student' && (googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection') ? (
                  <div className="space-y-1">
                    <label className="block text-xs font-bold text-slate-700">
                      Mã Học sinh / Sinh viên (tùy chọn)
                    </label>
                    <input
                      data-testid="login-onboarding-student-code-input"
                      type="text"
                      value={googleStudentCodeDraft}
                      onChange={(e) => setGoogleStudentCodeDraft(e.target.value)}
                      placeholder="VD: 2251120001"
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] text-xs text-slate-900 outline-none"
                    />
                  </div>
                ) : (
                  <>
                {/* Chọn Học vị */}
                <div className="space-y-1">
                  <label className="block text-xs font-bold text-slate-700">
                    Học vị của bạn
                  </label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {[
                      { value: '', label: 'Không chọn' },
                      { value: 'CN.', label: 'CN.' },
                      { value: 'KS.', label: 'KS.' },
                      { value: 'ThS.', label: 'ThS.' },
                      { value: 'TS.', label: 'TS.' },
                      { value: 'PGS. TS.', label: 'PGS. TS.' },
                      { value: 'GS. TS.', label: 'GS. TS.' },
                    ].map((item, idx) => {
                      const isSelected = googleAcademicTitleDraft === item.value;
                      return (
                        <button
                          key={item.label}
                          type="button"
                          data-testid={`login-onboarding-title-btn-${idx}`}
                          onClick={() => setGoogleAcademicTitleDraft(item.value)}
                          className={`py-1.5 px-2 rounded-xl text-xs font-bold border transition-all ${
                            isSelected
                              ? 'bg-[#008689] text-white border-[#008689] shadow-sm'
                              : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-[#008689]/50 hover:bg-white'
                          }`}
                        >
                          {item.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {(googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection') && (
                  <div className="p-2.5 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2">
                    <div className="text-[11px] text-amber-900 font-semibold">
                      Minh chứng Giảng viên (hỗ trợ cả email cá nhân @gmail.com — Quanta AI sơ loại &amp; chuyển Admin duyệt)
                    </div>
                    <input
                      data-testid="login-onboarding-university-input"
                      type="text"
                      value={googleUniversityDraft}
                      onChange={(e) => setGoogleUniversityDraft(e.target.value)}
                      placeholder="Trường đang công tác..."
                      className="w-full px-3 py-1.5 rounded-xl bg-white border border-amber-200 text-xs text-slate-900 outline-none"
                    />
                    <input
                      ref={googleProofInputRef}
                      data-testid="login-onboarding-proof-file-input"
                      type="file"
                      accept="image/png,image/jpeg,image/webp,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        e.target.value = '';
                        if (!f) return;
                        const reader = new FileReader();
                        reader.onload = () => {
                          if (typeof reader.result === 'string') {
                            setGoogleProofFileData(reader.result);
                            setGoogleProofFileName(f.name);
                            setGoogleOnboardingError('');
                          }
                        };
                        reader.readAsDataURL(f);
                      }}
                    />
                    <button
                      type="button"
                      data-testid="login-onboarding-proof-upload-btn"
                      onClick={() => googleProofInputRef.current?.click()}
                      className="w-full py-1.5 px-3 rounded-xl bg-white border border-dashed border-amber-400 text-xs font-bold text-amber-900 cursor-pointer"
                    >
                      {googleProofFileName ? `Đã chọn: ${googleProofFileName}` : 'Tải lên ảnh / PDF minh chứng Giảng viên'}
                    </button>
                    <textarea
                      data-testid="login-onboarding-proof-note-textarea"
                      rows={1}
                      value={googleProofNote}
                      onChange={(e) => setGoogleProofNote(e.target.value)}
                      placeholder="Ghi chú xác minh (Mã cán bộ, Bộ môn...)"
                      className="w-full px-3 py-1.5 rounded-xl bg-white border border-amber-200 text-xs text-slate-900 outline-none resize-none"
                    />
                  </div>
                )}
                  </>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {/* Xác nhận Họ và Tên chuẩn Việt Nam */}
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <label className="text-xs font-bold text-slate-700 truncate">
                        Họ và tên hiển thị
                      </label>
                      <button
                        type="button"
                        data-testid="login-onboarding-reverse-name-btn"
                        onClick={() => {
                          const parts = googleFullNameDraft.trim().split(/\s+/);
                          if (parts.length > 1) {
                            setGoogleFullNameDraft(parts.reverse().join(' '));
                          }
                        }}
                        className="text-[11px] font-semibold text-[#008689] hover:underline shrink-0"
                      >
                        Đảo ngược tên
                      </button>
                    </div>
                    <input
                      data-testid="login-onboarding-fullname-input"
                      type="text"
                      value={googleFullNameDraft}
                      onChange={(e) => {
                        setGoogleFullNameDraft(e.target.value);
                        setGoogleOnboardingError('');
                      }}
                      placeholder="Ví dụ: Đàng Bảo Bích Hân"
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20 text-xs font-semibold text-slate-900 outline-none transition-all"
                    />
                  </div>

                  {/* Khoa / Đơn vị */}
                  <div className="space-y-1">
                    <label className="block text-xs font-bold text-slate-700">
                      Khoa / Bộ môn công tác
                    </label>
                    <input
                      data-testid="login-onboarding-department-input"
                      type="text"
                      value={googleDepartmentDraft}
                      onChange={(e) => setGoogleDepartmentDraft(e.target.value)}
                      placeholder="Khoa Công nghệ Thông tin"
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20 text-xs text-slate-900 outline-none transition-all"
                    />
                  </div>
                </div>

                {/* Live Preview */}
                <div className="px-3 py-2 rounded-xl bg-[#e0f7fa]/60 border border-[#008689]/25 text-xs flex items-center justify-between">
                  <span className="text-slate-600">Tên sẽ hiển thị:</span>
                  <strong className="text-[#006d70]">
                    {googleAcademicTitleDraft ? `${googleAcademicTitleDraft} ` : ''}
                    {googleFullNameDraft.trim() || '...'}
                  </strong>
                </div>
              </div>

              <div className="flex items-center gap-2 px-5 py-3 border-t border-slate-100 bg-slate-50/70 shrink-0">
                <button
                  type="button"
                  data-testid="login-onboarding-skip-btn"
                  onClick={() => void handleConfirmGoogleOnboarding(true)}
                  className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-200/80 hover:bg-slate-200 transition-colors cursor-pointer"
                >
                  Bỏ qua học vị
                </button>
                <button
                  type="submit"
                  data-testid="login-onboarding-submit-btn"
                  disabled={googleOnboardingSubmitting}
                  className="flex-1 py-2 px-4 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#006d70] transition-colors flex items-center justify-center gap-2 shadow-sm disabled:opacity-50 cursor-pointer"
                >
                  <span>{googleOnboardingSubmitting ? 'Đang xác minh...' : 'Xác nhận & Vào hệ thống'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      <LockedAccountSupportModal
        isOpen={showUnlockSupportModal}
        initialEmail={lockedAccountEmail || email}
        lockReason={lockedAccountReason || errors.general}
        onClose={() => setShowUnlockSupportModal(false)}
      />
    </div>
  );
};
