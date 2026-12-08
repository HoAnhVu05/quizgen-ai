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
  let units = 1.3 + Math.ceil((q.question?.length || 40) / 108);

  if (opts?.hasPartBanner) units += 2.2;
  if (opts?.hasSectionHeader) units += 1.6;
  if (opts?.hasPassageHeader && q.passageData) {
    units += Math.min(15, 2.0 + Math.ceil((q.passageData.content?.length || 0) / 150) + (q.passageData.imageUrl ? 6.5 : 0));
  }
  if (q.imageUrl || (q as any).image_url) {
    units += Math.round((((q.imageWidthPct || 60) / 60) * 6.0));
  }

  const qMode = resolveQuestionAnswerMode(q, examStandard);
  if (q.questionType === 'TRUE_FALSE_GROUP' && q.statements && q.statements.length > 0) {
    units += q.statements.length * 1.35;
  } else if (q.questionType === 'MATCHING' && q.matchingPairs) {
    units += q.matchingPairs.length * 1.8 + 1.4;
  } else if (qMode === 'MCQ_OMR' && q.options?.length) {
    // PaperPreviewView dùng grid-cols-2 ở màn hình vừa/rộng: mỗi dòng 1 cột dài ~54 ký tự
    const maxOptLen = Math.max(...q.options.map((o) => (o.text || '').length));
    const canPairTightly = q.options.every((o) => !(o.text || '').includes('\n') && !(o.text || '').includes('$$'));
    if (canPairTightly && maxOptLen < 120) {
      const avgPairRows = Math.max(1, Math.ceil(maxOptLen / 52));
      units += Math.ceil(q.options.length / 2) * (0.95 + (avgPairRows - 1) * 0.8);
    } else {
      units += q.options.length * 1.4;
    }
  } else if (q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) {
    const { lines } = resolveEssayLineConfig(q);
    // Trên màn hình preview câu tự luận > 10 dòng hiển thị tóm tắt gọn (~10 đơn vị) kèm badge số trang thật
    units += lines > 10 ? 11 : Math.max(2, lines * 1.05);
  } else if (qMode === 'WRITTEN') {
    const { lines } = resolveEssayLineConfig({
      ...q,
      answerLines: q.answerLines !== undefined ? q.answerLines : 1,
    });
    units += lines > 10 ? 11 : Math.max(1.6, lines * 1.0);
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
    exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
    preserveOrder: boolean;
    examLang: ExamLanguage;
  }
): ExamPaperPageSlice[] {
  if (!questions || questions.length === 0) return [];

  const PAGE_1_CAPACITY = 46; // Vừa khít Trang 1 A4 (sau khung Tiêu đề trường/khoa/mã đề ~6–9 câu tiêu chuẩn)
  const PAGE_N_CAPACITY = 58;

  const pages: ExamPaperPageSlice[] = [];
  let currentQs: ExamVariantQuestion[] = [];
  let currentStartIdx = 0;
  let currentUsed = 0;
  let firstSecLabel = '';

  const showMixed =
    opts.hasMixedParts && (opts.exportPartScope === 'all' || opts.exportPartScope === 'separate_sheets') && !opts.preserveOrder;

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

    const forceSplitForPartII = opts.exportPartScope === 'separate_sheets' && isP2 && currentQs.length > 0;
    const capacity = pages.length === 0 ? PAGE_1_CAPACITY : PAGE_N_CAPACITY;
    if (forceSplitForPartII || (currentQs.length > 0 && currentUsed + cost > capacity)) {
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
