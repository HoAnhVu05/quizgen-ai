import React from 'react';
import {
  Crown,
  Eye,
  Lock,
  RotateCcw,
  Trash2,
  Unlock,
  Users,
  FileCheck,
} from 'lucide-react';
import { UserProfile, UserRole } from '../../../types';
import { formatVietnameseDateTime } from '../../../utils/dateUtils';
import { openUserProfile } from '../../../utils/userProfileModalHelper';
import { UserAvatar } from '../../common/UserAvatar';

interface AdminUsersTableProps {
  filteredUsers: UserProfile[];
  paginatedUsers: UserProfile[];
  selectedUserIds: Set<string>;
  isCurrentRootAdmin: boolean;
  isLoadingUserDetails: boolean;
  restoringUserId: string | null;
  onToggleSelectAll: () => void;
  onToggleSelect: (uid: string) => void;
  onChangeRole: (user: UserProfile, newRole: UserRole) => void;
  onOpenGrantPlan: (user: UserProfile) => void;
  onOpenProofReview: (user: UserProfile) => void;
  onViewUserDetails: (user: UserProfile) => void;
  onTriggerRestore: (user: UserProfile) => void;
  onRequestPermanentDelete: (user: UserProfile) => void;
  onOpenResetPassword: (user: UserProfile) => void;
  onUnlockUser: (user: UserProfile) => void;
  onOpenLockModal: (user: UserProfile) => void;
  onRequestSoftDelete: (user: UserProfile) => void;
  hasRestoreHandler: boolean;
  hasPermanentDeleteHandler: boolean;
}

export const AdminUsersTable: React.FC<AdminUsersTableProps> = ({
  filteredUsers,
  paginatedUsers,
  selectedUserIds,
  isCurrentRootAdmin,
  isLoadingUserDetails,
  restoringUserId,
  onToggleSelectAll,
  onToggleSelect,
  onChangeRole,
  onOpenGrantPlan,
  onOpenProofReview,
  onViewUserDetails,
  onTriggerRestore,
  onRequestPermanentDelete,
  onOpenResetPassword,
  onUnlockUser,
  onOpenLockModal,
  onRequestSoftDelete,
  hasRestoreHandler,
  hasPermanentDeleteHandler,
}) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left text-xs text-slate-700">
      <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
        <tr>
          <th className="py-3 pl-4 pr-2 w-10 text-center">
            <input
              type="checkbox"
              data-testid="admin-users-select-all-checkbox"
              checked={filteredUsers.length > 0 && selectedUserIds.size === filteredUsers.length}
              onChange={onToggleSelectAll}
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
              u.role === 'admin' ? 'bg-rose-500'
                : u.role === 'head_of_department' ? 'bg-indigo-500'
                : u.role === 'student' ? 'bg-sky-500' : 'bg-[#008689]';

            return (
              <tr
                key={u.id || u.email}
                data-user-id={u.id}
                data-user-email={u.email.toLowerCase()}
                className={`group transition-colors ${
                  isSelected ? 'bg-teal-50/40'
                    : isDeleted ? 'bg-amber-50/35 hover:bg-amber-50/55'
                    : isLocked ? 'bg-rose-50/20 hover:bg-rose-50/40'
                    : 'hover:bg-slate-50/70'
                }`}
              >
                <td className="py-3 pl-4 pr-2 text-center">
                  <input
                    type="checkbox"
                    data-testid={`admin-users-select-${u.id || u.email}-checkbox`}
                    checked={isSelected}
                    onChange={() => onToggleSelect(u.id || u.email)}
                    className="rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                  />
                </td>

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
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-rose-100/80 text-rose-700 font-bold uppercase tracking-wide shrink-0">Root</span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-400 truncate">{u.email}</div>
                    </div>
                  </div>
                </td>

                <td className="py-3 px-4">
                  <div className="font-medium text-slate-700 truncate max-w-[200px]">
                    {u.academicTitle ? `${u.academicTitle} · ` : ''}{u.department || 'Khoa CNTT'}
                  </div>
                  <div className="text-[11px] text-slate-400 truncate max-w-[200px]">{u.university || 'ĐH GTVT TP.HCM (UTH)'}</div>
                </td>

                <td className="py-3 px-4">
                  {isDeleted ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-500">
                      <span className="w-1.5 h-1.5 rounded-full bg-slate-400" />
                      {u.roleLabel || (u.role === 'head_of_department' ? 'Trưởng bộ môn' : u.role === 'admin' ? 'Quản trị viên' : u.role === 'student' ? 'Học sinh / Sinh viên' : 'Giảng viên')}
                    </span>
                  ) : isSuperAdmin ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-700">
                      <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />Super Admin
                    </span>
                  ) : u.role === 'admin' && !isCurrentRootAdmin ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-700" title="Chỉ Quản trị viên chính gốc mới có quyền đổi vai trò Admin">
                      <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />Quản trị viên<Lock className="w-3 h-3 text-slate-400" />
                    </span>
                  ) : (
                    <div className="inline-flex items-center gap-1.5 px-2 py-1 -ml-2 rounded-lg hover:bg-slate-100 transition-colors">
                      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${roleDot}`} />
                      <select
                        data-testid={`admin-users-role-select-${u.id || u.email}`}
                        value={u.role}
                        onChange={(e) => onChangeRole(u, e.target.value as UserRole)}
                        className="bg-transparent text-[11px] font-semibold text-slate-700 outline-none cursor-pointer pr-1"
                      >
                        <option value="lecturer">Giảng viên</option>
                        <option value="head_of_department">Trưởng bộ môn</option>
                        <option value="student">Học sinh / Sinh viên</option>
                        {isCurrentRootAdmin ? (
                          <option value="admin">Quản trị viên</option>
                        ) : (
                          <option value="admin" disabled className="text-slate-400">Quản trị viên (Chỉ Admin gốc)</option>
                        )}
                      </select>
                    </div>
                  )}
                </td>

                <td className="py-3 px-4">
                  <button
                    type="button"
                    data-testid="admin-user-grant-plan-btn"
                    onClick={() => !isDeleted && onOpenGrantPlan(u)}
                    disabled={isDeleted}
                    title={isDeleted ? 'Khôi phục tài khoản để chỉnh sửa gói dịch vụ' : 'Nhấn để cấp gói hoặc điều chỉnh quota'}
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-bold transition-colors ${
                      isDeleted ? 'opacity-65 cursor-not-allowed' : 'cursor-pointer'
                    } ${
                      tierUpper === 'ENTERPRISE' ? 'bg-indigo-100/70 text-indigo-700 hover:bg-indigo-100'
                        : tierUpper === 'PRO_YEAR' ? 'bg-amber-100/80 text-amber-800 hover:bg-amber-100'
                        : tierUpper === 'PRO_MONTH' || tierUpper === 'PRO' ? 'bg-teal-100/70 text-[#008689] hover:bg-teal-100'
                        : tierUpper === 'STANDARD' ? 'bg-sky-100/70 text-sky-800 hover:bg-sky-100'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200/80'
                    }`}
                  >
                    {tierUpper !== 'FREE' && <Crown className="w-2.5 h-2.5 text-amber-500" />}
                    <span>{tierUpper}</span>
                  </button>
                </td>

                <td className="py-3 px-4">
                  {isDeleted ? (
                    <div title={u.deleteReason || 'Tài khoản đã chuyển vào Thùng rác'}>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-amber-700"><span className="w-1.5 h-1.5 rounded-full bg-amber-500" />Đã xóa (Thùng rác)</span>
                      {u.deleteReason && <div className="text-[10px] text-slate-500 max-w-[180px] truncate">{u.deleteReason}</div>}
                      {u.deletedAt && <div className="text-[10px] text-amber-700 font-mono">→ {formatVietnameseDateTime(u.deletedAt)}</div>}
                    </div>
                  ) : isLocked ? (
                    <div title={u.lockReason || 'Tài khoản đang bị khóa'}>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-600"><span className="w-1.5 h-1.5 rounded-full bg-rose-500" />{u.lockType === 'temporary' ? 'Tạm khóa' : 'Đã khóa'}</span>
                      {u.lockedUntil && <div className="text-[10px] text-slate-400 font-mono">→ {formatVietnameseDateTime(u.lockedUntil)}</div>}
                    </div>
                  ) : (u.status === 'pending_approval' || u.verificationStatus === 'pending') ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-sky-700"><span className="w-1.5 h-1.5 rounded-full bg-sky-500" />Chờ duyệt GV</span>
                  ) : (u.status === 'rejected' || u.verificationStatus === 'rejected') ? (
                    <span title={u.rejectReason || 'Hồ sơ giảng viên đã bị từ chối'} className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-600"><span className="w-1.5 h-1.5 rounded-full bg-rose-500" />Từ chối</span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700"><span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />Hoạt động</span>
                  )}
                </td>

                <td className="py-3 pl-4 pr-5 text-right">
                  <div className="inline-flex items-center justify-end gap-0.5">
                    {(u.status === 'pending_approval' || u.verificationStatus === 'pending') && (
                      <button type="button" data-testid="admin-user-review-proof-btn" onClick={() => onOpenProofReview(u)} title="Xem & duyệt minh chứng Giảng viên" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-amber-600 hover:text-amber-700 hover:bg-amber-50 transition-colors cursor-pointer"><FileCheck className="w-4 h-4" /></button>
                    )}
                    <button type="button" data-testid="admin-user-inspect-btn" onClick={() => onViewUserDetails(u)} disabled={isLoadingUserDetails} title="Chi tiết 360° & quản lý Token AI" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer disabled:opacity-40"><Eye className="w-4 h-4" /></button>

                    {isDeleted ? (
                      <>
                        {hasRestoreHandler && (
                          <button type="button" data-testid={`admin-users-restore-${u.id || u.email}-btn`} onClick={() => onTriggerRestore(u)} disabled={restoringUserId === (u.id || u.email)} title="Khôi phục tài khoản cùng toàn bộ dữ liệu từ Thùng rác" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50 transition-colors cursor-pointer disabled:opacity-50"><RotateCcw className={`w-4 h-4 ${restoringUserId === (u.id || u.email) ? 'animate-spin' : ''}`} /></button>
                        )}
                        {hasPermanentDeleteHandler && !isSuperAdmin && (
                          <button type="button" data-testid="admin-user-permanent-delete-btn" onClick={() => onRequestPermanentDelete(u)} title="Xóa vĩnh viễn tài khoản khỏi database (cho phép đăng ký lại)" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-rose-600 hover:text-rose-700 hover:bg-rose-50 transition-colors cursor-pointer"><Trash2 className="w-4 h-4" /></button>
                        )}
                      </>
                    ) : (
                      <>
                        <button type="button" data-testid="admin-user-reset-pwd-btn" onClick={() => onOpenResetPassword(u)} title="Đặt lại mật khẩu & quản lý phiên" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors cursor-pointer"><RotateCcw className="w-3.5 h-3.5" /></button>
                        {!isSuperAdmin && (
                          <>
                            {isLocked ? (
                              <button type="button" data-testid="admin-user-unlock-btn" onClick={() => onUnlockUser(u)} title="Mở khóa tài khoản" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-600 hover:bg-emerald-50 transition-colors cursor-pointer"><Unlock className="w-3.5 h-3.5" /></button>
                            ) : (
                              <button type="button" data-testid="admin-user-lock-btn" onClick={() => onOpenLockModal(u)} title="Khóa tài khoản" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-amber-600 hover:bg-amber-50 transition-colors cursor-pointer"><Lock className="w-3.5 h-3.5" /></button>
                            )}
                            <button type="button" data-testid="admin-user-delete-btn" onClick={() => onRequestSoftDelete(u)} title="Chuyển vào Thùng rác (Xóa mềm - có thể khôi phục)" className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"><Trash2 className="w-3.5 h-3.5" /></button>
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
);
