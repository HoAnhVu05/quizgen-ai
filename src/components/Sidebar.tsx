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
  Pencil,
  UserCog,
  X,
  CreditCard,
  Crown,
  Clock,
  Check,
  RefreshCw,
  ShoppingBag,
  Building2,
  Phone,
  BookOpen,
  GraduationCap,
  MapPin,
  Mail,
  RotateCw,
  FileText,
  User,
  Hash,
  Briefcase,
  Sparkle,
  Palette,
  MessageSquare,
  ChevronDown,
  ChevronRight,
  Zap,
  Gauge,
  LifeBuoy,
  Camera,
  Upload,
  Trash2,
  Laptop,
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
}) => {
  const { currentTheme, activeThemeId } = useTheme();
  const activeRole: UserRole = currentUser?.role || 'lecturer';
  const isSystemAdmin = activeRole === 'admin';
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
  const [profileModalTab, setProfileModalTab] = useState<'profile' | 'billing'>('profile');
  const [draftName, setDraftName] = useState('');
  const [draftTitle, setDraftTitle] = useState('');
  const [draftStaffId, setDraftStaffId] = useState('');
  const [draftPosition, setDraftPosition] = useState('');
  const [draftUniv, setDraftUniv] = useState('');
  const [draftFaculty, setDraftFaculty] = useState('');
  const [draftDept, setDraftDept] = useState('');
  const [draftPhone, setDraftPhone] = useState('');
  const [draftOffice, setDraftOffice] = useState('');
  const [draftSubjects, setDraftSubjects] = useState('');
  const [draftResearch, setDraftResearch] = useState('');
  const [draftBio, setDraftBio] = useState('');
  const [draftAvatarUrl, setDraftAvatarUrl] = useState('');
  const [userOrders, setUserOrders] = useState<any[]>([]);
  const [orderFilterTab, setOrderFilterTab] = useState<'all' | 'completed' | 'expired'>('all');
  const [userSub, setUserSub] = useState<any>(null);
  const [loadingBilling, setLoadingBilling] = useState(false);
  const [isRevokingSessions, setIsRevokingSessions] = useState(false);
  const [isWorkflowExpanded, setIsWorkflowExpanded] = useState<boolean>(true);
  const avatarFileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handleCloseModals = () => setShowProfileModal(false);
    window.addEventListener('quanta:close-global-modals', handleCloseModals);
    return () => window.removeEventListener('quanta:close-global-modals', handleCloseModals);
  }, []);

  const handleRevokeOtherSessions = async () => {
    if (
      !window.confirm(
        'Xác nhận đăng xuất khỏi tất cả các thiết bị khác?\n\nPhiên làm việc trên thiết bị hiện tại sẽ tiếp tục được duy trì, toàn bộ phiên đăng nhập trên các máy tính hoặc thiết bị khác sẽ bị thu hồi ngay lập tức.'
      )
    ) {
      return;
    }
    setIsRevokingSessions(true);
    try {
      const res = await apiClient.revokeOtherSessions();
      alert(res.message || 'Đã đăng xuất thành công khỏi tất cả các thiết bị khác.');
    } catch (err: any) {
      alert(err.message || 'Không thể đăng xuất các thiết bị khác.');
    } finally {
      setIsRevokingSessions(false);
    }
  };

  const handleAvatarFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      alert('Vui lòng chọn tệp hình ảnh hợp lệ (PNG, JPG, WEBP).');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      alert('Kích thước ảnh tối đa là 5MB.');
      return;
    }

    const reader = new FileReader();
    reader.onload = (event) => {
      const rawDataUrl = event.target?.result as string;
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        const maxDim = 400;
        let w = img.width;
        let h = img.height;
        if (w > maxDim || h > maxDim) {
          if (w > h) {
            h = Math.round((h * maxDim) / w);
            w = maxDim;
          } else {
            w = Math.round((w * maxDim) / h);
            h = maxDim;
          }
        }
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.drawImage(img, 0, 0, w, h);
          const optimized = canvas.toDataURL('image/jpeg', 0.88);
          setDraftAvatarUrl(optimized);
        }
      };
      img.src = rawDataUrl;
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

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
    if (showProfileModal && profileModalTab === 'billing' && currentUser?.id) {
      void loadBillingData(currentUser.id, currentUser.email);
    }
  }, [showProfileModal, profileModalTab, currentUser?.id, currentUser?.email]);

  const openProfileEditor = async (tab: 'profile' | 'billing' = 'profile') => {
    if (!currentUser) return;
    onCloseMobile?.();
    setDraftName(currentUser.fullName || '');
    setDraftTitle(currentUser.academicTitle || '');
    setDraftStaffId(currentUser.staffId || '');
    setDraftPosition(currentUser.academicPosition || '');
    setDraftUniv(currentUser.university || '');
    setDraftFaculty(currentUser.faculty || '');
    setDraftDept(currentUser.department || '');
    setDraftPhone(currentUser.phoneNumber || '');
    setDraftOffice(currentUser.officeRoom || '');
    setDraftSubjects(currentUser.primarySubjects || '');
    setDraftResearch(currentUser.researchInterests || '');
    setDraftBio(currentUser.bio || '');
    setDraftAvatarUrl(currentUser.avatarUrl || '');
    if (subscriptionInfo && !userSub) {
      setUserSub(subscriptionInfo);
    }
    setProfileModalTab(tab);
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
          adminSubTab: 'users',
          label: 'Người dùng & Phân quyền',
          icon: Users,
        },
        {
          id: 'admin_portal',
          adminSubTab: 'payments',
          label: 'Gói cước & Doanh thu',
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

  useEffect(() => {
    if (isSystemAdmin && currentScreen !== 'admin_portal') {
      onNavigate('admin_portal');
    } else if (!isSystemAdmin && currentScreen === 'admin_portal') {
      onNavigate('dashboard');
    }
  }, [isSystemAdmin, currentScreen, onNavigate]);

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
        <img
          src="/logo.jpg"
          alt="QuizGen AI Logo"
          className="w-9 h-9 rounded-xl shadow-xs object-cover border border-[#008689]/20 shrink-0"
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
            {isSystemAdmin ? 'Quản trị Hệ thống' : 'Trợ lý Đề thi Giảng viên'}
          </p>
        </div>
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
        {isSystemAdmin ? (
          filteredNavItems.map((item) => {
            const Icon = item.icon;
            const isActive = currentScreen === 'admin_portal' && adminTab === item.adminSubTab;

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
                void openProfileEditor('profile');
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
                {currentUser?.department || (isSystemAdmin ? 'Quản trị hệ thống' : 'Khoa Công nghệ thông tin')}
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-0.5 shrink-0">
            {currentUser && !isSystemAdmin && (
              <>
                <button
                  type="button"
                  data-testid="sidebar-billing-btn"
                  onClick={() => {
                    onCloseMobile?.();
                    void openProfileEditor('billing');
                  }}
                  title="Xem gói cước & lịch sử mua"
                  className="text-slate-400 hover:text-amber-600 transition-colors p-1.5 rounded-lg hover:bg-amber-50 cursor-pointer"
                >
                  <Crown className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  data-testid="sidebar-profile-btn"
                  onClick={() => {
                    onCloseMobile?.();
                    if (onOpenProfileModal) {
                      onOpenProfileModal();
                    } else {
                      void openProfileEditor('profile');
                    }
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
                avatarUrl={draftAvatarUrl || currentUser?.avatarUrl}
                name={displayName}
                email={currentUser?.email}
                size="md"
                rounded="rounded-xl"
                className="shrink-0"
              />
              <div className="min-w-0">
                <h3 className="text-sm sm:text-base font-bold text-slate-900 truncate">
                  Tài Khoản Giảng Viên &amp; Gói Cước
                </h3>
                <p className="text-[11px] text-slate-500 font-mono truncate">{currentUser?.email}</p>
              </div>
            </div>
            <button
              type="button"
              data-testid="sidebar-account-close-btn"
              onClick={() => setShowProfileModal(false)}
              className="w-9 h-9 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-900 flex items-center justify-center transition-colors shrink-0 cursor-pointer ml-2 shadow-2xs"
              title="Đóng cửa sổ"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

            {/* Modal Internal Tabs */}
            <div className="flex items-center gap-1 px-5 pt-2 border-b border-slate-200 bg-slate-50/40">
              <button
                type="button"
                data-testid="sidebar-modal-profile-tab"
                onClick={() => setProfileModalTab('profile')}
                className={`flex items-center gap-1.5 px-3 py-2 text-xs font-bold border-b-2 transition-all ${
                  profileModalTab === 'profile'
                    ? 'border-[#008689] text-[#008689] bg-white rounded-t-lg'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                <Pencil className="w-3.5 h-3.5" />
                <span>Hồ Sơ Học Thuật</span>
              </button>

              <button
                type="button"
                data-testid="sidebar-modal-billing-tab"
                onClick={() => setProfileModalTab('billing')}
                className={`flex items-center gap-1.5 px-3 py-2 text-xs font-bold border-b-2 transition-all ${
                  profileModalTab === 'billing'
                    ? 'border-amber-500 text-amber-700 bg-white rounded-t-lg'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                <Crown className="w-3.5 h-3.5 text-amber-500" />
                <span>Lịch Sử Mua Gói &amp; Thanh Toán</span>
                {userOrders.length > 0 && (
                  <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-amber-100 text-amber-800 font-bold">
                    {userOrders.length}
                  </span>
                )}
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-5 overflow-y-auto flex-1 space-y-4">
              {/* TAB 1: ACADEMIC PROFILE */}
              {profileModalTab === 'profile' && onUpdateProfile && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!draftName.trim()) return;
                    onUpdateProfile({
                      avatarUrl: draftAvatarUrl,
                      fullName: draftName.trim(),
                      academicTitle: draftTitle,
                      staffId: draftStaffId.trim(),
                      academicPosition: draftPosition.trim(),
                      university: draftUniv.trim(),
                      faculty: draftFaculty.trim(),
                      department: draftDept.trim(),
                      phoneNumber: draftPhone.trim(),
                      officeRoom: draftOffice.trim(),
                      primarySubjects: draftSubjects.trim(),
                      researchInterests: draftResearch.trim(),
                      bio: draftBio.trim(),
                    });
                    setShowProfileModal(false);
                  }}
                  className="space-y-4"
                >
                  {/* Nhóm 0: Ảnh đại diện & Nhận diện Học thuật Toàn Hệ Thống */}
                  <div className="p-4 rounded-2xl bg-gradient-to-r from-teal-500/10 via-sky-500/5 to-white border border-teal-200/80 flex flex-col sm:flex-row items-center gap-4">
                    <div className="relative group shrink-0">
                      <UserAvatar
                        avatarUrl={draftAvatarUrl || currentUser?.avatarUrl}
                        name={draftName || currentUser?.fullName || ''}
                        email={currentUser?.email}
                        size="xl"
                        className="w-18 h-18 text-xl ring-4 ring-white shadow-md rounded-2xl"
                      />
                      <button
                        type="button"
                        data-testid="sidebar-profile-avatar-cam-btn"
                        onClick={() => avatarFileInputRef.current?.click()}
                        className="absolute -bottom-1 -right-1 p-1.5 rounded-xl bg-[#008689] text-white shadow-md hover:bg-[#006d70] transition-transform hover:scale-110 cursor-pointer"
                        title="Tải ảnh chân dung mới"
                      >
                        <Camera className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="space-y-1.5 text-center sm:text-left flex-1 min-w-0">
                      <div className="flex items-center justify-center sm:justify-start gap-2">
                        <span className="text-xs font-bold text-slate-800">Ảnh đại diện Giảng viên</span>
                        {draftAvatarUrl ? (
                          <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                            Đã tải ảnh lên
                          </span>
                        ) : (
                          <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                            Ảnh mặc định theo tên
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500">
                        Ảnh đại diện này sẽ tự động đồng bộ 100% trên Diễn đàn học thuật, Nhóm Q-Group, Tin nhắn và Toàn bộ hệ thống.
                      </p>
                      <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2 pt-1">
                        <input
                          data-testid="sidebar-profile-avatar-file-input"
                          ref={avatarFileInputRef}
                          type="file"
                          accept="image/*"
                          onChange={handleAvatarFileSelect}
                          className="hidden"
                        />
                        <button
                          type="button"
                          data-testid="sidebar-profile-avatar-upload-btn"
                          onClick={() => avatarFileInputRef.current?.click()}
                          className="px-3 py-1.5 rounded-xl bg-white border border-[#008689] text-[#008689] hover:bg-teal-50 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
                        >
                          <Upload className="w-3.5 h-3.5" />
                          <span>Tải ảnh từ máy</span>
                        </button>
                        {draftAvatarUrl && (
                          <button
                            type="button"
                            data-testid="sidebar-profile-avatar-reset-btn"
                            onClick={() => setDraftAvatarUrl('')}
                            className="px-3 py-1.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-600 hover:bg-rose-100 text-xs font-semibold flex items-center gap-1 transition-colors cursor-pointer"
                          >
                            <Trash2 className="w-3 h-3" />
                            <span>Xóa / Dùng mặc định</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Nhóm 1: Học hàm / Học vị & Định danh */}
                  <div className="p-3.5 rounded-xl bg-slate-50/80 border border-slate-200/80 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <GraduationCap className="w-4 h-4 text-[#008689]" />
                      <span>1. Học hàm / Học vị &amp; Định danh</span>
                    </div>

                    <div className="space-y-1.5">
                      <label className="block text-[11px] font-semibold text-slate-600">Học hàm / Học vị</label>
                      <div className="grid grid-cols-4 sm:grid-cols-7 gap-1.5">
                        {[
                          { value: '', label: 'Không' },
                          { value: 'CN.', label: 'CN.' },
                          { value: 'KS.', label: 'KS.' },
                          { value: 'ThS.', label: 'ThS.' },
                          { value: 'TS.', label: 'TS.' },
                          { value: 'PGS. TS.', label: 'PGS. TS.' },
                          { value: 'GS. TS.', label: 'GS. TS.' },
                        ].map((item, idx) => (
                          <button
                            key={item.label}
                            type="button"
                            data-testid={`sidebar-profile-title-btn-${idx}`}
                            onClick={() => setDraftTitle(item.value)}
                            className={`py-1.5 px-2 rounded-lg text-xs font-bold border transition-colors ${
                              draftTitle === item.value
                                ? 'bg-[#008689] text-white border-[#008689] shadow-2xs'
                                : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            {item.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <div className="flex items-center justify-between">
                          <label className="text-[11px] font-semibold text-slate-600">Họ và tên (*)</label>
                          <button
                            type="button"
                            data-testid="sidebar-profile-reverse-name-btn"
                            onClick={() => {
                              const parts = draftName.trim().split(/\s+/);
                              if (parts.length > 1) setDraftName(parts.reverse().join(' '));
                            }}
                            className="text-[10px] font-semibold text-[#008689] hover:underline flex items-center gap-0.5"
                          >
                            <RotateCw className="w-2.5 h-2.5" />
                            <span>Đảo ngược tên</span>
                          </button>
                        </div>
                        <input
                          data-testid="sidebar-profile-name-input"
                          type="text"
                          value={draftName}
                          onChange={(e) => setDraftName(e.target.value)}
                          placeholder="VD: Nguyễn Văn An"
                          className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs font-semibold text-slate-900 outline-none"
                          required
                        />
                      </div>

                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Mã số Giảng viên / Cán bộ</label>
                        <div className="relative">
                          <Hash className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                          <input
                            data-testid="sidebar-profile-staffid-input"
                            type="text"
                            value={draftStaffId}
                            onChange={(e) => setDraftStaffId(e.target.value)}
                            placeholder="VD: GV2024-001"
                            className="w-full pl-8 pr-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs font-mono text-slate-900 outline-none"
                          />
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1">
                      <label className="block text-[11px] font-semibold text-slate-600">Chức vụ / Vị trí công tác</label>
                      <div className="relative">
                        <Briefcase className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                        <input
                          data-testid="sidebar-profile-position-input"
                          type="text"
                          value={draftPosition}
                          onChange={(e) => setDraftPosition(e.target.value)}
                          placeholder="VD: Giảng viên chính, Trưởng Bộ môn, Nghiên cứu viên..."
                          className="w-full pl-8 pr-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                        />
                      </div>
                    </div>
                  </div>

                  {/* Nhóm 2: Đơn vị Công tác & Nơi làm việc */}
                  <div className="p-3.5 rounded-xl bg-slate-50/80 border border-slate-200/80 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <Building2 className="w-4 h-4 text-[#008689]" />
                      <span>2. Cơ sở đào tạo &amp; Đơn vị trực thuộc</span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Trường Đại học / Học viện</label>
                        <input
                          data-testid="sidebar-profile-univ-input"
                          type="text"
                          value={draftUniv}
                          onChange={(e) => setDraftUniv(e.target.value)}
                          placeholder="VD: Trường ĐH Giao thông Vận tải TP.HCM"
                          className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                        />
                      </div>

                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Khoa / Viện</label>
                        <input
                          data-testid="sidebar-profile-faculty-input"
                          type="text"
                          value={draftFaculty}
                          onChange={(e) => setDraftFaculty(e.target.value)}
                          placeholder="VD: Khoa Công nghệ Thông tin"
                          className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Bộ môn / Chuyên ngành</label>
                        <input
                          data-testid="sidebar-profile-dept-input"
                          type="text"
                          value={draftDept}
                          onChange={(e) => setDraftDept(e.target.value)}
                          placeholder="VD: Bộ môn Kỹ thuật Phần mềm & AI"
                          className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                        />
                      </div>

                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Phòng làm việc / Lab</label>
                        <div className="relative">
                          <MapPin className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                          <input
                            data-testid="sidebar-profile-office-input"
                            type="text"
                            value={draftOffice}
                            onChange={(e) => setDraftOffice(e.target.value)}
                            placeholder="VD: P. A2-304, Lab AI & Data"
                            className="w-full pl-8 pr-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                          />
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Nhóm 3: Chuyên môn Giảng dạy & Nghiên cứu */}
                  <div className="p-3.5 rounded-xl bg-slate-50/80 border border-slate-200/80 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <BookOpen className="w-4 h-4 text-[#008689]" />
                      <span>3. Chuyên môn &amp; Hướng nghiên cứu</span>
                    </div>

                    <div className="space-y-1">
                      <label className="block text-[11px] font-semibold text-slate-600">Môn học / Học phần phụ trách chính</label>
                      <input
                        data-testid="sidebar-profile-subjects-input"
                        type="text"
                        value={draftSubjects}
                        onChange={(e) => setDraftSubjects(e.target.value)}
                        placeholder="VD: Trí tuệ Nhân tạo, Học máy, Cấu trúc Dữ liệu & Giải thuật..."
                        className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                      />
                    </div>

                    <div className="space-y-1">
                      <label className="block text-[11px] font-semibold text-slate-600">Hướng nghiên cứu chuyên sâu</label>
                      <input
                        data-testid="sidebar-profile-research-input"
                        type="text"
                        value={draftResearch}
                        onChange={(e) => setDraftResearch(e.target.value)}
                        placeholder="VD: Xử lý ngôn ngữ tự nhiên (NLP), Large Language Models trong giáo dục..."
                        className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none"
                      />
                    </div>
                  </div>

                  {/* Nhóm 4: Thông tin Liên hệ & Giới thiệu */}
                  <div className="p-3.5 rounded-xl bg-slate-50/80 border border-slate-200/80 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <Phone className="w-4 h-4 text-[#008689]" />
                      <span>4. Liên hệ &amp; Giới thiệu học thuật</span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Số điện thoại liên hệ</label>
                        <div className="relative">
                          <Phone className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                          <input
                            data-testid="sidebar-profile-phone-input"
                            type="tel"
                            value={draftPhone}
                            onChange={(e) => setDraftPhone(e.target.value)}
                            placeholder="VD: 0912 345 678"
                            className="w-full pl-8 pr-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs font-mono text-slate-900 outline-none"
                          />
                        </div>
                      </div>

                      <div className="space-y-1">
                        <label className="block text-[11px] font-semibold text-slate-600">Email học thuật</label>
                        <div className="relative">
                          <Mail className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                          <input
                            data-testid="sidebar-profile-email-input"
                            type="email"
                            value={currentUser?.email || ''}
                            disabled
                            className="w-full pl-8 pr-3 py-2 rounded-xl bg-slate-100 border border-slate-200 text-xs font-mono text-slate-500 cursor-not-allowed outline-none"
                          />
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1">
                      <label className="block text-[11px] font-semibold text-slate-600">Tiểu sử / Giới thiệu học thuật ngắn</label>
                      <textarea
                        data-testid="sidebar-profile-bio-input"
                        rows={2}
                        value={draftBio}
                        onChange={(e) => setDraftBio(e.target.value)}
                        placeholder="VD: Giảng viên có hơn 8 năm nghiên cứu và giảng dạy chuyên ngành Kỹ thuật Phần mềm và Trí tuệ Nhân tạo..."
                        className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs text-slate-900 outline-none resize-none"
                      />
                    </div>

                    {/* Security & Remote Session Management */}
                    <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Laptop className="w-4 h-4 text-indigo-600" />
                          <span className="text-xs font-bold text-slate-800">Bảo mật &amp; Quản lý phiên đăng nhập</span>
                        </div>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200 flex items-center gap-1">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                          Phiên này an toàn
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 leading-relaxed">
                        Nếu Thầy/Cô quên đăng xuất tại máy tính phòng thi, thư viện hoặc thiết bị công cộng, hãy bấm nút bên dưới để thu hồi quyền truy cập từ xa.
                      </p>
                      <div className="pt-1 flex items-center justify-between border-t border-slate-200/60">
                        <span className="text-[10px] text-slate-400">
                          Phiên hiện tại vẫn duy trì
                        </span>
                        <button
                          type="button"
                          data-testid="sidebar-profile-revoke-sessions-btn"
                          onClick={handleRevokeOtherSessions}
                          disabled={isRevokingSessions}
                          className="px-3.5 py-1.5 rounded-xl text-xs font-bold bg-white hover:bg-rose-50 text-rose-700 hover:text-rose-800 border border-rose-200 hover:border-rose-300 shadow-2xs transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                        >
                          <LogOut className="w-3.5 h-3.5 text-rose-600" />
                          <span>{isRevokingSessions ? 'Đang xử lý...' : 'Đăng xuất khỏi tất cả các thiết bị khác'}</span>
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Actions Bar */}
                  <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100 sticky bottom-0 bg-white/95 backdrop-blur-xs">
                    <button
                      type="button"
                      data-testid="sidebar-profile-cancel-btn"
                      onClick={() => setShowProfileModal(false)}
                      className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
                    >
                      Hủy
                    </button>
                    <button
                      type="submit"
                      data-testid="sidebar-profile-save-btn"
                      className="px-5 py-2 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006d70] transition-colors shadow-xs flex items-center gap-1.5"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Lưu thông tin hồ sơ</span>
                    </button>
                  </div>
                </form>
              )}

              {/* TAB 2: BILLING & PURCHASE HISTORY */}
              {profileModalTab === 'billing' && (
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

                    {/* Bộ lọc trạng thái đơn hàng */}
                    {userOrders.length > 0 && (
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
                    )}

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
              )}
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
