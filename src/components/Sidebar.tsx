import React, { useEffect, useMemo, useState } from 'react';
import { PanelLeftClose, PanelLeftOpen, X } from 'lucide-react';
import { ScreenId, UserProfile, UserRole, UserSubscriptionInfo } from '../types';
import { apiClient, API_BASE } from '../services/apiClient';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import {
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from '../utils/systemConfig';
import { useTheme } from '../context/ThemeContext';
import { buildLecturerWorkflowSteps, FOCUSED_WORKFLOW_SCREENS } from './shell/SidebarNavConfig';
import { SidebarNavList } from './shell/SidebarNavList';
import { SidebarBillingModal } from './shell/SidebarBillingModal';
import { SidebarProfileFooter } from './shell/SidebarProfileFooter';

interface SidebarProps {
  currentScreen: ScreenId;
  onNavigate: (screen: ScreenId) => void;
  pendingReviewCount: number;
  currentUser?: UserProfile | null;
  onLogout: () => void;
  adminTab?: string;
  onAdminTabChange?: (tab: string) => void;
  onUpdateProfile?: (updates: Partial<UserProfile>) => void;
  onOpenPricingModal?: () => void;
  isMobileOpen?: boolean;
  onCloseMobile?: () => void;
  onOpenProfileModal?: () => void;
  unreadQGroupCount?: number;
  subscriptionInfo?: UserSubscriptionInfo | null;
  studentTab?: 'overview' | 'groups' | 'history' | 'support';
  onStudentTabChange?: (tab: 'overview' | 'groups' | 'history' | 'support') => void;
}

const COLLAPSE_STORAGE_KEY = 'quizgen_sidebar_collapsed';

export const Sidebar: React.FC<SidebarProps> = ({
  currentScreen, onNavigate, pendingReviewCount, currentUser, onLogout,
  adminTab, onAdminTabChange, onOpenPricingModal, isMobileOpen = false,
  onCloseMobile, onOpenProfileModal, unreadQGroupCount = 0, subscriptionInfo,
  studentTab = 'overview', onStudentTabChange,
}) => {
  const { currentTheme, activeThemeId, brandLogoUrl } = useTheme();
  const activeRole: UserRole = currentUser?.role || 'lecturer';
  const isSystemAdmin = activeRole === 'admin';
  const isStudent = activeRole === 'student';

  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try { return localStorage.getItem(COLLAPSE_STORAGE_KEY) === 'true'; } catch { return false; }
  });
  const [sysConfig, setSysConfig] = useState<SystemOperationalConfig>(() => getCachedSystemConfig());
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [userOrders, setUserOrders] = useState<any[]>([]);
  const [orderFilterTab, setOrderFilterTab] = useState<'all' | 'completed' | 'expired'>('all');
  const [userSub, setUserSub] = useState<any>(null);
  const [loadingBilling, setLoadingBilling] = useState(false);
  const [isWorkflowExpanded, setIsWorkflowExpanded] = useState<boolean>(true);

  const toggleCollapsed = () => {
    setIsCollapsed((prev) => {
      const next = !prev;
      try { localStorage.setItem(COLLAPSE_STORAGE_KEY, String(next)); } catch {}
      return next;
    });
  };

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => { if (active) setSysConfig(cfg); });
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail) setSysConfig(detail);
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    return () => { active = false; window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate); };
  }, []);

  const loadBillingData = async (uid: string, email?: string | null) => {
    setLoadingBilling(true);
    try {
      const safeUid = normalizeAllowlistedAscii(uid, 128);
      const safeEmail = normalizeAllowlistedAscii(email || '', 160);
      const subUrl = new URL(`${API_BASE}/payment/subscription/my`, window.location.origin);
      if (safeUid) subUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) subUrl.searchParams.set('email', safeEmail);
      const histUrl = new URL(`${API_BASE}/payment/orders/history`, window.location.origin);
      if (safeUid) histUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) histUrl.searchParams.set('email', safeEmail);

      const [subRes, ordRes] = await Promise.all([apiClient.fetch(subUrl.toString()), apiClient.fetch(histUrl.toString())]);
      if (subRes.ok) { const subData = await subRes.json(); setUserSub(subData.subscription || subData); }
      if (ordRes.ok) {
        const ordData = await ordRes.json();
        setUserOrders((ordData.orders || []).filter((ord: any) => {
          const matchEmail = email && ord.user_email && ord.user_email.toLowerCase() === email.toLowerCase();
          return (uid && ord.user_id === uid) || matchEmail;
        }));
      }
    } catch {
      // keep previous modal state
    } finally {
      setLoadingBilling(false);
    }
  };

  useEffect(() => {
    const handleCloseModals = () => setShowProfileModal(false);
    const handleOpenBilling = (e: Event) => {
      const detail = (e as CustomEvent<{ tab?: string; orderFilterTab?: string; subscription?: any; orders?: any[] }>)?.detail;
      const rawFilter = String(detail?.orderFilterTab || detail?.tab || '').trim().toLowerCase();
      if (rawFilter === 'completed' || rawFilter === 'expired' || rawFilter === 'all') setOrderFilterTab(rawFilter);
      if (detail?.subscription) setUserSub(detail.subscription);
      if (Array.isArray(detail?.orders)) setUserOrders(detail.orders);
      setShowProfileModal(true);
      if (currentUser?.id) void loadBillingData(currentUser.id, currentUser.email);
    };
    window.addEventListener('quanta:close-global-modals', handleCloseModals);
    window.addEventListener('quanta:open-billing', handleOpenBilling);
    return () => {
      window.removeEventListener('quanta:close-global-modals', handleCloseModals);
      window.removeEventListener('quanta:open-billing', handleOpenBilling);
    };
  }, [currentUser?.id, currentUser?.email]);

  useEffect(() => {
    if (isSystemAdmin && currentScreen !== 'admin_portal') onNavigate('admin_portal');
    else if (!isSystemAdmin && currentScreen === 'admin_portal') onNavigate('dashboard');
    else if (isStudent && currentScreen !== 'dashboard' && currentScreen !== 'support') onNavigate('dashboard');
  }, [isSystemAdmin, isStudent, currentScreen, onNavigate]);

  const lecturerWorkflowSteps = useMemo(() => buildLecturerWorkflowSteps(pendingReviewCount), [pendingReviewCount]);
  const showDiorama = !isSystemAdmin && !FOCUSED_WORKFLOW_SCREENS.has(currentScreen);
  const displayName = currentUser ? `${currentUser.academicTitle ? currentUser.academicTitle + ' ' : ''}${currentUser.fullName}` : 'Người dùng';

  const openBillingModal = () => {
    setShowProfileModal(true);
    if (currentUser?.id) void loadBillingData(currentUser.id, currentUser.email);
  };

  return (
    <>
      {isMobileOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-drawer md:hidden transition-opacity duration-200"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-modal md:relative md:z-sticky ${
          isCollapsed ? 'md:w-[68px]' : 'md:w-64'
        } w-64 bg-white text-slate-700 flex flex-col border-r border-slate-200 shrink-0 select-none transition-all duration-200 ease-in-out overflow-hidden ${
          isMobileOpen ? 'translate-x-0 shadow-2xl pointer-events-auto' : '-translate-x-full md:translate-x-0 pointer-events-none md:pointer-events-auto'
        }`}
      >
        <div
          className="h-1 w-full relative z-10"
          style={{
            background: activeThemeId === 'default' ? '#008689' : `linear-gradient(90deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
          }}
        />

        <div className={`border-b border-slate-200 flex items-center bg-white relative z-20 ${isCollapsed ? 'px-2.5 py-3 flex-col gap-2' : 'px-4 py-3.5 justify-between gap-2'}`}>
          <button
            data-testid="sidebar-brand-home-btn"
            type="button"
            onClick={() => {
              if (isSystemAdmin) { onNavigate('admin_portal'); onAdminTabChange?.('overview'); }
              else if (isStudent) { onStudentTabChange?.('overview'); onNavigate('dashboard'); }
              else onNavigate('dashboard');
              onCloseMobile?.();
            }}
            title="Quay về trang chủ"
            className={`flex items-center min-w-0 text-left rounded-xl hover:opacity-85 transition-opacity cursor-pointer ${isCollapsed ? 'justify-center' : 'space-x-2.5 flex-1'}`}
          >
            <img src={brandLogoUrl || '/logo.png'} alt="QuizGen AI Logo" className="w-9 h-9 object-contain shrink-0" />
            {!isCollapsed && (
              <div className="min-w-0">
                <h1 className="font-extrabold text-sm tracking-tight leading-tight flex items-center gap-1.5 text-[#008689]">
                  <span>QuizGen AI</span>
                  {isSystemAdmin && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded font-bold bg-rose-50 text-[#da1c2d] border border-rose-200 uppercase">Admin</span>
                  )}
                </h1>
                <p className="text-xs text-slate-500 truncate">
                  {isSystemAdmin ? 'Quản trị Hệ thống' : isStudent ? 'Cổng Học sinh / SV' : 'Trợ lý Đề thi'}
                </p>
              </div>
            )}
          </button>

          <button
            type="button"
            data-testid="sidebar-collapse-toggle-btn"
            onClick={toggleCollapsed}
            title={isCollapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'}
            aria-label={isCollapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'}
            className="hidden md:inline-flex items-center justify-center w-7 h-7 rounded-lg text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer shrink-0"
          >
            {isCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>

          {onCloseMobile && (
            <button
              type="button"
              data-testid="sidebar-mobile-close-btn"
              onClick={onCloseMobile}
              className="p-1 rounded-lg text-slate-500 hover:bg-slate-100 md:hidden cursor-pointer"
              title="Đóng menu"
              aria-label="Đóng menu"
            >
              <X className="w-5 h-5" />
            </button>
          )}
        </div>

        <SidebarNavList
          currentScreen={currentScreen}
          isStudent={isStudent}
          isSystemAdmin={isSystemAdmin}
          isCollapsed={isCollapsed}
          studentTab={studentTab}
          adminTab={adminTab}
          sysConfig={sysConfig}
          unreadQGroupCount={unreadQGroupCount}
          isWorkflowExpanded={isWorkflowExpanded}
          onToggleWorkflowExpanded={() => setIsWorkflowExpanded((p) => !p)}
          lecturerWorkflowSteps={lecturerWorkflowSteps}
          onNavigate={onNavigate}
          onAdminTabChange={onAdminTabChange}
          onStudentTabChange={onStudentTabChange}
          onCloseMobile={onCloseMobile}
        />

        <SidebarProfileFooter
          currentUser={currentUser}
          displayName={displayName}
          isSystemAdmin={isSystemAdmin}
          isStudent={isStudent}
          isCollapsed={isCollapsed}
          showDiorama={showDiorama}
          activeThemeId={activeThemeId}
          onCloseMobile={onCloseMobile}
          onOpenProfileModal={onOpenProfileModal}
          onOpenBillingModal={openBillingModal}
          onLogout={onLogout}
        />
      </aside>

      <SidebarBillingModal
        isOpen={showProfileModal}
        onClose={() => setShowProfileModal(false)}
        currentUser={currentUser}
        displayName={displayName}
        userSub={userSub}
        subscriptionInfo={subscriptionInfo}
        userOrders={userOrders}
        orderFilterTab={orderFilterTab}
        onFilterTabChange={setOrderFilterTab}
        loadingBilling={loadingBilling}
        onOpenProfileModal={onOpenProfileModal}
        onOpenPricingModal={onOpenPricingModal}
      />
    </>
  );
};

export default Sidebar;
