import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { AccessibleModal } from '../common/AccessibleModal';
import { Button } from '../common/Button';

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
}) => (
  <AccessibleModal
    isOpen={isOpen}
    onClose={onClose}
    dataTestId="review-approve-all-modal"
    zIndexClass="z-modal"
    title="Xác nhận chốt câu hỏi còn cảnh báo"
    panelClassName="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-md w-full p-5 space-y-4"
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
      <Button variant="secondary" size="md" data-testid="review-approve-all-cancel-btn" onClick={onClose}>
        Quay lại rà soát
      </Button>
      <Button variant="primary" size="md" data-testid="review-approve-all-confirm-btn" onClick={onConfirm}>
        Vẫn chốt &amp; Sang Bước 4
      </Button>
    </div>
  </AccessibleModal>
);
