import React from 'react';
import type { AdminConfirmAction } from './useAdminPortalData';

interface AdminPortalConfirmModalProps {
  confirmAction: AdminConfirmAction | null;
  isConfirmBusy: boolean;
  setIsConfirmBusy: (v: boolean) => void;
  onClose: () => void;
}

export const AdminPortalConfirmModal: React.FC<AdminPortalConfirmModalProps> = ({
  confirmAction,
  isConfirmBusy,
  setIsConfirmBusy,
  onClose,
}) => {
  if (!confirmAction) return null;

  return (
    <div
      className="fixed inset-0 z-[120] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4"
      data-testid="admin-confirm-modal"
    >
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full p-5 space-y-4">
        <h3 className="text-base font-bold text-slate-900">{confirmAction.title}</h3>
        <p className="text-sm text-slate-600 leading-relaxed">{confirmAction.message}</p>
        <div className="flex items-center justify-end gap-2.5 pt-2">
          <button
            type="button"
            data-testid="admin-confirm-modal-cancel-btn"
            disabled={isConfirmBusy}
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-sm font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer disabled:opacity-50"
          >
            Hủy bỏ
          </button>
          <button
            type="button"
            data-testid="admin-confirm-modal-confirm-btn"
            disabled={isConfirmBusy}
            onClick={async () => {
              setIsConfirmBusy(true);
              try {
                await confirmAction.onConfirm();
                onClose();
              } finally {
                setIsConfirmBusy(false);
              }
            }}
            className={`px-4 py-2 rounded-xl text-sm font-semibold text-white transition-colors cursor-pointer disabled:opacity-50 ${
              confirmAction.tone === 'danger'
                ? 'bg-rose-600 hover:bg-rose-700'
                : 'bg-emerald-600 hover:bg-emerald-700'
            }`}
          >
            {isConfirmBusy ? 'Đang xử lý...' : confirmAction.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
