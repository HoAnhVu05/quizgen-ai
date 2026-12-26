import React, { useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Layers, PanelLeftClose, PanelLeftOpen, Sparkles, X } from 'lucide-react';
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
import {
  ADMIN_GROUP_TABS,
  ADMIN_NAV_ITEMS,
  buildLecturerWorkflowSteps,
  FOCUSED_WORKFLOW_SCREENS,
  LECTURER_PRIMARY_ITEMS,
  STUDENT_NAV_ITEMS,
} from './shell/SidebarNavConfig';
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
  currentScreen,
  onNavigate,
  pendingReviewCount,
  currentUser,
  onLogout,
  adminTab,
  onAdminTabChange,
  onOpenPricingModal,
  isMobileOpen = false,
  onCloseMobile,
  onOpenProfileModal,
  unreadQGroupCount = 0,
  subscriptionInfo,
  studentTab = 'overview',
  onStudentTabChange,
}) => {
  const { currentTheme, activeThemeId, brandLogoUrl } = useTheme();
  const activeRole: UserRole = currentUser?.role || 'lecturer';
  const isSystemAdmin = activeRole === 'admin';
  const isStudent = activeRole === 'student';

  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(COLLAPSE_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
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
      try {
        localStorage.setItem(COLLAPSE_STORAGE_KEY, String(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => {
      if (active) setSysConfig(cfg);
    });
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail) setSysConfig(detail);
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    };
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
      if (subRes.ok) {
        const subData = await subRes.json();
        setUserSub(subData.subscription || subData);
      }
      if (ordRes.ok) {
        const ordData = await ordRes.json();
        const rawOrders = ordData.orders || [];
        setUserOrders(
          rawOrders.filter((ord: any) => {
            const matchEmail = email && ord.user_email && ord.user_email.toLowerCase() === email.toLowerCase();
            return (uid && ord.user_id === uid) || matchEmail;
          })
        );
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
    window.addEventListener('quanta:close-modals', handleCloseModals);
    window.addEventListener('quanta:open-billing-modal', handleOpenBilling);
    return () => {
      window.removeEventListener('quanta:close-modals', handleCloseModals);
      window.removeEventListener('quanta:open-billing-modal', handleOpenBilling);
    };
  }, [currentUser?.id, currentUser?.email]);

  useEffect(() => {
    if (isSystemAdmin && currentScreen !== 'admin_portal') onNavigate('admin_portal');
    else if (!isSystemAdmin && currentScreen === 'admin_portal') onNavigate('dashboard');
    else if (isStudent && currentScreen !== 'dashboard' && currentScreen !== 'support') onNavigate('dashboard');
  }, [isSystemAdmin, isStudent, currentScreen, onNavigate]);

  const lecturerWorkflowSteps = useMemo(() => buildLecturerWorkflowSteps(pendingReviewCount), [pendingReviewCount]);
  const isWorkflowActive = FOCUSED_WORKFLOW_SCREENS.has(currentScreen);
  const showDiorama = !isSystemAdmin && !isWorkflowActive;
  const displayName = currentUser
    ? `${currentUser.academicTitle ? currentUser.academicTitle + ' ' : ''}${currentUser.fullName}`
    : 'Người dùng';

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
            background:
              activeThemeId === 'default'
                ? '#008689'
                : `linear-gradient(90deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
          }}
        />

        <div className={`border-b border-slate-200 flex items-center bg-white relative z-20 ${isCollapsed ? 'px-2.5 py-3 flex-col gap-2' : 'px-4 py-3.5 justify-between gap-2'}`}>
          <button
            data-testid="sidebar-brand-home-btn"
            type="button"
            onClick={() => {
              if (isSystemAdmin) {
                onNavigate('admin_portal');
                onAdminTabChange?.('overview');
              } else if (isStudent) {
                onStudentTabChange?.('overview');
                onNavigate('dashboard');
              } else {
                onNavigate('dashboard');
              }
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
                    <span className="text-[10px] px-1.5 py-0.5 rounded font-bold bg-rose-50 text-[#da1c2d] border border-rose-200 uppercase">
                      Admin
                    </span>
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

        <nav className={`flex-1 py-3 space-y-1 overflow-y-auto relative z-10 ${isCollapsed ? 'px-2' : 'px-3'}`}>
          {isStudent ? (
            <>
              {STUDENT_NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive = (currentScreen === 'support' ? 'support' : studentTab) === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-testid={`nav-student-${item.id}-btn`}
                    title={item.label}
                    onClick={() => {
                      onStudentTabChange?.(item.id);
                      onNavigate(item.id === 'support' ? 'support' : 'dashboard');
                      onCloseMobile?.();
                    }}
                    className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                      isCollapsed ? 'justify-center h-10' : 'gap-2.5 px-3 py-2.5 text-left'
                    } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
                  >
                    <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                    {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
                  </button>
                );
              })}
              {!isCollapsed && (
                <div className="mt-3 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 space-y-1">
                  <div className="font-bold flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>Miễn phí 100%</span>
                  </div>
                  <p className="text-xs text-emerald-700 leading-snug">Tham gia lớp học, ôn tập &amp; thi thử cùng AI.</p>
                </div>
              )}
            </>
          ) : isSystemAdmin ? (
            ADMIN_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const matched = item.adminSubTab ? ADMIN_GROUP_TABS[item.adminSubTab] || [item.adminSubTab] : [];
              const isActive = currentScreen === 'admin_portal' && Boolean(adminTab && matched.includes(adminTab));
              return (
                <button
                  key={item.adminSubTab || item.id}
                  type="button"
                  data-testid={`nav-admin-${item.adminSubTab || item.id}-btn`}
                  title={item.label}
                  onClick={() => {
                    onNavigate('admin_portal');
                    if (item.adminSubTab && onAdminTabChange) onAdminTabChange(item.adminSubTab);
                  }}
                  className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                    isCollapsed ? 'justify-center h-10' : 'gap-2.5 px-3 py-2.5 text-left'
                  } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                  {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
                </button>
              );
            })
          ) : (
            <>
              {LECTURER_PRIMARY_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive = currentScreen === item.id;
                const isClosed =
                  (item.id === 'forum' && sysConfig.feature_flags.forum_enabled === false) ||
                  (item.id === 'qgroup' && sysConfig.feature_flags.qgroup_enabled === false);
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-testid={`nav-${item.id}-btn`}
                    title={item.label}
                    onClick={() => onNavigate(item.id)}
                    className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                      isCollapsed ? 'justify-center h-10 relative' : 'justify-between px-3 py-2.5 text-left'
                    } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
                  >
                    <span className={`flex items-center min-w-0 ${isCollapsed ? '' : 'gap-2.5'}`}>
                      <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                      {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
                    </span>
                    {!isCollapsed && isClosed ? (
                      <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                        Bảo trì
                      </span>
                    ) : (
                      item.id === 'qgroup' && unreadQGroupCount > 0 && currentScreen !== 'qgroup' && (
                        <span className={`${isCollapsed ? 'absolute top-1 right-1 px-1 text-[9px]' : 'px-1.5 text-[10px]'} py-0.5 font-bold rounded-full bg-rose-500 text-white`}>
                          {unreadQGroupCount > 99 ? '99+' : unreadQGroupCount}
                        </span>
                      )
                    )}
                  </button>
                );
              })}

              <div className="pt-2">
                {!isCollapsed && (
                  <button
                    type="button"
                    data-testid="sidebar-workflow-toggle-btn"
                    onClick={() => setIsWorkflowExpanded((p) => !p)}
                    className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-800 cursor-pointer"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <Layers className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                      <span className="truncate">Quy trình Tạo Đề</span>
                    </span>
                    {isWorkflowExpanded ? <ChevronDown className="w-4 h-4 text-slate-500" /> : <ChevronRight className="w-4 h-4 text-slate-500" />}
                  </button>
                )}

                {(isCollapsed || isWorkflowExpanded) && (
                  <div className={isCollapsed ? 'space-y-1' : 'mt-1.5 pl-2.5 ml-2.5 border-l-2 border-teal-100 space-y-1'}>
                    {lecturerWorkflowSteps.map((item) => {
                      const Icon = item.icon;
                      const isActive = currentScreen === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          data-testid={`nav-${item.id}-btn`}
                          title={`${item.stepTag}: ${item.label}`}
                          onClick={() => onNavigate(item.id)}
                          className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                            isCollapsed ? 'justify-center h-10 relative' : 'justify-between px-2.5 py-2 text-left'
                          } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
                        >
                          <span className={`flex items-center min-w-0 ${isCollapsed ? '' : 'gap-2'}`}>
                            <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                            {!isCollapsed && (
                              <span className="min-w-0 block">
                                <span className="block text-[10px] font-bold uppercase text-slate-500 leading-none">{item.stepTag}</span>
                                <span className="text-xs truncate block mt-0.5">{item.label}</span>
                              </span>
                            )}
                          </span>
                          {item.badge !== undefined && (
                            <span className={`${isCollapsed ? 'absolute top-1 right-1 px-1 text-[9px]' : 'px-1.5 text-[10px]'} py-0.5 font-bold rounded-full bg-amber-100 text-amber-800`}>
                              {item.badge}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          )}
        </nav>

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
