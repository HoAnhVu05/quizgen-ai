import { UserProfile, UserRole } from '../../types';
import { formatAuthNetworkErrorMessage, isMockAuthAllowedClient } from '../../services/apiClient';
import { serializeSafeStorageObject } from '../../utils/safeStorageValue';
import {
  appendSecurityAuditLog,
  LOCKOUT_DURATION_SECONDS,
  mapBackendUserToProfile,
  MAX_FAILED_ATTEMPTS,
  RoleConfig,
  ROLES,
  saveUserSession,
  writeStoredLockoutEntry,
} from './authHelpers';

export interface LoginSubmitContext {
  normalizedEmail: string;
  password: string;
  selectedRole: UserRole;
  currentRoleConfig: RoleConfig;
  rememberMe: boolean;
  setIsLoading: (v: boolean) => void;
  setErrors: (e: { email?: string; password?: string; general?: string }) => void;
  setFailedAttempts: (n: number) => void;
  setLockoutUntilMs: (ms: number) => void;
  setLockoutSeconds: (s: number) => void;
  setLockedAccountEmail: (e: string) => void;
  setLockedAccountReason: (r: string) => void;
  recordFailedAttempt: (customErrorMessage?: string, overrideRemaining?: number | null) => void;
  openAdmin2FAModal: (user: UserProfile, tokens: { accessToken: string; refreshToken: string } | null) => void;
  onLogin: (user: UserProfile) => void;
}

export async function performCredentialLogin(ctx: LoginSubmitContext): Promise<void> {
  const {
    normalizedEmail,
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
    openAdmin2FAModal,
    onLogin,
  } = ctx;

  try {
    const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
    let authenticatedUser: UserProfile | null = null;
    let backendFailed = false;
    let backendAccessToken = '';
    let backendRefreshToken = '';
    let backendMoodleSession: Record<string, string> | null = null;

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
          if (data.moodle_session?.wsToken && data.moodle_session?.moodleUrl) {
            backendMoodleSession = {
              moodleUrl: String(data.moodle_session.moodleUrl),
              institutionName: String(data.moodle_session.institutionName || 'Moodle / Courses'),
              wsToken: String(data.moodle_session.wsToken),
              username: String(data.moodle_session.username || ''),
            };
          }
          if (data.user) {
            const u = data.user;
            const resolvedEmail = u.email || normalizedEmail;
            const emailPrefix = resolvedEmail.split('@')[0];
            const resolvedRole = (u.role as UserRole) || selectedRole;
            authenticatedUser = mapBackendUserToProfile(u, {
              id: u.id || `usr-${Date.now()}`,
              fullName: u.full_name || emailPrefix || currentRoleConfig.defaultName,
              email: resolvedEmail,
              academicTitle: u.academic_title ?? currentRoleConfig.defaultTitle,
              department: u.department || currentRoleConfig.defaultDept,
              faculty: u.faculty || u.department || currentRoleConfig.defaultDept,
              university: u.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
              role: resolvedRole,
              roleLabel:
                resolvedRole === 'head_of_department'
                  ? 'Trưởng bộ môn'
                  : resolvedRole === 'admin'
                  ? 'Quản trị Khảo thi'
                  : 'Giảng viên',
            });
          }
        }
      } else if (res.status >= 500 || res.status === 530) {
        backendFailed = true;
      } else {
        const errData = await res.json().catch(() => ({}));
        const detailObj = errData && typeof errData.detail === 'object' ? errData.detail : null;
        const errMsg =
          (detailObj && (detailObj.message || detailObj.detail)) ||
          (typeof errData.detail === 'string' ? errData.detail : '') ||
          'Email hoặc mật khẩu không chính xác.';

        if (res.status === 429) {
          const retrySec = Math.max(
            1,
            Number(detailObj?.retry_after_seconds) ||
              Number(res.headers.get('Retry-After')) ||
              LOCKOUT_DURATION_SECONDS
          );
          const until = Date.now() + retrySec * 1000;
          setLockoutUntilMs(until);
          setLockoutSeconds(retrySec);
          setFailedAttempts(MAX_FAILED_ATTEMPTS);
          writeStoredLockoutEntry(normalizedEmail, {
            lockoutUntilMs: until,
            failedAttempts: MAX_FAILED_ATTEMPTS,
          });
          setErrors({ general: errMsg });
          setIsLoading(false);
          return;
        }

        if (res.status === 403) {
          setLockedAccountEmail(normalizedEmail);
          setLockedAccountReason(errMsg);
          setErrors({ general: errMsg });
          setIsLoading(false);
          appendSecurityAuditLog(normalizedEmail, 'BLOCKED_LOCKED_USER_LOGIN', errMsg, 'critical');
          return;
        }

        const remHeader = res.headers.get('X-Login-Remaining-Attempts');
        const remVal = remHeader !== null && remHeader !== '' ? Number(remHeader) : null;
        setErrors({ general: errMsg });
        setIsLoading(false);
        recordFailedAttempt(errMsg, remVal);
        return;
      }
    } catch {
      backendFailed = true;
    }

    // ─── 2. Fallback Xác thực Nghiêm ngặt (Chỉ cho phép Localhost Dev khi Backend tắt) ─
    if (!authenticatedUser && backendFailed) {
      if (!isMockAuthAllowedClient()) {
        setIsLoading(false);
        setErrors({ general: formatAuthNetworkErrorMessage() });
        return;
      }
      const registeredUsers: Array<UserProfile & { password?: string }> = JSON.parse(
        localStorage.getItem('quizgen_registered_users') || '[]'
      );
      const foundUser = registeredUsers.find((u) => u.email.toLowerCase() === normalizedEmail);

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
        const isAdminAccount = normalizedEmail === 'quizgen.ai.team@gmail.com';
        const matchedRole = isAdminAccount ? ROLES[2] : undefined;
        if (matchedRole) {
          let expectedPass = matchedRole.defaultPass;
          try {
            const overrides = JSON.parse(localStorage.getItem('quizgen_password_overrides') || '{}');
            if (overrides[normalizedEmail]) expectedPass = overrides[normalizedEmail];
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
          setIsLoading(false);
          recordFailedAttempt('Tài khoản email này chưa được đăng ký trong hệ thống QuizGen AI.');
          return;
        }
      }
    }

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
          setErrors({ general: 'Tài khoản này đang bị tạm khóa bởi Quản trị viên Hệ thống.' });
          return;
        }
        if (localMatch?.role) {
          authenticatedUser.role = localMatch.role;
          authenticatedUser.roleLabel =
            localMatch.role === 'admin' ? 'Quản trị Hệ thống' : 'Giảng viên';
        }
      } catch {}
    }

    // ─── Bước 1 thành công -> Nếu ADMIN thì bật 2FA Cấp 2 ───────────────────
    setFailedAttempts(0);
    setLockoutUntilMs(0);
    setLockoutSeconds(0);
    writeStoredLockoutEntry(normalizedEmail, null);
    setIsLoading(false);

    if (authenticatedUser) {
      if (authenticatedUser.role === 'admin') {
        openAdmin2FAModal(
          authenticatedUser,
          backendAccessToken ? { accessToken: backendAccessToken, refreshToken: backendRefreshToken } : null
        );
        appendSecurityAuditLog(
          authenticatedUser.email,
          'ADMIN_STEP1_PASSED',
          'Xác thực mật khẩu Admin Bước 1 thành công — Đang chờ xác thực OTP qua email cá nhân.',
          'info'
        );
        return;
      }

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
      try {
        if (backendMoodleSession) {
          sessionStorage.setItem('quizgen_moodle_session_token', serializeSafeStorageObject(backendMoodleSession));
        } else {
          sessionStorage.removeItem('quizgen_moodle_session_token');
        }
      } catch {
        // Ignore storage errors
      }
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
}
