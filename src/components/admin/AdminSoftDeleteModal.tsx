import React, { useState, useEffect } from 'react';
import { Trash2, ShieldCheck, X } from 'lucide-react';
import { UserProfile } from '../../types';

interface AdminSoftDeleteModalProps {
  user: UserProfile | null;
  isOpen: boolean;
  isSubmitting?: boolean;
  onClose: () => void;
  onConfirm: (user: UserProfile, reason: string) => Promise<void> | void;
}

/** Modal xác nhận xóa mềm (Cách 1 - đưa vào Thùng rác, bảo lưu toàn bộ dữ liệu đa dịch vụ để có thể khôi phục) */
export const AdminSoftDeleteModal: React.FC<AdminSoftDeleteModalProps> = ({
  user,
  isOpen,
  isSubmitting = false,
  onClose,
  onConfirm,
}) => {
  const [reason, setReason] = useState('');

  useEffect(() => {
    if (isOpen) {
      setReason('');
    }
  }, [isOpen, user?.id]);

  if (!isOpen || !user) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onConfirm(user, reason.trim());
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col"
      >
        <div className="bg-gradient-to-r from-amber-50 to-rose-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-amber-500 text-white flex items-center justify-center shadow-sm">
              <Trash2 className="w-[18px] h-[18px]" />
            </div>
            <div>
              <h4 className="font-bold text-slate-900 text-sm">Đưa tài khoản vào Thùng rác</h4>
              <p className="text-[11px] text-slate-500">Cơ chế Xóa mềm (Soft Delete) — Bảo lưu dữ liệu</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-soft-delete-close-btn"
            onClick={onClose}
            disabled={isSubmitting}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/80 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-4 text-xs text-slate-700">
          <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200 space-y-1">
            <div className="font-bold text-slate-900 text-sm">{user.fullName || user.email}</div>
            <div className="font-mono text-[11px] text-slate-500">{user.email}</div>
            <div className="text-[11px] text-slate-500">
              {user.department || 'Khoa Công nghệ Thông tin'} • Gói {(user.planTier || 'FREE').toUpperCase()}
            </div>
          </div>

          <div className="flex items-start gap-2.5 p-3 rounded-2xl bg-teal-50 border border-teal-200 text-teal-900 leading-relaxed">
            <ShieldCheck className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
            <div>
              Tài khoản sẽ bị <strong>ngừng truy cập và thu hồi phiên đăng nhập ngay</strong>, nhưng toàn bộ đề thi, ngân hàng câu hỏi, giáo trình, RAG và gói cước vẫn được <strong>bảo lưu nguyên vẹn</strong> trong CSDL để Admin có thể khôi phục bất kỳ lúc nào.
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block font-semibold text-slate-700">
              Lý do xóa tạm (tùy chọn)
            </label>
            <input
              type="text"
              data-testid="admin-soft-delete-reason-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ví dụ: Giảng viên chuyển công tác / Tạm ngưng sử dụng..."
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs text-slate-800 outline-none focus:border-[#008689] focus:bg-white transition-all"
            />
          </div>
        </div>

        <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
          <button
            type="button"
            data-testid="admin-soft-delete-cancel-btn"
            onClick={onClose}
            disabled={isSubmitting}
            className="px-4 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 font-bold text-xs transition-colors cursor-pointer"
          >
            Hủy bỏ
          </button>
          <button
            type="submit"
            data-testid="admin-soft-delete-submit-btn"
            disabled={isSubmitting}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs transition-colors shadow-sm disabled:opacity-50 cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>{isSubmitting ? 'Đang xử lý...' : 'Chuyển vào Thùng rác'}</span>
          </button>
        </div>
      </form>
    </div>
  );
};
