import React from 'react';
import { ShieldAlert } from 'lucide-react';

interface LockedAccountModalProps {
  lockedAlert: { isOpen: boolean; message: string } | null;
  onDismiss: () => void;
}

export const LockedAccountModal: React.FC<LockedAccountModalProps> = ({ lockedAlert, onDismiss }) => {
  if (!lockedAlert?.isOpen) return null;
  return (
    <div className="fixed inset-0 z-[9999] bg-slate-900/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white border-2 border-rose-300 rounded-3xl w-full max-w-lg p-6 sm:p-8 space-y-5 shadow-2xl animate-in fade-in zoom-in-95 duration-200">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center text-[#da1c2d] shrink-0">
            <ShieldAlert className="w-7 h-7" />
          </div>
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#da1c2d]">Cảnh Báo An Ninh Hệ Thống</span>
            <h2 className="text-lg font-black text-slate-900 tracking-tight">Tài Khoản Đã Bị Khóa</h2>
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-rose-50/70 border border-rose-200 space-y-2 text-xs leading-relaxed text-slate-800">
          <p className="font-semibold text-rose-900">
            Tài khoản của bạn đã bị hạn chế quyền truy cập và bị thu hồi phiên đăng nhập ngay lập tức bởi Quản trị viên:
          </p>
          <div className="p-3 rounded-xl bg-white border border-rose-200/80 font-medium text-[#da1c2d] whitespace-pre-wrap">
            {lockedAlert.message}
          </div>
          <p className="text-[11px] text-slate-500">
            Nếu bạn cho rằng đây là một sự nhầm lẫn, vui lòng liên hệ Ban Quản trị UTH hoặc Bộ môn để được hỗ trợ mở khóa.
          </p>
        </div>

        <button
          type="button"
          data-testid="auth-locked-alert-confirm-btn"
          onClick={onDismiss}
          className="w-full py-3 px-6 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold text-xs uppercase tracking-wide transition-all shadow-md hover:shadow-lg cursor-pointer"
        >
          Tôi đã hiểu &amp; Xác nhận Đăng xuất
        </button>
      </div>
    </div>
  );
};
