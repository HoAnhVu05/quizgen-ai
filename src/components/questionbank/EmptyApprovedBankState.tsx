import React from 'react';
import { ArrowLeft, ClipboardCheck } from 'lucide-react';

interface EmptyApprovedBankStateProps {
  onBackToReview?: () => void;
}

export const EmptyApprovedBankState: React.FC<EmptyApprovedBankStateProps> = ({
  onBackToReview,
}) => {
  return (
    <div
      data-testid="qbank-empty-approved-state"
      className="flex flex-col items-center justify-center text-center rounded-2xl border border-dashed border-slate-200/80 bg-gradient-to-b from-slate-50/60 to-white py-16 px-6 space-y-4"
    >
      <div className="w-14 h-14 rounded-full bg-teal-50/90 text-[#008689] ring-8 ring-teal-50/40 flex items-center justify-center">
        <ClipboardCheck className="w-7 h-7" />
      </div>
      <div className="space-y-1.5 max-w-md">
        <h4 className="text-base font-bold text-slate-800">
          Chưa có câu hỏi nào được duyệt vào đề
        </h4>
        <p className="text-xs sm:text-sm text-slate-500 leading-relaxed">
          Hãy duyệt ít nhất 1 câu hỏi tại Bước 3 để tự động tạo tờ đề thi và phiếu OMR hoàn chỉnh.
        </p>
      </div>
      {onBackToReview && (
        <button
          type="button"
          data-testid="qbank-empty-back-review-btn"
          onClick={onBackToReview}
          className="mt-1 inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Quay lại Bước 3 kiểm duyệt</span>
        </button>
      )}
    </div>
  );
};
