import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { AccessibleModal } from './AccessibleModal';
import { Button } from './Button';

export interface ConfirmDialogProps {
  isOpen: boolean;
  title: string;
  description: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'primary';
  isConfirming?: boolean;
  zIndexClass?: string;
  modalTestId?: string;
  cancelTestId?: string;
  confirmTestId?: string;
  onCancel: () => void;
  onConfirm: () => void;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  isOpen,
  title,
  description,
  confirmLabel = 'Xác nhận',
  cancelLabel = 'Hủy',
  variant = 'danger',
  isConfirming = false,
  zIndexClass = 'z-nestedModal',
  modalTestId,
  cancelTestId,
  confirmTestId,
  onCancel,
  onConfirm,
}) => {
  return (
    <AccessibleModal
      isOpen={isOpen}
      onClose={onCancel}
      disableDismiss={isConfirming}
      title={title}
      zIndexClass={zIndexClass}
      dataTestId={modalTestId}
      panelClassName="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full p-5 space-y-4"
    >
      <div className="flex items-start gap-3">
        <div
          className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${
            variant === 'danger' ? 'bg-rose-50 text-rose-600' : 'bg-teal-50 text-[#008689]'
          }`}
        >
          <AlertTriangle className="w-5 h-5" />
        </div>
        <div className="min-w-0 space-y-1">
          <h3 className="text-sm font-bold text-slate-900">{title}</h3>
          <div className="text-xs text-slate-600 leading-relaxed">{description}</div>
        </div>
      </div>

      <div className="flex items-center justify-end gap-2 pt-1">
        <Button
          variant="secondary"
          size="md"
          disabled={isConfirming}
          data-testid={cancelTestId}
          onClick={onCancel}
        >
          {cancelLabel}
        </Button>
        <Button
          variant={variant}
          size="md"
          isLoading={isConfirming}
          data-testid={confirmTestId}
          onClick={onConfirm}
        >
          {confirmLabel}
        </Button>
      </div>
    </AccessibleModal>
  );
};

export default ConfirmDialog;
