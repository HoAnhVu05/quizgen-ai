import React, { useEffect, useMemo, useState } from 'react';
import {
  Crown,
  Lock,
  Search,
  Unlock,
  UserPlus,
  Users,
  Download,
  Upload,
  X,
  Layers,
} from 'lucide-react';
import { UserProfile, UserRole } from '../../types';
import { AdminGrantPlanModal } from './AdminGrantPlanModal';
import { AdminResetPasswordModal } from './AdminResetPasswordModal';
import { AdminImportUsersModal } from './AdminImportUsersModal';
import { AdminSoftDeleteModal } from './AdminSoftDeleteModal';
import { AdminLecturerProofModal } from './AdminLecturerProofModal';
import { RadialRingsCard, SemiGaugeCard, VerticalBarChartCard } from './AdminMiniCharts';
import { AdminPaginationBar } from './AdminPaginationBar';
import { useAdminUsersActions } from './users/useAdminUsersActions';
import { AdminUsersTable } from './users/AdminUsersTable';
import { AdminUsersBulkModals } from './users/AdminUsersBulkModals';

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

  const deletedUsersCount = usersList.filter((u) => u.status === 'deleted').length;
  const pendingApprovalCount = usersList.filter((u) => u.status === 'pending_approval' || u.verificationStatus === 'pending').length;
  const activeDirectoryCount = usersList.length - deletedUsersCount;

  const filteredUsers = usersList.filter((u) => {
    const matchSearch =
      (u.fullName || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.email || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.department || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchRole = roleFilter === 'all' || u.role === roleFilter;
    const userStatus = u.status || 'active';
    const matchStatus =
      statusFilter === 'deleted' ? userStatus === 'deleted'
        : statusFilter === 'pending_approval' ? userStatus === 'pending_approval' || u.verificationStatus === 'pending'
        : statusFilter === 'all' ? userStatus !== 'deleted' : userStatus === statusFilter;
    return matchSearch && matchRole && matchStatus;
  });

  const safeUserPage = Math.min(currentPage, Math.max(1, Math.ceil(filteredUsers.length / pageSize)));
  const paginatedUsers = filteredUsers.slice((safeUserPage - 1) * pageSize, safeUserPage * pageSize);

  const act = useAdminUsersActions({
    usersList, currentUser, filteredUsers, handleDeleteUser, handleRestoreUser, onReloadUsers, onShowToast,
  });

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

  const directoryTotal = userAnalytics.activeCnt + userAnalytics.lockedCnt;
  const activePct = directoryTotal > 0 ? Math.round((userAnalytics.activeCnt / directoryTotal) * 100) : 0;
  const paidCnt = userAnalytics.tierCounts.PRO_MONTH + userAnalytics.tierCounts.PRO_YEAR + userAnalytics.tierCounts.ENTERPRISE;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0"><Users className="w-[18px] h-[18px]" /></div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">Người dùng &amp; Phân quyền</h3>
              <span className="text-xs font-semibold text-slate-400">• {activeDirectoryCount} tài khoản{deletedUsersCount > 0 ? ` (${deletedUsersCount} trong Thùng rác)` : ''}</span>
            </div>
            <p className="text-[11px] text-slate-500">Quản lý danh bạ, vai trò RBAC, gói cước và quyền truy cập hệ thống</p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <div className="inline-flex items-center bg-white border border-slate-200/90 rounded-xl p-1 gap-0.5 shadow-sm">
            {onSwitchToRbac && (
              <button type="button" data-testid="admin-users-rbac-btn" onClick={onSwitchToRbac} title="Ma trận phân quyền RBAC" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50/70 transition-colors cursor-pointer"><Layers className="w-4 h-4" /></button>
            )}
            <button type="button" data-testid="admin-users-import-btn" onClick={() => act.setIsImportModalOpen(true)} title="Nạp danh sách từ file Excel" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50/70 transition-colors cursor-pointer"><Upload className="w-4 h-4" /></button>
            <button type="button" data-testid="admin-users-export-btn" onClick={act.handleExportExcel} title={`Xuất danh sách Excel${act.selectedUserIds.size > 0 ? ` (${act.selectedUserIds.size} đã chọn)` : ''}`} className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-emerald-600 hover:bg-emerald-50/70 transition-colors cursor-pointer relative">
              <Download className="w-4 h-4" />
              {act.selectedUserIds.size > 0 && <span className="absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-emerald-600 text-white text-[9px] font-bold flex items-center justify-center">{act.selectedUserIds.size}</span>}
            </button>
          </div>
          <button type="button" data-testid="admin-users-add-btn" onClick={() => setShowAddUserModal(true)} title="Thêm tài khoản mới" className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#008689] hover:bg-[#007073] text-white font-bold text-xs rounded-xl transition-all shadow-sm cursor-pointer"><UserPlus className="w-3.5 h-3.5" /><span>Thêm mới</span></button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
        <VerticalBarChartCard title="Phân Bổ Theo Gói Cước" subtitle="Tỷ trọng tài khoản thực tế trong auth.db" data={[{ label: 'FREE', value: userAnalytics.tierCounts.FREE, color: '#94a3b8' }, { label: 'PRO Tháng', value: userAnalytics.tierCounts.PRO_MONTH, color: '#008689' }, { label: 'PRO Năm', value: userAnalytics.tierCounts.PRO_YEAR, color: '#f59e0b' }, { label: 'Enterprise', value: userAnalytics.tierCounts.ENTERPRISE, color: '#6366f1' }]} valueFormatter={(v) => `${v} TK`} />
        <SemiGaugeCard title="Sức Khỏe Tài Khoản" subtitle="Tỷ lệ tài khoản đang hoạt động & trả phí" percent={activePct} displayValue={`${activePct}%`} displaySub={`${userAnalytics.activeCnt}/${directoryTotal} hoạt động`} color="#10b981" footerStats={[{ label: 'Gói trả phí', value: `${paidCnt} TK`, tone: 'text-[#008689]' }, { label: 'Đang bị khóa', value: `${userAnalytics.lockedCnt} TK`, tone: userAnalytics.lockedCnt > 0 ? 'text-rose-600' : 'text-slate-600' }]} />
        <RadialRingsCard title="Cơ Cấu Vai Trò Hệ Thống" subtitle="Phân quyền thực tế theo chức danh" centerLabel="Tài khoản" data={[{ label: 'Giảng viên', value: userAnalytics.roleCounts.lecturer, color: '#008689' }, { label: 'Trưởng bộ môn', value: userAnalytics.roleCounts.head_of_department, color: '#6366f1' }, { label: 'Quản trị viên', value: userAnalytics.roleCounts.admin, color: '#dc2626' }]} valueFormatter={(v) => `${v}`} />
      </div>

      <div className="bg-white border border-slate-200/80 rounded-2xl shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-100 flex flex-col xl:flex-row xl:items-center justify-between gap-2">
          <div className="relative w-full xl:w-52 2xl:w-64 shrink-0">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input type="text" data-testid="admin-users-search-input" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} placeholder="Tìm tên, email, khoa..." className="w-full bg-slate-50/80 border border-slate-200/80 rounded-xl pl-9 pr-7 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-all" />
            {searchQuery && <button type="button" data-testid="admin-users-search-clear-btn" onClick={() => setSearchQuery('')} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer" title="Xóa từ khóa"><X className="w-3.5 h-3.5" /></button>}
          </div>
          <div className="flex items-center gap-1.5 flex-wrap xl:flex-nowrap overflow-x-auto">
            <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl shrink-0">
              {[{ id: 'all', label: 'Tất cả' }, { id: 'lecturer', label: 'Giảng viên' }, { id: 'head_of_department', label: 'Trưởng BM' }, { id: 'student', label: 'HS / SV' }, { id: 'admin', label: 'Admin' }].map((pill) => (
                <button key={pill.id} type="button" data-testid={`admin-users-role-${pill.id}-btn`} onClick={() => setRoleFilter(pill.id as any)} className={`px-2 py-1 rounded-lg text-[11px] font-semibold whitespace-nowrap transition-all cursor-pointer ${roleFilter === pill.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>{pill.label}</button>
              ))}
            </div>
            <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl shrink-0">
              {[{ id: 'all', label: 'Mọi TT', dot: '' }, { id: 'active', label: 'Hoạt động', dot: 'bg-emerald-500' }, { id: 'pending_approval', label: `Chờ duyệt (${pendingApprovalCount})`, dot: 'bg-sky-500' }, { id: 'locked', label: 'Đã khóa', dot: 'bg-rose-500' }, { id: 'deleted', label: `Thùng rác (${deletedUsersCount})`, dot: 'bg-amber-500' }].map((st) => (
                <button key={st.id} type="button" data-testid={`admin-users-status-${st.id}-btn`} onClick={() => { setStatusFilter(st.id as any); act.setSelectedUserIds(new Set()); }} className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold whitespace-nowrap transition-all cursor-pointer ${statusFilter === st.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>
                  {st.dot && <span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />}<span>{st.label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>

        {statusFilter === 'deleted' && (
          <div className="mx-4 mt-3 flex items-center justify-between gap-3 bg-amber-50 border border-amber-200 rounded-xl px-4 py-2.5 text-xs text-amber-900">
            <div><strong>Thùng rác tài khoản (Xóa mềm — Cách 1):</strong> Toàn bộ đề thi, ngân hàng câu hỏi, giáo trình, RAG và gói cước của các tài khoản này vẫn được <strong>bảo lưu nguyên vẹn</strong>. Bấm <strong>Khôi phục</strong> để kích hoạt lại tài khoản ngay.</div>
            <button type="button" data-testid="admin-users-trash-back-btn" onClick={() => setStatusFilter('all')} className="shrink-0 px-3 py-1 rounded-lg bg-white hover:bg-amber-100 border border-amber-300 text-amber-900 font-bold text-[11px] transition-colors cursor-pointer">Quay lại</button>
          </div>
        )}

        {act.selectedUserIds.size > 0 && (
          <div className="px-4 py-2 bg-slate-900 text-white flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs"><span className="inline-flex items-center justify-center min-w-5 h-5 px-1.5 rounded-md bg-[#008689] text-white font-bold text-[11px]">{act.selectedUserIds.size}</span><span className="text-slate-300">đã chọn</span></div>
            <div className="flex items-center gap-1">
              <button type="button" data-testid="admin-users-bulk-grant-btn" onClick={() => act.setIsBulkGrantModalOpen(true)} title="Cấp gói hàng loạt" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-amber-400 hover:bg-white/10 transition-colors cursor-pointer"><Crown className="w-4 h-4" /></button>
              <button type="button" data-testid="admin-users-bulk-lock-btn" onClick={() => act.setIsBulkLockModalOpen(true)} title="Khóa tài khoản hàng loạt" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-rose-400 hover:bg-white/10 transition-colors cursor-pointer"><Lock className="w-4 h-4" /></button>
              <button type="button" data-testid="admin-users-bulk-unlock-btn" onClick={() => act.setIsBulkUnlockModalOpen(true)} disabled={act.isProcessingBulk} title="Mở khóa tài khoản hàng loạt" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-400 hover:bg-white/10 transition-colors disabled:opacity-50 cursor-pointer"><Unlock className="w-4 h-4" /></button>
              <div className="h-4 w-px bg-white/15 mx-1" />
              <button type="button" data-testid="admin-users-bulk-clear-btn" onClick={() => act.setSelectedUserIds(new Set())} title="Bỏ chọn tất cả" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
          </div>
        )}

        <AdminUsersTable
          filteredUsers={filteredUsers} paginatedUsers={paginatedUsers} selectedUserIds={act.selectedUserIds}
          isCurrentRootAdmin={isCurrentRootAdmin} isLoadingUserDetails={isLoadingUserDetails} restoringUserId={act.restoringUserId}
          onToggleSelectAll={act.handleToggleSelectAll} onToggleSelect={act.handleToggleSelect}
          onChangeRole={handleChangeRole} onOpenGrantPlan={act.setGrantPlanUser} onOpenProofReview={setProofReviewUser}
          onViewUserDetails={handleViewUserDetails} onTriggerRestore={(u) => void act.handleTriggerRestore(u)}
          onRequestPermanentDelete={act.setPermanentDeleteTarget} onOpenResetPassword={act.setResetPasswordUser}
          onUnlockUser={handleUnlockUser} onOpenLockModal={handleOpenLockModal} onRequestSoftDelete={act.setSoftDeleteTarget}
          hasRestoreHandler={Boolean(handleRestoreUser)} hasPermanentDeleteHandler={Boolean(handlePermanentDeleteUser)}
        />
        <AdminPaginationBar totalItems={filteredUsers.length} currentPage={safeUserPage} pageSize={pageSize} onPageChange={setCurrentPage} onPageSizeChange={setPageSize} itemLabel="người dùng" testIdPrefix="admin-users" />
      </div>

      {act.grantPlanUser && <AdminGrantPlanModal user={act.grantPlanUser} isOpen={!!act.grantPlanUser} onClose={() => act.setGrantPlanUser(null)} onGrantPlan={act.handleGrantPlanSubmit} />}
      {act.resetPasswordUser && <AdminResetPasswordModal user={act.resetPasswordUser} currentUser={currentUser} isOpen={!!act.resetPasswordUser} onClose={() => act.setResetPasswordUser(null)} onResetPassword={act.handleResetPasswordSubmit} />}
      {act.softDeleteTarget && <AdminSoftDeleteModal user={act.softDeleteTarget} isOpen={!!act.softDeleteTarget} isSubmitting={act.isSoftDeleting} onClose={() => act.setSoftDeleteTarget(null)} onConfirm={act.handleConfirmSoftDelete} />}
      {act.isImportModalOpen && <AdminImportUsersModal isOpen={act.isImportModalOpen} onClose={() => act.setIsImportModalOpen(false)} onSuccess={() => { if (onReloadUsers) onReloadUsers(); }} actorEmail={currentUser?.email} />}

      <AdminUsersBulkModals
        selectedCount={act.selectedUserIds.size} isProcessingBulk={act.isProcessingBulk}
        isBulkGrantModalOpen={act.isBulkGrantModalOpen} setIsBulkGrantModalOpen={act.setIsBulkGrantModalOpen}
        bulkGrantPlan={act.bulkGrantPlan} setBulkGrantPlan={act.setBulkGrantPlan}
        bulkGrantDuration={act.bulkGrantDuration} setBulkGrantDuration={act.setBulkGrantDuration}
        bulkGrantReason={act.bulkGrantReason} setBulkGrantReason={act.setBulkGrantReason}
        onBulkGrantSubmit={act.handleBulkGrantSubmit}
        isBulkLockModalOpen={act.isBulkLockModalOpen} setIsBulkLockModalOpen={act.setIsBulkLockModalOpen}
        bulkLockType={act.bulkLockType} setBulkLockType={act.setBulkLockType}
        bulkLockDuration={act.bulkLockDuration} setBulkLockDuration={act.setBulkLockDuration}
        bulkLockReason={act.bulkLockReason} setBulkLockReason={act.setBulkLockReason}
        onBulkLockSubmit={act.handleBulkLockSubmit}
        isBulkUnlockModalOpen={act.isBulkUnlockModalOpen} setIsBulkUnlockModalOpen={act.setIsBulkUnlockModalOpen}
        onBulkUnlockSubmit={act.handleBulkUnlockSubmit}
        permanentDeleteTarget={act.permanentDeleteTarget} setPermanentDeleteTarget={act.setPermanentDeleteTarget}
        isPermanentDeleting={act.isPermanentDeleting} setIsPermanentDeleting={act.setIsPermanentDeleting}
        onPermanentDelete={handlePermanentDeleteUser}
      />

      <AdminLecturerProofModal user={proofReviewUser as any} actorEmail={currentUser?.email || 'quizgen.ai.team@gmail.com'} onClose={() => setProofReviewUser(null)} onDone={() => onReloadUsers?.()} onShowToast={onShowToast} />
    </div>
  );
};
