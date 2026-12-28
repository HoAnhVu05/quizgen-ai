import React from 'react';
import { Trash2, X } from 'lucide-react';
import { PlanItem } from '../adminTypes';

interface AdminPaymentsDeletePlanModalProps {
  deletingPlan: PlanItem | null;
  isDeletingPlan: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

export const AdminPaymentsDeletePlanModal: React.FC<AdminPaymentsDeletePlanModalProps> = ({
  deletingPlan,
  isDeletingPlan,
  onClose,
  onConfirm,
}) => {
  if (!deletingPlan) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
          <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
            <Trash2 className="w-4 h-4 text-rose-600" />
            <span>Xác nhận xóa gói cước</span>
          </div>
          <button
            type="button"
            data-testid="admin-plan-delete-close-btn"
            onClick={onClose}
            disabled={isDeletingPlan}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-6 space-y-2 text-xs text-slate-600 leading-relaxed">
          <p>
            Bạn có chắc chắn muốn xóa gói cước{' '}
            <strong className="text-slate-900">{deletingPlan.name}</strong>{' '}
            (<span className="font-mono font-bold">{deletingPlan.code}</span>)?
          </p>
          <p className="text-rose-600">
            Lưu ý: Hệ thống sẽ từ chối xóa nếu gói vẫn đang có thuê bao hoạt động để bảo vệ quyền lợi người dùng.
          </p>
        </div>
        <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
          <button
            type="button"
            data-testid="admin-plan-delete-cancel-btn"
            onClick={onClose}
            disabled={isDeletingPlan}
            className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
          >
            Hủy
          </button>
          <button
            type="button"
            data-testid="admin-plan-delete-submit-btn"
            onClick={() => void onConfirm()}
            disabled={isDeletingPlan}
            className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 cursor-pointer"
          >
            {isDeletingPlan ? 'Đang xóa...' : 'Xóa gói'}
          </button>
        </div>
      </div>
    </div>
  );
};
