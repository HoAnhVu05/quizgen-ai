import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  LayoutDashboard,
  UploadCloud,
  Sparkles,
  CheckSquare,
  Database,
  LogOut,
  ShieldCheck,
  Users,
  Server,
  Terminal,
  Activity,
  Layers,
  UserCog,
  X,
  CreditCard,
  Crown,
  Clock,
  Check,
  RefreshCw,
  ShoppingBag,
  Sparkle,
  Palette,
  MessageSquare,
  ChevronDown,
  ChevronRight,
  Zap,
  Gauge,
  LifeBuoy,
  BookOpen,
} from 'lucide-react';
import { ScreenId, UserProfile, UserRole, UserSubscriptionInfo } from '../types';
import { apiClient, API_BASE } from '../services/apiClient';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import { UserAvatar } from './common/UserAvatar';
import {
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from '../utils/systemConfig';
import { useTheme } from '../context/ThemeContext';
import { ThemeLogoBadge } from './ThemeStickers';
import { SidebarSeasonCard } from './SidebarSeasonCard';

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

interface NavItem {
  id: ScreenId;
  adminSubTab?: string;
  label: string;
  stepTag?: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: number | string;
}

interface NavItemStyle {
  stepTagClass: string;
  activeContainer: string;
  inactiveContainer: string;
  activeIconBox: string;
  inactiveIconBox: string;
  activeText: string;
}

const NAV_ITEM_STYLES: Record<ScreenId, NavItemStyle> = {
  study_groups: {
    stepTagClass: 'text-[#008689]',
    activeContainer: 'bg-teal-50/90 text-[#006d70] font-bold border border-teal-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-teal-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-[#008689] text-white shadow-xs',
    inactiveIconBox: 'bg-teal-50 text-[#008689] border border-teal-200/60 group-hover:bg-teal-100/70',
    activeText: 'text-[#006d70]',
  },
  upload: {
    // Bước 1: Xanh ngọc (Teal)
    stepTagClass: 'text-[#008689]',
    activeContainer: 'bg-teal-50/90 text-[#006d70] font-bold border border-teal-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-teal-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-[#008689] text-white shadow-xs',
    inactiveIconBox: 'bg-teal-50 text-[#008689] border border-teal-200/60 group-hover:bg-teal-100/70',
    activeText: 'text-[#006d70]',
  },
  generate: {
    // Bước 2: Xanh dương (Blue)
    stepTagClass: 'text-blue-600',
    activeContainer: 'bg-blue-50/90 text-blue-900 font-bold border border-blue-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-blue-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-blue-600 text-white shadow-xs',
    inactiveIconBox: 'bg-blue-50 text-blue-600 border border-blue-200/60 group-hover:bg-blue-100/70',
    activeText: 'text-blue-900',
  },
  review: {
    // Bước 3: Cam vàng (Amber)
    stepTagClass: 'text-amber-600',
    activeContainer: 'bg-amber-50/90 text-amber-950 font-bold border border-amber-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-amber-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-amber-500 text-white shadow-xs',
    inactiveIconBox: 'bg-amber-50 text-amber-600 border border-amber-200/60 group-hover:bg-amber-100/70',
    activeText: 'text-amber-950',
  },
  bank: {
    // Bước 4: Tím (Purple)
    stepTagClass: 'text-purple-600',
    activeContainer: 'bg-purple-50/90 text-purple-900 font-bold border border-purple-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-purple-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-purple-600 text-white shadow-xs',
    inactiveIconBox: 'bg-purple-50 text-purple-600 border border-purple-200/60 group-hover:bg-purple-100/70',
    activeText: 'text-purple-900',
  },
  dashboard: {
    stepTagClass: 'text-slate-500',
    activeContainer: 'bg-slate-100 text-slate-900 font-bold border border-slate-200 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-slate-50 font-medium border border-transparent',
    activeIconBox: 'bg-slate-800 text-white shadow-xs',
    inactiveIconBox: 'bg-slate-100 text-slate-500 group-hover:bg-slate-200/80',
    activeText: 'text-slate-900',
  },
  forum: {
    stepTagClass: 'text-indigo-600',
    activeContainer: 'bg-indigo-50/90 text-indigo-900 font-bold border border-indigo-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-indigo-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-indigo-600 text-white shadow-xs',
    inactiveIconBox: 'bg-indigo-50 text-indigo-600 border border-indigo-200/60 group-hover:bg-indigo-100/70',
    activeText: 'text-indigo-900',
  },
  qgroup: {
    stepTagClass: 'text-purple-600',
    activeContainer: 'bg-purple-50/90 text-purple-900 font-bold border border-purple-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-purple-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-purple-600 text-white shadow-xs',
    inactiveIconBox: 'bg-purple-50 text-purple-600 border border-purple-200/60 group-hover:bg-purple-100/70',
    activeText: 'text-purple-900',
  },
  admin_portal: {
    stepTagClass: 'text-[#da1c2d]',
    activeContainer: 'bg-rose-50 text-[#da1c2d] font-bold border border-rose-200 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-rose-50/50 font-medium border border-transparent',
    activeIconBox: 'bg-[#da1c2d] text-white shadow-xs',
    inactiveIconBox: 'bg-rose-50 text-[#da1c2d] border border-rose-200 group-hover:bg-rose-100',
    activeText: 'text-[#da1c2d]',
  },
  support: {
    stepTagClass: 'text-emerald-600',
    activeContainer: 'bg-emerald-50/90 text-emerald-900 font-bold border border-emerald-200/90 shadow-2xs',
    inactiveContainer: 'text-slate-600 hover:text-slate-900 hover:bg-emerald-50/40 font-medium border border-transparent',
    activeIconBox: 'bg-emerald-600 text-white shadow-xs',
    inactiveIconBox: 'bg-emerald-50 text-emerald-600 border border-emerald-200/60 group-hover:bg-emerald-100/70',
    activeText: 'text-emerald-900',
  },
};

export const Sidebar: React.FC<SidebarProps> = ({
  currentScreen,
  onNavigate,
  pendingReviewCount,
  currentUser,
  onLogout,
  adminTab = 'overview',
  onAdminTabChange,
  onUpdateProfile,
  onOpenPricingModal,
  isMobileOpen = false,
  onCloseMobile,
  onOpenProfileModal,
  unreadQGroupCount = 0,
  subscriptionInfo = null,
  studentTab = 'overview',
  onStudentTabChange,
}) => {
  const { currentTheme, activeThemeId, brandLogoUrl } = useTheme();
  const activeRole: UserRole = currentUser?.role || 'lecturer';
  const isSystemAdmin = activeRole === 'admin';
  const isStudent = activeRole === 'student';
  const [sysConfig, setSysConfig] = useState<SystemOperationalConfig>(() => getCachedSystemConfig());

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
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [userOrders, setUserOrders] = useState<any[]>([]);
  const [orderFilterTab, setOrderFilterTab] = useState<'all' | 'completed' | 'expired'>('all');
  const [userSub, setUserSub] = useState<any>(null);
  const [loadingBilling, setLoadingBilling] = useState(false);
  const [isWorkflowExpanded, setIsWorkflowExpanded] = useState<boolean>(true);

  useEffect(() => {
    const handleCloseModals = () => setShowProfileModal(false);
    const handleOpenBilling = (e: Event) => {
      const detail = (e as CustomEvent<{ tab?: string; orderFilterTab?: string; subscription?: any; orders?: any[] }>)?.detail;
      const rawFilter = String(detail?.orderFilterTab || detail?.tab || '').trim().toLowerCase();
      if (rawFilter === 'completed' || rawFilter === 'expired' || rawFilter === 'all') {
        setOrderFilterTab(rawFilter);
      }
      if (detail?.subscription) {
        setUserSub(detail.subscription);
      }
      if (Array.isArray(detail?.orders)) {
        setUserOrders(detail.orders);
      }
      setShowProfileModal(true);
    };
    window.addEventListener('quanta:close-global-modals', handleCloseModals);
    window.addEventListener('quanta:open-billing', handleOpenBilling);
    return () => {
      window.removeEventListener('quanta:close-global-modals', handleCloseModals);
      window.removeEventListener('quanta:open-billing', handleOpenBilling);
    };
  }, []);

  const isWorkflowActive = ['upload', 'generate', 'review', 'bank'].includes(currentScreen);

  const loadBillingData = async (uid: string, email?: string | null) => {
    setLoadingBilling(true);
    try {
      const safeUid = normalizeAllowlistedAscii(uid, 128);
      const safeBillingEmail = normalizeAllowlistedAscii(email || '', 160);
      const subUrl = new URL(`${API_BASE}/payment/subscription/my`, window.location.origin);
      subUrl.searchParams.set('user_id', safeUid);
      if (safeBillingEmail) subUrl.searchParams.set('email', safeBillingEmail);
      const histUrl = new URL(`${API_BASE}/payment/orders/history`, window.location.origin);
      histUrl.searchParams.set('user_id', safeUid);
      if (safeBillingEmail) histUrl.searchParams.set('email', safeBillingEmail);
      const [subRes, ordRes] = await Promise.all([
        apiClient.fetch(subUrl.toString()).catch(() => null),
        apiClient.fetch(histUrl.toString()).catch(() => null),
      ]);
      if (subRes && subRes.ok) {
        const subData = await subRes.json();
        setUserSub(subData);
      }
      if (ordRes && ordRes.ok) {
        const ordData = await ordRes.json();
        const rawOrders = ordData.orders || [];
        const myOrders = rawOrders.filter((ord: any) => {
          const matchEmail = email && ord.user_email && ord.user_email.toLowerCase() === email.toLowerCase();
          const matchId = uid && ord.user_id === uid;
          return matchEmail || matchId;
        });
        setUserOrders(myOrders);
      }
    } catch (e) {
      console.error('[SIDEBAR PROFILE] Lỗi tải dữ liệu gói cước:', e);
    } finally {
      setLoadingBilling(false);
    }
  };

  useEffect(() => {
    if (showProfileModal && currentUser?.id) {
      void loadBillingData(currentUser.id, currentUser.email);
    }
  }, [showProfileModal, currentUser?.id, currentUser?.email]);

  const openProfileEditor = async () => {
    if (!currentUser) return;
    onCloseMobile?.();
    if (subscriptionInfo && !userSub) {
      setUserSub(subscriptionInfo);
    }
    setShowProfileModal(true);
    await loadBillingData(currentUser.id, currentUser.email);
  };

  const filteredNavItems = useMemo<NavItem[]>(() => {
    // Quản trị viên: Hiển thị các phân hệ điều hành cốt lõi (gộp Diễn đàn & Q-Group thành 1 mục bên trái)
    if (activeRole === 'admin') {
      return [
        {
          id: 'admin_portal',
          adminSubTab: 'overview',
          label: 'Tổng quan',
          icon: Activity,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'services',
          label: 'Hạ tầng & Tác vụ',
          icon: Server,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'quanta_observatory',
          label: 'Quanta AI & Kiểm định',
          icon: Sparkles,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'users',
          label: 'Người dùng & An ninh',
          icon: Users,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'payments',
          label: 'Tài chính & Token AI',
          icon: CreditCard,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'exams',
          label: 'Đề thi & Giáo trình',
          icon: Database,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'community',
          label: 'Diễn đàn & Q-Group',
          icon: MessageSquare,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'support',
          label: 'Hỗ trợ kỹ thuật',
          icon: LifeBuoy,
        },
      ];
    }

    // Quy trình làm việc của Giảng viên / Trưởng bộ môn
    return [];
  }, [activeRole]);

  const lecturerPrimaryItems = useMemo<NavItem[]>(() => [
    {
      id: 'dashboard',
      label: 'Tổng quan Học thuật',
      icon: LayoutDashboard,
    },
    {
      id: 'qgroup',
      label: 'Hội nhóm Q-Group',
      icon: Users,
    },
    {
      id: 'forum',
      label: 'Diễn đàn',
      icon: MessageSquare,
    },
  ], []);

  const lecturerWorkflowSteps = useMemo<NavItem[]>(() => [
    {
      id: 'upload',
      stepTag: 'Bước 1',
      label: 'Kho Giáo trình Môn học',
      icon: UploadCloud,
    },
    {
      id: 'generate',
      stepTag: 'Bước 2',
      label: 'Sinh Câu hỏi AI (Bloom)',
      icon: Sparkles,
    },
    {
      id: 'review',
      stepTag: 'Bước 3',
      label: 'Đối soát & Biên tập Đề',
      icon: CheckSquare,
      badge: pendingReviewCount > 0 ? pendingReviewCount : undefined,
    },
    {
      id: 'bank',
      stepTag: 'Bước 4',
      label: 'Đóng gói & Xuất Đề Thi',
      icon: Database,
    },
  ], [pendingReviewCount]);

  const studentNavItems = useMemo(
    () => [
      { id: 'overview' as const, label: 'Tổng quan Học tập', icon: LayoutDashboard },
      { id: 'groups' as const, label: 'Nhóm Học tập & Thi thử', icon: Users },
      { id: 'history' as const, label: 'Lịch sử & Xem lại', icon: Clock },
      { id: 'support' as const, label: 'Hỗ trợ kỹ thuật', icon: LifeBuoy },
    ],
    []
  );

  useEffect(() => {
    if (isSystemAdmin && currentScreen !== 'admin_portal') {
      onNavigate('admin_portal');
    } else if (!isSystemAdmin && currentScreen === 'admin_portal') {
      onNavigate('dashboard');
    } else if (isStudent && currentScreen !== 'dashboard' && currentScreen !== 'support') {
      onNavigate('dashboard');
    }
  }, [isSystemAdmin, isStudent, currentScreen, onNavigate]);

  const getInitials = (name?: string, title?: string) => {
    if (title && title.includes('Admin')) return 'AD';
    if (title && title.includes('TS')) return 'TS';
    if (!name) return 'GV';
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  };

  const displayName = currentUser
    ? `${currentUser.academicTitle ? currentUser.academicTitle + ' ' : ''}${currentUser.fullName}`
    : isSystemAdmin ? 'Ban Quản trị QuizGen AI' : 'TS. Nguyễn Văn An';

  const initials = getInitials(currentUser?.fullName, currentUser?.academicTitle);

  return (
    <>
      {/* Mobile Backdrop Overlay */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-40 md:hidden transition-opacity duration-300"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 md:relative md:z-20 w-64 bg-white text-slate-700 flex flex-col border-r border-[#E7EEF5] shrink-0 select-none transition-transform duration-300 ease-in-out overflow-hidden ${
          isMobileOpen ? 'translate-x-0 shadow-2xl pointer-events-auto' : '-translate-x-full md:translate-x-0 pointer-events-none md:pointer-events-auto'
        }`}
      >
      {/* Minimalist Ambient Wave at Lower Sidebar (Harmonized with active theme) */}
      <div className="absolute bottom-0 left-0 right-0 h-56 overflow-hidden pointer-events-none select-none z-0">
        <svg className="w-full h-full" viewBox="0 0 260 220" preserveAspectRatio="none">
          <path
            d="M0,100 C70,60 140,140 260,70 L260,220 L0,220 Z"
            fill={activeThemeId === 'default' ? '#E2F7F9' : currentTheme.colors.primary}
            fillOpacity={activeThemeId === 'default' ? 0.55 : 0.06}
          />
          <path
            d="M0,135 C90,90 170,170 260,115 L260,220 L0,220 Z"
            fill={activeThemeId === 'default' ? '#D3F2F6' : currentTheme.colors.accent}
            fillOpacity={activeThemeId === 'default' ? 0.55 : 0.08}
          />
          <path
            d="M0,165 C100,130 180,185 260,150 L260,220 L0,220 Z"
            fill={activeThemeId === 'default' ? '#EAF9FB' : currentTheme.colors.primary}
            fillOpacity={activeThemeId === 'default' ? 0.65 : 0.04}
          />
        </svg>
      </div>

      {/* Top Accent Line */}
      <div
        className="h-1 w-full relative z-10 transition-all duration-300"
        style={{
          background:
            activeThemeId === 'default'
              ? isSystemAdmin
                ? '#008F95'
                : '#008689'
              : `linear-gradient(90deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
        }}
      />

      {/* Brand Header */}
      <div className="px-5 py-4 border-b border-[#E7EEF5] flex items-center space-x-3 bg-white/95 relative z-20">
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
          className="flex items-center space-x-3 flex-1 min-w-0 text-left rounded-xl hover:opacity-85 transition-opacity cursor-pointer"
        >
          <img
            src={brandLogoUrl || '/logo.png'}
            alt="QuizGen AI Logo"
            className="w-10 h-10 object-contain shrink-0"
          />
          <div className="min-w-0">
            <h1
              className="font-extrabold text-sm tracking-tight leading-tight flex items-center gap-1.5 transition-colors"
              style={{ color: activeThemeId === 'default' ? '#008F95' : currentTheme.colors.primary }}
            >
              <span>QuizGen AI</span>
              {isSystemAdmin && (
                <span className="text-[9px] px-1.5 py-0.5 rounded font-extrabold bg-rose-50 text-[#da1c2d] border border-rose-200 uppercase tracking-wider">
                  Admin
                </span>
              )}
            </h1>
            <p className="text-[11px] text-[#91A2B8] truncate mt-0.5">
              {isSystemAdmin
                ? 'Quản trị Hệ thống'
                : isStudent
                ? 'Cổng Học sinh / Sinh viên'
                : 'Trợ lý Đề thi Giảng viên'}
            </p>
          </div>
        </button>
        {onCloseMobile && (
          <button
            type="button"
            data-testid="sidebar-mobile-close-btn"
            onClick={onCloseMobile}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 md:hidden ml-auto"
            title="Đóng menu"
          >
            <X className="w-5 h-5" />
          </button>
        )}
      </div>

      {/* Role Title Section Header (Admin only) */}
      {isSystemAdmin && (
        <div className="px-4 pt-3 pb-1 relative z-10">
          <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#91A2B8]">
            Phân Hệ Quản Trị
          </span>
        </div>
      )}

      {/* Navigation List */}
      <nav className="flex-1 py-3 px-3 space-y-1.5 overflow-y-auto relative z-10">
        {isStudent ? (
          <>
            {studentNavItems.map((item) => {
              const Icon = item.icon;
              const effectiveTab = currentScreen === 'support' ? 'support' : studentTab;
              const isActive = effectiveTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`nav-student-${item.id}-btn`}
                  onClick={() => {
                    onStudentTabChange?.(item.id);
                    onNavigate(item.id === 'support' ? 'support' : 'dashboard');
                    onCloseMobile?.();
                  }}
                  style={
                    isActive && activeThemeId !== 'default'
                      ? { backgroundColor: `${currentTheme.colors.primary}15`, color: currentTheme.colors.primary }
                      : undefined
                  }
                  className={`w-full group flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-left transition-all duration-200 cursor-pointer ${
                    isActive
                      ? activeThemeId === 'default'
                        ? 'bg-[#dff5f4] text-[#007d80] font-bold shadow-2xs'
                        : 'font-bold shadow-2xs'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50 font-medium'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon
                      className={`w-4 h-4 shrink-0 transition-colors ${
                        isActive ? (activeThemeId === 'default' ? 'text-[#008689]' : 'text-current') : 'text-[#91A2B8] group-hover:text-[#526782]'
                      }`}
                    />
                    <span
                      className={`text-xs truncate block leading-snug ${
                        isActive ? (activeThemeId === 'default' ? 'text-[#007d80] font-bold' : 'font-bold') : 'text-[#526782] group-hover:text-[#142B45] font-medium'
                      }`}
                    >
                      {item.label}
                    </span>
                  </div>
                </button>
              );
            })}
            <div className="mt-3 mx-1 p-3 rounded-2xl bg-emerald-50/70 border border-emerald-200/70 text-[11px] text-emerald-800 space-y-1">
              <div className="font-extrabold flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                <span>Gói Học tập Miễn phí 100%</span>
              </div>
              <p className="text-[10px] text-emerald-700 leading-relaxed">
                Tham gia lớp học, ôn tập &amp; thi thử không giới hạn cùng trợ lý AI.
              </p>
            </div>
          </>
        ) : isSystemAdmin ? (
          filteredNavItems.map((item) => {
            const Icon = item.icon;
            const ADMIN_GROUP_TABS: Record<string, string[]> = {
              overview: ['overview', 'themes', 'secret_command'],
              services: ['services', 'pipeline_monitor'],
              quanta_observatory: ['quanta_observatory'],
              users: ['users', 'rbac', 'audit', 'security'],
              payments: ['payments', 'tokens'],
              exams: ['exams', 'library'],
              community: ['community', 'forum', 'qgroup'],
              support: ['support'],
            };
            const matchedGroup = item.adminSubTab ? ADMIN_GROUP_TABS[item.adminSubTab] || [item.adminSubTab] : [];
            const isActive = currentScreen === 'admin_portal' && Boolean(adminTab && matchedGroup.includes(adminTab));

            return (
              <button
                key={item.adminSubTab || item.id}
                type="button"
                data-testid={`nav-admin-${item.adminSubTab || item.id}-btn`}
                onClick={() => {
                  onNavigate('admin_portal');
                  if (item.adminSubTab && onAdminTabChange) {
                    onAdminTabChange(item.adminSubTab);
                  }
                }}
                style={
                  isActive && activeThemeId !== 'default'
                    ? { backgroundColor: `${currentTheme.colors.primary}15`, color: currentTheme.colors.primary }
                    : undefined
                }
                className={`w-full group flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-left transition-all duration-200 relative ${
                  isActive
                    ? activeThemeId === 'default'
                      ? 'bg-[#E4F7F7] text-[#007F85] font-bold shadow-2xs'
                      : 'font-bold shadow-2xs'
                    : 'text-[#526782] hover:text-[#142B45] hover:bg-[#F0FAFB] font-medium'
                }`}
              >
                {isActive && (
                  <div
                    className="absolute -left-3 top-1 bottom-1 w-1 rounded-r-md"
                    style={{ backgroundColor: activeThemeId === 'default' ? '#008689' : currentTheme.colors.primary }}
                  />
                )}
                <div className="flex items-center gap-2.5 min-w-0">
                  <Icon
                    className={`w-4 h-4 shrink-0 transition-colors ${
                      isActive ? (activeThemeId === 'default' ? 'text-[#007F85]' : 'text-current') : 'text-[#91A2B8] group-hover:text-[#526782]'
                    }`}
                  />
                  <span
                    className={`text-xs truncate block leading-snug ${
                      isActive ? (activeThemeId === 'default' ? 'text-[#007F85] font-bold' : 'font-bold') : 'text-[#526782] group-hover:text-[#142B45] font-medium'
                    }`}
                  >
                    {item.label}
                  </span>
                </div>
              </button>
            );
          })
        ) : (
          <>
            {/* Primary Lecturer Items (Dashboard, Diễn đàn, Q-Group) */}
            {lecturerPrimaryItems.map((item) => {
              const Icon = item.icon;
              const isActive = currentScreen === item.id;
              const isModuleClosed =
                (item.id === 'forum' && sysConfig.feature_flags.forum_enabled === false) ||
                (item.id === 'qgroup' && sysConfig.feature_flags.qgroup_enabled === false);
              return (
                <button
                  key={item.id}
                  data-testid={`nav-${item.id}-btn`}
                  onClick={() => onNavigate(item.id)}
                  style={
                    isActive && activeThemeId !== 'default'
                      ? { backgroundColor: `${currentTheme.colors.primary}15`, color: currentTheme.colors.primary }
                      : undefined
                  }
                  className={`w-full group flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-left transition-all duration-200 cursor-pointer ${
                    isActive
                      ? activeThemeId === 'default'
                        ? 'bg-[#dff5f4] text-[#007d80] font-bold shadow-2xs'
                        : 'font-bold shadow-2xs'
                      : isModuleClosed
                      ? 'text-slate-400 hover:text-slate-600 hover:bg-slate-50 font-medium opacity-75'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50 font-medium'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon
                      className={`w-4 h-4 shrink-0 transition-colors ${
                        isActive ? (activeThemeId === 'default' ? 'text-[#008689]' : 'text-current') : 'text-[#91A2B8] group-hover:text-[#526782]'
                      }`}
                    />
                    <span
                      className={`text-xs truncate block leading-snug ${
                        isActive ? (activeThemeId === 'default' ? 'text-[#007d80] font-bold' : 'font-bold') : 'text-[#526782] group-hover:text-[#142B45] font-medium'
                      }`}
                    >
                      {item.label}
                    </span>
                  </div>

                  {isModuleClosed ? (
                    <span className="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-amber-50 text-amber-700 border border-amber-200 shrink-0">
                      Bảo trì
                    </span>
                  ) : (
                    item.id === 'qgroup' && unreadQGroupCount > 0 && currentScreen !== 'qgroup' && (
                      <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-500 text-white shadow-xs animate-pulse shrink-0">
                        {unreadQGroupCount > 99 ? '99+' : unreadQGroupCount}
                      </span>
                    )
                  )}
                </button>
              );
            })}

            {/* Collapsible Workflow Accordion (4 steps grouped) */}
            <div className="pt-2">
              <button
                type="button"
                data-testid="sidebar-workflow-toggle-btn"
                onClick={() => setIsWorkflowExpanded((prev) => !prev)}
                className={`w-full group flex items-center justify-between px-3 py-2 rounded-2xl text-left transition-all duration-200 cursor-pointer border ${
                  isWorkflowActive && !isWorkflowExpanded
                    ? 'bg-teal-50/90 text-[#007d80] font-bold border-teal-200 shadow-2xs'
                    : 'bg-slate-50/80 hover:bg-slate-100/90 text-slate-700 border-slate-200/70 font-semibold'
                }`}
                title="Nhấn để thu gọn hoặc mở rộng 4 bước biên soạn đề"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <div
                    className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 transition-colors ${
                      isWorkflowActive
                        ? 'bg-[#008689] text-white shadow-xs'
                        : 'bg-white text-slate-500 border border-slate-200 group-hover:text-[#008689]'
                    }`}
                  >
                    <Layers className="w-3.5 h-3.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs font-bold leading-tight truncate text-slate-800">
                        Quy trình Tạo Đề
                      </span>
                      <span className="text-[10px] font-black px-1.5 py-0.2 bg-teal-100 text-teal-800 rounded-md">
                        4 bước
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  {pendingReviewCount > 0 && (
                    <span className="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                      {pendingReviewCount}
                    </span>
                  )}
                  {isWorkflowExpanded ? (
                    <ChevronDown className="w-4 h-4 text-slate-400 group-hover:text-slate-600 transition-transform" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-slate-600 transition-transform" />
                  )}
                </div>
              </button>

              {/* Collapsible Steps */}
              {isWorkflowExpanded && (
                <div className="mt-1.5 pl-3.5 ml-3 border-l-2 border-teal-100/80 space-y-1 py-0.5 animate-in slide-in-from-top-1 duration-150">
                  {lecturerWorkflowSteps.map((item) => {
                    const Icon = item.icon;
                    const isActive = currentScreen === item.id;
                    return (
                      <button
                        key={item.id}
                        data-testid={`nav-${item.id}-btn`}
                        onClick={() => onNavigate(item.id)}
                        className={`w-full group flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-all duration-200 cursor-pointer ${
                          isActive
                            ? 'bg-[#dff5f4] text-[#007d80] font-bold shadow-2xs'
                            : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50/80 font-medium'
                        }`}
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <Icon
                            className={`w-3.5 h-3.5 shrink-0 transition-colors ${
                              isActive ? 'text-[#008689]' : 'text-slate-400 group-hover:text-slate-600'
                            }`}
                          />
                          <div className="min-w-0">
                            {item.stepTag && (
                              <span
                                className={`block text-[9px] font-black uppercase tracking-wider ${
                                  isActive ? 'text-[#008F95]' : 'text-slate-400'
                                }`}
                              >
                                {item.stepTag}
                              </span>
                            )}
                            <span
                              className={`text-[11px] truncate block leading-tight ${
                                isActive ? 'text-[#007d80] font-bold' : 'text-slate-700 group-hover:text-slate-900 font-medium'
                              }`}
                            >
                              {item.label}
                            </span>
                          </div>
                        </div>

                        {item.badge !== undefined && (
                          <span className="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-amber-50 text-amber-700 border border-amber-200">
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

        {activeRole !== 'admin' && (
          <div className="pt-3 mt-2 border-t border-slate-100/90 flex items-center justify-center gap-4">
            <a
              data-testid="sidebar-social-tiktok-link"
              href="https://www.tiktok.com/@quizgen.ai.team?_r=1&_t=ZS-9C6MLt0Fjxl"
              target="_blank"
              rel="noopener noreferrer"
              title="TikTok QuizGen AI"
              aria-label="TikTok QuizGen AI"
              className="p-1 bg-transparent border-0 text-slate-400 hover:text-slate-900 transition-colors"
            >
              <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-2.88 2.5 2.89 2.89 0 0 1-2.89-2.89 2.89 2.89 0 0 1 2.89-2.89c.28 0 .54.04.79.1V9.01a6.33 6.33 0 0 0-.79-.05 6.34 6.34 0 0 0-6.34 6.34 6.34 6.34 0 0 0 6.34 6.34 6.34 6.34 0 0 0 6.33-6.34V8.69a8.18 8.18 0 0 0 4.78 1.52V6.76a4.85 4.85 0 0 1-1.01-.07z" />
              </svg>
            </a>
            <a
              data-testid="sidebar-social-facebook-link"
              href="https://www.facebook.com/share/1DiSUsCpWQ/?mibextid=wwXIfr"
              target="_blank"
              rel="noopener noreferrer"
              title="Facebook QuizGen AI"
              aria-label="Facebook QuizGen AI"
              className="p-1 bg-transparent border-0 text-slate-400 hover:text-[#1877F2] transition-colors"
            >
              <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M22 12c0-5.52-4.48-10-10-10S2 6.48 2 12c0 4.99 3.66 9.13 8.44 9.88v-6.99H7.9v-2.89h2.54V9.8c0-2.51 1.49-3.89 3.78-3.89 1.09 0 2.24.2 2.24.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56v1.87h2.78l-.44 2.89h-2.34v6.99C18.34 21.13 22 16.99 22 12z" />
              </svg>
            </a>
            <a
              data-testid="sidebar-social-youtube-link"
              href="https://www.youtube.com/@QuizGenAI-r5f"
              target="_blank"
              rel="noopener noreferrer"
              title="YouTube QuizGen AI"
              aria-label="YouTube QuizGen AI"
              className="p-1 bg-transparent border-0 text-slate-400 hover:text-[#FF0000] transition-colors"
            >
              <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M23.5 6.19a3.02 3.02 0 0 0-2.12-2.14C19.5 3.55 12 3.55 12 3.55s-7.5 0-9.38.5A3.02 3.02 0 0 0 .5 6.19C0 8.07 0 12 0 12s0 3.93.5 5.81a3.02 3.02 0 0 0 2.12 2.14c1.88.5 9.38.5 9.38.5s7.5 0 9.38-.5a3.02 3.02 0 0 0 2.12-2.14C24 15.93 24 12 24 12s0-3.93-.5-5.81zM9.55 15.57V8.43L15.82 12l-6.27 3.57z" />
              </svg>
            </a>
          </div>
        )}
      </nav>

      {/* Floating Profile Card at Bottom */}
      <div className="p-3 relative z-10">
        {/* Minimalist Seasonal Diorama Scene & Mascot matching active theme */}
        <SidebarSeasonCard key={activeThemeId} themeId={activeThemeId} />
        <div className="p-2.5 rounded-2xl bg-white border border-slate-200/90 shadow-xs flex items-center justify-between gap-2 group hover:border-[#008689]/60 transition-all">
          <div
            onClick={() => {
              onCloseMobile?.();
              if (onOpenProfileModal) {
                onOpenProfileModal();
              } else {
                void openProfileEditor();
              }
            }}
            className="flex items-center space-x-2.5 min-w-0 cursor-pointer group/prof flex-1"
            title="Nhấp để xem & cập nhật hồ sơ tài khoản (Học vị, Họ tên, Đơn vị)"
          >
            <UserAvatar
              avatarUrl={currentUser?.avatarUrl}
              name={displayName}
              email={currentUser?.email}
              size="md"
              rounded="rounded-xl"
              className="w-9 h-9 border border-[#E5EDF5] bg-white group-hover/prof:border-[#008F95] transition-all shadow-2xs group-hover/prof:scale-105 shrink-0"
            />
            <div className="min-w-0 flex-1">
              <div className="text-xs font-bold text-[#142B45] truncate group-hover/prof:text-[#008F95] transition-colors leading-tight">
                {displayName}
              </div>
              <div className="text-[10px] text-slate-400 truncate mt-0.5">
                {currentUser?.department ||
                  (isSystemAdmin
                    ? 'Quản trị hệ thống'
                    : isStudent
                    ? currentUser?.university || 'Học sinh / Sinh viên'
                    : 'Khoa Công nghệ thông tin')}
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-0.5 shrink-0">
            {currentUser && !isSystemAdmin && (
              <>
                {!isStudent && (
                  <button
                    type="button"
                    data-testid="sidebar-billing-btn"
                    onClick={() => {
                      onCloseMobile?.();
                      void openProfileEditor();
                    }}
                    title="Xem gói cước & lịch sử mua"
                    className="text-slate-400 hover:text-amber-600 transition-colors p-1.5 rounded-lg hover:bg-amber-50 cursor-pointer"
                  >
                    <Crown className="w-3.5 h-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  data-testid="sidebar-profile-btn"
                  onClick={() => {
                    onCloseMobile?.();
                    onOpenProfileModal?.();
                  }}
                  title="Nhấp để chỉnh sửa hồ sơ tài khoản"
                  className="text-slate-400 hover:text-[#008689] transition-colors p-1.5 rounded-lg hover:bg-[#e0f7fa] cursor-pointer"
                >
                  <UserCog className="w-3.5 h-3.5" />
                </button>
              </>
            )}
            <button
              type="button"
              id="sidebar-logout-btn"
              data-testid="sidebar-logout-btn"
              onClick={onLogout}
              title="Đăng xuất khỏi hệ thống"
              className="text-slate-400 hover:text-[#da1c2d] transition-colors p-1.5 rounded-lg hover:bg-rose-50 shrink-0 cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </aside>

    {/* Account Profile, Subscription & Payment History Modal */}
    {showProfileModal && (
      <div
        className="fixed inset-0 z-[130] flex items-center justify-center p-3 sm:p-5 bg-slate-900/60 backdrop-blur-xs select-text overflow-y-auto"
        onClick={() => setShowProfileModal(false)}
      >
        <div
          data-testid="sidebar-account-modal"
          role="dialog"
          className="w-full max-w-2xl sm:max-w-3xl rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh] animate-in fade-in zoom-in-95 duration-150 my-auto"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Modal Header */}
          <div className="flex items-center justify-between px-4 sm:px-6 py-4 border-b border-slate-100 bg-slate-50/70 shrink-0">
            <div className="flex items-center gap-3 min-w-0">
              <UserAvatar
                avatarUrl={currentUser?.avatarUrl}
                name={displayName}
                email={currentUser?.email}
                size="md"
                rounded="rounded-xl"
                className="shrink-0"
              />
              <div className="min-w-0">
                <h3 className="text-sm sm:text-base font-bold text-slate-900 truncate flex items-center gap-1.5">
                  <Crown className="w-4 h-4 text-amber-500 shrink-0" />
                  <span>Gói Cước &amp; Lịch Sử Thanh Toán</span>
                </h3>
                <p className="text-[11px] text-slate-500 font-mono truncate">{currentUser?.email}</p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {onOpenProfileModal && (
                <button
                  type="button"
                  data-testid="billing-open-profile-btn"
                  onClick={() => {
                    setShowProfileModal(false);
                    onOpenProfileModal();
                  }}
                  className="px-3 py-1.5 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
                >
                  <UserCog className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Hồ sơ giảng viên</span>
                </button>
              )}
              <button
                type="button"
                data-testid="sidebar-account-close-btn"
                onClick={() => setShowProfileModal(false)}
                className="w-9 h-9 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-900 flex items-center justify-center transition-colors shrink-0 cursor-pointer shadow-2xs"
                title="Đóng cửa sổ"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

            {/* Modal Body */}
            <div className="p-5 overflow-y-auto flex-1 space-y-4">
              {/* BILLING & PURCHASE HISTORY */}
              <div className="space-y-4">
                  {/* Current Active Plan Card */}
                  <div className="p-4 rounded-2xl bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-white border border-amber-200 shadow-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-500 to-amber-600 text-white flex items-center justify-center font-bold shadow-xs shrink-0">
                        <Crown className="w-5 h-5 text-amber-100" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <h4 className="font-bold text-slate-900 text-sm">
                            {(userSub || subscriptionInfo)?.plan_name ||
                              (loadingBilling ? 'Đang kiểm tra gói cước...' : 'Gói Trải Nghiệm Miễn Phí')}
                          </h4>
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                            {(userSub || subscriptionInfo)?.status === 'active'
                              ? 'Đang hiệu lực'
                              : loadingBilling
                              ? 'Đang tải'
                              : 'Miễn phí'}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          {(userSub || subscriptionInfo)?.expires_at
                            ? `Hạn dùng đến: ${(userSub || subscriptionInfo)?.expires_at?.slice(0, 10)}`
                            : loadingBilling
                            ? 'Đang đồng bộ hạn mức gói...'
                            : 'Mặc định 3 giáo trình lưu trữ'}
                        </p>
                      </div>
                    </div>

                    {onOpenPricingModal && (
                      <button
                        type="button"
                        data-testid="billing-open-pricing-btn"
                        onClick={() => {
                          setShowProfileModal(false);
                          onOpenPricingModal();
                        }}
                        className="px-3.5 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white font-bold text-xs shadow-xs transition-all hover:scale-[1.02] shrink-0"
                      >
                        Nâng cấp / Gia hạn gói
                      </button>
                    )}
                  </div>

                  {/* Quotas Progress */}
                  {(userSub || subscriptionInfo)?.quotas && (() => {
                    const activeQuotas = (userSub || subscriptionInfo)?.quotas;
                    return (
                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                        <span className="text-[11px] font-bold text-slate-500 block">Giáo trình đã nạp</span>
                        <div className="text-base font-black text-slate-900">
                          {activeQuotas.documents_used} / {activeQuotas.max_documents >= 999999 ? '∞' : activeQuotas.max_documents} file
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                        <span className="text-[11px] font-bold text-slate-500 block">Câu hỏi AI tháng này</span>
                        <div className="text-base font-black text-slate-900">
                          {activeQuotas.questions_used_month} / {activeQuotas.max_questions_month >= 999999 ? '∞' : activeQuotas.max_questions_month} câu
                        </div>
                      </div>
                    </div>
                    );
                  })()}

                  {/* Personal AI Token Quota Strip inside Billing Modal */}
                  {subscriptionInfo?.token_quota && (() => {
                    const tq = subscriptionInfo.token_quota;
                    const used = Math.max(0, tq.effectiveUsed || 0);
                    const limit = Math.max(0, tq.effectiveLimit || 0);
                    const isUnlimitedToken = limit >= 999_999_999;
                    const remaining = Math.max(0, tq.remainingTokens ?? (limit - used));
                    const pct = isUnlimitedToken ? 0 : limit > 0 ? Math.min(100, Math.round((used / limit) * 1000) / 10) : 0;
                    const barWidth = isUnlimitedToken ? 0 : used > 0 ? Math.max(3, pct) : 0;
                    return (
                      <div className="p-3.5 rounded-xl bg-white border border-slate-200/90 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-bold text-slate-800">Lượt Token AI Cá Nhân</span>
                          <span className="font-bold text-amber-700 tabular-nums">
                            {isUnlimitedToken ? 'Vô hạn token' : `Còn lại: ${remaining.toLocaleString('vi-VN')} token`}
                          </span>
                        </div>
                        <div className="h-2.5 w-full rounded-full bg-slate-100 border border-slate-200/80 overflow-hidden p-0.5">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-rose-600 transition-all duration-500"
                            style={{ width: `${barWidth}%` }}
                          />
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
                          <span>
                            Đã dùng <strong className="text-slate-800">{used.toLocaleString('vi-VN')}</strong> /{' '}
                            {isUnlimitedToken ? 'Vô hạn' : `${limit.toLocaleString('vi-VN')} token`}
                          </span>
                          <span className="font-bold text-slate-700">{pct}%</span>
                        </div>
                      </div>
                    );
                  })()}

                  {/* Orders History List */}
                  <div className="space-y-3">
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                      <div>
                        <h4 className="font-bold text-slate-900 text-xs">Lịch Sử Giao Dịch Gói Cước</h4>
                        <p className="text-[11px] text-slate-500">Chỉ hiển thị các đơn hàng thanh toán được tạo bởi tài khoản của bạn</p>
                      </div>
                      <span className="text-[11px] text-slate-400 font-mono">
                        {loadingBilling ? 'Đang tải...' : `${userOrders.length} giao dịch`}
                      </span>
                    </div>

                    {/* Bộ lọc trạng thái đơn hàng - luôn hiển thị để dễ thao tác */}
                    <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl w-fit text-xs">
                      <button
                        type="button"
                        data-testid="billing-filter-all-btn"
                        onClick={() => setOrderFilterTab('all')}
                        className={`px-3 py-1 rounded-lg font-bold transition-all ${
                          orderFilterTab === 'all'
                            ? 'bg-white text-slate-900 shadow-2xs'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        Tất cả ({userOrders.length})
                      </button>
                      <button
                        type="button"
                        data-testid="billing-filter-completed-btn"
                        onClick={() => setOrderFilterTab('completed')}
                        className={`px-3 py-1 rounded-lg font-bold transition-all flex items-center gap-1 ${
                          orderFilterTab === 'completed'
                            ? 'bg-emerald-600 text-white shadow-2xs'
                            : 'text-emerald-700 hover:bg-emerald-50'
                        }`}
                      >
                        <Check className="w-3 h-3" />
                        <span>Thành công ({userOrders.filter((o) => o.status === 'COMPLETED').length})</span>
                      </button>
                      <button
                        type="button"
                        data-testid="billing-filter-expired-btn"
                        onClick={() => setOrderFilterTab('expired')}
                        className={`px-3 py-1 rounded-lg font-bold transition-all ${
                          orderFilterTab === 'expired'
                            ? 'bg-amber-600 text-white shadow-2xs'
                            : 'text-amber-800 hover:bg-amber-50'
                        }`}
                      >
                        Hết hạn / Đang chờ ({userOrders.filter((o) => o.status !== 'COMPLETED').length})
                      </button>
                    </div>

                    {loadingBilling ? (
                      <div className="py-8 text-center text-slate-400 text-xs flex items-center justify-center gap-2">
                        <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#008689]" />
                        <span>Đang tải lịch sử thanh toán...</span>
                      </div>
                    ) : userOrders.length === 0 ? (
                      <div className="py-8 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200 p-4 space-y-2">
                        <ShoppingBag className="w-6 h-6 text-slate-300 mx-auto" />
                        <p className="text-xs text-slate-500">
                          Bạn chưa phát sinh giao dịch thanh toán nào.
                        </p>
                        {onOpenPricingModal && (
                          <button
                            type="button"
                            data-testid="billing-empty-open-pricing-btn"
                            onClick={() => {
                              setShowProfileModal(false);
                              onOpenPricingModal();
                            }}
                            className="text-xs font-bold text-[#008689] hover:underline"
                          >
                            Xem các gói cước PRO ưu đãi chỉ từ 2.000đ →
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
                        <table className="w-full text-left text-xs min-w-[500px]">
                          <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                            <tr>
                              <th className="py-2.5 px-3">Mã Đơn</th>
                              <th className="py-2.5 px-3">Gói Cước</th>
                              <th className="py-2.5 px-3">Số Tiền</th>
                              <th className="py-2.5 px-3">Ngày Mua</th>
                              <th className="py-2.5 px-3">Trạng Thái</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {userOrders
                              .filter((ord: any) => {
                                if (orderFilterTab === 'completed') return ord.status === 'COMPLETED';
                                if (orderFilterTab === 'expired') return ord.status !== 'COMPLETED';
                                return true;
                              })
                              .map((ord: any) => (
                              <tr key={ord.id} className="hover:bg-slate-50">
                                <td className="py-2.5 px-3 font-mono font-bold text-slate-800">
                                  #{ord.order_code}
                                </td>
                                <td className="py-2.5 px-3 font-semibold text-slate-900">
                                  {ord.plan_name}
                                </td>
                                <td className="py-2.5 px-3 font-mono font-bold text-amber-600">
                                  {ord.amount_vnd?.toLocaleString('vi-VN')}đ
                                </td>
                                <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">
                                  {ord.created_at?.slice(0, 16)}
                                </td>
                                <td className="py-2.5 px-3">
                                  <span
                                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                      ord.status === 'COMPLETED'
                                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                        : ord.status === 'PENDING'
                                        ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                        : 'bg-slate-100 text-slate-600'
                                    }`}
                                  >
                                    {ord.status === 'COMPLETED'
                                      ? 'Thành công'
                                      : ord.status === 'PENDING'
                                      ? 'Chờ thanh toán'
                                      : ord.status}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </div>
            </div>

            {/* Modal Footer */}
            <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50/80 flex items-center justify-between shrink-0">
              <span className="text-[11px] text-slate-400">
                QuizGen AI • Bản quyền học thuật UTH
              </span>
              <button
                type="button"
                data-testid="sidebar-account-footer-close-btn"
                onClick={() => setShowProfileModal(false)}
                className="px-4 py-2 rounded-xl bg-slate-200 hover:bg-slate-300 text-slate-700 font-bold text-xs cursor-pointer transition-colors"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default Sidebar;
