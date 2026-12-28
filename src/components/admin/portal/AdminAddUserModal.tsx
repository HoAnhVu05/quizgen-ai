import React from 'react';
import { UserPlus, X } from 'lucide-react';

interface AdminAddUserModalProps {
  isOpen: boolean;
  isCurrentRootAdmin: boolean;
  newEmail: string;
  setNewEmail: (val: string) => void;
  newName: string;
  setNewName: (val: string) => void;
  newTitle: string;
  setNewTitle: (val: string) => void;
  newDept: string;
  setNewDept: (val: string) => void;
  newRole: 'lecturer' | 'head_of_department' | 'admin';
  setNewRole: (val: 'lecturer' | 'head_of_department' | 'admin') => void;
  newPass: string;
  setNewPass: (val: string) => void;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminAddUserModal: React.FC<AdminAddUserModalProps> = ({
  isOpen,
  isCurrentRootAdmin,
  newEmail,
  setNewEmail,
  newName,
  setNewName,
  newTitle,
  setNewTitle,
  newDept,
  setNewDept,
  newRole,
  setNewRole,
  newPass,
  setNewPass,
  onClose,
  onSubmit,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white border border-slate-200 rounded-2xl w-full max-w-md p-6 space-y-4 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2 text-[#da1c2d] font-bold text-sm">
            <UserPlus className="w-4 h-4" />
            <span>Thêm Tài Khoản Học Thuật Mới (PostgreSQL)</span>
          </div>
          <button
            type="button"
            data-testid="admin-add-user-close-btn"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={onSubmit} className="space-y-3 text-xs">
          <div>
            <label className="block text-slate-700 font-semibold mb-1">Email tài khoản (*)</label>
            <input
              type="email"
              data-testid="admin-add-user-email-input"
              required
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="canbo@uth.edu.vn"
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
            />
          </div>

          <div>
            <label className="block text-slate-700 font-semibold mb-1">Họ và tên (*)</label>
            <input
              type="text"
              data-testid="admin-add-user-name-input"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="TS. Nguyễn Văn B"
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-700 font-semibold mb-1">Học hàm / Học vị</label>
              <select
                data-testid="admin-add-user-title-select"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none"
              >
                <option value="TS.">TS.</option>
                <option value="ThS.">ThS.</option>
                <option value="PGS. TS.">PGS. TS.</option>
                <option value="GS. TS.">GS. TS.</option>
                <option value="Admin">Admin</option>
              </select>
            </div>

            <div>
              <label className="block text-slate-700 font-semibold mb-1">Vai trò hệ thống</label>
              <select
                data-testid="admin-add-user-role-select"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value as any)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none"
              >
                <option value="lecturer">Giảng viên (Lecturer)</option>
                <option value="head_of_department">Trưởng bộ môn (HOD)</option>
                {isCurrentRootAdmin && (
                  <option value="admin">Quản trị viên (Admin)</option>
                )}
              </select>
              {!isCurrentRootAdmin && (
                <p className="text-[10px] text-slate-400 mt-1">
                  * Chỉ Quản trị viên chính gốc mới có thể tạo tài khoản Admin.
                </p>
              )}
            </div>
          </div>

          <div>
            <label className="block text-slate-700 font-semibold mb-1">Khoa / Bộ môn</label>
            <input
              type="text"
              data-testid="admin-add-user-dept-input"
              value={newDept}
              onChange={(e) => setNewDept(e.target.value)}
              placeholder="Khoa Công nghệ Thông tin"
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
            />
          </div>

          <div>
            <label className="block text-slate-700 font-semibold mb-1">Mật khẩu khởi tạo</label>
            <input
              type="text"
              data-testid="admin-add-user-password-input"
              value={newPass}
              onChange={(e) => setNewPass(e.target.value)}
              placeholder="Nhập mật khẩu khởi tạo (tối thiểu 8 ký tự)"
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 font-mono outline-none focus:border-[#da1c2d] focus:bg-white"
            />
          </div>

          <div className="pt-2 flex justify-end gap-2">
            <button
              type="button"
              data-testid="admin-add-user-cancel-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="admin-add-user-submit-btn"
              className="px-4 py-2 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold"
            >
              Tạo Tài Khoản
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
