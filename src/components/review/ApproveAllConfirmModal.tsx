import React from 'react';
import { AlertTriangle } from 'lucide-react';

interface ApproveAllConfirmModalProps {
  isOpen: boolean;
  flaggedCount: number;
  pendingCount: number;
  approvedCount: number;
  rejectedCount: number;
  onClose: () => void;
  onConfirm: () => void;
}

export const ApproveAllConfirmModal: React.FC<ApproveAllConfirmModalProps> = ({
  isOpen, flaggedCount, pendingCount, approvedCount, rejectedCount, onClose, onConfirm,
}) => {
  if (!isOpen) return null;

  return (
    <div
      data-testid="review-approve-all-modal"
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-md w-full p-5 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="space-y-1">
            <h3 className="text-sm font-bold text-slate-900">
              Còn {flaggedCount} câu hỏi có cảnh báo cần rà soát
            </h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Thầy/Cô có chắc chắn muốn chốt toàn bộ {pendingCount} câu chờ duyệt (tổng hợp lệ {approvedCount + pendingCount} câu, loại bỏ {rejectedCount} câu) và chuyển sang Bước 4 không?
            </p>
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
          <button
            type="button"
            data-testid="review-approve-all-cancel-btn"
            onClick={onClose}
            className="h-9 px-4 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            Quay lại rà soát
          </button>
          <button
            type="button"
            data-testid="review-approve-all-confirm-btn"
            onClick={onConfirm}
            className="h-9 px-4 rounded-xl bg-purple-600 hover:bg-purple-700 text-white text-xs font-bold shadow-sm shadow-purple-600/20 cursor-pointer"
          >
            Vẫn chốt &amp; Sang Bước 4
          </button>
        </div>
      </div>
    </div>
  );
};
