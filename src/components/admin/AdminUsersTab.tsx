import React, { useEffect, useMemo, useState } from 'react';
import {
  Crown,
  Eye,
  Lock,
  RotateCcw,
  Search,
  Trash2,
  Unlock,
  UserPlus,
  Users,
  Download,
  Upload,
  Check,
  X,
  ShieldAlert,
  Calendar,
  Sparkles,
  Layers,
  FileCheck,
} from 'lucide-react';
import { UserProfile, UserRole } from '../../types';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminGrantPlanModal, GrantPlanPayload } from './AdminGrantPlanModal';
import { AdminResetPasswordModal, ResetPasswordPayload } from './AdminResetPasswordModal';
import {
  normalizeAllowlistedAscii,
  sanitizeStorageProfile,
  serializeSafeStorageObject,
} from '../../utils/safeStorageValue';
import { AdminImportUsersModal } from './AdminImportUsersModal';
import { AdminSoftDeleteModal } from './AdminSoftDeleteModal';
import { AdminLecturerProofModal } from './AdminLecturerProofModal';
import { exportUsersToExcel } from '../../utils/userExcelHelper';
import apiClient from '../../services/apiClient';
import { openUserProfile } from '../../utils/userProfileModalHelper';
import { UserAvatar } from '../common/UserAvatar';
import { RadialRingsCard, SemiGaugeCard, VerticalBarChartCard } from './AdminMiniCharts';
import { AdminPaginationBar } from './AdminPaginationBar';

export interface AdminUsersTabProps {
  usersList: UserProfile[];
  currentUser: UserProfile | null;
  isCurrentRootAdmin: boolean;
  isLoadingUserDetails?: boolean;
  setShowAddUserModal: (show: boolean) => void;
  handleOpenLockModal: (user: UserProfile) => void;
  handleUnlockUser: (user: UserProfile) => void;
  handleChangeRole: (user: UserProfile, newRole: UserRole) => void;
  handleDeleteUser: (user: UserProfile, reason?: string) => Promise<void> | void;
  handleRestoreUser?: (user: UserProfile) => Promise<void> | void;
  handlePermanentDeleteUser?: (user: UserProfile) => Promise<void> | void;
  handleResetPassword?: (user: UserProfile) => void;
  handleViewUserDetails: (
    user: UserProfile | string,
    initialTab?: 'overview' | 'tokens' | 'permissions' | 'documents' | 'questions' | 'exams' | 'logins' | 'audits' | 'subscriptions'
  ) => void;
  onReloadUsers?: () => void;
  onSwitchToRbac?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminUsersTab: React.FC<AdminUsersTabProps> = ({
  usersList,
  currentUser,
  isCurrentRootAdmin,
  isLoadingUserDetails = false,
  setShowAddUserModal,
  handleOpenLockModal,
  handleUnlockUser,
  handleChangeRole,
  handleDeleteUser,
  handleRestoreUser,
  handlePermanentDeleteUser,
  handleResetPassword,
  handleViewUserDetails,
  onReloadUsers,
  onSwitchToRbac,
  onShowToast,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'lecturer' | 'head_of_department' | 'student'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'pending_approval' | 'locked' | 'deleted'>('all');
  const [proofReviewUser, setProofReviewUser] = useState<UserProfile | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, roleFilter, statusFilter]);
  const [grantPlanUser, setGrantPlanUser] = useState<UserProfile | null>(null);
  const [resetPasswordUser, setResetPasswordUser] = useState<UserProfile | null>(null);
  const [softDeleteTarget, setSoftDeleteTarget] = useState<UserProfile | null>(null);
  const [isSoftDeleting, setIsSoftDeleting] = useState(false);
  const [restoringUserId, setRestoringUserId] = useState<string | null>(null);
  const [permanentDeleteTarget, setPermanentDeleteTarget] = useState<UserProfile | null>(null);
  const [isPermanentDeleting, setIsPermanentDeleting] = useState(false);

  // Multi-selection & Batch Operations
  const [selectedUserIds, setSelectedUserIds] = useState<Set<string>>(new Set());
  const [isImportModalOpen, setIsImportModalOpen] = useState(false);
  const [isBulkGrantModalOpen, setIsBulkGrantModalOpen] = useState(false);
  const [bulkGrantPlan, setBulkGrantPlan] = useState<string>('PRO_MONTH');
  const [bulkGrantDuration, setBulkGrantDuration] = useState<string>('30d');
  const [bulkGrantReason, setBulkGrantReason] = useState<string>('Đặc quyền Ban Giám hiệu cấp hàng loạt');
  const [isBulkLockModalOpen, setIsBulkLockModalOpen] = useState(false);
  const [isBulkUnlockModalOpen, setIsBulkUnlockModalOpen] = useState(false);
  const [bulkLockType, setBulkLockType] = useState<string>('temporary');
  const [bulkLockDuration, setBulkLockDuration] = useState<string>('24h');
  const [bulkLockReason, setBulkLockReason] = useState<string>('Tạm khóa hàng loạt phục vụ thanh tra kỳ thi');
  const [isProcessingBulk, setIsProcessingBulk] = useState(false);

  const handleGrantPlanSubmit = async (payload: GrantPlanPayload) => {
    try {
      const res = await apiClient.post(`/admin/users/${payload.userId}/grant-plan`, {
        plan_tier: payload.planTier,
        duration_days: payload.durationDays,
        custom_quota_exams: payload.customQuotaExams,
        custom_quota_storage_mb: payload.customQuotaStorageMb,
        reason: payload.reason,
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
      });
      const target = usersList.find((u) => u.id === payload.userId || u.email === payload.userEmail);
      if (target) {
        target.planTier = payload.planTier;
      }
      if (currentUser && (currentUser.id === payload.userId || currentUser.email.toLowerCase() === payload.userEmail.toLowerCase())) {
        const updated = sanitizeStorageProfile<UserProfile>({
          ...currentUser,
          planTier: payload.planTier.toUpperCase(),
        });
        if (updated) {
          localStorage.setItem('quizgen_user', JSON.stringify(updated));
        }
      }
      setGrantPlanUser(null);
      onShowToast?.('success', 'Cấp gói thành công', `Đã cấp thành công gói ${payload.planTier.toUpperCase()} và đồng bộ đặc quyền sang CSDL hệ thống!`);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cấp gói', err?.message || 'Không thể kết nối đến máy chủ.');
    }
  };

  const handleResetPasswordSubmit = async (payload: ResetPasswordPayload) => {
    try {
      const targetIdentifier = payload.userId || payload.userEmail;
      const res = await apiClient.post(`/admin/users/${encodeURIComponent(targetIdentifier)}/reset-password`, {
        new_password: payload.newPassword,
        revoke_other_sessions: payload.revokeOtherSessions,
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
        current_refresh_token: normalizeAllowlistedAscii(localStorage.getItem('quizgen_refresh_token')) || undefined,
      });

      // Xoá cache override mật khẩu cũ trong localStorage (nếu có) để đồng bộ tuyệt đối với auth.db
      try {
        const rawOverrides = localStorage.getItem('quizgen_password_overrides');
        if (rawOverrides && payload.userEmail) {
          const parsed = JSON.parse(rawOverrides);
          const lowerEmail = payload.userEmail.toLowerCase();
          if (parsed && typeof parsed === 'object' && lowerEmail in parsed) {
            delete parsed[lowerEmail];
            localStorage.setItem('quizgen_password_overrides', serializeSafeStorageObject(parsed));
          }
        }
      } catch {
        // ignore localStorage cleanup errors
      }

      const isSelf =
        currentUser &&
        (currentUser.id === payload.userId ||
          currentUser.email?.toLowerCase() === payload.userEmail?.toLowerCase());

      const resData = res?.data || res || {};
      const revokedCount = resData.revokedSessionsCount || 0;
      const successMsg = isSelf
        ? `Đã cập nhật mật khẩu mới cho tài khoản Quản trị viên của bạn thành công!${payload.revokeOtherSessions ? ` Đã thu hồi ${revokedCount} phiên trên các thiết bị khác.` : ''}`
        : `Đã đặt lại mật khẩu cho tài khoản ${payload.userEmail} thành công!${payload.revokeOtherSessions ? ` Đã đăng xuất tài khoản khỏi các thiết bị khác.` : ''}`;

      onShowToast?.('success', 'Đặt lại mật khẩu thành công', successMsg);

      setResetPasswordUser(null);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      const errMsg =
        err?.response?.data?.detail ||
        err?.message ||
        'Không thể đặt lại mật khẩu. Vui lòng thử lại.';
      onShowToast?.('error', 'Lỗi đặt lại mật khẩu', errMsg);
      throw new Error(errMsg);
    }
  };

  const deletedUsersCount = usersList.filter((u) => u.status === 'deleted').length;
  const pendingApprovalCount = usersList.filter(
    (u) => u.status === 'pending_approval' || u.verificationStatus === 'pending'
  ).length;
  const activeDirectoryCount = usersList.length - deletedUsersCount;

  const filteredUsers = usersList.filter((u) => {
    const matchSearch =
      (u.fullName || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.email || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.department || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchRole = roleFilter === 'all' || u.role === roleFilter;
    const userStatus = u.status || 'active';
    const matchStatus =
      statusFilter === 'deleted'
        ? userStatus === 'deleted'
        : statusFilter === 'pending_approval'
        ? userStatus === 'pending_approval' || u.verificationStatus === 'pending'
        : statusFilter === 'all'
        ? userStatus !== 'deleted'
        : userStatus === statusFilter;
    return matchSearch && matchRole && matchStatus;
  });

  const totalUserPages = Math.max(1, Math.ceil(filteredUsers.length / pageSize));
  const safeUserPage = Math.min(currentPage, totalUserPages);
  const paginatedUsers = filteredUsers.slice(
    (safeUserPage - 1) * pageSize,
    safeUserPage * pageSize
  );

  const handleConfirmSoftDelete = async (target: UserProfile, reason: string) => {
    setIsSoftDeleting(true);
    try {
      await handleDeleteUser(target, reason);
      setSoftDeleteTarget(null);
    } finally {
      setIsSoftDeleting(false);
    }
  };

  const handleTriggerRestore = async (target: UserProfile) => {
    if (!handleRestoreUser) return;
    setRestoringUserId(target.id || target.email);
    try {
      await handleRestoreUser(target);
    } finally {
      setRestoringUserId(null);
    }
  };

  const handleToggleSelectAll = () => {
    if (selectedUserIds.size === filteredUsers.length && filteredUsers.length > 0) {
      setSelectedUserIds(new Set());
    } else {
      setSelectedUserIds(new Set(filteredUsers.map((u) => u.id || u.email)));
    }
  };

  const handleToggleSelect = (uid: string) => {
    setSelectedUserIds((prev) => {
      const next = new Set(prev);
      if (next.has(uid)) {
        next.delete(uid);
      } else {
        next.add(uid);
      }
      return next;
    });
  };

  const handleExportExcel = () => {
    const listToExport = selectedUserIds.size > 0
      ? filteredUsers.filter((u) => selectedUserIds.has(u.id || u.email))
      : filteredUsers;
    exportUsersToExcel(listToExport);
  };

  const handleBulkGrantSubmit = async () => {
    if (selectedUserIds.size === 0) return;
    setIsProcessingBulk(true);
    try {
      let days = 30;
      if (bulkGrantPlan === 'FREE' || bulkGrantDuration === 'permanent') days = 0;
      else if (bulkGrantDuration === '7d') days = 7;
      else if (bulkGrantDuration === '30d') days = 30;
      else if (bulkGrantDuration === '90d') days = 90;
      else if (bulkGrantDuration === '365d') days = 365;

      const res: any = await apiClient.post('/admin/users/bulk-grant-plan', {
        user_ids: Array.from(selectedUserIds),
        plan_tier: bulkGrantPlan,
        duration_days: days,
        reason: bulkGrantReason.trim() || 'Admin cấp gói hàng loạt',
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
      });

      onShowToast?.('success', 'Cấp gói hàng loạt thành công', res?.message || `Đã cấp thành công gói ${bulkGrantPlan} cho ${selectedUserIds.size} người dùng!`);
      setSelectedUserIds(new Set());
      setIsBulkGrantModalOpen(false);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cấp gói hàng loạt', err?.detail || err?.message || 'Không thể kết nối máy chủ.');
    } finally {
      setIsProcessingBulk(false);
    }
  };

  const handleBulkLockSubmit = async () => {
    if (selectedUserIds.size === 0) return;
    setIsProcessingBulk(true);
    try {
      let lockedUntil: string | null = null;
      if (bulkLockType === 'temporary') {
        const mins =
          bulkLockDuration === '5m'
            ? 5
            : bulkLockDuration === '15m'
            ? 15
            : bulkLockDuration === '1h'
            ? 60
            : bulkLockDuration === '24h'
            ? 24 * 60
            : bulkLockDuration === '7d'
            ? 7 * 24 * 60
            : 72 * 60;
        const d = new Date(Date.now() + mins * 60 * 1000);
        lockedUntil = d.toISOString().replace('T', ' ').slice(0, 19);
      }

      const res: any = await apiClient.post('/admin/users/bulk-lock', {
        user_ids: Array.from(selectedUserIds),
        lock_type: bulkLockType,
        lock_reason: bulkLockReason.trim() || 'Tạm khóa hàng loạt bởi Quản trị viên',
        locked_until: lockedUntil,
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
      });

      onShowToast?.('success', 'Khóa hàng loạt thành công', res?.message || 'Đã khóa thành công các tài khoản được chọn!');
      setSelectedUserIds(new Set());
      setIsBulkLockModalOpen(false);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi khóa hàng loạt', err?.detail || err?.message || 'Không thể kết nối máy chủ.');
    } finally {
      setIsProcessingBulk(false);
    }
  };

  const handleBulkUnlockSubmit = async () => {
    if (selectedUserIds.size === 0) return;
    setIsProcessingBulk(true);
    try {
      const res: any = await apiClient.post('/admin/users/bulk-unlock', {
        user_ids: Array.from(selectedUserIds),
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
      });

      onShowToast?.('success', 'Mở khóa hàng loạt thành công', res?.message || `Đã mở khóa thành công ${selectedUserIds.size} tài khoản!`);
      setSelectedUserIds(new Set());
      setIsBulkUnlockModalOpen(false);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi mở khóa hàng loạt', err?.detail || err?.message || 'Không thể kết nối máy chủ.');
    } finally {
      setIsProcessingBulk(false);
    }
  };

  // Tự động làm mới danh sách khi tài khoản tạm khóa đến hạn tự động mở khóa
  useEffect(() => {
    if (!onReloadUsers) return;
    let earliestRemainingMs: number | null = null;
    const nowMs = Date.now();
    for (const u of usersList) {
      if (u.status === 'locked' && u.lockType === 'temporary' && u.lockedUntil) {
        const raw = String(u.lockedUntil).trim();
        const iso = raw.includes('T')
          ? raw.endsWith('Z') || raw.includes('+')
            ? raw
            : `${raw}Z`
          : `${raw.replace(' ', 'T')}Z`;
        const untilMs = Date.parse(iso);
        if (!isNaN(untilMs)) {
          const remaining = untilMs - nowMs;
          if (earliestRemainingMs === null || remaining < earliestRemainingMs) {
            earliestRemainingMs = remaining;
          }
        }
      }
    }
    if (earliestRemainingMs === null) return;
    const delayMs = Math.max(1500, Math.min(earliestRemainingMs + 1500, 2_147_000_000));
    const timer = window.setTimeout(() => {
      onReloadUsers();
    }, delayMs);
    return () => window.clearTimeout(timer);
  }, [usersList, onReloadUsers]);

  const userAnalytics = useMemo(() => {
    const tierCounts: Record<string, number> = { FREE: 0, PRO_MONTH: 0, PRO_YEAR: 0, ENTERPRISE: 0 };
    const roleCounts: Record<string, number> = { admin: 0, head_of_department: 0, lecturer: 0 };
    let activeCnt = 0;
    let lockedCnt = 0;
    for (const u of usersList) {
      if ((u as any).status === 'deleted') continue;
      const rawTier = String((u as any).planTier || (u as any).plan_tier || 'FREE').toUpperCase();
      const normTier = rawTier === 'PRO' || rawTier === 'STANDARD' ? 'PRO_MONTH' : rawTier in tierCounts ? rawTier : 'FREE';
      tierCounts[normTier] = (tierCounts[normTier] || 0) + 1;

      const r = u.role || 'lecturer';
      if (r in roleCounts) roleCounts[r] += 1;
      else roleCounts.lecturer += 1;

      if ((u as any).status === 'locked' || (u as any).isActive === false) lockedCnt += 1;
      else activeCnt += 1;
    }
    return { tierCounts, roleCounts, activeCnt, lockedCnt };
  }, [usersList]);

  return (
        <div className="space-y-5">
          {/* Ultra-Clean Minimal Header Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
                <Users className="w-[18px] h-[18px]" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                    Người dùng &amp; Phân quyền
                  </h3>
                  <span className="text-xs font-semibold text-slate-400">
                    • {activeDirectoryCount} tài khoản{deletedUsersCount > 0 ? ` (${deletedUsersCount} trong Thùng rác)` : ''}
                  </span>
                </div>
                <p className="text-[11px] text-slate-500">
                  Quản lý danh bạ, vai trò RBAC, gói cước và quyền truy cập hệ thống
                </p>
              </div>
            </div>

            {/* Compact Icon-First Utility Group + Primary CTA */}
            <div className="flex items-center gap-2 shrink-0">
              <div className="inline-flex items-center bg-white border border-slate-200/90 rounded-xl p-1 gap-0.5 shadow-sm">
                {onSwitchToRbac && (
                  <button
                    type="button"
                    data-testid="admin-users-rbac-btn"
                    onClick={onSwitchToRbac}
                    title="Ma trận phân quyền RBAC"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50/70 transition-colors cursor-pointer"
                  >
                    <Layers className="w-4 h-4" />
                  </button>
                )}
                <button
                  type="button"
                  data-testid="admin-users-import-btn"
                  onClick={() => setIsImportModalOpen(true)}
                  title="Nạp danh sách từ file Excel"
                  className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50/70 transition-colors cursor-pointer"
                >
                  <Upload className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  data-testid="admin-users-export-btn"
                  onClick={handleExportExcel}
                  title={`Xuất danh sách Excel${selectedUserIds.size > 0 ? ` (${selectedUserIds.size} đã chọn)` : ''}`}
                  className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-emerald-600 hover:bg-emerald-50/70 transition-colors cursor-pointer relative"
                >
                  <Download className="w-4 h-4" />
                  {selectedUserIds.size > 0 && (
                    <span className="absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-emerald-600 text-white text-[9px] font-bold flex items-center justify-center">
                      {selectedUserIds.size}
                    </span>
                  )}
                </button>
              </div>

              <button
                type="button"
                data-testid="admin-users-add-btn"
                onClick={() => setShowAddUserModal(true)}
                title="Thêm tài khoản mới"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#008689] hover:bg-[#007073] text-white font-bold text-xs rounded-xl transition-all shadow-sm cursor-pointer"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Thêm mới</span>
              </button>
            </div>
          </div>

          {/* Diverse Real-Data User Analytics (Stacked Segment + Semi-Gauge + Lollipop) */}
          {(() => {
            const directoryTotal = userAnalytics.activeCnt + userAnalytics.lockedCnt;
            const activePct = directoryTotal > 0 ? Math.round((userAnalytics.activeCnt / directoryTotal) * 100) : 0;
            const paidCnt =
              userAnalytics.tierCounts.PRO_MONTH +
              userAnalytics.tierCounts.PRO_YEAR +
              userAnalytics.tierCounts.ENTERPRISE;
            return (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
                <VerticalBarChartCard
                  title="Phân Bổ Theo Gói Cước"
                  subtitle="Tỷ trọng tài khoản thực tế trong auth.db"
                  data={[
                    { label: 'FREE', value: userAnalytics.tierCounts.FREE, color: '#94a3b8' },
                    { label: 'PRO Tháng', value: userAnalytics.tierCounts.PRO_MONTH, color: '#008689' },
                    { label: 'PRO Năm', value: userAnalytics.tierCounts.PRO_YEAR, color: '#f59e0b' },
                    { label: 'Enterprise', value: userAnalytics.tierCounts.ENTERPRISE, color: '#6366f1' },
                  ]}
                  valueFormatter={(v) => `${v} TK`}
                />
                <SemiGaugeCard
                  title="Sức Khỏe Tài Khoản"
                  subtitle="Tỷ lệ tài khoản đang hoạt động & trả phí"
                  percent={activePct}
                  displayValue={`${activePct}%`}
                  displaySub={`${userAnalytics.activeCnt}/${directoryTotal} hoạt động`}
                  color="#10b981"
                  footerStats={[
                    { label: 'Gói trả phí', value: `${paidCnt} TK`, tone: 'text-[#008689]' },
                    { label: 'Đang bị khóa', value: `${userAnalytics.lockedCnt} TK`, tone: userAnalytics.lockedCnt > 0 ? 'text-rose-600' : 'text-slate-600' },
                  ]}
                />
                <RadialRingsCard
                  title="Cơ Cấu Vai Trò Hệ Thống"
                  subtitle="Phân quyền thực tế theo chức danh"
                  centerLabel="Tài khoản"
                  data={[
                    { label: 'Giảng viên', value: userAnalytics.roleCounts.lecturer, color: '#008689' },
                    { label: 'Trưởng bộ môn', value: userAnalytics.roleCounts.head_of_department, color: '#6366f1' },
                    { label: 'Quản trị viên', value: userAnalytics.roleCounts.admin, color: '#dc2626' },
                  ]}
                  valueFormatter={(v) => `${v}`}
                />
              </div>
            );
          })()}

          {/* Sleek Border-Light Directory Card */}
          <div className="bg-white border border-slate-200/80 rounded-2xl shadow-sm overflow-hidden">
            {/* Minimal Single-Row Filter Bar */}
            <div className="px-4 py-3 border-b border-slate-100 flex flex-col xl:flex-row xl:items-center justify-between gap-2">
              {/* Left: Search Input */}
              <div className="relative w-full xl:w-52 2xl:w-64 shrink-0">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  data-testid="admin-users-search-input"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Tìm tên, email, khoa..."
                  className="w-full bg-slate-50/80 border border-slate-200/80 rounded-xl pl-9 pr-7 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-all"
                />
                {searchQuery && (
                  <button
                    type="button"
                    data-testid="admin-users-search-clear-btn"
                    onClick={() => setSearchQuery('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                    title="Xóa từ khóa"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              {/* Right: Subtle Role Filter + Status Filter */}
              <div className="flex items-center gap-1.5 flex-wrap xl:flex-nowrap overflow-x-auto">
                <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl shrink-0">
                  {[
                    { id: 'all', label: 'Tất cả' },
                    { id: 'lecturer', label: 'Giảng viên' },
                    { id: 'head_of_department', label: 'Trưởng BM' },
                    { id: 'student', label: 'HS / SV' },
                    { id: 'admin', label: 'Admin' },
                  ].map((pill) => {
                    const active = roleFilter === pill.id;
                    return (
                      <button
                        key={pill.id}
                        type="button"
                        data-testid={`admin-users-role-${pill.id}-btn`}
                        onClick={() => setRoleFilter(pill.id as any)}
                        className={`px-2 py-1 rounded-lg text-[11px] font-semibold whitespace-nowrap transition-all cursor-pointer ${
                          active
                            ? 'bg-white text-slate-900 shadow-sm'
                            : 'text-slate-500 hover:text-slate-800'
                        }`}
                      >
                        {pill.label}
                      </button>
                    );
                  })}
                </div>

                <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl shrink-0">
                  {[
                    { id: 'all', label: 'Mọi TT', dot: '' },
                    { id: 'active', label: 'Hoạt động', dot: 'bg-emerald-500' },
                    { id: 'pending_approval', label: `Chờ duyệt (${pendingApprovalCount})`, dot: 'bg-sky-500' },
                    { id: 'locked', label: 'Đã khóa', dot: 'bg-rose-500' },
                    { id: 'deleted', label: `Thùng rác (${deletedUsersCount})`, dot: 'bg-amber-500' },
                  ].map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      data-testid={`admin-users-status-${st.id}-btn`}
                      onClick={() => {
                        setStatusFilter(st.id as any);
                        setSelectedUserIds(new Set());
                      }}
                      className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold whitespace-nowrap transition-all cursor-pointer ${
                        statusFilter === st.id
                          ? 'bg-white text-slate-900 shadow-sm'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      {st.dot && <span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />}
                      <span>{st.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {statusFilter === 'deleted' && (
              <div className="mx-4 mt-3 flex items-center justify-between gap-3 bg-amber-50 border border-amber-200 rounded-xl px-4 py-2.5 text-xs text-amber-900">
                <div>
                  <strong>Thùng rác tài khoản (Xóa mềm — Cách 1):</strong> Toàn bộ đề thi, ngân hàng câu hỏi, giáo trình, RAG và gói cước của các tài khoản này vẫn được <strong>bảo lưu nguyên vẹn</strong>. Bấm <strong>Khôi phục</strong> để kích hoạt lại tài khoản ngay.
                </div>
                <button
                  type="button"
                  data-testid="admin-users-trash-back-btn"
                  onClick={() => setStatusFilter('all')}
                  className="shrink-0 px-3 py-1 rounded-lg bg-white hover:bg-amber-100 border border-amber-300 text-amber-900 font-bold text-[11px] transition-colors cursor-pointer"
                >
                  Quay lại
                </button>
              </div>
            )}

            {/* Compact Bulk Selection Dock */}
            {selectedUserIds.size > 0 && (
              <div className="px-4 py-2 bg-slate-900 text-white flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs">
                  <span className="inline-flex items-center justify-center min-w-5 h-5 px-1.5 rounded-md bg-[#008689] text-white font-bold text-[11px]">
                    {selectedUserIds.size}
                  </span>
                  <span className="text-slate-300">đã chọn</span>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    data-testid="admin-users-bulk-grant-btn"
                    onClick={() => setIsBulkGrantModalOpen(true)}
                    title="Cấp gói hàng loạt"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-amber-400 hover:bg-white/10 transition-colors cursor-pointer"
                  >
                    <Crown className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    data-testid="admin-users-bulk-lock-btn"
                    onClick={() => setIsBulkLockModalOpen(true)}
                    title="Khóa tài khoản hàng loạt"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-rose-400 hover:bg-white/10 transition-colors cursor-pointer"
                  >
                    <Lock className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    data-testid="admin-users-bulk-unlock-btn"
                    onClick={() => setIsBulkUnlockModalOpen(true)}
                    disabled={isProcessingBulk}
                    title="Mở khóa tài khoản hàng loạt"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-400 hover:bg-white/10 transition-colors disabled:opacity-50 cursor-pointer"
                  >
                    <Unlock className="w-4 h-4" />
                  </button>
                  <div className="h-4 w-px bg-white/15 mx-1" />
                  <button
                    type="button"
                    data-testid="admin-users-bulk-clear-btn"
                    onClick={() => setSelectedUserIds(new Set())}
                    title="Bỏ chọn tất cả"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}

            {/* Minimalist Modern Data Table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-700">
                <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
                  <tr>
                    <th className="py-3 pl-4 pr-2 w-10 text-center">
                      <input
                        type="checkbox"
                        data-testid="admin-users-select-all-checkbox"
                        checked={filteredUsers.length > 0 && selectedUserIds.size === filteredUsers.length}
                        onChange={handleToggleSelectAll}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                        title="Chọn tất cả"
                      />
                    </th>
                    <th className="py-3 px-4">Thành viên</th>
                    <th className="py-3 px-4">Đơn vị</th>
                    <th className="py-3 px-4">Vai trò</th>
                    <th className="py-3 px-4">Gói</th>
                    <th className="py-3 px-4">Trạng thái</th>
                    <th className="py-3 pl-4 pr-5 text-right w-40">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100/90">
                  {filteredUsers.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-14 text-center">
                        <div className="w-10 h-10 rounded-xl bg-slate-100 text-slate-400 mx-auto mb-2.5 flex items-center justify-center">
                          <Users className="w-[18px] h-[18px]" />
                        </div>
                        <p className="text-xs font-bold text-slate-700">Không tìm thấy tài khoản phù hợp</p>
                        <p className="text-[11px] text-slate-400 mt-0.5">Thử đổi bộ lọc hoặc từ khóa tìm kiếm.</p>
                      </td>
                    </tr>
                  ) : (
                    paginatedUsers.map((u) => {
                      const isSuperAdmin = u.email.toLowerCase() === 'quizgen.ai.team@gmail.com';
                      const isDeleted = u.status === 'deleted';
                      const isLocked = !isDeleted && u.status === 'locked';
                      const isSelected = selectedUserIds.has(u.id || u.email);
                      const tierUpper = (u.planTier || 'FREE').toUpperCase();
                      const roleDot =
                        u.role === 'admin'
                          ? 'bg-rose-500'
                          : u.role === 'head_of_department'
                          ? 'bg-indigo-500'
                          : u.role === 'student'
                          ? 'bg-sky-500'
                          : 'bg-[#008689]';

                      return (
                        <tr
                          key={u.id || u.email}
                          data-user-id={u.id}
                          data-user-email={u.email.toLowerCase()}
                          className={`group transition-colors ${
                            isSelected
                              ? 'bg-teal-50/40'
                              : isDeleted
                              ? 'bg-amber-50/35 hover:bg-amber-50/55'
                              : isLocked
                              ? 'bg-rose-50/20 hover:bg-rose-50/40'
                              : 'hover:bg-slate-50/70'
                          }`}
                        >
                          <td className="py-3 pl-4 pr-2 text-center">
                            <input
                              type="checkbox"
                              data-testid={`admin-users-select-${u.id || u.email}-checkbox`}
                              checked={isSelected}
                              onChange={() => handleToggleSelect(u.id || u.email)}
                              className="rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                            />
                          </td>

                          {/* Member */}
                          <td className="py-3 px-4">
                            <div className="flex items-center gap-3">
                              <UserAvatar
                                avatarUrl={(u as any).avatar_url || (u as any).avatarUrl}
                                name={u.fullName}
                                email={u.email}
                                size="sm"
                                rounded="rounded-full"
                                className="cursor-pointer hover:opacity-90 transition-opacity shrink-0"
                                title="Xem hồ sơ cá nhân"
                                onClick={() => openUserProfile(u.email, u.fullName)}
                              />
                              <div className="min-w-0">
                                <div className="flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    data-testid={`admin-users-profile-${u.id || u.email}-btn`}
                                    onClick={() => openUserProfile(u.email, u.fullName)}
                                    className="font-semibold text-slate-900 hover:text-[#008689] cursor-pointer text-left transition-colors truncate"
                                    title="Xem hồ sơ cá nhân"
                                  >
                                    {u.fullName}
                                  </button>
                                  {isSuperAdmin && (
                                    <span className="text-[9px] px-1.5 py-0.5 rounded bg-rose-100/80 text-rose-700 font-bold uppercase tracking-wide shrink-0">
                                      Root
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-400 truncate">{u.email}</div>
                              </div>
                            </div>
                          </td>

                          {/* Department */}
                          <td className="py-3 px-4">
                            <div className="font-medium text-slate-700 truncate max-w-[200px]">
                              {u.academicTitle ? `${u.academicTitle} · ` : ''}
                              {u.department || 'Khoa CNTT'}
                            </div>
                            <div className="text-[11px] text-slate-400 truncate max-w-[200px]">
                              {u.university || 'ĐH GTVT TP.HCM (UTH)'}
                            </div>
                          </td>

                          {/* Borderless-at-rest Role Selector */}
                          <td className="py-3 px-4">
                            {isDeleted ? (
                              <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-500">
                                <span className="w-1.5 h-1.5 rounded-full bg-slate-400" />
                                {u.roleLabel ||
                                  (u.role === 'head_of_department'
                                    ? 'Trưởng bộ môn'
                                    : u.role === 'admin'
                                    ? 'Quản trị viên'
                                    : u.role === 'student'
                                    ? 'Học sinh / Sinh viên'
                                    : 'Giảng viên')}
                              </span>
                            ) : isSuperAdmin ? (
                              <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-700">
                                <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                Super Admin
                              </span>
                            ) : u.role === 'admin' && !isCurrentRootAdmin ? (
                              <span
                                className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-700"
                                title="Chỉ Quản trị viên chính gốc mới có quyền đổi vai trò Admin"
                              >
                                <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                Quản trị viên
                                <Lock className="w-3 h-3 text-slate-400" />
                              </span>
                            ) : (
                              <div className="inline-flex items-center gap-1.5 px-2 py-1 -ml-2 rounded-lg hover:bg-slate-100 transition-colors">
                                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${roleDot}`} />
                                <select
                                  data-testid={`admin-users-role-select-${u.id || u.email}`}
                                  value={u.role}
                                  onChange={(e) => handleChangeRole(u, e.target.value as UserRole)}
                                  className="bg-transparent text-[11px] font-semibold text-slate-700 outline-none cursor-pointer pr-1"
                                >
                                  <option value="lecturer">Giảng viên</option>
                                  <option value="head_of_department">Trưởng bộ môn</option>
                                  <option value="student">Học sinh / Sinh viên</option>
                                  {isCurrentRootAdmin ? (
                                    <option value="admin">Quản trị viên</option>
                                  ) : (
                                    <option value="admin" disabled className="text-slate-400">
                                      Quản trị viên (Chỉ Admin gốc)
                                    </option>
                                  )}
                                </select>
                              </div>
                            )}
                          </td>

                          {/* Flat Soft Plan Pill */}
                          <td className="py-3 px-4">
                            <button
                              type="button"
                              data-testid="admin-user-grant-plan-btn"
                              onClick={() => !isDeleted && setGrantPlanUser(u)}
                              disabled={isDeleted}
                              title={isDeleted ? 'Khôi phục tài khoản để chỉnh sửa gói dịch vụ' : 'Nhấn để cấp gói hoặc điều chỉnh quota'}
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-bold transition-colors ${
                                isDeleted ? 'opacity-65 cursor-not-allowed' : 'cursor-pointer'
                              } ${
                                tierUpper === 'ENTERPRISE'
                                  ? 'bg-indigo-100/70 text-indigo-700 hover:bg-indigo-100'
                                  : tierUpper === 'PRO_YEAR'
                                  ? 'bg-amber-100/80 text-amber-800 hover:bg-amber-100'
                                  : tierUpper === 'PRO_MONTH' || tierUpper === 'PRO'
                                  ? 'bg-teal-100/70 text-[#008689] hover:bg-teal-100'
                                  : tierUpper === 'STANDARD'
                                  ? 'bg-sky-100/70 text-sky-800 hover:bg-sky-100'
                                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200/80'
                              }`}
                            >
                              {tierUpper !== 'FREE' && <Crown className="w-2.5 h-2.5 text-amber-500" />}
                              <span>{tierUpper}</span>
                            </button>
                          </td>

                          {/* Minimalist Status */}
                          <td className="py-3 px-4">
                            {isDeleted ? (
                              <div title={u.deleteReason || 'Tài khoản đã chuyển vào Thùng rác'}>
                                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-amber-700">
                                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                                  Đã xóa (Thùng rác)
                                </span>
                                {u.deleteReason && (
                                  <div className="text-[10px] text-slate-500 max-w-[180px] truncate">
                                    {u.deleteReason}
                                  </div>
                                )}
                                {u.deletedAt && (
                                  <div className="text-[10px] text-amber-700 font-mono">
                                    → {formatVietnameseDateTime(u.deletedAt)}
                                  </div>
                                )}
                              </div>
                            ) : isLocked ? (
                              <div title={u.lockReason || 'Tài khoản đang bị khóa'}>
                                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-600">
                                  <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                  {u.lockType === 'temporary' ? 'Tạm khóa' : 'Đã khóa'}
                                </span>
                                {u.lockedUntil && (
                                  <div className="text-[10px] text-slate-400 font-mono">
                                    → {formatVietnameseDateTime(u.lockedUntil)}
                                  </div>
                                )}
                              </div>
                            ) : (u.status === 'pending_approval' || u.verificationStatus === 'pending') ? (
                              <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-sky-700">
                                <span className="w-1.5 h-1.5 rounded-full bg-sky-500" />
                                Chờ duyệt GV
                              </span>
                            ) : (u.status === 'rejected' || u.verificationStatus === 'rejected') ? (
                              <span
                                title={u.rejectReason || 'Hồ sơ giảng viên đã bị từ chối'}
                                className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-600"
                              >
                                <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                Từ chối
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
                                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                                Hoạt động
                              </span>
                            )}
                          </td>

                          {/* 100% Icon-Only Uniform Action Cluster */}
                          <td className="py-3 pl-4 pr-5 text-right">
                            <div className="inline-flex items-center justify-end gap-0.5">
                              {(u.status === 'pending_approval' || u.verificationStatus === 'pending') && (
                                <button
                                  type="button"
                                  data-testid="admin-user-review-proof-btn"
                                  onClick={() => setProofReviewUser(u)}
                                  title="Xem & duyệt minh chứng Giảng viên"
                                  className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-amber-600 hover:text-amber-700 hover:bg-amber-50 transition-colors cursor-pointer"
                                >
                                  <FileCheck className="w-4 h-4" />
                                </button>
                              )}
                              <button
                                type="button"
                                data-testid="admin-user-inspect-btn"
                                onClick={() => handleViewUserDetails(u)}
                                disabled={isLoadingUserDetails}
                                title="Chi tiết 360° & quản lý Token AI"
                                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer disabled:opacity-40"
                              >
                                <Eye className="w-4 h-4" />
                              </button>

                              {/* Reset Pass / Lock / Soft Delete OR Restore / Permanent Delete from Trash */}
                              {isDeleted ? (
                                <>
                                  {handleRestoreUser && (
                                    <button
                                      type="button"
                                      data-testid={`admin-users-restore-${u.id || u.email}-btn`}
                                      onClick={() => handleTriggerRestore(u)}
                                      disabled={restoringUserId === (u.id || u.email)}
                                      title="Khôi phục tài khoản cùng toàn bộ dữ liệu từ Thùng rác"
                                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50 transition-colors cursor-pointer disabled:opacity-50"
                                    >
                                      <RotateCcw className={`w-4 h-4 ${restoringUserId === (u.id || u.email) ? 'animate-spin' : ''}`} />
                                    </button>
                                  )}
                                  {handlePermanentDeleteUser && !isSuperAdmin && (
                                    <button
                                      type="button"
                                      data-testid="admin-user-permanent-delete-btn"
                                      onClick={() => setPermanentDeleteTarget(u)}
                                      title="Xóa vĩnh viễn tài khoản khỏi database (cho phép đăng ký lại)"
                                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-rose-600 hover:text-rose-700 hover:bg-rose-50 transition-colors cursor-pointer"
                                    >
                                      <Trash2 className="w-4 h-4" />
                                    </button>
                                  )}
                                </>
                              ) : (
                                <>
                                  <button
                                    type="button"
                                    data-testid="admin-user-reset-pwd-btn"
                                    onClick={() => setResetPasswordUser(u)}
                                    title="Đặt lại mật khẩu & quản lý phiên"
                                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors cursor-pointer"
                                  >
                                    <RotateCcw className="w-3.5 h-3.5" />
                                  </button>

                                  {!isSuperAdmin && (
                                    <>
                                      {isLocked ? (
                                        <button
                                          type="button"
                                          data-testid="admin-user-unlock-btn"
                                          onClick={() => handleUnlockUser(u)}
                                          title="Mở khóa tài khoản"
                                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-600 hover:bg-emerald-50 transition-colors cursor-pointer"
                                        >
                                          <Unlock className="w-3.5 h-3.5" />
                                        </button>
                                      ) : (
                                        <button
                                          type="button"
                                          data-testid="admin-user-lock-btn"
                                          onClick={() => handleOpenLockModal(u)}
                                          title="Khóa tài khoản"
                                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-amber-600 hover:bg-amber-50 transition-colors cursor-pointer"
                                        >
                                          <Lock className="w-3.5 h-3.5" />
                                        </button>
                                      )}

                                      <button
                                        type="button"
                                        data-testid="admin-user-delete-btn"
                                        onClick={() => setSoftDeleteTarget(u)}
                                        title="Chuyển vào Thùng rác (Xóa mềm - có thể khôi phục)"
                                        className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                                      >
                                        <Trash2 className="w-3.5 h-3.5" />
                                      </button>
                                    </>
                                  )}
                                </>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
            <AdminPaginationBar
              totalItems={filteredUsers.length}
              currentPage={safeUserPage}
              pageSize={pageSize}
              onPageChange={setCurrentPage}
              onPageSizeChange={setPageSize}
              itemLabel="người dùng"
              testIdPrefix="admin-users"
            />
          </div>

          {grantPlanUser && (
            <AdminGrantPlanModal
              user={grantPlanUser}
              isOpen={!!grantPlanUser}
              onClose={() => setGrantPlanUser(null)}
              onGrantPlan={handleGrantPlanSubmit}
            />
          )}

          {resetPasswordUser && (
            <AdminResetPasswordModal
              user={resetPasswordUser}
              currentUser={currentUser}
              isOpen={!!resetPasswordUser}
              onClose={() => setResetPasswordUser(null)}
              onResetPassword={handleResetPasswordSubmit}
            />
          )}

          {softDeleteTarget && (
            <AdminSoftDeleteModal
              user={softDeleteTarget}
              isOpen={!!softDeleteTarget}
              isSubmitting={isSoftDeleting}
              onClose={() => setSoftDeleteTarget(null)}
              onConfirm={handleConfirmSoftDelete}
            />
          )}

          {/* Admin Import Users Modal */}
          {isImportModalOpen && (
            <AdminImportUsersModal
              isOpen={isImportModalOpen}
              onClose={() => setIsImportModalOpen(false)}
              onSuccess={() => {
                if (onReloadUsers) onReloadUsers();
              }}
              actorEmail={currentUser?.email}
            />
          )}

          {/* Bulk Grant Plan Modal */}
          {isBulkGrantModalOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
              <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
                <div className="bg-gradient-to-r from-amber-50 to-orange-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-amber-500 text-white flex items-center justify-center font-bold shadow-sm">
                      <Crown className="w-5 h-5" />
                    </div>
                    <div>
                      <h4 className="font-bold text-slate-900 text-sm">Cấp Gói Cước Hàng Loạt</h4>
                      <p className="text-[11px] text-slate-500">
                        Áp dụng cho <strong>{selectedUserIds.size}</strong> tài khoản đang chọn
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-bulk-grant-close-btn"
                    onClick={() => setIsBulkGrantModalOpen(false)}
                    className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <div className="p-6 space-y-4 text-xs">
                  <div>
                    <label className="font-bold text-slate-700 block mb-1">1. Chọn Gói Dịch Vụ Cấp:</label>
                    <div className="grid grid-cols-2 gap-2">
                      {[
                        { id: 'FREE', name: 'Gói Free (Trải Nghiệm)' },
                        { id: 'PRO_MONTH', name: 'Gói PRO (1 Tháng)' },
                        { id: 'PRO_YEAR', name: 'Gói PRO (1 Năm)' },
                        { id: 'ENTERPRISE', name: 'Gói Enterprise (Viện/Khoa)' },
                      ].map((p) => (
                        <button
                          type="button"
                          key={p.id}
                          data-testid={`admin-bulk-grant-tier-${p.id}-btn`}
                          onClick={() => setBulkGrantPlan(p.id)}
                          className={`p-2.5 rounded-xl border text-left font-bold transition-all ${
                            bulkGrantPlan === p.id
                              ? 'border-[#008689] bg-teal-50 text-[#008689] ring-2 ring-[#008689]/20'
                              : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          {p.name}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="font-bold text-slate-700 block mb-1">2. Thời Hạn Hiệu Lực:</label>
                    <div className="grid grid-cols-4 gap-2">
                      {[
                        { id: '30d', label: '30 ngày' },
                        { id: '90d', label: '90 ngày' },
                        { id: '365d', label: '1 năm' },
                        { id: 'permanent', label: 'Vĩnh viễn' },
                      ].map((dur) => (
                        <button
                          type="button"
                          key={dur.id}
                          data-testid={`admin-bulk-grant-dur-${dur.id}-btn`}
                          onClick={() => setBulkGrantDuration(dur.id)}
                          className={`py-1.5 px-2 rounded-xl border text-center font-semibold transition-all ${
                            bulkGrantDuration === dur.id
                              ? 'bg-[#008689] text-white border-[#008689]'
                              : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                          }`}
                        >
                          {dur.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="font-bold text-slate-700 block mb-1">3. Lý Do Cấp Gói (Lưu Audit Log):</label>
                    <input
                      type="text"
                      data-testid="admin-bulk-grant-reason-input"
                      value={bulkGrantReason}
                      onChange={(e) => setBulkGrantReason(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                      placeholder="VD: Cấp gói cho giảng viên tham gia kỳ thi đợt 1..."
                    />
                  </div>
                </div>

                <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    data-testid="admin-bulk-grant-cancel-btn"
                    onClick={() => setIsBulkGrantModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    data-testid="admin-bulk-grant-submit-btn"
                    onClick={handleBulkGrantSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"
                  >
                    <Crown className="w-3.5 h-3.5" />
                    <span>{isProcessingBulk ? 'Đang cập nhật...' : `Xác Nhận Cấp Gói (${selectedUserIds.size})`}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Bulk Lock Modal */}
          {isBulkLockModalOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
              <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
                <div className="bg-gradient-to-r from-rose-50 to-amber-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-rose-600 text-white flex items-center justify-center font-bold shadow-sm">
                      <Lock className="w-5 h-5" />
                    </div>
                    <div>
                      <h4 className="font-bold text-slate-900 text-sm">Khóa Tài Khoản Hàng Loạt</h4>
                      <p className="text-[11px] text-slate-500">
                        Áp dụng cho <strong>{selectedUserIds.size}</strong> tài khoản đang chọn
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-bulk-lock-close-btn"
                    onClick={() => setIsBulkLockModalOpen(false)}
                    className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <div className="p-6 space-y-4 text-xs">
                  <div>
                    <label className="font-bold text-slate-700 block mb-1">1. Hình Thức Khóa:</label>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        data-testid="admin-bulk-lock-type-temporary-btn"
                        onClick={() => setBulkLockType('temporary')}
                        className={`p-2.5 rounded-xl border text-center font-bold transition-all ${
                          bulkLockType === 'temporary'
                            ? 'border-amber-500 bg-amber-50 text-amber-900 ring-2 ring-amber-500/20'
                            : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        Tạm Khóa (Có hẹn giờ)
                      </button>
                      <button
                        type="button"
                        data-testid="admin-bulk-lock-type-permanent-btn"
                        onClick={() => setBulkLockType('permanent')}
                        className={`p-2.5 rounded-xl border text-center font-bold transition-all ${
                          bulkLockType === 'permanent'
                            ? 'border-rose-500 bg-rose-50 text-rose-900 ring-2 ring-rose-500/20'
                            : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        Khóa Vĩnh Viễn
                      </button>
                    </div>
                  </div>

                  {bulkLockType === 'temporary' && (
                    <div>
                      <label className="font-bold text-slate-700 block mb-1">2. Thời Hạn Tự Động Mở Khóa:</label>
                      <div className="grid grid-cols-5 gap-1.5">
                        {[
                          { id: '5m', label: '5 phút' },
                          { id: '15m', label: '15 phút' },
                          { id: '1h', label: '1 giờ' },
                          { id: '24h', label: '24 giờ' },
                          { id: '7d', label: '7 ngày' },
                        ].map((d) => (
                          <button
                            type="button"
                            key={d.id}
                            data-testid={`admin-bulk-lock-dur-${d.id}-btn`}
                            onClick={() => setBulkLockDuration(d.id)}
                            className={`py-1.5 px-2 rounded-xl border text-center font-semibold transition-all ${
                              bulkLockDuration === d.id
                                ? 'bg-rose-600 text-white border-rose-600'
                                : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                            }`}
                          >
                            {d.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div>
                    <label className="font-bold text-slate-700 block mb-1">3. Lý Do Khóa (*):</label>
                    <input
                      type="text"
                      data-testid="admin-bulk-lock-reason-input"
                      value={bulkLockReason}
                      onChange={(e) => setBulkLockReason(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 outline-none focus:border-rose-500 focus:bg-white"
                      placeholder="Nhập lý do khóa tài khoản..."
                    />
                  </div>
                </div>

                <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    data-testid="admin-bulk-lock-cancel-btn"
                    onClick={() => setIsBulkLockModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    data-testid="admin-bulk-lock-submit-btn"
                    onClick={handleBulkLockSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"
                  >
                    <Lock className="w-3.5 h-3.5" />
                    <span>{isProcessingBulk ? 'Đang thực hiện...' : `Xác Nhận Khóa (${selectedUserIds.size})`}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Bulk Unlock Confirmation Modal */}
          {isBulkUnlockModalOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
                <div className="px-6 py-4 bg-emerald-50 border-b border-emerald-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-emerald-800 font-bold text-sm">
                    <Unlock className="w-4 h-4 text-emerald-600" />
                    <span>Xác nhận mở khóa hàng loạt</span>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-bulk-unlock-close-btn"
                    onClick={() => setIsBulkUnlockModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="p-1 text-slate-400 hover:text-slate-600 rounded-lg"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="p-6 text-xs text-slate-600 leading-relaxed">
                  Xác nhận mở khóa đồng loạt cho <strong className="text-slate-900">{selectedUserIds.size} tài khoản</strong> đang được chọn? Toàn bộ các tài khoản bị khóa sẽ được khôi phục quyền đăng nhập ngay lập tức.
                </div>
                <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    data-testid="admin-bulk-unlock-cancel-btn"
                    onClick={() => setIsBulkUnlockModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    data-testid="admin-bulk-unlock-submit-btn"
                    onClick={handleBulkUnlockSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"
                  >
                    <Unlock className="w-3.5 h-3.5" />
                    <span>{isProcessingBulk ? 'Đang xử lý...' : `Mở khóa (${selectedUserIds.size})`}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {permanentDeleteTarget && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
                <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                    <Trash2 className="w-4 h-4 text-rose-600" />
                    <span>Xóa vĩnh viễn khỏi Database</span>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-permanent-delete-close-btn"
                    onClick={() => setPermanentDeleteTarget(null)}
                    disabled={isPermanentDeleting}
                    className="p-1 text-slate-400 hover:text-slate-600 rounded-lg cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="p-6 text-xs text-slate-600 leading-relaxed space-y-2">
                  <p>
                    Bạn có chắc chắn muốn xóa vĩnh viễn tài khoản{' '}
                    <strong className="text-slate-900">{permanentDeleteTarget.fullName}</strong> (
                    <span className="font-mono text-rose-700">{permanentDeleteTarget.email}</span>) khỏi cơ sở dữ liệu?
                  </p>
                  <p className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200/80 rounded-xl p-2.5">
                    Hành động này không thể hoàn tác. Tài khoản và token đăng nhập sẽ bị xóa sạch — coi như chưa từng tồn tại, và email này có thể đăng ký lại từ đầu.
                  </p>
                </div>
                <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    data-testid="admin-permanent-delete-cancel-btn"
                    onClick={() => setPermanentDeleteTarget(null)}
                    disabled={isPermanentDeleting}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    data-testid="admin-permanent-delete-confirm-btn"
                    onClick={async () => {
                      if (!handlePermanentDeleteUser || !permanentDeleteTarget) return;
                      setIsPermanentDeleting(true);
                      try {
                        await handlePermanentDeleteUser(permanentDeleteTarget);
                        setPermanentDeleteTarget(null);
                      } finally {
                        setIsPermanentDeleting(false);
                      }
                    }}
                    disabled={isPermanentDeleting}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>{isPermanentDeleting ? 'Đang xóa...' : 'Xác nhận xóa luôn'}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          <AdminLecturerProofModal
            user={proofReviewUser as any}
            actorEmail={currentUser?.email || 'quizgen.ai.team@gmail.com'}
            onClose={() => setProofReviewUser(null)}
            onDone={() => onReloadUsers?.()}
            onShowToast={onShowToast}
          />
        </div>

  );
};
