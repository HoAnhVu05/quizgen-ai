import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AuthScreenId, ScreenId, UserProfile, UserRole, UserSubscriptionInfo } from '../types';
import apiClient, { API_BASE, decodeJwtEmailClient, isMockAuthAllowedClient } from '../services/apiClient';
import { normalizeAllowlistedAscii, serializeSafeStorageObject } from '../utils/safeStorageValue';
import { runCommand } from '../services/quantaCommandRegistry';
import { clearUserAvatarSync, saveUserAvatarSync } from '../utils/avatarHelper';
import { sendOfflinePresence } from './usePresenceHeartbeat';
import {
  buildProfileChangeParts,
  getInitialAuthSession,
  INACTIVITY_TIMEOUT_MS,
  roleLabelOf,
  sanitizeAvatarUri,
  sanitizeProfileText,
  syncUpdatedProfileToLocalCaches,
} from './authSessionHelpers';

export { getInitialAuthSession };

interface UseAuthSessionParams {
  currentScreen: ScreenId;
  setCurrentScreen: (s: ScreenId) => void;
  setStudentTab: (t: 'overview' | 'groups' | 'history' | 'support') => void;
  onClearQuestions: () => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenPricing?: () => void;
  onTokenQuotaExceeded?: (info: any) => void;
}

export function useAuthSession({
  currentScreen, setCurrentScreen, setStudentTab, onClearQuestions, onShowToast, onOpenPricing, onTokenQuotaExceeded,
}: UseAuthSessionParams) {
  const initialSession = useMemo(() => getInitialAuthSession(), []);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(initialSession.user);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(initialSession.isAuth);
  const [authScreen, setAuthScreen] = useState<AuthScreenId>('login');
  const [lockedAlert, setLockedAlert] = useState<{ isOpen: boolean; message: string } | null>(null);
  const [subscriptionInfo, setSubscriptionInfo] = useState<UserSubscriptionInfo | null>(null);

  const currentUserRef = useRef(currentUser);
  currentUserRef.current = currentUser;
  const currentScreenRef = useRef(currentScreen);
  currentScreenRef.current = currentScreen;

  const persistUser = (profile: UserProfile) => {
    const serialized = serializeSafeStorageObject(profile as unknown as Record<string, unknown>);
    sessionStorage.setItem('quizgen_user', serialized);
    if (localStorage.getItem('quizgen_remember_me') === 'true' && sessionStorage.getItem('quizgen_remember_me') !== 'false') {
      localStorage.setItem('quizgen_user', serialized);
    }
  };

  const forceLockOut = useCallback((lockMsg: string) => {
    apiClient.clearAuth();
    ['quizgen_token', 'quizgen_auth_token', 'quizgen_refresh_token', 'quizgen_user', 'quizgen_moodle_session_token'].forEach((k) => {
      localStorage.removeItem(k);
      sessionStorage.removeItem(k);
    });
    setCurrentUser(null);
    setIsAuthenticated(false);
    setAuthScreen('login');
    setLockedAlert({ isOpen: true, message: lockMsg });
  }, []);

  const fetchSubscription = useCallback(async (userId?: string) => {
    const safeUid = normalizeAllowlistedAscii(String(userId || currentUserRef.current?.id || '').trim(), 128);
    if (!safeUid) return;
    const safeEmail = normalizeAllowlistedAscii(String(currentUserRef.current?.email || '').trim(), 256);
    try {
      const subUrl = new URL(`${API_BASE}/payment/subscription/my`, window.location.origin);
      subUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) subUrl.searchParams.set('email', safeEmail);
      const quotaUrl = new URL(`${API_BASE}/ai/token-quota`, window.location.origin);
      quotaUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) quotaUrl.searchParams.set('email', safeEmail);
      const [subResult, quotaResult] = await Promise.allSettled([apiClient.fetch(subUrl.toString()), apiClient.fetch(quotaUrl.toString())]);
      let nextSub: UserSubscriptionInfo | null = null;
      if (subResult.status === 'fulfilled' && subResult.value.ok) nextSub = await subResult.value.json();
      let tokenQuotaData: UserSubscriptionInfo['token_quota'] | undefined;
      if (quotaResult.status === 'fulfilled' && quotaResult.value.ok) {
        const qJson = await quotaResult.value.json();
        tokenQuotaData = {
          effectiveUsed: Number(qJson.effectiveUsed || 0), effectiveLimit: Number(qJson.effectiveLimit || 0),
          remainingTokens: Number(qJson.remainingTokens || 0), usagePercent: Number(qJson.usagePercent || 0),
          isOverQuota: Boolean(qJson.isOverQuota),
        };
      }
      if (nextSub) {
        setSubscriptionInfo({ ...nextSub, token_quota: tokenQuotaData });
        const effTier = String(nextSub.status || '').toLowerCase() === 'expired' ? 'FREE' : String(nextSub.effective_plan_code || nextSub.plan_code || 'FREE').toUpperCase();
        setCurrentUser((prev) => {
          if (!prev || String(prev.planTier || 'FREE').toUpperCase() === effTier) return prev;
          const updated = { ...prev, planTier: effTier };
          try { persistUser(updated); } catch {}
          return updated;
        });
      } else if (tokenQuotaData) {
        setSubscriptionInfo((prev) => (prev ? { ...prev, token_quota: tokenQuotaData } : prev));
      }
    } catch (err) {
      console.error('Lỗi tải thông tin gói cước:', err);
    }
  }, []);

  useEffect(() => {
    if (!currentUser?.id || currentUser.role === 'student' || currentUser.role === 'admin') {
      if (currentUser?.role === 'student' || currentUser?.role === 'admin') setSubscriptionInfo(null);
      return;
    }
    void fetchSubscription(currentUser.id);
    const refresh = () => { if (document.visibilityState !== 'hidden') void fetchSubscription(currentUser.id); };
    window.addEventListener('focus', refresh);
    window.addEventListener('quizgen:token-quota-exceeded', refresh);
    return () => { window.removeEventListener('focus', refresh); window.removeEventListener('quizgen:token-quota-exceeded', refresh); };
  }, [currentUser?.id, currentUser?.role, fetchSubscription]);

  // Verify initial session via /auth/me
  useEffect(() => {
    if (!initialSession.isAuth) {
      if (localStorage.getItem('quizgen_remember_me') !== 'true') {
        ['quizgen_token', 'quizgen_auth_token', 'quizgen_user'].forEach((k) => localStorage.removeItem(k));
      }
      return;
    }
    const isRemembered = localStorage.getItem('quizgen_remember_me') === 'true';
    const token = sessionStorage.getItem('quizgen_token') || sessionStorage.getItem('quizgen_auth_token') || (isRemembered ? localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token') : null);
    if (!token) return;
    apiClient.setTokens(token);
    const savedUserStr = sessionStorage.getItem('quizgen_user') || (isRemembered ? localStorage.getItem('quizgen_user') : null);
    let currentSavedEmail = '', currentSavedId = '';
    try { const p = savedUserStr ? JSON.parse(savedUserStr) : null; currentSavedEmail = p?.email || ''; currentSavedId = p?.id || ''; } catch {}
    void (async () => {
      try {
        const res = await apiClient.fetch(`${API_BASE}/auth/me`, {
          method: 'GET',
          headers: { Authorization: `Bearer ${token}`, 'X-User-Email': currentSavedEmail, 'X-User-Id': currentSavedId, 'Content-Type': 'application/json' },
        });
        if (res.status === 403) { const d = await res.json().catch(() => ({})); forceLockOut(d.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.'); return; }
        if (res.status === 401) { apiClient.clearAuth(); setCurrentUser(null); setIsAuthenticated(false); return; }
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'locked' || data.is_active === false) {
          forceLockOut(`Tài khoản của bạn đã bị khóa bởi Quản trị viên.${data.lock_reason ? ` Lý do: ${data.lock_reason}.` : ''}`);
          return;
        }
        if (data.email === 'lecturer@quizgen.ai' && currentSavedEmail && currentSavedEmail !== 'lecturer@quizgen.ai') return;
        const av = data.avatar_url ?? data.avatarUrl ?? '';
        const profile: UserProfile = {
          id: data.id || `usr-${Date.now()}`, fullName: data.full_name || data.fullName || 'Giảng viên', email: data.email,
          academicTitle: data.academic_title ?? data.academicTitle ?? '', staffId: data.staff_id || data.staffId || '',
          academicPosition: data.academic_position || data.academicPosition || '', department: data.department || data.faculty || 'Khoa Công nghệ Thông tin',
          faculty: data.faculty || data.department || 'Khoa Công nghệ Thông tin', university: data.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
          phoneNumber: data.phone_number || data.phoneNumber || '', officeRoom: data.office_room || data.officeRoom || '',
          primarySubjects: data.primary_subjects || data.primarySubjects || '', researchInterests: data.research_interests || data.researchInterests || '',
          bio: data.bio || '', role: (data.role as UserRole) || 'lecturer', roleLabel: roleLabelOf((data.role as UserRole) || 'lecturer'),
          avatarUrl: av, authProvider: data.auth_provider || data.authProvider, planTier: (data.plan_tier || data.planTier || 'FREE').toUpperCase(),
        };
        if (profile.email) { if (av) saveUserAvatarSync(profile.email, av); else clearUserAvatarSync(profile.email); }
        setCurrentUser(profile); setIsAuthenticated(true); void fetchSubscription(profile.id); persistUser(profile);
      } catch (err) {
        console.warn('[AUTH] Kiểm tra phiên /auth/me thất bại:', err);
      }
    })();
  }, [initialSession.isAuth, forceLockOut, fetchSubscription]);

  // Avatar sync upward (once per key)
  const lastSyncedAvatarKeyRef = useRef<string>('');
  useEffect(() => {
    if (!isAuthenticated || !currentUser?.email || !currentUser?.avatarUrl) return;
    const tokenEmail = decodeJwtEmailClient(apiClient.getAccessToken());
    if (tokenEmail && tokenEmail !== currentUser.email.trim().toLowerCase()) return;
    const syncKey = `${currentUser.email}|${currentUser.avatarUrl}`;
    if (lastSyncedAvatarKeyRef.current === syncKey) return;
    lastSyncedAvatarKeyRef.current = syncKey;
    apiClient.fetch(`${API_BASE}/auth/profile`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: currentUser.email, full_name: currentUser.fullName || currentUser.email.split('@')[0], avatar_url: currentUser.avatarUrl }),
    }).catch(() => {});
  }, [isAuthenticated, currentUser?.email, currentUser?.fullName, currentUser?.avatarUrl]);

  // Lock & role heartbeat + multi-tab sync
  useEffect(() => {
    if (!isAuthenticated) return;
    const checkLockStatus = async () => {
      if (document.visibilityState !== 'visible') return;
      const activeUser = currentUserRef.current;
      const token = sessionStorage.getItem('quizgen_token') || sessionStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token') || apiClient.getAccessToken();
      if (!token) return;
      try {
        const res = await apiClient.fetch(`${API_BASE}/auth/me`, {
          method: 'GET', headers: { Authorization: `Bearer ${token}`, 'X-User-Email': activeUser?.email || '', 'X-User-Id': activeUser?.id || '' },
        });
        if (res.status === 403) { const d = await res.json().catch(() => ({})); forceLockOut(d.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.'); return; }
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === 'locked' || data.is_active === false) { forceLockOut(`Tài khoản của bạn đã bị tạm khóa bởi Quản trị viên.${data.lock_reason ? ` Lý do: ${data.lock_reason}.` : ''}`); return; }
        const latestUser = currentUserRef.current;
        if (!latestUser || (data.email && String(data.email).trim().toLowerCase() !== latestUser.email.trim().toLowerCase())) return;
        const serverTier = (data.plan_tier || data.planTier || 'FREE').toUpperCase();
        const serverRole = data.role && data.email !== 'lecturer@quizgen.ai' ? (data.role as UserRole) : latestUser.role;
        const serverAv = data.avatar_url ?? data.avatarUrl ?? latestUser.avatarUrl ?? '';
        const serverName = data.full_name || data.fullName || latestUser.fullName;
        const serverTitle = data.academic_title ?? data.academicTitle ?? latestUser.academicTitle ?? '';
        if (serverTier !== (latestUser.planTier || 'FREE').toUpperCase() || serverRole !== latestUser.role || serverAv !== (latestUser.avatarUrl || '') || serverName !== latestUser.fullName || serverTitle !== (latestUser.academicTitle || '')) {
          const prevTier = (latestUser.planTier || 'FREE').toUpperCase();
          const updated: UserProfile = { ...latestUser, role: serverRole, roleLabel: roleLabelOf(serverRole), planTier: serverTier, avatarUrl: serverAv, fullName: serverName, academicTitle: serverTitle };
          currentUserRef.current = updated; setCurrentUser(updated); persistUser(updated);
          if (updated.email && serverAv !== (latestUser.avatarUrl || '')) {
            if (serverAv) saveUserAvatarSync(updated.email, serverAv); else clearUserAvatarSync(updated.email);
          }
          if (serverRole !== latestUser.role) {
            if (serverRole === 'student') { setStudentTab('overview'); setCurrentScreen('dashboard'); }
            else if (serverRole === 'admin') setCurrentScreen('admin_portal');
            else if (currentScreenRef.current === 'admin_portal') setCurrentScreen('dashboard');
            onShowToast('info', 'Thay đổi phân quyền', `Vai trò của bạn đã được chuyển sang: ${updated.roleLabel}.`);
          }
          const notifiedKey = `quizgen_notified_tier_${updated.id}`;
          if (serverTier !== prevTier) {
            void fetchSubscription(updated.id);
            const lastNotified = (localStorage.getItem(notifiedKey) || '').toUpperCase();
            if (lastNotified !== serverTier) {
              localStorage.setItem(notifiedKey, serverTier);
              if (serverTier === 'FREE' && prevTier !== 'FREE') {
                onShowToast('warning', 'Thu hồi gói dịch vụ', 'Gói dịch vụ của bạn đã được điều chỉnh về Gói Trải Nghiệm (Free).');
              } else if (serverTier !== 'FREE' && lastNotified !== '') {
                onShowToast('success', 'Cập nhật gói dịch vụ', `Tài khoản của bạn đã được nâng cấp lên gói: ${serverTier}.`);
              }
            }
          } else if (!localStorage.getItem(notifiedKey)) {
            localStorage.setItem(notifiedKey, serverTier);
          }
        } else {
          const notifiedKey = `quizgen_notified_tier_${latestUser.id}`;
          if (!localStorage.getItem(notifiedKey)) localStorage.setItem(notifiedKey, serverTier);
        }
      } catch {}
    };
    const onFocus = () => { void checkLockStatus(); };
    window.addEventListener('focus', onFocus);
    const id = setInterval(checkLockStatus, 5000);
    return () => { window.removeEventListener('focus', onFocus); clearInterval(id); };
  }, [isAuthenticated, forceLockOut, fetchSubscription, onShowToast, setCurrentScreen, setStudentTab]);

  // Global security & quota events + inactivity timeout
  useEffect(() => {
    const onLocked = (e: any) => forceLockOut(e.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.');
    const onRevoked = (e: any) => { apiClient.clearAuth(); setCurrentUser(null); setIsAuthenticated(false); setAuthScreen('login'); onShowToast('error', 'Phiên Đăng Nhập Đã Bị Thu Hồi', e?.detail || 'Phiên làm việc đã bị thu hồi.'); };
    const onQuota = (e: any) => onTokenQuotaExceeded?.(e?.detail || {});
    const onPricing = () => { onTokenQuotaExceeded?.(null); onOpenPricing?.(); };
    window.addEventListener('quizgen:account-locked', onLocked);
    window.addEventListener('quizgen:auth-revoked', onRevoked);
    window.addEventListener('quizgen:token-quota-exceeded', onQuota);
    window.addEventListener('quizgen:open-pricing-modal', onPricing);
    const unbindExpired = apiClient.onAuthExpired(() => {
      try { const u = JSON.parse(localStorage.getItem('quizgen_user') || 'null'); if (u?.id) return; } catch {}
      setIsAuthenticated(false); setCurrentUser(null); setAuthScreen('login');
      onShowToast('warning', 'Phiên làm việc hết hạn', 'Mã xác thực JWT đã hết hiệu lực. Vui lòng đăng nhập lại.');
    });
    return () => {
      window.removeEventListener('quizgen:account-locked', onLocked);
      window.removeEventListener('quizgen:auth-revoked', onRevoked);
      window.removeEventListener('quizgen:token-quota-exceeded', onQuota);
      window.removeEventListener('quizgen:open-pricing-modal', onPricing);
      unbindExpired();
    };
  }, [forceLockOut, onShowToast, onOpenPricing, onTokenQuotaExceeded]);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== 'quizgen_role_sync' || !e.newValue) return;
      try {
        const s = JSON.parse(e.newValue);
        const cur = currentUserRef.current;
        if (!cur || (s.userId !== cur.id && (!s.email || s.email.toLowerCase() !== cur.email.toLowerCase()))) return;
        const newRole = s.newRole as UserRole;
        const updated: UserProfile = { ...cur, role: newRole, roleLabel: roleLabelOf(newRole) };
        currentUserRef.current = updated; setCurrentUser(updated);
        localStorage.setItem('quizgen_user', JSON.stringify(updated));
        if (newRole === 'student') { setStudentTab('overview'); setCurrentScreen('dashboard'); onShowToast('info', 'Thay đổi phân quyền', 'Tài khoản của bạn đã được chuyển sang trang Học sinh / Sinh viên.'); }
        else if (newRole !== 'admin' && currentScreenRef.current === 'admin_portal') { setCurrentScreen('dashboard'); onShowToast('info', 'Thay đổi phân quyền', `Vai trò của bạn đã được cập nhật thành: ${updated.roleLabel}.`); }
        else if (newRole === 'admin' && currentScreenRef.current !== 'admin_portal') { setCurrentScreen('admin_portal'); onShowToast('info', 'Cấp quyền Quản trị viên', 'Tài khoản của bạn đã được nâng lên Quản trị viên (Admin).'); }
      } catch {}
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [onShowToast, setCurrentScreen, setStudentTab]);

  useEffect(() => {
    if (isAuthenticated && currentUser && currentUser.role !== 'admin' && currentScreen === 'admin_portal') setCurrentScreen('dashboard');
  }, [isAuthenticated, currentUser, currentScreen, setCurrentScreen]);

  useEffect(() => {
    if (initialSession.wasExpired) onShowToast('warning', 'Phiên làm việc đã hết hạn', 'Hệ thống đã tự động kết thúc phiên để bảo vệ dữ liệu.');
  }, [initialSession.wasExpired, onShowToast]);

  useEffect(() => {
    if (!isAuthenticated) return;
    let lastInteraction = Date.now();
    const record = () => { const now = Date.now(); if (now - lastInteraction > 5000) { lastInteraction = now; sessionStorage.setItem('quizgen_last_active', String(now)); if (localStorage.getItem('quizgen_remember_me') === 'true') localStorage.setItem('quizgen_last_active', String(now)); } };
    const evts = ['mousedown', 'keydown', 'touchstart', 'scroll', 'click'];
    evts.forEach((ev) => window.addEventListener(ev, record, { passive: true }));
    const id = setInterval(() => {
      const last = parseInt(sessionStorage.getItem('quizgen_last_active') || localStorage.getItem('quizgen_last_active') || String(lastInteraction), 10);
      if (Date.now() - last > INACTIVITY_TIMEOUT_MS) {
        apiClient.clearAuth(); setCurrentUser(null); setIsAuthenticated(false); setAuthScreen('login');
        onShowToast('warning', 'Phiên làm việc đã hết hạn', 'Hệ thống tự động đăng xuất sau 12 giờ không thao tác.');
      }
    }, 10000);
    return () => { evts.forEach((ev) => window.removeEventListener(ev, record)); clearInterval(id); };
  }, [isAuthenticated, onShowToast]);

  const handleLogin = (user: UserProfile) => {
    setCurrentUser(user); setIsAuthenticated(true);
    const saved = sessionStorage.getItem('quizgen_active_screen') || localStorage.getItem('quizgen_active_screen');
    const valid: ScreenId[] = ['dashboard', 'review', 'generate', 'bank', 'upload', 'forum', 'qgroup', 'admin_portal'];
    const norm = saved === 'study_groups' ? 'qgroup' : saved;
    if (user.role === 'admin') {
      setCurrentScreen(norm && valid.includes(norm as ScreenId) ? (norm as ScreenId) : 'admin_portal');
      onShowToast('success', 'Mở Cổng Admin', `Chào mừng Quản trị viên ${user.fullName}!`);
    } else if (user.role === 'student') {
      let hasPending = false; try { hasPending = Boolean((sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim()); } catch {}
      setStudentTab(hasPending ? 'groups' : 'overview'); setCurrentScreen('dashboard');
      onShowToast('success', 'Đăng nhập thành công', `Chào mừng ${user.fullName} đến với Cổng Học sinh / Sinh viên QuizGen AI!`);
    } else {
      setCurrentScreen(norm && valid.includes(norm as ScreenId) && norm !== 'admin_portal' ? (norm as ScreenId) : 'dashboard');
      onShowToast('success', 'Đăng nhập thành công', `Chào mừng ${user.academicTitle ? user.academicTitle + ' ' : ''}${user.fullName} trở lại!`);
    }
  };

  const handleRegister = (user: UserProfile) => {
    setCurrentUser(user); setIsAuthenticated(true); setCurrentScreen('dashboard');
    if (user.role === 'student') setStudentTab('overview');
    onShowToast('success', 'Đăng ký thành công', `Chào mừng ${user.fullName} gia nhập QuizGen AI!`);
  };

  const handleLogout = async () => {
    void sendOfflinePresence();
    const token = apiClient.getAccessToken() || localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token');
    const refreshToken = apiClient.getRefreshToken();
    if (token || refreshToken) {
      try { await apiClient.fetch(`${API_BASE}/auth/logout`, { method: 'POST', signal: AbortSignal.timeout?.(2500), headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: JSON.stringify({ refresh_token: refreshToken }) }); } catch {}
    }
    apiClient.clearAuth();
    const uid = currentUser?.id;
    if (uid) { localStorage.removeItem(`quizgen_pending_review_questions_${uid}`); sessionStorage.removeItem(`quizgen_pending_review_questions_${uid}`); localStorage.removeItem(`quizgen_active_exam_meta_${uid}`); }
    ['quizgen_active_exam_meta_guest', 'quizgen_token', 'quizgen_auth_token', 'quizgen_user', 'quizgen_moodle_session_token', 'quizgen_remember_me', 'quizgen_active_screen', 'qgroup_selected_group_id', 'quizgen_pending_review_questions', 'quizgen_selected_book_id', 'quizgen_selected_book_name', 'quizgen_selected_book_pages', 'quizgen_pending_exam_blueprint', 'quizgen_questions'].forEach((k) => { localStorage.removeItem(k); sessionStorage.removeItem(k); });
    setCurrentUser(null); onClearQuestions(); setIsAuthenticated(false); setAuthScreen('login'); setCurrentScreen('dashboard');
    onShowToast('info', 'Đã đăng xuất', 'Bạn đã đăng xuất an toàn khỏi hệ thống QuizGen AI.');
  };

  const handleUpdateUserProfile = async (updates: Partial<UserProfile>) => {
    if (!currentUser) return;
    const nextAvatar = updates.avatarUrl !== undefined ? sanitizeAvatarUri(updates.avatarUrl) : sanitizeAvatarUri(currentUser.avatarUrl);
    const updatedUser: UserProfile = {
      ...currentUser,
      fullName: sanitizeProfileText(updates.fullName ?? currentUser.fullName, 120) || currentUser.fullName,
      academicTitle: sanitizeProfileText(updates.academicTitle ?? currentUser.academicTitle, 60),
      staffId: updates.staffId !== undefined ? sanitizeProfileText(updates.staffId, 60) : currentUser.staffId,
      academicPosition: updates.academicPosition !== undefined ? sanitizeProfileText(updates.academicPosition, 120) : currentUser.academicPosition,
      department: sanitizeProfileText(updates.department ?? currentUser.department),
      faculty: sanitizeProfileText(updates.faculty ?? currentUser.faculty),
      university: sanitizeProfileText(updates.university ?? currentUser.university),
      phoneNumber: updates.phoneNumber !== undefined ? sanitizeProfileText(updates.phoneNumber, 32) : currentUser.phoneNumber,
      officeRoom: updates.officeRoom !== undefined ? sanitizeProfileText(updates.officeRoom, 80) : currentUser.officeRoom,
      primarySubjects: updates.primarySubjects !== undefined ? sanitizeProfileText(updates.primarySubjects, 240) : currentUser.primarySubjects,
      researchInterests: updates.researchInterests !== undefined ? sanitizeProfileText(updates.researchInterests, 300) : currentUser.researchInterests,
      bio: updates.bio !== undefined ? sanitizeProfileText(updates.bio, 500) : currentUser.bio,
      avatarUrl: nextAvatar,
    };
    const isAvatarChanged = nextAvatar !== sanitizeAvatarUri(currentUser.avatarUrl);
    setCurrentUser(updatedUser); persistUser(updatedUser);
    syncUpdatedProfileToLocalCaches(updatedUser, serializeSafeStorageObject(updatedUser as unknown as Record<string, unknown>));
    if (updatedUser.email) {
      if (nextAvatar) saveUserAvatarSync(updatedUser.email, nextAvatar); else clearUserAvatarSync(updatedUser.email);
      try {
        const cmdRes = await runCommand('account.manage', {
          action: 'update_profile', email: updatedUser.email, full_name: updatedUser.fullName,
          academic_title: updatedUser.academicTitle || '', staff_id: updatedUser.staffId || '',
          academic_position: updatedUser.academicPosition || '', university: updatedUser.university || '',
          faculty: updatedUser.faculty || '', department: updatedUser.department || '',
          phone_number: updatedUser.phoneNumber || '', office_room: updatedUser.officeRoom || '',
          primary_subjects: updatedUser.primarySubjects || '', research_interests: updatedUser.researchInterests || '',
          bio: updatedUser.bio || '', avatar_url: nextAvatar, skipVisual: true, skipNavigate: true, silentSync: true,
        });
        if (!cmdRes.ok && (cmdRes.data?.httpStatus === 403 || cmdRes.data?.httpStatus === 401)) {
          onShowToast('warning', 'Phiên tab khác tài khoản', cmdRes.error || 'Vui lòng tải lại trang để đồng bộ phiên.');
          return;
        }
      } catch {}
    }
    const changedParts = buildProfileChangeParts(currentUser, updatedUser, isAvatarChanged);
    onShowToast(
      'success',
      isAvatarChanged ? 'Đã cập nhật ảnh đại diện & hồ sơ' : 'Đã cập nhật hồ sơ',
      changedParts.length > 0 ? `Đã lưu đồng bộ: ${changedParts.join(', ')}.` : 'Thông tin hồ sơ giảng viên đã được đồng bộ an toàn.'
    );
  };

  const handleRoleSwitch = (newRole: UserRole) => {
    const preset: Record<string, UserProfile> = {
      head_of_department: { id: 'usr-head-001', fullName: 'Trần Thị Mai', academicTitle: 'PGS. TS.', email: 'truongbomon@vnu.edu.vn', faculty: 'Bộ môn HTTT', department: 'Bộ môn HTTT', university: 'Đại học Quốc gia', role: 'head_of_department', roleLabel: 'Trưởng bộ môn' },
      admin: { id: 'usr-adm-001', fullName: 'Lê Hoàng Nam', academicTitle: 'ThS.', email: 'admin.khaothi@vnu.edu.vn', faculty: 'Phòng Khảo thí', department: 'Phòng Khảo thí', university: 'Đại học Quốc gia', role: 'admin', roleLabel: 'Quản trị Khảo thí' },
      lecturer: { id: 'usr-lec-001', fullName: 'Nguyễn Văn An', academicTitle: 'TS.', email: 'lecturer@vnu.edu.vn', faculty: 'Khoa CNTT', department: 'Khoa CNTT', university: 'Đại học Quốc gia', role: 'lecturer', roleLabel: 'Giảng viên' },
    };
    const nextUser = preset[newRole] || preset.lecturer;
    setCurrentUser(nextUser); localStorage.setItem('quizgen_user', JSON.stringify(nextUser));
    if (isMockAuthAllowedClient()) apiClient.setTokens(`mock-jwt-access-${newRole}-${Date.now()}`, `mock-jwt-refresh-${newRole}-${Date.now()}`);
    if (newRole !== 'lecturer' && (currentScreen === 'upload' || currentScreen === 'generate')) setCurrentScreen('dashboard');
    if (newRole !== 'admin' && currentScreen === 'admin_portal') setCurrentScreen('dashboard');
    else if (newRole === 'admin' && currentScreen !== 'admin_portal') setCurrentScreen('admin_portal');
    onShowToast('info', 'Đã chuyển đổi vai trò', `Hiện làm việc với quyền: ${nextUser.roleLabel}`);
  };

  return {
    initialSession, currentUser, setCurrentUser, isAuthenticated, authScreen, setAuthScreen,
    lockedAlert, setLockedAlert, subscriptionInfo, fetchSubscription,
    handleLogin, handleRegister, handleLogout, handleUpdateUserProfile, handleRoleSwitch,
  };
}
