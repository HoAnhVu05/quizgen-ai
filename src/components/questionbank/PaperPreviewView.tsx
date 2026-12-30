import React, { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, FileQuestion } from 'lucide-react';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig, DEFAULT_CUSTOM_PAPER_CONFIG } from '../../types/examPaperConfig';
import {
  computeSectionAwareNumbers,
  detectExamLanguage,
  ExamLanguage,
  normalizeSectionHeaderForExam,
  partitionExamQuestions,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import { paginateExamQuestionsToA4Pages } from '../../utils/examPaginationUtils';
import { ExamVariantQuestion } from './types';
import { EmptyApprovedBankState } from './EmptyApprovedBankState';
import { computeExamPointsSummary } from './useSectionStructureDraft';
import { useInlineQuestionEdit } from './useInlineQuestionEdit';
import { PaperPreviewToolbar } from './PaperPreviewToolbar';
import { PaperA4Header } from './PaperA4Header';
import { InlineQuestionEditorCard } from './InlineQuestionEditorCard';
import { QuestionItemPrefixBanners } from './QuestionItemPrefixBanners';
import { QuestionPaperItemView } from './QuestionPaperItemView';
import { OmrAndQuickKeySidebar } from './OmrAndQuickKeySidebar';
import { MultiCodePrintMount } from './MultiCodePrintMount';

interface PaperPreviewViewProps {
  activeExamCode: string;
  availableCodes: string[];
  onSelectExamCode: (code: string) => void;
  onPrint: () => void;
  universityName: string;
  facultyName: string;
  examTitle: string;
  subjectName: string;
  examDuration: number;
  activeVariantQuestions: ExamVariantQuestion[];
  onImageClick: (url: string, caption?: string) => void;
  onViewAnswerKey: () => void;
  onQuickEditQuestion?: (questionId: string, updatedData: any) => void;
  onDeleteQuestion?: (questionId: string) => void;
  onRenameSectionTitle?: (oldSectionTitle: string, newSectionTitle: string) => void;
  printConfig?: {
    codes: string[];
    includeAnswerKey: boolean;
    includeExplanation: boolean;
    variants: Record<string, ExamVariantQuestion[]>;
  } | null;
  examStandard?: ExamStandardMode;
  partNumberingMode?: PartNumberingMode;
  onPartNumberingModeChange?: (mode: PartNumberingMode) => void;
  includeOmrSheet?: boolean;
  onIncludeOmrSheetChange?: (val: boolean) => void;
  exportPartScope?: 'all' | 'separate_sheets' | 'omr' | 'written';
  onExportPartScopeChange?: (scope: 'all' | 'separate_sheets' | 'omr' | 'written') => void;
  examLanguageMode?: 'auto' | ExamLanguage;
  onExamLanguageModeChange?: (mode: 'auto' | ExamLanguage) => void;
  customPaperConfig?: CustomExamPaperConfig;
  onQuickPaperConfigChange?: (patch: Partial<CustomExamPaperConfig>) => void;
  onOpenStructureModal?: (sectionKey?: string | null) => void;
  onAddQuestion?: () => void;
  totalApprovedPoolCount?: number;
  onBackToReview?: () => void;
}

export const PaperPreviewView: React.FC<PaperPreviewViewProps> = ({
  activeExamCode, availableCodes, onSelectExamCode, onPrint, universityName, facultyName,
  examTitle, subjectName, examDuration, activeVariantQuestions, onImageClick, onViewAnswerKey,
  onQuickEditQuestion, onDeleteQuestion, onRenameSectionTitle, printConfig,
  examStandard = 'UNIVERSITY_ABCD', partNumberingMode = 'restart', onPartNumberingModeChange,
  includeOmrSheet = true, onIncludeOmrSheetChange, exportPartScope = 'all', onExportPartScopeChange,
  examLanguageMode = 'auto', onExamLanguageModeChange, customPaperConfig = DEFAULT_CUSTOM_PAPER_CONFIG,
  onQuickPaperConfigChange, onOpenStructureModal, onAddQuestion, totalApprovedPoolCount, onBackToReview,
}) => {
  const [brokenImageIds, setBrokenImageIds] = useState<Record<string, boolean>>({});
  const [editingPartBanner, setEditingPartBanner] = useState<'part1' | 'part2' | null>(null);
  const [draftPartBannerText, setDraftPartBannerText] = useState('');
  const [editingSectionKey, setEditingSectionKey] = useState<string | null>(null);
  const [draftSectionTitle, setDraftSectionTitle] = useState<string>('');
  const [isPaginatedView, setIsPaginatedView] = useState<boolean>(false);
  const [currentPaperPage, setCurrentPaperPage] = useState<number>(1);
  const [pendingDeleteQId, setPendingDeleteQId] = useState<string | null>(null);

  const edit = useInlineQuestionEdit({ examStandard, onQuickEditQuestion, setBrokenImageIds });

  const preserveOrder = Boolean(customPaperConfig?.customSectionOrder);
  const partitionedPreview = partitionExamQuestions<ExamVariantQuestion>(activeVariantQuestions, examStandard, preserveOrder);
  const scopedVariantQuestions =
    exportPartScope === 'omr' ? partitionedPreview.omrQuestions
      : exportPartScope === 'written' ? partitionedPreview.writtenQuestions
      : partitionedPreview.orderedQuestions;
  const pointsSummary = computeExamPointsSummary(scopedVariantQuestions as unknown as import('../../types').Question[]);
  const effectiveLang: ExamLanguage = examLanguageMode === 'auto' ? detectExamLanguage(activeVariantQuestions, subjectName, examTitle) : examLanguageMode;
  const isEn = effectiveLang === 'en';
  const distinctSectionsPreview = new Set(scopedVariantQuestions.map((q) => normalizeSectionHeaderForExam(q.sectionTitle, partitionedPreview.hasMixedParts && !preserveOrder, effectiveLang)).filter(Boolean));
  const showMixedPartsBanner = partitionedPreview.hasMixedParts && (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && !preserveOrder;
  const scopedVariantNumbers = computeSectionAwareNumbers(scopedVariantQuestions, { examStandard, hasMixedParts: showMixedPartsBanner, examLanguage: effectiveLang, partNumberingMode });
  const displayPaperTitle = isEn && examTitle.trim().toUpperCase() === 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN' ? 'MIDTERM / FINAL EXAMINATION PAPER' : examTitle;

  const a4Pages = useMemo(
    () => paginateExamQuestionsToA4Pages(scopedVariantQuestions, { examStandard, hasMixedParts: partitionedPreview.hasMixedParts, exportPartScope, preserveOrder, examLang: effectiveLang }),
    [scopedVariantQuestions, examStandard, partitionedPreview.hasMixedParts, exportPartScope, preserveOrder, effectiveLang]
  );

  useEffect(() => {
    setCurrentPaperPage(1);
    setPendingDeleteQId(null);
    setEditingPartBanner(null);
    setEditingSectionKey(null);
  }, [activeExamCode, exportPartScope]);
  useEffect(() => { if (a4Pages.length > 0 && currentPaperPage > a4Pages.length) setCurrentPaperPage(a4Pages.length); }, [a4Pages.length, currentPaperPage]);

  const safePaperPage = Math.max(1, Math.min(currentPaperPage, Math.max(1, a4Pages.length)));
  const activePageSlice = isPaginatedView && a4Pages.length > 0 ? a4Pages[safePaperPage - 1] : null;
  const visibleQuestions = activePageSlice ? activePageSlice.questions : scopedVariantQuestions;
  const visibleStartIndex = activePageSlice ? activePageSlice.startIndex : 0;
  const defaultPart1Text = isEn ? `PART I: OBJECTIVE MULTIPLE CHOICE (${partitionedPreview.hasOmr2025 ? '2025 STANDARD' : 'OMR SHEET A–B–C–D'})` : `PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (${partitionedPreview.hasOmr2025 ? 'CHUẨN BỘ GD&ĐT 2025' : 'TÔ PHIẾU OMR A–B–C–D'})`;
  const defaultPart2Text = isEn ? 'PART II: WRITTEN & CONSTRUCTED RESPONSE' : 'PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY';

  return (
    <div data-testid="qbank-paper-preview-view" className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
      <div className="xl:col-span-8 bg-white rounded-xl border border-slate-300 shadow-sm p-3.5 sm:p-6 md:p-8 space-y-4 sm:space-y-6">
        <PaperPreviewToolbar
          availableCodes={availableCodes} activeExamCode={activeExamCode} onSelectExamCode={onSelectExamCode}
          scopedVariantQuestionsCount={scopedVariantQuestions.length} activeVariantQuestionsCount={activeVariantQuestions.length}
          onPrint={onPrint} exportPartScope={exportPartScope} onExportPartScopeChange={onExportPartScopeChange}
          omrCountPreview={partitionedPreview.omrQuestions.length} writtenCountPreview={partitionedPreview.writtenQuestions.length}
          hasMixedParts={partitionedPreview.hasMixedParts} hasMultipleSectionsPreview={distinctSectionsPreview.size > 1}
          partNumberingMode={partNumberingMode} onPartNumberingModeChange={onPartNumberingModeChange}
          includeOmrSheet={includeOmrSheet} onIncludeOmrSheetChange={onIncludeOmrSheetChange}
          examLanguageMode={examLanguageMode} effectiveLang={effectiveLang} onExamLanguageModeChange={onExamLanguageModeChange}
          onOpenStructureModal={onOpenStructureModal} pointsSummary={pointsSummary} onAddQuestion={onAddQuestion}
          a4Pages={a4Pages} isPaginatedView={isPaginatedView}
          onTogglePaginatedView={() => { setIsPaginatedView((p) => !p); setCurrentPaperPage(1); }}
          safePaperPage={safePaperPage} onPageChange={setCurrentPaperPage}
        />

        <div id="printable-exam-paper" className="space-y-6">
          <PaperA4Header
            universityName={universityName} facultyName={facultyName} displayPaperTitle={displayPaperTitle}
            subjectName={subjectName} examDuration={examDuration} examCode={activeExamCode} isEn={isEn}
            customPaperConfig={customPaperConfig}
            compact={isPaginatedView && safePaperPage > 1}
            pageLabel={`Trang ${safePaperPage}/${a4Pages.length}`}
          />

          {scopedVariantQuestions.length === 0 ? (
            totalApprovedPoolCount === 0 ? <EmptyApprovedBankState onBackToReview={onBackToReview} /> : (
              <div className="py-12 px-4 text-center border border-dashed border-slate-200 rounded-xl bg-slate-50/50 space-y-3">
                <div className="w-12 h-12 rounded-full bg-teal-50 text-[#008689] flex items-center justify-center mx-auto"><FileQuestion className="w-6 h-6" /></div>
                <h4 className="text-sm font-bold text-slate-800">Chưa có câu hỏi nào trong phần xem này</h4>
              </div>
            )
          ) : (
            <>
              <div className="space-y-5 pt-2">
                {visibleQuestions.map((q, localIdx) => {
                  const index = visibleStartIndex + localIdx;
                  const qMode = resolveQuestionAnswerMode(q, examStandard);
                  const prevQ = index > 0 ? scopedVariantQuestions[index - 1] : null;
                  const prevMode = prevQ ? resolveQuestionAnswerMode(prevQ, examStandard) : null;
                  const isPartIStart = index === 0 && qMode !== 'WRITTEN' && showMixedPartsBanner;
                  const isPartIIStart = qMode === 'WRITTEN' && (index === 0 || prevMode !== 'WRITTEN') && showMixedPartsBanner;
                  const displayNum = exportPartScope === 'written' || partNumberingMode === 'continuous' ? index + 1 : scopedVariantNumbers[index] ?? index + 1;
                  const normalizedSecTitle = normalizeSectionHeaderForExam(q.sectionTitle, showMixedPartsBanner, effectiveLang);
                  const isFirstOfSection = Boolean(normalizedSecTitle) && (!prevQ || normalizeSectionHeaderForExam(prevQ.sectionTitle, showMixedPartsBanner, effectiveLang) !== normalizedSecTitle || isPartIStart || isPartIIStart);
                  const isFirstOfPassage = Boolean(q.passageData && (!prevQ || prevQ.passageData?.id !== q.passageData.id));

                  return (
                    <React.Fragment key={`${activeExamCode}-${q.id}`}>
                      <QuestionItemPrefixBanners
                        q={q} index={index} isEn={isEn} activeExamCode={activeExamCode}
                        exportPartScope={exportPartScope} universityName={universityName} facultyName={facultyName}
                        displayPaperTitle={displayPaperTitle} subjectName={subjectName} examDuration={examDuration}
                        customPaperConfig={customPaperConfig} isPartIStart={isPartIStart} isPartIIStart={isPartIIStart}
                        part1DisplayText={customPaperConfig?.part1Title?.trim() || defaultPart1Text}
                        part2DisplayText={customPaperConfig?.part2Title?.trim() || defaultPart2Text}
                        editingPartBanner={editingPartBanner} draftPartBannerText={draftPartBannerText}
                        setEditingPartBanner={setEditingPartBanner} setDraftPartBannerText={setDraftPartBannerText}
                        onQuickPaperConfigChange={onQuickPaperConfigChange} isFirstOfSection={isFirstOfSection}
                        normalizedSecTitle={normalizedSecTitle} editingSectionKey={editingSectionKey}
                        draftSectionTitle={draftSectionTitle} setEditingSectionKey={setEditingSectionKey}
                        setDraftSectionTitle={setDraftSectionTitle} onRenameSectionTitle={onRenameSectionTitle}
                        onOpenStructureModal={onOpenStructureModal} isFirstOfPassage={isFirstOfPassage}
                      />
                      {edit.editingQId === q.id ? (
                        <InlineQuestionEditorCard q={q} displayIndex={displayNum - 1} subjectName={subjectName} edit={edit} onImageClick={onImageClick} />
                      ) : (
                        <QuestionPaperItemView
                          q={q} index={index} displayNum={displayNum} qMode={qMode} isWrittenQ={qMode === 'WRITTEN'}
                          isEn={isEn} brokenImage={Boolean(brokenImageIds[q.id])} customPaperConfig={customPaperConfig}
                          onImageError={() => setBrokenImageIds((prev) => ({ ...prev, [q.id]: true }))}
                          onImageClick={onImageClick} onStartEdit={() => edit.handleStartEdit(q)}
                          onQuickEditQuestion={onQuickEditQuestion} onDeleteQuestion={onDeleteQuestion}
                          pendingDeleteQId={pendingDeleteQId} setPendingDeleteQId={setPendingDeleteQId}
                        />
                      )}
                    </React.Fragment>
                  );
                })}
              </div>

              {(!isPaginatedView || safePaperPage === a4Pages.length) && (
                <div className="pt-4 border-t border-slate-200 text-center text-xs font-bold text-slate-500 uppercase exam-footer-note">
                  {customPaperConfig?.footerNote?.trim() || (isEn ? '— END OF EXAM (No reference materials permitted) —' : '— HẾT (Sinh viên không được sử dụng tài liệu) —')}
                </div>
              )}

              {isPaginatedView && a4Pages.length > 1 && (
                <div className="no-print flex items-center justify-between gap-2 pt-4 border-t border-slate-200 text-xs">
                  <button data-testid="qbank-preview-page-bottom-prev-btn" type="button" disabled={safePaperPage <= 1} onClick={() => setCurrentPaperPage((p) => Math.max(1, p - 1))} className="h-8 px-3 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold disabled:opacity-40 cursor-pointer inline-flex items-center gap-1">
                    <ChevronLeft className="w-3.5 h-3.5" /> Trang trước
                  </button>
                  <span className="font-semibold text-slate-600">Trang <strong className="text-[#008689]">{safePaperPage}</strong> / {a4Pages.length}</span>
                  <button data-testid="qbank-preview-page-bottom-next-btn" type="button" disabled={safePaperPage >= a4Pages.length} onClick={() => setCurrentPaperPage((p) => Math.min(a4Pages.length, p + 1))} className="h-8 px-3 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold disabled:opacity-40 cursor-pointer inline-flex items-center gap-1">
                    Trang sau <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <OmrAndQuickKeySidebar
        activeExamCode={activeExamCode} availableCodesCount={availableCodes.length}
        scopedVariantQuestions={scopedVariantQuestions} scopedVariantNumbers={scopedVariantNumbers}
        examStandard={examStandard} partNumberingMode={partNumberingMode} exportPartScope={exportPartScope}
        includeOmrSheet={includeOmrSheet} effectiveLang={effectiveLang} onViewAnswerKey={onViewAnswerKey}
      />

      {printConfig && printConfig.codes.length > 0 && (
        <MultiCodePrintMount
          printConfig={printConfig} activeVariantQuestions={activeVariantQuestions}
          examStandard={examStandard} preserveOrder={preserveOrder} exportPartScope={exportPartScope}
          effectiveLang={effectiveLang} partNumberingMode={partNumberingMode}
          universityName={universityName} facultyName={facultyName} displayPaperTitle={displayPaperTitle}
          subjectName={subjectName} examDuration={examDuration} isEn={isEn} customPaperConfig={customPaperConfig}
        />
      )}
    </div>
  );
};
