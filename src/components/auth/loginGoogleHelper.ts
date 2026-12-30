import { UserProfile, UserRole } from '../../types';
import apiClient, { formatAuthNetworkErrorMessage, isMockAuthAllowedClient } from '../../services/apiClient';
import { mapBackendUserToProfile, ROLES, saveUserSession } from './authHelpers';

export interface GoogleExchangeResult {
  authenticatedUser: UserProfile | null;
  realJwtToken: string;
  needsRoleSelection: boolean;
}

export async function exchangeGoogleAccessToken(
  googleAccessToken: string,
  targetRole: UserRole,
  clientIdUsed: string,
  rememberMe: boolean
): Promise<GoogleExchangeResult> {
  const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
  const roleObj = ROLES.find((r) => r.id === targetRole) || ROLES[0];
  let authenticatedUser: UserProfile | null = null;
  let realJwtToken = '';
  let needsRoleSelection = false;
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

    if (res.ok) {
      const data = await res.json();
      needsRoleSelection = Boolean(data.needs_role_selection || data.user?.status === 'pending_role_selection');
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

      authenticatedUser = mapBackendUserToProfile(u, {
        id: u.id || `gg-${Date.now().toString(36)}`,
        fullName: isProjectAdmin ? 'Ban Quản trị QuizGen AI' : (u.full_name || 'Người dùng Google'),
        email: userEmail,
        academicTitle: isProjectAdmin ? 'Admin' : (u.academic_title ?? ''),
        department: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : (u.department || ''),
        faculty: isProjectAdmin ? 'Ban Quản trị Hệ thống QuizGen AI' : (u.faculty || u.department || ''),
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
        authProvider: 'google',
      });
    } else if (res.status === 400 || res.status === 401 || res.status === 403) {
      const errJson = await res.json().catch(() => ({}));
      hardAuthError = String(errJson?.detail || 'Tài khoản đang chờ Admin duyệt minh chứng hoặc đã bị khóa.');
    } else {
      console.warn('[Google OAuth] Máy chủ phản hồi mã', res.status, '- chuyển sang tự động xác thực trực tiếp với Google UserInfo API từ trình duyệt...');
    }
  } catch (err: any) {
    console.warn('[Google OAuth] Máy chủ offline hoặc lỗi kết nối:', err?.message, '- chuyển sang tự động xác thực trực tiếp với Google UserInfo API từ trình duyệt...');
  }

  if (hardAuthError) throw new Error(hardAuthError);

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

    let existingUser: any = null;
    try {
      const lookupRes = await fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(userEmail)}`);
      if (lookupRes.ok) {
        const lookupData = await lookupRes.json();
        if (lookupData?.exists && lookupData?.user) existingUser = lookupData.user;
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
          if (syncData.user?.id) authenticatedUser.id = syncData.user.id;
        }
      } else if (syncRes.status === 400 || syncRes.status === 401 || syncRes.status === 403) {
        const errJson = await syncRes.json().catch(() => ({}));
        hardAuthError = String(errJson?.detail || 'Tài khoản đang chờ Admin duyệt minh chứng hoặc đã bị khóa.');
      } else {
        const errJson = await syncRes.json().catch(() => ({}));
        const rawDetail = String(errJson?.detail || `HTTP ${syncRes.status}`);
        syncErrDetail = syncRes.status >= 500 || syncRes.status === 530 ? formatAuthNetworkErrorMessage(rawDetail) : rawDetail;
      }
    } catch (netErr: any) {
      syncErrDetail = formatAuthNetworkErrorMessage(netErr?.message);
    }

    if (hardAuthError) throw new Error(hardAuthError);

    if (!realJwtToken) {
      if (!isMockAuthAllowedClient()) throw new Error(formatAuthNetworkErrorMessage(syncErrDetail));
      const mockAccess = `mock-jwt-${realUserId}-${Date.now()}`;
      const mockRefresh = `mock-jwt-refresh-${realRole}-${Date.now()}`;
      apiClient.setTokens(mockAccess, mockRefresh, rememberMe);
      sessionStorage.setItem('quizgen_token', mockAccess);
      sessionStorage.setItem('quizgen_auth_token', mockAccess);
    }
  }

  return { authenticatedUser, realJwtToken, needsRoleSelection };
}

export function resolveGoogleAutoLoginUser(
  authenticatedUser: UserProfile,
  realJwtToken: string,
  rememberMe: boolean
): UserProfile | null {
  if (authenticatedUser.role === 'admin') {
    const cachedAdmin = sessionStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_auth_token') || '';
    const validAdminCached = (!isMockAuthAllowedClient() && cachedAdmin.startsWith('mock-jwt-')) ? '' : cachedAdmin;
    const adminToken = realJwtToken || validAdminCached || (isMockAuthAllowedClient() ? `mock-jwt-admin-${authenticatedUser.id || 'admin'}-${Date.now()}` : '');
    if (!adminToken) throw new Error('Không thể cấp JWT hợp lệ cho tài khoản Quản trị viên. Vui lòng thử lại.');
    saveUserSession(authenticatedUser, adminToken, rememberMe);
    return authenticatedUser;
  }

  let savedProfile: { fullName?: string; academicTitle?: string; department?: string } | null = null;
  try {
    const profiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
    savedProfile = profiles[authenticatedUser.email.toLowerCase()] || null;
  } catch {}

  const mustSelectRole = authenticatedUser.status === 'pending_role_selection';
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
    if (!gToken) throw new Error('Không thể cấp JWT hợp lệ cho tài khoản Google. Vui lòng thử lại.');
    saveUserSession(mergedUser, gToken, rememberMe);
    return mergedUser;
  }
  return null;
}

export async function finalizeGoogleProfileOnServer(
  finalizedUser: UserProfile,
  finalName: string,
  finalTitle: string,
  finalDept: string
): Promise<string> {
  try {
    const profiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
    profiles[finalizedUser.email.toLowerCase()] = { fullName: finalName, academicTitle: finalTitle, department: finalDept };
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
  return storedAuthToken || validSes || (isMockAuthAllowedClient() ? `mock-jwt-google-${finalizedUser.id || 'usr'}-${Date.now()}` : '');
}
