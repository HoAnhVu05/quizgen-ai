import { ExamVariantQuestion } from '../components/questionbank/types';
import {
  ExamLanguage,
  normalizeSectionHeaderForExam,
  resolveEssayLineConfig,
  resolveQuestionAnswerMode,
} from './examPartitionUtils';
import { ExamStandardMode } from '../types/examBlueprint';

export interface ExamPaperPageSlice {
  pageNumber: number;
  questions: ExamVariantQuestion[];
  startIndex: number;
  firstSectionLabel: string;
}

/**
 * Ước lượng chiều cao tương đối của một câu hỏi trên khổ giấy A4 (đơn vị: dòng chuẩn).
 * Dùng để phân trang xem trước ở Bước 4 cho các đề thi dài (50–100+ câu hoặc Tự luận nhiều trang).
 */
export function estimateQuestionA4Units(
  q: ExamVariantQuestion,
  examStandard: ExamStandardMode,
  opts?: {
    hasPartBanner?: boolean;
    hasSectionHeader?: boolean;
    hasPassageHeader?: boolean;
  }
): number {
  let units = 1.6 + Math.ceil((q.question?.length || 40) / 92);

  if (opts?.hasPartBanner) units += 2.6;
  if (opts?.hasSectionHeader) units += 2.2;
  if (opts?.hasPassageHeader && q.passageData) {
    units += Math.min(16, 2.2 + Math.ceil((q.passageData.content?.length || 0) / 145) + (q.passageData.imageUrl ? 7 : 0));
  }
  if (q.imageUrl || (q as any).image_url) {
    units += Math.round((((q.imageWidthPct || 60) / 60) * 6.5));
  }

  const qMode = resolveQuestionAnswerMode(q, examStandard);
  if (q.statements && q.statements.length > 0) {
    units += q.statements.length * 1.65;
  } else if (q.questionType === 'MATCHING' && q.matchingPairs) {
    units += q.matchingPairs.length * 2.1 + 1.5;
  } else if (qMode === 'MCQ_OMR' && q.options?.length) {
    const isShortOpts = q.options.every((o) => (o.text || '').length < 48 && !o.text.includes('$$'));
    units += isShortOpts ? Math.ceil(q.options.length / 2) * 1.45 : q.options.length * 1.55;
  } else if (q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) {
    const { lines } = resolveEssayLineConfig(q);
    // Trên màn hình preview câu tự luận > 10 dòng hiển thị tóm tắt gọn (~10 đơn vị) kèm badge số trang thật
    units += lines > 10 ? 11 : Math.max(2, lines * 1.05);
  } else if (qMode === 'WRITTEN') {
    const { lines } = resolveEssayLineConfig({
      ...q,
      answerLines: q.answerLines !== undefined ? q.answerLines : 1,
    });
    units += lines > 10 ? 11 : Math.max(1.8, lines * 1.05);
  }

  return units;
}

/**
 * Chia danh sách câu hỏi thành các trang A4 rời để duyệt nhanh theo từng trang ở Bước 4.
 */
export function paginateExamQuestionsToA4Pages(
  questions: ExamVariantQuestion[],
  opts: {
    examStandard: ExamStandardMode;
    hasMixedParts: boolean;
    exportPartScope: 'all' | 'omr' | 'written';
    preserveOrder: boolean;
    examLang: ExamLanguage;
  }
): ExamPaperPageSlice[] {
  if (!questions || questions.length === 0) return [];

  const PAGE_1_CAPACITY = 30; // Trừ tiêu đề trường/khoa/mã đề
  const PAGE_N_CAPACITY = 38;

  const pages: ExamPaperPageSlice[] = [];
  let currentQs: ExamVariantQuestion[] = [];
  let currentStartIdx = 0;
  let currentUsed = 0;
  let firstSecLabel = '';

  const showMixed = opts.hasMixedParts && opts.exportPartScope === 'all' && !opts.preserveOrder;

  for (let i = 0; i < questions.length; i++) {
    const q = questions[i];
    const prevQ = i > 0 ? questions[i - 1] : null;
    const isW = resolveQuestionAnswerMode(q, opts.examStandard) === 'WRITTEN';
    const prevW = prevQ ? resolveQuestionAnswerMode(prevQ, opts.examStandard) === 'WRITTEN' : false;
    const isP1 = i === 0 && !isW && showMixed;
    const isP2 = isW && (i === 0 || !prevW) && showMixed;
    const secTitle = normalizeSectionHeaderForExam(q.sectionTitle, showMixed, opts.examLang);
    const prevSec = prevQ ? normalizeSectionHeaderForExam(prevQ.sectionTitle, showMixed, opts.examLang) : '';
    const isFirstSec = Boolean(secTitle) && (!prevQ || prevSec !== secTitle || isP1 || isP2);
    const isFirstPas = Boolean(q.passageData && (!prevQ || prevQ.passageData?.id !== q.passageData.id));

    const cost = estimateQuestionA4Units(q, opts.examStandard, {
      hasPartBanner: isP1 || isP2,
      hasSectionHeader: isFirstSec,
      hasPassageHeader: isFirstPas,
    });

    const capacity = pages.length === 0 ? PAGE_1_CAPACITY : PAGE_N_CAPACITY;
    if (currentQs.length > 0 && currentUsed + cost > capacity) {
      pages.push({
        pageNumber: pages.length + 1,
        questions: currentQs,
        startIndex: currentStartIdx,
        firstSectionLabel: firstSecLabel || `Trang ${pages.length + 1}`,
      });
      currentQs = [q];
      currentStartIdx = i;
      currentUsed = cost;
      firstSecLabel = secTitle || (isP2 ? 'Phần II' : isP1 ? 'Phần I' : `Trang ${pages.length + 1}`);
    } else {
      if (currentQs.length === 0) {
        currentStartIdx = i;
        firstSecLabel = secTitle || (isP2 ? 'Phần II' : isP1 ? 'Phần I' : 'Trang 1');
      }
      currentQs.push(q);
      currentUsed += cost;
    }
  }

  if (currentQs.length > 0) {
    pages.push({
      pageNumber: pages.length + 1,
      questions: currentQs,
      startIndex: currentStartIdx,
      firstSectionLabel: firstSecLabel || `Trang ${pages.length + 1}`,
    });
  }

  return pages;
}
