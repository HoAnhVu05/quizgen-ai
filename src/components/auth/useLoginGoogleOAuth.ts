import { useEffect, useRef, useState } from 'react';
import { UserProfile, UserRole } from '../../types';
import apiClient, { formatAuthNetworkErrorMessage } from '../../services/apiClient';
import {
  appendSecurityAuditLog,
  DEFAULT_GOOGLE_CLIENT_ID,
  isValidGoogleClientId,
  loadGoogleIdentityServices,
  saveUserSession,
} from './authHelpers';
import {
  exchangeGoogleAccessToken,
  finalizeGoogleProfileOnServer,
  resolveGoogleAutoLoginUser,
} from './loginGoogleHelper';

export function useLoginGoogleOAuth(params: {
  selectedRole: UserRole;
  rememberMe: boolean;
  onLogin: (user: UserProfile) => void;
}) {
  const { selectedRole, rememberMe, onLogin } = params;
  const activeGoogleClientId = String(
    (import.meta as any).env?.VITE_GOOGLE_CLIENT_ID || DEFAULT_GOOGLE_CLIENT_ID
  ).trim();

  const [googleError, setGoogleError] = useState('');
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googlePopupBlocked, setGooglePopupBlocked] = useState(false);

  const [showGoogleOnboardingModal, setShowGoogleOnboardingModal] = useState(false);
  const [pendingGoogleUser, setPendingGoogleUser] = useState<UserProfile | null>(null);
  const [googleNeedsRoleSelection, setGoogleNeedsRoleSelection] = useState(false);
  const [googlePendingJwt, setGooglePendingJwt] = useState('');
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

  const exchangeGoogleTokenWithBackend = async (
    googleAccessToken: string,
    targetRole: UserRole,
    clientIdUsed: string
  ) => {
    setGoogleError('');
    setGooglePopupBlocked(false);
    setGoogleLoading(true);
    try {
      const { authenticatedUser, realJwtToken, needsRoleSelection } = await exchangeGoogleAccessToken(
        googleAccessToken,
        targetRole,
        clientIdUsed,
        rememberMe
      );
      setGoogleNeedsRoleSelection(needsRoleSelection);
      if (realJwtToken) setGooglePendingJwt(realJwtToken);
      if (!authenticatedUser) return;
      const autoUser = resolveGoogleAutoLoginUser(authenticatedUser, realJwtToken, rememberMe);
      if (autoUser) {
        onLogin(autoUser);
        return;
      }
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
    } catch (err: any) {
      setGoogleError(formatAuthNetworkErrorMessage(err?.message, 'Xác thực Google OAuth 2.0 thất bại.'));
    } finally {
      setGoogleLoading(false);
    }
  };

  useEffect(() => {
    const rawHash = window.location.hash || '';
    if (!rawHash.includes('access_token=') && !rawHash.includes('error=')) return;
    const hashParams = new URLSearchParams(rawHash.replace(/^#/, ''));
    const accessToken = hashParams.get('access_token');
    const returnedState = hashParams.get('state');
    const oauthError = hashParams.get('error');
    const expectedState = sessionStorage.getItem('quizgen_google_oauth_state');
    const storedRole = (sessionStorage.getItem('quizgen_google_oauth_role') as UserRole) || 'lecturer';
    if (!expectedState || returnedState !== expectedState) return;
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
    if (accessToken) void exchangeGoogleTokenWithBackend(accessToken, storedRole, activeGoogleClientId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const redirectToGoogleOAuthPage = (clientIdOverride?: string) => {
    const cid = (clientIdOverride ?? activeGoogleClientId).trim();
    if (!isValidGoogleClientId(cid)) {
      setGoogleError('Chưa cấu hình Google OAuth Client ID hợp lệ.');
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
    sessionStorage.setItem('quizgen_google_oauth_state', csrfState);
    sessionStorage.setItem('quizgen_google_oauth_role', ROLE_SAFE_MAP[String(selectedRole)] || 'lecturer');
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
      setGoogleError('Chưa cấu hình Google OAuth Client ID hợp lệ.');
      return;
    }
    setGoogleLoading(true);
    const safetyTimeout = setTimeout(() => setGoogleLoading(false), 20000);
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
            setGoogleError('Trình duyệt đã chặn cửa sổ bật lên (popup) của Google. Hãy cho phép popup hoặc chuyển hướng sang accounts.google.com.');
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

  const handleConfirmGoogleOnboarding = async (skipTitle = false) => {
    if (!pendingGoogleUser) return;
    const finalName = googleFullNameDraft.trim();
    if (!finalName) return setGoogleOnboardingError('Vui lòng nhập họ và tên hiển thị của bạn.');
    const needsRole = googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection';
    const finalRole: UserRole = needsRole ? googleRoleDraft : pendingGoogleUser.role;
    const finalTitle = finalRole === 'student' ? 'Sinh viên' : (skipTitle ? '' : googleAcademicTitleDraft.trim());
    const finalDept = googleDepartmentDraft.trim() || pendingGoogleUser.department || 'Khoa Công nghệ Thông tin';

    if (finalRole === 'lecturer' && needsRole && !googleProofFileData && googleProofNote.trim().length < 5) {
      return setGoogleOnboardingError('Với vai trò Giảng viên, vui lòng tải lên ảnh/PDF minh chứng hoặc ghi chú xác minh công tác.');
    }
    setGoogleOnboardingSubmitting(true);
    setGoogleOnboardingError('');
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      if (needsRole) {
        const authToken =
          googlePendingJwt ||
          apiClient.getAccessToken() ||
          sessionStorage.getItem('quizgen_auth_token') ||
          localStorage.getItem('quizgen_auth_token') ||
          '';
        const reqHeaders: Record<string, string> = { 'Content-Type': 'application/json' };
        if (authToken) reqHeaders.Authorization = `Bearer ${authToken}`;
        const res = await fetch(`${API_BASE}/auth/google/complete-role`, {
          method: 'POST',
          headers: reqHeaders,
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
        if (!res.ok) return setGoogleOnboardingError(data?.detail || 'Không thể hoàn tất đăng ký vai trò.');
        if (data.pending_approval || data.status === 'pending_approval') {
          apiClient.clearAuth();
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_user');
          sessionStorage.removeItem('quizgen_user');
          setShowGoogleOnboardingModal(false);
          setPendingGoogleUser(null);
          setGoogleError(data.message || 'Đã gửi minh chứng Giảng viên. Tài khoản tạm đăng xuất cho đến khi được Quanta AI / Admin phê duyệt.');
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
      roleLabel: finalRole === 'student' ? 'Học sinh / Sinh viên' : finalRole === 'head_of_department' ? 'Trưởng bộ môn' : 'Giảng viên',
      fullName: finalName,
      academicTitle: finalTitle,
      university: googleUniversityDraft.trim() || pendingGoogleUser.university,
      department: finalDept,
      faculty: finalDept,
      status: 'active',
    };
    const gToken = await finalizeGoogleProfileOnServer(finalizedUser, finalName, finalTitle, finalDept);
    if (!gToken) {
      setGoogleOnboardingError('Phiên đăng nhập Google chưa nhận được JWT hợp lệ từ máy chủ. Vui lòng đăng nhập lại.');
      return;
    }
    saveUserSession(finalizedUser, gToken, rememberMe);
    appendSecurityAuditLog(finalizedUser.email, 'GOOGLE_PROFILE_CONFIRMED', `Xác nhận hồ sơ Google: ${finalTitle ? finalTitle + ' ' : ''}${finalName} (${finalDept})`, 'info');
    setShowGoogleOnboardingModal(false);
    setPendingGoogleUser(null);
    onLogin(finalizedUser);
  };

  return {
    activeGoogleClientId, googleError, googleLoading, googlePopupBlocked,
    redirectToGoogleOAuthPage, startGoogleOAuthFlow,
    showGoogleOnboardingModal, pendingGoogleUser, googleNeedsRoleSelection,
    googleRoleDraft, setGoogleRoleDraft, googleStudentCodeDraft, setGoogleStudentCodeDraft,
    googleUniversityDraft, setGoogleUniversityDraft, googleProofFileName, setGoogleProofFileName,
    setGoogleProofFileData, googleProofNote, setGoogleProofNote,
    googleOnboardingSubmitting, googleProofInputRef,
    googleFullNameDraft, setGoogleFullNameDraft, googleAcademicTitleDraft, setGoogleAcademicTitleDraft,
    googleDepartmentDraft, setGoogleDepartmentDraft, googleOnboardingError, setGoogleOnboardingError,
    handleConfirmGoogleOnboarding,
  };
}
