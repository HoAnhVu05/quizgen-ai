import React, { useState } from 'react';
import { UserProfile, ScreenId, UserRole } from '../../../types';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { useAdminUserInspection } from './useAdminUserInspection';

export type UserDetailsTabId =
  | 'overview'
  | 'tokens'
  | 'permissions'
  | 'documents'
  | 'questions'
  | 'exams'
  | 'logins'
  | 'audits'
  | 'subscriptions';

interface UseAdminUserActionsParams {
  currentUser: UserProfile | null;
  isCurrentRootAdmin: boolean;
  rootAdminEmail: string;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onCurrentUserChange?: (user: UserProfile) => void;
  loadAllRealData: () => Promise<void>;
}

export function useAdminUserActions({
  currentUser,
  isCurrentRootAdmin,
  rootAdminEmail,
  onNavigate,
  onShowToast,
  onCurrentUserChange,
  loadAllRealData,
}: UseAdminUserActionsParams) {
  const inspection = useAdminUserInspection(onShowToast);

  const [showLockModal, setShowLockModal] = useState(false);
  const [targetUserForLock, setTargetUserForLock] = useState<UserProfile | null>(null);
  const [lockType, setLockType] = useState<'temporary' | 'permanent'>('temporary');
  const [lockReason, setLockReason] = useState('');
  const [lockedUntil, setLockedUntil] = useState('');
  const [isSubmittingLock, setIsSubmittingLock] = useState(false);

  const [showAddUserModal, setShowAddUserModal] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [newName, setNewName] = useState('');
  const [newTitle, setNewTitle] = useState('TS.');
  const [newDept, setNewDept] = useState('Khoa Công nghệ Thông tin');
  const [newRole, setNewRole] = useState<'lecturer' | 'head_of_department' | 'admin'>('lecturer');
  const [newPass, setNewPass] = useState('');

  const handleOpenLockModal = (target: UserProfile) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast('warning', 'Không thể khóa Super Admin', 'Tài khoản Quản trị viên chính thức (quizgen.ai.team@gmail.com) được bảo vệ tối cao.');
      return;
    }
    setTargetUserForLock(target);
    setLockType('temporary');
    setLockReason('');
    const default24h = new Date(Date.now() + 24 * 60 * 60 * 1000);
    setLockedUntil(new Date(default24h.getTime() - default24h.getTimezoneOffset() * 60000).toISOString().slice(0, 16));
    setShowLockModal(true);
  };

  const handleSetLockPresetMinutes = (minutes: number) => {
    const targetDate = new Date(Date.now() + minutes * 60 * 1000);
    setLockedUntil(new Date(targetDate.getTime() - targetDate.getTimezoneOffset() * 60000).toISOString().slice(0, 16));
  };

  const handleConfirmLockUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetUserForLock) return;
    if (!lockReason.trim()) {
      onShowToast('warning', 'Thiếu lý do', 'Vui lòng nhập lý do khóa tài khoản.');
      return;
    }
    let finalLockedUntil: string | null = null;
    if (lockType === 'temporary') {
      if (!lockedUntil) {
        onShowToast('warning', 'Thiếu thời gian', 'Vui lòng chọn ngày giờ tự động mở khóa.');
        return;
      }
      const parsedLocal = new Date(lockedUntil);
      if (isNaN(parsedLocal.getTime()) || parsedLocal.getTime() <= Date.now()) {
        onShowToast('warning', 'Thời gian không hợp lệ', 'Thời gian tự động mở khóa phải lớn hơn thời điểm hiện tại.');
        return;
      }
      finalLockedUntil = parsedLocal.toISOString().replace('T', ' ').slice(0, 19);
    }
    setIsSubmittingLock(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${targetUserForLock.id}/lock`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lock_type: lockType, lock_reason: lockReason.trim(), locked_until: finalLockedUntil }),
      });
      if (res.ok) {
        await res.json();
        onShowToast('success', 'Đã khóa tài khoản thành công', `Tài khoản ${targetUserForLock.email} đã bị ${lockType === 'temporary' ? 'tạm khóa' : 'khóa vĩnh viễn'}. Phiên làm việc của người này đã bị thu hồi ngay lập tức!`);
        setShowLockModal(false);
        setTargetUserForLock(null);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi khóa tài khoản', err.detail || 'Không thể khóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    } finally {
      setIsSubmittingLock(false);
    }
  };

  const handleUnlockUser = async (target: UserProfile) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/unlock`, { method: 'POST' });
      if (res.ok) {
        onShowToast('success', 'Đã mở khóa tài khoản', `Tài khoản ${target.email} đã được mở khóa khôi phục quyền truy cập bình thường.`);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi mở khóa', err.detail || 'Không thể mở khóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  const handleChangeRole = async (target: UserProfile, newRole: UserRole) => {
    const targetEmail = target.email.toLowerCase();
    if (targetEmail === rootAdminEmail) {
      onShowToast('warning', 'Không thể đổi quyền', 'Tài khoản Super Admin không thể bị hạ quyền.');
      return;
    }
    if (newRole === 'admin' && !isCurrentRootAdmin) {
      onShowToast('error', 'Hạn chế phân quyền', 'Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền cấp vai trò Quản trị viên (Admin).');
      return;
    }
    if (target.role === 'admin' && !isCurrentRootAdmin && targetEmail !== (currentUser?.email || '').toLowerCase()) {
      onShowToast('error', 'Hạn chế phân quyền', 'Chỉ tài khoản Quản trị viên chính gốc mới có quyền thay đổi vai trò của Quản trị viên khác.');
      return;
    }
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: newRole, actor_email: currentUser?.email || '' }),
      });
      if (res.ok) {
        const roleLabels: Record<string, string> = {
          admin: 'Quản trị viên (Admin)',
          head_of_department: 'Trưởng bộ môn (HOD)',
          lecturer: 'Giảng viên (Lecturer)',
        };
        onShowToast('info', 'Đã cập nhật phân quyền', `Tài khoản ${target.fullName} (${target.email}) đã chuyển sang vai trò: ${roleLabels[newRole]}.`);
        if (target.id === currentUser?.id || targetEmail === (currentUser?.email || '').toLowerCase()) {
          const updatedUser: UserProfile = { ...currentUser!, role: newRole, roleLabel: roleLabels[newRole] };
          localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
          if (onCurrentUserChange) onCurrentUserChange(updatedUser);
          if (newRole !== 'admin') {
            onNavigate('dashboard');
            return;
          }
        } else {
          localStorage.setItem('quizgen_role_sync', JSON.stringify({ userId: target.id, email: target.email, newRole, timestamp: Date.now() }));
        }
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi phân quyền', err.detail || 'Không thể cập nhật vai trò.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  const handleDeleteUser = async (target: UserProfile, reason?: string) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast('warning', 'Không thể xóa', 'Không thể xóa tài khoản Quản trị viên tối cao.');
      return;
    }
    try {
      const params = new URLSearchParams();
      if (reason && reason.trim()) params.set('reason', reason.trim());
      if (currentUser?.email) params.set('actor_email', currentUser.email);
      const qs = params.toString();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}${qs ? `?${qs}` : ''}`, { method: 'DELETE' });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast('success', 'Đã chuyển vào Thùng rác', data?.message || `Tài khoản ${target.email} đã được xóa mềm (dữ liệu vẫn được bảo lưu).`);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi xóa tài khoản', err.detail || 'Không thể xóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  const handleRestoreUser = async (target: UserProfile) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/restore`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com' }),
      });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast('success', 'Đã khôi phục tài khoản', data?.message || `Đã khôi phục tài khoản ${target.email} cùng toàn bộ dữ liệu.`);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi khôi phục', err.detail || 'Không thể khôi phục tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  const handlePermanentDeleteUser = async (target: UserProfile) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast('warning', 'Không thể xóa', 'Không thể xóa tài khoản Quản trị viên tối cao.');
      return;
    }
    try {
      const params = new URLSearchParams({ permanent: 'true' });
      if (currentUser?.email) params.set('actor_email', currentUser.email);
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}?${params.toString()}`, { method: 'DELETE' });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast('success', 'Đã xóa vĩnh viễn', data?.message || `Đã xóa vĩnh viễn tài khoản ${target.email} khỏi cơ sở dữ liệu.`);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi xóa vĩnh viễn', err.detail || 'Không thể xóa vĩnh viễn tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  const handleCreateNewUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEmail.trim() || !newName.trim()) {
      onShowToast('warning', 'Thiếu thông tin', 'Vui lòng nhập đầy đủ Email và Họ tên.');
      return;
    }
    const cleanEmail = newEmail.trim().toLowerCase();
    if (!newPass.trim() || newPass.trim().length < 8) {
      onShowToast('warning', 'Mật khẩu khởi tạo chưa hợp lệ', 'Vui lòng nhập mật khẩu khởi tạo tối thiểu 8 ký tự trước khi tạo tài khoản.');
      return;
    }
    if (newRole === 'admin' && !isCurrentRootAdmin) {
      onShowToast('error', 'Hạn chế phân quyền', 'Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền tạo thêm tài khoản vai trò Admin.');
      return;
    }
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: cleanEmail, full_name: newName.trim(), academic_title: newTitle,
          department: newDept, university: 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
          role: newRole, password: newPass, actor_email: currentUser?.email || '',
        }),
      });
      if (res.ok) {
        setShowAddUserModal(false);
        setNewEmail('');
        setNewName('');
        setNewPass('');
        onShowToast('success', 'Tạo tài khoản thành công', `Đã tạo tài khoản ${cleanEmail} vào Database thực tế với vai trò ${newRole}.`);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        const detailMsg = typeof err.detail === 'string' ? err.detail : Array.isArray(err.detail) ? err.detail.map((d: any) => d?.msg || '').filter(Boolean).join('; ') : '';
        onShowToast('error', 'Lỗi tạo tài khoản', detailMsg || `Không thể tạo tài khoản (HTTP ${res.status}).`);
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  return {
    ...inspection,
    showLockModal, setShowLockModal, targetUserForLock, setTargetUserForLock,
    lockType, setLockType, lockReason, setLockReason, lockedUntil, setLockedUntil,
    isSubmittingLock, showAddUserModal, setShowAddUserModal,
    newEmail, setNewEmail, newName, setNewName, newTitle, setNewTitle,
    newDept, setNewDept, newRole, setNewRole, newPass, setNewPass,
    handleOpenLockModal, handleSetLockPresetMinutes, handleConfirmLockUser,
    handleUnlockUser, handleChangeRole, handleDeleteUser, handleRestoreUser,
    handlePermanentDeleteUser, handleCreateNewUser,
  };
}
