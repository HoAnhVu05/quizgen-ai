import React, { useMemo, useState } from 'react';
import {
  Cpu,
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
} from 'lucide-react';
import { UserProfile, UserRole } from '../../types';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminGrantPlanModal, GrantPlanPayload } from './AdminGrantPlanModal';
import { AdminResetPasswordModal, ResetPasswordPayload } from './AdminResetPasswordModal';
import { AdminImportUsersModal } from './AdminImportUsersModal';
import { exportUsersToExcel } from '../../utils/userExcelHelper';
import apiClient from '../../services/apiClient';
import { openUserProfile } from '../../utils/userProfileModalHelper';
import { UserAvatar } from '../common/UserAvatar';
import { LollipopChartCard, SemiGaugeCard, StackedSegmentBarCard } from './AdminMiniCharts';
import { AdminSystemTokenSection } from './AdminSystemTokenSection';

export interface AdminUsersTabProps {
  usersList: UserProfile[];
  currentUser: UserProfile | null;
  isCurrentRootAdmin: boolean;
  isLoadingUserDetails?: boolean;
  setShowAddUserModal: (show: boolean) => void;
  handleOpenLockModal: (user: UserProfile) => void;
  handleUnlockUser: (user: UserProfile) => void;
  handleChangeRole: (user: UserProfile, newRole: UserRole) => void;
  handleDeleteUser: (user: UserProfile) => void;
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
  handleResetPassword,
  handleViewUserDetails,
  onReloadUsers,
  onSwitchToRbac,
  onShowToast,
}) => {
  const [usersViewMode, setUsersViewMode] = useState<'list' | 'tokens'>('list');
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'lecturer' | 'head_of_department'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'locked'>('all');
  const [grantPlanUser, setGrantPlanUser] = useState<UserProfile | null>(null);
  const [resetPasswordUser, setResetPasswordUser] = useState<UserProfile | null>(null);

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
        const updated = { ...currentUser, planTier: payload.planTier.toUpperCase() };
        localStorage.setItem('quizgen_user', JSON.stringify(updated));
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
        current_refresh_token: localStorage.getItem('quizgen_refresh_token') || undefined,
      });

      // Xoá cache override mật khẩu cũ trong localStorage (nếu có) để đồng bộ tuyệt đối với auth.db
      try {
        const rawOverrides = localStorage.getItem('quizgen_password_overrides');
        if (rawOverrides && payload.userEmail) {
          const parsed = JSON.parse(rawOverrides);
          const lowerEmail = payload.userEmail.toLowerCase();
          if (parsed && typeof parsed === 'object' && lowerEmail in parsed) {
            delete parsed[lowerEmail];
            localStorage.setItem('quizgen_password_overrides', JSON.stringify(parsed));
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

  const filteredUsers = usersList.filter((u) => {
    const matchSearch =
      (u.fullName || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.email || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.department || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchRole = roleFilter === 'all' || u.role === roleFilter;
    const matchStatus = statusFilter === 'all' || (u.status || 'active') === statusFilter;
    return matchSearch && matchRole && matchStatus;
  });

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
        const hours = bulkLockDuration === '1h' ? 1 : bulkLockDuration === '24h' ? 24 : bulkLockDuration === '7d' ? 168 : 72;
        const d = new Date(Date.now() + hours * 3600 * 1000);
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

  const userAnalytics = useMemo(() => {
    const tierCounts: Record<string, number> = { FREE: 0, PRO_MONTH: 0, PRO_YEAR: 0, ENTERPRISE: 0 };
    const roleCounts: Record<string, number> = { admin: 0, head_of_department: 0, lecturer: 0 };
    let activeCnt = 0;
    let lockedCnt = 0;
    for (const u of usersList) {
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
          {/* Modern 2-Tier Command Header */}
          <div className="bg-white border border-slate-200/90 rounded-2xl shadow-xs overflow-hidden">
            <div className="px-6 pt-5 pb-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="flex items-start gap-3.5">
                <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-[#008689] to-teal-600 text-white flex items-center justify-center shadow-sm shrink-0">
                  <Users className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h3 className="text-lg font-extrabold text-slate-900 tracking-tight">
                      Người dùng &amp; Phân quyền
                    </h3>
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-200/80">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                      {usersList.length} tài khoản
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Quản lý danh bạ giảng viên, phân quyền RBAC, gói dịch vụ và hạn mức tiêu thụ Token AI.
                  </p>
                </div>
              </div>

              {/* Clean Cohesive Action Group */}
              <div className="flex items-center gap-2 flex-wrap shrink-0">
                {onSwitchToRbac && (
                  <button
                    type="button"
                    onClick={onSwitchToRbac}
                    title="Xem ma trận phân quyền vai trò người dùng (RBAC)"
                    className="inline-flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 font-semibold text-xs rounded-xl transition-all cursor-pointer"
                  >
                    <Layers className="w-3.5 h-3.5 text-[#008689]" />
                    <span>Ma trận RBAC</span>
                  </button>
                )}

                <div className="inline-flex items-center rounded-xl border border-slate-200 bg-white overflow-hidden divide-x divide-slate-200">
                  <button
                    type="button"
                    onClick={() => setIsImportModalOpen(true)}
                    title="Nạp danh sách giảng viên hàng loạt từ file Excel"
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-slate-700 hover:bg-slate-50 font-semibold text-xs transition-colors cursor-pointer"
                  >
                    <Upload className="w-3.5 h-3.5 text-slate-500" />
                    <span>Nạp Excel</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleExportExcel}
                    title="Xuất danh sách ra file Excel (.xlsx)"
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-slate-700 hover:bg-slate-50 font-semibold text-xs transition-colors cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Xuất{selectedUserIds.size > 0 ? ` (${selectedUserIds.size})` : ''}</span>
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => setShowAddUserModal(true)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#008689] hover:bg-[#007073] text-white font-bold text-xs rounded-xl transition-all shadow-xs cursor-pointer"
                >
                  <UserPlus className="w-3.5 h-3.5" />
                  <span>Thêm tài khoản</span>
                </button>
              </div>
            </div>

            {/* Integrated Sub-navigation Tab Bar */}
            <div className="px-6 border-t border-slate-100 bg-slate-50/50 flex items-center gap-6 overflow-x-auto">
              <button
                type="button"
                onClick={() => setUsersViewMode('list')}
                className={`relative py-3 text-xs font-bold inline-flex items-center gap-2 transition-colors cursor-pointer whitespace-nowrap ${
                  usersViewMode === 'list'
                    ? 'text-[#008689]'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Users className="w-3.5 h-3.5" />
                <span>Danh bạ &amp; Phân quyền</span>
                <span className={`px-1.5 py-0.5 rounded-md text-[10px] font-bold ${
                  usersViewMode === 'list' ? 'bg-teal-100/80 text-[#008689]' : 'bg-slate-200/70 text-slate-600'
                }`}>
                  {usersList.length}
                </span>
                {usersViewMode === 'list' && (
                  <span className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full bg-[#008689]" />
                )}
              </button>

              <button
                type="button"
                onClick={() => setUsersViewMode('tokens')}
                className={`relative py-3 text-xs font-bold inline-flex items-center gap-2 transition-colors cursor-pointer whitespace-nowrap ${
                  usersViewMode === 'tokens'
                    ? 'text-[#008689]'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Cpu className="w-3.5 h-3.5" />
                <span>Quản lý Token Hệ thống</span>
                {usersViewMode === 'tokens' && (
                  <span className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full bg-[#008689]" />
                )}
              </button>
            </div>
          </div>

          {/* Sub-view: System Token Management */}
          {usersViewMode === 'tokens' ? (
            <AdminSystemTokenSection
              actorEmail={currentUser?.email}
              onInspectUser={(uid) => handleViewUserDetails(uid, 'tokens')}
              onShowToast={onShowToast}
            />
          ) : (
          <>
          {/* Diverse Real-Data User Analytics (Stacked Segment + Semi-Gauge + Lollipop) */}
          {(() => {
            const totalU = usersList.length || 1;
            const activePct = Math.round((userAnalytics.activeCnt / totalU) * 100);
            const paidCnt =
              userAnalytics.tierCounts.PRO_MONTH +
              userAnalytics.tierCounts.PRO_YEAR +
              userAnalytics.tierCounts.ENTERPRISE;
            return (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <StackedSegmentBarCard
                  title="Phân Bổ Theo Gói Cước"
                  subtitle="Tỷ trọng tài khoản thực tế trong auth.db"
                  data={[
                    { label: 'FREE', value: userAnalytics.tierCounts.FREE, color: '#94a3b8' },
                    { label: 'PRO Tháng', value: userAnalytics.tierCounts.PRO_MONTH, color: '#008689' },
                    { label: 'PRO Năm', value: userAnalytics.tierCounts.PRO_YEAR, color: '#f59e0b' },
                    { label: 'ENTERPRISE', value: userAnalytics.tierCounts.ENTERPRISE, color: '#6366f1' },
                  ]}
                />
                <SemiGaugeCard
                  title="Sức Khỏe Tài Khoản"
                  subtitle="Tỷ lệ tài khoản đang hoạt động & trả phí"
                  percent={activePct}
                  displayValue={`${activePct}%`}
                  displaySub={`${userAnalytics.activeCnt}/${usersList.length} đang hoạt động`}
                  color="#10b981"
                  footerStats={[
                    { label: 'Gói trả phí', value: `${paidCnt} TK`, tone: 'text-[#008689]' },
                    { label: 'Đang bị khóa', value: `${userAnalytics.lockedCnt} TK`, tone: userAnalytics.lockedCnt > 0 ? 'text-rose-600' : 'text-slate-600' },
                  ]}
                />
                <LollipopChartCard
                  title="Cơ Cấu Vai Trò Hệ Thống"
                  subtitle="Phân quyền thực tế theo chức danh"
                  data={[
                    { label: 'Giảng viên', value: userAnalytics.roleCounts.lecturer, color: '#008689' },
                    { label: 'Trưởng bộ môn', value: userAnalytics.roleCounts.head_of_department, color: '#6366f1' },
                    { label: 'Quản trị viên', value: userAnalytics.roleCounts.admin, color: '#dc2626' },
                  ]}
                  valueFormatter={(v) => `${v} người`}
                />
              </div>
            );
          })()}

          {/* Unified Directory Surface: Integrated Filter Bar + Bulk Dock + Modern Data Table */}
          <div className="bg-white border border-slate-200/90 rounded-2xl shadow-xs overflow-hidden">
            {/* Integrated Toolbar */}
            <div className="p-4 border-b border-slate-100 space-y-3">
              <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
                {/* Role Quick-Filter Pills */}
                <div className="flex items-center gap-1.5 flex-wrap">
                  {[
                    { id: 'all', label: 'Tất cả', count: usersList.length },
                    { id: 'lecturer', label: 'Giảng viên', count: userAnalytics.roleCounts.lecturer },
                    { id: 'head_of_department', label: 'Trưởng bộ môn', count: userAnalytics.roleCounts.head_of_department },
                    { id: 'admin', label: 'Quản trị viên', count: userAnalytics.roleCounts.admin },
                  ].map((pill) => {
                    const active = roleFilter === pill.id;
                    return (
                      <button
                        key={pill.id}
                        type="button"
                        onClick={() => setRoleFilter(pill.id as any)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                          active
                            ? 'bg-slate-900 text-white shadow-2xs'
                            : 'bg-slate-100/80 text-slate-600 hover:bg-slate-200/70'
                        }`}
                      >
                        <span>{pill.label}</span>
                        <span className={`text-[10px] px-1.5 py-0.2 rounded-md font-bold ${
                          active ? 'bg-white/20 text-white' : 'bg-white text-slate-500'
                        }`}>
                          {pill.count}
                        </span>
                      </button>
                    );
                  })}

                  <span className="hidden sm:inline-block h-5 w-px bg-slate-200 mx-1" />

                  {/* Status Segmented Control */}
                  <div className="inline-flex p-0.5 rounded-xl bg-slate-100 border border-slate-200/70">
                    {[
                      { id: 'all', label: 'Mọi trạng thái' },
                      { id: 'active', label: 'Hoạt động' },
                      { id: 'locked', label: 'Bị khóa' },
                    ].map((st) => (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => setStatusFilter(st.id as any)}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer ${
                          statusFilter === st.id
                            ? 'bg-white text-slate-900 shadow-2xs'
                            : 'text-slate-500 hover:text-slate-700'
                        }`}
                      >
                        {st.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Search Input + Result Count */}
                <div className="flex items-center gap-2.5 shrink-0">
                  <div className="relative w-full sm:w-72">
                    <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Tìm tên, email, khoa bộ môn..."
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-9 pr-8 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-all"
                    />
                    {searchQuery && (
                      <button
                        type="button"
                        onClick={() => setSearchQuery('')}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                        title="Xóa từ khóa"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                  <span className="text-[11px] font-semibold text-slate-400 whitespace-nowrap">
                    {filteredUsers.length}/{usersList.length}
                  </span>
                </div>
              </div>

              {/* Contextual Bulk Action Bar (appears seamlessly inside toolbar when selected) */}
              {selectedUserIds.size > 0 && (
                <div className="px-3.5 py-2.5 rounded-xl bg-slate-900 text-white flex flex-wrap items-center justify-between gap-3 animate-in fade-in duration-150">
                  <div className="flex items-center gap-2.5">
                    <span className="inline-flex items-center justify-center min-w-6 h-6 px-1.5 rounded-lg bg-[#008689] text-white font-extrabold text-xs">
                      {selectedUserIds.size}
                    </span>
                    <span className="text-xs font-medium text-slate-200">
                      Đã chọn <strong className="text-white">{selectedUserIds.size}</strong> tài khoản
                    </span>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    <button
                      type="button"
                      onClick={() => setIsBulkGrantModalOpen(true)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white font-bold text-xs transition-colors cursor-pointer"
                    >
                      <Crown className="w-3.5 h-3.5" />
                      <span>Cấp gói</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setIsBulkLockModalOpen(true)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs transition-colors cursor-pointer"
                    >
                      <Lock className="w-3.5 h-3.5" />
                      <span>Khóa</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setIsBulkUnlockModalOpen(true)}
                      disabled={isProcessingBulk}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors disabled:opacity-50 cursor-pointer"
                    >
                      <Unlock className="w-3.5 h-3.5" />
                      <span>Mở khóa</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setSelectedUserIds(new Set())}
                      className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs font-medium transition-colors cursor-pointer"
                    >
                      Bỏ chọn
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Clean Modern Data Table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-700">
                <thead className="bg-slate-50/70 text-[11px] text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-200/80">
                  <tr>
                    <th className="py-3 pl-4 pr-2 w-10 text-center">
                      <input
                        type="checkbox"
                        checked={filteredUsers.length > 0 && selectedUserIds.size === filteredUsers.length}
                        onChange={handleToggleSelectAll}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                        title="Chọn tất cả người dùng"
                      />
                    </th>
                    <th className="py-3 px-4">Thành viên</th>
                    <th className="py-3 px-4">Đơn vị công tác</th>
                    <th className="py-3 px-4">Vai trò (RBAC)</th>
                    <th className="py-3 px-4">Gói cước</th>
                    <th className="py-3 px-4">Trạng thái</th>
                    <th className="py-3 pl-4 pr-5 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredUsers.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-14 text-center">
                        <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-400 mx-auto mb-3 flex items-center justify-center">
                          <Users className="w-5 h-5" />
                        </div>
                        <p className="text-sm font-bold text-slate-700">Không tìm thấy tài khoản phù hợp</p>
                        <p className="text-xs text-slate-400 mt-1">Thử thay đổi bộ lọc vai trò, trạng thái hoặc từ khóa tìm kiếm.</p>
                      </td>
                    </tr>
                  ) : (
                    filteredUsers.map((u) => {
                      const isSuperAdmin = u.email.toLowerCase() === 'quizgen.ai.team@gmail.com';
                      const isLocked = u.status === 'locked';
                      const isSelected = selectedUserIds.has(u.id || u.email);
                      const tierUpper = (u.planTier || 'FREE').toUpperCase();

                      return (
                        <tr
                          key={u.id || u.email}
                          className={`group transition-colors ${
                            isSelected
                              ? 'bg-teal-50/50'
                              : isLocked
                              ? 'bg-rose-50/25 hover:bg-rose-50/45'
                              : 'hover:bg-slate-50/80'
                          }`}
                        >
                          <td className="py-3.5 pl-4 pr-2 text-center">
                            <input
                              type="checkbox"
                              checked={isSelected}
                              onChange={() => handleToggleSelect(u.id || u.email)}
                              className="rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                            />
                          </td>

                          {/* Member Identity */}
                          <td className="py-3.5 px-4">
                            <div className="flex items-center gap-3">
                              <UserAvatar
                                avatarUrl={(u as any).avatar_url || (u as any).avatarUrl}
                                name={u.fullName}
                                email={u.email}
                                size="sm"
                                rounded="rounded-full"
                                className="cursor-pointer hover:scale-105 transition-transform ring-2 ring-white shadow-xs shrink-0"
                                title="Bấm để xem hồ sơ cá nhân"
                                onClick={() => openUserProfile(u.email, u.fullName)}
                              />
                              <div className="min-w-0">
                                <div className="font-bold text-slate-900 flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() => openUserProfile(u.email, u.fullName)}
                                    className="hover:text-[#008689] cursor-pointer text-left transition-colors truncate"
                                    title="Xem hồ sơ cá nhân"
                                  >
                                    {u.fullName}
                                  </button>
                                  {isSuperAdmin && (
                                    <span className="text-[10px] px-1.5 py-0.5 rounded-md bg-rose-50 text-rose-700 font-bold border border-rose-200/80 shrink-0">
                                      Root
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-500 font-mono truncate">{u.email}</div>
                              </div>
                            </div>
                          </td>

                          {/* Department & University */}
                          <td className="py-3.5 px-4">
                            <div className="font-semibold text-slate-800 truncate max-w-[220px]">
                              {u.academicTitle ? `${u.academicTitle} · ` : ''}
                              {u.department || 'Khoa Công nghệ Thông tin'}
                            </div>
                            <div className="text-[11px] text-slate-400 truncate max-w-[220px] mt-0.5">
                              {u.university || 'ĐH Giao thông Vận tải TP.HCM (UTH)'}
                            </div>
                          </td>

                          {/* Role RBAC */}
                          <td className="py-3.5 px-4">
                            {isSuperAdmin ? (
                              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-rose-50 text-rose-700 border border-rose-200/80">
                                <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                Super Admin
                              </span>
                            ) : u.role === 'admin' && !isCurrentRootAdmin ? (
                              <div className="inline-flex items-center gap-1.5" title="Chỉ Quản trị viên chính gốc mới có quyền thay đổi vai trò của Admin này">
                                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-rose-50 text-rose-700 border border-rose-200/80">
                                  Quản trị viên
                                </span>
                                <Lock className="w-3 h-3 text-slate-400" />
                              </div>
                            ) : (
                              <select
                                value={u.role}
                                onChange={(e) => handleChangeRole(u, e.target.value as UserRole)}
                                className={`text-[11px] font-bold rounded-lg px-2.5 py-1 outline-none border transition-colors cursor-pointer ${
                                  u.role === 'admin'
                                    ? 'bg-rose-50/80 text-rose-700 border-rose-200 hover:border-rose-300'
                                    : u.role === 'head_of_department'
                                    ? 'bg-indigo-50/80 text-indigo-700 border-indigo-200 hover:border-indigo-300'
                                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-[#008689]/50'
                                }`}
                              >
                                <option value="lecturer">Giảng viên</option>
                                <option value="head_of_department">Trưởng bộ môn</option>
                                {isCurrentRootAdmin ? (
                                  <option value="admin">Quản trị viên</option>
                                ) : (
                                  <option value="admin" disabled className="text-slate-400">
                                    Quản trị viên (Chỉ Admin gốc)
                                  </option>
                                )}
                              </select>
                            )}
                          </td>

                          {/* Plan Tier */}
                          <td className="py-3.5 px-4">
                            <button
                              type="button"
                              onClick={() => setGrantPlanUser(u)}
                              title="Bấm để cấp gói dịch vụ hoặc chỉnh sửa quota"
                              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border transition-all cursor-pointer hover:shadow-2xs ${
                                tierUpper === 'ENTERPRISE'
                                  ? 'bg-indigo-50 text-indigo-700 border-indigo-200 hover:bg-indigo-100/70'
                                  : tierUpper === 'PRO_YEAR'
                                  ? 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100/70'
                                  : tierUpper === 'PRO_MONTH' || tierUpper === 'PRO'
                                  ? 'bg-teal-50 text-[#008689] border-teal-200 hover:bg-teal-100/70'
                                  : tierUpper === 'STANDARD'
                                  ? 'bg-sky-50 text-sky-800 border-sky-200 hover:bg-sky-100/70'
                                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                              }`}
                            >
                              {tierUpper !== 'FREE' && <Crown className="w-3 h-3 text-amber-500" />}
                              <span>{tierUpper}</span>
                            </button>
                          </td>

                          {/* Status */}
                          <td className="py-3.5 px-4">
                            {isLocked ? (
                              <div className="space-y-0.5">
                                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200/80">
                                  <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                                  {u.lockType === 'temporary' ? 'Tạm khóa' : 'Khóa vĩnh viễn'}
                                </span>
                                {u.lockReason && (
                                  <p className="text-[10px] text-slate-500 max-w-[160px] truncate" title={u.lockReason}>
                                    {u.lockReason}
                                  </p>
                                )}
                                {u.lockedUntil && (
                                  <p className="text-[10px] text-amber-700 font-mono">
                                    Đến {formatVietnameseDateTime(u.lockedUntil)}
                                  </p>
                                )}
                              </div>
                            ) : (
                              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/70">
                                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                                Hoạt động
                              </span>
                            )}
                          </td>

                          {/* Sleek Action Cluster */}
                          <td className="py-3.5 pl-4 pr-5 text-right">
                            <div className="inline-flex items-center justify-end gap-1">
                              <button
                                type="button"
                                onClick={() => handleViewUserDetails(u)}
                                disabled={isLoadingUserDetails}
                                title="Xem chi tiết 360° & quản lý Token AI của tài khoản"
                                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-bold bg-teal-50/80 hover:bg-[#008689] text-[#008689] hover:text-white border border-teal-200/80 hover:border-[#008689] transition-all cursor-pointer"
                              >
                                <Eye className="w-3.5 h-3.5" />
                                <span>Chi tiết</span>
                              </button>

                              <button
                                type="button"
                                onClick={() => setResetPasswordUser(u)}
                                title="Đặt lại mật khẩu & quản lý phiên đăng nhập"
                                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
                              >
                                <RotateCcw className="w-3.5 h-3.5" />
                              </button>

                              {!isSuperAdmin && (
                                <>
                                  {isLocked ? (
                                    <button
                                      type="button"
                                      onClick={() => handleUnlockUser(u)}
                                      title="Mở khóa tài khoản ngay lập tức"
                                      className="p-1.5 rounded-lg text-emerald-600 hover:bg-emerald-50 transition-colors cursor-pointer"
                                    >
                                      <Unlock className="w-3.5 h-3.5" />
                                    </button>
                                  ) : (
                                    <button
                                      type="button"
                                      onClick={() => handleOpenLockModal(u)}
                                      title="Khóa tài khoản (Tạm khóa hoặc Vĩnh viễn)"
                                      className="p-1.5 rounded-lg text-slate-400 hover:text-amber-600 hover:bg-amber-50 transition-colors cursor-pointer"
                                    >
                                      <Lock className="w-3.5 h-3.5" />
                                    </button>
                                  )}

                                  <button
                                    type="button"
                                    onClick={() => handleDeleteUser(u)}
                                    title="Xóa tài khoản vĩnh viễn"
                                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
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
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
              <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
                <div className="bg-gradient-to-r from-amber-50 to-orange-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-amber-500 text-white flex items-center justify-center font-bold shadow-xs">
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
                    onClick={() => setIsBulkGrantModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    onClick={handleBulkGrantSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-xs transition-all disabled:opacity-50 flex items-center gap-1.5"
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
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
              <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
                <div className="bg-gradient-to-r from-rose-50 to-amber-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-rose-600 text-white flex items-center justify-center font-bold shadow-xs">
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
                      <div className="grid grid-cols-3 gap-2">
                        {[
                          { id: '1h', label: '1 giờ' },
                          { id: '24h', label: '24 giờ' },
                          { id: '7d', label: '7 ngày' },
                        ].map((d) => (
                          <button
                            type="button"
                            key={d.id}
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
                    onClick={() => setIsBulkLockModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    onClick={handleBulkLockSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-xs transition-all disabled:opacity-50 flex items-center gap-1.5"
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
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
                <div className="px-6 py-4 bg-emerald-50 border-b border-emerald-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-emerald-800 font-bold text-sm">
                    <Unlock className="w-4 h-4 text-emerald-600" />
                    <span>Xác nhận mở khóa hàng loạt</span>
                  </div>
                  <button
                    type="button"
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
                    onClick={() => setIsBulkUnlockModalOpen(false)}
                    disabled={isProcessingBulk}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    onClick={handleBulkUnlockSubmit}
                    disabled={isProcessingBulk}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-xs transition-all disabled:opacity-50 flex items-center gap-1.5"
                  >
                    <Unlock className="w-3.5 h-3.5" />
                    <span>{isProcessingBulk ? 'Đang xử lý...' : `Mở khóa (${selectedUserIds.size})`}</span>
                  </button>
                </div>
              </div>
            </div>
          )}
          </>
          )}
        </div>

  );
};
