import React from 'react';
import { BookOpenCheck, ChevronLeft, ChevronRight, Plus, Printer, Sliders } from 'lucide-react';
import { ExamLanguage } from '../../utils/examPartitionUtils';
import { PartNumberingMode } from '../../types/examBlueprint';
import { ExamPaperPageSlice } from '../../utils/examPaginationUtils';

interface PaperPreviewToolbarProps {
  availableCodes: string[];
  activeExamCode: string;
  onSelectExamCode: (code: string) => void;
  scopedVariantQuestionsCount: number;
  activeVariantQuestionsCount: number;
  onPrint: () => void;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  onExportPartScopeChange?: (scope: 'all' | 'separate_sheets' | 'omr' | 'written') => void;
  omrCountPreview: number;
  writtenCountPreview: number;
  hasMixedParts: boolean;
  hasMultipleSectionsPreview: boolean;
  partNumberingMode: PartNumberingMode;
  onPartNumberingModeChange?: (mode: PartNumberingMode) => void;
  includeOmrSheet: boolean;
  onIncludeOmrSheetChange?: (val: boolean) => void;
  examLanguageMode: 'auto' | ExamLanguage;
  effectiveLang: ExamLanguage;
  onExamLanguageModeChange?: (mode: 'auto' | ExamLanguage) => void;
  onOpenStructureModal?: (sectionKey?: string | null) => void;
  pointsSummary: { totalPoints: number; hasExplicitPoints: boolean };
  onAddQuestion?: () => void;
  a4Pages: ExamPaperPageSlice[];
  isPaginatedView: boolean;
  onTogglePaginatedView: () => void;
  safePaperPage: number;
  onPageChange: (page: number) => void;
}

export const PaperPreviewToolbar: React.FC<PaperPreviewToolbarProps> = ({
  availableCodes, activeExamCode, onSelectExamCode, scopedVariantQuestionsCount, activeVariantQuestionsCount,
  onPrint, exportPartScope, onExportPartScopeChange, omrCountPreview, writtenCountPreview,
  hasMixedParts, hasMultipleSectionsPreview, partNumberingMode, onPartNumberingModeChange,
  includeOmrSheet, onIncludeOmrSheetChange, examLanguageMode, effectiveLang, onExamLanguageModeChange,
  onOpenStructureModal, pointsSummary, onAddQuestion, a4Pages, isPaginatedView,
  onTogglePaginatedView, safePaperPage, onPageChange,
}) => (
  <div className="space-y-2.5 pb-4 border-b border-slate-200 no-print">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-xs font-bold text-slate-500 uppercase mr-1">Mã đề:</span>
        {availableCodes.map((code) => (
          <button
            data-testid={`qbank-preview-code-${code}-btn`}
            key={code}
            type="button"
            onClick={() => onSelectExamCode(code)}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer ${
              activeExamCode === code
                ? 'bg-[#008689] text-white border-[#008689]'
                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
            }`}
          >
            Mã {code}
          </button>
        ))}
      </div>

      <button
        type="button"
        data-testid="qbank-preview-print-btn"
        onClick={onPrint}
        disabled={scopedVariantQuestionsCount === 0}
        title="In trực tiếp tờ đề hiện tại ra máy in hoặc lưu PDF"
        className="px-3 py-1 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-semibold shadow-sm inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
      >
        <Printer className="w-3.5 h-3.5 text-[#008689]" />
        <span>In trực tiếp</span>
      </button>
    </div>

    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px]">
      {onExportPartScopeChange && (omrCountPreview > 0 || writtenCountPreview > 0) && (
        <div className="flex flex-wrap items-center gap-1 bg-slate-100 p-1 rounded-lg border border-slate-200">
          <button
            data-testid="qbank-preview-scope-all-btn"
            type="button"
            onClick={() => onExportPartScopeChange('all')}
            className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
              exportPartScope === 'all' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Chung 1 tờ ({activeVariantQuestionsCount})
          </button>
          {omrCountPreview > 0 && writtenCountPreview > 0 && (
            <button
              data-testid="qbank-preview-scope-separate-btn"
              type="button"
              onClick={() => onExportPartScopeChange('separate_sheets')}
              className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                exportPartScope === 'separate_sheets'
                  ? 'bg-[#008689] text-white shadow-sm'
                  : 'text-[#006d70] hover:bg-teal-50'
              }`}
              title="Hiển thị & xuất cả 2 phần nhưng ngắt sang tờ riêng cho Phần II Tự luận"
            >
              Tách 2 tờ (I &amp; II)
            </button>
          )}
          {omrCountPreview > 0 && (
            <button
              data-testid="qbank-preview-scope-omr-btn"
              type="button"
              onClick={() => onExportPartScopeChange('omr')}
              className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                exportPartScope === 'omr' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Chỉ Phần I: OMR ({omrCountPreview})
            </button>
          )}
          {writtenCountPreview > 0 && (
            <button
              data-testid="qbank-preview-scope-written-btn"
              type="button"
              onClick={() => onExportPartScopeChange('written')}
              className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                exportPartScope === 'written' ? 'bg-white text-amber-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Chỉ Phần II: Tự luận/Giấy ({writtenCountPreview})
            </button>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5">
        {onPartNumberingModeChange &&
          (hasMixedParts || hasMultipleSectionsPreview) &&
          (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && (
            <button
              data-testid="qbank-preview-numbering-toggle-btn"
              type="button"
              onClick={() => onPartNumberingModeChange(partNumberingMode === 'restart' ? 'continuous' : 'restart')}
              className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 cursor-pointer"
            >
              Đánh số: <strong className="text-[#008689]">{partNumberingMode === 'restart' ? 'Từ Câu 1' : 'Nối tiếp'}</strong>
            </button>
          )}

        {onIncludeOmrSheetChange && omrCountPreview > 0 && exportPartScope !== 'written' && (
          <button
            data-testid="qbank-preview-omr-toggle-btn"
            type="button"
            onClick={() => onIncludeOmrSheetChange(!includeOmrSheet)}
            className={`px-2.5 py-1 rounded-lg border font-semibold cursor-pointer ${
              includeOmrSheet ? 'bg-teal-50 border-teal-300 text-[#006d70]' : 'bg-slate-50 border-slate-200 text-slate-600'
            }`}
          >
            OMR PDF: <strong>{includeOmrSheet ? 'BẬT' : 'TẮT'}</strong>
          </button>
        )}

        {onExamLanguageModeChange && (
          <button
            data-testid="qbank-preview-lang-toggle-btn"
            type="button"
            onClick={() => {
              const nextOrder: Array<'auto' | ExamLanguage> = ['auto', 'vi', 'en'];
              onExamLanguageModeChange(nextOrder[(nextOrder.indexOf(examLanguageMode) + 1) % nextOrder.length]);
            }}
            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 cursor-pointer"
          >
            Khung:{' '}
            <strong className="text-[#008689]">
              {examLanguageMode === 'auto' ? effectiveLang.toUpperCase() : examLanguageMode === 'en' ? 'EN' : 'VI'}
            </strong>
          </button>
        )}

        {onOpenStructureModal && (
          <button
            data-testid="qbank-preview-open-structure-btn"
            type="button"
            onClick={() => onOpenStructureModal(null)}
            className="px-2.5 py-1 rounded-lg border border-teal-300 bg-teal-50/70 hover:bg-teal-100 font-semibold text-[#006d70] inline-flex items-center gap-1 cursor-pointer"
          >
            <Sliders className="w-3.5 h-3.5" />
            <span>Cấu trúc &amp; Điểm{pointsSummary.hasExplicitPoints ? ` (${pointsSummary.totalPoints}đ)` : ''}</span>
          </button>
        )}

        {onAddQuestion && (
          <button
            data-testid="qbank-preview-add-question-btn"
            type="button"
            onClick={onAddQuestion}
            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 inline-flex items-center gap-1 cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5 text-[#008689]" />
            <span>Thêm câu</span>
          </button>
        )}

        {a4Pages.length > 0 && (
          <button
            data-testid="qbank-preview-pagination-toggle-btn"
            type="button"
            onClick={onTogglePaginatedView}
            className={`px-2.5 py-1 rounded-lg border font-semibold inline-flex items-center gap-1 cursor-pointer ${
              isPaginatedView
                ? 'bg-[#008689] border-[#008689] text-white'
                : 'bg-white border-slate-200 hover:border-[#008689] text-slate-700'
            }`}
          >
            <BookOpenCheck className="w-3.5 h-3.5" />
            <span>{isPaginatedView ? `Từng trang (${a4Pages.length})` : `Phân trang (${a4Pages.length})`}</span>
          </button>
        )}
      </div>
    </div>

    {isPaginatedView && a4Pages.length > 1 && (
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-[11px]">
        <div className="flex items-center gap-1.5">
          <button
            data-testid="qbank-preview-page-prev-btn"
            type="button"
            disabled={safePaperPage <= 1}
            onClick={() => onPageChange(Math.max(1, safePaperPage - 1))}
            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Trang trước
          </button>
          <span className="font-semibold text-slate-700 px-2">
            Trang <strong className="text-[#008689]">{safePaperPage}</strong> / {a4Pages.length}
          </span>
          <button
            data-testid="qbank-preview-page-next-btn"
            type="button"
            disabled={safePaperPage >= a4Pages.length}
            onClick={() => onPageChange(Math.min(a4Pages.length, safePaperPage + 1))}
            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
          >
            Trang sau <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] text-slate-500">Nhảy tới:</span>
          <select
            data-testid="qbank-preview-page-select"
            value={safePaperPage}
            onChange={(e) => onPageChange(Number(e.target.value) || 1)}
            className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-800 max-w-[220px]"
          >
            {a4Pages.map((pg) => (
              <option key={pg.pageNumber} value={pg.pageNumber}>
                Trang {pg.pageNumber}: Câu {pg.startIndex + 1}–{pg.startIndex + pg.questions.length} ({pg.firstSectionLabel})
              </option>
            ))}
          </select>
        </div>
      </div>
    )}
  </div>
);
