import React, { useState } from 'react';
import { CheckCircle2, Laptop, LogOut, ShieldCheck, Trash2 } from 'lucide-react';
import { UserProfile } from '../../types';
import { ChangePasswordSection } from './ChangePasswordSection';
import { SelfDeleteAccountModal } from './SelfDeleteAccountModal';

export interface ProfileSecurityTabProps {
  currentUser: UserProfile | null;
  isStudent: boolean;
  isRevokingSessions: boolean;
  onRevokeOtherSessions: () => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const ProfileSecurityTab: React.FC<ProfileSecurityTabProps> = ({
  currentUser,
  isStudent,
  isRevokingSessions,
  onRevokeOtherSessions,
  onShowToast,
}) => {
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  const isProtectedAdmin =
    currentUser?.role === 'admin' ||
    (currentUser?.email || '').trim().toLowerCase() === 'quizgen.ai.team@gmail.com';

  return (
  <div className="space-y-4">
    <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-[#008689]" />
          <span className="text-xs font-bold text-slate-800">Cơ chế xác thực tài khoản</span>
        </div>
        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800 border border-teal-200">
          {currentUser?.authProvider === 'google' ? 'Google OAuth 2.0' : 'Mật khẩu cục bộ (Bcrypt)'}
        </span>
      </div>
      <p className="text-xs text-slate-600">
        Tài khoản của bạn được bảo vệ qua hệ thống bảo mật cấp cổng API Gateway với phiên làm việc JWT có chữ ký điện tử an toàn.
      </p>
    </div>

    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-1">
        <span className="text-[11px] font-semibold text-slate-400 uppercase">Quyền hạn trong hệ thống</span>
        <p className="text-xs font-bold text-slate-800">
          {currentUser?.role === 'admin'
            ? 'Quản trị viên (Toàn quyền)'
            : isStudent
            ? 'Học sinh / Sinh viên (Học tập & Thi thử)'
            : 'Giảng viên (Khảo thí & Đề thi)'}
        </p>
      </div>

      <div className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-1">
        <span className="text-[11px] font-semibold text-slate-400 uppercase">Trạng thái bảo vệ 2 lớp</span>
        <p className="text-xs font-bold text-emerald-600 flex items-center gap-1">
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>Đã kích hoạt bảo vệ</span>
        </p>
      </div>
    </div>

    {/* Đổi mật khẩu tài khoản */}
    <ChangePasswordSection currentUser={currentUser} onShowToast={onShowToast} />

    {/* Quản lý phiên đăng nhập & Thiết bị */}
    <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Laptop className="w-5 h-5 text-indigo-600" />
          <span className="text-xs font-bold text-slate-800">Quản lý phiên đăng nhập &amp; Thiết bị</span>
        </div>
        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200 flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          Thiết bị này đang hoạt động
        </span>
      </div>
      <p className="text-xs text-slate-600 leading-relaxed">
        Nếu Thầy/Cô từng đăng nhập tài khoản tại máy tính trường, thư viện hoặc thiết bị công cộng và quên đăng xuất, Thầy/Cô có thể thu hồi quyền truy cập từ xa để bảo vệ đề thi.
      </p>
      <div className="pt-1 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 border-t border-slate-200/60">
        <span className="text-[11px] text-slate-500">
          Phiên hiện tại trên máy này vẫn được duy trì an toàn.
        </span>
        <button
          type="button"
          data-testid="profile-revoke-sessions-btn"
          onClick={onRevokeOtherSessions}
          disabled={isRevokingSessions}
          className="px-3.5 py-2 rounded-xl text-xs font-bold bg-white hover:bg-rose-50 text-rose-700 hover:text-rose-800 border border-rose-200 hover:border-rose-300 shadow-sm transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50 self-end sm:self-auto"
        >
          <LogOut className="w-3.5 h-3.5 text-rose-600" />
          <span>{isRevokingSessions ? 'Đang xử lý...' : 'Đăng xuất khỏi tất cả các thiết bị khác'}</span>
        </button>
      </div>
    </div>

    {!isProtectedAdmin && (
      <div className="p-4 rounded-xl bg-white border border-slate-200 space-y-2.5">
        <div className="flex items-center gap-2">
          <Trash2 className="w-4 h-4 text-slate-400" />
          <span className="text-xs font-bold text-slate-800">Xóa tài khoản vĩnh viễn</span>
        </div>
        <p className="text-[11px] text-slate-500 leading-relaxed">
          Thực hiện quyền xóa dữ liệu cá nhân theo Nghị định 13/2023/NĐ-CP. Toàn bộ phiên đăng nhập bị thu hồi và thông tin định danh cá nhân sẽ bị ẩn danh hóa không thể hoàn tác.
        </p>
        <div className="flex justify-end pt-1">
          <button
            type="button"
            data-testid="profile-security-delete-account-btn"
            onClick={() => setIsDeleteModalOpen(true)}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-white text-slate-600 border border-slate-200 hover:border-red-300 hover:text-red-600 hover:bg-red-50/60 transition-colors inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Xóa tài khoản</span>
          </button>
        </div>
      </div>
    )}

    <SelfDeleteAccountModal
      isOpen={isDeleteModalOpen}
      currentUser={currentUser}
      onClose={() => setIsDeleteModalOpen(false)}
      onShowToast={onShowToast}
    />
  </div>
  );
};
