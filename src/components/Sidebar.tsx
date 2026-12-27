import React, { useEffect, useMemo, useState } from 'react';
import { X } from 'lucide-react';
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
import { buildLecturerWorkflowSteps } from './shell/SidebarNavConfig';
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

  const [sysConfig, setSysConfig] = useState<SystemOperationalConfig>(() => getCachedSystemConfig());
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [userOrders, setUserOrders] = useState<any[]>([]);
  const [orderFilterTab, setOrderFilterTab] = useState<'all' | 'completed' | 'expired'>('all');
  const [userSub, setUserSub] = useState<any>(null);
  const [loadingBilling, setLoadingBilling] = useState(false);
  const [isWorkflowExpanded, setIsWorkflowExpanded] = useState<boolean>(true);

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

      const [subRes, ordRes] = await Promise.all([
        apiClient.fetch(subUrl.toString()).catch(() => null),
        apiClient.fetch(histUrl.toString()).catch(() => null),
      ]);
      if (subRes && subRes.ok) {
        const subData = await subRes.json();
        setUserSub(subData.subscription || subData);
      }
      if (ordRes && ordRes.ok) {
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
  const displayName = currentUser ? `${currentUser.academicTitle ? currentUser.academicTitle + ' ' : ''}${currentUser.fullName}` : 'Người dùng';
  const wave1 = activeThemeId === 'default' ? '#E2F7F9' : `${currentTheme.colors.primary}18`;
  const wave2 = activeThemeId === 'default' ? '#D3F2F6' : `${currentTheme.colors.accent}20`;
  const wave3 = activeThemeId === 'default' ? '#EAF9FB' : `${currentTheme.colors.primary}10`;

  const openBillingModal = () => {
    setShowProfileModal(true);
    if (currentUser?.id) void loadBillingData(currentUser.id, currentUser.email);
  };

  return (
    <>
      {isMobileOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-40 md:hidden transition-opacity duration-200"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 md:relative md:z-20 w-64 md:w-64 bg-white text-slate-700 flex flex-col border-r border-[#E7EEF5] shrink-0 select-none transition-transform duration-300 ease-in-out overflow-hidden ${
          isMobileOpen ? 'translate-x-0 shadow-2xl pointer-events-auto' : '-translate-x-full md:translate-x-0 pointer-events-none md:pointer-events-auto'
        }`}
      >
        <div className="absolute bottom-0 left-0 right-0 h-56 overflow-hidden pointer-events-none select-none z-0" aria-hidden="true">
          <svg viewBox="0 0 256 220" preserveAspectRatio="none" className="w-full h-full">
            <path d="M0,120 C64,80 128,160 192,115 C224,95 240,105 256,95 L256,220 L0,220 Z" fill={wave3} />
            <path d="M0,145 C72,185 144,105 256,145 L256,220 L0,220 Z" fill={wave1} />
            <path d="M0,175 C90,145 170,210 256,170 L256,220 L0,220 Z" fill={wave2} />
          </svg>
        </div>

        <div
          className="h-1 w-full relative z-10"
          style={{
            background: activeThemeId === 'default'
              ? (isSystemAdmin ? '#da1c2d' : '#008689')
              : `linear-gradient(90deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
          }}
        />

        <div className="px-5 py-4 border-b border-slate-200/80 flex items-center justify-between gap-2 bg-white/95 relative z-20">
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
            className="flex items-center space-x-2.5 flex-1 min-w-0 text-left rounded-xl hover:opacity-85 transition-opacity cursor-pointer"
          >
            <img src={brandLogoUrl || '/logo.png'} alt="QuizGen AI Logo" className="w-10 h-10 object-contain shrink-0" />
            <div className="min-w-0">
              <h1
                className="font-extrabold text-sm tracking-tight leading-tight flex items-center gap-1.5"
                style={{ color: activeThemeId === 'default' ? '#008F95' : currentTheme.colors.primary }}
              >
                <span>QuizGen AI</span>
                {isSystemAdmin && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded font-bold bg-rose-50 text-[#da1c2d] border border-rose-200 uppercase">Admin</span>
                )}
              </h1>
              <p className="text-[11px] text-[#91A2B8] truncate">
                {isSystemAdmin ? 'Quản trị Hệ thống' : isStudent ? 'Cổng Học sinh / SV' : 'Trợ lý Đề thi Giảng viên'}
              </p>
            </div>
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
          studentTab={studentTab}
          adminTab={adminTab}
          sysConfig={sysConfig}
          unreadQGroupCount={unreadQGroupCount}
          pendingReviewCount={pendingReviewCount}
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
