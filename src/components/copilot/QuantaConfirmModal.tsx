import React, { useEffect, useRef } from 'react';
import { ShieldAlert, CreditCard } from 'lucide-react';
import { QuantaConfirmRequest } from '../../utils/quantaConfirmBus';

interface QuantaConfirmModalProps {
  request: QuantaConfirmRequest | null;
  onProceed: () => void;
  onCancel: () => void;
}

export const QuantaConfirmModal: React.FC<QuantaConfirmModalProps> = ({
  request,
  onProceed,
  onCancel,
}) => {
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!request) return;
    const focusTimer = setTimeout(() => {
      cancelBtnRef.current?.focus();
    }, 20);

    const handleKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.preventDefault();
        onCancel();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      clearTimeout(focusTimer);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [request, onCancel]);

  if (!request) return null;

  const isPayment = request.dangerLevel === 'payment';

  return (
    <div
      className="fixed inset-0 z-[99995] flex items-center justify-center p-4 bg-slate-900/55 backdrop-blur-sm animate-in fade-in duration-150"
      onClick={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div
        data-testid="quanta-confirm-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="quanta-confirm-modal-title"
        aria-describedby="quanta-confirm-modal-summary"
        className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-[0_24px_64px_rgba(15,23,42,0.28)] overflow-hidden animate-in zoom-in-95 duration-150"
      >
        <div
          className={`px-5 py-4 flex items-start justify-between gap-3 border-b ${
            isPayment
              ? 'bg-gradient-to-r from-amber-50 via-orange-50/70 to-white border-amber-200/80'
              : 'bg-gradient-to-r from-rose-50 via-red-50/70 to-white border-rose-200/80'
          }`}
        >
          <div className="flex items-start gap-3 min-w-0">
            <div
              className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border ${
                isPayment
                  ? 'bg-amber-100 text-amber-700 border-amber-200'
                  : 'bg-rose-100 text-rose-700 border-rose-200'
              }`}
            >
              {isPayment ? <CreditCard className="w-5 h-5" /> : <ShieldAlert className="w-5 h-5" />}
            </div>
            <div className="min-w-0">
              <span
                className={`inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full mb-1 ${
                  isPayment
                    ? 'bg-amber-200/70 text-amber-900'
                    : 'bg-rose-200/70 text-rose-900'
                }`}
              >
                {isPayment ? 'Xác nhận thanh toán' : 'Thao tác nhạy cảm'}
              </span>
              <h3
                id="quanta-confirm-modal-title"
                className="text-sm font-extrabold text-slate-900 leading-snug"
              >
                {request.title || 'Xác nhận thực hiện thao tác'}
              </h3>
            </div>
          </div>
        </div>

        <div className="p-5 space-y-3.5 text-xs text-slate-700">
          <p id="quanta-confirm-modal-summary" className="leading-relaxed text-slate-700">
            {request.summary || 'Quanta cần sự xác nhận của Thầy/Cô trước khi thực hiện thao tác này.'}
          </p>

          {request.targetLabel && (
            <div className="px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200/90 flex flex-col gap-0.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                Đối tượng áp dụng
              </span>
              <span className="text-xs font-bold text-slate-900 break-words">
                {request.targetLabel}
              </span>
            </div>
          )}

          <div
            className={`px-3 py-2 rounded-xl text-[11px] font-medium border ${
              isPayment
                ? 'bg-amber-50/70 border-amber-200/80 text-amber-900'
                : 'bg-rose-50/70 border-rose-200/80 text-rose-900'
            }`}
          >
            {isPayment
              ? 'Vui lòng kiểm tra kỹ thông tin gói dịch vụ hoặc giao dịch trước khi tiếp tục.'
              : 'Thao tác xóa hoặc thay đổi này có thể không thể hoàn tác sau khi thực hiện.'}
          </div>
        </div>

        <div className="px-5 py-3.5 bg-slate-50/80 border-t border-slate-200/80 flex items-center justify-end gap-2.5">
          <button
            ref={cancelBtnRef}
            type="button"
            data-testid="quanta-confirm-cancel-btn"
            onClick={onCancel}
            className="px-4 py-2 rounded-xl bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 text-xs font-semibold transition-colors cursor-pointer"
          >
            {request.cancelLabel || 'Hủy bỏ'}
          </button>
          <button
            type="button"
            data-testid="quanta-confirm-proceed-btn"
            onClick={onProceed}
            className={`px-4 py-2 rounded-xl text-white text-xs font-bold shadow-sm transition-colors cursor-pointer ${
              isPayment
                ? 'bg-amber-600 hover:bg-amber-700 shadow-amber-600/20'
                : 'bg-rose-600 hover:bg-rose-700 shadow-rose-600/20'
            }`}
          >
            {request.confirmLabel || 'Xác nhận tiếp tục'}
          </button>
        </div>
      </div>
    </div>
  );
};
