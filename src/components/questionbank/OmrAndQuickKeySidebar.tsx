import React from 'react';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import { ExamLanguage, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import { DynamicOmrPreview } from './DynamicOmrPreview';
import { ExamVariantQuestion } from './types';

interface OmrAndQuickKeySidebarProps {
  activeExamCode: string;
  availableCodesCount: number;
  scopedVariantQuestions: ExamVariantQuestion[];
  scopedVariantNumbers: number[];
  examStandard: ExamStandardMode;
  partNumberingMode: PartNumberingMode;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  includeOmrSheet: boolean;
  effectiveLang: ExamLanguage;
  onViewAnswerKey: () => void;
}

export const OmrAndQuickKeySidebar: React.FC<OmrAndQuickKeySidebarProps> = ({
  activeExamCode,
  availableCodesCount,
  scopedVariantQuestions,
  scopedVariantNumbers,
  examStandard,
  partNumberingMode,
  exportPartScope,
  includeOmrSheet,
  effectiveLang,
  onViewAnswerKey,
}) => (
  <div className="xl:col-span-4 space-y-4 no-print">
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-bold text-slate-800">Phiếu Tô Trắc Nghiệm OMR</h3>
          <p className="text-xs text-slate-500">Đính kèm tự động khi xuất PDF — Mã đề {activeExamCode}</p>
        </div>
        <span className="text-xs font-bold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">Chuẩn máy chấm</span>
      </div>

      <DynamicOmrPreview
        questions={scopedVariantQuestions}
        examCode={activeExamCode}
        examStandard={examStandard}
        partNumberingMode={partNumberingMode}
        includeOmrSheet={includeOmrSheet}
        examLanguage={effectiveLang}
      />
    </div>

    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-bold text-slate-800 uppercase">
          Đáp Án Chấm Nhanh — Mã {activeExamCode}
        </h4>
        <button
          data-testid="qbank-preview-view-all-keys-btn"
          type="button"
          onClick={onViewAnswerKey}
          className="text-xs font-semibold text-[#008689] hover:underline cursor-pointer shrink-0"
        >
          Đủ {availableCodesCount} mã →
        </button>
      </div>
      {scopedVariantQuestions.length === 0 ? (
        <div className="py-6 text-center text-xs text-slate-500">Chưa có đáp án chấm</div>
      ) : (
        <div className="grid grid-cols-4 gap-2">
          {scopedVariantQuestions.map((q, idx) => {
            const isW = resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN';
            const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? idx + 1 : scopedVariantNumbers[idx] ?? idx + 1;
            return (
              <div
                key={idx}
                className={`p-2 rounded-lg border text-center text-[11px] ${
                  isW ? 'bg-amber-50/70 border-amber-200' : 'bg-emerald-50 border-emerald-200'
                }`}
              >
                <span className="font-semibold text-slate-600">{num}: </span>
                <strong className={isW ? 'text-amber-900' : 'text-emerald-800'}>{q.correctLabel}</strong>
              </div>
            );
          })}
        </div>
      )}
    </div>
  </div>
);
