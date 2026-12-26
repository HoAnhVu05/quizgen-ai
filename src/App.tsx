import React, { useState, useCallback, useEffect, useMemo, useRef } from 'react';
import { ShieldCheck, ShieldAlert, Lock, AlertTriangle, AlertCircle } from 'lucide-react';
import { Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { DashboardScreen } from './components/DashboardScreen';
import { TextbookUploadScreen } from './components/TextbookUploadScreen';
import { QGroupScreen } from './components/QGroupScreen';
import { AIGenerationScreen } from './components/AIGenerationScreen';
import { ReviewWorkspaceScreen } from './components/ReviewWorkspaceScreen';
import { QuestionBankScreen } from './components/QuestionBankScreen';
import { AdminPortalScreen } from './components/AdminPortalScreen';
import { ForumScreen } from './components/ForumScreen';
import { ToastContainer } from './components/ToastContainer';
import { UserProfileModal } from './components/UserProfileModal';
import { PublicProfileModal } from './components/PublicProfileModal';
import { LoginScreen } from './components/LoginScreen';
import { RegisterScreen } from './components/RegisterScreen';
import { PricingPlansModal } from './components/PricingPlansModal';
import { PaymentQRModal } from './components/PaymentQRModal';
import { AIChatCopilot } from './components/AIChatCopilot';
import { QuantaUIBridge } from './components/copilot/QuantaUIBridge';
import { SupportCenterScreen } from './components/SupportCenterScreen';
import { StudentPortalScreen } from './components/student/StudentPortalScreen';
import { ScreenId, AuthScreenId, UserProfile, UserRole, Question, QuestionStatus, ToastMessage, UserSubscriptionInfo, OrderData, QGroup } from './types';
import apiClient, { API_BASE, decodeJwtClaimsClient, decodeJwtEmailClient, isMockAuthAllowedClient } from './services/apiClient';
import { realtimeClient, RealtimeEvent } from './services/realtimeClient';
import { normalizeAllowlistedAscii, sanitizeStorageProfile, serializeSafeStorageObject } from './utils/safeStorageValue';
import { quantaRecoveryBus } from './services/quantaRecoveryBus';
import { runCommand } from './services/quantaCommandRegistry';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import { ThemeParticleOverlay } from './components/ThemeParticleOverlay';
import { ThemeLuckyMoneyModal } from './components/ThemeFestiveComponents';
import { ErrorBoundary } from './components/ErrorBoundary';
import { ModuleMaintenanceNotice } from './components/common/ModuleMaintenanceNotice';
import { TokenQuotaExceededModal, TokenQuotaExceededInfo } from './components/common/TokenQuotaExceededModal';
import { IncomingHuddleModal, IncomingHuddleData } from './components/qgroup/IncomingHuddleModal';
import { HuddleCallModal } from './components/qgroup/HuddleAndAiModals';
import { GroupInviteLinkModal, InviteLinkTarget } from './components/qgroup/GroupInviteLinkModal';
import { isGroupMuted } from './utils/notificationPrefs';
import { ringtoneManager } from './utils/huddleRingtone';
import { primeHuddleAudioOutput } from './components/qgroup/huddleAudioEngine';
import { sanitizeHuddleId, getCanonicalHuddleRoomId, type TargetHuddleSession } from './utils/huddleRoomId';
import { syncGlobalAvatarsFromBackend, saveUserAvatarSync, clearUserAvatarSync, getUserAvatarUrl } from './utils/avatarHelper';
import { usePresenceHeartbeat, sendOfflinePresence } from './hooks/usePresenceHeartbeat';
import {
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from './utils/systemConfig';
import {
  filterCleanQuestions,
  readLocalUpdatedAt,
  writeLocalUpdatedAt,
  readLocalExamMeta,
  writeLocalExamMeta,
  pullWorkspaceFromServer,
  pushWorkspaceToServer,
} from './utils/workspaceSync';

const INITIAL_QUESTIONS: Question[] = [];
const getUserQuestionStorageKey = (uid?: string) => (uid ? `quizgen_questions_${uid}` : 'quizgen_questions');
const getUserPendingQuestionStorageKey = (uid?: string) => (uid ? `quizgen_pending_review_questions_${uid}` : 'quizgen_pending_review_questions');

// Thời gian chờ không hoạt động tối đa: 12 tiếng (Giữ phiên làm việc liên tục cho Giảng viên soạn đề)
const INACTIVITY_TIMEOUT_MS = 12 * 60 * 60 * 1000;

// Hàm kiểm tra và giải mã phiên đăng nhập ban đầu
const getInitialAuthSession = (): { user: UserProfile | null; isAuth: boolean; wasExpired: boolean } => {
  try {
    const now = Date.now();
    const isRemembered = localStorage.getItem('quizgen_remember_me') === 'true';

    // 1. Kiểm tra session từ sessionStorage (tab hiện tại đang làm việc)
    const sessionUserStr = sessionStorage.getItem('quizgen_user');
    const sessionToken = sessionStorage.getItem('quizgen_token') || sessionStorage.getItem('quizgen_auth_token');

    if (sessionUserStr && sessionToken) {
      if (!isMockAuthAllowedClient() && sessionToken.startsWith('mock-jwt-')) {
        sessionStorage.clear();
        return { user: null, isAuth: false, wasExpired: true };
      }
      const lastActiveStr = sessionStorage.getItem('quizgen_last_active');
      const lastActive = lastActiveStr ? parseInt(lastActiveStr, 10) : now;
      if (now - lastActive > INACTIVITY_TIMEOUT_MS) {
        sessionStorage.clear();
        return { user: null, isAuth: false, wasExpired: true };
      }
      sessionStorage.setItem('quizgen_last_active', now.toString());
      return { user: sanitizeStorageProfile<UserProfile>(JSON.parse(sessionUserStr)), isAuth: true, wasExpired: false };
    }

    // 2. Nếu không có trong sessionStorage:
    // TUYỆT ĐỐI CHỈ xem xét localStorage NẾU người dùng đã chủ động tích "Ghi nhớ đăng nhập" (quizgen_remember_me === 'true').
    // Nếu KHÔNG tích "Ghi nhớ đăng nhập", khi xóa tab và mở lại tab mới, sessionStorage sẽ trống -> bắt buộc đăng nhập lại!
    if (isRemembered) {
      const localUserStr = localStorage.getItem('quizgen_user');
      const localToken = localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token');

      if (localUserStr && localToken) {
        if (!isMockAuthAllowedClient() && localToken.startsWith('mock-jwt-')) {
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_refresh_token');
          localStorage.removeItem('quizgen_user');
          localStorage.removeItem('quizgen_remember_me');
          localStorage.removeItem('quizgen_last_active');
          return { user: null, isAuth: false, wasExpired: true };
        }
        const lastActiveStr = localStorage.getItem('quizgen_last_active');
        const lastActive = lastActiveStr ? parseInt(lastActiveStr, 10) : 0;
        if (now - lastActive > INACTIVITY_TIMEOUT_MS) {
          // Hết hạn do không thao tác > 12 tiếng
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_user');
          localStorage.removeItem('quizgen_remember_me');
          localStorage.removeItem('quizgen_last_active');
          return { user: null, isAuth: false, wasExpired: true };
        }
        localStorage.setItem('quizgen_last_active', now.toString());
        sessionStorage.setItem('quizgen_last_active', now.toString());
        return { user: sanitizeStorageProfile<UserProfile>(JSON.parse(localUserStr)), isAuth: true, wasExpired: false };
      }
    }

    // Mặc định: Không có phiên hợp lệ (hoặc mở tab mới khi không chọn "Ghi nhớ đăng nhập")
    return { user: null, isAuth: false, wasExpired: false };
  } catch {
    return { user: null, isAuth: false, wasExpired: false };
  }
};

const AppContent: React.FC = () => {
  const { currentTheme, activeThemeId, showParticles, toggleParticles, themeLastUpdated } = useTheme();
  
  // ─── Authentication State ────────────────────────────────────────────────
  const initialSession = useMemo(() => getInitialAuthSession(), []);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(initialSession.user);
  usePresenceHeartbeat(Boolean(currentUser?.email));
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(initialSession.isAuth);

  const [authScreen, setAuthScreen] = useState<AuthScreenId>('login');
  const [lockedAlert, setLockedAlert] = useState<{
    isOpen: boolean;
    message: string;
  } | null>(null);

  // ─── Payment & Subscription State ─────────────────────────────────────────
  const [subscriptionInfo, setSubscriptionInfo] = useState<UserSubscriptionInfo | null>(null);
  const [isPricingModalOpen, setIsPricingModalOpen] = useState<boolean>(false);
  const [tokenQuotaExceededInfo, setTokenQuotaExceededInfo] = useState<TokenQuotaExceededInfo | null>(null);
  const [activePaymentOrder, setActivePaymentOrder] = useState<OrderData | null>(null);
  const [systemConfig, setSystemConfig] = useState<SystemOperationalConfig>(() => getCachedSystemConfig());

  useEffect(() => {
    let active = true;
    const syncConfig = () => {
      void fetchPublicSystemConfig().then((cfg) => {
        if (active) setSystemConfig(cfg);
      });
    };
    syncConfig();
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail) setSystemConfig(detail);
    };
    const onFocusOrVisible = () => {
      if (document.visibilityState !== 'hidden') {
        syncConfig();
      }
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    window.addEventListener('focus', onFocusOrVisible);
    document.addEventListener('visibilitychange', onFocusOrVisible);
    const pollTimer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void syncConfig();
      }
    }, 60000);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
      window.removeEventListener('focus', onFocusOrVisible);
      document.removeEventListener('visibilitychange', onFocusOrVisible);
      window.clearInterval(pollTimer);
    };
  }, []);

  // ─── Q-Group & Huddle Global Notification State ───────────────────────────
  const [unreadQGroupCount, setUnreadQGroupCount] = useState<number>(0);
  const [incomingHuddleCall, setIncomingHuddleCall] = useState<IncomingHuddleData | null>(null);
  const [isIncomingHuddleMuted, setIsIncomingHuddleMuted] = useState<boolean>(false);
  const [activeHuddleCall, setActiveHuddleCall] = useState<{
    session: TargetHuddleSession;
    group?: QGroup | null;
  } | null>(null);
  const [isHuddleMinimized, setIsHuddleMinimized] = useState<boolean>(false);
  const notifiedAppMsgIdsRef = useRef<Set<string>>(new Set());
  const dismissedCallsRef = useRef<Record<string, number>>({});
  const isFirstQGroupCheckRef = useRef<boolean>(true);

  const handleStartGlobalHuddle = useCallback(
    (session: TargetHuddleSession, group?: QGroup | null) => {
      setActiveHuddleCall((prev) => {
        if (prev && prev.session.roomId === session.roomId) {
          return prev;
        }
        return { session, group: group || null };
      });
      setIsHuddleMinimized(false);
    },
    []
  );

  useEffect(() => {
    if (!currentUser?.id && activeHuddleCall) {
      setActiveHuddleCall(null);
      setIsHuddleMinimized(false);
    }
  }, [currentUser?.id, activeHuddleCall]);

  const fetchSubscription = useCallback(async (userId?: string) => {
    const safeUid = normalizeAllowlistedAscii(String(userId || currentUser?.id || '').trim(), 128);
    if (!safeUid) return;
    const safeEmail = normalizeAllowlistedAscii(String(currentUser?.email || '').trim(), 256);
    try {
      const subUrl = new URL(`${API_BASE}/payment/subscription/my`, window.location.origin);
      subUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) subUrl.searchParams.set('email', safeEmail);
      const quotaUrl = new URL(`${API_BASE}/ai/token-quota`, window.location.origin);
      quotaUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) quotaUrl.searchParams.set('email', safeEmail);
      const [subResult, quotaResult] = await Promise.allSettled([
        apiClient.fetch(subUrl.toString()),
        apiClient.fetch(quotaUrl.toString()),
      ]);
      let nextSub: UserSubscriptionInfo | null = null;
      if (subResult.status === 'fulfilled' && subResult.value.ok) {
        nextSub = await subResult.value.json();
      }
      let tokenQuotaData: UserSubscriptionInfo['token_quota'] | undefined;
      if (quotaResult.status === 'fulfilled' && quotaResult.value.ok) {
        const qJson = await quotaResult.value.json();
        tokenQuotaData = {
          effectiveUsed: Number(qJson.effectiveUsed || 0),
          effectiveLimit: Number(qJson.effectiveLimit || 0),
          remainingTokens: Number(qJson.remainingTokens || 0),
          usagePercent: Number(qJson.usagePercent || 0),
          isOverQuota: Boolean(qJson.isOverQuota),
        };
      }
      if (nextSub) {
        setSubscriptionInfo({ ...nextSub, token_quota: tokenQuotaData });
        const effTier =
          String(nextSub.status || '').toLowerCase() === 'expired'
            ? 'FREE'
            : String(nextSub.effective_plan_code || nextSub.plan_code || 'FREE').toUpperCase();
        setCurrentUser((prev) => {
          if (!prev) return prev;
          if (String(prev.planTier || 'FREE').toUpperCase() === effTier) return prev;
          const updated = { ...prev, planTier: effTier };
          try {
            const raw = JSON.stringify(updated);
            if (sessionStorage.getItem('quizgen_user')) sessionStorage.setItem('quizgen_user', raw);
            if (localStorage.getItem('quizgen_user')) localStorage.setItem('quizgen_user', raw);
          } catch {
            // Ignore storage quota error
          }
          return updated;
        });
      } else if (tokenQuotaData) {
        setSubscriptionInfo((prev) => (prev ? { ...prev, token_quota: tokenQuotaData } : prev));
      }
    } catch (err) {
      console.error('Lỗi tải thông tin gói cước:', err);
    }
  }, [currentUser?.id]);

  useEffect(() => {
    if (!currentUser?.id || currentUser.role === 'student' || currentUser.role === 'admin') {
      if (currentUser?.role === 'student' || currentUser?.role === 'admin') {
        setSubscriptionInfo(null);
      }
      return;
    }
    void fetchSubscription(currentUser.id);
    const refreshOnEvent = () => {
      if (document.visibilityState !== 'hidden') {
        void fetchSubscription(currentUser.id);
      }
    };
    window.addEventListener('focus', refreshOnEvent);
    window.addEventListener('quizgen:token-quota-exceeded', refreshOnEvent);
    return () => {
      window.removeEventListener('focus', refreshOnEvent);
      window.removeEventListener('quizgen:token-quota-exceeded', refreshOnEvent);
    };
  }, [currentUser?.id, currentUser?.role, fetchSubscription]);

  // Đồng bộ Avatar toàn hệ thống từ backend (chỉ chạy sau khi đã đăng nhập, tránh nghẽn ở màn hình Login)
  useEffect(() => {
    if (!isAuthenticated) return;
    void syncGlobalAvatarsFromBackend();
    const interval = setInterval(() => {
      if (document.visibilityState === 'visible') {
        void syncGlobalAvatarsFromBackend();
      }
    }, 60000);
    return () => clearInterval(interval);
  }, [isAuthenticated]);

  const lastSyncedAvatarKeyRef = useRef<string>('');
  // Tự động đẩy avatar hiện tại của user lên database backend nếu có (tránh gửi lặp và gửi đủ full_name)
  useEffect(() => {
    if (!isAuthenticated || !currentUser?.email || !currentUser?.avatarUrl) return;
    const tokenEmail = decodeJwtEmailClient(apiClient.getAccessToken());
    if (tokenEmail && tokenEmail !== currentUser.email.trim().toLowerCase()) {
      console.warn('[AUTH] Bỏ qua đồng bộ avatar vì JWT trong storage thuộc tài khoản khác:', tokenEmail);
      return;
    }
    const syncKey = `${currentUser.email}|${currentUser.avatarUrl}`;
    if (lastSyncedAvatarKeyRef.current === syncKey) return;
    lastSyncedAvatarKeyRef.current = syncKey;
    apiClient.fetch(`${API_BASE}/auth/profile`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: currentUser.email,
        full_name: currentUser.fullName || currentUser.email.split('@')[0],
        avatar_url: currentUser.avatarUrl,
      }),
    }).catch(() => {});
  }, [isAuthenticated, currentUser?.email, currentUser?.fullName, currentUser?.avatarUrl]);

  // ─── Deep-link mở thẳng giáo trình từ Email chia sẻ (?openDoc=<id>) ───────
  useEffect(() => {
    try {
      const currentUrl = new URL(window.location.href);
      const rawOpenDoc = currentUrl.searchParams.get('openDoc');
      if (rawOpenDoc) {
        const cleanDocId = normalizeAllowlistedAscii(rawOpenDoc.trim(), 128);
        if (cleanDocId) {
          sessionStorage.setItem('quizgen_pending_open_doc_id', cleanDocId);
        }
        currentUrl.searchParams.delete('openDoc');
        window.history.replaceState({}, '', `${currentUrl.pathname}${currentUrl.search}${currentUrl.hash}`);
      }
    } catch {}
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return;
    try {
      const pendingDocId = sessionStorage.getItem('quizgen_pending_open_doc_id');
      if (pendingDocId) {
        setCurrentScreen('upload');
      }
    } catch {}
  }, [isAuthenticated]);

  // ─── App State ────────────────────────────────────────────────────────────
  const [currentScreen, setCurrentScreen] = useState<ScreenId>(() => {
    try {
      const saved =
        sessionStorage.getItem('quizgen_active_screen') ||
        localStorage.getItem('quizgen_active_screen');
      const validScreens: ScreenId[] = [
        'dashboard',
        'review',
        'generate',
        'bank',
        'upload',
        'forum',
        'qgroup',
        'admin_portal',
      ];
      if (saved === 'study_groups') {
        return 'qgroup';
      }
      if (saved && validScreens.includes(saved as ScreenId)) {
        return saved as ScreenId;
      }
    } catch {}
    return 'dashboard';
  });

  const [adminTab, setAdminTab] = useState<string>(() => {
    try {
      return sessionStorage.getItem('quizgen_admin_tab') || 'overview';
    } catch {
      return 'overview';
    }
  });
  const [studentTab, setStudentTab] = useState<'overview' | 'groups' | 'history' | 'support'>('overview');
  const [inviteLinkTarget, setInviteLinkTarget] = useState<InviteLinkTarget | null>(null);

  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      const openStudy = (url.searchParams.get('openStudyGroup') || '').trim();
      if (openStudy) {
        sessionStorage.setItem('quizgen_pending_study_group_id', openStudy);
        url.searchParams.delete('openStudyGroup');
        url.searchParams.delete('openAssignment');
        window.history.replaceState({}, '', url.toString());
      }
    } catch {}
    if (!isAuthenticated || !currentUser) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const joinStudy = params.get('joinStudyGroup');
      const joinQGroup = params.get('joinGroup');
      if (joinStudy) {
        setInviteLinkTarget({ kind: 'study', code: joinStudy });
      } else if (joinQGroup) {
        setInviteLinkTarget({ kind: 'qgroup', code: joinQGroup });
      }
      if (currentUser.role === 'student') {
        const pendingGid = (sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim();
        if (pendingGid) {
          setCurrentScreen('dashboard');
          setStudentTab('groups');
          window.setTimeout(() => {
            window.dispatchEvent(new CustomEvent('quizgen:student-open-study-group', { detail: { groupId: pendingGid } }));
          }, 80);
        }
      }
    } catch {}
  }, [isAuthenticated, currentUser]);

  useEffect(() => {
    if (currentScreen === 'study_groups') {
      setCurrentScreen('qgroup');
      return;
    }
    try {
      sessionStorage.setItem('quizgen_active_screen', currentScreen);
      localStorage.setItem('quizgen_active_screen', currentScreen);
    } catch {}
    if (currentUser?.id) {
      void fetchSubscription(currentUser.id);
    }
  }, [currentScreen, currentUser?.id, fetchSubscription]);

  useEffect(() => {
    try {
      sessionStorage.setItem('quizgen_admin_tab', adminTab);
    } catch {}
  }, [adminTab]);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);

  useEffect(() => {
    const handleCloseGlobalModals = () => {
      setIsPricingModalOpen(false);
      setActivePaymentOrder(null);
      setIsProfileModalOpen(false);
      setInspectedProfileUser(null);
    };
    const handleQuantaOpenProfile = () => {
      setIsPricingModalOpen(false);
      setIsProfileModalOpen(true);
    };
    const handleQuantaOpenPricing = () => {
      setIsProfileModalOpen(false);
      setIsPricingModalOpen(true);
    };
    const handleQuantaProfileSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (!detail?.updatedProfile || typeof detail.updatedProfile !== 'object') return;
      const rawPatch =
        detail.updatedProfile.user && typeof detail.updatedProfile.user === 'object'
          ? { ...detail.updatedProfile, ...detail.updatedProfile.user }
          : detail.updatedProfile;
      setCurrentUser((prev) => {
        if (!prev) return prev;
        const merged: UserProfile = { ...prev, ...rawPatch };
        if (merged.email && ('avatarUrl' in rawPatch)) {
          const nextAv = String(rawPatch.avatarUrl || '').trim();
          if (nextAv) saveUserAvatarSync(merged.email, nextAv);
          else clearUserAvatarSync(merged.email);
        }
        try {
          const serialized = serializeSafeStorageObject(
            merged as unknown as Record<string, unknown>
          );
          sessionStorage.setItem('quizgen_user', serialized);
          if (localStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_remember_me') === 'true') {
            localStorage.setItem('quizgen_user', serialized);
          }
        } catch {}
        return merged;
      });
    };
    const handleQuantaOpenPaymentQr = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (detail?.order) {
        setIsPricingModalOpen(false);
        setActivePaymentOrder(detail.order);
      }
    };
    const handleQuantaPaymentSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (detail?.refreshSubscription && currentUser?.id) {
        void fetchSubscription(currentUser.id);
      }
    };
    window.addEventListener('quanta:close-global-modals', handleCloseGlobalModals);
    window.addEventListener('quanta:open-profile', handleQuantaOpenProfile);
    window.addEventListener('quanta:open-pricing', handleQuantaOpenPricing);
    window.addEventListener('quanta:profile-sync', handleQuantaProfileSync);
    window.addEventListener('quanta:open-payment-qr', handleQuantaOpenPaymentQr);
    window.addEventListener('quanta:payment-sync', handleQuantaPaymentSync);
    return () => {
      window.removeEventListener('quanta:close-global-modals', handleCloseGlobalModals);
      window.removeEventListener('quanta:open-profile', handleQuantaOpenProfile);
      window.removeEventListener('quanta:open-pricing', handleQuantaOpenPricing);
      window.removeEventListener('quanta:profile-sync', handleQuantaProfileSync);
      window.removeEventListener('quanta:open-payment-qr', handleQuantaOpenPaymentQr);
      window.removeEventListener('quanta:payment-sync', handleQuantaPaymentSync);
    };
  }, [currentUser?.id, fetchSubscription]);

  // ─── Global Public User Profile Modal (Xem trang cá nhân ở bất kỳ đâu) ─────
  const [inspectedProfileUser, setInspectedProfileUser] = useState<{
    email: string;
    name?: string;
  } | null>(null);
  const [inspectedIsFriend, setInspectedIsFriend] = useState(false);
  const [inspectedHasSentRequest, setInspectedHasSentRequest] = useState(false);
  const [pendingUnfriendTarget, setPendingUnfriendTarget] = useState<{ email: string; name: string } | null>(null);
  const [isConfirmingUnfriend, setIsConfirmingUnfriend] = useState(false);

  useEffect(() => {
    const handleOpenProfileEvent = (e: CustomEvent<any>) => {
      const email = e.detail?.email;
      const name = e.detail?.name;
      const explicitIsFriend = e.detail?.isFriend;
      const explicitHasSentRequest = e.detail?.hasSentRequest;
      if (email || name) {
        setInspectedProfileUser({
          email: email || '',
          name: name || '',
          ...(typeof explicitIsFriend === 'boolean' ? { explicitIsFriend } : {}),
          ...(typeof explicitHasSentRequest === 'boolean' ? { explicitHasSentRequest } : {}),
        } as any);
        setInspectedIsFriend(typeof explicitIsFriend === 'boolean' ? explicitIsFriend : false);
        setInspectedHasSentRequest(typeof explicitHasSentRequest === 'boolean' ? explicitHasSentRequest : false);
      }
    };
    window.addEventListener('quizgen:open-profile', handleOpenProfileEvent as EventListener);
    return () => window.removeEventListener('quizgen:open-profile', handleOpenProfileEvent as EventListener);
  }, []);

  // Kiểm tra tình trạng bạn bè khi mở hồ sơ người dùng (không ghi đè lùi trạng thái true đã xác thực)
  useEffect(() => {
    if (!inspectedProfileUser || !currentUser?.email) {
      setInspectedIsFriend(false);
      setInspectedHasSentRequest(false);
      return;
    }
    const explicitFr = (inspectedProfileUser as any)?.explicitIsFriend;
    const explicitSent = (inspectedProfileUser as any)?.explicitHasSentRequest;
    const myClean = currentUser.email.toLowerCase().trim();
    const targetClean = (inspectedProfileUser.email || '').toLowerCase().trim();
    if (!targetClean || targetClean === myClean) {
      if (targetClean === myClean) {
        setInspectedIsFriend(false);
        setInspectedHasSentRequest(false);
      }
      return;
    }

    if (currentUser.role === 'student') {
      void apiClient
        .fetch(`${API_BASE}/student/social/overview`)
        .then(async (res) => {
          if (!res.ok) return;
          const data = await res.json();
          const contacts = Array.isArray(data?.contacts) ? data.contacts : [];
          const sent = Array.isArray(data?.sentFriendRequests) ? data.sentFriendRequests : [];
          const matchedFr = contacts.some((c: any) => String(c.partnerEmail || '').toLowerCase() === targetClean);
          const matchedSent = sent.some((r: any) => String(r.receiverEmail || '').toLowerCase() === targetClean);
          setInspectedIsFriend(Boolean(explicitFr) || matchedFr);
          setInspectedHasSentRequest(!matchedFr && (Boolean(explicitSent) || matchedSent));
        })
        .catch(() => {});
      return;
    }

    try {
      // 1. Kiểm tra bạn bè từ qgroups cache (user-specific hoặc global)
      const rawGroups =
        localStorage.getItem(`quizgen_qgroups_${myClean}`) ||
        localStorage.getItem('quizgen_qgroups');
      let foundFriendInCache = Boolean(explicitFr);
      if (rawGroups) {
        const groups = JSON.parse(rawGroups);
        const isFr = Array.isArray(groups) && groups.some((g: any) => {
          if ((!g.isDirect && g.type !== 'direct') || g.isUnfriended) return false;
          const members = (g.members || []).map((m: any) => String(m).toLowerCase().trim());
          const owner = (g.ownerEmail || '').toLowerCase().trim();
          const partner = (g.directPartnerEmail || '').toLowerCase().trim();
          return (
            (owner === targetClean && partner === myClean) ||
            (partner === targetClean && owner === myClean) ||
            (members.includes(targetClean) && members.includes(myClean))
          );
        });
        if (isFr) foundFriendInCache = true;
      }
      setInspectedIsFriend(foundFriendInCache);

      // 2. Kiểm tra lời mời đã gửi
      const rawReqs =
        localStorage.getItem(`quizgen_friend_requests_${myClean}`) ||
        localStorage.getItem('quizgen_friend_requests');
      if (rawReqs && !foundFriendInCache) {
        const reqs = JSON.parse(rawReqs);
        const hasSent = Array.isArray(reqs) && reqs.some(
          (r: any) =>
            r.senderEmail?.toLowerCase().trim() === myClean &&
            (r.targetEmail?.toLowerCase().trim() === targetClean || r.recipientEmail?.toLowerCase().trim() === targetClean) &&
            r.status === 'pending'
        );
        if (hasSent) setInspectedHasSentRequest(true);
      }
    } catch {}
  }, [inspectedProfileUser, currentUser?.email]);
  const luckyMoneyStorageKey = `quizgen_lucky_money_seen_${themeLastUpdated || '2027'}`;
  const [isLuckyMoneyOpen, setIsLuckyMoneyOpen] = useState(() => {
    try {
      return localStorage.getItem(luckyMoneyStorageKey) !== 'true';
    } catch {
      return false;
    }
  });
  const prevThemeForLuckyRef = useRef(activeThemeId);
  useEffect(() => {
    const prev = prevThemeForLuckyRef.current;
    prevThemeForLuckyRef.current = activeThemeId;
    if (activeThemeId !== 'spring') return;
    if (prev !== 'spring') {
      try {
        localStorage.removeItem('quizgen_lucky_money_seen_2027');
        localStorage.removeItem(luckyMoneyStorageKey);
      } catch {}
      setIsLuckyMoneyOpen(true);
      return;
    }
    try {
      setIsLuckyMoneyOpen(localStorage.getItem(luckyMoneyStorageKey) !== 'true');
    } catch {}
  }, [activeThemeId, luckyMoneyStorageKey]);
  const [questions, setQuestions] = useState<Question[]>(() => {
    try {
      const uid = initialSession.user?.id;
      // 1. Ưu tiên cao nhất: Câu hỏi vừa sinh đang ở Không gian Kiểm duyệt của user hiện tại
      const pendingKey = getUserPendingQuestionStorageKey(uid);
      const pendingStr = localStorage.getItem(pendingKey);
      if (pendingStr) {
        const pending = JSON.parse(pendingStr);
        if (Array.isArray(pending) && pending.length > 0) {
          return pending;
        }
      }

      const userKey = getUserQuestionStorageKey(uid);
      const saved = localStorage.getItem(userKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          const filtered = parsed.filter(
            (q: any) =>
              q &&
              !q.id?.startsWith('q-init-') &&
              q.id !== 'q-1' &&
              q.id !== 'q-2' &&
              q.id !== 'q-3' &&
              q.id !== 'q-4' &&
              q.textbookName !== 'GiaoTrinh_Chung.pdf'
          );
          if (filtered.length > 0) return filtered;
        }
      }

      // Khôi phục từ Kho Đề Đã Sinh (quizgen_saved_exams) nếu có
      const savedExamsKey = uid ? `quizgen_saved_exams_${uid}` : 'quizgen_saved_exams';
      const savedExamsStr = localStorage.getItem(savedExamsKey);
      if (savedExamsStr) {
        const exams = JSON.parse(savedExamsStr);
        if (Array.isArray(exams) && exams.length > 0) {
          const map = new Map<string, Question>();
          exams.forEach((ex: any) => {
            if (Array.isArray(ex.questions)) {
              ex.questions.forEach((q: any) => {
                if (q && q.id) map.set(q.id, q);
              });
            }
          });
          if (map.size > 0) {
            const recovered = Array.from(map.values());
            try {
              localStorage.setItem(userKey, JSON.stringify(recovered));
            } catch {}
            return recovered;
          }
        }
      }

      // Khôi phục từ Lịch sử sinh AI (quizgen_generation_history) nếu có
      const savedHistKey = uid ? `quizgen_generation_history_${uid}` : 'quizgen_generation_history';
      const savedHistStr = localStorage.getItem(savedHistKey);
      if (savedHistStr) {
        const hist = JSON.parse(savedHistStr);
        if (Array.isArray(hist) && hist.length > 0) {
          const map = new Map<string, Question>();
          hist.forEach((h: any) => {
            if (Array.isArray(h.questions)) {
              h.questions.forEach((q: any) => {
                if (q && q.id) map.set(q.id, q);
              });
            }
          });
          if (map.size > 0) {
            const recovered = Array.from(map.values());
            try {
              localStorage.setItem(userKey, JSON.stringify(recovered));
            } catch {}
            return recovered;
          }
        }
      }
    } catch {
      return INITIAL_QUESTIONS;
    }
    return INITIAL_QUESTIONS;
  });

  // Khi currentUser thay đổi (đăng nhập tài khoản mới / chuyển tài khoản / đăng xuất), nạp đúng câu hỏi của user đó
  useEffect(() => {
    if (!currentUser?.id) {
      setQuestions([]);
      return;
    }
    const uid = currentUser.id;
    const userKey = getUserQuestionStorageKey(uid);
    const pendingKey = getUserPendingQuestionStorageKey(uid);
    try {
      const pendingStr = localStorage.getItem(pendingKey);
      if (pendingStr) {
        const parsed = JSON.parse(pendingStr);
        if (Array.isArray(parsed) && parsed.length > 0) {
          setQuestions(parsed);
          return;
        }
      }
      const saved = localStorage.getItem(userKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          setQuestions(parsed);
          return;
        }
      }
      const savedExamsKey = `quizgen_saved_exams_${uid}`;
      const savedExamsStr = localStorage.getItem(savedExamsKey);
      if (savedExamsStr) {
        const exams = JSON.parse(savedExamsStr);
        if (Array.isArray(exams) && exams.length > 0) {
          const map = new Map<string, Question>();
          exams.forEach((ex: any) => {
            if (Array.isArray(ex.questions)) {
              ex.questions.forEach((q: any) => {
                if (q && q.id) map.set(q.id, q);
              });
            }
          });
          if (map.size > 0) {
            const recovered = Array.from(map.values());
            setQuestions(recovered);
            try {
              localStorage.setItem(userKey, JSON.stringify(recovered));
            } catch {}
            return;
          }
        }
      }
      setQuestions([]);
    } catch {
      setQuestions([]);
    }
  }, [currentUser?.id]);

  const [activeReviewQuestion, setActiveReviewQuestion] = useState<Question | null>(null);
  // Dọn dẹp dữ liệu mẫu còn lưu trong localStorage nếu có
  useEffect(() => {
    try {
      const userKey = getUserQuestionStorageKey(currentUser?.id);
      const savedDocs = JSON.parse(localStorage.getItem('quizgen_uploaded_documents') || '[]');
      const filteredDocs = savedDocs
        .filter((d: any) => d && d.id !== 'doc-kinh-te-vi-mo-2025' && d.id !== 'doc-tri-tue-nhan-tao-2026')
        .map((d: any) => {
          if (d.name?.includes('BAI GIANG Tu tuong HCM') && d.status !== 'ready') {
            return {
              ...d,
              status: 'ready',
              progress: 100,
              totalPages: d.totalPages > 0 ? d.totalPages : 102,
              chaptersCount: d.chaptersCount > 0 ? d.chaptersCount : 12,
            };
          }
          return d;
        });
      localStorage.setItem('quizgen_uploaded_documents', JSON.stringify(filteredDocs));

      const savedLogs = JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]');
      const filteredLogs = savedLogs.filter((l: any) => l && l.id !== 'audit-init-1' && l.id !== 'audit-init-2');
      if (savedLogs.length !== filteredLogs.length) {
        localStorage.setItem('quizgen_security_audit_logs', JSON.stringify(filteredLogs));
      }
      const savedQuestions = JSON.parse(localStorage.getItem(userKey) || '[]');
      const filteredQuestions = savedQuestions.filter(
        (q: any) =>
          q &&
          !q.id?.startsWith('q-init-') &&
          q.id !== 'q-1' &&
          q.id !== 'q-2' &&
          q.id !== 'q-3' &&
          q.id !== 'q-4' &&
          q.textbookName !== 'GiaoTrinh_Chung.pdf'
      );
      if (savedQuestions.length !== filteredQuestions.length) {
        localStorage.setItem(userKey, JSON.stringify(filteredQuestions));
        setQuestions(filteredQuestions);
      }
    } catch {}
  }, [currentUser?.id]);

  const [workspaceSyncEpoch, setWorkspaceSyncEpoch] = useState(0);
  const hasInitialWorkspaceSyncedRef = useRef<string | null>(null);
  const skipNextCloudPushRef = useRef(false);
  const lastWorkspacePullRef = useRef(0);
  const cloudPushTimerRef = useRef<number | null>(null);
  const questionsRef = useRef<Question[]>(questions);
  questionsRef.current = questions;

  // ─── Tự động lưu nháp toàn bộ câu hỏi (Auto-Save Local + Cloud Sync) ────
  useEffect(() => {
    const uid = currentUser?.id;
    if (questions && questions.length > 0) {
      try {
        const userKey = getUserQuestionStorageKey(uid);
        const pendingKey = getUserPendingQuestionStorageKey(uid);
        localStorage.setItem(userKey, JSON.stringify(questions));
        localStorage.setItem(pendingKey, JSON.stringify(questions));
      } catch (e) {
        console.warn('[Auto-Save] Lỗi lưu nháp câu hỏi vào localStorage:', e);
      }
    }

    if (!isAuthenticated || !uid) return;
    if (skipNextCloudPushRef.current) {
      skipNextCloudPushRef.current = false;
      return;
    }
    if (hasInitialWorkspaceSyncedRef.current !== uid) return;

    const nowMs = Date.now();
    writeLocalUpdatedAt(uid, nowMs);

    if (cloudPushTimerRef.current) {
      window.clearTimeout(cloudPushTimerRef.current);
    }
    cloudPushTimerRef.current = window.setTimeout(() => {
      void pushWorkspaceToServer(API_BASE, uid, questions, readLocalExamMeta(uid), nowMs);
    }, 600);
  }, [questions, isAuthenticated, currentUser?.id]);

  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';

  // ─── Khởi động: Đọc token hợp lệ (đã qua kiểm tra initialSession) và gọi GET /api/v1/auth/me ─
  useEffect(() => {
    if (!initialSession.isAuth) {
      // Nếu không có phiên hợp lệ (chưa tích Ghi nhớ đăng nhập hoặc quá hạn 12 tiếng), dọn sạch token cũ
      if (localStorage.getItem('quizgen_remember_me') !== 'true') {
        localStorage.removeItem('quizgen_token');
        localStorage.removeItem('quizgen_auth_token');
        localStorage.removeItem('quizgen_user');
      }
      return;
    }

    const isRemembered = localStorage.getItem('quizgen_remember_me') === 'true';
    const token =
      sessionStorage.getItem('quizgen_token') ||
      sessionStorage.getItem('quizgen_auth_token') ||
      (isRemembered ? (localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token')) : null);
    if (!token) return;
    apiClient.setTokens(token);

    const verifySession = async () => {
      const savedUserStr = sessionStorage.getItem('quizgen_user') || (isRemembered ? localStorage.getItem('quizgen_user') : null);
      let currentSavedEmail = '';
      let currentSavedId = '';
      if (savedUserStr) {
        try {
          const parsed = JSON.parse(savedUserStr);
          currentSavedEmail = parsed.email || '';
          currentSavedId = parsed.id || '';
        } catch {}
      }

      try {
        const res = await apiClient.fetch(`${API_BASE}/auth/me`, {
          method: 'GET',
          headers: {
            Authorization: `Bearer ${token}`,
            'X-User-Email': currentSavedEmail,
            'X-User-Id': currentSavedId,
            'Content-Type': 'application/json',
          },
        });

        if (res.status === 403) {
          const errData = await res.json().catch(() => ({}));
          const lockMsg = errData.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.';
          apiClient.clearAuth();
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_refresh_token');
          localStorage.removeItem('quizgen_user');
          sessionStorage.removeItem('quizgen_token');
          sessionStorage.removeItem('quizgen_auth_token');
          sessionStorage.removeItem('quizgen_user');
          setCurrentUser(null);
          setIsAuthenticated(false);
          setAuthScreen('login');
          setLockedAlert({ isOpen: true, message: lockMsg });
          return;
        }

        if (res.ok) {
          const data = await res.json();
          if (data.status === 'locked' || data.is_active === false) {
            const reasonPart = data.lock_reason ? ` Lý do: ${data.lock_reason}.` : '';
            const untilPart = data.locked_until ? ` Thời gian tự động mở khóa: ${data.locked_until}.` : '';
            const lockMsg = `Tài khoản của bạn đã bị khóa bởi Quản trị viên.${reasonPart}${untilPart} Vui lòng liên hệ Ban Quản trị UTH.`;
            apiClient.clearAuth();
            localStorage.removeItem('quizgen_token');
            localStorage.removeItem('quizgen_auth_token');
            localStorage.removeItem('quizgen_refresh_token');
            localStorage.removeItem('quizgen_user');
            sessionStorage.removeItem('quizgen_token');
            sessionStorage.removeItem('quizgen_auth_token');
            sessionStorage.removeItem('quizgen_user');
            setCurrentUser(null);
            setIsAuthenticated(false);
            setAuthScreen('login');
            setLockedAlert({ isOpen: true, message: lockMsg });
            return;
          }

          // Bảo vệ tài khoản: Nếu máy chủ trả về tài khoản mẫu/fallback nhưng trên máy đang có email thật, không ghi đè
          if (data.email === 'lecturer@quizgen.ai' && currentSavedEmail && currentSavedEmail !== 'lecturer@quizgen.ai') {
            console.warn('[AUTH] Bỏ qua fallback guest để bảo toàn tài khoản người dùng thực tế:', currentSavedEmail);
            return;
          }

          // Lấy dữ liệu hồ sơ chuẩn trực tiếp từ cơ sở dữ liệu auth.db của hệ thống
          const resolvedAcademicTitle =
            data.academic_title !== undefined
              ? data.academic_title
              : data.academicTitle !== undefined
              ? data.academicTitle
              : '';
          const resolvedAvatarUrl =
            data.avatar_url !== undefined
              ? data.avatar_url || ''
              : data.avatarUrl !== undefined
              ? data.avatarUrl || ''
              : '';

          const profile: UserProfile = {
            id: data.id || `usr-${Date.now()}`,
            fullName: data.full_name || data.fullName || 'Giảng viên',
            email: data.email,
            academicTitle: resolvedAcademicTitle,
            staffId: data.staff_id || data.staffId || '',
            academicPosition: data.academic_position || data.academicPosition || '',
            department: data.department || data.faculty || 'Khoa Công nghệ Thông tin',
            faculty: data.faculty || data.department || 'Khoa Công nghệ Thông tin',
            university: data.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
            phoneNumber: data.phone_number || data.phoneNumber || '',
            officeRoom: data.office_room || data.officeRoom || '',
            primarySubjects: data.primary_subjects || data.primarySubjects || '',
            researchInterests: data.research_interests || data.researchInterests || '',
            bio: data.bio || '',
            role: (data.role as UserRole) || 'lecturer',
            roleLabel:
              data.role === 'head_of_department'
                ? 'Trưởng bộ môn'
                : data.role === 'admin'
                ? 'Quản trị Hệ thống'
                : 'Giảng viên',
            avatarUrl: resolvedAvatarUrl,
            authProvider: data.auth_provider || data.authProvider,
            planTier: (data.plan_tier || data.planTier || 'FREE').toUpperCase(),
          };
          if (profile.email) {
            if (resolvedAvatarUrl) {
              saveUserAvatarSync(profile.email, resolvedAvatarUrl);
            } else {
              clearUserAvatarSync(profile.email);
            }
          }
          setCurrentUser(profile);
          setIsAuthenticated(true);
          void fetchSubscription(profile.id);
          const isRemembered = localStorage.getItem('quizgen_remember_me') === 'true';
          if (isRemembered) {
            localStorage.setItem('quizgen_user', JSON.stringify(profile));
          } else {
            sessionStorage.setItem('quizgen_user', JSON.stringify(profile));
          }
        } else if (res.status === 401) {
          // Token không hợp lệ hoặc đã hết hạn -> bắt buộc đăng nhập lại
          apiClient.clearAuth();
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_user');
          localStorage.removeItem('quizgen_remember_me');
          sessionStorage.removeItem('quizgen_token');
          sessionStorage.removeItem('quizgen_auth_token');
          sessionStorage.removeItem('quizgen_user');
          setCurrentUser(null);
          setIsAuthenticated(false);
        }
      } catch (err) {
        console.warn('[AUTH] Kiểm tra phiên qua /auth/me thất bại (mạng/tunnel):', err);
        // Chỉ giữ phiên tạm nếu đã qua kiểm tra initialSession hợp lệ và mạng tạm thời chập chờn
        if (initialSession.isAuth && savedUserStr) {
          try {
            const savedUser = JSON.parse(savedUserStr);
            setCurrentUser(savedUser);
            setIsAuthenticated(true);
          } catch (e) {}
        }
      }
    };

    void verifySession();
  }, [API_BASE]);

  // ─── Real-time Lock & Session Heartbeat (mỗi 20s khi tab đang hiển thị, tránh nghẽn auth-service) ───
  const currentUserRef = useRef(currentUser);
  currentUserRef.current = currentUser;
  const currentScreenRef = useRef(currentScreen);
  currentScreenRef.current = currentScreen;

  useEffect(() => {
    if (!isAuthenticated) return;

    const checkLockStatus = async () => {
      if (document.visibilityState !== 'visible') return;
      const activeUser = currentUserRef.current;
      const token =
        sessionStorage.getItem('quizgen_token') ||
        sessionStorage.getItem('quizgen_auth_token') ||
        localStorage.getItem('quizgen_token') ||
        localStorage.getItem('quizgen_auth_token') ||
        apiClient.getAccessToken();
      if (!token) return;

      try {
        const res = await apiClient.fetch(`${API_BASE}/auth/me`, {
          method: 'GET',
          headers: {
            Authorization: `Bearer ${token}`,
            'X-User-Email': activeUser?.email || '',
            'X-User-Id': activeUser?.id || '',
            'Content-Type': 'application/json',
          },
        });

        if (res.status === 401) {
          return;
        }
        if (res.status === 403) {
          const errData = await res.json().catch(() => ({}));
          const lockMsg = errData.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.';
          apiClient.clearAuth();
          localStorage.removeItem('quizgen_token');
          localStorage.removeItem('quizgen_auth_token');
          localStorage.removeItem('quizgen_refresh_token');
          localStorage.removeItem('quizgen_user');
          setCurrentUser(null);
          setIsAuthenticated(false);
          setAuthScreen('login');
          setLockedAlert({ isOpen: true, message: lockMsg });
        } else if (res.ok) {
          const data = await res.json();
          if (data.status === 'locked' || data.is_active === false) {
            const reasonPart = data.lock_reason ? ` Lý do: ${data.lock_reason}.` : '';
            const untilPart = data.locked_until ? ` Thời gian tự động mở khóa: ${data.locked_until}.` : '';
            const lockMsg = `Tài khoản của bạn đã bị tạm khóa bởi Quản trị viên.${reasonPart}${untilPart} Vui lòng liên hệ Ban Quản trị UTH.`;
            apiClient.clearAuth();
            localStorage.removeItem('quizgen_token');
            localStorage.removeItem('quizgen_auth_token');
            localStorage.removeItem('quizgen_refresh_token');
            localStorage.removeItem('quizgen_user');
            setCurrentUser(null);
            setIsAuthenticated(false);
            setAuthScreen('login');
            setLockedAlert({ isOpen: true, message: lockMsg });
          } else {
            const latestUser = currentUserRef.current;
            const latestScreen = currentScreenRef.current;
            if (
              data.email &&
              latestUser?.email &&
              String(data.email).trim().toLowerCase() !== latestUser.email.trim().toLowerCase()
            ) {
              console.warn(
                '[AUTH] Phát hiện lệch phiên giữa /auth/me và tab hiện tại — bỏ qua cập nhật chéo tài khoản:',
                data.email,
                '!=',
                latestUser.email
              );
              return;
            }
            // 0. Đồng bộ hồ sơ & avatar chuẩn từ auth.db để tránh lệch cache giữa nhiều tab
            const serverAvatar =
              data.avatar_url !== undefined
                ? data.avatar_url || ''
                : data.avatarUrl !== undefined
                ? data.avatarUrl || ''
                : latestUser?.avatarUrl || '';
            const serverFullName = data.full_name || data.fullName || latestUser?.fullName || '';
            const serverTitle =
              data.academic_title !== undefined
                ? data.academic_title || ''
                : data.academicTitle !== undefined
                ? data.academicTitle || ''
                : latestUser?.academicTitle || '';
            if (
              latestUser &&
              (serverAvatar !== (latestUser.avatarUrl || '') ||
                (serverFullName && serverFullName !== latestUser.fullName) ||
                serverTitle !== (latestUser.academicTitle || ''))
            ) {
              const syncedProfile: UserProfile = {
                ...latestUser,
                avatarUrl: serverAvatar,
                fullName: serverFullName || latestUser.fullName,
                academicTitle: serverTitle,
              };
              currentUserRef.current = syncedProfile;
              setCurrentUser(syncedProfile);
              sessionStorage.setItem('quizgen_user', JSON.stringify(syncedProfile));
              if (
                localStorage.getItem('quizgen_remember_me') === 'true' &&
                sessionStorage.getItem('quizgen_remember_me') !== 'false'
              ) {
                localStorage.setItem('quizgen_user', JSON.stringify(syncedProfile));
              }
              if (syncedProfile.email) {
                if (serverAvatar) {
                  saveUserAvatarSync(syncedProfile.email, serverAvatar);
                } else {
                  clearUserAvatarSync(syncedProfile.email);
                }
              }
            }

            // 1. Đồng bộ thay đổi vai trò (Role)
            if (data.email !== 'lecturer@quizgen.ai' && data.role && latestUser && data.role !== latestUser.role) {
              const newRole = data.role as UserRole;
              const updatedUser: UserProfile = {
                ...latestUser,
                role: newRole,
                roleLabel:
                  newRole === 'head_of_department'
                    ? 'Trưởng bộ môn'
                    : newRole === 'admin'
                    ? 'Quản trị Hệ thống'
                    : newRole === 'student'
                    ? 'Học sinh / Sinh viên'
                    : 'Giảng viên',
              };
              currentUserRef.current = updatedUser;
              setCurrentUser(updatedUser);
              sessionStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
              if (
                localStorage.getItem('quizgen_remember_me') === 'true' &&
                sessionStorage.getItem('quizgen_remember_me') !== 'false'
              ) {
                localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
              }
              if (newRole === 'student') {
                setStudentTab('overview');
                setCurrentScreen('dashboard');
                handleShowToast(
                  'info',
                  'Thay đổi phân quyền',
                  'Tài khoản của bạn đã được chuyển sang trang Học sinh / Sinh viên.'
                );
              } else if (newRole !== 'admin' && latestScreen === 'admin_portal') {
                setCurrentScreen('dashboard');
                handleShowToast(
                  'info',
                  'Thay đổi phân quyền',
                  `Vai trò của bạn đã được chuyển sang: ${updatedUser.roleLabel}.`
                );
              } else if (newRole === 'admin' && latestScreen !== 'admin_portal') {
                setCurrentScreen('admin_portal');
                handleShowToast(
                  'info',
                  'Cấp quyền Quản trị viên',
                  'Tài khoản của bạn đã được nâng cấp lên Quản trị viên (Admin).'
                );
              } else {
                handleShowToast(
                  'info',
                  'Thay đổi phân quyền',
                  `Vai trò của bạn đã được chuyển sang: ${updatedUser.roleLabel}.`
                );
              }
            }

            // 2. Đồng bộ gói dịch vụ (Plan Tier) theo thời gian thực — chỉ báo toast DUY NHẤT 1 lần khi gói thực sự đổi
            const serverTier = (data.plan_tier || data.planTier || 'FREE').toUpperCase();
            const userAfterRole = currentUserRef.current;
            const localTier = (userAfterRole?.planTier || 'FREE').toUpperCase();
            if (serverTier !== localTier && userAfterRole) {
              const updatedUser: UserProfile = {
                ...userAfterRole,
                planTier: serverTier,
              };
              currentUserRef.current = updatedUser;
              setCurrentUser(updatedUser);
              sessionStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
              if (
                localStorage.getItem('quizgen_remember_me') === 'true' &&
                sessionStorage.getItem('quizgen_remember_me') !== 'false'
              ) {
                localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
              }
              void fetchSubscription(userAfterRole.id);

              const notifiedKey = `quizgen_notified_tier_${userAfterRole.id}`;
              const lastNotifiedTier = (localStorage.getItem(notifiedKey) || '').toUpperCase();
              if (lastNotifiedTier !== serverTier) {
                localStorage.setItem(notifiedKey, serverTier);
                if (serverTier === 'FREE' && localTier !== 'FREE') {
                  handleShowToast(
                    'warning',
                    'Thu hồi gói dịch vụ',
                    'Gói dịch vụ của bạn đã được điều chỉnh về Gói Trải Nghiệm (Free).'
                  );
                } else if (serverTier !== 'FREE' && lastNotifiedTier !== '') {
                  handleShowToast(
                    'success',
                    'Cập nhật gói dịch vụ',
                    `Tài khoản của bạn đã được nâng cấp lên gói: ${serverTier}.`
                  );
                }
              }
            } else if (userAfterRole) {
              const notifiedKey = `quizgen_notified_tier_${userAfterRole.id}`;
              if (!localStorage.getItem(notifiedKey)) {
                localStorage.setItem(notifiedKey, serverTier);
              }
            }
          }
        }
      } catch {}
    };

    const handleFocusSync = () => {
      void checkLockStatus();
    };
    window.addEventListener('focus', handleFocusSync);
    const intervalId = setInterval(checkLockStatus, 5000);
    return () => {
      window.removeEventListener('focus', handleFocusSync);
      clearInterval(intervalId);
    };
  }, [isAuthenticated, API_BASE]);

  // ─── Real-time Multi-Tab Role Synchronization Listener ─────────────────────
  useEffect(() => {
    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === 'quizgen_role_sync' && e.newValue) {
        try {
          const syncData = JSON.parse(e.newValue);
          if (
            currentUser &&
            (syncData.userId === currentUser.id ||
             (syncData.email && syncData.email.toLowerCase() === currentUser.email.toLowerCase()))
          ) {
            const newRole = syncData.newRole as UserRole;
            const updatedUser: UserProfile = {
              ...currentUser,
              role: newRole,
              roleLabel:
                newRole === 'head_of_department'
                  ? 'Trưởng bộ môn'
                  : newRole === 'admin'
                  ? 'Quản trị Hệ thống'
                  : newRole === 'student'
                  ? 'Học sinh / Sinh viên'
                  : 'Giảng viên',
            };
            currentUserRef.current = updatedUser;
            setCurrentUser(updatedUser);
            localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
            if (newRole === 'student') {
              setStudentTab('overview');
              setCurrentScreen('dashboard');
              handleShowToast(
                'info',
                'Thay đổi phân quyền',
                'Tài khoản của bạn đã được chuyển sang trang Học sinh / Sinh viên.'
              );
            } else if (newRole !== 'admin' && currentScreen === 'admin_portal') {
              setCurrentScreen('dashboard');
              handleShowToast(
                'info',
                'Thay đổi phân quyền',
                `Vai trò của bạn đã được cập nhật thành: ${updatedUser.roleLabel}.`
              );
            } else if (newRole === 'admin' && currentScreen !== 'admin_portal') {
              setCurrentScreen('admin_portal');
              handleShowToast(
                'info',
                'Cấp quyền Quản trị viên',
                'Tài khoản của bạn đã được nâng lên Quản trị viên (Admin).'
              );
            }
          }
        } catch {}
      }
    };
    window.addEventListener('storage', handleStorageChange);
    return () => window.removeEventListener('storage', handleStorageChange);
  }, [currentUser, currentScreen]);

  // ─── Security Guard: Non-admin users cannot stay on admin_portal ───────────
  useEffect(() => {
    if (isAuthenticated && currentUser && currentUser.role !== 'admin' && currentScreen === 'admin_portal') {
      setCurrentScreen('dashboard');
    }
  }, [isAuthenticated, currentUser?.role, currentScreen]);

  // ─── Lắng nghe sự kiện tài khoản bị khóa / xóa từ ApiClient ───────────────────────
  useEffect(() => {
    const handleAccountLocked = (e: any) => {
      const lockMsg = e.detail || 'Tài khoản của bạn đã bị khóa bởi Quản trị viên.';
      apiClient.clearAuth();
      setCurrentUser(null);
      setIsAuthenticated(false);
      setAuthScreen('login');
      setLockedAlert({ isOpen: true, message: lockMsg });
    };

    const handleAuthRevoked = (e: any) => {
      const msg = e?.detail || 'Phiên làm việc đã bị thu hồi do tài khoản không còn tồn tại trên hệ thống.';
      apiClient.clearAuth();
      setCurrentUser(null);
      setIsAuthenticated(false);
      setAuthScreen('login');
      handleShowToast('error', 'Phiên Đăng Nhập Đã Bị Thu Hồi', msg);
    };

    const handleTokenQuotaExceeded = (e: any) => {
      const detail = e?.detail || {};
      setTokenQuotaExceededInfo(detail);
    };

    const handleOpenPricingModal = () => {
      setTokenQuotaExceededInfo(null);
      setIsPricingModalOpen(true);
    };

    window.addEventListener('quizgen:account-locked', handleAccountLocked);
    window.addEventListener('quizgen:auth-revoked', handleAuthRevoked);
    window.addEventListener('quizgen:token-quota-exceeded', handleTokenQuotaExceeded);
    window.addEventListener('quizgen:open-pricing-modal', handleOpenPricingModal);

    return () => {
      window.removeEventListener('quizgen:account-locked', handleAccountLocked);
      window.removeEventListener('quizgen:auth-revoked', handleAuthRevoked);
      window.removeEventListener('quizgen:token-quota-exceeded', handleTokenQuotaExceeded);
      window.removeEventListener('quizgen:open-pricing-modal', handleOpenPricingModal);
    };
  }, []);

  // Bỏ vòng lặp checkSessionAlive 30s trùng với checkLockStatus 20s ở trên để giảm nghẽn auth-service

  const handleShowToast = useCallback((
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    const newToast: ToastMessage = { id, type, title, message, onClick };
    setToasts((prev) => [newToast, ...prev.slice(0, 3)]); // Giữ tối đa 4 toast mới nhất

    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5500);
  }, []);

  // Real-time SEB violation alerts for Lecturers owning active assignments
  useEffect(() => {
    const role = String(currentUser?.role || '').toLowerCase();
    if (!isAuthenticated || !currentUser?.email || (role !== 'lecturer' && role !== 'head_of_department')) {
      return;
    }
    const seenCounts: Record<string, number> = {};
    let initialized = false;
    let active = true;

    const pollAlerts = async () => {
      try {
        const res = await apiClient.fetch(
          `${API_BASE}/student/assignments/lecturer-alerts?lecturer_email=${encodeURIComponent(currentUser.email)}`
        );
        if (!res.ok || !active) return;
        const data = await res.json();
        const alerts: any[] = Array.isArray(data?.alerts) ? data.alerts : [];
        for (const al of alerts) {
          const id = String(al.attemptId || '');
          const cnt = Number(al.outCount || 0);
          if (!id || cnt <= 0) continue;
          if (!initialized) {
            seenCounts[id] = cnt;
            continue;
          }
          const prev = seenCounts[id] || 0;
          if (cnt > prev) {
            seenCounts[id] = cnt;
            handleShowToast(
              'warning',
              'Cảnh báo thoát màn hình thi (SEB)',
              `${al.studentName} vừa thoát web ở "${al.assignmentTitle}" (tích lũy ${cnt} lần${cnt > 2 ? ' — vượt ngưỡng > 2 lần' : ''}).`
            );
          }
        }
        initialized = true;
      } catch {}
    };

    void pollAlerts();
    const timer = window.setInterval(() => {
      void pollAlerts();
    }, 4000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isAuthenticated, currentUser?.email, currentUser?.role, handleShowToast]);

  const handleDismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // ─── Global Notification Hub (Slack/Discord WebSocket + Safe Fallback) ────
  useEffect(() => {
    if (!isAuthenticated || !currentUser?.email) {
      realtimeClient.disconnect();
      setUnreadQGroupCount(0);
      setIncomingHuddleCall(null);
      notifiedAppMsgIdsRef.current.clear();
      isFirstQGroupCheckRef.current = true;
      return;
    }

    const myEmail = currentUser.email.toLowerCase().trim();

    const evaluateHuddleRooms = (rooms: Record<string, any> | null | undefined) => {
      if (!rooms || typeof rooms !== 'object') {
        setIncomingHuddleCall(null);
        return;
      }
      const now = Date.now();
      const incoming: any = Object.values(rooms).find((r: any) => {
        if (!r || r.isRinging === false || r.state === 'ended') return false;
        if ((r.callerEmail || '').toLowerCase() === myEmail) return false;

        const declinedList = Array.isArray(r.declinedBy) ? r.declinedBy.map((e: string) => String(e).toLowerCase()) : [];
        if (declinedList.includes(myEmail)) return false;

        const alreadyInCall = (r.peers || []).some(
          (p: any) => (p.email || '').toLowerCase() === myEmail
        );
        if (alreadyInCall) return false;

        const dismissKey = r.callId || r.roomId;
        const dismissedUntil = dismissedCallsRef.current[dismissKey] || dismissedCallsRef.current[r.roomId];
        if (dismissedUntil && now < dismissedUntil) return false;

        if (r.isDirect) {
          const partner = (r.directPartnerEmail || '').toLowerCase().trim();
          const roomStr = (r.roomId || '').toLowerCase();
          const normalizedMyEmail = sanitizeHuddleId(myEmail);
          const members = (r.members || []).map((m: string) => String(m).toLowerCase().trim());
          if (partner && partner === myEmail) return true;
          if (members.includes(myEmail)) return true;
          if (roomStr.includes(myEmail) || (normalizedMyEmail && roomStr.includes(normalizedMyEmail))) return true;
          return false;
        }
        const members = (r.members || []).map((m: string) => String(m).toLowerCase());
        return members.length > 0 && members.includes(myEmail);
      });

      if (incoming) {
        const muted = isGroupMuted(incoming.groupId || incoming.roomId, myEmail);
        setIsIncomingHuddleMuted(muted);
        setIncomingHuddleCall((prev) => {
          if (prev && prev.roomId === incoming.roomId && prev.callId === incoming.callId) {
            return prev;
          }
          return {
            roomId: incoming.roomId,
            callId: incoming.callId,
            callerName: incoming.callerName || 'Đồng nghiệp',
            callerEmail: incoming.callerEmail,
            groupName: incoming.groupName,
            isDirect: Boolean(incoming.isDirect),
            groupId: incoming.groupId || incoming.roomId,
            members: Array.isArray(incoming.members) ? incoming.members : [],
          };
        });
      } else {
        setIncomingHuddleCall(null);
      }
    };

    const pollQGroupNotifications = async () => {
      try {
        const qgRes = await apiClient
          .fetch(`${API_BASE}/documents/qgroups?email=${encodeURIComponent(myEmail)}`, {
            headers: { 'X-Quanta-Silent': '1' },
          })
          .catch(() => null);
        if (qgRes && qgRes.ok) {
          const groups = await qgRes.json().catch(() => null);
          if (Array.isArray(groups)) {
            let totalUnreadGroups = 0;
            let hiddenTokens = new Set<string>();
            try {
              const rawHidden = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`);
              if (rawHidden) hiddenTokens = new Set(JSON.parse(rawHidden) as string[]);
            } catch {}
            const isSeedPoll = isFirstQGroupCheckRef.current;

            for (const g of groups) {
              const gid = String(g.id || '').trim().toLowerCase();
              const isStudyChan = Boolean((g as any).isStudyChannel) || gid.startsWith('sgrp-');
              const ownerEm = String(g.ownerEmail || '').toLowerCase().trim();
              if (isStudyChan && currentUser?.role !== 'student' && ownerEm !== myEmail) {
                continue;
              }
              const isHidden = Boolean(
                (g.id && hiddenTokens.has(g.id)) ||
                  (g.code && hiddenTokens.has(g.code)) ||
                  (g.isDirect && g.directPartnerEmail && hiddenTokens.has(`dm_partner:${String(g.directPartnerEmail).trim().toLowerCase()}`))
              );
              const msgs: any[] = Array.isArray(g.messages) ? g.messages : [];
              const hasUnread = !isHidden && msgs.some((m) => {
                if (!m || m.isSystem) return false;
                const sender = (m.senderEmail || '').toLowerCase().trim();
                if (sender === myEmail) return false;
                const readBy: string[] = Array.isArray(m.readBy) ? m.readBy.map((r: string) => r.toLowerCase().trim()) : [];
                return !readBy.includes(myEmail);
              });
              if (hasUnread) totalUnreadGroups++;

              if (isSeedPoll) {
                for (const m of msgs) {
                  if (m?.id) notifiedAppMsgIdsRef.current.add(String(m.id));
                }
                continue;
              }

              const unseenIncoming = msgs.filter((m) => {
                if (!m?.id || m.isSystem) return false;
                const mid = String(m.id);
                if (notifiedAppMsgIdsRef.current.has(mid)) return false;
                notifiedAppMsgIdsRef.current.add(mid);
                const sender = (m.senderEmail || '').toLowerCase().trim();
                if (sender === myEmail) return false;
                const readBy: string[] = Array.isArray(m.readBy) ? m.readBy.map((r: string) => r.toLowerCase().trim()) : [];
                return !readBy.includes(myEmail);
              });

              if (!isHidden && unseenIncoming.length > 0 && currentScreen !== 'qgroup') {
                const last = unseenIncoming[unseenIncoming.length - 1];
                const isMuted = isGroupMuted(g.id, myEmail);
                if (!isMuted) {
                  void ringtoneManager.playSingleNotificationChime();
                }
                const isDirectChat = Boolean(g.isDirect || g.type === 'direct');
                const categoryTag = isDirectChat
                  ? '[Bạn bè]'
                  : `[Nhóm #${g.name || 'Kênh học thuật'}]`;
                const senderDisplay = last.senderName || 'Đồng nghiệp';

                handleShowToast(
                  'info',
                  `${categoryTag} Tin nhắn mới từ ${senderDisplay}`,
                  last.text || '[Tệp đính kèm]',
                  () => {
                    sessionStorage.setItem('qgroup_selected_group_id', g.id);
                    sessionStorage.setItem('quizgen_direct_open_chat', 'true');
                    if (currentUser?.role === 'student') {
                      setStudentTab('groups');
                      setCurrentScreen('dashboard');
                    } else {
                      setCurrentScreen('qgroup');
                    }
                    setIsMobileMenuOpen(false);
                    window.dispatchEvent(new CustomEvent('quizgen:open-group', { detail: { groupId: g.id } }));
                  }
                );
              }
            }

            setUnreadQGroupCount(totalUnreadGroups);
            isFirstQGroupCheckRef.current = false;
          }
        }
      } catch {
        // Ignored in background sync
      }
    };

    const pollAll = async () => {
      const huddleRes = await apiClient.fetch(`${API_BASE}/huddle/active`).catch(() => null);
      if (huddleRes && huddleRes.ok) {
        const huddleData = await huddleRes.json().catch(() => null);
        evaluateHuddleRooms(huddleData?.rooms);
      }
      await pollQGroupNotifications();
    };

    let isPollingNotifs = false;
    let qgroupSyncTimer: number | null = null;
    const runFullSync = async () => {
      if (isPollingNotifs || document.visibilityState !== 'visible') return;
      isPollingNotifs = true;
      try {
        await pollAll();
      } finally {
        isPollingNotifs = false;
      }
    };

    const scheduleQGroupNotifSync = () => {
      if (qgroupSyncTimer !== null) window.clearTimeout(qgroupSyncTimer);
      qgroupSyncTimer = window.setTimeout(() => {
        qgroupSyncTimer = null;
        void pollQGroupNotifications();
      }, 250);
    };

    const onRealtimeEvent = (evt: RealtimeEvent) => {
      if (!evt?.type) return;
      if (evt.type === 'session.revoked') {
        const claims = decodeJwtClaimsClient(apiClient.getAccessToken());
        const mySid = String(claims?.sid || '');
        const myIat = Number(claims?.iat || 0);
        const keepSid = String(evt.payload?.keepSid || '');
        const revokedBefore = Number(evt.payload?.revokedBefore || 0);
        const isCurrentKept = Boolean(mySid && keepSid && mySid === keepSid);
        const isNewerThanBarrier = revokedBefore > 0 && myIat > revokedBefore;
        if (!isCurrentKept && !isNewerThanBarrier) {
          realtimeClient.disconnect();
          apiClient.notifyAuthRevoked(
            String(evt.payload?.reason || 'Phiên đăng nhập trên thiết bị này đã bị đăng xuất từ xa. Vui lòng đăng nhập lại.')
          );
        }
        return;
      }
      if (evt.type === 'connected') {
        if (evt.payload?.rooms) {
          evaluateHuddleRooms(evt.payload.rooms);
        }
        return;
      }
      if (evt.type === 'huddle.callMissed') {
        const missedRoomId = String(evt.payload?.roomId || '');
        setIncomingHuddleCall((prev) => (prev && prev.roomId === missedRoomId ? null : prev));
        return;
      }
      if (evt.type === 'huddle.updated') {
        if (evt.payload?.rooms) {
          evaluateHuddleRooms(evt.payload.rooms);
        } else {
          void apiClient
            .fetch(`${API_BASE}/huddle/active`)
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => evaluateHuddleRooms(d?.rooms))
            .catch(() => {});
        }
        return;
      }
      if (evt.type === 'qgroup.message' || evt.type === 'qgroup.updated' || evt.type === 'qgroup.read') {
        scheduleQGroupNotifSync();
      }
    };

    realtimeClient.connect(myEmail, apiClient.getAccessToken());
    const unsubRealtime = realtimeClient.subscribe(onRealtimeEvent);
    void runFullSync();

    const handleVisibilityWake = () => {
      if (document.visibilityState === 'visible') {
        void runFullSync();
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityWake);

    // Fallback poll ONLY when WebSocket is disconnected (25s)
    const intervalId = setInterval(() => {
      if (!realtimeClient.isConnected()) {
        void runFullSync();
      }
    }, 25000);

    return () => {
      unsubRealtime();
      document.removeEventListener('visibilitychange', handleVisibilityWake);
      if (qgroupSyncTimer !== null) window.clearTimeout(qgroupSyncTimer);
      clearInterval(intervalId);
    };
  }, [isAuthenticated, currentUser?.email, currentScreen, handleShowToast]);

  // Thông báo nếu phiên trước đó đã hết hạn khi mở trang
  useEffect(() => {
    if (initialSession.wasExpired) {
      handleShowToast(
        'warning',
        'Phiên làm việc đã hết hạn',
        'Hệ thống đã tự động kết thúc phiên do không có thao tác trong 15 phút nhằm bảo vệ an toàn dữ liệu khảo thí.'
      );
    }
  }, [initialSession.wasExpired, handleShowToast]);

  // ─── Cơ chế Tự Động Đăng Xuất Khi Không Hoạt Động (Inactivity Timeout 15 Phút) ────
  useEffect(() => {
    if (!isAuthenticated) return;

    let lastInteraction = Date.now();

    const recordActivity = () => {
      const now = Date.now();
      // Throttle ghi nhận hoạt động mỗi 5 giây
      if (now - lastInteraction > 5000) {
        lastInteraction = now;
        sessionStorage.setItem('quizgen_last_active', now.toString());
        if (localStorage.getItem('quizgen_remember_me') === 'true') {
          localStorage.setItem('quizgen_last_active', now.toString());
        }
      }
    };

    const events = ['mousedown', 'keydown', 'touchstart', 'scroll', 'click'];
    events.forEach((evt) => window.addEventListener(evt, recordActivity, { passive: true }));

    // Kiểm tra định kỳ mỗi 10 giây xem có vượt quá 15 phút không thao tác
    const idleCheckInterval = setInterval(() => {
      const now = Date.now();
      const lastActiveStr =
        sessionStorage.getItem('quizgen_last_active') ||
        localStorage.getItem('quizgen_last_active');
      const lastActive = lastActiveStr ? parseInt(lastActiveStr, 10) : lastInteraction;

      if (now - lastActive > INACTIVITY_TIMEOUT_MS) {
        // Tự động thu hồi phiên
        apiClient.clearAuth();
        localStorage.removeItem('quizgen_token');
        localStorage.removeItem('quizgen_auth_token');
        localStorage.removeItem('quizgen_user');
        localStorage.removeItem('quizgen_remember_me');
        localStorage.removeItem('quizgen_last_active');
        sessionStorage.removeItem('quizgen_token');
        sessionStorage.removeItem('quizgen_auth_token');
        sessionStorage.removeItem('quizgen_user');
        sessionStorage.removeItem('quizgen_last_active');

        setCurrentUser(null);
        setIsAuthenticated(false);
        setAuthScreen('login');

        handleShowToast(
          'warning',
          'Phiên làm việc đã hết hạn',
          'Hệ thống đã tự động đăng xuất do Thầy/Cô không thao tác trong 12 tiếng để bảo đảm an toàn dữ liệu khảo thí.'
        );
      }
    }, 10000);

    return () => {
      events.forEach((evt) => window.removeEventListener(evt, recordActivity));
      clearInterval(idleCheckInterval);
    };
  }, [isAuthenticated, handleShowToast]);

  // Lắng nghe sự kiện hết hạn token từ ApiClient để xử lý tự động đăng xuất
  useEffect(() => {
    const unbind = apiClient.onAuthExpired(() => {
      // Ưu tiên bảo vệ phiên người dùng: Nếu còn tài khoản trong localStorage thì không đăng xuất đột ngột
      const savedUserStr = localStorage.getItem('quizgen_user');
      if (savedUserStr) {
        try {
          const u = JSON.parse(savedUserStr);
          if (u && u.id) {
            console.warn('[AUTH] Bảo vệ phiên làm việc của người dùng, không tự động đăng xuất ngoài ý muốn.');
            return;
          }
        } catch {}
      }

      setIsAuthenticated(false);
      setCurrentUser(null);
      setAuthScreen('login');
      handleShowToast(
        'warning',
        'Phiên làm việc hết hạn',
        'Mã xác thực JWT đã hết hiệu lực. Vui lòng đăng nhập lại.'
      );
    });
    return unbind;
  }, [handleShowToast]);
  // Đồng bộ câu hỏi & cấu hình đề xuyên trình duyệt qua Backend DB (chỉ dành cho luồng Giảng viên / HoD)
  useEffect(() => {
    if (!isAuthenticated || !currentUser?.id || currentUser.role === 'student' || currentUser.role === 'admin') {
      hasInitialWorkspaceSyncedRef.current = null;
      return;
    }
    const uid = currentUser.id;
    let isCancelled = false;

    const readCurrentLocalQs = (): Question[] => {
      if (questionsRef.current && questionsRef.current.length > 0) {
        return filterCleanQuestions(questionsRef.current);
      }
      try {
        const pendingKey = getUserPendingQuestionStorageKey(uid);
        const userKey = getUserQuestionStorageKey(uid);
        const raw = localStorage.getItem(pendingKey) || localStorage.getItem(userKey);
        if (raw) {
          return filterCleanQuestions(JSON.parse(raw));
        }
      } catch {}
      return [];
    };

    const syncWorkspace = async (isInitialMount: boolean) => {
      const now = Date.now();
      if (!isInitialMount && now - lastWorkspacePullRef.current < 6000) return;
      lastWorkspacePullRef.current = now;

      const localQs = readCurrentLocalQs();
      const localUpdatedAt = readLocalUpdatedAt(uid);
      const server = await pullWorkspaceFromServer(API_BASE, uid);
      if (isCancelled) return;

      if (server && server.questions.length > 0 && (localQs.length === 0 || server.updatedAtMs > localUpdatedAt + 500)) {
        skipNextCloudPushRef.current = true;
        writeLocalUpdatedAt(uid, server.updatedAtMs);
        try {
          const userKey = getUserQuestionStorageKey(uid);
          const pendingKey = getUserPendingQuestionStorageKey(uid);
          localStorage.setItem(userKey, JSON.stringify(server.questions));
          localStorage.setItem(pendingKey, JSON.stringify(server.questions));
        } catch {}
        if (server.examMeta) {
          writeLocalExamMeta(uid, server.examMeta);
          setWorkspaceSyncEpoch((e) => e + 1);
        }
        setQuestions(server.questions);
        hasInitialWorkspaceSyncedRef.current = uid;
        if (localQs.length === 0) {
          handleShowToast(
            'info',
            'Đã đồng bộ bộ câu hỏi',
            `Đã tải ${server.questions.length} câu hỏi từ tài khoản của bạn.`
          );
        }
        return;
      }

      if (localQs.length > 0 && (!server || server.questions.length === 0 || localUpdatedAt > server.updatedAtMs + 500)) {
        const stamp = localUpdatedAt || Date.now();
        writeLocalUpdatedAt(uid, stamp);
        await pushWorkspaceToServer(API_BASE, uid, localQs, readLocalExamMeta(uid), stamp);
        if (isCancelled) return;
        hasInitialWorkspaceSyncedRef.current = uid;
        return;
      }

      if (server && server.examMeta && server.updatedAtMs > localUpdatedAt + 500) {
        writeLocalUpdatedAt(uid, server.updatedAtMs);
        writeLocalExamMeta(uid, server.examMeta);
        setWorkspaceSyncEpoch((e) => e + 1);
      }

      if (localQs.length === 0 && (!server || server.questions.length === 0)) {
        try {
          const queryParam = `?user_id=${encodeURIComponent(uid)}`;
          const headers: Record<string, string> = { 'X-User-Id': uid };
          const res = await apiClient.fetch(`${API_BASE}/questions${queryParam}`, { headers });
          if (res.ok && !isCancelled) {
            const data = await res.json();
            const clean = filterCleanQuestions(data);
            if (clean.length > 0) {
              skipNextCloudPushRef.current = true;
              const stamp = Date.now();
              writeLocalUpdatedAt(uid, stamp);
              try {
                const userKey = getUserQuestionStorageKey(uid);
                const pendingKey = getUserPendingQuestionStorageKey(uid);
                localStorage.setItem(userKey, JSON.stringify(clean));
                localStorage.setItem(pendingKey, JSON.stringify(clean));
              } catch {}
              setQuestions(clean);
            }
          }
        } catch {}
      }

      hasInitialWorkspaceSyncedRef.current = uid;
    };

    void syncWorkspace(true);

    const handleFocusPull = () => {
      if (document.visibilityState === 'visible') {
        void syncWorkspace(false);
      }
    };
    const handleExamMetaChanged = () => {
      const stamp = Date.now();
      writeLocalUpdatedAt(uid, stamp);
      if (cloudPushTimerRef.current) window.clearTimeout(cloudPushTimerRef.current);
      cloudPushTimerRef.current = window.setTimeout(() => {
        void pushWorkspaceToServer(API_BASE, uid, questionsRef.current, readLocalExamMeta(uid), stamp);
      }, 600);
    };

    window.addEventListener('focus', handleFocusPull);
    document.addEventListener('visibilitychange', handleFocusPull);
    window.addEventListener('quizgen:exam-meta-changed', handleExamMetaChanged);
    return () => {
      isCancelled = true;
      window.removeEventListener('focus', handleFocusPull);
      document.removeEventListener('visibilitychange', handleFocusPull);
      window.removeEventListener('quizgen:exam-meta-changed', handleExamMetaChanged);
    };
  }, [isAuthenticated, currentUser?.id, handleShowToast]);

  const handleUpdateQuestion = async (updated: Question) => {
    setQuestions((prev) => {
      const next = prev.map((q) => (q.id === updated.id ? updated : q));
      try {
        const uid = currentUser?.id;
        const userKey = getUserQuestionStorageKey(uid);
        const pendingKey = getUserPendingQuestionStorageKey(uid);
        localStorage.setItem(userKey, JSON.stringify(next));
        localStorage.setItem(pendingKey, JSON.stringify(next));
      } catch {}
      return next;
    });
    try {
      const cmdRes = await runCommand('exam.review', {
        action: 'patch_question',
        questionId: updated.id,
        userId: currentUser?.id,
        patch: {
          question: updated.question,
          questionType: updated.questionType,
          answerMode: updated.answerMode,
          points: updated.points,
          sectionId: updated.sectionId,
          sectionTitle: updated.sectionTitle,
          sectionOrder: updated.sectionOrder,
          examStandard: updated.examStandard,
          passageData: updated.passageData,
          options: updated.options,
          correctAnswerId: updated.correctAnswerId,
          correctAnswerIds: updated.correctAnswerIds,
          shortAnswer: updated.shortAnswer,
          sampleAnswer: updated.sampleAnswer,
          essayRubric: updated.essayRubric,
          statements: updated.statements,
          matchingPairs: updated.matchingPairs,
          answerLines: updated.answerLines,
          answerLineSpacing: updated.answerLineSpacing,
          answerLineWidthPct: updated.answerLineWidthPct,
          explanation: updated.explanation,
          bloomLevel: updated.bloomLevel,
          confidenceScore: updated.confidenceScore,
          textbookName: updated.textbookName,
          chapter: updated.chapter,
          status: updated.status,
          sourceChunkId: updated.sourceChunkId,
          imageUrl: updated.imageUrl,
          imageCaption: updated.imageCaption,
          imageWidthPct: updated.imageWidthPct,
          imagePositionPct: updated.imagePositionPct,
          imageAlign: updated.imageAlign,
          imageOffsetPct: updated.imageOffsetPct,
          hasFormula: updated.hasFormula,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
        skipStorageSync: true,
      });
      if (!cmdRes.ok) {
        handleShowToast(
          'warning',
          'Chưa đồng bộ được lên máy chủ',
          cmdRes.error || 'Thay đổi câu hỏi đã lưu cục bộ nhưng chưa đồng bộ lên cơ sở dữ liệu.',
        );
      }
    } catch (err: any) {
      handleShowToast(
        'warning',
        'Lỗi đồng bộ câu hỏi',
        err?.message || 'Thay đổi đã lưu cục bộ nhưng chưa gửi được lên máy chủ.',
      );
    }
  };

  const handleBatchApprove = async () => {
    const pendingIds = questions.filter((q) => q.status === 'pending').map((q) => q.id);
    if (pendingIds.length === 0) return;
    setQuestions((prev) => {
      const next = prev.map((q) => (q.status === 'pending' ? { ...q, status: 'approved' as QuestionStatus } : q));
      try {
        const uid = currentUser?.id;
        const userKey = getUserQuestionStorageKey(uid);
        const pendingKey = getUserPendingQuestionStorageKey(uid);
        localStorage.setItem(userKey, JSON.stringify(next));
        localStorage.setItem(pendingKey, JSON.stringify(next));
      } catch {}
      return next;
    });
    try {
      await runCommand('exam.review', {
        action: 'approve_all',
        questionIds: pendingIds,
        includeLecturerId: false,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
        skipStorageSync: true,
      });
    } catch (err) {
      // Local state đã cập nhật
    }
  };

  const handleGenerateSuccess = (
    newQuestions?: Question[],
    targetScreen?: ScreenId,
    opts?: { append?: boolean }
  ) => {
    if (newQuestions && newQuestions.length > 0) {
      const mergedQuestions = opts?.append
        ? (() => {
            const existingIds = new Set(questions.map((q) => String(q.id || '')));
            const stamp = Date.now().toString(36);
            const appended = newQuestions.map((q, idx) => {
              const rawId = String(q.id || `q-${stamp}-${idx}`);
              const uniqueId = existingIds.has(rawId) ? `${rawId}-app-${stamp}-${idx}` : rawId;
              existingIds.add(uniqueId);
              return uniqueId === q.id ? q : { ...q, id: uniqueId };
            });
            return [...questions, ...appended];
          })()
        : newQuestions;
      setQuestions(mergedQuestions);
      try {
        const uid = currentUser?.id;
        const userKey = getUserQuestionStorageKey(uid);
        const pendingKey = getUserPendingQuestionStorageKey(uid);
        localStorage.setItem(userKey, JSON.stringify(mergedQuestions));
        localStorage.setItem(pendingKey, JSON.stringify(mergedQuestions));
      } catch {}
    }
    const dest = targetScreen || 'review';
    setCurrentScreen(dest);
    try {
      localStorage.setItem('quizgen_active_screen', dest);
      sessionStorage.setItem('quizgen_active_screen', dest);
    } catch {}
  };

  // ─── Auth Handlers ────────────────────────────────────────────────────────
  const handleLogin = (user: UserProfile) => {
    setCurrentUser(user);
    setIsAuthenticated(true);
    const savedScreen =
      sessionStorage.getItem('quizgen_active_screen') ||
      localStorage.getItem('quizgen_active_screen');
    const validScreens: ScreenId[] = [
      'dashboard',
      'review',
      'generate',
      'bank',
      'upload',
      'forum',
      'qgroup',
      'admin_portal',
    ];
    const normalizedSavedScreen =
      savedScreen === 'study_groups' ? 'qgroup' : savedScreen;

    if (user.role === 'admin') {
      setCurrentScreen(
        normalizedSavedScreen && validScreens.includes(normalizedSavedScreen as ScreenId)
          ? (normalizedSavedScreen as ScreenId)
          : 'admin_portal'
      );
      handleShowToast(
        'success',
        'Xác thực 2FA Thành công — Mở Cổng Admin',
        `Chào mừng Quản trị viên ${user.fullName} vào Trung tâm Quản trị Hệ thống!`
      );
    } else if (user.role === 'student') {
      let hasPendingGroup = false;
      try {
        hasPendingGroup = Boolean((sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim());
      } catch {}
      setStudentTab(hasPendingGroup ? 'groups' : 'overview');
      setCurrentScreen('dashboard');
      handleShowToast(
        'success',
        'Đăng nhập thành công',
        `Chào mừng ${user.fullName} đến với Cổng Học sinh / Sinh viên QuizGen AI!`
      );
    } else {
      setCurrentScreen(
        normalizedSavedScreen &&
          validScreens.includes(normalizedSavedScreen as ScreenId) &&
          normalizedSavedScreen !== 'admin_portal'
          ? (normalizedSavedScreen as ScreenId)
          : 'dashboard'
      );
      const title = user.academicTitle ? `${user.academicTitle} ` : '';
      handleShowToast(
        'success',
        'Đăng nhập thành công',
        `Chào mừng ${title}${user.fullName} trở lại Không gian Làm đề Giảng viên!`
      );
    }
  };

  const handleRegister = (user: UserProfile) => {
    setCurrentUser(user);
    setIsAuthenticated(true);
    setCurrentScreen('dashboard');
    if (user.role === 'student') {
      setStudentTab('overview');
      handleShowToast(
        'success',
        'Đăng ký tài khoản Sinh viên thành công',
        `Chào mừng ${user.fullName} gia nhập Cổng Ôn tập & Thi thử QuizGen AI!`
      );
    } else {
      handleShowToast(
        'success',
        'Đăng ký tài khoản Giảng viên thành công',
        `Chào mừng ${user.fullName} đã gia nhập hệ thống QuizGen AI!`
      );
    }
  };

  const handleLogout = async () => {
    // 0. Báo offline lên Redis Presence ngay trước khi thu hồi token
    await sendOfflinePresence();
    // 1. Thử gọi backend logout thu hồi token
    const token = apiClient.getAccessToken() || localStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_auth_token');
    const refreshToken = apiClient.getRefreshToken();
    if (token || refreshToken) {
      try {
        const headers: Record<string, string> = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = `Bearer ${token}`;
        await apiClient.fetch(`${API_BASE}/auth/logout`, {
          method: 'POST',
          headers,
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
      } catch (e) {
        console.warn('[AUTH] Không thể gọi backend logout:', e);
      }
    }

    // 2. Xóa toàn bộ phiên và token
    apiClient.clearAuth();
    const uid = currentUser?.id;
    if (uid) {
      localStorage.removeItem(`quizgen_pending_review_questions_${uid}`);
      sessionStorage.removeItem(`quizgen_pending_review_questions_${uid}`);
      localStorage.removeItem(`quizgen_active_exam_meta_${uid}`);
    }
    localStorage.removeItem('quizgen_active_exam_meta_guest');
    localStorage.removeItem('quizgen_token');
    localStorage.removeItem('quizgen_auth_token');
    localStorage.removeItem('quizgen_user');
    localStorage.removeItem('quizgen_remember_me');
    localStorage.removeItem('quizgen_active_screen');
    localStorage.removeItem('qgroup_selected_group_id');
    localStorage.removeItem('quizgen_pending_review_questions');
    localStorage.removeItem('quizgen_selected_book_id');
    localStorage.removeItem('quizgen_selected_book_name');
    localStorage.removeItem('quizgen_selected_book_pages');
    localStorage.removeItem('quizgen_pending_exam_blueprint');
    localStorage.removeItem('quizgen_questions');
    sessionStorage.removeItem('quizgen_token');
    sessionStorage.removeItem('quizgen_auth_token');
    sessionStorage.removeItem('quizgen_user');
    sessionStorage.removeItem('quizgen_active_screen');
    sessionStorage.removeItem('qgroup_selected_group_id');
    sessionStorage.removeItem('quizgen_pending_review_questions');
    setCurrentUser(null);
    setQuestions([]);
    setIsAuthenticated(false);
    setAuthScreen('login');
    setCurrentScreen('dashboard');
    handleShowToast('info', 'Đã đăng xuất', 'Bạn đã đăng xuất an toàn khỏi hệ thống QuizGen AI.');
  };

  const sanitizeProfileText = (val: unknown, maxLen = 160): string =>
    typeof val === 'string'
      ? val.replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, maxLen)
      : '';

  const sanitizeAvatarUri = (val: unknown): string => {
    if (typeof val !== 'string') return '';
    const trimmed = val.trim();
    if (!trimmed) return '';
    if (
      /^https?:\/\//i.test(trimmed) ||
      trimmed.startsWith('/') ||
      /^data:image\/(?:png|jpeg|jpg|webp|gif);base64,[a-z0-9+/=]+$/i.test(trimmed)
    ) {
      return trimmed;
    }
    return '';
  };

  const handleUpdateUserProfile = async (updates: Partial<UserProfile>) => {
    if (!currentUser) return;
    const nextDept = sanitizeProfileText(updates.department !== undefined ? updates.department : currentUser.department);
    const nextFaculty = sanitizeProfileText(updates.faculty !== undefined ? updates.faculty : currentUser.faculty);
    const nextUniv = sanitizeProfileText(updates.university !== undefined ? updates.university : currentUser.university);
    const nextAvatar =
      updates.avatarUrl !== undefined
        ? sanitizeAvatarUri(updates.avatarUrl)
        : sanitizeAvatarUri(currentUser.avatarUrl);
    const isAvatarChanged = updates.avatarUrl !== undefined && nextAvatar !== (currentUser.avatarUrl || '');

    const updatedUser: UserProfile = {
      ...currentUser,
      fullName: sanitizeProfileText(updates.fullName !== undefined ? updates.fullName : currentUser.fullName, 120) || currentUser.fullName,
      academicTitle: sanitizeProfileText(updates.academicTitle !== undefined ? updates.academicTitle : currentUser.academicTitle, 60),
      staffId: updates.staffId !== undefined ? sanitizeProfileText(updates.staffId, 60) : currentUser.staffId,
      academicPosition: updates.academicPosition !== undefined ? sanitizeProfileText(updates.academicPosition, 120) : currentUser.academicPosition,
      department: nextDept,
      faculty: nextFaculty,
      university: nextUniv,
      phoneNumber: updates.phoneNumber !== undefined ? sanitizeProfileText(updates.phoneNumber, 32) : currentUser.phoneNumber,
      officeRoom: updates.officeRoom !== undefined ? sanitizeProfileText(updates.officeRoom, 80) : currentUser.officeRoom,
      primarySubjects: updates.primarySubjects !== undefined ? sanitizeProfileText(updates.primarySubjects, 240) : currentUser.primarySubjects,
      researchInterests: updates.researchInterests !== undefined ? sanitizeProfileText(updates.researchInterests, 300) : currentUser.researchInterests,
      bio: updates.bio !== undefined ? sanitizeProfileText(updates.bio, 500) : currentUser.bio,
      avatarUrl: nextAvatar,
    };

    const serializedUser = serializeSafeStorageObject(
      updatedUser as unknown as Record<string, unknown>
    );
    setCurrentUser(updatedUser);
    sessionStorage.setItem('quizgen_user', serializedUser);
    let localMatchesEmail = false;
    try {
      const existingLocalRaw = localStorage.getItem('quizgen_user');
      if (existingLocalRaw) {
        const existingLocal = JSON.parse(existingLocalRaw);
        localMatchesEmail =
          String(existingLocal?.email || '').trim().toLowerCase() ===
          String(updatedUser.email || '').trim().toLowerCase();
      }
    } catch {}
    if (
      localMatchesEmail ||
      (localStorage.getItem('quizgen_remember_me') === 'true' &&
        sessionStorage.getItem('quizgen_remember_me') !== 'false')
    ) {
      localStorage.setItem('quizgen_user', serializedUser);
    }

    if (updatedUser.email) {
      if (nextAvatar) {
        saveUserAvatarSync(updatedUser.email, nextAvatar);
      } else {
        clearUserAvatarSync(updatedUser.email);
      }

      try {
        const rawProfiles = localStorage.getItem('quizgen_google_profiles') || '{}';
        const parsedProfiles = JSON.parse(rawProfiles);
        const profiles = parsedProfiles && typeof parsedProfiles === 'object' && !Array.isArray(parsedProfiles) ? parsedProfiles : {};
        const emailKey = sanitizeProfileText(updatedUser.email.toLowerCase(), 160);
        if (emailKey) {
          profiles[emailKey] = {
            fullName: updatedUser.fullName,
            academicTitle: updatedUser.academicTitle || '',
            staffId: updatedUser.staffId || '',
            academicPosition: updatedUser.academicPosition || '',
            department: nextDept,
            faculty: nextFaculty,
            university: nextUniv,
            phoneNumber: updatedUser.phoneNumber || '',
            officeRoom: updatedUser.officeRoom || '',
            primarySubjects: updatedUser.primarySubjects || '',
            researchInterests: updatedUser.researchInterests || '',
            bio: updatedUser.bio || '',
            avatarUrl: nextAvatar,
          };
          localStorage.setItem(
            'quizgen_google_profiles',
            serializeSafeStorageObject(profiles as Record<string, unknown>)
          );
        }
      } catch {}

      try {
        const cmdRes = await runCommand('account.manage', {
          action: 'update_profile',
          email: updatedUser.email,
          full_name: updatedUser.fullName,
          academic_title: updatedUser.academicTitle || '',
          staff_id: updatedUser.staffId || '',
          academic_position: updatedUser.academicPosition || '',
          university: nextUniv,
          faculty: nextFaculty,
          department: nextDept,
          phone_number: updatedUser.phoneNumber || '',
          office_room: updatedUser.officeRoom || '',
          primary_subjects: updatedUser.primarySubjects || '',
          research_interests: updatedUser.researchInterests || '',
          bio: updatedUser.bio || '',
          avatar_url: nextAvatar,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok && (cmdRes.data?.httpStatus === 403 || cmdRes.data?.httpStatus === 401)) {
          handleShowToast(
            'warning',
            'Phiên tab khác tài khoản',
            cmdRes.error || 'Trình duyệt vừa đăng nhập tài khoản khác ở tab khác. Hãy tải lại tab này để đồng bộ đúng phiên trước khi lưu hồ sơ.'
          );
          return;
        }
      } catch {}
    }

    const changedParts: string[] = [];
    if (updatedUser.fullName !== currentUser.fullName || (updatedUser.academicTitle || '') !== (currentUser.academicTitle || '')) {
      changedParts.push(`họ tên (${updatedUser.academicTitle ? updatedUser.academicTitle + ' ' : ''}${updatedUser.fullName})`);
    }
    if ((updatedUser.staffId || '') !== (currentUser.staffId || '')) changedParts.push('mã giảng viên');
    if ((updatedUser.phoneNumber || '') !== (currentUser.phoneNumber || '')) changedParts.push('số điện thoại');
    if ((updatedUser.officeRoom || '') !== (currentUser.officeRoom || '')) changedParts.push('phòng làm việc');
    if ((updatedUser.faculty || '') !== (currentUser.faculty || '') || (updatedUser.department || '') !== (currentUser.department || '')) changedParts.push('khoa / bộ môn');
    if ((updatedUser.primarySubjects || '') !== (currentUser.primarySubjects || '') || (updatedUser.researchInterests || '') !== (currentUser.researchInterests || '') || (updatedUser.bio || '') !== (currentUser.bio || '')) changedParts.push('thông tin giảng dạy & nghiên cứu');
    if (isAvatarChanged) changedParts.push(nextAvatar ? 'ảnh đại diện' : 'ảnh mặc định');

    handleShowToast(
      'success',
      isAvatarChanged ? 'Đã cập nhật ảnh đại diện & hồ sơ' : 'Đã cập nhật hồ sơ',
      changedParts.length > 0
        ? `Đã lưu đồng bộ: ${changedParts.join(', ')}.`
        : 'Thông tin hồ sơ giảng viên đã được đồng bộ an toàn.'
    );
  };

  // ─── Multi-Role Fast Switcher Handler ──────────────────────────────────────
  const handleRoleSwitch = (newRole: UserRole) => {
    let updatedUser: UserProfile;
    if (newRole === 'head_of_department') {
      updatedUser = {
        id: 'usr-head-001',
        fullName: 'Trần Thị Mai',
        academicTitle: 'PGS. TS.',
        email: 'truongbomon@vnu.edu.vn',
        faculty: 'Bộ môn Hệ thống Thông tin',
        department: 'Bộ môn Hệ thống Thông tin',
        university: 'Đại học Quốc gia',
        role: 'head_of_department',
        roleLabel: 'Trưởng bộ môn',
      };
    } else if (newRole === 'admin') {
      updatedUser = {
        id: 'usr-adm-001',
        fullName: 'Lê Hoàng Nam',
        academicTitle: 'ThS.',
        email: 'admin.khaothi@vnu.edu.vn',
        faculty: 'Phòng Khảo thí & Đảm bảo Chất lượng',
        department: 'Phòng Khảo thí & Đảm bảo Chất lượng',
        university: 'Đại học Quốc gia',
        role: 'admin',
        roleLabel: 'Quản trị Khảo thí',
      };
    } else {
      updatedUser = {
        id: 'usr-lec-001',
        fullName: 'Nguyễn Văn An',
        academicTitle: 'TS.',
        email: 'lecturer@vnu.edu.vn',
        faculty: 'Khoa Công nghệ Thông tin',
        department: 'Khoa Công nghệ Thông tin',
        university: 'Đại học Quốc gia',
        role: 'lecturer',
        roleLabel: 'Giảng viên',
      };
    }

    setCurrentUser(updatedUser);
    localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
    if (isMockAuthAllowedClient()) {
      apiClient.setTokens(
        `mock-jwt-access-${newRole}-${Date.now()}`,
        `mock-jwt-refresh-${newRole}-${Date.now()}`
      );
    }
    if (newRole !== 'lecturer' && (currentScreen === 'upload' || currentScreen === 'generate')) {
      setCurrentScreen('dashboard');
    }
    if (newRole !== 'admin' && currentScreen === 'admin_portal') {
      setCurrentScreen('dashboard');
    } else if (newRole === 'admin' && currentScreen !== 'admin_portal') {
      setCurrentScreen('admin_portal');
    }
    handleShowToast(
      'info',
      'Đã chuyển đổi vai trò',
      `Hiện đang làm việc với quyền: ${updatedUser.roleLabel} (${updatedUser.department})`
    );
  };

  const pendingCount = questions.filter((q) => q.status === 'pending' || q.status === 'submitted_to_hod').length;
  const approvedCount = questions.filter((q) => q.status === 'approved' || q.status === 'locked_for_exam').length;

  // ─── Render Auth Screens (Login / Register) ───────────────────────────────
  if (!isAuthenticated) {
    return (
      <div className="fixed inset-0 h-full w-full overflow-y-auto overflow-x-hidden bg-[#f3f7f8] text-slate-800 font-sans">
        {/* Seasonal Particle Ambient Effect */}
        <ThemeParticleOverlay
          themeId={activeThemeId}
          particleType={currentTheme.particleType}
          showParticles={showParticles}
          onToggleParticles={toggleParticles}
        />
        <ToastContainer toasts={toasts} onDismiss={handleDismissToast} />
        {lockedAlert?.isOpen && (
          <div className="fixed inset-0 z-[9999] bg-slate-900/80 backdrop-blur-sm flex items-center justify-center p-4">
            <div className="bg-white border-2 border-rose-300 rounded-3xl w-full max-w-lg p-6 sm:p-8 space-y-5 shadow-2xl animate-in fade-in zoom-in-95 duration-200">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center text-[#da1c2d] shrink-0">
                  <ShieldAlert className="w-7 h-7" />
                </div>
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[#da1c2d]">Cảnh Báo An Ninh Hệ Thống</span>
                  <h2 className="text-lg font-black text-slate-900 tracking-tight">Tài Khoản Đã Bị Khóa</h2>
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-rose-50/70 border border-rose-200 space-y-2 text-xs leading-relaxed text-slate-800">
                <p className="font-semibold text-rose-900">
                  Tài khoản của bạn đã bị hạn chế quyền truy cập và bị thu hồi phiên đăng nhập ngay lập tức bởi Quản trị viên:
                </p>
                <div className="p-3 rounded-xl bg-white border border-rose-200/80 font-medium text-[#da1c2d] whitespace-pre-wrap">
                  {lockedAlert.message}
                </div>
                <p className="text-[11px] text-slate-500">
                  Nếu bạn cho rằng đây là một sự nhầm lẫn, vui lòng liên hệ Ban Quản trị UTH hoặc Bộ môn để được hỗ trợ mở khóa.
                </p>
              </div>

              <button
                onClick={() => setLockedAlert(null)}
                className="w-full py-3 px-6 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold text-xs uppercase tracking-wide transition-all shadow-md hover:shadow-lg"
              >
                Tôi đã hiểu &amp; Xác nhận Đăng xuất
              </button>
            </div>
          </div>
        )}
        {authScreen === 'login' ? (
          <LoginScreen
            onLogin={handleLogin}
            onNavigateRegister={() => setAuthScreen('register')}
          />
        ) : (
          <RegisterScreen
            onRegister={handleRegister}
            onNavigateLogin={() => setAuthScreen('login')}
          />
        )}
      </div>
    );
  }

  // ─── Render Main Application ──────────────────────────────────────────────
  return (
    <div className="flex h-screen h-[100dvh] max-h-[100dvh] w-full max-w-full overflow-hidden fixed inset-0 bg-[#f7f9fb] text-slate-800 font-sans relative select-none">
      {/* Seasonal Particle Ambient Effect */}
      <ThemeParticleOverlay
        themeId={activeThemeId}
        particleType={currentTheme.particleType}
        showParticles={showParticles}
        onToggleParticles={toggleParticles}
      />

      {/* Toast Notification Layer */}
      <ToastContainer toasts={toasts} onDismiss={handleDismissToast} />

      {/* Global Incoming Huddle Voice Call Modal (Hiển thị tức thì trên mọi màn hình) */}
      <IncomingHuddleModal
        incomingCall={incomingHuddleCall}
        isMuted={isIncomingHuddleMuted}
        onAccept={(call) => {
          ringtoneManager.stop();
          ringtoneManager.primeFromUserGesture();
          primeHuddleAudioOutput();
          setIncomingHuddleCall(null);
          try {
            sessionStorage.removeItem('quizgen_auto_open_huddle');
            sessionStorage.removeItem('quizgen_pending_huddle_session');
            sessionStorage.setItem('qgroup_selected_group_id', call.groupId);
          } catch {}
          setIsMobileMenuOpen(false);
          const roomId = (
            call.roomId ||
            getCanonicalHuddleRoomId({
              id: call.groupId,
              isDirect: call.isDirect,
              callerEmail: call.callerEmail,
              members: call.members,
            })
          ).toLowerCase();
          handleStartGlobalHuddle({
            roomId,
            callId: call.callId,
            groupId: call.groupId || roomId,
            groupName: call.groupName || call.callerName || 'Cuộc gọi Huddle',
            isDirect: Boolean(call.isDirect),
            directPartnerEmail: call.callerEmail || '',
            directPartnerName: call.callerName || call.groupName || '',
            directPartnerAvatarUrl: getUserAvatarUrl(call.callerEmail, call.callerName) || undefined,
            callerEmail: call.callerEmail,
            callerName: call.callerName,
            members: call.members,
            isJoiningExisting: true,
          });
        }}
        onDecline={(call) => {
          ringtoneManager.stop();
          const dismissKey = call.callId || call.roomId;
          dismissedCallsRef.current[dismissKey] = Date.now() + 90000;
          setIncomingHuddleCall(null);
          apiClient
            .fetch(`${API_BASE}/huddle/dismiss`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                roomId: call.roomId,
                email: currentUser?.email || '',
                action: 'decline',
                isDirect: call.isDirect,
                callerEmail: call.callerEmail,
                members: call.members || [],
              }),
            })
            .catch(() => {});
        }}
      />

      {/* Persistent Global Huddle Call Modal & Floating Mini-Bar (Hoạt động xuyên suốt mọi màn hình) */}
      {currentUser && activeHuddleCall && (
        <HuddleCallModal
          key={activeHuddleCall.session.roomId}
          group={activeHuddleCall.group}
          session={activeHuddleCall.session}
          currentUser={currentUser}
          isMinimized={isHuddleMinimized}
          onToggleMinimize={setIsHuddleMinimized}
          onClose={() => {
            setActiveHuddleCall(null);
            setIsHuddleMinimized(false);
            window.dispatchEvent(new CustomEvent('quizgen:huddle-ended'));
          }}
        />
      )}

      {/* User Profile & Academic Info Settings Modal */}
      <UserProfileModal
        isOpen={isProfileModalOpen}
        onClose={() => setIsProfileModalOpen(false)}
        currentUser={currentUser}
        onUpdateProfile={handleUpdateUserProfile}
        onShowToast={handleShowToast}
      />

      {/* Locked Alert Modal Layer */}
      {lockedAlert?.isOpen && (
        <div className="fixed inset-0 z-[9999] bg-slate-900/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white border-2 border-rose-300 rounded-3xl w-full max-w-lg p-6 sm:p-8 space-y-5 shadow-2xl animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center text-[#da1c2d] shrink-0">
                <ShieldAlert className="w-7 h-7" />
              </div>
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#da1c2d]">Cảnh Báo An Ninh Hệ Thống</span>
                <h2 className="text-lg font-black text-slate-900 tracking-tight">Tài Khoản Đã Bị Khóa</h2>
              </div>
            </div>

            <div className="p-4 rounded-2xl bg-rose-50/70 border border-rose-200 space-y-2 text-xs leading-relaxed text-slate-800">
              <p className="font-semibold text-rose-900">
                Tài khoản của bạn đã bị hạn chế quyền truy cập và bị thu hồi phiên đăng nhập ngay lập tức bởi Quản trị viên:
              </p>
              <div className="p-3 rounded-xl bg-white border border-rose-200/80 font-medium text-[#da1c2d] whitespace-pre-wrap">
                {lockedAlert.message}
              </div>
              <p className="text-[11px] text-slate-500">
                Nếu bạn cho rằng đây là một sự nhầm lẫn, vui lòng liên hệ Ban Quản trị UTH hoặc Bộ môn để được hỗ trợ mở khóa.
              </p>
            </div>

            <button
              onClick={() => setLockedAlert(null)}
              className="w-full py-3 px-6 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold text-xs uppercase tracking-wide transition-all shadow-md hover:shadow-lg"
            >
              Tôi đã hiểu &amp; Xác nhận Đăng xuất
            </button>
          </div>
        </div>
      )}

      {/* Persistent Academic Sidebar with User & Logout */}
      <Sidebar
        currentScreen={currentScreen}
        onNavigate={(screen) => {
          if (screen === 'qgroup') {
            sessionStorage.removeItem('quizgen_direct_open_chat');
          }
          setCurrentScreen(screen);
          setIsMobileMenuOpen(false);
        }}
        pendingReviewCount={pendingCount}
        unreadQGroupCount={unreadQGroupCount}
        currentUser={currentUser}
        subscriptionInfo={subscriptionInfo}
        onLogout={handleLogout}
        adminTab={adminTab}
        onAdminTabChange={setAdminTab}
        studentTab={studentTab}
        onStudentTabChange={(tab) => {
          setStudentTab(tab);
          setCurrentScreen(tab === 'support' ? 'support' : 'dashboard');
        }}
        onUpdateProfile={handleUpdateUserProfile}
        onOpenPricingModal={() => setIsPricingModalOpen(true)}
        isMobileOpen={isMobileMenuOpen}
        onCloseMobile={() => setIsMobileMenuOpen(false)}
        onOpenProfileModal={() => {
          setIsMobileMenuOpen(false);
          setIsProfileModalOpen(true);
        }}
      />

      {/* Main Content Area */}
      <main
        className="flex-1 flex flex-col h-full overflow-hidden bg-[#f7f9fb] min-w-0 transition-colors duration-300"
        style={
          activeThemeId !== 'default'
            ? {
                background: `linear-gradient(180deg, ${currentTheme.colors.primary}08 0%, #f7f9fb 200px, #f7f9fb 100%)`,
              }
            : undefined
        }
      >
        {/* Unified Top Header Bar synchronized with User Account & Role */}
        <TopHeader
          currentScreen={currentScreen}
          currentUser={currentUser}
          subscriptionInfo={subscriptionInfo}
          unreadQGroupCount={unreadQGroupCount}
          onOpenPricingModal={() => setIsPricingModalOpen(true)}
          onLogout={handleLogout}
          onNavigate={(screen) => {
            if (screen === 'qgroup') {
              sessionStorage.removeItem('quizgen_direct_open_chat');
            }
            setCurrentScreen(screen);
            setIsMobileMenuOpen(false);
          }}
          onAdminTabChange={setAdminTab}
          studentTab={studentTab}
          onRoleSwitch={handleRoleSwitch}
          onShowToast={handleShowToast}
          onToggleMobileMenu={() => setIsMobileMenuOpen((prev) => !prev)}
          onOpenProfileModal={() => setIsProfileModalOpen(true)}
        />

        {/* Peak Exam Mode Banner */}
        {systemConfig.peak_exam_mode && (
          <div className="bg-amber-50 border-b border-amber-200 px-4 py-1.5 text-[11px] font-bold text-amber-800 flex items-center justify-center gap-2 shrink-0">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
            <span>
              Chế độ Giờ Cao Điểm Khảo Thí đang kích hoạt — Hệ thống ưu tiên luồng AI Sinh đề &amp; Xuất bản Đề thi.
            </span>
          </div>
        )}

        {/* Screen Content Viewport */}
        <div className="flex-1 flex flex-col overflow-hidden relative">
          <ErrorBoundary key={`${currentScreen}-${studentTab}-${adminTab}`}>
            {currentUser?.role === 'student' ? (
              <StudentPortalScreen
                currentUser={currentUser}
                activeTab={currentScreen === 'support' ? 'support' : studentTab}
                onTabChange={(tab) => {
                  setStudentTab(tab);
                  setCurrentScreen(tab === 'support' ? 'support' : 'dashboard');
                }}
                onLogout={handleLogout}
                onShowToast={handleShowToast}
              />
            ) : (
            <>
            {currentScreen === 'admin_portal' && (
              <AdminPortalScreen
                currentUser={currentUser}
                onNavigate={setCurrentScreen}
                onShowToast={handleShowToast}
                activeTab={adminTab}
                onTabChange={setAdminTab}
                onCurrentUserChange={setCurrentUser}
              />
            )}

            {currentScreen === 'dashboard' && (
              <DashboardScreen
                onNavigate={setCurrentScreen}
                pendingReviewCount={pendingCount}
                approvedCount={approvedCount}
                currentUser={currentUser}
                questions={questions}
              />
            )}

            {currentScreen === 'forum' && (
              systemConfig.feature_flags.forum_enabled === false && currentUser?.role !== 'admin' ? (
                <div className="flex-1 flex items-center justify-center p-6 sm:p-8 bg-[#f7f9fb]">
                  <div className="max-w-lg w-full bg-white border border-slate-200/80 rounded-3xl shadow-xs">
                    <ModuleMaintenanceNotice
                      moduleName="Diễn đàn học thuật"
                      actionSlot={
                        <button
                          type="button"
                          data-testid="maintenance-forum-back-btn"
                          onClick={() => setCurrentScreen('dashboard')}
                          className="px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
                        >
                          Quay về Tổng quan
                        </button>
                      }
                    />
                  </div>
                </div>
              ) : (
                <ForumScreen
                  currentUser={currentUser}
                  onNavigate={setCurrentScreen}
                  onShowToast={handleShowToast}
                />
              )
            )}

            {currentScreen === 'upload' && (
              <TextbookUploadScreen
                onNavigate={setCurrentScreen}
                onShowToast={handleShowToast}
                subscriptionInfo={subscriptionInfo}
                currentUser={currentUser}
                initialTab="my"
                onOpenPricingModal={() => setIsPricingModalOpen(true)}
              />
            )}

            {currentScreen === 'qgroup' && (
              systemConfig.feature_flags.qgroup_enabled === false && currentUser?.role !== 'admin' ? (
                <div className="flex-1 flex items-center justify-center p-6 sm:p-8 bg-[#f7f9fb]">
                  <div className="max-w-lg w-full bg-white border border-slate-200/80 rounded-3xl shadow-xs">
                    <ModuleMaintenanceNotice
                      moduleName="Nhóm Q-Group"
                      actionSlot={
                        <button
                          type="button"
                          data-testid="maintenance-qgroup-back-btn"
                          onClick={() => setCurrentScreen('dashboard')}
                          className="px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
                        >
                          Quay về Tổng quan
                        </button>
                      }
                    />
                  </div>
                </div>
              ) : (
                <QGroupScreen
                  onNavigate={setCurrentScreen}
                  onShowToast={handleShowToast}
                  subscriptionInfo={subscriptionInfo}
                  currentUser={currentUser}
                  onOpenMobileMenu={() => setIsMobileMenuOpen(true)}
                  activeHuddleRoomId={activeHuddleCall?.session.roomId || null}
                  onStartHuddle={handleStartGlobalHuddle}
                />
              )
            )}

            {currentScreen === 'generate' && (
              <AIGenerationScreen
                onNavigate={setCurrentScreen}
                onGenerateSuccess={handleGenerateSuccess}
                onShowToast={handleShowToast}
                currentUser={currentUser}
                subscriptionInfo={subscriptionInfo}
              />
            )}

            {currentScreen === 'review' && (
              <ReviewWorkspaceScreen
                questions={questions}
                onUpdateQuestion={handleUpdateQuestion}
                onBatchApprove={handleBatchApprove}
                onNavigate={setCurrentScreen}
                onShowToast={handleShowToast}
                currentUser={currentUser}
                onSelectQuestion={setActiveReviewQuestion}
                onLoadQuestions={(loadedQs) => {
                  setQuestions(loadedQs);
                  try {
                    const uid = currentUser?.id;
                    const userKey = getUserQuestionStorageKey(uid);
                    const pendingKey = getUserPendingQuestionStorageKey(uid);
                    localStorage.setItem(userKey, JSON.stringify(loadedQs));
                    localStorage.setItem(pendingKey, JSON.stringify(loadedQs));
                  } catch {}
                }}
              />
            )}

            {currentScreen === 'bank' && (
              <QuestionBankScreen
                questions={questions}
                onShowToast={handleShowToast}
                currentUser={currentUser}
                onNavigate={setCurrentScreen}
                syncEpoch={workspaceSyncEpoch}
                onLoadQuestions={(loadedQs) => {
                  writeLocalUpdatedAt(currentUser?.id, Date.now());
                  setQuestions(loadedQs);
                  try {
                    const uid = currentUser?.id;
                    const userKey = getUserQuestionStorageKey(uid);
                    const pendingKey = getUserPendingQuestionStorageKey(uid);
                    localStorage.setItem(userKey, JSON.stringify(loadedQs));
                    localStorage.setItem(pendingKey, JSON.stringify(loadedQs));
                  } catch {}
                }}
              />
            )}

            {currentScreen === 'support' && (
              <SupportCenterScreen
                currentUser={currentUser}
                onNavigateHome={() => setCurrentScreen('dashboard')}
              />
            )}
            </>
            )}
          </ErrorBoundary>
        </div>

        {/* Pricing Plans & Payment QR Modals */}
        <TokenQuotaExceededModal
          info={tokenQuotaExceededInfo}
          onClose={() => setTokenQuotaExceededInfo(null)}
          onUpgrade={() => setIsPricingModalOpen(true)}
        />

        <PricingPlansModal
          isOpen={isPricingModalOpen}
          onClose={() => setIsPricingModalOpen(false)}
          currentUser={currentUser}
          subscriptionInfo={subscriptionInfo}
          isMaintenanceMode={systemConfig.feature_flags.payments_enabled === false && currentUser?.role !== 'admin'}
          onSelectOrder={(order) => setActivePaymentOrder(order)}
          onShowToast={handleShowToast}
        />

        <PaymentQRModal
          order={activePaymentOrder}
          onClose={() => setActivePaymentOrder(null)}
          onOrderUpdated={(nextOrder) => setActivePaymentOrder(nextOrder)}
          onSuccess={() => {
            if (currentUser?.id) {
              void fetchSubscription(currentUser.id);
            }
          }}
          onShowToast={handleShowToast}
        />

        {/* Lì Xì Khai Xuân Như Ý Popup (Xuân Đinh Mùi 2027) */}
        {activeThemeId === 'spring' && (
          <ThemeLuckyMoneyModal
            isOpen={isLuckyMoneyOpen}
            onClose={() => {
              setIsLuckyMoneyOpen(false);
              try {
                localStorage.setItem(luckyMoneyStorageKey, 'true');
                localStorage.setItem('quizgen_lucky_money_seen_2027', 'true');
              } catch {}
            }}
            onClaim={() => {
              handleShowToast('success', 'Khai Xuân Đinh Mùi 2027', '🌸 Quý Thầy/Cô đã nhận Lộc Đầu Xuân! Kính chúc Vạn Sự Như Ý, Giảng Đường Hân Hoan!');
            }}
          />
        )}

        {/* Global Public User Profile Modal: Mở ở bất kỳ đâu xuất hiện tên tài khoản */}
        <PublicProfileModal
          isOpen={Boolean(inspectedProfileUser?.email || inspectedProfileUser?.name)}
          userEmail={inspectedProfileUser?.email || null}
          userName={inspectedProfileUser?.name}
          isFriend={inspectedIsFriend}
          hasSentRequest={inspectedHasSentRequest}
          onClose={() => setInspectedProfileUser(null)}
          currentUser={currentUser}
          onStartDirectChat={(targetEmail) => {
            setInspectedProfileUser(null);
            if (currentUser?.role === 'student') {
              setStudentTab('groups');
              setCurrentScreen('dashboard');
              setTimeout(() => {
                window.dispatchEvent(new CustomEvent('quizgen:student-open-dm', { detail: { email: targetEmail } }));
              }, 60);
              return;
            }
            try {
              sessionStorage.setItem('quizgen_direct_open_chat', 'true');
              sessionStorage.setItem('quizgen_target_chat_email', targetEmail);
            } catch {}
            setCurrentScreen('qgroup');
          }}
          onSendFriendRequest={async (targetEmail, targetName, targetRole) => {
            try {
              const email = targetEmail.trim().toLowerCase();
              let resolvedTargetRole = String(targetRole || '').trim().toLowerCase();
              if (currentUser?.role !== 'student' && !resolvedTargetRole) {
                try {
                  const luRes = await apiClient.fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(email)}&for_profile=1`);
                  if (luRes.ok) {
                    const luData = await luRes.json().catch(() => null);
                    resolvedTargetRole = String(luData?.user?.role || '').trim().toLowerCase();
                  }
                } catch {}
              }
              if (currentUser?.role === 'student' || resolvedTargetRole === 'student') {
                const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request`, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({
                    target_email: email,
                    target_name: targetName || email.split('@')[0],
                    target_title: resolvedTargetRole === 'student' ? 'Sinh viên' : 'Giảng viên',
                    sender_name: currentUser?.fullName || '',
                    sender_title: currentUser?.role === 'student' ? 'Sinh viên' : (currentUser?.academicTitle || 'Giảng viên'),
                    sender_avatar_url: currentUser?.avatarUrl || '',
                  }),
                });
                const data = await res.json().catch(() => ({}));
                if (res.ok) {
                  if (data.status === 'accepted') setInspectedIsFriend(true);
                  else setInspectedHasSentRequest(true);
                  window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: 'add_friend' } }));
                  handleShowToast('success', 'Đã gửi lời mời kết bạn', `Đã gửi lời mời tới ${targetName || targetEmail}`);
                } else {
                  handleShowToast('warning', 'Không gửi được lời mời', data?.detail || 'Vui lòng thử lại.');
                }
                return;
              }
              const myEmail = currentUser?.email || 'lecturer@uth.edu.vn';
              const myName = currentUser?.fullName || 'Giảng viên UTH';
              const newReq = {
                id: `req-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                senderEmail: myEmail,
                senderName: myName,
                senderTitle: currentUser?.academicTitle || 'ThS.',
                targetEmail: email,
                recipientEmail: email,
                requestedAt: new Date().toISOString(),
                status: 'pending',
              };
              const cmdRes = await runCommand('qgroup.membership', {
                action: 'add_friend',
                targetEmail: email,
                targetName,
                skipVisual: true,
                skipNavigate: true,
                silentSync: true,
              });
              if (!cmdRes.ok) {
                handleShowToast('error', 'Lỗi', cmdRes.error || 'Không thể gửi lời mời kết bạn lúc này.');
                return;
              }
              const raw = localStorage.getItem('quizgen_friend_requests');
              const list = raw ? JSON.parse(raw) : [];
              list.push(newReq);
              localStorage.setItem('quizgen_friend_requests', JSON.stringify(list));
              setInspectedHasSentRequest(true);
              handleShowToast('success', 'Đã gửi lời mời kết bạn', `Đã gửi lời mời kết nối tới ${targetName || targetEmail}`);
            } catch {
              handleShowToast('error', 'Lỗi', 'Không thể gửi lời mời kết bạn lúc này.');
            }
          }}
          onUnfriend={(targetEmail, targetName) => {
            const displayName = targetName || targetEmail;
            setPendingUnfriendTarget({ email: targetEmail.trim().toLowerCase(), name: displayName });
          }}
          onCancelFriendRequest={async (targetEmail) => {
            try {
              const email = targetEmail.trim().toLowerCase();
              const myEmail = (currentUser?.email || '').toLowerCase().trim();
              const idsToCancel = new Set<string>();
              const raw = localStorage.getItem('quizgen_friend_requests');
              if (raw) {
                const list = JSON.parse(raw);
                const toCancel = list.filter((r: any) => r.senderEmail?.toLowerCase() === myEmail && (r.targetEmail?.toLowerCase() === email || r.recipientEmail?.toLowerCase() === email));
                for (const req of toCancel) {
                  if (req.id) idsToCancel.add(String(req.id));
                }
                const filtered = list.filter((r: any) => !(r.senderEmail?.toLowerCase() === myEmail && (r.targetEmail?.toLowerCase() === email || r.recipientEmail?.toLowerCase() === email)));
                localStorage.setItem('quizgen_friend_requests', JSON.stringify(filtered));
              }
              if (myEmail && currentUser?.role !== 'student') {
                try {
                  const res = await apiClient.fetch(`${API_BASE}/documents/friend-requests?email=${encodeURIComponent(myEmail)}&type=sent`);
                  if (res.ok) {
                    const serverReqs = await res.json();
                    if (Array.isArray(serverReqs)) {
                      for (const req of serverReqs) {
                        const rTarget = String(req?.targetEmail || req?.recipientEmail || '').toLowerCase().trim();
                        if (rTarget === email && req?.id) {
                          idsToCancel.add(String(req.id));
                        }
                      }
                    }
                  }
                } catch {}
              }
              for (const reqId of idsToCancel) {
                await runCommand('qgroup.membership', {
                  action: 'cancel_friend_request',
                  requestId: reqId,
                  skipVisual: true,
                  skipNavigate: true,
                  silentSync: true,
                });
              }
              setInspectedHasSentRequest(false);
              handleShowToast('info', 'Đã thu hồi lời mời', `Đã hủy lời mời kết bạn tới ${targetEmail}`);
            } catch {}
          }}
        />
      </main>

      <GroupInviteLinkModal
        target={inviteLinkTarget}
        currentUser={currentUser}
        onClose={() => {
          setInviteLinkTarget(null);
          try {
            const url = new URL(window.location.href);
            url.searchParams.delete('joinStudyGroup');
            url.searchParams.delete('joinGroup');
            window.history.replaceState({}, '', `${url.pathname}${url.search}`);
          } catch {}
        }}
        onJoined={(_kind, groupId) => {
          if (groupId) {
            try {
              sessionStorage.setItem('qgroup_selected_group_id', groupId);
              sessionStorage.setItem('quizgen_direct_open_chat', 'true');
            } catch {}
          }
          if (currentUser?.role === 'student') {
            setStudentTab('groups');
          } else {
            setCurrentScreen('qgroup');
          }
        }}
        onShowToast={handleShowToast}
      />

      {pendingUnfriendTarget && (
        <div
          data-testid="public-profile-unfriend-confirm-modal"
          className="fixed inset-0 z-[265] flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-sm w-full p-5 space-y-4">
            <h3 className="text-sm font-extrabold text-slate-900">Xác nhận hủy kết nối</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Thầy/Cô có chắc chắn muốn hủy kết bạn với <strong>{pendingUnfriendTarget.name}</strong>?
            </p>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                data-testid="public-profile-unfriend-confirm-cancel-btn"
                disabled={isConfirmingUnfriend}
                onClick={() => setPendingUnfriendTarget(null)}
                className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                Giữ kết nối
              </button>
              <button
                type="button"
                data-testid="public-profile-unfriend-confirm-ok-btn"
                disabled={isConfirmingUnfriend}
                onClick={async () => {
                  const target = pendingUnfriendTarget;
                  if (!target) return;
                  setIsConfirmingUnfriend(true);
                  try {
                    const myEmail = (currentUser?.email || '').toLowerCase().trim();
                    const cleanTarget = target.email.trim().toLowerCase();
                    if (currentUser?.role === 'student') {
                      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/${encodeURIComponent(cleanTarget)}`, {
                        method: 'DELETE',
                      });
                      if (!res.ok) {
                        handleShowToast('error', 'Lỗi', 'Không thể hủy kết bạn lúc này.');
                        return;
                      }
                      setInspectedIsFriend(false);
                      setPendingUnfriendTarget(null);
                      window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: 'unfriend' } }));
                      handleShowToast('success', 'Đã hủy kết bạn', `Đã hủy kết nối với ${target.name}.`);
                      return;
                    }
                    const cmdRes = await runCommand('qgroup.membership', {
                      action: 'unfriend',
                      targetEmail: cleanTarget,
                      targetName: target.name,
                      skipVisual: true,
                      skipNavigate: true,
                      silentSync: true,
                    });
                    if (!cmdRes.ok) {
                      handleShowToast('error', 'Lỗi', cmdRes.error || 'Không thể hủy kết bạn lúc này.');
                      return;
                    }
                    const raw = localStorage.getItem(`quizgen_qgroups_${myEmail}`) || localStorage.getItem('quizgen_qgroups');
                    if (raw) {
                      const list = JSON.parse(raw);
                      const next = list.map((g: any) => {
                        if (!g.isDirect && g.type !== 'direct') return g;
                        const members = (g.members || []).map((m: any) => String(m).toLowerCase().trim());
                        const owner = (g.ownerEmail || '').toLowerCase().trim();
                        const partner = (g.directPartnerEmail || '').toLowerCase().trim();
                        const isThisPair =
                          (owner === cleanTarget || partner === cleanTarget || members.includes(cleanTarget)) &&
                          (owner === myEmail || partner === myEmail || members.includes(myEmail));
                        return isThisPair ? { ...g, isUnfriended: true } : g;
                      });
                      localStorage.setItem(`quizgen_qgroups_${myEmail}`, JSON.stringify(next));
                      localStorage.setItem('quizgen_qgroups', JSON.stringify(next));
                    }
                    setInspectedIsFriend(false);
                    setPendingUnfriendTarget(null);
                    handleShowToast('success', 'Đã hủy kết bạn', `Đã hủy kết nối đồng nghiệp với ${target.name}.`);
                  } catch {
                    handleShowToast('error', 'Lỗi', 'Không thể hủy kết bạn lúc này.');
                  } finally {
                    setIsConfirmingUnfriend(false);
                  }
                }}
                className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
              >
                {isConfirmingUnfriend ? 'Đang xử lý...' : 'Xác nhận hủy kết bạn'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Quanta Bàn tay ảo: UI Action Dispatcher Bridge */}
      <ErrorBoundary key={currentScreen}>
        <QuantaUIBridge
          currentScreen={currentScreen}
          setCurrentScreen={setCurrentScreen}
          questions={questions}
          setQuestions={setQuestions}
          onShowToast={handleShowToast}
          featureFlags={systemConfig.feature_flags}
        />
      </ErrorBoundary>

      {/* QuizGen Copilot: Trợ lý Khảo thí Học thuật AI (Chỉ chạy bên Giảng viên, cô lập 100% khỏi Admin & HS/SV) */}
      {isAuthenticated && currentScreen !== 'admin_portal' && currentUser?.role !== 'student' && (
        <AIChatCopilot
          currentScreen={currentScreen}
          currentUser={currentUser}
          activeQuestion={currentScreen === 'review' ? (activeReviewQuestion || (questions.length > 0 ? questions[0] : null)) : null}
          questions={questions}
          isMaintenanceMode={systemConfig.feature_flags.ai_copilot_enabled === false && currentUser?.role !== 'admin'}
          onNavigate={(screen) => setCurrentScreen(screen)}
          onGenerateSuccess={handleGenerateSuccess}
          onUpdateQuestion={handleUpdateQuestion}
          onShowToast={handleShowToast}
        />
      )}
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
};

export default App;
