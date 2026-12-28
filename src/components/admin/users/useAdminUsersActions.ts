import { useEffect, useState } from 'react';
import { UserProfile } from '../../../types';
import { GrantPlanPayload } from '../AdminGrantPlanModal';
import { ResetPasswordPayload } from '../AdminResetPasswordModal';
import {
  normalizeAllowlistedAscii,
  sanitizeStorageProfile,
  serializeSafeStorageObject,
} from '../../../utils/safeStorageValue';
import { exportUsersToExcel } from '../../../utils/userExcelHelper';
import apiClient from '../../../services/apiClient';

interface UseAdminUsersActionsParams {
  usersList: UserProfile[];
  currentUser: UserProfile | null;
  filteredUsers: UserProfile[];
  handleDeleteUser: (user: UserProfile, reason?: string) => Promise<void> | void;
  handleRestoreUser?: (user: UserProfile) => Promise<void> | void;
  onReloadUsers?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useAdminUsersActions({
  usersList,
  currentUser,
  filteredUsers,
  handleDeleteUser,
  handleRestoreUser,
  onReloadUsers,
  onShowToast,
}: UseAdminUsersActionsParams) {
  const [grantPlanUser, setGrantPlanUser] = useState<UserProfile | null>(null);
  const [resetPasswordUser, setResetPasswordUser] = useState<UserProfile | null>(null);
  const [softDeleteTarget, setSoftDeleteTarget] = useState<UserProfile | null>(null);
  const [isSoftDeleting, setIsSoftDeleting] = useState(false);
  const [restoringUserId, setRestoringUserId] = useState<string | null>(null);
  const [permanentDeleteTarget, setPermanentDeleteTarget] = useState<UserProfile | null>(null);
  const [isPermanentDeleting, setIsPermanentDeleting] = useState(false);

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
      await apiClient.post(`/admin/users/${payload.userId}/grant-plan`, {
        plan_tier: payload.planTier,
        duration_days: payload.durationDays,
        custom_quota_exams: payload.customQuotaExams,
        custom_quota_storage_mb: payload.customQuotaStorageMb,
        reason: payload.reason,
        actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com',
      });
      const target = usersList.find((u) => u.id === payload.userId || u.email === payload.userEmail);
      if (target) target.planTier = payload.planTier;
      if (currentUser && (currentUser.id === payload.userId || currentUser.email.toLowerCase() === payload.userEmail.toLowerCase())) {
        const updated = sanitizeStorageProfile<UserProfile>({ ...currentUser, planTier: payload.planTier.toUpperCase() });
        if (updated) localStorage.setItem('quizgen_user', JSON.stringify(updated));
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

      const isSelf = currentUser && (currentUser.id === payload.userId || currentUser.email?.toLowerCase() === payload.userEmail?.toLowerCase());
      const resData = res?.data || res || {};
      const revokedCount = resData.revokedSessionsCount || 0;
      const successMsg = isSelf
        ? `Đã cập nhật mật khẩu mới cho tài khoản Quản trị viên của bạn thành công!${payload.revokeOtherSessions ? ` Đã thu hồi ${revokedCount} phiên trên các thiết bị khác.` : ''}`
        : `Đã đặt lại mật khẩu cho tài khoản ${payload.userEmail} thành công!${payload.revokeOtherSessions ? ` Đã đăng xuất tài khoản khỏi các thiết bị khác.` : ''}`;
      onShowToast?.('success', 'Đặt lại mật khẩu thành công', successMsg);
      setResetPasswordUser(null);
      if (onReloadUsers) onReloadUsers();
    } catch (err: any) {
      const errMsg = err?.response?.data?.detail || err?.message || 'Không thể đặt lại mật khẩu. Vui lòng thử lại.';
      onShowToast?.('error', 'Lỗi đặt lại mật khẩu', errMsg);
      throw new Error(errMsg);
    }
  };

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
      if (next.has(uid)) next.delete(uid);
      else next.add(uid);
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
          bulkLockDuration === '5m' ? 5 : bulkLockDuration === '15m' ? 15
            : bulkLockDuration === '1h' ? 60 : bulkLockDuration === '24h' ? 24 * 60
            : bulkLockDuration === '7d' ? 7 * 24 * 60 : 72 * 60;
        lockedUntil = new Date(Date.now() + mins * 60 * 1000).toISOString().replace('T', ' ').slice(0, 19);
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

  useEffect(() => {
    if (!onReloadUsers) return;
    let earliestRemainingMs: number | null = null;
    const nowMs = Date.now();
    for (const u of usersList) {
      if (u.status === 'locked' && u.lockType === 'temporary' && u.lockedUntil) {
        const raw = String(u.lockedUntil).trim();
        const iso = raw.includes('T') ? (raw.endsWith('Z') || raw.includes('+') ? raw : `${raw}Z`) : `${raw.replace(' ', 'T')}Z`;
        const untilMs = Date.parse(iso);
        if (!isNaN(untilMs)) {
          const remaining = untilMs - nowMs;
          if (earliestRemainingMs === null || remaining < earliestRemainingMs) earliestRemainingMs = remaining;
        }
      }
    }
    if (earliestRemainingMs === null) return;
    const timer = window.setTimeout(() => onReloadUsers(), Math.max(1500, Math.min(earliestRemainingMs + 1500, 2_147_000_000)));
    return () => window.clearTimeout(timer);
  }, [usersList, onReloadUsers]);

  return {
    grantPlanUser, setGrantPlanUser, resetPasswordUser, setResetPasswordUser,
    softDeleteTarget, setSoftDeleteTarget, isSoftDeleting, restoringUserId,
    permanentDeleteTarget, setPermanentDeleteTarget, isPermanentDeleting, setIsPermanentDeleting,
    selectedUserIds, setSelectedUserIds, isImportModalOpen, setIsImportModalOpen,
    isBulkGrantModalOpen, setIsBulkGrantModalOpen, bulkGrantPlan, setBulkGrantPlan,
    bulkGrantDuration, setBulkGrantDuration, bulkGrantReason, setBulkGrantReason,
    isBulkLockModalOpen, setIsBulkLockModalOpen, isBulkUnlockModalOpen, setIsBulkUnlockModalOpen,
    bulkLockType, setBulkLockType, bulkLockDuration, setBulkLockDuration,
    bulkLockReason, setBulkLockReason, isProcessingBulk,
    handleGrantPlanSubmit, handleResetPasswordSubmit, handleConfirmSoftDelete,
    handleTriggerRestore, handleToggleSelectAll, handleToggleSelect,
    handleExportExcel, handleBulkGrantSubmit, handleBulkLockSubmit, handleBulkUnlockSubmit,
  };
}
