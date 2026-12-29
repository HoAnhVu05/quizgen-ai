import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { AuthGateView } from './components/common/AuthGateView';
import { AppScreenRouter, LazyHuddleCallModal } from './components/shell/AppScreenRouter';
import { LockedAccountModal } from './components/shell/LockedAccountModal';
import { ToastContainer } from './components/ToastContainer';
import { OrderData, ScreenId, ToastMessage } from './types';
import type { InviteLinkTarget } from './components/qgroup/GroupInviteLinkModal';
import apiClient, { API_BASE } from './services/apiClient';
import { normalizeAllowlistedAscii } from './utils/safeStorageValue';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import { ThemeParticleOverlay } from './components/ThemeParticleOverlay';
import { ThemeLuckyMoneyModal } from './components/ThemeFestiveComponents';
import { ErrorBoundary } from './components/ErrorBoundary';
import { TokenQuotaExceededModal, TokenQuotaExceededInfo } from './components/common/TokenQuotaExceededModal';
import { IncomingHuddleModal } from './components/qgroup/IncomingHuddleModal';
import { ringtoneManager } from './utils/huddleRingtone';
import { primeHuddleAudioOutput } from './components/qgroup/huddleAudioEngine';
import { getCanonicalHuddleRoomId } from './utils/huddleRoomId';
import { getUserAvatarUrl, syncGlobalAvatarsFromBackend } from './utils/avatarHelper';
import { usePresenceHeartbeat } from './hooks/usePresenceHeartbeat';
import { useAuthSession } from './hooks/useAuthSession';
import { consumeStartupUrlParams } from './hooks/authSessionHelpers';
import { useWorkspaceQuestionsSync } from './hooks/useWorkspaceQuestionsSync';
import { useGlobalHuddleController } from './hooks/useGlobalHuddleController';
import { usePublicProfileActions } from './hooks/usePublicProfileActions';
import { fetchPublicSystemConfig, getCachedSystemConfig, SYSTEM_CONFIG_EVENT, SystemOperationalConfig } from './utils/systemConfig';
import { LegalDocumentPage } from './components/legal/LegalDocumentPage';
import { resolveLegalPageFromPath, usePublicLegalRoute } from './components/legal/legalRoute';
export { resolveLegalPageFromPath };

const UserProfileModal = React.lazy(() => import('./components/UserProfileModal').then((m) => ({ default: m.UserProfileModal })));
const PublicProfileModal = React.lazy(() => import('./components/PublicProfileModal').then((m) => ({ default: m.PublicProfileModal })));
const PricingPlansModal = React.lazy(() => import('./components/PricingPlansModal').then((m) => ({ default: m.PricingPlansModal })));
const PaymentQRModal = React.lazy(() => import('./components/PaymentQRModal').then((m) => ({ default: m.PaymentQRModal })));
const AIChatCopilot = React.lazy(() => import('./components/AIChatCopilot').then((m) => ({ default: m.AIChatCopilot })));
const QuantaUIBridge = React.lazy(() => import('./components/copilot/QuantaUIBridge').then((m) => ({ default: m.QuantaUIBridge })));
const GroupInviteLinkModal = React.lazy(() => import('./components/qgroup/GroupInviteLinkModal').then((m) => ({ default: m.GroupInviteLinkModal })));

const VALID_SCREENS: ScreenId[] = ['dashboard', 'upload', 'generate', 'review', 'bank', 'qgroup', 'forum', 'support', 'admin_portal'];

const AppContent: React.FC = () => {
  const legal = usePublicLegalRoute();
  const { currentTheme, activeThemeId, showParticles, toggleParticles, themeLastUpdated } = useTheme();
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [isPricingModalOpen, setIsPricingModalOpen] = useState(false);
  const [tokenQuotaExceededInfo, setTokenQuotaExceededInfo] = useState<TokenQuotaExceededInfo | null>(null);
  const [activePaymentOrder, setActivePaymentOrder] = useState<OrderData | null>(null);
  const [systemConfig, setSystemConfig] = useState<SystemOperationalConfig>(() => getCachedSystemConfig());
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const [inviteLinkTarget, setInviteLinkTarget] = useState<InviteLinkTarget | null>(null);
  const [studentTab, setStudentTab] = useState<'overview' | 'groups' | 'history' | 'support'>('overview');
  const [adminTab, setAdminTab] = useState<string>(() => {
    try { return sessionStorage.getItem('quizgen_admin_tab') || 'overview'; } catch { return 'overview'; }
  });
  const [currentScreen, setCurrentScreen] = useState<ScreenId>(() => {
    try {
      const saved = sessionStorage.getItem('quizgen_active_screen') || localStorage.getItem('quizgen_active_screen');
      const norm = saved === 'study_groups' ? 'qgroup' : saved;
      if (norm && VALID_SCREENS.includes(norm as ScreenId)) return norm as ScreenId;
    } catch {}
    return 'dashboard';
  });

  const handleShowToast = useCallback((type: 'success' | 'info' | 'warning' | 'error', title: string, message: string, onClick?: () => void) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [{ id, type, title, message, onClick }, ...prev.slice(0, 3)]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5500);
  }, []);
  const handleDismissToast = useCallback((id: string) => setToasts((prev) => prev.filter((t) => t.id !== id)), []);

  const clearQuestionsRef = useRef<() => void>(() => {});
  const auth = useAuthSession({
    currentScreen, setCurrentScreen, setStudentTab,
    onClearQuestions: () => clearQuestionsRef.current(),
    onShowToast: handleShowToast,
    onOpenPricing: () => setIsPricingModalOpen(true),
    onTokenQuotaExceeded: (info) => setTokenQuotaExceededInfo(info),
  });
  usePresenceHeartbeat(Boolean(auth.currentUser?.email));

  const ws = useWorkspaceQuestionsSync({
    initialUserId: auth.initialSession.user?.id,
    currentUser: auth.currentUser,
    isAuthenticated: auth.isAuthenticated,
    setCurrentScreen,
    onShowToast: handleShowToast,
  });
  clearQuestionsRef.current = () => ws.setQuestions([]);
  const huddle = useGlobalHuddleController({
    isAuthenticated: auth.isAuthenticated, currentUser: auth.currentUser, currentScreen,
    setCurrentScreen, setStudentTab, setIsMobileMenuOpen, onShowToast: handleShowToast,
  });
  const profile = usePublicProfileActions({
    currentUser: auth.currentUser, setCurrentUser: auth.setCurrentUser,
    setCurrentScreen, setStudentTab, setIsPricingModalOpen,
    setActivePaymentOrder, setIsProfileModalOpen,
    fetchSubscription: auth.fetchSubscription, onShowToast: handleShowToast,
  });
  // System config & deep-link effects
  useEffect(() => {
    let active = true;
    const sync = () => { void fetchPublicSystemConfig().then((cfg) => { if (active) setSystemConfig(cfg); }); };
    sync();
    const onCfg = (e: Event) => { const d = (e as CustomEvent<SystemOperationalConfig>).detail; if (d) setSystemConfig(d); };
    const onWake = () => { if (document.visibilityState !== 'hidden') sync(); };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfg);
    window.addEventListener('focus', onWake);
    document.addEventListener('visibilitychange', onWake);
    const t = window.setInterval(() => { if (document.visibilityState === 'visible') sync(); }, 60000);
    return () => { active = false; window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfg); window.removeEventListener('focus', onWake); document.removeEventListener('visibilitychange', onWake); window.clearInterval(t); };
  }, []);

  useEffect(() => {
    if (!auth.isAuthenticated) return;
    void syncGlobalAvatarsFromBackend();
    const id = setInterval(() => { if (document.visibilityState === 'visible') void syncGlobalAvatarsFromBackend(); }, 60000);
    return () => clearInterval(id);
  }, [auth.isAuthenticated]);

  useEffect(() => {
    const target = consumeStartupUrlParams(normalizeAllowlistedAscii);
    if (target) setInviteLinkTarget(target);
  }, []);

  useEffect(() => {
    if (!auth.isAuthenticated) return;
    try {
      if (sessionStorage.getItem('quizgen_pending_open_doc_id')) setCurrentScreen('upload');
      if (auth.currentUser?.role === 'student') {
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
  }, [auth.isAuthenticated, auth.currentUser?.role]);

  useEffect(() => {
    if ((currentScreen as string) === 'study_groups') { setCurrentScreen('qgroup'); return; }
    try { sessionStorage.setItem('quizgen_active_screen', currentScreen); localStorage.setItem('quizgen_active_screen', currentScreen); } catch {}
    if (auth.currentUser?.id) void auth.fetchSubscription(auth.currentUser.id);
  }, [currentScreen, auth.currentUser?.id, auth.fetchSubscription]);
  useEffect(() => { try { sessionStorage.setItem('quizgen_admin_tab', adminTab); } catch {} }, [adminTab]);

  const [isLuckyMoneyOpen, setIsLuckyMoneyOpen] = useState(false);
  const [springGiftConfig, setSpringGiftConfig] = useState<{ campaignId?: string; title?: string; message?: string; bonusTokens?: number; voucherCode?: string; isClaiming?: boolean } | null>(null);
  useEffect(() => {
    if (!auth.isAuthenticated || activeThemeId !== 'spring') { setIsLuckyMoneyOpen(false); return; }
    let cancelled = false;
    apiClient.get<{ enabled?: boolean; activeTheme?: string; alreadyClaimed?: boolean; campaignId?: string; title?: string; message?: string; bonusTokens?: number; voucherCode?: string }>('/theme/spring-gift/status')
      .then((res) => {
        if (cancelled || !res) return;
        setSpringGiftConfig({ campaignId: res.campaignId, title: res.title, message: res.message, bonusTokens: res.bonusTokens, voucherCode: res.voucherCode });
        setIsLuckyMoneyOpen(Boolean(res.enabled && res.activeTheme === 'spring' && !res.alreadyClaimed));
      })
      .catch(() => { if (!cancelled) setIsLuckyMoneyOpen(false); });
    return () => { cancelled = true; };
  }, [auth.isAuthenticated, auth.currentUser?.id, activeThemeId, themeLastUpdated]);
  const handleClaimSpringGift = async () => {
    setSpringGiftConfig((prev) => ({ ...(prev || {}), isClaiming: true }));
    try {
      const res = await apiClient.post<{ claimed?: boolean; alreadyClaimed?: boolean; bonusTokens?: number; voucherCode?: string; message?: string }>('/theme/spring-gift/claim', {});
      setIsLuckyMoneyOpen(false);
      if (res?.claimed) {
        handleShowToast('success', 'Nhận Lộc Đầu Xuân thành công', res.message || `Đã cộng +${Number(res.bonusTokens || 0).toLocaleString('vi-VN')} Token AI!`);
        if (auth.currentUser?.id) void auth.fetchSubscription(auth.currentUser.id);
      } else {
        handleShowToast('info', 'Lì Xì Khai Xuân', res?.message || 'Bạn đã nhận Lộc Đầu Xuân của đợt này rồi.');
      }
    } catch (err: any) {
      handleShowToast('error', 'Không thể nhận Lộc', err?.message || 'Vui lòng thử lại sau ít phút.');
    } finally { setSpringGiftConfig((prev) => (prev ? { ...prev, isClaiming: false } : null)); }
  };

  const pendingCount = ws.questions.filter((q) => q.status === 'pending' || q.status === 'submitted_to_hod').length;
  const approvedCount = ws.questions.filter((q) => q.status === 'approved' || q.status === 'locked_for_exam').length;
  const navigateTo = (screen: ScreenId) => {
    if (screen === 'qgroup') sessionStorage.removeItem('quizgen_direct_open_chat');
    setCurrentScreen(screen);
    setIsMobileMenuOpen(false);
  };
  if (legal.legalPage) return <LegalDocumentPage activePage={legal.legalPage} onSelectPage={legal.selectLegalPage} onBack={legal.closeLegalPage} />;
  if (!auth.isAuthenticated) {
    return (
      <AuthGateView
        authScreen={auth.authScreen}
        onLogin={auth.handleLogin}
        onRegister={auth.handleRegister}
        onNavigateAuth={auth.setAuthScreen}
        toasts={toasts}
        onDismissToast={handleDismissToast}
        lockedAlert={auth.lockedAlert}
        onDismissLockedAlert={() => auth.setLockedAlert(null)}
        activeThemeId={activeThemeId}
        particleType={currentTheme.particleType}
        showParticles={showParticles}
        onToggleParticles={toggleParticles}
      />
    );
  }

  return (
    <div className="flex h-screen h-[100dvh] max-h-[100dvh] w-full max-w-full overflow-hidden fixed inset-0 bg-[#f7f9fb] text-slate-800 font-sans relative select-none">
      <ThemeParticleOverlay themeId={activeThemeId} particleType={currentTheme.particleType} showParticles={showParticles} onToggleParticles={toggleParticles} />
      <ToastContainer toasts={toasts} onDismiss={handleDismissToast} />
      <LockedAccountModal lockedAlert={auth.lockedAlert} onDismiss={() => auth.setLockedAlert(null)} />

      <IncomingHuddleModal
        incomingCall={huddle.incomingHuddleCall}
        isMuted={huddle.isIncomingHuddleMuted}
        onAccept={(call) => {
          ringtoneManager.stop(); ringtoneManager.primeFromUserGesture(); primeHuddleAudioOutput();
          huddle.setIncomingHuddleCall(null);
          try { sessionStorage.removeItem('quizgen_auto_open_huddle'); sessionStorage.removeItem('quizgen_pending_huddle_session'); sessionStorage.setItem('qgroup_selected_group_id', call.groupId); } catch {}
          setIsMobileMenuOpen(false);
          const roomId = (call.roomId || getCanonicalHuddleRoomId({ id: call.groupId, isDirect: call.isDirect, callerEmail: call.callerEmail, members: call.members })).toLowerCase();
          huddle.handleStartGlobalHuddle({
            roomId, callId: call.callId, groupId: call.groupId || roomId,
            groupName: call.groupName || call.callerName || 'Cuộc gọi Huddle', isDirect: Boolean(call.isDirect),
            directPartnerEmail: call.callerEmail || '', directPartnerName: call.callerName || call.groupName || '',
            directPartnerAvatarUrl: getUserAvatarUrl(call.callerEmail, call.callerName) || undefined,
            callerEmail: call.callerEmail, callerName: call.callerName, members: call.members, isJoiningExisting: true,
          });
        }}
        onDecline={(call) => {
          ringtoneManager.stop();
          huddle.dismissedCallsRef.current[call.callId || call.roomId] = Date.now() + 90000;
          huddle.setIncomingHuddleCall(null);
          apiClient.fetch(`${API_BASE}/huddle/dismiss`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ roomId: call.roomId, email: auth.currentUser?.email || '', action: 'decline', isDirect: call.isDirect, callerEmail: call.callerEmail, members: call.members || [] }),
          }).catch(() => {});
        }}
      />

      {auth.currentUser && huddle.activeHuddleCall && (
        <React.Suspense fallback={null}>
          <LazyHuddleCallModal
            key={huddle.activeHuddleCall.session.roomId} group={huddle.activeHuddleCall.group}
            session={huddle.activeHuddleCall.session} currentUser={auth.currentUser}
            isMinimized={huddle.isHuddleMinimized} onToggleMinimize={huddle.setIsHuddleMinimized}
            onClose={() => { huddle.setActiveHuddleCall(null); huddle.setIsHuddleMinimized(false); window.dispatchEvent(new CustomEvent('quizgen:huddle-ended')); }}
          />
        </React.Suspense>
      )}

      {isProfileModalOpen && (
        <React.Suspense fallback={null}>
          <UserProfileModal isOpen={isProfileModalOpen} initialTab={profile.profileInitialTab} onClose={() => { setIsProfileModalOpen(false); profile.setProfileInitialTab(undefined); }} currentUser={auth.currentUser} onUpdateProfile={auth.handleUpdateUserProfile} onShowToast={handleShowToast} />
        </React.Suspense>
      )}

      <Sidebar
        currentScreen={currentScreen} onNavigate={navigateTo} pendingReviewCount={pendingCount}
        unreadQGroupCount={huddle.unreadQGroupCount} currentUser={auth.currentUser}
        subscriptionInfo={auth.subscriptionInfo} onLogout={auth.handleLogout} adminTab={adminTab}
        onAdminTabChange={setAdminTab} studentTab={studentTab}
        onStudentTabChange={(tab) => { setStudentTab(tab); setCurrentScreen(tab === 'support' ? 'support' : 'dashboard'); }}
        onUpdateProfile={auth.handleUpdateUserProfile} onOpenPricingModal={() => setIsPricingModalOpen(true)}
        isMobileOpen={isMobileMenuOpen} onCloseMobile={() => setIsMobileMenuOpen(false)}
        onOpenProfileModal={() => { setIsMobileMenuOpen(false); setIsProfileModalOpen(true); }}
      />

      <main
        className="flex-1 flex flex-col h-full overflow-hidden bg-[#f7f9fb] min-w-0 transition-colors duration-300"
        style={activeThemeId !== 'default' ? { background: `linear-gradient(180deg, ${currentTheme.colors.primary}08 0%, #f7f9fb 200px, #f7f9fb 100%)` } : undefined}
      >
        <TopHeader
          currentScreen={currentScreen} currentUser={auth.currentUser} subscriptionInfo={auth.subscriptionInfo}
          unreadQGroupCount={huddle.unreadQGroupCount} onOpenPricingModal={() => setIsPricingModalOpen(true)}
          onLogout={auth.handleLogout} onNavigate={navigateTo} onAdminTabChange={setAdminTab}
          studentTab={studentTab} onRoleSwitch={auth.handleRoleSwitch} onShowToast={handleShowToast}
          onToggleMobileMenu={() => setIsMobileMenuOpen((p) => !p)} onOpenProfileModal={() => setIsProfileModalOpen(true)}
        />

        {systemConfig.peak_exam_mode && (
          <div className="bg-amber-50 border-b border-amber-200 px-4 py-1.5 text-xs font-bold text-amber-800 flex items-center justify-center gap-2 shrink-0">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
            <span>Chế độ Giờ Cao Điểm Khảo Thí (Peak Exam Mode) đang kích hoạt — Hệ thống ưu tiên tối đa tài nguyên cho AI Sinh đề &amp; Xuất bản Đề thi.</span>
          </div>
        )}

        <div className="flex-1 flex flex-col overflow-hidden relative">
          <ErrorBoundary key={currentScreen}>
            <AppScreenRouter
              currentScreen={currentScreen} currentUser={auth.currentUser} studentTab={studentTab}
              onStudentTabChange={(tab) => { setStudentTab(tab); setCurrentScreen(tab === 'support' ? 'support' : 'dashboard'); }}
              adminTab={adminTab} onAdminTabChange={setAdminTab} onNavigate={setCurrentScreen}
              onLogout={auth.handleLogout} onShowToast={handleShowToast} onCurrentUserChange={auth.setCurrentUser}
              systemConfig={systemConfig} subscriptionInfo={auth.subscriptionInfo} questions={ws.questions}
              pendingCount={pendingCount} approvedCount={approvedCount} workspaceSyncEpoch={ws.workspaceSyncEpoch}
              activeHuddleRoomId={huddle.activeHuddleCall?.session.roomId || null}
              onOpenPricingModal={() => setIsPricingModalOpen(true)} onOpenMobileMenu={() => setIsMobileMenuOpen(true)}
              onStartGlobalHuddle={huddle.handleStartGlobalHuddle} onGenerateSuccess={ws.handleGenerateSuccess}
              onUpdateQuestion={ws.handleUpdateQuestion} onBatchApprove={ws.handleBatchApprove}
              onSelectQuestion={ws.setActiveReviewQuestion}
              onLoadReviewQuestions={ws.loadReviewQuestions} onLoadBankQuestions={ws.loadBankQuestions}
            />
          </ErrorBoundary>
        </div>

        <TokenQuotaExceededModal info={tokenQuotaExceededInfo} onClose={() => setTokenQuotaExceededInfo(null)} onUpgrade={() => setIsPricingModalOpen(true)} />
        {isPricingModalOpen && (
          <React.Suspense fallback={null}>
            <PricingPlansModal isOpen={isPricingModalOpen} initialPlanCode={profile.pricingInitialSpec.planCode} initialVoucherCode={profile.pricingInitialSpec.voucherCode} onClose={() => { setIsPricingModalOpen(false); profile.setPricingInitialSpec({}); }} currentUser={auth.currentUser} subscriptionInfo={auth.subscriptionInfo} isMaintenanceMode={systemConfig.feature_flags.payments_enabled === false && auth.currentUser?.role !== 'admin'} onSelectOrder={setActivePaymentOrder} onShowToast={handleShowToast} />
          </React.Suspense>
        )}
        {activePaymentOrder && (
          <React.Suspense fallback={null}>
            <PaymentQRModal order={activePaymentOrder} onClose={() => setActivePaymentOrder(null)} onOrderUpdated={setActivePaymentOrder} onSuccess={() => { if (auth.currentUser?.id) void auth.fetchSubscription(auth.currentUser.id); }} onShowToast={handleShowToast} />
          </React.Suspense>
        )}
        {activeThemeId === 'spring' && (
          <ThemeLuckyMoneyModal
            isOpen={isLuckyMoneyOpen}
            giftConfig={springGiftConfig}
            onClose={() => setIsLuckyMoneyOpen(false)}
            onClaim={handleClaimSpringGift}
          />
        )}
        {Boolean(profile.inspectedProfileUser?.email || profile.inspectedProfileUser?.name) && (
          <React.Suspense fallback={null}>
            <PublicProfileModal
              isOpen={true} userEmail={profile.inspectedProfileUser?.email || null} userName={profile.inspectedProfileUser?.name}
              isFriend={profile.inspectedIsFriend} hasSentRequest={profile.inspectedHasSentRequest}
              onClose={() => profile.setInspectedProfileUser(null)} currentUser={auth.currentUser}
              onStartDirectChat={profile.handleStartDirectChat} onSendFriendRequest={profile.handleSendFriendRequest}
              onUnfriend={(email, name) => profile.setPendingUnfriendTarget({ email: email.trim().toLowerCase(), name: name || email })}
              onCancelFriendRequest={profile.handleCancelFriendRequest}
            />
          </React.Suspense>
        )}
      </main>

      {inviteLinkTarget && (
        <React.Suspense fallback={null}>
          <GroupInviteLinkModal
            target={inviteLinkTarget} currentUser={auth.currentUser}
            onClose={() => { setInviteLinkTarget(null); try { const u = new URL(window.location.href); u.searchParams.delete('joinStudyGroup'); u.searchParams.delete('joinGroup'); window.history.replaceState({}, '', `${u.pathname}${u.search}`); } catch {} }}
            onJoined={(_k, gid) => {
              if (gid) { try { sessionStorage.setItem('qgroup_selected_group_id', gid); sessionStorage.setItem('quizgen_direct_open_chat', 'true'); } catch {} }
              if (auth.currentUser?.role === 'student') setStudentTab('groups'); else setCurrentScreen('qgroup');
            }}
            onShowToast={handleShowToast}
          />
        </React.Suspense>
      )}

      {profile.pendingUnfriendTarget && (
        <div data-testid="public-profile-unfriend-confirm-modal" className="fixed inset-0 z-[265] flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-sm w-full p-5 space-y-4">
            <h3 className="text-sm font-extrabold text-slate-900">Xác nhận hủy kết nối</h3>
            <p className="text-xs text-slate-600 leading-relaxed">Thầy/Cô có chắc chắn muốn hủy kết bạn với <strong>{profile.pendingUnfriendTarget.name}</strong>?</p>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button type="button" data-testid="public-profile-unfriend-confirm-cancel-btn" disabled={profile.isConfirmingUnfriend} onClick={() => profile.setPendingUnfriendTarget(null)} className="h-9 px-3.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold cursor-pointer disabled:opacity-50">Giữ kết nối</button>
              <button type="button" data-testid="public-profile-unfriend-confirm-ok-btn" disabled={profile.isConfirmingUnfriend} onClick={() => { void profile.handleConfirmUnfriend(); }} className="h-9 px-3.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50">{profile.isConfirmingUnfriend ? 'Đang xử lý...' : 'Xác nhận hủy kết bạn'}</button>
            </div>
          </div>
        </div>
      )}

      <ErrorBoundary key={currentScreen}>
        <React.Suspense fallback={null}>
          <QuantaUIBridge currentScreen={currentScreen} setCurrentScreen={setCurrentScreen} questions={ws.questions} setQuestions={ws.setQuestions} onShowToast={handleShowToast} featureFlags={systemConfig.feature_flags} />
        </React.Suspense>
      </ErrorBoundary>

      {auth.isAuthenticated && currentScreen !== 'admin_portal' && auth.currentUser?.role !== 'student' && (
        <React.Suspense fallback={null}>
          <AIChatCopilot
            currentScreen={currentScreen} currentUser={auth.currentUser}
            activeQuestion={currentScreen === 'review' ? (ws.activeReviewQuestion || ws.questions[0] || null) : null}
            questions={ws.questions}
            isMaintenanceMode={systemConfig.feature_flags.ai_copilot_enabled === false && auth.currentUser?.role !== 'admin'}
            onNavigate={setCurrentScreen} onGenerateSuccess={ws.handleGenerateSuccess}
            onUpdateQuestion={ws.handleUpdateQuestion} onShowToast={handleShowToast}
          />
        </React.Suspense>
      )}
    </div>
  );
};
export const App: React.FC = () => (<ThemeProvider><AppContent /></ThemeProvider>);
export default App;
