import React, { useEffect, useMemo, useState } from 'react';
import {
  Printer,
  FileQuestion,
  Image as ImageIcon,
  Edit3,
  Check,
  X,
  BookOpen,
  Scale,
  Plus,
  Trash2,
  Sliders,
  BookOpenCheck,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { LatexFormulaToolbar } from '../LatexFormulaToolbar';
import { repairLatexControlChars } from '../../utils/vietnameseFontUtils';
import { BloomLevel, Question } from '../../types';
import { AnswerMode, ExamStandardMode, PartNumberingMode, QuestionType } from '../../types/examBlueprint';
import { CustomExamPaperConfig, DEFAULT_CUSTOM_PAPER_CONFIG } from '../../types/examPaperConfig';
import {
  computeSectionAwareNumbers,
  detectExamLanguage,
  ExamLanguage,
  formatTrueFalseOptionForLang,
  normalizeSectionHeaderForExam,
  partitionExamQuestions,
  resolveEssayLineConfig,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import {
  computeExamPointsSummary,
  convertQuestionType,
  getAnswerModeShortLabel,
  getAvailableAnswerModesForType,
  isValidOmr2025NumericAnswer,
  QUESTION_TYPE_OPTIONS,
} from '../../utils/questionConversionUtils';
import { ExamVariantQuestion } from './types';
import { DynamicOmrPreview } from './DynamicOmrPreview';
import { resolveImageUrl } from '../../services/apiClient';
import { InteractiveExamImage } from '../common/InteractiveExamImage';
import { QuestionMediaEditor } from '../common/QuestionMediaEditor';
import { EssayLinesControl } from '../common/EssayLinesControl';
import { paginateExamQuestionsToA4Pages } from '../../utils/examPaginationUtils';
import { EmptyApprovedBankState } from './EmptyApprovedBankState';

const BLOOM_LEVEL_OPTIONS: BloomLevel[] = ['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Phân tích'];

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
  onOpenStructureModal?: (focusSectionKey?: string | null) => void;
  onAddQuestion?: () => void;
  totalApprovedPoolCount?: number;
  onBackToReview?: () => void;
}

export const PaperPreviewView: React.FC<PaperPreviewViewProps> = ({
  activeExamCode,
  availableCodes,
  onSelectExamCode,
  onPrint,
  universityName,
  facultyName,
  examTitle,
  subjectName,
  examDuration,
  activeVariantQuestions,
  onImageClick,
  onViewAnswerKey,
  onQuickEditQuestion,
  onDeleteQuestion,
  onRenameSectionTitle,
  printConfig = null,
  examStandard = 'UNIVERSITY_ABCD',
  partNumberingMode = 'restart',
  onPartNumberingModeChange,
  includeOmrSheet = true,
  onIncludeOmrSheetChange,
  exportPartScope = 'all',
  onExportPartScopeChange,
  examLanguageMode = 'auto',
  onExamLanguageModeChange,
  customPaperConfig = DEFAULT_CUSTOM_PAPER_CONFIG,
  onQuickPaperConfigChange,
  onOpenStructureModal,
  onAddQuestion,
  totalApprovedPoolCount,
  onBackToReview,
}) => {
  const [brokenImageIds, setBrokenImageIds] = useState<Record<string, boolean>>({});
  const [editingQId, setEditingQId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [editQuestionType, setEditQuestionType] = useState<QuestionType>('SINGLE_CHOICE');
  const [editAnswerMode, setEditAnswerMode] = useState<AnswerMode>('MCQ_OMR');
  const [editSectionTitle, setEditSectionTitle] = useState('');
  const [editPoints, setEditPoints] = useState<string>('');
  const [editingPartBanner, setEditingPartBanner] = useState<'part1' | 'part2' | null>(null);
  const [draftPartBannerText, setDraftPartBannerText] = useState('');
  const [editOptions, setEditOptions] = useState<
    Array<{ id: string; label: string; text: string; isCorrect: boolean }>
  >([]);
  const [editCorrectId, setEditCorrectId] = useState('');
  const [editCorrectIds, setEditCorrectIds] = useState<string[]>([]);
  const [editStatements, setEditStatements] = useState<
    Array<{ id: string; label: string; text: string; isCorrect: boolean; explanation?: string }>
  >([]);
  const [editPassageTitle, setEditPassageTitle] = useState('');
  const [editPassageContent, setEditPassageContent] = useState('');
  const [editShortAnswer, setEditShortAnswer] = useState('');
  const [editMatchingPairs, setEditMatchingPairs] = useState<Array<{ id: string; leftText: string; rightText: string }>>([]);
  const [editSampleAnswer, setEditSampleAnswer] = useState('');
  const [editEssayRubric, setEditEssayRubric] = useState<Array<{ step: string; score: number }>>([]);
  const [editExplanation, setEditExplanation] = useState('');
  const [editBloom, setEditBloom] = useState<BloomLevel>('Nhận biết');
  const [editHasImage, setEditHasImage] = useState(false);
  const [editImageUrl, setEditImageUrl] = useState('');
  const [editImageCaption, setEditImageCaption] = useState('');
  const [editAnswerLines, setEditAnswerLines] = useState<number>(3);
  const [editAnswerLineSpacing, setEditAnswerLineSpacing] = useState<'compact' | 'normal' | 'wide'>('normal');
  const [editAnswerLineWidthPct, setEditAnswerLineWidthPct] = useState<number>(100);
  const [editingSectionKey, setEditingSectionKey] = useState<string | null>(null);
  const [draftSectionTitle, setDraftSectionTitle] = useState<string>('');
  const [activeFocusField, setActiveFocusField] = useState<string>('stem');
  const [isPaginatedView, setIsPaginatedView] = useState<boolean>(false);
  const [currentPaperPage, setCurrentPaperPage] = useState<number>(1);
  const [pendingDeleteQId, setPendingDeleteQId] = useState<string | null>(null);

  const handleInsertFormula = (latexSnippet: string) => {
    if (activeFocusField === 'explanation') {
      setEditExplanation((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    } else if (activeFocusField === 'shortAnswer') {
      setEditShortAnswer((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    } else if (activeFocusField === 'sampleAnswer') {
      setEditSampleAnswer((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    } else if (activeFocusField.startsWith('opt:')) {
      const idx = Number(activeFocusField.slice(4));
      setEditOptions((prev) =>
        prev.map((o, i) => (i === idx ? { ...o, text: o.text ? `${o.text} ${latexSnippet}` : latexSnippet } : o))
      );
    } else if (activeFocusField.startsWith('stmt:')) {
      const idx = Number(activeFocusField.slice(5));
      setEditStatements((prev) =>
        prev.map((s, i) => (i === idx ? { ...s, text: s.text ? `${s.text} ${latexSnippet}` : latexSnippet } : s))
      );
    } else {
      setEditText((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    }
  };

  const handleStartEdit = (q: ExamVariantQuestion) => {
    setEditingQId(q.id);
    setActiveFocusField('stem');
    setEditText(repairLatexControlChars(q.question));
    setEditQuestionType((q.questionType as QuestionType) || 'SINGLE_CHOICE');
    setEditAnswerMode(resolveQuestionAnswerMode(q, examStandard));
    setEditSectionTitle(q.sectionTitle || '');
    setEditPoints(q.points !== undefined && q.points > 0 ? String(q.points) : '');
    const labels = ['A', 'B', 'C', 'D'];
    let opts = q.options && q.options.length > 0
      ? q.options.map((o, idx) => ({
          ...o,
          text: repairLatexControlChars(o.text),
          label: o.label || labels[idx] || String(idx + 1),
        }))
      : [
          { id: 'opt-a', label: 'A', text: 'Phương án A', isCorrect: true },
          { id: 'opt-b', label: 'B', text: 'Phương án B', isCorrect: false },
          { id: 'opt-c', label: 'C', text: 'Phương án C', isCorrect: false },
          { id: 'opt-d', label: 'D', text: 'Phương án D', isCorrect: false },
        ];
    setEditOptions(opts);
    const corrOpts = opts.filter((o) => o.isCorrect);
    const corr = corrOpts[0];
    const initialCorrectId = corr ? corr.id : (q.correctAnswerId || opts[0]?.id || '');
    setEditCorrectId(initialCorrectId);
    setEditCorrectIds(
      q.correctAnswerIds && q.correctAnswerIds.length > 0
        ? q.correctAnswerIds
        : corrOpts.length > 0
        ? corrOpts.map((o) => o.id)
        : initialCorrectId
        ? [initialCorrectId]
        : []
    );
    setEditStatements(
      q.statements && q.statements.length > 0
        ? q.statements.map((s) => ({ ...s }))
        : [
            { id: 'stmt-a', label: 'a', text: 'Nhận định a', isCorrect: true },
            { id: 'stmt-b', label: 'b', text: 'Nhận định b', isCorrect: false },
            { id: 'stmt-c', label: 'c', text: 'Nhận định c', isCorrect: true },
            { id: 'stmt-d', label: 'd', text: 'Nhận định d', isCorrect: false },
          ]
    );
    setEditPassageTitle(q.passageData?.title || '');
    setEditPassageContent(q.passageData?.content || '');
    setEditShortAnswer(
      q.shortAnswer !== null && q.shortAnswer !== undefined && String(q.shortAnswer).trim().toLowerCase() !== 'null'
        ? String(q.shortAnswer)
        : ''
    );
    setEditMatchingPairs((q.matchingPairs || []).map((p) => ({ ...p })));
    setEditSampleAnswer(repairLatexControlChars(q.sampleAnswer || ''));
    setEditEssayRubric(Array.isArray(q.essayRubric) ? q.essayRubric.map((r) => ({ ...r })) : []);
    setEditExplanation(repairLatexControlChars(q.explanation || ''));
    setEditBloom(q.bloomLevel || 'Nhận biết');
    const initialImg = q.imageUrl || (q as any).image_url || '';
    setEditImageUrl(initialImg);
    setEditHasImage(Boolean(q.hasImage || initialImg));
    setEditImageCaption(q.imageCaption || (q as any).image_caption || '');
    const lineCfg = resolveEssayLineConfig(q);
    setEditAnswerLines(lineCfg.lines);
    setEditAnswerLineSpacing(lineCfg.spacing);
    setEditAnswerLineWidthPct(lineCfg.widthPct);
  };

  const handleSwitchInlineTypeOrMode = (q: ExamVariantQuestion, nextType: QuestionType, nextMode?: AnswerMode) => {
    const converted = convertQuestionType(
      {
        ...(q as unknown as Question),
        question: editText,
        explanation: editExplanation,
        options: editOptions,
        correctAnswerId: editCorrectId,
        correctAnswerIds: editCorrectIds,
        statements: editStatements,
        shortAnswer: editShortAnswer,
        matchingPairs: editMatchingPairs,
        sampleAnswer: editSampleAnswer,
        essayRubric: editEssayRubric,
        answerLines: editAnswerLines,
        answerLineSpacing: editAnswerLineSpacing,
        answerLineWidthPct: editAnswerLineWidthPct,
        questionType: editQuestionType,
        answerMode: editAnswerMode,
      },
      nextType,
      nextMode
    );
    setEditQuestionType(converted.questionType || nextType);
    setEditAnswerMode(converted.answerMode || resolveQuestionAnswerMode(converted, examStandard));
    if (Array.isArray(converted.options)) {
      const cIds = new Set(converted.correctAnswerIds || (converted.correctAnswerId ? [converted.correctAnswerId] : []));
      setEditOptions(
        converted.options.map((o) => ({
          ...o,
          isCorrect: cIds.has(o.id),
        }))
      );
      setEditCorrectId(converted.correctAnswerId || converted.options[0]?.id || '');
      setEditCorrectIds(Array.from(cIds));
    }
    if (Array.isArray(converted.statements) && converted.statements.length > 0) {
      setEditStatements(converted.statements.map((s) => ({ ...s })));
    }
    if (converted.shortAnswer !== undefined) {
      setEditShortAnswer(String(converted.shortAnswer));
    }
    if (Array.isArray(converted.matchingPairs)) {
      setEditMatchingPairs(converted.matchingPairs.map((p) => ({ ...p })));
    }
    if (converted.sampleAnswer !== undefined) {
      setEditSampleAnswer(converted.sampleAnswer);
    }
    if (Array.isArray(converted.essayRubric)) {
      setEditEssayRubric(converted.essayRubric.map((r) => ({ ...r })));
    }
    if (converted.answerLines !== undefined) setEditAnswerLines(converted.answerLines);
    if (converted.answerLineSpacing) setEditAnswerLineSpacing(converted.answerLineSpacing);
    if (converted.answerLineWidthPct) setEditAnswerLineWidthPct(converted.answerLineWidthPct);
  };

  const handleSaveEdit = (q: ExamVariantQuestion) => {
    if (!onQuickEditQuestion) return;
    const qMode = editAnswerMode;
    const isTf = editQuestionType === 'TRUE_FALSE_GROUP' && editStatements.length > 0;
    const isShort = editQuestionType === 'SHORT_ANSWER' || (editQuestionType === 'GROUP_PASSAGE' && qMode === 'WRITTEN');
    const isPassage = Boolean(q.passageData);
    const isMultiple = qMode === 'MCQ_OMR' && (editQuestionType === 'MULTIPLE_RESPONSE' || editCorrectIds.length > 1);
    const cleanImgUrl = editHasImage && editImageUrl.trim() ? editImageUrl.trim() : '';
    const parsedPts = editPoints.trim() ? Number.parseFloat(editPoints) : NaN;

    const payload: any = {
      question: editText,
      explanation: editExplanation,
      bloomLevel: editBloom,
      questionType: editQuestionType,
      answerMode: editAnswerMode,
      sectionTitle: editSectionTitle.trim() || q.sectionTitle,
      points: Number.isFinite(parsedPts) && parsedPts >= 0 ? Math.round(parsedPts * 100) / 100 : undefined,
      hasImage: Boolean(cleanImgUrl),
      imageUrl: cleanImgUrl || undefined,
      image_url: cleanImgUrl || undefined,
      imageCaption: cleanImgUrl ? editImageCaption : undefined,
      image_caption: cleanImgUrl ? editImageCaption : undefined,
      hasFormula:
        editText.includes('$') ||
        editExplanation.includes('$') ||
        editShortAnswer.includes('$') ||
        editSampleAnswer.includes('$') ||
        editOptions.some((o) => o.text.includes('$')) ||
        editStatements.some((s) => s.text.includes('$')) ||
        editMatchingPairs.some((p) => p.leftText.includes('$') || p.rightText.includes('$')),
    };

    if (isTf) {
      payload.statements = editStatements;
    } else {
      payload.statements = undefined;
    }

    if (isPassage) {
      payload.passageData = {
        ...q.passageData,
        title: editPassageTitle,
        content: editPassageContent,
      };
    }

    if (isShort) {
      payload.shortAnswer = editShortAnswer.trim();
    } else {
      payload.shortAnswer = undefined;
    }

    if (editQuestionType === 'MATCHING') {
      payload.matchingPairs = editMatchingPairs;
    } else {
      payload.matchingPairs = undefined;
    }

    if (editQuestionType === 'ESSAY') {
      payload.sampleAnswer = editSampleAnswer;
      payload.essayRubric = editEssayRubric.filter((r) => r.step.trim().length > 0);
    } else if (editQuestionType === 'SINGLE_CHOICE') {
      payload.sampleAnswer = undefined;
      payload.essayRubric = undefined;
    }

    if (
      editQuestionType === 'ESSAY' ||
      isShort ||
      (editQuestionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')
    ) {
      payload.answerLines = Math.max(0, Math.min(500, editAnswerLines));
      payload.answerLineSpacing = editAnswerLineSpacing;
      payload.answerLineWidthPct = Math.max(30, Math.min(100, editAnswerLineWidthPct));
    }

    if (qMode === 'MCQ_OMR' && editOptions && editOptions.length > 0) {
      const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
      payload.options = editOptions.map((o, idx) => ({
        id: o.id || `opt-${idx}`,
        label: labels[idx] || String(idx + 1),
        text: o.text,
      }));
      if (isMultiple) {
        payload.correctAnswerIds = editCorrectIds.length > 0 ? editCorrectIds : [editOptions[0]?.id || 'opt-a'];
        payload.correctAnswerId = payload.correctAnswerIds[0];
      } else {
        payload.correctAnswerId = editCorrectId || editOptions[0]?.id || 'opt-a';
        payload.correctAnswerIds = [payload.correctAnswerId];
      }
    }

    setBrokenImageIds((prev) => ({ ...prev, [q.id]: false }));
    onQuickEditQuestion(q.id, payload);
    setEditingQId(null);
  };
  const preserveOrder = Boolean(customPaperConfig?.customSectionOrder);
  const partitionedPreview = partitionExamQuestions<ExamVariantQuestion>(
    activeVariantQuestions,
    examStandard,
    preserveOrder
  );
  const omrCountPreview = partitionedPreview.omrQuestions.length;
  const writtenCountPreview = partitionedPreview.writtenQuestions.length;
  const scopedVariantQuestions =
    exportPartScope === 'omr'
      ? partitionedPreview.omrQuestions
      : exportPartScope === 'written'
      ? partitionedPreview.writtenQuestions
      : partitionedPreview.orderedQuestions;
  const pointsSummary = computeExamPointsSummary(scopedVariantQuestions);
  const effectiveLang: ExamLanguage =
    examLanguageMode === 'auto'
      ? detectExamLanguage(activeVariantQuestions, subjectName, examTitle)
      : examLanguageMode;
  const distinctSectionsPreview = new Set(
    scopedVariantQuestions
      .map((q) => normalizeSectionHeaderForExam(q.sectionTitle, partitionedPreview.hasMixedParts && !preserveOrder, effectiveLang))
      .filter(Boolean)
  );
  const hasMultipleSectionsPreview = distinctSectionsPreview.size > 1;
  const scopedVariantNumbers = computeSectionAwareNumbers(scopedVariantQuestions, {
    examStandard,
    hasMixedParts:
      partitionedPreview.hasMixedParts && (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && !preserveOrder,
    examLanguage: effectiveLang,
    partNumberingMode,
  });
  const isEn = effectiveLang === 'en';
  const displayPaperTitle =
    isEn && examTitle.trim().toUpperCase() === 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN'
      ? 'MIDTERM / FINAL EXAMINATION PAPER'
      : examTitle;

  const a4Pages = useMemo(
    () =>
      paginateExamQuestionsToA4Pages(scopedVariantQuestions, {
        examStandard,
        hasMixedParts: partitionedPreview.hasMixedParts,
        exportPartScope,
        preserveOrder,
        examLang: effectiveLang,
      }),
    [scopedVariantQuestions, examStandard, partitionedPreview.hasMixedParts, exportPartScope, preserveOrder, effectiveLang]
  );

  useEffect(() => {
    setCurrentPaperPage(1);
  }, [activeExamCode, exportPartScope]);

  useEffect(() => {
    if (a4Pages.length > 0 && currentPaperPage > a4Pages.length) {
      setCurrentPaperPage(a4Pages.length);
    }
  }, [a4Pages.length, currentPaperPage]);

  const safePaperPage = Math.max(1, Math.min(currentPaperPage, Math.max(1, a4Pages.length)));
  const activePageSlice = isPaginatedView && a4Pages.length > 0 ? a4Pages[safePaperPage - 1] : null;
  const visibleQuestions = activePageSlice ? activePageSlice.questions : scopedVariantQuestions;
  const visibleStartIndex = activePageSlice ? activePageSlice.startIndex : 0;

  const renderSmartEssayLines = (
    linesCount: number,
    spacing: 'compact' | 'normal' | 'wide',
    widthPct: number,
    isShortType = false
  ) => {
    const rowH = spacing === 'compact' ? 'h-3.5' : spacing === 'wide' ? 'h-7' : 'h-5';
    if (linesCount <= 0) return null;
    if (isShortType && linesCount <= 1) {
      return (
        <div className="text-xs text-slate-700 flex items-end gap-1.5">
          <span className="shrink-0">{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</span>
          <span
            style={{ width: `${Math.min(widthPct, 82)}%` }}
            className="inline-block border-b border-dotted border-slate-500 h-4"
          />
        </div>
      );
    }
    const screenPreviewLimit = linesCount > 10 ? 8 : linesCount;
    const estPages = Math.max(1, Math.round((linesCount / 30) * 10) / 10);
    return (
      <div className="space-y-1.5 pt-0.5">
        {isShortType && (
          <div className="text-xs text-slate-600 font-medium">{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</div>
        )}
        {Array.from({ length: screenPreviewLimit }).map((_, lIdx) => (
          <div
            key={lIdx}
            style={{ width: `${widthPct}%` }}
            className={`border-b border-dotted border-slate-400 ${rowH}`}
          />
        ))}
        {linesCount > 10 && (
          <>
            <div className="no-print inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-teal-50/90 border border-teal-200 text-[11px] font-semibold text-[#008689]">
              <span>
                Đang cấu hình <strong>{linesCount}</strong> dòng chấm (~{estPages} trang giấy A4) — khi In hoặc Xuất Word/PDF sẽ xuất đủ {linesCount} dòng
              </span>
            </div>
            <div className="hidden print:block space-y-1.5">
              {Array.from({ length: linesCount - screenPreviewLimit }).map((_, extraIdx) => (
                <div
                  key={`extra-${extraIdx}`}
                  style={{ width: `${widthPct}%` }}
                  className={`border-b border-dotted border-slate-400 ${rowH}`}
                />
              ))}
            </div>
          </>
        )}
      </div>
    );
  };

  return (
    <div data-testid="qbank-paper-preview-view" className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
      {/* Left: A4 Exam Paper Preview */}
      <div className="xl:col-span-8 bg-white rounded-xl border border-slate-300 shadow-sm p-3.5 sm:p-6 md:p-8 space-y-4 sm:space-y-6">
        {/* Code Switcher Bar (Ẩn khi in) */}
        <div className="space-y-2.5 pb-4 border-b border-slate-200 no-print">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-bold text-slate-500 uppercase">
                Chọn Mã Đề Xem Trước:
              </span>
              {availableCodes.map((code) => (
                <button
                  data-testid={`qbank-preview-code-${code}-btn`}
                  key={code}
                  onClick={() => onSelectExamCode(code)}
                  className={`px-3 py-1 rounded-lg text-xs font-bold border transition-all cursor-pointer ${
                    activeExamCode === code
                      ? 'bg-[#008689] text-white border-[#008689]'
                      : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  Mã đề {code}
                </button>
              ))}
            </div>

            <button
              data-testid="qbank-preview-print-btn"
              onClick={onPrint}
              disabled={scopedVariantQuestions.length === 0}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer"
              title="In trực tiếp tờ đề hiện tại ra máy in hoặc lưu file PDF (Chỉ in nội dung tờ đề)"
            >
              <Printer className="w-3.5 h-3.5 text-[#008689]" />
              In trực tiếp tờ đề này
            </button>
          </div>

          {/* Interactive Part Scope, Numbering & OMR Toggle Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 text-[11px]">
            {onExportPartScopeChange && (omrCountPreview > 0 || writtenCountPreview > 0) && (
              <div className="flex flex-wrap items-center gap-1 bg-slate-100 p-1 rounded-lg border border-slate-200">
                <button
                  data-testid="qbank-preview-scope-all-btn"
                  type="button"
                  onClick={() => onExportPartScopeChange('all')}
                  className={`px-2 py-1 rounded-md font-bold transition-all cursor-pointer ${
                    exportPartScope === 'all' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Chung 1 tờ ({activeVariantQuestions.length})
                </button>
                {omrCountPreview > 0 && writtenCountPreview > 0 && (
                  <button
                    data-testid="qbank-preview-scope-separate-btn"
                    type="button"
                    onClick={() => onExportPartScopeChange('separate_sheets')}
                    className={`px-2 py-1 rounded-md font-bold transition-all cursor-pointer ${
                      exportPartScope === 'separate_sheets'
                        ? 'bg-teal-600 text-white shadow-2xs'
                        : 'text-[#006d70] hover:bg-teal-50'
                    }`}
                    title="Hiển thị & xuất cả 2 phần nhưng ngắt sang tờ riêng có khung đề mới cho Phần II Tự luận"
                  >
                    Tách 2 tờ (I &amp; II)
                  </button>
                )}
                {omrCountPreview > 0 && (
                  <button
                    data-testid="qbank-preview-scope-omr-btn"
                    type="button"
                    onClick={() => onExportPartScopeChange('omr')}
                    className={`px-2 py-1 rounded-md font-bold transition-all cursor-pointer ${
                      exportPartScope === 'omr' ? 'bg-white text-blue-700 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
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
                    className={`px-2 py-1 rounded-md font-bold transition-all cursor-pointer ${
                      exportPartScope === 'written' ? 'bg-white text-amber-800 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    Chỉ Phần II: Tự luận/Giấy ({writtenCountPreview})
                  </button>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              {onPartNumberingModeChange &&
                (partitionedPreview.hasMixedParts || hasMultipleSectionsPreview) &&
                (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && (
                <button
                  data-testid="qbank-preview-numbering-toggle-btn"
                  type="button"
                  onClick={() =>
                    onPartNumberingModeChange(partNumberingMode === 'restart' ? 'continuous' : 'restart')
                  }
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 cursor-pointer"
                  title="Chuyển cách đánh số qua từng Phần I, II, III, IV... (Bắt đầu lại từ Câu 1 hoặc Đánh nối tiếp)"
                >
                  Đánh số các Phần: <strong className="text-[#008689]">{partNumberingMode === 'restart' ? 'Từ Câu 1' : 'Nối tiếp'}</strong>
                </button>
              )}

              {onIncludeOmrSheetChange && omrCountPreview > 0 && exportPartScope !== 'written' && (
                <button
                  data-testid="qbank-preview-omr-toggle-btn"
                  type="button"
                  onClick={() => onIncludeOmrSheetChange(!includeOmrSheet)}
                  className={`px-2.5 py-1 rounded-lg border font-semibold cursor-pointer transition-colors ${
                    includeOmrSheet
                      ? 'bg-teal-50 border-teal-300 text-[#006d70]'
                      : 'bg-slate-50 border-slate-200 text-slate-600'
                  }`}
                >
                  Phiếu OMR khi xuất PDF: <strong>{includeOmrSheet ? 'BẬT' : 'TẮT'}</strong>
                </button>
              )}

              {onExamLanguageModeChange && (
                <button
                  data-testid="qbank-preview-lang-toggle-btn"
                  type="button"
                  onClick={() => {
                    const nextOrder: Array<'auto' | ExamLanguage> = ['auto', 'vi', 'en'];
                    const nextIdx = (nextOrder.indexOf(examLanguageMode) + 1) % nextOrder.length;
                    onExamLanguageModeChange(nextOrder[nextIdx]);
                  }}
                  title="Chuyển ngôn ngữ khung đề thi (Tự động theo câu hỏi / Tiếng Việt / Tiếng Anh)"
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 cursor-pointer"
                >
                  Khung đề:{' '}
                  <strong className="text-[#008689]">
                    {examLanguageMode === 'auto'
                      ? `Tự động (${effectiveLang.toUpperCase()})`
                      : examLanguageMode === 'en'
                      ? 'English'
                      : 'Tiếng Việt'}
                  </strong>
                </button>
              )}

              {onOpenStructureModal && (
                <button
                  data-testid="qbank-preview-open-structure-btn"
                  type="button"
                  onClick={() => onOpenStructureModal(null)}
                  className="px-2.5 py-1 rounded-lg border border-teal-300 bg-teal-50/70 hover:bg-teal-100 font-bold text-[#006d70] inline-flex items-center gap-1 cursor-pointer"
                  title="Quản lý cấu trúc các Phần, chuyển dạng cả Phần, đổi thứ tự, thang điểm & khung đề"
                >
                  <Sliders className="w-3 h-3" />
                  <span>Cấu trúc Phần &amp; Điểm{pointsSummary.hasExplicitPoints ? ` (${pointsSummary.totalPoints}đ)` : ''}</span>
                </button>
              )}

              {onAddQuestion && (
                <button
                  data-testid="qbank-preview-add-question-btn"
                  type="button"
                  onClick={onAddQuestion}
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:border-[#008689] font-semibold text-slate-700 inline-flex items-center gap-1 cursor-pointer"
                  title="Thêm 1 câu hỏi mới trực tiếp vào đề thi"
                >
                  <Plus className="w-3 h-3 text-[#008689]" />
                  <span>Thêm câu</span>
                </button>
              )}

              {a4Pages.length > 0 && (
                <button
                  data-testid="qbank-preview-pagination-toggle-btn"
                  type="button"
                  onClick={() => {
                    setIsPaginatedView((prev) => !prev);
                    setCurrentPaperPage(1);
                  }}
                  className={`px-2.5 py-1 rounded-lg border font-semibold inline-flex items-center gap-1 cursor-pointer transition-colors ${
                    isPaginatedView
                      ? 'bg-[#008689] border-[#008689] text-white'
                      : 'bg-white border-slate-200 hover:border-[#008689] text-slate-700'
                  }`}
                  title="Chuyển giữa cuộn cả đề dài và lật từng trang A4 gọn mắt"
                >
                  <BookOpenCheck className="w-3 h-3" />
                  <span>
                    {isPaginatedView
                      ? `Từng trang A4 (${a4Pages.length})`
                      : `Phân trang A4 (${a4Pages.length})`}
                  </span>
                </button>
              )}
            </div>
          </div>

          {isPaginatedView && a4Pages.length > 1 && (
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  data-testid="qbank-preview-page-prev-btn"
                  type="button"
                  disabled={safePaperPage <= 1}
                  onClick={() => setCurrentPaperPage((p) => Math.max(1, p - 1))}
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-bold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Trang trước</span>
                </button>
                <span className="font-bold text-slate-700 px-2">
                  Trang <strong className="text-[#008689]">{safePaperPage}</strong> / {a4Pages.length}
                </span>
                <button
                  data-testid="qbank-preview-page-next-btn"
                  type="button"
                  disabled={safePaperPage >= a4Pages.length}
                  onClick={() => setCurrentPaperPage((p) => Math.min(a4Pages.length, p + 1))}
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-bold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
                >
                  <span>Trang sau</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] text-slate-500">Nhảy tới trang:</span>
                <select
                  data-testid="qbank-preview-page-select"
                  value={safePaperPage}
                  onChange={(e) => setCurrentPaperPage(Number(e.target.value) || 1)}
                  className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-bold text-slate-800 max-w-[220px]"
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

        {/* Printable Exam Paper Container: Chỉ in toàn bộ nội dung trong tờ đề này */}
        <div id="printable-exam-paper" className="space-y-6">
          {/* Official University Header on A4 Paper (Trang 1 đầy đủ, Trang 2+ hiển thị thanh mã đề gọn khi bật Phân trang) */}
          {!isPaginatedView || safePaperPage === 1 ? (
          <div className="border-2 border-slate-800 p-4 rounded-lg exam-header-box">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-center border-b border-slate-300 pb-3">
              <div className="space-y-0.5">
                <p className="text-[11px] font-bold uppercase text-slate-700">
                  {universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM'}
                </p>
                <p className="text-xs font-extrabold uppercase text-slate-900">
                  {facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}
                </p>
              </div>
              <div className="space-y-0.5">
                <p className="text-xs font-extrabold uppercase text-slate-900">{displayPaperTitle}</p>
                <p className="text-[11px] font-semibold text-slate-700">
                  {isEn ? 'Subject:' : 'Học phần:'}{' '}
                  <span className="font-bold text-slate-900">
                    {subjectName || (isEn ? 'Untitled Subject' : 'Chưa đặt tên học phần')}
                  </span>
                </p>
                <p className="text-[11px] text-slate-600">
                  {isEn ? (
                    <>
                      Time allowed: <strong>{examDuration} minutes</strong> (Excluding distribution time)
                    </>
                  ) : (
                    <>
                      Thời gian làm bài: <strong>{examDuration} phút</strong> (Không kể thời gian phát đề)
                    </>
                  )}
                </p>
              </div>
            </div>

            <div className="pt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700">
              <div>
                {customPaperConfig?.studentNameLabel?.trim() ||
                  (isEn ? 'Student Name:' : 'Họ và tên sinh viên:')}{' '}
                ..........................................................{' '}
                {customPaperConfig?.studentIdLabel?.trim() || (isEn ? 'Student ID:' : 'MSSV:')}{' '}
                ..........................
              </div>
              <div className="px-3 py-1 border-2 border-slate-900 font-extrabold text-slate-900 uppercase">
                {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {activeExamCode}
              </div>
            </div>
          </div>
          ) : (
            <div className="flex items-center justify-between px-3.5 py-2 rounded-lg border border-slate-300 bg-slate-50/70 text-[11px] font-bold text-slate-600">
              <span className="truncate">{displayPaperTitle} • {subjectName || 'Học phần'}</span>
              <span className="shrink-0 text-slate-900">
                {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {activeExamCode} — Trang {safePaperPage}/{a4Pages.length}
              </span>
            </div>
          )}

          {/* Shuffled Questions List on A4 Paper or Empty State */}
          {scopedVariantQuestions.length === 0 ? (
            totalApprovedPoolCount === 0 ? (
              <EmptyApprovedBankState onBackToReview={onBackToReview} />
            ) : (
              <div className="py-12 px-4 text-center border border-dashed border-slate-200 rounded-xl bg-slate-50/50 space-y-3">
                <div className="w-12 h-12 rounded-full bg-teal-50 text-[#008689] flex items-center justify-center mx-auto">
                  <FileQuestion className="w-6 h-6" />
                </div>
                <div className="space-y-1 max-w-md mx-auto">
                  <h4 className="text-sm font-bold text-slate-800">
                    Chưa có câu hỏi nào trong phần xem này
                  </h4>
                  <p className="text-xs text-slate-500 leading-relaxed">
                    Vui lòng chọn phạm vi phần thi khác hoặc tạo thêm câu hỏi tại <strong>Bước 2 & Bước 3</strong>.
                  </p>
                </div>
              </div>
            )
          ) : (
            <>
              <div className="space-y-5 pt-2">
                {visibleQuestions.map((q, localIdx) => {
                  const index = visibleStartIndex + localIdx;
                  const qMode = resolveQuestionAnswerMode(q, examStandard);
                  const isWrittenQ = qMode === 'WRITTEN';
                  const prevQ = index > 0 ? scopedVariantQuestions[index - 1] : null;
                  const prevMode = prevQ ? resolveQuestionAnswerMode(prevQ, examStandard) : null;
                  const showMixedPartsBanner =
                    partitionedPreview.hasMixedParts &&
                    (exportPartScope === 'all' || exportPartScope === 'separate_sheets') &&
                    !preserveOrder;
                  const isPartIStart = index === 0 && !isWrittenQ && showMixedPartsBanner;
                  const isPartIIStart = isWrittenQ && (index === 0 || prevMode !== 'WRITTEN') && showMixedPartsBanner;
                  const displayNum =
                    exportPartScope === 'written' || partNumberingMode === 'continuous'
                      ? index + 1
                      : scopedVariantNumbers[index] ?? index + 1;

                  const normalizedSecTitle = normalizeSectionHeaderForExam(
                    q.sectionTitle,
                    showMixedPartsBanner,
                    effectiveLang
                  );
                  const isFirstOfSection =
                    Boolean(normalizedSecTitle) &&
                    (!prevQ ||
                      normalizeSectionHeaderForExam(prevQ.sectionTitle, showMixedPartsBanner, effectiveLang) !==
                        normalizedSecTitle ||
                      isPartIStart ||
                      isPartIIStart);
                  const isFirstOfPassage =
                    q.passageData &&
                    (!prevQ || prevQ.passageData?.id !== q.passageData.id);
                  const isInlineEditing = editingQId === q.id;
                  const defaultPart1Text = isEn
                    ? `PART I: OBJECTIVE MULTIPLE CHOICE (${partitionedPreview.hasOmr2025 ? '2025 STANDARD' : 'OMR SHEET A–B–C–D'})`
                    : `PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (${partitionedPreview.hasOmr2025 ? 'CHUẨN BỘ GD&ĐT 2025' : 'TÔ PHIẾU OMR A–B–C–D'})`;
                  const defaultPart2Text = isEn
                    ? 'PART II: WRITTEN & CONSTRUCTED RESPONSE'
                    : 'PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY';
                  const part1DisplayText = customPaperConfig?.part1Title?.trim() || defaultPart1Text;
                  const part2DisplayText = customPaperConfig?.part2Title?.trim() || defaultPart2Text;

                  return (
                    <React.Fragment key={`${activeExamCode}-${q.id}`}>
                      {/* Top-Level Part Separator Banner (PHẦN I / PHẦN II — cho phép sửa trực tiếp) */}
                      {isPartIStart && (
                        <div className="px-3.5 py-2 rounded-lg bg-blue-50/80 border-2 border-blue-800 text-blue-950 font-extrabold text-xs sm:text-sm uppercase tracking-wide flex items-center justify-between gap-2 group/p1">
                          {editingPartBanner === 'part1' ? (
                            <div className="flex items-center gap-2 flex-1 no-print">
                              <input
                                data-testid="qbank-preview-edit-part1-input"
                                type="text"
                                value={draftPartBannerText}
                                onChange={(e) => setDraftPartBannerText(e.target.value)}
                                className="flex-1 px-2 py-1 rounded border border-blue-400 bg-white text-slate-900 text-xs font-bold"
                                autoFocus
                              />
                              <button
                                data-testid="qbank-preview-save-part1-btn"
                                type="button"
                                onClick={() => {
                                  onQuickPaperConfigChange?.({ part1Title: draftPartBannerText.trim() });
                                  setEditingPartBanner(null);
                                }}
                                className="px-2.5 py-1 rounded bg-blue-700 text-white text-xs font-bold cursor-pointer"
                              >
                                Lưu
                              </button>
                            </div>
                          ) : (
                            <>
                              <span>{part1DisplayText}</span>
                              {onQuickPaperConfigChange && (
                                <button
                                  data-testid="qbank-preview-edit-part1-btn"
                                  type="button"
                                  onClick={() => {
                                    setEditingPartBanner('part1');
                                    setDraftPartBannerText(part1DisplayText);
                                  }}
                                  className="opacity-60 group-hover/p1:opacity-100 p-1 rounded hover:bg-blue-100 text-blue-800 no-print cursor-pointer"
                                  title="Sửa tiêu đề banner Phần I"
                                >
                                  <Edit3 className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      )}
                      {isPartIIStart && (
                        <>
                          {exportPartScope === 'separate_sheets' && index > 0 && (
                            <div className="my-5 space-y-4">
                              <div className="text-center text-[11px] font-bold uppercase text-slate-500 border-t border-slate-300 pt-2">
                                {isEn
                                  ? '— END OF PART I (OBJECTIVE MULTIPLE CHOICE SHEET) —'
                                  : '— HẾT PHẦN I (NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —'}
                              </div>
                              <div className="flex items-center gap-2 text-[10.5px] font-bold text-[#006d70] bg-teal-50 border border-dashed border-[#008689]/50 rounded-lg px-3 py-1.5 no-print">
                                <span className="flex-1 border-t border-dashed border-[#008689]/40" />
                                <span>TỜ 2 RIÊNG BIỆT (SANG TRANG KHI IN / XUẤT FILE)</span>
                                <span className="flex-1 border-t border-dashed border-[#008689]/40" />
                              </div>
                              <div className="border-2 border-slate-800 p-4 rounded-lg exam-header-box">
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-center border-b border-slate-300 pb-3">
                                  <div className="space-y-0.5">
                                    <p className="text-[11px] font-bold uppercase text-slate-700">
                                      {universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM'}
                                    </p>
                                    <p className="text-xs font-extrabold uppercase text-slate-900">
                                      {facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}
                                    </p>
                                  </div>
                                  <div className="space-y-0.5">
                                    <p className="text-xs font-extrabold uppercase text-slate-900">{displayPaperTitle}</p>
                                    <p className="text-[11px] font-semibold text-slate-700">
                                      {isEn ? 'Subject:' : 'Học phần:'}{' '}
                                      <span className="font-bold text-slate-900">
                                        {subjectName || (isEn ? 'Untitled Subject' : 'Chưa đặt tên học phần')}
                                      </span>
                                    </p>
                                    <p className="text-[11px] text-slate-600">
                                      {isEn
                                        ? `Time allowed: ${examDuration} minutes (Excluding distribution time)`
                                        : `Thời gian làm bài: ${examDuration} phút (Không kể thời gian phát đề)`}
                                    </p>
                                  </div>
                                </div>
                                <div className="pt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700">
                                  <div>
                                    {customPaperConfig?.studentNameLabel?.trim() ||
                                      (isEn ? 'Student Name:' : 'Họ và tên sinh viên:')}{' '}
                                    ..........................................................{' '}
                                    {customPaperConfig?.studentIdLabel?.trim() || (isEn ? 'Student ID:' : 'MSSV:')}{' '}
                                    ..........................
                                  </div>
                                  <div className="px-3 py-1 border-2 border-slate-900 font-extrabold text-slate-900 uppercase">
                                    {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {activeExamCode}
                                  </div>
                                </div>
                              </div>
                            </div>
                          )}
                          <div className="mt-4 px-3.5 py-2 rounded-lg bg-amber-50/90 border-2 border-amber-800 text-amber-950 font-extrabold text-xs sm:text-sm uppercase tracking-wide print:break-before-auto flex items-center justify-between gap-2 group/p2">
                          {editingPartBanner === 'part2' ? (
                            <div className="flex items-center gap-2 flex-1 no-print">
                              <input
                                data-testid="qbank-preview-edit-part2-input"
                                type="text"
                                value={draftPartBannerText}
                                onChange={(e) => setDraftPartBannerText(e.target.value)}
                                className="flex-1 px-2 py-1 rounded border border-amber-500 bg-white text-slate-900 text-xs font-bold"
                                autoFocus
                              />
                              <button
                                data-testid="qbank-preview-save-part2-btn"
                                type="button"
                                onClick={() => {
                                  onQuickPaperConfigChange?.({ part2Title: draftPartBannerText.trim() });
                                  setEditingPartBanner(null);
                                }}
                                className="px-2.5 py-1 rounded bg-amber-700 text-white text-xs font-bold cursor-pointer"
                              >
                                Lưu
                              </button>
                            </div>
                          ) : (
                            <>
                              <span>{part2DisplayText}</span>
                              {onQuickPaperConfigChange && (
                                <button
                                  data-testid="qbank-preview-edit-part2-btn"
                                  type="button"
                                  onClick={() => {
                                    setEditingPartBanner('part2');
                                    setDraftPartBannerText(part2DisplayText);
                                  }}
                                  className="opacity-60 group-hover/p2:opacity-100 p-1 rounded hover:bg-amber-100 text-amber-800 no-print cursor-pointer"
                                  title="Sửa tiêu đề banner Phần II"
                                >
                                  <Edit3 className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </>
                          )}
                        </div>
                        </>
                      )}

                      {/* Section Header Banner (Sub-section Title — hỗ trợ chỉnh sửa trực tiếp EN/VI + mở Chỉnh Phần) */}
                      {isFirstOfSection && normalizedSecTitle && (() => {
                        const sectionRawKey = (q.sectionTitle || '').trim() || '__EMPTY_SECTION__';
                        const isSectionEditing = editingSectionKey === `${sectionRawKey}::${q.id}`;
                        return (
                          <div className="pt-3 pb-1.5 border-b-2 border-slate-800 flex items-center justify-between gap-2 group/sec">
                            {isSectionEditing ? (
                              <div className="flex items-center gap-2 flex-1 no-print">
                                <input
                                  data-testid="qbank-preview-edit-section-title-input"
                                  type="text"
                                  value={draftSectionTitle}
                                  onChange={(e) => setDraftSectionTitle(e.target.value)}
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter' && draftSectionTitle.trim()) {
                                      onRenameSectionTitle?.(sectionRawKey, draftSectionTitle.trim());
                                      setEditingSectionKey(null);
                                    } else if (e.key === 'Escape') {
                                      setEditingSectionKey(null);
                                    }
                                  }}
                                  placeholder="Nhập tiêu đề phần mới (Tiếng Việt / Tiếng Anh)..."
                                  className="flex-1 px-2.5 py-1 text-xs sm:text-sm font-bold border border-teal-400 rounded-lg bg-white text-slate-900 focus:outline-none focus:ring-1 focus:ring-[#008689]"
                                  autoFocus
                                />
                                <button
                                  data-testid="qbank-preview-save-section-title-btn"
                                  type="button"
                                  onClick={() => {
                                    if (draftSectionTitle.trim()) {
                                      onRenameSectionTitle?.(sectionRawKey, draftSectionTitle.trim());
                                    }
                                    setEditingSectionKey(null);
                                  }}
                                  className="px-2.5 py-1 rounded-lg bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold flex items-center gap-1 cursor-pointer"
                                >
                                  <Check className="w-3.5 h-3.5" /> Lưu
                                </button>
                                <button
                                  data-testid="qbank-preview-cancel-section-title-btn"
                                  type="button"
                                  onClick={() => setEditingSectionKey(null)}
                                  className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-semibold cursor-pointer"
                                >
                                  Hủy
                                </button>
                              </div>
                            ) : (
                              <>
                                <h4 className="text-xs sm:text-sm font-extrabold text-slate-900 uppercase tracking-wide">
                                  {normalizedSecTitle}
                                </h4>
                                <div className="flex items-center gap-1 no-print shrink-0">
                                  {onRenameSectionTitle && (
                                    <button
                                      data-testid={`qbank-preview-edit-section-${q.id}-btn`}
                                      type="button"
                                      onClick={() => {
                                        setEditingSectionKey(`${sectionRawKey}::${q.id}`);
                                        setDraftSectionTitle(q.sectionTitle?.trim() || normalizedSecTitle);
                                      }}
                                      className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-slate-500 hover:text-teal-700 text-[11px] font-medium transition-all cursor-pointer"
                                      title="Đổi tên tiêu đề phần này"
                                    >
                                      <Edit3 className="w-3 h-3" />
                                      <span className="hidden sm:inline">Đổi tên phần</span>
                                    </button>
                                  )}
                                  {onOpenStructureModal && (
                                    <button
                                      data-testid={`qbank-preview-edit-section-batch-${q.id}-btn`}
                                      type="button"
                                      onClick={() => onOpenStructureModal(sectionRawKey)}
                                      className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-[#008689] text-[11px] font-bold transition-all cursor-pointer"
                                      title="Chuyển dạng cả Phần, đổi thứ tự hoặc gán điểm cho Phần này"
                                    >
                                      <Sliders className="w-3 h-3" />
                                      <span className="hidden sm:inline">Chỉnh Phần</span>
                                    </button>
                                  )}
                                </div>
                              </>
                            )}
                          </div>
                        );
                      })()}

                      {/* Passage Header & Content (Render 1 lần cho cụm câu hỏi chùm — bọc MathRenderer!) */}
                      {isFirstOfPassage && q.passageData && (
                        <div className="my-3 p-3.5 rounded-xl bg-purple-50/70 border border-purple-200 text-xs text-slate-800 space-y-2 print:border-slate-300 print:bg-white">
                          <div className="flex items-center gap-2 font-bold text-purple-900 text-xs uppercase tracking-wide">
                            <BookOpen className="w-4 h-4 text-purple-700 shrink-0" />
                            <span>
                              {q.passageData.title ||
                                (isEn ? 'Shared Reading Passage / Context' : 'Bài đọc / Kịch bản Tình huống dùng chung')}
                            </span>
                          </div>
                          <div className="text-slate-800 leading-relaxed text-xs whitespace-pre-wrap font-sans">
                            <MathRenderer content={q.passageData.content} />
                          </div>
                          {q.passageData.imageUrl && (
                            <div className="text-center pt-1">
                              <img
                                src={resolveImageUrl(q.passageData.imageUrl)}
                                alt={q.passageData.imageCaption || 'Sơ đồ bài đọc'}
                                className="max-h-48 mx-auto rounded object-contain border border-purple-200"
                              />
                            </div>
                          )}
                        </div>
                      )}

                      <div
                        data-question-id={q.id}
                        className={`space-y-2 text-sm text-slate-900 exam-question-item group relative ${
                          isWrittenQ && resolveEssayLineConfig(q).lines > 4 ? 'exam-question-flow' : ''
                        }`}
                      >
                        {/* Question Text & Inline Comprehensive Edit */}
                        {isInlineEditing ? (
                          <div className="p-4 rounded-xl border-2 border-teal-500 bg-teal-50/20 space-y-3.5 no-print shadow-sm">
                            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-teal-200">
                              <span className="text-xs font-bold text-teal-800 uppercase flex items-center gap-1.5">
                                <Edit3 className="w-3.5 h-3.5 text-teal-600" />
                                Chỉnh sửa toàn diện câu {index + 1}
                              </span>
                              <div className="flex flex-wrap items-center gap-2">
                                <select
                                  data-testid={`qbank-preview-edit-qtype-${q.id}-select`}
                                  value={editQuestionType}
                                  onChange={(e) =>
                                    handleSwitchInlineTypeOrMode(q, e.target.value as QuestionType)
                                  }
                                  title="Đổi dạng câu hỏi ngay tại đây"
                                  className="px-2 py-0.5 rounded border border-teal-300 bg-white text-[11px] font-bold text-[#006d70] focus:outline-none focus:border-teal-500"
                                >
                                  {QUESTION_TYPE_OPTIONS.map((opt) => (
                                    <option key={opt.value} value={opt.value}>
                                      {opt.shortLabel}
                                    </option>
                                  ))}
                                </select>
                                <select
                                  data-testid={`qbank-preview-edit-amode-${q.id}-select`}
                                  value={editAnswerMode}
                                  onChange={(e) =>
                                    handleSwitchInlineTypeOrMode(q, editQuestionType, e.target.value as AnswerMode)
                                  }
                                  title="Đổi hình thức trả lời (Tô OMR / Tự luận giấy / Bộ GD 2025)"
                                  className="px-2 py-0.5 rounded border border-teal-300 bg-white text-[11px] font-semibold text-slate-700 focus:outline-none focus:border-teal-500"
                                >
                                  {getAvailableAnswerModesForType(editQuestionType).map((m) => (
                                    <option key={m} value={m}>
                                      {getAnswerModeShortLabel(m, editQuestionType)}
                                    </option>
                                  ))}
                                </select>
                                <div className="flex items-center gap-1">
                                  <span className="text-[11px] font-semibold text-slate-600">Điểm:</span>
                                  <input
                                    data-testid={`qbank-preview-edit-points-${q.id}-input`}
                                    type="number"
                                    step="0.25"
                                    min={0}
                                    placeholder="0"
                                    value={editPoints}
                                    onChange={(e) => setEditPoints(e.target.value)}
                                    className="w-14 px-1.5 py-0.5 rounded border border-teal-300 bg-white text-[11px] font-bold text-slate-700"
                                  />
                                </div>
                                <div className="flex items-center gap-1">
                                  <span className="text-[11px] font-semibold text-slate-600">Bloom:</span>
                                  <select
                                    data-testid={`qbank-preview-edit-bloom-${q.id}-select`}
                                    value={editBloom}
                                    onChange={(e) => setEditBloom(e.target.value as BloomLevel)}
                                    className="px-2 py-0.5 rounded border border-teal-300 bg-white text-[11px] font-semibold text-slate-700 focus:outline-none focus:border-teal-500"
                                  >
                                    {BLOOM_LEVEL_OPTIONS.map((lvl) => (
                                      <option key={lvl} value={lvl}>
                                        {lvl}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-2">
                              <span className="text-[11px] font-semibold text-slate-600 shrink-0">Thuộc Phần:</span>
                              <input
                                data-testid={`qbank-preview-edit-section-${q.id}-input`}
                                type="text"
                                value={editSectionTitle}
                                onChange={(e) => setEditSectionTitle(e.target.value)}
                                placeholder="Tên phần chứa câu hỏi này (để trống = giữ phần mặc định)..."
                                className="flex-1 px-2 py-1 text-xs border border-slate-200 rounded bg-white text-slate-800 focus:outline-none focus:border-teal-500"
                              />
                            </div>

                            {/* Passage Editor if question has passageData */}
                            {q.passageData && (
                              <div className="p-3 rounded-lg bg-purple-50/60 border border-purple-200 space-y-2">
                                <label className="text-[11px] font-bold text-purple-900 flex items-center gap-1">
                                  <BookOpen className="w-3.5 h-3.5 text-purple-700" /> Tiêu đề & Nội dung bài đọc chung (Passage):
                                </label>
                                <input
                                  data-testid={`qbank-preview-edit-passage-title-${q.id}-input`}
                                  type="text"
                                  value={editPassageTitle}
                                  onChange={(e) => setEditPassageTitle(e.target.value)}
                                  placeholder="Tiêu đề bài đọc / tình huống..."
                                  className="w-full p-2 text-xs border border-purple-200 rounded bg-white text-slate-800 focus:outline-none focus:border-purple-400 font-semibold"
                                />
                                <textarea
                                  data-testid={`qbank-preview-edit-passage-content-${q.id}-textarea`}
                                  value={editPassageContent}
                                  onChange={(e) => setEditPassageContent(e.target.value)}
                                  rows={3}
                                  placeholder="Nội dung bài đọc..."
                                  className="w-full p-2 text-xs border border-purple-200 rounded bg-white text-slate-800 focus:outline-none focus:border-purple-400 font-sans leading-relaxed"
                                />
                              </div>
                            )}

                            {/* Formula Toolbar */}
                            <LatexFormulaToolbar onInsert={handleInsertFormula} />

                            {/* Question Text */}
                            <div className="space-y-1">
                              <label className="text-[11px] font-bold text-slate-700">Nội dung câu hỏi (Hỗ trợ công thức toán LaTeX):</label>
                              <textarea
                                data-testid={`qbank-preview-edit-stem-${q.id}-textarea`}
                                value={editText}
                                onFocus={() => setActiveFocusField('stem')}
                                onChange={(e) => setEditText(e.target.value)}
                                rows={2}
                                className="w-full p-2 text-xs border border-slate-300 rounded bg-white text-slate-800 focus:outline-none focus:border-teal-500 font-medium"
                              />
                              {(editText.includes('$') || editText.includes('\\')) && (
                                <div className="px-2 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-700 flex items-center gap-1.5">
                                  <span className="text-[10px] font-mono uppercase text-slate-400 font-bold shrink-0">KaTeX:</span>
                                  <div className="overflow-x-auto">
                                    <MathRenderer content={editText} inline />
                                  </div>
                                </div>
                              )}
                            </div>

                            {/* Full Media & Diagram Editor (Studio / Snipper / Upload / URL / Caption / Remove) */}
                            <QuestionMediaEditor
                              questionId={q.id}
                              textbookName={q.textbookName || subjectName}
                              imageUrl={editHasImage ? editImageUrl : ''}
                              imageCaption={editImageCaption}
                              onImageChange={(url, hasImg, cap) => {
                                setEditImageUrl(url);
                                setEditHasImage(hasImg);
                                if (cap !== undefined) setEditImageCaption(cap);
                              }}
                              onCaptionChange={setEditImageCaption}
                              onOpenZoom={(url, cap) => onImageClick(url, cap)}
                            />

                            {/* True / False Statements Editor */}
                            {editQuestionType === 'TRUE_FALSE_GROUP' && editAnswerMode !== 'MCQ_OMR' ? (
                              <div className="space-y-2 pt-1">
                                <label className="text-[11px] font-bold text-slate-700 flex items-center gap-1">
                                  <Scale className="w-3.5 h-3.5 text-emerald-600" /> Các nhận định đánh giá Đúng / Sai:
                                </label>
                                {editStatements.map((stmt, sIdx) => (
                                  <div key={stmt.id || sIdx} className="flex items-center gap-2 p-2 rounded-lg bg-white border border-slate-200">
                                    <span className="w-5 h-5 rounded-full bg-slate-100 text-slate-700 font-bold text-[11px] flex items-center justify-center shrink-0 border border-slate-200">
                                      {stmt.label || String.fromCharCode(97 + sIdx)})
                                    </span>
                                    <input
                                      data-testid={`qbank-preview-edit-stmt-text-${q.id}-${sIdx}-input`}
                                      type="text"
                                      value={stmt.text}
                                      onChange={(e) => {
                                        const next = [...editStatements];
                                        next[sIdx] = { ...next[sIdx], text: e.target.value };
                                        setEditStatements(next);
                                      }}
                                      className="flex-1 p-1 text-xs border border-slate-200 rounded bg-white focus:outline-none focus:border-teal-500"
                                      placeholder="Nội dung nhận định..."
                                    />
                                    <button
                                      data-testid={`qbank-preview-edit-stmt-true-${q.id}-${sIdx}-btn`}
                                      type="button"
                                      onClick={() => {
                                        const next = [...editStatements];
                                        next[sIdx] = { ...next[sIdx], isCorrect: true };
                                        setEditStatements(next);
                                      }}
                                      className={`px-2.5 py-1 rounded text-xs font-bold transition-all cursor-pointer ${
                                        stmt.isCorrect
                                          ? 'bg-emerald-600 text-white shadow-2xs'
                                          : 'bg-slate-100 text-slate-400 hover:bg-slate-200'
                                      }`}
                                    >
                                      ĐÚNG
                                    </button>
                                    <button
                                      data-testid={`qbank-preview-edit-stmt-false-${q.id}-${sIdx}-btn`}
                                      type="button"
                                      onClick={() => {
                                        const next = [...editStatements];
                                        next[sIdx] = { ...next[sIdx], isCorrect: false };
                                        setEditStatements(next);
                                      }}
                                      className={`px-2.5 py-1 rounded text-xs font-bold transition-all cursor-pointer ${
                                        !stmt.isCorrect
                                          ? 'bg-rose-600 text-white shadow-2xs'
                                          : 'bg-slate-100 text-slate-400 hover:bg-slate-200'
                                      }`}
                                    >
                                      SAI
                                    </button>
                                  </div>
                                ))}
                              </div>
                            ) : ((editQuestionType === 'SHORT_ANSWER' || (editQuestionType === 'GROUP_PASSAGE' && editAnswerMode === 'WRITTEN')) && editAnswerMode !== 'MCQ_OMR') ? (
                              <div className="space-y-1 pt-1">
                                <label className="text-[11px] font-bold text-slate-700">
                                  {editAnswerMode === 'OMR_2025' ? 'Đáp án điền số (Bộ GD 2025):' : 'Đáp án Tự luận ngắn / Điền tay:'}
                                </label>
                                <input
                                  data-testid={`qbank-preview-edit-short-ans-${q.id}-input`}
                                  type="text"
                                  value={editShortAnswer}
                                  onChange={(e) => setEditShortAnswer(e.target.value)}
                                  placeholder="Nhập giá trị hoặc từ/câu đáp án chính xác..."
                                  className="w-full p-2 text-xs border border-slate-300 rounded bg-white text-slate-800 focus:outline-none focus:border-teal-500 font-mono font-bold"
                                />
                                {editAnswerMode !== 'OMR_2025' && (
                                  <div className="grid grid-cols-3 gap-2 pt-1.5 text-[11px]">
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Số dòng chấm (0–500):</span>
                                      <input
                                        data-testid={`qbank-preview-edit-lines-count-${q.id}-input`}
                                        type="number"
                                        min={0}
                                        max={500}
                                        value={editAnswerLines}
                                        onChange={(e) => setEditAnswerLines(Math.max(0, Math.min(500, Number(e.target.value) || 0)))}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      />
                                    </label>
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Giãn dòng:</span>
                                      <select
                                        data-testid={`qbank-preview-edit-lines-spacing-${q.id}-select`}
                                        value={editAnswerLineSpacing}
                                        onChange={(e) => setEditAnswerLineSpacing(e.target.value as any)}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      >
                                        <option value="compact">Khít (ngắn)</option>
                                        <option value="normal">Tiêu chuẩn</option>
                                        <option value="wide">Rộng (thưa)</option>
                                      </select>
                                    </label>
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Độ dài dòng:</span>
                                      <select
                                        data-testid={`qbank-preview-edit-lines-width-${q.id}-select`}
                                        value={editAnswerLineWidthPct}
                                        onChange={(e) => setEditAnswerLineWidthPct(Number(e.target.value) || 100)}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      >
                                        <option value={50}>Ngắn (50%)</option>
                                        <option value={75}>Vừa (75%)</option>
                                        <option value={100}>Đủ dòng (100%)</option>
                                      </select>
                                    </label>
                                  </div>
                                )}
                              </div>
                            ) : editQuestionType === 'MATCHING' && editAnswerMode !== 'MCQ_OMR' ? (
                              <div className="space-y-2 pt-1">
                                <label className="text-[11px] font-bold text-cyan-800">Các cặp Ghép đôi (Cột A ↔ Cột B):</label>
                                {editMatchingPairs.map((pair, pIdx) => (
                                  <div key={pair.id || pIdx} className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                    <input
                                      data-testid={`qbank-preview-edit-match-left-${q.id}-${pIdx}-input`}
                                      type="text"
                                      value={pair.leftText}
                                      onChange={(e) => {
                                        const next = [...editMatchingPairs];
                                        next[pIdx] = { ...next[pIdx], leftText: e.target.value };
                                        setEditMatchingPairs(next);
                                      }}
                                      className="p-1.5 text-xs border border-slate-300 rounded bg-white"
                                      placeholder={`Cột A (${pIdx + 1})`}
                                    />
                                    <input
                                      data-testid={`qbank-preview-edit-match-right-${q.id}-${pIdx}-input`}
                                      type="text"
                                      value={pair.rightText}
                                      onChange={(e) => {
                                        const next = [...editMatchingPairs];
                                        next[pIdx] = { ...next[pIdx], rightText: e.target.value };
                                        setEditMatchingPairs(next);
                                      }}
                                      className="p-1.5 text-xs border border-slate-300 rounded bg-white"
                                      placeholder={`Cột B (${String.fromCharCode(65 + pIdx)})`}
                                    />
                                  </div>
                                ))}
                              </div>
                            ) : editQuestionType === 'ESSAY' ? (
                              <div className="space-y-2.5 pt-1">
                                <div className="space-y-1">
                                  <label className="text-[11px] font-bold text-rose-800">Bài giải mẫu / Hướng dẫn chấm Tự luận:</label>
                                  <textarea
                                    data-testid={`qbank-preview-edit-essay-sample-${q.id}-textarea`}
                                    rows={3}
                                    value={editSampleAnswer}
                                    onFocus={() => setActiveFocusField('sampleAnswer')}
                                    onChange={(e) => setEditSampleAnswer(e.target.value)}
                                    className="w-full p-2 text-xs border border-slate-300 rounded bg-white"
                                    placeholder="Nhập các bước giải mẫu..."
                                  />
                                  {(editSampleAnswer.includes('$') || editSampleAnswer.includes('\\')) && (
                                    <div className="px-2 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-700 flex items-center gap-1.5">
                                      <span className="text-[10px] font-mono uppercase text-slate-400 font-bold shrink-0">KaTeX:</span>
                                      <div className="overflow-x-auto">
                                        <MathRenderer content={editSampleAnswer} inline />
                                      </div>
                                    </div>
                                  )}
                                </div>

                                <div className="space-y-1.5 p-2.5 rounded-lg bg-rose-50/50 border border-rose-200">
                                  <div className="flex items-center justify-between">
                                    <label className="text-[11px] font-bold text-rose-800">Thang điểm chấm ý (Rubric):</label>
                                    <button
                                      data-testid={`qbank-preview-edit-essay-rubric-add-${q.id}-btn`}
                                      type="button"
                                      onClick={() => setEditEssayRubric((prev) => [...prev, { step: '', score: 0.5 }])}
                                      className="text-[11px] font-semibold text-rose-700 hover:underline flex items-center gap-1 cursor-pointer"
                                    >
                                      <Plus className="w-3 h-3" /> Thêm ý chấm
                                    </button>
                                  </div>
                                  {editEssayRubric.map((rb, rIdx) => (
                                    <div key={rIdx} className="flex items-center gap-2">
                                      <input
                                        data-testid={`qbank-preview-edit-essay-rubric-step-${q.id}-${rIdx}-input`}
                                        type="text"
                                        value={rb.step}
                                        onChange={(e) => {
                                          const next = [...editEssayRubric];
                                          next[rIdx] = { ...next[rIdx], step: e.target.value };
                                          setEditEssayRubric(next);
                                        }}
                                        placeholder={`Ý ${rIdx + 1}...`}
                                        className="flex-1 px-2 py-1 text-xs rounded border border-rose-200 bg-white"
                                      />
                                      <input
                                        data-testid={`qbank-preview-edit-essay-rubric-score-${q.id}-${rIdx}-input`}
                                        type="number"
                                        step="0.25"
                                        min="0"
                                        value={rb.score}
                                        onChange={(e) => {
                                          const next = [...editEssayRubric];
                                          next[rIdx] = { ...next[rIdx], score: Number(e.target.value) || 0 };
                                          setEditEssayRubric(next);
                                        }}
                                        className="w-16 px-2 py-1 text-xs rounded border border-rose-200 bg-white text-center font-semibold"
                                      />
                                      <button
                                        data-testid={`qbank-preview-edit-essay-rubric-remove-${q.id}-${rIdx}-btn`}
                                        type="button"
                                        onClick={() => setEditEssayRubric((prev) => prev.filter((_, idx) => idx !== rIdx))}
                                        className="p-1 text-slate-400 hover:text-rose-600 cursor-pointer"
                                        title="Xóa ý chấm"
                                      >
                                        <Trash2 className="w-3.5 h-3.5" />
                                      </button>
                                    </div>
                                  ))}
                                </div>

                                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
                                  <span className="text-[11px] font-bold text-slate-700 block">
                                    Tùy chỉnh khoảng trống chừa giấy cho sinh viên viết bài:
                                  </span>
                                  <div className="grid grid-cols-3 gap-2 text-[11px]">
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Số dòng chấm (0–500):</span>
                                      <input
                                        data-testid={`qbank-preview-edit-lines-count-${q.id}-input`}
                                        type="number"
                                        min={0}
                                        max={500}
                                        value={editAnswerLines}
                                        onChange={(e) => setEditAnswerLines(Math.max(0, Math.min(500, Number(e.target.value) || 0)))}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      />
                                    </label>
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Giãn dòng:</span>
                                      <select
                                        data-testid={`qbank-preview-edit-lines-spacing-${q.id}-select`}
                                        value={editAnswerLineSpacing}
                                        onChange={(e) => setEditAnswerLineSpacing(e.target.value as any)}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      >
                                        <option value="compact">Khít (ngắn)</option>
                                        <option value="normal">Tiêu chuẩn</option>
                                        <option value="wide">Rộng (thưa)</option>
                                      </select>
                                    </label>
                                    <label className="space-y-0.5">
                                      <span className="font-semibold text-slate-600 block">Độ dài dòng:</span>
                                      <select
                                        data-testid={`qbank-preview-edit-lines-width-${q.id}-select`}
                                        value={editAnswerLineWidthPct}
                                        onChange={(e) => setEditAnswerLineWidthPct(Number(e.target.value) || 100)}
                                        className="w-full px-2 py-1 rounded border border-slate-300 bg-white font-semibold"
                                      >
                                        <option value={50}>Ngắn (50%)</option>
                                        <option value={75}>Vừa (75%)</option>
                                        <option value={100}>Đủ dòng (100%)</option>
                                      </select>
                                    </label>
                                  </div>
                                </div>
                              </div>
                            ) : (
                              /* Options Editor for SINGLE_CHOICE / MULTIPLE_RESPONSE / MCQ_OMR */
                              (() => {
                                const isMultiple = editQuestionType === 'MULTIPLE_RESPONSE' || editCorrectIds.length > 1;
                                return (
                                  <div className="space-y-2 pt-1">
                                    <div className="flex items-center justify-between">
                                      <label className="text-[11px] font-bold text-slate-700">
                                        {isMultiple
                                          ? 'Các phương án trả lời (chọn ô vuông để đánh dấu các đáp án đúng):'
                                          : 'Các phương án trả lời (chọn nút tròn để đánh dấu đáp án đúng):'}
                                      </label>
                                      {editOptions.length < 6 && (
                                        <button
                                          data-testid={`qbank-preview-edit-add-opt-${q.id}-btn`}
                                          type="button"
                                          onClick={() => {
                                            const nextIdx = editOptions.length;
                                            const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
                                            setEditOptions([
                                              ...editOptions,
                                              {
                                                id: `opt-${String.fromCharCode(97 + nextIdx)}`,
                                                label: labels[nextIdx] || String(nextIdx + 1),
                                                text: `Phương án ${labels[nextIdx] || nextIdx + 1}`,
                                                isCorrect: false,
                                              },
                                            ]);
                                          }}
                                          className="text-[11px] font-semibold text-teal-600 hover:underline flex items-center gap-1 cursor-pointer"
                                        >
                                          <Plus className="w-3 h-3" /> Thêm lựa chọn
                                        </button>
                                      )}
                                    </div>
                                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                      {editOptions.map((opt, oIdx) => {
                                        const isCorr = isMultiple
                                          ? editCorrectIds.includes(opt.id)
                                          : opt.id === editCorrectId;
                                        return (
                                          <div
                                            key={opt.id || oIdx}
                                            className={`p-2 rounded-lg border text-xs space-y-1 transition-all ${
                                              isCorr
                                                ? 'bg-emerald-50/70 border-emerald-400 ring-1 ring-emerald-300'
                                                : 'bg-white border-slate-200'
                                            }`}
                                          >
                                            <div className="flex items-center gap-2">
                                              <input
                                                data-testid={`qbank-preview-edit-opt-correct-${q.id}-${oIdx}-input`}
                                                type={isMultiple ? 'checkbox' : 'radio'}
                                                name={isMultiple ? undefined : `correct-choice-${q.id}`}
                                                checked={isCorr}
                                                onChange={() => {
                                                  if (isMultiple) {
                                                    setEditCorrectIds((prev) =>
                                                      prev.includes(opt.id)
                                                        ? prev.filter((id) => id !== opt.id)
                                                        : [...prev, opt.id]
                                                    );
                                                  } else {
                                                    setEditCorrectId(opt.id);
                                                    setEditCorrectIds([opt.id]);
                                                  }
                                                }}
                                                className={`cursor-pointer ${isMultiple ? 'rounded' : ''} text-emerald-600 focus:ring-emerald-500`}
                                                title={isMultiple ? 'Đánh dấu đáp án đúng' : 'Chọn làm đáp án đúng'}
                                              />
                                              <span
                                                className={`w-5 h-5 rounded-full font-bold text-[11px] flex items-center justify-center shrink-0 ${
                                                  isCorr
                                                    ? 'bg-emerald-600 text-white'
                                                    : 'bg-slate-100 text-slate-600 border border-slate-200'
                                                }`}
                                              >
                                                {['A', 'B', 'C', 'D', 'E', 'F'][oIdx] || opt.label}
                                              </span>
                                              <input
                                                data-testid={`qbank-preview-edit-opt-text-${q.id}-${oIdx}-input`}
                                                type="text"
                                                value={opt.text}
                                                onFocus={() => setActiveFocusField(`opt:${oIdx}`)}
                                                onChange={(e) => {
                                                  const next = [...editOptions];
                                                  next[oIdx] = { ...next[oIdx], text: e.target.value };
                                                  setEditOptions(next);
                                                }}
                                                className="flex-1 p-1 text-xs border border-slate-200 rounded bg-white focus:outline-none focus:border-teal-500"
                                              />
                                              {editOptions.length > 2 && (
                                                <button
                                                  data-testid={`qbank-preview-edit-opt-remove-${q.id}-${oIdx}-btn`}
                                                  type="button"
                                                  onClick={() => {
                                                    const next = editOptions.filter((_, idx) => idx !== oIdx);
                                                    setEditOptions(next);
                                                    if (opt.id === editCorrectId && next.length > 0) {
                                                      setEditCorrectId(next[0].id);
                                                    }
                                                    setEditCorrectIds((prev) => prev.filter((id) => id !== opt.id));
                                                  }}
                                                  className="p-1 text-slate-400 hover:text-rose-600 rounded cursor-pointer"
                                                  title="Xóa lựa chọn này"
                                                >
                                                  <Trash2 className="w-3.5 h-3.5" />
                                                </button>
                                              )}
                                            </div>
                                            {(opt.text.includes('$') || opt.text.includes('\\')) && (
                                              <div className="pl-7 text-[11px] text-slate-700 overflow-x-auto">
                                                <MathRenderer content={opt.text} inline />
                                              </div>
                                            )}
                                          </div>
                                        );
                                      })}
                                    </div>
                                  </div>
                                );
                              })()
                            )}

                            {/* Explanation */}
                            <div className="space-y-1 pt-1">
                              <label className="text-[11px] font-bold text-slate-700">Lời giải thích chi tiết:</label>
                              <textarea
                                data-testid={`qbank-preview-edit-explanation-${q.id}-textarea`}
                                value={editExplanation}
                                onFocus={() => setActiveFocusField('explanation')}
                                onChange={(e) => setEditExplanation(e.target.value)}
                                rows={2}
                                className="w-full p-2 text-xs border border-slate-300 rounded bg-white text-slate-800 focus:outline-none focus:border-teal-500"
                                placeholder="Giải thích phương án đúng..."
                              />
                              {(editExplanation.includes('$') || editExplanation.includes('\\')) && (
                                <div className="px-2 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-700 flex items-center gap-1.5">
                                  <span className="text-[10px] font-mono uppercase text-slate-400 font-bold shrink-0">KaTeX:</span>
                                  <div className="overflow-x-auto">
                                    <MathRenderer content={editExplanation} inline />
                                  </div>
                                </div>
                              )}
                            </div>

                            {/* Actions */}
                            <div className="flex items-center justify-end gap-2 pt-2 border-t border-teal-200">
                              <button
                                data-testid={`qbank-preview-edit-cancel-${q.id}-btn`}
                                type="button"
                                onClick={() => setEditingQId(null)}
                                className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
                              >
                                <X className="w-3.5 h-3.5 inline mr-1" /> Hủy
                              </button>
                              <button
                                data-testid={`qbank-preview-edit-save-${q.id}-btn`}
                                type="button"
                                onClick={() => handleSaveEdit(q)}
                                className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer shadow-xs"
                              >
                                <Check className="w-4 h-4" /> Lưu thay đổi
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="font-semibold leading-relaxed flex items-start justify-between gap-2 exam-q-stem">
                            <div className="flex-1">
                              <span className="font-extrabold mr-1">{isEn ? `Question ${displayNum}:` : `Câu ${displayNum}:`}</span>
                              {customPaperConfig?.showPoints && q.points !== undefined && Number(q.points) > 0 && (
                                <span className="mr-1.5 text-xs font-bold text-teal-700">
                                  ({q.points} {isEn ? 'pts' : 'điểm'})
                                </span>
                              )}
                              <MathRenderer content={q.question} inline />
                            </div>
                            <div className="flex items-center gap-1 no-print shrink-0">
                              {onQuickEditQuestion && (
                                <button
                                  data-testid={`qbank-preview-edit-start-${q.id}-btn`}
                                  type="button"
                                  onClick={() => handleStartEdit(q)}
                                  className="opacity-65 group-hover:opacity-100 inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-teal-50 text-slate-500 hover:text-teal-700 text-[11px] font-medium transition-all cursor-pointer"
                                  title="Sửa toàn diện câu này (câu hỏi, phương án, giải thích)"
                                >
                                  <Edit3 className="w-3.5 h-3.5" />
                                  <span className="hidden sm:inline">Sửa</span>
                                </button>
                              )}
                              {onDeleteQuestion && (
                                pendingDeleteQId === q.id ? (
                                  <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-1.5 py-0.5 text-[10px]">
                                    <button
                                      data-testid={`qbank-preview-delete-confirm-${q.id}-btn`}
                                      type="button"
                                      onClick={() => {
                                        setPendingDeleteQId(null);
                                        onDeleteQuestion(q.id);
                                      }}
                                      className="px-1.5 py-0.5 rounded bg-rose-600 text-white font-bold cursor-pointer"
                                    >
                                      Xóa
                                    </button>
                                    <button
                                      data-testid={`qbank-preview-delete-cancel-${q.id}-btn`}
                                      type="button"
                                      onClick={() => setPendingDeleteQId(null)}
                                      className="px-1 py-0.5 text-slate-600 font-semibold cursor-pointer"
                                    >
                                      Hủy
                                    </button>
                                  </div>
                                ) : (
                                  <button
                                    data-testid={`qbank-preview-delete-${q.id}-btn`}
                                    type="button"
                                    onClick={() => setPendingDeleteQId(q.id)}
                                    className="opacity-45 group-hover:opacity-100 inline-flex items-center gap-1 p-1 rounded hover:bg-rose-50 text-slate-400 hover:text-rose-600 transition-all cursor-pointer"
                                    title="Xóa câu hỏi này khỏi đề thi"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                )
                              )}
                            </div>
                          </div>
                        )}

                        {/* Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi (chỉ render khi không sửa) */}
                        {!isInlineEditing && (() => {
                          const rawImg = q.imageUrl || (q as any).image_url;
                          if (!rawImg) return null;
                          const normalizedSrc = resolveImageUrl(rawImg) || rawImg;
                          const isBroken = brokenImageIds[q.id];
                          const imgAlign = q.imageAlign || 'center';
                          const imgWidthPct = q.imageWidthPct || 60;
                          const caption = q.imageCaption || (q as any).image_caption;

                          return (
                            <div className="my-2.5 print:break-inside-avoid print:my-2">
                              {!isBroken ? (
                                <InteractiveExamImage
                                  src={normalizedSrc}
                                  fallbackSrc={rawImg}
                                  alt={caption || `Sơ đồ câu ${index + 1}`}
                                  caption={caption}
                                  widthPct={imgWidthPct}
                                  align={imgAlign}
                                  offsetPct={q.imageOffsetPct}
                                  editable={Boolean(onQuickEditQuestion)}
                                  testIdPrefix={`qbank-preview-img-${q.id}`}
                                  imgTestId={`qbank-preview-image-zoom-${q.id}-img`}
                                  onChangeLayout={
                                    onQuickEditQuestion
                                      ? (layout) => onQuickEditQuestion(q.id, layout)
                                      : undefined
                                  }
                                  onZoom={() => onImageClick(normalizedSrc, caption)}
                                  onImageError={() =>
                                    setBrokenImageIds((prev) => ({ ...prev, [q.id]: true }))
                                  }
                                />
                              ) : (
                                <div className="flex flex-col items-center">
                                  <div
                                    data-testid={`qbank-preview-image-fallback-zoom-${q.id}-btn`}
                                    className="w-full max-w-md p-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 flex flex-col items-center justify-center text-center space-y-1 cursor-pointer hover:bg-slate-100 transition-colors print:bg-white print:border-slate-300"
                                    onClick={() => onImageClick(normalizedSrc, caption)}
                                  >
                                    <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                                      <ImageIcon className="w-4 h-4 text-slate-500" />
                                      <span>{caption || `Sơ đồ câu ${index + 1}`}</span>
                                    </div>
                                    <span className="text-[10px] text-slate-400 italic">
                                      (Hình vẽ sơ đồ học thuật đính kèm theo đề thi)
                                    </span>
                                  </div>
                                </div>
                              )}
                            </div>
                          );
                        })()}

                        {/* Render options / statements / shortAnswer (chỉ khi không sửa inline) */}
                        {!isInlineEditing && (
                          <>
                            {(!q.questionType || q.questionType === 'TRUE_FALSE_GROUP') && q.statements && q.statements.length > 0 && (
                              <div className="space-y-1.5 pl-2 pt-1">
                                {q.statements.map((stmt, sIdx) => (
                                  <div
                                    key={stmt.id || sIdx}
                                    className="text-xs sm:text-sm text-slate-800 flex items-start justify-between gap-2 border-b border-slate-100 pb-1"
                                  >
                                    <div className="flex items-start gap-1 flex-1">
                                      <span className="font-bold shrink-0">{stmt.label || String.fromCharCode(97 + sIdx)})</span>
                                      <span>
                                        <MathRenderer content={stmt.text} inline />
                                      </span>
                                    </div>
                                    {qMode === 'WRITTEN' ? (
                                      <div className="flex items-center gap-2 shrink-0 text-[11px] font-semibold text-slate-700">
                                        <span>{isEn ? '[ ] True' : '[ ] Đúng'}</span>
                                        <span>{isEn ? '[ ] False' : '[ ] Sai'}</span>
                                        <span className="text-[10px] font-bold px-1 py-0.2 rounded bg-emerald-50 text-emerald-700 no-print">
                                          ({stmt.isCorrect ? (isEn ? 'T' : 'Đ') : (isEn ? 'F' : 'S')})
                                        </span>
                                      </div>
                                    ) : (
                                      <span className="text-[11px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 shrink-0 no-print">
                                        [ {stmt.isCorrect ? (isEn ? 'T' : 'Đ') : (isEn ? 'F' : 'S')} ]
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}

                            {q.questionType === 'MATCHING' && q.matchingPairs && q.matchingPairs.length > 0 && (
                              <div className="pl-2 pt-2 space-y-2">
                                <div className="grid grid-cols-1 md:grid-cols-12 print:grid-cols-12 gap-4 md:gap-2 print:gap-2 items-stretch text-xs">
                                  <div className="md:col-span-5 print:col-span-5 space-y-2">
                                    <div className="font-bold text-slate-700 uppercase text-[10px] tracking-wide">
                                      {isEn ? 'Column A' : 'Cột A'}
                                    </div>
                                    {q.matchingPairs.map((pair, pIdx) => (
                                      <div key={pair.id || pIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200 min-h-[40px] flex items-center">
                                        <span className="font-bold mr-1.5 shrink-0">{pIdx + 1}.</span>
                                        <MathRenderer content={pair.leftText} inline />
                                      </div>
                                    ))}
                                  </div>
                                  <div className="hidden md:flex print:flex md:col-span-2 print:col-span-2 flex-col justify-end pb-1">
                                    <div className="h-full border-x border-dashed border-slate-200/70 print:border-slate-300/60" aria-hidden="true" />
                                  </div>
                                  <div className="md:col-span-5 print:col-span-5 space-y-2">
                                    <div className="font-bold text-slate-700 uppercase text-[10px] tracking-wide">
                                      {isEn ? 'Column B' : 'Cột B'}
                                    </div>
                                    {(q.shuffledMatchingRight || q.matchingPairs.map((p, i) => ({ label: String.fromCharCode(65 + i), text: p.rightText }))).map((item, rIdx) => (
                                      <div key={rIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200 min-h-[40px] flex items-center">
                                        <span className="font-bold mr-1.5 shrink-0">{item.label}.</span>
                                        <MathRenderer content={item.text} inline />
                                      </div>
                                    ))}
                                  </div>
                                </div>
                                {qMode === 'WRITTEN' && (
                                  <div className="text-xs text-slate-600 pt-1">
                                    {isEn ? 'Pairs:' : 'Ghi cặp ghép:'} {q.matchingPairs.map((_, pIdx) => `${pIdx + 1} - ____`).join('  ;  ')}
                                  </div>
                                )}
                              </div>
                            )}

                            {(q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) ? (() => {
                              const { lines, spacing, widthPct } = resolveEssayLineConfig(q);
                              return (
                                <div className="pl-2 pt-1.5 space-y-2">
                                  {onQuickEditQuestion && (
                                    <div className="no-print md:opacity-0 md:max-h-0 md:overflow-hidden md:group-hover:opacity-100 md:group-hover:max-h-20 md:group-focus-within:opacity-100 md:group-focus-within:max-h-20 transition-all duration-150">
                                      <EssayLinesControl
                                        questionId={q.id}
                                        label="Khoảng trống trả lời"
                                        minLines={0}
                                        lines={lines}
                                        widthPct={widthPct}
                                        spacing={spacing}
                                        showSpacing={true}
                                        onChange={(patch) => onQuickEditQuestion(q.id, patch)}
                                      />
                                    </div>
                                  )}
                                  {renderSmartEssayLines(lines, spacing, widthPct, false)}
                                  {(q.sampleAnswer || (q.essayRubric && q.essayRubric.length > 0)) && (
                                    <div className="text-[11px] bg-rose-50/60 border border-rose-200 rounded-lg p-2.5 space-y-1 no-print">
                                      <div className="font-bold text-rose-800">Hướng dẫn chấm Tự luận (Chỉ hiển thị cho Giảng viên):</div>
                                      {q.sampleAnswer && (
                                        <div className="text-slate-700 whitespace-pre-wrap">
                                          <MathRenderer content={q.sampleAnswer} />
                                        </div>
                                      )}
                                      {q.essayRubric && q.essayRubric.length > 0 && (
                                        <div className="pt-1 flex flex-wrap gap-1.5">
                                          {q.essayRubric.map((rb, rIdx) => (
                                            <span key={rIdx} className="px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-800 font-semibold">
                                              <MathRenderer content={rb.step} inline /> ({rb.score}đ)
                                            </span>
                                          ))}
                                        </div>
                                      )}
                                    </div>
                                  )}
                                </div>
                              );
                            })() : ((q.questionType === 'SHORT_ANSWER' || q.questionType === 'GROUP_PASSAGE') && qMode !== 'MCQ_OMR') ? (() => {
                              const { lines, spacing, widthPct } = resolveEssayLineConfig({
                                ...q,
                                answerLines: q.answerLines !== undefined ? q.answerLines : 1,
                              });
                              const shortRaw = q.shortAnswer ?? q.sampleAnswer;
                              const isNumeric2025 = isValidOmr2025NumericAnswer(shortRaw);
                              return (
                                <div className="pl-2 pt-1 space-y-1.5">
                                  {qMode === 'OMR_2025' ? (
                                    <div className="space-y-1.5 pt-1">
                                      <div className="text-xs text-slate-700">
                                        {isEn ? 'Numeric answer (max 4 chars): [___][___][___][___]' : 'Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]'}
                                      </div>
                                      {!isNumeric2025 && (
                                        <div className="no-print flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-amber-50 border border-amber-300 text-[11px] text-amber-900">
                                          <span>
                                            Đáp án hiện là chữ (&gt;4 ký tự) nên không tô được lên ô số Bộ GD 2025.
                                          </span>
                                          {onQuickEditQuestion && (
                                            <button
                                              data-testid={`qbank-preview-fix-short-written-${q.id}-btn`}
                                              type="button"
                                              onClick={() =>
                                                onQuickEditQuestion(q.id, {
                                                  answerMode: 'WRITTEN',
                                                  answerLines: q.answerLines && q.answerLines > 0 ? q.answerLines : 2,
                                                })
                                              }
                                              className="px-2 py-0.5 rounded bg-amber-600 hover:bg-amber-700 text-white font-bold cursor-pointer shrink-0"
                                            >
                                              Chuyển sang Kẻ dòng giấy
                                            </button>
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  ) : (
                                    <div className="space-y-1.5 pt-1">
                                      {onQuickEditQuestion && (
                                        <div className="no-print md:opacity-0 md:max-h-0 md:overflow-hidden md:group-hover:opacity-100 md:group-hover:max-h-20 md:group-focus-within:opacity-100 md:group-focus-within:max-h-20 transition-all duration-150">
                                          <EssayLinesControl
                                            questionId={q.id}
                                            label="Chỗ điền"
                                            minLines={1}
                                            lines={lines}
                                            widthPct={widthPct}
                                            spacing={spacing}
                                            showSpacing={false}
                                            onChange={(patch) => onQuickEditQuestion(q.id, patch)}
                                          />
                                        </div>
                                      )}
                                      {renderSmartEssayLines(lines, spacing, widthPct, true)}
                                    </div>
                                  )}
                                  <div className="text-[11px] text-slate-700 bg-amber-50/70 border border-amber-200 rounded-lg px-2.5 py-1.5 flex items-center gap-2 no-print">
                                    <span className="font-bold text-amber-800">{isEn ? 'Answer key (Lecturer):' : 'Đáp án chuẩn (GV):'}</span>
                                    <span className="font-mono bg-white px-2 py-0.5 rounded border border-amber-300 font-bold text-slate-900">
                                      {q.shortAnswer !== null && q.shortAnswer !== undefined && String(q.shortAnswer).toLowerCase() !== 'null'
                                        ? String(q.shortAnswer)
                                        : q.sampleAnswer || (isEn ? 'See explanation' : 'Xem giải thích')}
                                    </span>
                                  </div>
                                </div>
                              );
                            })() : qMode === 'MCQ_OMR' ? (
                              <div className="grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-2 pl-2 pt-1">
                                {(() => {
                                  const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
                                  let opts = Array.isArray(q.options) && q.options.length > 0
                                    ? q.options.map((opt, oIdx) => ({
                                        id: opt.id || `opt-${oIdx}`,
                                        label: opt.label || labels[oIdx] || String(oIdx + 1),
                                        text: formatTrueFalseOptionForLang(
                                          typeof opt === 'string' ? opt : (opt.text || (opt as any).content || `${isEn ? 'Option' : 'Phương án'} ${labels[oIdx] || oIdx + 1}`),
                                          !isEn
                                        ),
                                      }))
                                    : [
                                        { id: 'opt-a', label: 'A', text: isEn ? 'Option A' : 'Phương án A' },
                                        { id: 'opt-b', label: 'B', text: isEn ? 'Option B' : 'Phương án B' },
                                        { id: 'opt-c', label: 'C', text: isEn ? 'Option C' : 'Phương án C' },
                                        { id: 'opt-d', label: 'D', text: isEn ? 'Option D' : 'Phương án D' },
                                      ];

                                  if (opts.length < 4) {
                                    while (opts.length < 4) {
                                      const idx = opts.length;
                                      opts.push({
                                        id: `opt-${String.fromCharCode(97 + idx)}`,
                                        label: labels[idx],
                                        text: `${isEn ? 'Option' : 'Phương án'} ${labels[idx]}`,
                                      });
                                    }
                                  }

                                  return opts.map((opt, oIdx) => (
                                    <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1">
                                      <span className="font-bold shrink-0">{opt.label}.</span>
                                      <span className="flex-1">
                                        <MathRenderer content={opt.text} inline />
                                      </span>
                                    </div>
                                  ));
                                })()}
                              </div>
                            ) : null}
                          </>
                        )}
                      </div>
                    </React.Fragment>
                  );
                })}
              </div>

              {(!isPaginatedView || safePaperPage === a4Pages.length) && (
                <div className="pt-4 border-t border-slate-200 text-center text-xs font-bold text-slate-500 uppercase exam-footer-note">
                  {customPaperConfig?.footerNote?.trim() ||
                    (isEn
                      ? '— END OF EXAM (No reference materials permitted) —'
                      : '— HẾT (Sinh viên không được sử dụng tài liệu) —')}
                </div>
              )}

              {isPaginatedView && a4Pages.length > 1 && (
                <div className="no-print flex items-center justify-between gap-2 pt-4 border-t border-slate-200 text-xs">
                  <button
                    data-testid="qbank-preview-page-bottom-prev-btn"
                    type="button"
                    disabled={safePaperPage <= 1}
                    onClick={() => setCurrentPaperPage((p) => Math.max(1, p - 1))}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-bold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Trang trước</span>
                  </button>
                  <span className="font-bold text-slate-600">
                    Trang <strong className="text-[#008689]">{safePaperPage}</strong> / {a4Pages.length}
                  </span>
                  <button
                    data-testid="qbank-preview-page-bottom-next-btn"
                    type="button"
                    disabled={safePaperPage >= a4Pages.length}
                    onClick={() => setCurrentPaperPage((p) => Math.min(a4Pages.length, p + 1))}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-bold text-slate-700 disabled:opacity-40 cursor-pointer inline-flex items-center gap-1"
                  >
                    <span>Trang sau</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Right: OMR Answer Sheet Preview & Quick Answer Key (Không in) */}
      <div className="xl:col-span-4 space-y-4 no-print">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                Phiếu Tô Trắc Nghiệm OMR
              </h3>
              <p className="text-[11px] text-slate-500">
                Đính kèm tự động khi xuất PDF — Mã đề {activeExamCode}
              </p>
            </div>
            <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-[#e6f4f4] text-[#008689]">
              Chuẩn máy chấm
            </span>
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

        {/* Teacher's Live Answer Key for Active Code */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-bold text-slate-800 uppercase">
              Đáp Án Chấm Nhanh — Mã Đề {activeExamCode}
            </h4>
            <button
              data-testid="qbank-preview-view-all-keys-btn"
              onClick={onViewAnswerKey}
              className="text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
            >
              Xem đủ {availableCodes.length} mã đề →
            </button>
          </div>
          {scopedVariantQuestions.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-400">
              Chưa có đáp án chấm
            </div>
          ) : (
            <div className="grid grid-cols-4 gap-2">
              {scopedVariantQuestions.map((q, idx) => {
                const isW = resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN';
                const num =
                  exportPartScope === 'written' || partNumberingMode === 'continuous'
                    ? idx + 1
                    : scopedVariantNumbers[idx] ?? idx + 1;
                return (
                  <div
                    key={idx}
                    className={`p-2 rounded-lg border text-center text-xs ${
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

      {/* Offscreen Multi-Code & Optional Answer Key Print Source (renders KaTeX for selected print codes) */}
      {printConfig && printConfig.codes.length > 0 && (
        <div id="quizgen-multi-print-source" className="hidden" aria-hidden="true">
          {printConfig.codes.map((pCode, cIdx) => {
            const rawList = printConfig.variants[pCode] || activeVariantQuestions;
            const part = partitionExamQuestions(rawList, examStandard, preserveOrder);
            const scopedQs =
              exportPartScope === 'omr'
                ? part.omrQuestions
                : exportPartScope === 'written'
                ? part.writtenQuestions
                : part.orderedQuestions;
            const pOmrCnt = part.omrQuestions.length;
            const showMixed =
              part.hasMixedParts && (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && !preserveOrder;
            const pSectionNums = computeSectionAwareNumbers(scopedQs, {
              examStandard,
              hasMixedParts: showMixed,
              examLanguage: effectiveLang,
              partNumberingMode,
            });
            return (
              <div key={pCode} className={cIdx > 0 ? 'page-break-always space-y-6' : 'space-y-6'}>
                <div className="border-2 border-slate-800 p-4 rounded-lg exam-header-box">
                  <div className="grid grid-cols-2 gap-4 text-center border-b border-slate-300 pb-3">
                    <div className="space-y-0.5">
                      <p className="text-[11px] font-bold uppercase text-slate-700">
                        {universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM'}
                      </p>
                      <p className="text-xs font-extrabold uppercase text-slate-900">
                        {facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}
                      </p>
                    </div>
                    <div className="space-y-0.5">
                      <p className="text-xs font-extrabold uppercase text-slate-900">{displayPaperTitle}</p>
                      <p className="text-[11px] font-semibold text-slate-700">
                        {isEn ? 'Subject:' : 'Học phần:'} <span className="font-bold text-slate-900">{subjectName}</span>
                      </p>
                      <p className="text-[11px] text-slate-600">
                        {isEn ? `Time allowed: ${examDuration} minutes` : `Thời gian làm bài: ${examDuration} phút`}
                      </p>
                    </div>
                  </div>
                  <div className="pt-3 flex items-center justify-between gap-2 text-xs text-slate-700">
                    <div>
                      {customPaperConfig?.studentNameLabel?.trim() ||
                        (isEn ? 'Student Name:' : 'Họ và tên sinh viên:')}{' '}
                      ..........................................................{' '}
                      {customPaperConfig?.studentIdLabel?.trim() || (isEn ? 'Student ID:' : 'MSSV:')}{' '}
                      ..........................
                    </div>
                    <div className="px-3 py-1 border-2 border-slate-900 font-extrabold text-slate-900 uppercase">
                      {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {pCode}
                    </div>
                  </div>
                </div>

                <div className="space-y-5 pt-2">
                  {scopedQs.map((q, qIdx) => {
                    const qMode = resolveQuestionAnswerMode(q, examStandard);
                    const isW = qMode === 'WRITTEN';
                    const prevQ = qIdx > 0 ? scopedQs[qIdx - 1] : null;
                    const prevMode = prevQ ? resolveQuestionAnswerMode(prevQ, examStandard) : null;
                    const isP1 = qIdx === 0 && !isW && showMixed;
                    const isP2 = isW && (qIdx === 0 || prevMode !== 'WRITTEN') && showMixed;
                    const num =
                      exportPartScope === 'written' || partNumberingMode === 'continuous'
                        ? qIdx + 1
                        : pSectionNums[qIdx] ?? qIdx + 1;
                    const secNorm = normalizeSectionHeaderForExam(q.sectionTitle, showMixed, effectiveLang);
                    const showSec =
                      Boolean(secNorm) &&
                      (!prevQ ||
                        normalizeSectionHeaderForExam(prevQ.sectionTitle, showMixed, effectiveLang) !== secNorm ||
                        isP1 ||
                        isP2);
                    const showPas = q.passageData && (!prevQ || prevQ.passageData?.id !== q.passageData.id);
                    const essayCfg = resolveEssayLineConfig(q);
                    const saCfg = resolveEssayLineConfig({ ...q, answerLines: q.answerLines !== undefined ? q.answerLines : 1 });
                    const rowH = (sp: string) => (sp === 'compact' ? 'h-3.5' : sp === 'wide' ? 'h-7' : 'h-5');
                    return (
                      <React.Fragment key={`${pCode}-${q.id}`}>
                        {isP1 && (
                          <div className="px-3.5 py-2 rounded-lg bg-blue-50/80 border-2 border-blue-800 text-blue-950 font-extrabold text-xs sm:text-sm uppercase">
                            {customPaperConfig?.part1Title?.trim() ||
                              (isEn
                                ? `PART I: OBJECTIVE MULTIPLE CHOICE (${part.hasOmr2025 ? '2025 STANDARD' : 'OMR SHEET A–B–C–D'})`
                                : `PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (${part.hasOmr2025 ? 'CHUẨN BỘ GD&ĐT 2025' : 'TÔ PHIẾU OMR A–B–C–D'})`)}
                          </div>
                        )}
                        {isP2 && (
                          <>
                            {exportPartScope === 'separate_sheets' && qIdx > 0 && (
                              <div className="space-y-4">
                                <div className="text-center text-[11px] font-bold uppercase text-slate-600 border-t border-slate-300 pt-2">
                                  {isEn
                                    ? '— END OF PART I (OBJECTIVE MULTIPLE CHOICE SHEET) —'
                                    : '— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —'}
                                </div>
                                <div className="page-break-always pt-1" />
                                <div className="border-2 border-slate-800 p-4 rounded-lg exam-header-box">
                                  <div className="grid grid-cols-2 gap-4 text-center border-b border-slate-300 pb-3">
                                    <div className="space-y-0.5">
                                      <p className="text-[11px] font-bold uppercase text-slate-700">
                                        {universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM'}
                                      </p>
                                      <p className="text-xs font-extrabold uppercase text-slate-900">
                                        {facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}
                                      </p>
                                    </div>
                                    <div className="space-y-0.5">
                                      <p className="text-xs font-extrabold uppercase text-slate-900">{displayPaperTitle}</p>
                                      <p className="text-[11px] font-semibold text-slate-700">
                                        {isEn ? 'Subject:' : 'Học phần:'} <span className="font-bold text-slate-900">{subjectName}</span>
                                      </p>
                                      <p className="text-[11px] text-slate-600">
                                        {isEn ? `Time allowed: ${examDuration} minutes` : `Thời gian làm bài: ${examDuration} phút`}
                                      </p>
                                    </div>
                                  </div>
                                  <div className="pt-3 flex items-center justify-between gap-2 text-xs text-slate-700">
                                    <div>
                                      {customPaperConfig?.studentNameLabel?.trim() ||
                                        (isEn ? 'Student Name:' : 'Họ và tên sinh viên:')}{' '}
                                      ..........................................................{' '}
                                      {customPaperConfig?.studentIdLabel?.trim() || (isEn ? 'Student ID:' : 'MSSV:')}{' '}
                                      ..........................
                                    </div>
                                    <div className="px-3 py-1 border-2 border-slate-900 font-extrabold text-slate-900 uppercase">
                                      {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {pCode}
                                    </div>
                                  </div>
                                </div>
                              </div>
                            )}
                            <div className="mt-4 px-3.5 py-2 rounded-lg bg-amber-50/90 border-2 border-amber-800 text-amber-950 font-extrabold text-xs sm:text-sm uppercase">
                              {customPaperConfig?.part2Title?.trim() ||
                                (isEn ? 'PART II: WRITTEN & CONSTRUCTED RESPONSE' : 'PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY')}
                            </div>
                          </>
                        )}
                        {showSec && secNorm && (
                          <div className="pt-3 pb-1.5 border-b-2 border-slate-800">
                            <h4 className="text-xs sm:text-sm font-extrabold text-slate-900 uppercase">{secNorm}</h4>
                          </div>
                        )}
                        {showPas && q.passageData && (
                          <div className="my-3 p-3.5 rounded-xl border border-slate-300 bg-white text-xs text-slate-800 space-y-2">
                            <div className="font-bold text-purple-900 uppercase">
                              {q.passageData.title || (isEn ? 'Shared Reading Passage / Context' : 'Bài đọc / Tình huống dùng chung')}
                            </div>
                            <div className="leading-relaxed whitespace-pre-wrap"><MathRenderer content={q.passageData.content} /></div>
                            {q.passageData.imageUrl && (
                              <div className="text-center pt-1">
                                <img src={resolveImageUrl(q.passageData.imageUrl)} alt="diagram" className="max-h-48 mx-auto rounded border border-slate-200" />
                              </div>
                            )}
                          </div>
                        )}
                        <div
                          className={`space-y-2 text-sm text-slate-900 exam-question-item ${
                            isW && essayCfg.lines > 4 ? 'exam-question-flow' : ''
                          }`}
                        >
                          <div className="font-semibold leading-relaxed exam-q-stem">
                            <span className="font-extrabold mr-1">{isEn ? `Question ${num}:` : `Câu ${num}:`}</span>
                            {customPaperConfig?.showPoints && q.points !== undefined && Number(q.points) > 0 && (
                              <span className="mr-1.5 text-xs font-bold text-teal-700">
                                ({q.points} {isEn ? 'pts' : 'điểm'})
                              </span>
                            )}
                            <MathRenderer content={q.question} inline />
                          </div>
                          {q.imageUrl && (
                            <div className="text-center my-1.5">
                              <img src={resolveImageUrl(q.imageUrl)} alt={q.imageCaption || 'figure'} className="max-h-56 mx-auto rounded border border-slate-200" />
                            </div>
                          )}
                          {(!q.questionType || q.questionType === 'TRUE_FALSE_GROUP') && q.statements && q.statements.length > 0 && (
                            <div className="space-y-1.5 pl-2 pt-1">
                              {q.statements.map((st, sIdx) => (
                                <div key={st.id || sIdx} className="text-xs sm:text-sm text-slate-800 flex items-start justify-between gap-2 border-b border-slate-100 pb-1">
                                  <div><span className="font-bold">{st.label || String.fromCharCode(97 + sIdx)})</span> <MathRenderer content={st.text} inline /></div>
                                  {qMode === 'WRITTEN' && <span className="text-[11px] font-semibold shrink-0">{isEn ? '[ ] True  [ ] False' : '[ ] Đúng  [ ] Sai'}</span>}
                                </div>
                              ))}
                            </div>
                          )}
                          {(q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) ? (
                            <div className="pl-2 pt-1 space-y-1.5">
                              {Array.from({ length: essayCfg.lines }).map((_, lIdx) => (
                                <div key={lIdx} style={{ width: `${essayCfg.widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH(essayCfg.spacing)}`} />
                              ))}
                            </div>
                          ) : (q.questionType === 'SHORT_ANSWER' || q.questionType === 'GROUP_PASSAGE') && qMode !== 'MCQ_OMR' ? (
                            <div className="pl-2 pt-1 space-y-1.5 text-xs text-slate-700">
                              {qMode === 'OMR_2025' ? (
                                <div>{isEn ? 'Numeric answer (max 4 chars): [___][___][___][___]' : 'Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]'}</div>
                              ) : saCfg.lines <= 1 ? (
                                <div className="flex items-end gap-1.5">
                                  <span>{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</span>
                                  <span style={{ width: `${Math.min(saCfg.widthPct, 82)}%` }} className="inline-block border-b border-dotted border-slate-500 h-4" />
                                </div>
                              ) : (
                                Array.from({ length: saCfg.lines }).map((_, lIdx) => (
                                  <div key={lIdx} style={{ width: `${saCfg.widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH(saCfg.spacing)}`} />
                                ))
                              )}
                            </div>
                          ) : qMode === 'MCQ_OMR' && q.options ? (
                            <div className="grid grid-cols-2 gap-2 pl-2 pt-1">
                              {q.options.map((opt, oIdx) => (
                                <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1">
                                  <span className="font-bold shrink-0">{opt.label}.</span>
                                  <span className="flex-1"><MathRenderer content={formatTrueFalseOptionForLang(opt.text, !isEn)} inline /></span>
                                </div>
                              ))}
                            </div>
                          ) : null}
                        </div>
                      </React.Fragment>
                    );
                  })}
                </div>

                <div className="pt-4 border-t border-slate-200 text-center text-xs font-bold text-slate-500 uppercase exam-footer-note">
                  {customPaperConfig?.footerNote?.trim() ||
                    (isEn ? '— END OF EXAM (No reference materials permitted) —' : '— HẾT (Sinh viên không được sử dụng tài liệu) —')}
                </div>

                {printConfig.includeAnswerKey && (
                  <div className="page-break-always space-y-4 pt-2">
                    <h3 className="text-center text-sm font-extrabold uppercase text-slate-900 border-b-2 border-slate-900 pb-2">
                      {isEn ? `ANSWER KEY - TEST CODE ${pCode}` : `BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ ${pCode}`}
                    </h3>
                    <div className="grid grid-cols-4 gap-2 text-xs">
                      {scopedQs.map((q, qIdx) => {
                        const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? qIdx + 1 : pSectionNums[qIdx] ?? qIdx + 1;
                        return (
                          <div key={qIdx} className="p-2 border border-slate-300 rounded text-center">
                            <strong>{isEn ? 'Q' : 'Câu '}{num}:</strong> {q.correctLabel}
                          </div>
                        );
                      })}
                    </div>
                    {printConfig.includeExplanation && (
                      <div className="space-y-2 pt-2 text-xs text-slate-800">
                        <h4 className="font-extrabold uppercase border-b border-slate-300 pb-1">
                          {isEn ? 'DETAILED EXPLANATIONS' : 'HƯỚNG DẪN GIẢI CHI TIẾT'}
                        </h4>
                        {scopedQs.map((q, qIdx) => {
                          if (!q.explanation && !q.sampleAnswer) return null;
                          const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? qIdx + 1 : pSectionNums[qIdx] ?? qIdx + 1;
                          return (
                            <div key={qIdx} className="leading-relaxed">
                              <strong>{isEn ? `Question ${num}` : `Câu ${num}`} ({q.correctLabel}):</strong>{' '}
                              <MathRenderer content={q.sampleAnswer || q.explanation || ''} inline />
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
