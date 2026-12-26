import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Sparkles, History } from 'lucide-react';
import { ScreenId, Question, BloomLevel, QuestionOption, UserProfile } from '../types';
import { findKnowledgeForChapter } from '../constants/curriculumData';
import apiClient from '../services/apiClient';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import {
  loadPersistedFocusedBook,
  loadPersistedSelectedBooks,
  persistSelectedBooks,
} from './aigen/selectedBooksStorage';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import { normalizeVietnameseLegacyFont } from '../utils/vietnameseFontUtils';
import { normalizeGeneratedQuestion } from '../utils/questionNormalizer';

function normalizeBlueprintSectionType(
  rawType: unknown
): ExamBlueprint['sections'][number]['questionType'] {
  const key = String(rawType || 'SINGLE_CHOICE').trim().toUpperCase();
  const alias: Record<string, ExamBlueprint['sections'][number]['questionType']> = {
    SINGLE_CHOICE: 'SINGLE_CHOICE',
    MCQ: 'SINGLE_CHOICE',
    MULTIPLE_CHOICE: 'SINGLE_CHOICE',
    SINGLE: 'SINGLE_CHOICE',
    MULTIPLE_RESPONSE: 'MULTIPLE_RESPONSE',
    MULTI_CHOICE: 'MULTIPLE_RESPONSE',
    MULTI_RESPONSE: 'MULTIPLE_RESPONSE',
    TRUE_FALSE_GROUP: 'TRUE_FALSE_GROUP',
    TRUE_FALSE: 'TRUE_FALSE_GROUP',
    TF: 'TRUE_FALSE_GROUP',
    GROUP_PASSAGE: 'GROUP_PASSAGE',
    PASSAGE: 'GROUP_PASSAGE',
    CLOZE: 'GROUP_PASSAGE',
    READING: 'GROUP_PASSAGE',
    SHORT_ANSWER: 'SHORT_ANSWER',
    SHORT: 'SHORT_ANSWER',
    FILL_BLANK: 'SHORT_ANSWER',
    MATCHING: 'MATCHING',
    MATCH: 'MATCHING',
    ESSAY: 'ESSAY',
    WRITTEN: 'ESSAY',
  };
  return alias[key] || 'SINGLE_CHOICE';
}

/** Tạo cấu trúc ExamBlueprint đa phần từ spec (`sections` hoặc `mcqCount`/`essayCount`/...) dùng chung cho Blueprint & Trigger Generate. */
function buildCustomBlueprintFromSpec(
  bp: Record<string, any> | null | undefined,
  baseBlueprint: ExamBlueprint,
  resolvedRatioPct: BloomRatioPct,
  totalCount: number
): ExamBlueprint | undefined {
  if (!bp || typeof bp !== 'object') return undefined;
  const explicitSections = Array.isArray(bp.sections) ? bp.sections : null;
  const essayCnt = Math.max(0, Number(bp.essayCount || 0));
  const tfCnt = Math.max(0, Number(bp.trueFalseCount || 0));
  const shortCnt = Math.max(0, Number(bp.shortAnswerCount || 0));
  const matchCnt = Math.max(0, Number(bp.matchingCount || 0));
  const hasExplicitMcq = bp.mcqCount !== undefined && bp.mcqCount !== null;
  const explicitMcqCnt = Math.max(0, Number(bp.mcqCount || 0));
  const hasMixedCounts = hasExplicitMcq || essayCnt > 0 || tfCnt > 0 || shortCnt > 0 || matchCnt > 0;

  const buildSection = (
    order: number,
    qType: ExamBlueprint['sections'][number]['questionType'],
    qCount: number,
    titleOverride?: string,
    instructionOverride?: string,
    answerModeOverride?: ExamBlueprint['sections'][number]['answerMode'],
    scoreOverride?: number
  ): ExamBlueprint['sections'][number] => {
    const roman = ['I', 'II', 'III', 'IV', 'V', 'VI'][order - 1] || String(order);
    const labelMap: Record<string, { title: string; instruction: string; answerMode: ExamBlueprint['sections'][number]['answerMode'] }> = {
      SINGLE_CHOICE: {
        title: `PHẦN ${roman}: TRẮC NGHIỆM KHÁCH QUAN`,
        instruction: 'Thí sinh chọn một phương án trả lời đúng nhất.',
        answerMode: 'MCQ_OMR',
      },
      TRUE_FALSE_GROUP: {
        title: `PHẦN ${roman}: CÂU HỎI ĐÚNG / SAI`,
        instruction: 'Trong mỗi ý a), b), c), d) thí sinh chọn Đúng hoặc Sai.',
        answerMode: bp.examStandard === 'THPT_2025' ? 'OMR_2025' : 'MCQ_OMR',
      },
      SHORT_ANSWER: {
        title: `PHẦN ${roman}: TRẢ LỜI NGẮN`,
        instruction: 'Thí sinh điền đáp án ngắn gọn vào phiếu trả lời.',
        answerMode: bp.examStandard === 'THPT_2025' ? 'OMR_2025' : 'WRITTEN',
      },
      MATCHING: {
        title: `PHẦN ${roman}: GHÉP ĐÔI NỐI CỘT`,
        instruction: 'Thí sinh nối mỗi mục ở cột A với mục tương ứng ở cột B.',
        answerMode: 'MCQ_OMR',
      },
      MULTIPLE_RESPONSE: {
        title: `PHẦN ${roman}: TRẮC NGHIỆM NHIỀU LỰA CHỌN`,
        instruction: 'Thí sinh chọn tất cả các phương án đúng.',
        answerMode: 'MCQ_OMR',
      },
      ESSAY: {
        title: `PHẦN ${roman}: TỰ LUẬN`,
        instruction: 'Thí sinh trình bày lời giải chi tiết vào giấy làm bài.',
        answerMode: 'WRITTEN',
      },
    };
    const meta = labelMap[qType] || labelMap.SINGLE_CHOICE;
    return {
      id: `sec-${order}`,
      order,
      title: titleOverride || meta.title,
      instruction: instructionOverride || meta.instruction,
      questionType: qType,
      answerMode: answerModeOverride || meta.answerMode,
      scorePerQuestion: scoreOverride || 0.25,
      totalQuestions: qCount,
      questions: [],
    };
  };

  if (explicitSections && explicitSections.length > 0) {
    const mapped: ExamBlueprint['sections'] = explicitSections.map((s: any, idx: number) =>
      buildSection(
        idx + 1,
        normalizeBlueprintSectionType(s?.questionType || s?.question_type),
        Math.max(1, Number(s?.totalQuestions ?? s?.total_questions ?? 1)),
        s?.title ? String(s.title) : undefined,
        s?.instruction ? String(s.instruction) : undefined,
        s?.answerMode || s?.answer_mode,
        typeof (s?.scorePerQuestion ?? s?.score_per_question) === 'number'
          ? (s?.scorePerQuestion ?? s?.score_per_question)
          : undefined
      )
    );
    const totalSecQ = mapped.reduce((acc: number, s) => acc + s.totalQuestions, 0) || totalCount || 1;
    mapped.forEach((s) => {
      if (!explicitSections[s.order - 1]?.scorePerQuestion) {
        s.scorePerQuestion = Number((10 / totalSecQ).toFixed(2));
      }
    });
    return {
      ...baseBlueprint,
      id: `bp-quanta-${Date.now()}`,
      isCustom: true,
      examStandard: bp.examStandard || baseBlueprint.examStandard || 'UNIVERSITY_ABCD',
      defaultBloomRatio: resolvedRatioPct,
      sections: mapped,
    };
  }

  if (hasMixedCounts) {
    const otherTyped = essayCnt + tfCnt + shortCnt + matchCnt;
    const resolvedMcq = hasExplicitMcq ? explicitMcqCnt : Math.max(0, totalCount - otherTyped);
    const rawSpecs: Array<{ type: ExamBlueprint['sections'][number]['questionType']; count: number }> = [
      ...(resolvedMcq > 0 ? [{ type: 'SINGLE_CHOICE' as const, count: resolvedMcq }] : []),
      ...(tfCnt > 0 ? [{ type: 'TRUE_FALSE_GROUP' as const, count: tfCnt }] : []),
      ...(shortCnt > 0 ? [{ type: 'SHORT_ANSWER' as const, count: shortCnt }] : []),
      ...(matchCnt > 0 ? [{ type: 'MATCHING' as const, count: matchCnt }] : []),
      ...(essayCnt > 0 ? [{ type: 'ESSAY' as const, count: essayCnt }] : []),
    ];
    if (rawSpecs.length > 0) {
      const grandTotal = rawSpecs.reduce((sum, item) => sum + item.count, 0) || 1;
      const perScore = Number((10 / grandTotal).toFixed(2));
      return {
        ...baseBlueprint,
        id: `bp-quanta-${Date.now()}`,
        isCustom: true,
        examStandard: bp.examStandard || baseBlueprint.examStandard || 'UNIVERSITY_ABCD',
        defaultBloomRatio: resolvedRatioPct,
        sections: rawSpecs.map((item, idx) =>
          buildSection(idx + 1, item.type, item.count, undefined, undefined, undefined, perScore)
        ),
      };
    }
  }

  if (bp.examStandard) {
    const safeTotal = Math.max(1, Number(totalCount || 0));
    const singleScore = Number((10 / safeTotal).toFixed(2));
    return {
      ...baseBlueprint,
      id: `bp-quanta-${Date.now()}`,
      isCustom: true,
      examStandard: bp.examStandard,
      defaultBloomRatio: resolvedRatioPct,
      sections:
        totalCount > 0
          ? [buildSection(1, 'SINGLE_CHOICE', safeTotal, undefined, undefined, undefined, singleScore)]
          : baseBlueprint.sections,
    };
  }
  return undefined;
}
import {
  BloomDistribution,
  DocumentItem,
  GenerationHistoryRecord,
  GenerationPreset,
  GenerationConfigPanel,
  GenerationHistoryDrawer,
  TextbookLibraryModal,
  GenerationProgressModal,
  ExamBlueprintModal,
} from './aigen';
import { AssignToStudyGroupModal } from './lecturer/AssignToStudyGroupModal';
import { PreflightStats } from './aigen/PromptGuidanceSection';
import { ExamBlueprint, BloomRatioPct, DEFAULT_BLOOM_RATIO_PCT } from '../types/examBlueprint';
import {
  partitionExamQuestions,
  resolveQuestionAnswerMode,
  resolveSectionAnswerMode,
} from '../utils/examPartitionUtils';
import {
  evaluateGenerationCountOutcome,
  normalizeExamGenerateConfig,
} from '../utils/examGenerationCounts';
import { useQuantaAction, useQuantaStateObserver } from '../hooks/useQuantaAction';
import { runCommand } from '../services/quantaCommandRegistry';

export type { GenerationHistoryRecord, BloomDistribution, DocumentItem } from './aigen';

interface AIGenerationScreenProps {
  onNavigate: (screen: ScreenId) => void;
  onGenerateSuccess: (newQuestions?: Question[], targetScreen?: ScreenId, opts?: { append?: boolean }) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  currentUser?: UserProfile | null;
  subscriptionInfo?: {
    plan_name?: string;
    plan_code?: string;
    tokens_remaining?: number;
    monthly_token_limit?: number;
  } | null;
}

const FALLBACK_DOCUMENTS: DocumentItem[] = [];

const DEFAULT_CUSTOM_CHAPTERS = [
  'Chương 1: Tổng quan kiến thức học phần & Khái niệm cốt lõi',
  'Chương 2: Cơ sở lý thuyết và Mô hình phân tích chuyên sâu',
  'Chương 3: Quy trình vận dụng thực tiễn & Bài tập tình huống',
  'Chương 4: Phân tích nâng cao & Đánh giá tổng hợp',
];

const FALLBACK_CHAPTERS: Record<string, string[]> = {};

const generateDraftQuestions = (
  bookName: string,
  chapters: string[],
  bloom: BloomDistribution,
  blueprint?: ExamBlueprint | null
): Question[] => {
  const result: Question[] = [];
  const timestamp = Date.now();
  let qIndex = 1;

  // [SCRUM-145] Sinh câu hỏi bản nháp/fallback bám sát theo các phần trong Exam Blueprint nếu được cấu hình tùy biến
  const hasCustomBlueprint = blueprint && blueprint.sections && (
    blueprint.sections.length > 1 ||
    blueprint.sections.some(s => s.questionType !== 'SINGLE_CHOICE') ||
    Boolean((blueprint as any).isCustom)
  );
  if (hasCustomBlueprint && blueprint) {
    blueprint.sections.forEach((sec, sIdx) => {
      const count = sec.totalQuestions || 0;
      if (count <= 0) return;
      const ch = chapters.length > 0 ? chapters[sIdx % chapters.length] : 'Chương tổng hợp';
      const knowledge = findKnowledgeForChapter(bookName, ch);
      const secMode = resolveSectionAnswerMode(sec, blueprint.examStandard || 'UNIVERSITY_ABCD');
      const secStd = blueprint.examStandard || 'UNIVERSITY_ABCD';

      if (sec.questionType === 'TRUE_FALSE_GROUP') {
        for (let i = 0; i < count; i++) {
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Thông hiểu',
            question: `Xét tính Đúng / Sai của các nhận định chuyên môn sau đây trong học phần:`,
            questionType: 'TRUE_FALSE_GROUP',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options:
              secMode === 'MCQ_OMR'
                ? [
                    { id: `opt-a-${qIndex}`, label: 'A', text: 'a-Đ, b-S, c-Đ, d-S' },
                    { id: `opt-b-${qIndex}`, label: 'B', text: 'a-Đ, b-Đ, c-S, d-S' },
                    { id: `opt-c-${qIndex}`, label: 'C', text: 'a-S, b-Đ, c-Đ, d-S' },
                    { id: `opt-d-${qIndex}`, label: 'D', text: 'a-S, b-S, c-Đ, d-Đ' },
                  ]
                : [],
            correctAnswerId: secMode === 'MCQ_OMR' ? `opt-a-${qIndex}` : '',
            statements: [
              { id: 'stmt-a', label: 'a', text: `Nguyên lý cơ bản của ${ch} luôn được bảo toàn trong điều kiện chuẩn.`, isCorrect: true, explanation: 'Đúng theo lý thuyết giáo trình.' },
              { id: 'stmt-b', label: 'b', text: `Hệ số đáp ứng không phụ thuộc vào tần số và môi trường làm việc.`, isCorrect: false, explanation: 'Sai vì hệ số này phụ thuộc vào môi trường.' },
              { id: 'stmt-c', label: 'c', text: `Khi tham số đầu vào tăng thì đáp ứng ra biến thiên theo hàm số xác định.`, isCorrect: true, explanation: 'Đúng theo mô hình giải tích.' },
              { id: 'stmt-d', label: 'd', text: `Sai số tích lũy bằng 0 trong mọi trường hợp khảo sát thực tế.`, isCorrect: false, explanation: 'Sai vì luôn có sai số ngẫu nhiên.' }
            ],
            explanation: `Đánh giá 4 nhận định Đúng / Sai theo cấu trúc ${sec.title}.`,
            confidenceScore: 95,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'GROUP_PASSAGE') {
        const isCloze = Boolean(sec.clozeMode);
        const blanksText = isCloze
          ? Array.from({ length: count }, (_, idx) => `(${idx + 1}) ______`).join(', ')
          : '';
        const passData = sec.passageData || {
          id: `passage-${sec.id || sIdx}`,
          title: isCloze ? `Đoạn văn đục lỗ (Cloze Test) về ${ch}` : `Tình huống phân tích chuyên sâu về ${ch}`,
          isCloze,
          content: isCloze
            ? `Trong nghiên cứu học phần ${bookName}, sinh viên cần hoàn thành các nội dung sau: ${blanksText} để đảm bảo độ tin cậy và chính xác của toàn bộ quy trình.`
            : `Trong nghiên cứu học phần ${bookName}, việc khảo sát hệ thống đòi hỏi phân tích toàn diện các yếu tố tác động. Khi các thông số đầu vào thay đổi, phản ứng của hệ thống và sự biến thiên các đại lượng trạng thái tuân theo quy luật bảo toàn năng lượng và đáp ứng động học.`
        };
        for (let i = 0; i < count; i++) {
          const t = knowledge.templates[i % knowledge.templates.length];
          const isWrittenPassage = secMode === 'WRITTEN';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Vận dụng',
            question: isWrittenPassage
              ? isCloze
                ? `Điền từ/cụm từ thích hợp vào chỗ trống (${i + 1}) trong đoạn văn trên:`
                : `Dựa vào bài đọc trên, trình bày câu trả lời ngắn cho vấn đề ${i + 1}:`
              : isCloze
              ? `Chọn phương án phù hợp nhất điền vào chỗ trống (${i + 1}) trong đoạn văn trên:`
              : `Dựa vào dữ liệu tình huống bài đọc trên, ${t ? t.question.toLowerCase() : 'kết luận nào sau đây là chính xác'}?`,
            questionType: 'GROUP_PASSAGE',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            passageData: passData,
            options: isWrittenPassage
              ? []
              : t
              ? t.options.map(o => ({ ...o, id: `${o.id}-${qIndex}` }))
              : [
                  { id: `opt-a-${qIndex}`, label: 'A', text: 'Phù hợp với dữ liệu thực nghiệm trong bài đọc.' },
                  { id: `opt-b-${qIndex}`, label: 'B', text: 'Mâu thuẫn với giả thiết ban đầu.' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: 'Chỉ xảy ra khi loại trừ toàn bộ yếu tố môi trường.' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: 'Không xác định được theo bài đọc.' },
                ],
            correctAnswerId: isWrittenPassage ? '' : t ? `${t.correctAnswerId}-${qIndex}` : `opt-a-${qIndex}`,
            shortAnswer: isWrittenPassage ? `Đáp án câu ${i + 1}` : undefined,
            explanation: `Căn cứ theo ngữ cảnh bài đọc tình huống của ${sec.title}.`,
            confidenceScore: 94,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'SHORT_ANSWER') {
        for (let i = 0; i < count; i++) {
          const isMcqSa = secMode === 'MCQ_OMR';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Vận dụng',
            question: isMcqSa
              ? `Chọn phương án điền vào chỗ trống (______) phù hợp nhất trong phát biểu thuộc ${sec.title}:`
              : `Hãy tính toán và điền giá trị định lượng (hoặc thuật ngữ cốt lõi) cho bài toán trong phần ${sec.title}:`,
            questionType: 'SHORT_ANSWER',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            shortAnswer: isMcqSa ? undefined : secMode === 'OMR_2025' ? `${10 * (i + 1)}` : `Đáp án ${i + 1}`,
            options: isMcqSa
              ? [
                  { id: `opt-a-${qIndex}`, label: 'A', text: `Giá trị/từ khóa chuẩn ${i + 1}` },
                  { id: `opt-b-${qIndex}`, label: 'B', text: 'Giá trị nhiễu B' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: 'Giá trị nhiễu C' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: 'Giá trị nhiễu D' },
                ]
              : [],
            correctAnswerId: isMcqSa ? `opt-a-${qIndex}` : '',
            explanation: `Căn cứ công thức tính toán và số liệu học phần ${bookName}.`,
            confidenceScore: 93,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'MATCHING') {
        for (let i = 0; i < count; i++) {
          const isMcqMatch = secMode === 'MCQ_OMR';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Thông hiểu',
            question: `Hãy ghép mỗi khái niệm ở Cột A với định nghĩa hoặc công thức tương ứng ở Cột B (${ch}):`,
            questionType: 'MATCHING',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: isMcqMatch
              ? [
                  { id: `opt-a-${qIndex}`, label: 'A', text: '1-a, 2-b, 3-c, 4-d' },
                  { id: `opt-b-${qIndex}`, label: 'B', text: '1-b, 2-a, 3-d, 4-c' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: '1-c, 2-d, 3-a, 4-b' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: '1-d, 2-c, 3-b, 4-a' },
                ]
              : [],
            correctAnswerId: isMcqMatch ? `opt-a-${qIndex}` : '',
            matchingPairs: [
              { id: `pair-1-${qIndex}`, leftText: `Khái niệm 1 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 1' },
              { id: `pair-2-${qIndex}`, leftText: `Khái niệm 2 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 2' },
              { id: `pair-3-${qIndex}`, leftText: `Khái niệm 3 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 3' },
              { id: `pair-4-${qIndex}`, leftText: `Khái niệm 4 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 4' },
            ],
            explanation: `Đối chiếu đúng các cặp khái niệm – định nghĩa trong ${bookName}.`,
            confidenceScore: 93,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'ESSAY') {
        for (let i = 0; i < count; i++) {
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Phân tích',
            question: `Trình bày lời giải chi tiết và lập luận cho bài toán chuyên sâu thuộc ${ch} (${bookName}):`,
            questionType: 'ESSAY',
            answerMode: 'WRITTEN',
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: [],
            correctAnswerId: '',
            sampleAnswer: `Bước 1: Xác định các giả thiết và đại lượng đầu vào theo ${ch}.\nBước 2: Thiết lập phương trình / mô hình phân tích.\nBước 3: Biến đổi, tính toán ra kết quả và biện luận ý nghĩa thực tiễn.`,
            essayRubric: [
              { id: `rb-1-${qIndex}`, step: 'Phân tích đúng giả thiết & thiết lập công thức/mô hình', score: 0.5 },
              { id: `rb-2-${qIndex}`, step: 'Triển khai biến đổi chính xác từng bước', score: 1.0 },
              { id: `rb-3-${qIndex}`, step: 'Kết luận kết quả chuẩn xác & biện luận', score: 0.5 },
            ],
            explanation: `Hướng dẫn chấm chi tiết theo từng bước trong thang điểm Rubric.`,
            confidenceScore: 94,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      } else {
        // SINGLE_CHOICE or MULTIPLE_RESPONSE
        const isMulti = sec.questionType === 'MULTIPLE_RESPONSE';
        const isWrittenMulti = isMulti && secMode === 'WRITTEN';
        for (let i = 0; i < count; i++) {
          const t = knowledge.templates[i % knowledge.templates.length];
          const opts = isWrittenMulti
            ? []
            : isMulti
            ? [
                { id: `opt-a-${qIndex}`, label: 'A', text: '(1) và (2)' },
                { id: `opt-b-${qIndex}`, label: 'B', text: '(2) và (3)' },
                { id: `opt-c-${qIndex}`, label: 'C', text: '(1), (3) và (4)' },
                { id: `opt-d-${qIndex}`, label: 'D', text: 'Cả (1), (2), (3) và (4)' },
              ]
            : t
            ? t.options.map((o) => ({ ...o, id: `${o.id}-${qIndex}` }))
            : [
                { id: `opt-a-${qIndex}`, label: 'A', text: 'Phương án A chuẩn xác' },
                { id: `opt-b-${qIndex}`, label: 'B', text: 'Phương án B' },
                { id: `opt-c-${qIndex}`, label: 'C', text: 'Phương án C' },
                { id: `opt-d-${qIndex}`, label: 'D', text: 'Phương án D' },
              ];
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: isMulti ? 'Thông hiểu' : 'Nhận biết',
            question: isMulti
              ? `Cho các nhận định sau về ${ch}:\n(1) Nhận định khoa học thứ nhất từ giáo trình.\n(2) Nhận định khoa học thứ hai từ giáo trình.\n(3) Nhận định sai lệch về điều kiện áp dụng.\n(4) Nhận định trái ngược với định lý nền tảng.\n${isWrittenMulti ? 'Chỉ ra các nhận định ĐÚNG và giải thích:' : 'Những nhận định nào là ĐÚNG?'}`
              : t
              ? t.question
              : `Khái niệm nào sau đây là chuẩn xác trong ${ch}?`,
            questionType: sec.questionType || 'SINGLE_CHOICE',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: opts,
            correctAnswerId: isWrittenMulti ? '' : isMulti ? opts[0].id : t ? `${t.correctAnswerId}-${qIndex}` : `opt-a-${qIndex}`,
            correctAnswerIds: isMulti && !isWrittenMulti ? [opts[0].id] : undefined,
            sampleAnswer: isWrittenMulti ? 'Các nhận định đúng là (1) và (2).' : undefined,
            explanation: t ? t.explanation : `Minh chứng từ giáo trình ${bookName}.`,
            confidenceScore: 95,
            status: 'pending',
            createdAt: 'Vừa sinh AI',
          });
          qIndex++;
        }
      }
    });

    if (result.length > 0) {
      return partitionExamQuestions(result, blueprint.examStandard).orderedQuestions;
    }
  }

  const levels: Array<{ label: BloomLevel; count: number }> = [
    { label: 'Nhận biết', count: bloom.nhanBiet },
    { label: 'Thông hiểu', count: bloom.thongHieu },
    { label: 'Vận dụng', count: bloom.vanDung },
    { label: 'Phân tích', count: bloom.phanTich },
  ];

  levels.forEach((lvl) => {
    for (let i = 0; i < lvl.count; i++) {
      const ch = chapters.length > 0 ? chapters[qIndex % chapters.length] : 'Chương 1';
      const knowledge = findKnowledgeForChapter(bookName, ch);
      const template =
        knowledge.templates.find((s) => s.level === lvl.label) || knowledge.templates[0];
      const variantSuffix = i > 0 ? ` [Biến thể #${i + 1}]` : '';

      result.push({
        id: `q-gen-${timestamp}-${qIndex}`,
        sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
        textbookName: bookName,
        chapter: knowledge.chapterName || ch,
        bloomLevel: lvl.label,
        question: template.question + variantSuffix,
        options: template.options.map((o) => ({ ...o, id: `${o.id}-${qIndex}` })),
        correctAnswerId: `${template.correctAnswerId}-${qIndex}`,
        explanation: template.explanation,
        confidenceScore: Math.floor(92 + Math.random() * 7),
        status: 'pending',
        createdAt: 'Vừa sinh AI',
      });
      qIndex++;
    }
  });

  return result;
};

export const AIGenerationScreen: React.FC<AIGenerationScreenProps> = ({
  onNavigate,
  onGenerateSuccess,
  onShowToast,
  currentUser,
  subscriptionInfo,
}) => {
  const docsCacheKey = `quizgen_aigen_docs_cache_${currentUser?.id || 'guest'}`;
  const chaptersCacheKey = `quizgen_aigen_chapters_cache_${currentUser?.id || 'guest'}`;
  const activeJobStorageKey = `quizgen_aigen_active_job_${currentUser?.id || 'guest'}`;

  const activeAbortRef = useRef<AbortController | null>(null);
  const abortReasonRef = useRef<'user_cancelled' | 'unmounted' | 'timeout' | null>(null);
  const activeJobIdRef = useRef<string | null>(null);
  const activeTimersRef = useRef<{ timeoutId?: any; progressTimer?: any; stepTimer2?: any; stepTimer3?: any }>({});
  const [resumableJob, setResumableJob] = useState<{ jobId: string; bookName: string; totalQuestions: number } | null>(() => {
    try {
      const raw = sessionStorage.getItem(`quizgen_aigen_active_job_${currentUser?.id || 'guest'}`);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return parsed?.jobId ? parsed : null;
    } catch {
      return null;
    }
  });

  const clearActiveGenTimers = useCallback(() => {
    const t = activeTimersRef.current;
    if (t.timeoutId) clearTimeout(t.timeoutId);
    if (t.progressTimer) clearInterval(t.progressTimer);
    if (t.stepTimer2) clearTimeout(t.stepTimer2);
    if (t.stepTimer3) clearTimeout(t.stepTimer3);
    activeTimersRef.current = {};
  }, []);

  useEffect(() => {
    return () => {
      abortReasonRef.current = 'unmounted';
      activeAbortRef.current?.abort('unmounted');
      clearActiveGenTimers();
    };
  }, [clearActiveGenTimers]);

  const initialCachedDocs = useMemo(() => {
    try {
      const raw = sessionStorage.getItem(docsCacheKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.my) && Array.isArray(parsed.shared)) {
          return { my: parsed.my as DocumentItem[], shared: parsed.shared as DocumentItem[] };
        }
      }
    } catch {}
    return { my: [] as DocumentItem[], shared: [] as DocumentItem[] };
  }, [docsCacheKey]);

  const [selectedBooks, setSelectedBooks] = useState<string[]>(() => loadPersistedSelectedBooks());
  const [focusedBookId, setFocusedBookId] = useState<string>(() =>
    loadPersistedFocusedBook(loadPersistedSelectedBooks())
  );
  const [resolvedDocsById, setResolvedDocsById] = useState<Record<string, DocumentItem>>({});
  const selectedBook = selectedBooks[0] || '';
  const setSelectedBook = (id: string) => {
    const nextList = id ? [id] : [];
    setSelectedBooks(nextList);
    setFocusedBookId(id || '');
    persistSelectedBooks(nextList, id || '');
  };
  useEffect(() => {
    persistSelectedBooks(selectedBooks, focusedBookId);
  }, [selectedBooks, focusedBookId]);
  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [bloomDistribution, setBloomDistribution] = useState<BloomDistribution>({
    nhanBiet: 8,
    thongHieu: 8,
    vanDung: 4,
    phanTich: 0,
  });
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationStep, setGenerationStep] = useState('');
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const generationRunSeqRef = useRef<number>(0);
  const pendingQuantaGenConfigRef = useRef<{
    bookId?: string;
    bookName?: string;
    chapter?: string;
    bloomDistribution?: BloomDistribution;
    pedagogicalPrompt?: string;
    blueprint?: ExamBlueprint;
    domain?: string;
    expiresAt: number;
  } | null>(null);
  const [activePreset, setActivePreset] = useState<GenerationPreset>('giuaKy');
  const [activeMainTab, setActiveMainTab] = useState<'generate' | 'history'>('generate');
  const [assignHistoryRecord, setAssignHistoryRecord] = useState<GenerationHistoryRecord | null>(null);
  const [isBlueprintModalOpen, setIsBlueprintModalOpen] = useState(false);
  const [isCustomBlueprint, setIsCustomBlueprint] = useState(false);
  const [blueprint, setBlueprint] = useState<ExamBlueprint>({
    id: `bp-${Date.now()}`,
    title: 'Đề thi Đa phần Chuẩn hóa',
    subject: 'Môn học',
    durationMinutes: 60,
    totalScore: 10.0,
    sections: [
      {
        id: 'sec-1',
        order: 1,
        title: 'PHẦN I: TRẮC NGHIỆM ĐƠN',
        instruction: 'Thí sinh trả lời các câu hỏi trắc nghiệm nhiều lựa chọn.',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 40,
        questions: [],
      },
    ],
  });
  const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

  const getHistoryStorageKey = (uid?: string) => `quizgen_generation_history_${uid || 'guest'}`;

  const [generationHistory, setGenerationHistory] = useState<GenerationHistoryRecord[]>(() => {
    try {
      const key = getHistoryStorageKey(currentUser?.id);
      const saved = localStorage.getItem(key);
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const saveHistoryRecord = useCallback((record: GenerationHistoryRecord) => {
    setGenerationHistory((prev) => {
      const next = [record, ...prev.filter((r) => r.id !== record.id)].slice(0, 50);
      try {
        const key = getHistoryStorageKey(currentUser?.id);
        localStorage.setItem(key, JSON.stringify(next));
      } catch {}
      return next;
    });
  }, [currentUser?.id]);

  const deleteHistoryRecord = useCallback((id: string) => {
    setGenerationHistory((prev) => {
      const next = prev.filter((r) => r.id !== id);
      try {
        const key = getHistoryStorageKey(currentUser?.id);
        localStorage.setItem(key, JSON.stringify(next));
      } catch {}
      return next;
    });
    const headers: Record<string, string> = {};
    if (currentUser?.id) headers['X-User-Id'] = currentUser.id;
    void apiClient.fetch(`${API_BASE}/ai/history/${encodeURIComponent(id)}`, {
      method: 'DELETE',
      headers,
    }).catch(() => {});
    onShowToast('info', 'Đã xóa bản ghi', 'Đã xóa bản ghi khỏi lịch sử sinh câu hỏi.');
  }, [API_BASE, currentUser?.id, onShowToast]);

  const loadHistoryFromApi = useCallback(async () => {
    const uid = currentUser?.id;
    try {
      const queryParam = uid ? `?user_id=${encodeURIComponent(uid)}` : '';
      const headers: Record<string, string> = {};
      if (uid) headers['X-User-Id'] = uid;
      const res = await apiClient.fetch(`${API_BASE}/ai/history${queryParam}`, { headers });
      if (res.ok) {
        const jobs = await res.json();
        if (Array.isArray(jobs) && jobs.length > 0) {
          setGenerationHistory((prev) => {
            const map = new Map<string, GenerationHistoryRecord>();
            const existingJobIds = new Set<string>();
            prev.forEach((r) => {
              map.set(r.id, r);
              if (r.jobId) existingJobIds.add(r.jobId);
            });
            jobs.forEach((j: any) => {
              const jid = j.id || j.jobId;
              if (jid && !map.has(jid) && !existingJobIds.has(jid)) {
                map.set(jid, {
                  id: jid,
                  jobId: jid,
                  documentId: j.documentId || '',
                  documentName: j.documentName || `Tài liệu #${j.documentId}`,
                  chapters: j.chapters || [],
                  bloomDistribution: j.bloomMatrix || { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 },
                  pedagogicalPrompt: j.pedagogicalPrompt || '',
                  domain: j.domain || 'auto',
                  blueprint: j.blueprint || undefined,
                  isCustomBlueprint: Boolean(j.blueprint?.isCustom),
                  totalQuestions: j.totalGenerated || j.totalRequested || 0,
                  questions: [],
                  createdAt: j.createdAt ? new Date(j.createdAt).toLocaleString('vi-VN') : 'Gần đây',
                  status: j.status === 'completed' ? 'success' : j.status || 'success',
                });
              }
            });
            return Array.from(map.values()).sort((a, b) => String(b.id || '').localeCompare(String(a.id || '')));
          });
        }
      }
    } catch {}
  }, [API_BASE, currentUser?.id, currentUser?.email]);

  // Khi currentUser thay đổi, nạp lại lịch sử sinh AI của đúng user đó
  useEffect(() => {
    const key = getHistoryStorageKey(currentUser?.id);
    try {
      const saved = localStorage.getItem(key);
      setGenerationHistory(saved ? JSON.parse(saved) : []);
    } catch {
      setGenerationHistory([]);
    }
    void loadHistoryFromApi();
  }, [currentUser?.id, loadHistoryFromApi]);

  const [documents, setDocuments] = useState<DocumentItem[]>(() => [
    ...initialCachedDocs.my,
    ...initialCachedDocs.shared,
  ]);
  const [myDocuments, setMyDocuments] = useState<DocumentItem[]>(() => initialCachedDocs.my);
  const [sharedDocuments, setSharedDocuments] = useState<DocumentItem[]>(() => initialCachedDocs.shared);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState<boolean>(
    () => initialCachedDocs.my.length === 0 && initialCachedDocs.shared.length === 0
  );
  const [chaptersByDocument, setChaptersByDocument] = useState<Record<string, string[]>>(() => {
    try {
      const raw = sessionStorage.getItem(chaptersCacheKey);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });
  const [isLibraryModalOpen, setIsLibraryModalOpen] = useState(false);
  const [libraryModalTab, setLibraryModalTab] = useState<'my' | 'shared'>('shared');
  const [librarySearchQuery, setLibrarySearchQuery] = useState('');
  const [chapterSearchQuery, setChapterSearchQuery] = useState('');
  const [pedagogicalPrompt, setPedagogicalPrompt] = useState<string>('');
  const [selectedDomain, setSelectedDomain] = useState<string>('auto');
  const [defaultBloomRatio, setDefaultBloomRatio] = useState<BloomRatioPct>({
    ...DEFAULT_BLOOM_RATIO_PCT,
  });
  const [preflightStats, setPreflightStats] = useState<PreflightStats | null>(null);
  const [previewDocumentFile, setPreviewDocumentFile] = useState<{
    url: string;
    name: string;
    size?: string;
    type?: string;
  } | null>(null);

  const handleViewOriginalDocument = (docIdOverride?: string) => {
    const targetId = docIdOverride || focusedBookId || selectedBook;
    if (!targetId) {
      onShowToast('warning', 'Chưa chọn giáo trình', 'Vui lòng chọn một giáo trình trước khi xem tập gốc.');
      return;
    }
    const targetDoc =
      resolvedDocsById[targetId] ||
      myDocuments.find((d) => d.id === targetId) ||
      sharedDocuments.find((d) => d.id === targetId) ||
      documents.find((d) => d.id === targetId) ||
      selectedDocument;
    const docName = targetDoc?.name || targetId;
    const isWord = docName.toLowerCase().endsWith('.docx') || docName.toLowerCase().endsWith('.doc');
    const isPdf = docName.toLowerCase().endsWith('.pdf');
    const docUrl = `${API_BASE}/documents/documents/${targetId}/download?inline=true`;
    setPreviewDocumentFile({
      url: docUrl,
      name: docName,
      size: targetDoc?.totalPages ? `${targetDoc.totalPages} trang` : undefined,
      type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
    });
  };

  const parseErrorMessage = async (res: Response): Promise<string> => {
    try {
      const payload = await res.json();
      if (typeof payload?.detail === 'string') return payload.detail;
      if (typeof payload?.message === 'string') return payload.message;
    } catch {}
    return `Yêu cầu thất bại (${res.status})`;
  };

  const fetchDocuments = useCallback(async () => {
    try {
      let myDocsList: any[] = [];
      let myApiOk = false;
      try {
        const myRes = await apiClient.fetch(
          `${API_BASE}/documents/documents?scope=my${currentUser?.id ? `&user_id=${currentUser.id}` : ''}${currentUser?.email ? `&email=${encodeURIComponent(currentUser.email)}` : ''}`
        );
        if (myRes.ok) {
          const payload = await myRes.json();
          if (Array.isArray(payload)) {
            myDocsList = payload;
            myApiOk = true;
          }
        }
      } catch {}

      let localUploadedDocs: any[] = [];
      const userStorageKey = currentUser?.id
        ? `quizgen_uploaded_documents_${currentUser.id}`
        : 'quizgen_uploaded_documents';
      if (!myApiOk) {
        try {
          const rawLocal = localStorage.getItem(userStorageKey);
          if (rawLocal) {
            localUploadedDocs = JSON.parse(rawLocal).filter(
              (d: any) => d && d.id !== 'doc-kinh-te-vi-mo-2025' && d.id !== 'doc-tri-tue-nhan-tao-2026'
            );
          }
        } catch {}
      }

      const rawMySource = myApiOk ? myDocsList : localUploadedDocs;
      const allMy: DocumentItem[] = rawMySource
        .filter((item: any) => item && (item.status === 'ready' || !item.status))
        .map((item: any) => ({
          id: String(item.id),
          name: String(item.name || item.title || 'Tài liệu giáo trình'),
          status: 'ready',
          totalPages: Number(item.totalPages ?? item.total_pages ?? 120),
          chaptersCount: Number(item.chaptersCount ?? item.chapters_count ?? 4),
          isShared: false,
          lineageId: item.lineageId || item.lineage_id || String(item.id),
          versionNumber: Number(item.versionNumber ?? item.version_number ?? 1),
          versionCount: Number(item.versionCount ?? item.version_count ?? 1),
          isActiveVersion: item.isActiveVersion ?? item.is_active_version ?? true,
        }));
      const uniqueMy = allMy.filter(
        (doc, index, self) => index === self.findIndex((d) => d.id === doc.id)
      );
      if (myApiOk) {
        try { localStorage.setItem(userStorageKey, JSON.stringify(uniqueMy.slice(0, 20))); } catch {}
      }
      setMyDocuments(uniqueMy);

      let sharedDocsList: any[] = [];
      try {
        const sharedRes = await apiClient.fetch(`${API_BASE}/documents/documents?scope=shared`);
        if (sharedRes.ok) {
          const payload = await sharedRes.json();
          if (Array.isArray(payload)) sharedDocsList = payload;
        }
      } catch {}

      const allShared: DocumentItem[] = [...sharedDocsList, ...FALLBACK_DOCUMENTS]
        .filter((item: any) => item && (item.status === 'ready' || !item.status))
        .map((item: any) => ({
          id: String(item.id),
          name: String(item.name || item.title || 'Tài liệu giáo trình'),
          status: 'ready',
          totalPages: Number(item.totalPages ?? item.total_pages ?? 120),
          chaptersCount: Number(item.chaptersCount ?? item.chapters_count ?? 4),
          isShared: true,
          lineageId: item.lineageId || item.lineage_id || String(item.id),
          versionNumber: Number(item.versionNumber ?? item.version_number ?? 1),
          versionCount: Number(item.versionCount ?? item.version_count ?? 1),
          isActiveVersion: item.isActiveVersion ?? item.is_active_version ?? true,
        }));
      const uniqueShared = allShared.filter(
        (doc, index, self) => index === self.findIndex((d) => d.id === doc.id)
      );
      setSharedDocuments(uniqueShared);

      const combinedAll = [...uniqueMy, ...uniqueShared];
      const uniqueCombined = combinedAll.filter(
        (doc, index, self) => index === self.findIndex((d) => d.id === doc.id)
      );
      setDocuments(uniqueCombined);
      try {
        sessionStorage.setItem(
          docsCacheKey,
          JSON.stringify({ my: uniqueMy, shared: uniqueShared })
        );
      } catch {}

      const candidateIds = loadPersistedSelectedBooks();
      if (candidateIds.length > 0) {
        const validIds: string[] = [];
        const resolvedMap: Record<string, DocumentItem> = {};
        for (const candId of candidateIds) {
          if (uniqueCombined.some((d) => d.id === candId)) {
            validIds.push(candId);
            continue;
          }
          // Đợt C4.5: Giữ nguyên phiên bản non-active (vd v1) được chọn từ BookLineageModal bằng cách tải metadata riêng
          try {
            const singleRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(candId)}`);
            if (singleRes.ok) {
              const dJson = await singleRes.json();
              if (dJson && dJson.id) {
                const resolvedSingle: DocumentItem = {
                  id: String(dJson.id),
                  name: String(dJson.name || dJson.title || 'Tài liệu giáo trình'),
                  status: 'ready',
                  totalPages: Number(dJson.totalPages ?? dJson.total_pages ?? 0),
                  chaptersCount: Number(dJson.chaptersCount ?? dJson.chapters_count ?? 0),
                  isShared: Boolean(dJson.isShared ?? dJson.is_shared),
                  lineageId: dJson.lineageId || dJson.lineage_id || String(dJson.id),
                  versionNumber: Number(dJson.versionNumber ?? dJson.version_number ?? 1),
                  versionCount: Math.max(2, Number(dJson.versionCount ?? dJson.version_count ?? 2)),
                  isActiveVersion: Boolean(dJson.isActiveVersion ?? dJson.is_active_version ?? false),
                };
                resolvedMap[resolvedSingle.id] = resolvedSingle;
                validIds.push(resolvedSingle.id);
              }
            }
          } catch {}
        }
        if (Object.keys(resolvedMap).length > 0) {
          setResolvedDocsById((prev) => ({ ...prev, ...resolvedMap }));
        }
        if (validIds.length > 0) {
          const nextFocused = loadPersistedFocusedBook(validIds);
          setSelectedBooks(validIds);
          setFocusedBookId(nextFocused);
          persistSelectedBooks(validIds, nextFocused);
        } else if (uniqueMy.length > 0) {
          setSelectedBook(uniqueMy[0].id);
        } else if (uniqueShared.length > 0) {
          setSelectedBook(uniqueShared[0].id);
        } else {
          setSelectedBook('');
          setSelectedChapters([]);
        }
      } else if (uniqueMy.length > 0) {
        setSelectedBook(uniqueMy[0].id);
      } else if (uniqueShared.length > 0) {
        setSelectedBook(uniqueShared[0].id);
      } else {
        setSelectedBook('');
        setSelectedChapters([]);
      }

      // ── Nạp cấu hình đề thi từ Quanta Butler nếu người dùng chọn 'Tự chỉnh' ──
      try {
        const pendingBlueprintStr = localStorage.getItem('quizgen_pending_exam_blueprint');
        if (pendingBlueprintStr) {
          const bp = JSON.parse(pendingBlueprintStr);
          if (bp) {
            // 1. Tự động chọn đúng sách
            const targetDoc = uniqueCombined.find(
              (d) =>
                d.id === bp.documentId ||
                (bp.documentName && d.name.toLowerCase().includes(bp.documentName.toLowerCase()))
            );
            if (targetDoc) {
              setSelectedBook(targetDoc.id);
              localStorage.setItem('quizgen_selected_book_id', targetDoc.id);
            }

            // 2. Tự động tính toán và điền ma trận Bloom
            const count = Number(bp.questionCount || 20);
            const ratio = bp.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };
            const nb = Math.round((count * (ratio.know || 25)) / 100);
            const th = Math.round((count * (ratio.understand || 25)) / 100);
            const vd = Math.round((count * (ratio.apply || 25)) / 100);
            const vdc = Math.max(0, count - nb - th - vd);

            setBloomDistribution({
              nhanBiet: nb,
              thongHieu: th,
              vanDung: vd,
              phanTich: vdc,
            });

            // 3. Tự động chọn chương
            if (bp.chapter) {
              setSelectedChapters([bp.chapter]);
            }

            onShowToast(
              'info',
              'Quanta Butler đã nạp ma trận',
              `Đã tự động điền cấu hình ${count} câu hỏi theo đề xuất của Quanta. Bạn có thể thoải mái chỉnh sửa thêm!`
            );
            localStorage.removeItem('quizgen_pending_exam_blueprint');
          }
        }
      } catch {}
    } catch {
      setMyDocuments([]);
      const fallbackShared: DocumentItem[] = FALLBACK_DOCUMENTS.map((item: any) => ({
        id: String(item.id),
        name: String(item.name || item.title || 'Tài liệu giáo trình'),
        status: 'ready',
        totalPages: Number(item.totalPages ?? item.total_pages ?? 120),
        chaptersCount: Number(item.chaptersCount ?? item.chapters_count ?? 4),
        isShared: true,
      }));
      setSharedDocuments(fallbackShared);
      setDocuments(fallbackShared);
      const validFallback = loadPersistedSelectedBooks().filter((id) =>
        fallbackShared.some((d) => d.id === id)
      );
      if (validFallback.length > 0) {
        const nextFocused = loadPersistedFocusedBook(validFallback);
        setSelectedBooks(validFallback);
        setFocusedBookId(nextFocused);
        persistSelectedBooks(validFallback, nextFocused);
      } else {
        setSelectedBook('');
        setSelectedChapters([]);
      }
    } finally {
      setIsLoadingDocuments(false);
    }
  }, [API_BASE, currentUser?.id, currentUser?.email, docsCacheKey]);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  // 0-Token Pre-flight check: đếm nhanh số đoạn & hình ảnh thực tế của các chương đang chọn
  useEffect(() => {
    if (selectedBooks.length === 0) {
      setPreflightStats(null);
      return;
    }
    let cancelled = false;
    setPreflightStats((prev) => ({
      totalChunks: prev?.totalChunks || 0,
      totalChars: prev?.totalChars || 0,
      totalImages: prev?.totalImages || 0,
      estimatedMaxQuestions: prev?.estimatedMaxQuestions || 0,
      loading: true,
    }));

    Promise.all(
      selectedBooks.map(async (bId) => {
        try {
          const safeBookId = normalizeAllowlistedAscii(bId, 128);
          if (!safeBookId) return null;
          const preflightUrl = new URL(
            `${API_BASE}/documents/documents/${safeBookId}/preflight`,
            window.location.origin
          );
          if (selectedChapters.length > 0) {
            preflightUrl.searchParams.set('chapters', selectedChapters.join('||'));
          }
          const res = await apiClient.fetch(preflightUrl.toString());
          if (res.ok) return await res.json();
        } catch {}
        return null;
      })
    ).then((results) => {
      if (cancelled) return;
      const valid = results.filter(Boolean);
      if (valid.length === 0) {
        setPreflightStats(null);
        return;
      }
      const totalChunks = valid.reduce((s, r) => s + Number(r.totalChunks || 0), 0);
      const totalChars = valid.reduce((s, r) => s + Number(r.totalChars || 0), 0);
      const totalImages = valid.reduce((s, r) => s + Number(r.totalImages || 0), 0);
      const estimatedMaxQuestions = Math.min(
        80,
        valid.reduce((s, r) => s + Number(r.estimatedMaxQuestions || 0), 0)
      );
      setPreflightStats({
        totalChunks,
        totalChars,
        totalImages,
        estimatedMaxQuestions,
        status: totalChunks === 0 ? 'empty' : totalChars < 1500 ? 'low_context' : 'ok',
        loading: false,
      });
    }).catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [selectedBooks, selectedChapters, API_BASE]);

  const selectedDocument = useMemo(
    () =>
      resolvedDocsById[selectedBook] ||
      myDocuments.find((doc) => doc.id === selectedBook) ||
      sharedDocuments.find((doc) => doc.id === selectedBook) ||
      documents.find((doc) => doc.id === selectedBook) ||
      null,
    [resolvedDocsById, myDocuments, sharedDocuments, documents, selectedBook]
  );

  // Đồng bộ thời gian thực giáo trình đang chọn ra toàn hệ thống & Quanta Copilot
  useEffect(() => {
    if (selectedDocument) {
      try {
        localStorage.setItem('quizgen_selected_book_id', selectedDocument.id);
        localStorage.setItem('quizgen_selected_book_name', selectedDocument.name);
        localStorage.setItem('quizgen_selected_book_pages', String(selectedDocument.totalPages || 120));
        window.dispatchEvent(
          new CustomEvent('quizgen_book_selected', {
            detail: {
              id: selectedDocument.id,
              name: selectedDocument.name,
              totalPages: selectedDocument.totalPages,
            },
          })
        );
      } catch {}
    }
  }, [selectedDocument]);

  // Lắng nghe sự kiện người dùng bấm 'Tự chỉnh' từ Quanta Blueprint Card (kể cả khi đang ở Bước 2)
  useEffect(() => {
    const handleApplyBlueprint = (e: any) => {
      const bp = e.detail;
      if (!bp) return;

      // Đảm bảo đang mở tab cấu hình sinh mới
      setActiveMainTab('generate');

      // 1. Tự động chọn đúng sách
      let matchedDocId = '';
      let matchedDocName = '';
      if (bp.documentId || bp.documentName) {
        const allAvailable = [...documents, ...myDocuments, ...sharedDocuments];
        const targetDoc = allAvailable.find(
          (d) =>
            (bp.documentId && d.id === bp.documentId) ||
            (bp.documentName && (
              d.name.toLowerCase().includes(bp.documentName.toLowerCase()) ||
              bp.documentName.toLowerCase().includes(d.name.toLowerCase()) ||
              d.id === bp.documentName
            ))
        );
        if (targetDoc) {
          matchedDocId = targetDoc.id;
          matchedDocName = targetDoc.name;
          setSelectedBook(targetDoc.id);
          try {
            localStorage.setItem('quizgen_selected_book_id', targetDoc.id);
            localStorage.setItem('quizgen_selected_book_name', targetDoc.name);
            localStorage.setItem('quizgen_selected_book_pages', String(targetDoc.totalPages || 120));
          } catch {}
        } else if (bp.documentId) {
          matchedDocId = bp.documentId;
          matchedDocName = bp.documentName || '';
          setSelectedBook(bp.documentId);
          try {
            localStorage.setItem('quizgen_selected_book_id', bp.documentId);
            if (bp.documentName) localStorage.setItem('quizgen_selected_book_name', bp.documentName);
          } catch {}
        }
      }

      // 2. Tự động tính toán và điền ma trận Bloom
      const count = Number(bp.questionCount || 20);
      const ratio = bp.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };
      const nb = Math.round((count * (ratio.know || 25)) / 100);
      const th = Math.round((count * (ratio.understand || 25)) / 100);
      const vd = Math.round((count * (ratio.apply || 25)) / 100);
      const vdc = Math.max(0, count - nb - th - vd);

      setBloomDistribution({
        nhanBiet: nb,
        thongHieu: th,
        vanDung: vd,
        phanTich: vdc,
      });

      const resolvedRatioPct: BloomRatioPct = {
        nhanBiet: Number(ratio.know ?? 30),
        thongHieu: Number(ratio.understand ?? 40),
        vanDung: Number(ratio.apply ?? 20),
        phanTich: Number(ratio.analyze ?? 10),
      };
      if (bp.bloomRatio) {
        setDefaultBloomRatio(resolvedRatioPct);
      }

      if (typeof bp.domain === 'string' && bp.domain.trim()) {
        setSelectedDomain(bp.domain.trim());
      }

      const customBpToApply = buildCustomBlueprintFromSpec(bp, blueprint, resolvedRatioPct, count);

      if (customBpToApply) {
        setBlueprint(customBpToApply);
        setIsCustomBlueprint(true);
      } else {
        setIsCustomBlueprint(false);
      }

      const resolvedBookId = matchedDocId || bp.documentId || '';
      pendingQuantaGenConfigRef.current = {
        bookId: resolvedBookId || undefined,
        bookName: matchedDocName || bp.documentName || undefined,
        chapter: bp.chapter && bp.chapter !== 'Toàn bộ giáo trình' ? String(bp.chapter) : undefined,
        bloomDistribution: {
          nhanBiet: nb,
          thongHieu: th,
          vanDung: vd,
          phanTich: vdc,
        },
        pedagogicalPrompt: typeof bp.pedagogicalPrompt === 'string' ? bp.pedagogicalPrompt : undefined,
        ...(customBpToApply ? { blueprint: customBpToApply } : {}),
        ...(typeof bp.domain === 'string' && bp.domain.trim() ? { domain: bp.domain.trim() } : {}),
        expiresAt: Date.now() + 8000,
      };

      // 3. Tự động chọn chương (khi không chỉ định chương cụ thể, phủ toàn bộ các chương của giáo trình)
      if (bp.chapter && bp.chapter !== 'Toàn bộ giáo trình') {
        setSelectedChapters([bp.chapter]);
      } else if (resolvedBookId) {
        const knownChs = chaptersByDocument[resolvedBookId];
        if (knownChs && knownChs.length > 0) {
          setSelectedChapters([...knownChs]);
        } else if (resolvedBookId !== selectedBook) {
          setSelectedChapters([]);
        }
      }

      onShowToast(
        'success',
        'Quanta đã nạp cấu hình đề thi!',
        `Đã tự động điền cấu hình ma trận ${count} câu hỏi theo đề xuất của Quanta. Thầy/Cô có thể tự do điều chỉnh thêm!`
      );
    };

    window.addEventListener('quizgen_apply_blueprint', handleApplyBlueprint);
    return () => window.removeEventListener('quizgen_apply_blueprint', handleApplyBlueprint);
  }, [documents, myDocuments, sharedDocuments, onShowToast]);

  const chaptersList = useMemo(() => {
    if (selectedBooks.length === 0) return [];
    const set = new Set<string>();
    selectedBooks.forEach((bId) => {
      const list = (
        chaptersByDocument[bId] ||
        FALLBACK_CHAPTERS[bId] ||
        DEFAULT_CUSTOM_CHAPTERS
      );
      list.forEach((ch: string) => set.add(normalizeVietnameseLegacyFont(ch)));
    });
    return Array.from(set);
  }, [selectedBooks, chaptersByDocument]);

  const chaptersGroupedByDocument = useMemo(() => {
    return selectedBooks.map((bId) => {
      const doc =
        resolvedDocsById[bId] ||
        documents.find((d) => d.id === bId) ||
        myDocuments.find((d) => d.id === bId) ||
        sharedDocuments.find((d) => d.id === bId);
      const list = (chaptersByDocument[bId] || FALLBACK_CHAPTERS[bId] || DEFAULT_CUSTOM_CHAPTERS).map((ch) =>
        normalizeVietnameseLegacyFont(ch)
      );
      return {
        documentId: bId,
        documentName: doc?.name || bId,
        chapters: list,
      };
    });
  }, [selectedBooks, resolvedDocsById, documents, myDocuments, sharedDocuments, chaptersByDocument]);

  const filteredChapters = useMemo(() => {
    if (!chapterSearchQuery.trim()) return chaptersList;
    const q = chapterSearchQuery.toLowerCase();
    return chaptersList.filter((ch) => ch.toLowerCase().includes(q));
  }, [chaptersList, chapterSearchQuery]);

  const handleSelectBook = (doc: DocumentItem) => {
    setResolvedDocsById((prev) => ({ ...prev, [doc.id]: doc }));
    const targetLineage = doc.lineageId || doc.id;
    setSelectedBooks((prev) => {
      const allKnown = [...Object.values(resolvedDocsById), ...myDocuments, ...sharedDocuments, ...documents];
      const existingSameLineage = prev.find((bId) => {
        const d = allKnown.find((item) => item.id === bId);
        return d && (d.lineageId || d.id) === targetLineage && bId !== doc.id;
      });
      if (existingSameLineage) {
        const nextList = prev.map((bId) => (bId === existingSameLineage ? doc.id : bId));
        persistSelectedBooks(nextList, doc.id);
        return nextList;
      }
      const nextList = prev.includes(doc.id) ? prev : [...prev, doc.id];
      persistSelectedBooks(nextList, doc.id);
      return nextList;
    });
    setFocusedBookId(doc.id);
    const available = chaptersByDocument[doc.id] || FALLBACK_CHAPTERS[doc.id] || [];
    if (available.length > 0) {
      setSelectedChapters((prev) => Array.from(new Set([...prev, available[0]])));
    }
    setIsLibraryModalOpen(false);
    onShowToast(
      'success',
      'Đã chọn giáo trình',
      `Đã áp dụng giáo trình "${doc.name}" vào danh sách biên soạn đề.`
    );
  };

  const handleSwitchBookVersion = (oldBookId: string, nextDoc: DocumentItem) => {
    setResolvedDocsById((prev) => ({ ...prev, [nextDoc.id]: nextDoc }));
    setSelectedBooks((prev) => prev.map((id) => (id === oldBookId ? nextDoc.id : id)));
    setFocusedBookId(nextDoc.id);
    try {
      if (selectedBooks[0] === oldBookId || localStorage.getItem('quizgen_selected_book_id') === oldBookId) {
        localStorage.setItem('quizgen_selected_book_id', nextDoc.id);
        localStorage.setItem('quizgen_selected_book_name', nextDoc.name);
      }
    } catch {}
    const oldChapters = new Set(chaptersByDocument[oldBookId] || []);
    const otherChapters = new Set(
      selectedBooks
        .filter((bId) => bId !== oldBookId)
        .flatMap((bId) => chaptersByDocument[bId] || [])
    );
    const nextChapters = chaptersByDocument[nextDoc.id] || [];
    if (oldChapters.size > 0) {
      setSelectedChapters((prev) => {
        const kept = prev.filter((ch) => !oldChapters.has(ch) || otherChapters.has(ch));
        return nextChapters.length > 0
          ? Array.from(new Set([...kept, nextChapters[0]]))
          : kept;
      });
    }
    onShowToast(
      'info',
      `Đã chuyển sang phiên bản v${nextDoc.versionNumber || 1}`,
      `Giáo trình "${nextDoc.name}" đã được cập nhật tại chỗ.`
    );
  };

  const handleToggleSelectBook = (bookId: string) => {
    setSelectedBooks((prev) => {
      let next: string[];
      if (prev.includes(bookId)) {
        next = prev.filter((id) => id !== bookId);
        if (next.length === 0) {
          next = [bookId];
        }
      } else {
        next = [...prev, bookId];
      }
      persistSelectedBooks(next, focusedBookId && next.includes(focusedBookId) ? focusedBookId : next[0]);
      return next;
    });
  };

  useEffect(() => {
    if (selectedBooks.length === 0) {
      setSelectedChapters([]);
      return;
    }

    const resolveMatchingChapter = (target: string, available: string[]): string | null => {
      if (available.includes(target)) return target;
      const lower = target.trim().toLowerCase();
      if (!lower) return null;
      return (
        available.find((av) => {
          const avLower = av.toLowerCase();
          return avLower.includes(lower) || lower.includes(avLower);
        }) || null
      );
    };

    const allAvailable = selectedBooks.flatMap(
      (bId) => chaptersByDocument[bId] || FALLBACK_CHAPTERS[bId] || []
    );
    if (allAvailable.length > 0) {
      setSelectedChapters((prev) => {
        const resolved = prev
          .map((c) => resolveMatchingChapter(c, allAvailable))
          .filter((c): c is string => Boolean(c));
        const uniqueResolved = Array.from(new Set(resolved));
        return uniqueResolved.length > 0 ? uniqueResolved : [allAvailable[0]];
      });
    }

    selectedBooks.forEach((bId) => {
      if (chaptersByDocument[bId]?.length) return;

      if (FALLBACK_CHAPTERS[bId]) {
        setChaptersByDocument((prev) => ({ ...prev, [bId]: FALLBACK_CHAPTERS[bId] }));
        return;
      }

      const loadChapters = async () => {
        try {
          let res = await apiClient.fetch(`${API_BASE}/documents/documents/${bId}`);
          if (!res.ok) {
            res = await apiClient.fetch(`${API_BASE}/documents/${bId}`);
          }
          if (!res.ok) {
            throw new Error(await parseErrorMessage(res));
          }
          const detail = await res.json();
          const rawChapters = Array.isArray(detail?.chapters) ? detail.chapters.filter(Boolean) : [];
          const chapters = rawChapters.map((c: string) => normalizeVietnameseLegacyFont(c));
          const resolvedList = chapters.length > 0 ? chapters : ['Toàn bộ nội dung tài liệu'];
          setChaptersByDocument((prev) => {
            const next = { ...prev, [bId]: resolvedList };
            try {
              sessionStorage.setItem(chaptersCacheKey, JSON.stringify(next));
            } catch {}
            return next;
          });
          setSelectedChapters((prev) => {
            const matched = prev
              .map((c) => resolveMatchingChapter(c, resolvedList))
              .filter((c): c is string => Boolean(c));
            if (matched.length > 0) {
              return Array.from(new Set([...prev.filter((c) => !resolveMatchingChapter(c, resolvedList)), ...matched]));
            }
            return prev.length > 0 ? prev : [resolvedList[0]];
          });
        } catch {
          const defaultCh = ['Toàn bộ nội dung tài liệu'];
          setChaptersByDocument((prev) => ({ ...prev, [bId]: defaultCh }));
          setSelectedChapters((prev) => (prev.length > 0 ? prev : [...defaultCh]));
        }
      };

      void loadChapters();
    });
  }, [selectedBooks, API_BASE, chaptersByDocument]);

  const totalQuestions =
    bloomDistribution.nhanBiet +
    bloomDistribution.thongHieu +
    bloomDistribution.vanDung +
    bloomDistribution.phanTich;

  const applyPreset = (preset: GenerationPreset) => {
    setActivePreset(preset);
    setIsCustomBlueprint(false);
    if (preset === 'giuaKy') {
      setBloomDistribution({ nhanBiet: 8, thongHieu: 8, vanDung: 4, phanTich: 0 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Đề thi Giữa kỳ (20 câu): 40% Nhận biết, 40% Thông hiểu, 20% Vận dụng');
    } else if (preset === 'cuoiKy') {
      setBloomDistribution({ nhanBiet: 12, thongHieu: 16, vanDung: 8, phanTich: 4 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Đề thi Cuối kỳ (40 câu): 30% Nhận biết, 40% Thông hiểu, 20% Vận dụng, 10% Phân tích');
    } else if (preset === 'quiz15p') {
      setBloomDistribution({ nhanBiet: 7, thongHieu: 3, vanDung: 0, phanTich: 0 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Kiểm tra 15 phút (10 câu): 70% Nhận biết, 30% Thông hiểu');
    }
  };

  const handleToggleChapter = (ch: string) => {
    setSelectedChapters((prev) =>
      prev.includes(ch) ? prev.filter((c) => c !== ch) : [...prev, ch]
    );
  };

  const handleToggleChaptersBatch = (chapters: string[], selectAll: boolean) => {
    setSelectedChapters((prev) => {
      if (selectAll) {
        return Array.from(new Set([...prev, ...chapters]));
      }
      const removeSet = new Set(chapters);
      return prev.filter((c) => !removeSet.has(c));
    });
  };

  const handleSelectAllChapters = (selectAll: boolean) => {
    if (selectAll) {
      setSelectedChapters([...chaptersList]);
    } else {
      setSelectedChapters([]);
    }
  };

  const handleStartGenerate = async (quantaOverride?: any) => {
    const pendingCfg =
      pendingQuantaGenConfigRef.current && pendingQuantaGenConfigRef.current.expiresAt > Date.now()
        ? pendingQuantaGenConfigRef.current
        : null;
    pendingQuantaGenConfigRef.current = null;
    const overrideObj = quantaOverride && typeof quantaOverride === 'object' ? quantaOverride : null;
    const effBookId = String(overrideObj?.bookId || pendingCfg?.bookId || selectedBook || '').trim();
    const effBookIds = effBookId
      ? [effBookId, ...selectedBooks.filter((b) => b !== effBookId)]
      : selectedBooks;
    const overrideNormCounts = overrideObj
      ? normalizeExamGenerateConfig({
          questionCount: overrideObj.questionCount,
          mcqCount: overrideObj.mcqCount,
          essayCount: overrideObj.essayCount,
          trueFalseCount: overrideObj.trueFalseCount,
          shortAnswerCount: overrideObj.shortAnswerCount,
          matchingCount: overrideObj.matchingCount,
          sections: overrideObj.sections,
          bloomRatio: overrideObj.bloomRatio,
          staleCustomBlueprintTotal: isCustomBlueprint
            ? (blueprint.sections || []).reduce((acc, s) => acc + Number(s?.totalQuestions || 0), 0)
            : 0,
        })
      : null;
    const rawBloomIn: BloomDistribution =
      overrideObj?.bloomDistribution ||
      pendingCfg?.bloomDistribution ||
      (overrideNormCounts?.hasExplicitCount ? overrideNormCounts.bloomDistribution : bloomDistribution);
    const rawBloomSum =
      (rawBloomIn.nhanBiet || 0) +
      (rawBloomIn.thongHieu || 0) +
      (rawBloomIn.vanDung || 0) +
      (rawBloomIn.phanTich || 0);
    const shouldAppend = Boolean(overrideObj?.appendMode);
    const effBloomRatioPct: BloomRatioPct = (() => {
      const rIn = overrideObj?.bloomRatio;
      if (rIn && typeof rIn === 'object') {
        const k = Number(rIn.nhanBiet ?? rIn.know ?? 0);
        const u = Number(rIn.thongHieu ?? rIn.understand ?? 0);
        const a = Number(rIn.vanDung ?? rIn.apply ?? 0);
        const z = Number(rIn.phanTich ?? rIn.analyze ?? 0);
        if (k + u + a + z > 0) {
          return { nhanBiet: k, thongHieu: u, vanDung: a, phanTich: z };
        }
      }
      if (rawBloomSum > 0) {
        const nb = Math.round(((rawBloomIn.nhanBiet || 0) * 100) / rawBloomSum);
        const th = Math.round(((rawBloomIn.thongHieu || 0) * 100) / rawBloomSum);
        const vd = Math.round(((rawBloomIn.vanDung || 0) * 100) / rawBloomSum);
        const pt = Math.max(0, 100 - nb - th - vd);
        return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt };
      }
      return defaultBloomRatio;
    })();
    const effOverrideSpec =
      overrideObj && overrideNormCounts?.hasExplicitCount
        ? { ...overrideObj, mcqCount: overrideNormCounts.mcqCount, questionCount: overrideNormCounts.questionCount }
        : overrideObj;
    const effBlueprint =
      overrideObj?.blueprint ||
      pendingCfg?.blueprint ||
      buildCustomBlueprintFromSpec(
        effOverrideSpec,
        blueprint,
        effBloomRatioPct,
        Number(overrideNormCounts?.hasExplicitCount ? overrideNormCounts.questionCount : rawBloomSum || 0)
      ) ||
      (!overrideNormCounts?.shouldOverrideStaleBlueprint && isCustomBlueprint
        ? { ...blueprint, defaultBloomRatio: effBloomRatioPct }
        : undefined);
    if (overrideNormCounts?.hasExplicitCount && overrideNormCounts.shouldOverrideStaleBlueprint) {
      setIsCustomBlueprint(Boolean(effBlueprint?.isCustom));
      setBloomDistribution(rawBloomIn);
    }
    const bpSectionTotal =
      effBlueprint && Array.isArray(effBlueprint.sections)
        ? effBlueprint.sections.reduce((acc: number, s: any) => acc + Number(s?.totalQuestions || 0), 0)
        : 0;
    const effBloom: BloomDistribution =
      rawBloomSum > 0
        ? rawBloomIn
        : bpSectionTotal > 0
        ? (() => {
            const r = effBlueprint?.defaultBloomRatio || defaultBloomRatio;
            const sum = (r.nhanBiet || 0) + (r.thongHieu || 0) + (r.vanDung || 0) + (r.phanTich || 0) || 100;
            const nb = Math.round((bpSectionTotal * (r.nhanBiet || 0)) / sum);
            const th = Math.round((bpSectionTotal * (r.thongHieu || 0)) / sum);
            const vd = Math.round((bpSectionTotal * (r.vanDung || 0)) / sum);
            const pt = Math.max(0, bpSectionTotal - nb - th - vd);
            return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt };
          })()
        : rawBloomIn;
    const effTotal =
      (effBloom.nhanBiet || 0) +
      (effBloom.thongHieu || 0) +
      (effBloom.vanDung || 0) +
      (effBloom.phanTich || 0);
    const effPrompt = String(
      overrideObj?.pedagogicalPrompt ?? pendingCfg?.pedagogicalPrompt ?? pedagogicalPrompt ?? ''
    ).trim();

    if (effTotal === 0) {
      setGenerationError('Tổng số lượng câu hỏi trong ma trận phải lớn hơn 0.');
      onShowToast('warning', 'Chưa cấu hình ma trận Bloom', 'Tổng số lượng câu hỏi trong ma trận phải lớn hơn 0.');
      return;
    }

    const switchingToDifferentBook = Boolean(effBookId && selectedBook && effBookId !== selectedBook);
    let effChapters = switchingToDifferentBook
      ? [...(chaptersByDocument[effBookId] || [])]
      : [...selectedChapters];
    const overrideChap = String(overrideObj?.chapterTitle || pendingCfg?.chapter || '').trim();
    if (overrideChap && overrideChap !== 'Toàn bộ giáo trình') {
      effChapters = [overrideChap];
    }

    generationRunSeqRef.current += 1;
    setIsGenerating(true);
    setGenerationError(null);
    setGenerationProgress(12);
    setGenerationStep('Đang đọc hiểu và trích xuất nội dung từ giáo trình môn học...');

    if (effChapters.length === 0 && effBookId) {
      const cachedCh = chaptersByDocument[effBookId];
      if (cachedCh && cachedCh.length > 0) {
        effChapters = [...cachedCh];
      } else {
        try {
          let chRes = await apiClient.fetch(`${API_BASE}/documents/documents/${effBookId}`);
          if (!chRes.ok) chRes = await apiClient.fetch(`${API_BASE}/documents/${effBookId}`);
          if (chRes.ok) {
            const detail = await chRes.json();
            const rawChs = Array.isArray(detail?.chapters) ? detail.chapters.filter(Boolean) : [];
            const normChs = rawChs.map((c: string) => normalizeVietnameseLegacyFont(c));
            const resolvedList = normChs.length > 0 ? normChs : ['Toàn bộ nội dung tài liệu'];
            setChaptersByDocument((prev) => ({ ...prev, [effBookId]: resolvedList }));
            effChapters = [...resolvedList];
          } else {
            effChapters = ['Toàn bộ nội dung tài liệu'];
          }
        } catch {
          effChapters = ['Toàn bộ nội dung tài liệu'];
        }
      }
      setSelectedChapters(effChapters);
    }

    if (effChapters.length === 0) {
      setIsGenerating(false);
      setGenerationError('Chưa chọn chương mục để sinh câu hỏi.');
      onShowToast('warning', 'Chưa chọn chương mục', 'Vui lòng chọn ít nhất 1 chương giáo trình để sinh câu hỏi.');
      return;
    }

    const matchedOverrideDoc = [...documents, ...myDocuments, ...sharedDocuments].find((d) => d.id === effBookId);
    const bookName =
      matchedOverrideDoc?.name ||
      overrideObj?.bookName ||
      pendingCfg?.bookName ||
      selectedDocument?.name ||
      'Tài liệu đã chọn';
    const defaultChapter = effChapters[0] || 'Chương tổng hợp';

    const controller = new AbortController();
    abortReasonRef.current = null;
    activeAbortRef.current = controller;
    const timeoutId = setTimeout(() => {
      abortReasonRef.current = 'timeout';
      controller.abort('timeout');
    }, 300000);

    const progressTimer = setInterval(() => {
      setGenerationProgress((prev) => {
        if (prev < 30) return prev + 4;
        if (prev < 65) return prev + 2;
        if (prev < 88) return prev + 1;
        if (prev < 95) return prev + 0.5;
        return prev;
      });
    }, 1200);

    const stepTimer2 = setTimeout(() => {
      setGenerationStep('Mô hình Quanta AI đang tổng hợp kiến thức và sinh câu hỏi theo Thang đo Bloom...');
    }, 2500);

    const stepTimer3 = setTimeout(() => {
      setGenerationStep('Kiểm tra minh chứng trích dẫn và đối soát phương án trả lời...');
    }, 8000);
    activeTimersRef.current = { timeoutId, progressTimer, stepTimer2, stepTimer3 };

    try {
      const effDomain = String(overrideObj?.domain || pendingCfg?.domain || selectedDomain || 'auto').trim();

      const payload = {
        documentId: effBookId,
        document_id: effBookId,
        documentIds: effBookIds.length > 0 ? effBookIds : [effBookId],
        document_ids: effBookIds.length > 0 ? effBookIds : [effBookId],
        document_name: bookName,
        documentName: bookName,
        chapters: effChapters,
        bloomMatrix: effBloom,
        bloom_matrix: effBloom,
        pedagogicalPrompt: effPrompt,
        pedagogical_prompt: effPrompt,
        domain: effDomain || 'auto',
        blueprint: effBlueprint,
      };

      const token = localStorage.getItem('quizgen_auth_token');
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
      };
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const genCmdRes = await runCommand('exam.generate', {
        mode: 'api',
        action: 'generate_api',
        payload,
        headers,
        signal: controller.signal,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (!genCmdRes.ok) {
        if (genCmdRes.data?.isAborted || genCmdRes.status === 'aborted') {
          throw new DOMException('Aborted', 'AbortError');
        }
        if (genCmdRes.status === 'network_error') {
          throw new TypeError(genCmdRes.error || 'Failed to fetch');
        }
        clearTimeout(timeoutId);
        clearInterval(progressTimer);
        clearTimeout(stepTimer2);
        clearTimeout(stepTimer3);
        const httpStatus = Number(genCmdRes.data?.httpStatus || 500);
        const errorData = genCmdRes.data?.errorBody;
        let errorDetail = '';
        let errorTip = '';
        let errorCode = '';
        if (errorData?.detail && typeof errorData.detail === 'object') {
          errorCode = String(errorData.detail.code || '');
          errorDetail = errorData.detail.message || '';
          errorTip = errorData.detail.tip || '';
        } else if (errorData) {
          errorDetail = errorData.detail || errorData.message || '';
        } else {
          errorDetail = genCmdRes.data?.errorText || genCmdRes.error || '';
        }

        if (httpStatus === 429) {
          const err = new Error(
            errorTip
              ? `${errorDetail} (${errorTip})`
              : errorDetail ||
                  'Đã vượt quá hạn mức gọi AI (Rate limit hoặc hết hạn mức Token gói). Vui lòng nâng cấp gói hoặc liên hệ Quản trị viên.'
          ) as Error & { isQuotaExceeded?: boolean };
          err.isQuotaExceeded = errorCode === 'TOKEN_QUOTA_EXCEEDED';
          throw err;
        } else if (httpStatus === 401 || httpStatus === 403) {
          throw new Error(
            errorDetail || 'Phiên làm việc hết hạn hoặc không có quyền truy cập AI Service. Vui lòng đăng nhập lại.'
          );
        } else if (httpStatus === 503) {
          throw new Error(
            errorDetail || 'AI Service hoặc API Gateway hiện đang bận / ngoại tuyến. Vui lòng thử lại sau.'
          );
        } else {
          throw new Error(errorDetail || `AI Service báo lỗi (Mã phản hồi HTTP ${httpStatus})`);
        }
      }

      let data = genCmdRes.data?.payload;
      if (data?.jobId && data?.status === 'processing' && !Array.isArray(data?.questions)) {
        const jobId = String(data.jobId);
        activeJobIdRef.current = jobId;
        try {
          sessionStorage.setItem(activeJobStorageKey, JSON.stringify({ jobId, bookName, totalQuestions: effTotal }));
        } catch {}
        setResumableJob({ jobId, bookName, totalQuestions: effTotal });
        const pollStartedAt = Date.now();
        while (true) {
          if (controller.signal.aborted) {
            throw new DOMException('Aborted', 'AbortError');
          }
          if (Date.now() - pollStartedAt > 295000) {
            throw new Error('Quá thời gian chờ sinh đề AI (300 giây). Vui lòng thử giảm số lượng câu mỗi đợt.');
          }
          await new Promise<void>((resolve, reject) => {
            if (controller.signal.aborted) {
              reject(new DOMException('Aborted', 'AbortError'));
              return;
            }
            const onAbort = () => {
              clearTimeout(sleepId);
              reject(new DOMException('Aborted', 'AbortError'));
            };
            const sleepId = setTimeout(() => {
              controller.signal.removeEventListener('abort', onAbort);
              resolve();
            }, 2500);
            controller.signal.addEventListener('abort', onAbort, { once: true });
          });
          const jobRes = await apiClient.fetch(`${API_BASE}/ai/jobs/${encodeURIComponent(jobId)}`, {
            method: 'GET',
            headers: { 'X-Quanta-Silent': '1' },
            signal: controller.signal,
          });
          if (!jobRes.ok) {
            if (jobRes.status >= 400 && jobRes.status < 500) {
              throw new Error(`Không thể theo dõi tiến trình sinh đề (HTTP ${jobRes.status}).`);
            }
            continue;
          }
          const jobData = await jobRes.json();
          if (jobData?.status === 'cancelled') {
            abortReasonRef.current = 'user_cancelled';
            throw new DOMException('Aborted', 'AbortError');
          }
          if (jobData?.status === 'completed') {
            if (jobData?.result) {
              data = jobData.result;
              break;
            }
            const qRes = await apiClient.fetch(`${API_BASE}/ai/jobs/${encodeURIComponent(jobId)}/questions`, {
              method: 'GET',
              headers: { 'X-Quanta-Silent': '1' },
              signal: controller.signal,
            });
            if (qRes.ok) {
              const qJson = await qRes.json();
              if (Array.isArray(qJson?.questions)) {
                data = { success: true, jobId, questions: qJson.questions, totalGenerated: qJson.questions.length };
                break;
              }
            }
            throw new Error('Tác vụ sinh đề hoàn tất nhưng không tìm thấy dữ liệu câu hỏi.');
          }
          if (jobData?.status === 'failed') {
            const errMsg =
              typeof jobData?.errorMessage === 'object'
                ? jobData.errorMessage?.message || JSON.stringify(jobData.errorMessage)
                : jobData?.errorMessage || 'Lỗi khi sinh câu hỏi AI.';
            throw new Error(errMsg);
          }
        }
      }

      clearActiveGenTimers();
      activeJobIdRef.current = null;
      activeAbortRef.current = null;
      try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
      setResumableJob(null);

      setGenerationProgress(98);
      setGenerationStep('Hoàn tất! Đang chuyển dữ liệu câu hỏi sang Không gian Kiểm duyệt...');
      const rawQuestions: any[] = Array.isArray(data)
        ? data
        : Array.isArray(data?.questions)
        ? data.questions
        : [];

      if (rawQuestions.length === 0) {
        throw new Error('Mô hình Gemini không trả về câu hỏi nào phù hợp với ngữ cảnh đã chọn.');
      }

      // [SỬA LỖI LỆCH SỐ LƯỢNG]: Đảm bảo số lượng câu hỏi nhận được khớp với ma trận Bloom yêu cầu (ví dụ 80 câu),
      // chỉ ưu tiên Blueprint nếu người dùng đã chủ động tùy biến đề thi đa phần trong modal hoặc từ Quanta
      const bloomTotal =
        (effBloom.nhanBiet || 0) +
        (effBloom.thongHieu || 0) +
        (effBloom.vanDung || 0) +
        (effBloom.phanTich || 0);

      const effIsCustomBlueprint = Boolean(
        effBlueprint?.isCustom || (isCustomBlueprint && !overrideNormCounts?.shouldOverrideStaleBlueprint)
      );
      const blueprintTotal =
        effBlueprint && effBlueprint.sections && effBlueprint.sections.length > 0
          ? effBlueprint.sections.reduce((acc: number, s: any) => acc + (s.totalQuestions || 0), 0)
          : 0;

      const expectedTotalQuestions =
        effIsCustomBlueprint && blueprintTotal > 0
          ? blueprintTotal
          : (bloomTotal > 0 ? bloomTotal : blueprintTotal);

      const trimmedRaw =
        expectedTotalQuestions > 0 && rawQuestions.length > expectedTotalQuestions
          ? rawQuestions.slice(0, expectedTotalQuestions)
          : rawQuestions;

      const rawMapped: Question[] = trimmedRaw.map((item, index) =>
        normalizeGeneratedQuestion(item, bookName, defaultChapter, index)
      );
      const mappedQuestions: Question[] = effIsCustomBlueprint
        ? partitionExamQuestions(rawMapped, effBlueprint?.examStandard || 'UNIVERSITY_ABCD').orderedQuestions
        : rawMapped;

      const countOutcome = evaluateGenerationCountOutcome(expectedTotalQuestions, mappedQuestions.length);

      try {
        const auditToStore =
          data?.generationAudit && typeof data.generationAudit === 'object'
            ? { ...data.generationAudit, ...(countOutcome.matched ? {} : { countMismatch: countOutcome }) }
            : !countOutcome.matched
            ? { countMismatch: countOutcome }
            : null;
        if (auditToStore) {
          sessionStorage.setItem('quizgen_last_gen_audit', JSON.stringify(auditToStore));
        } else {
          sessionStorage.removeItem('quizgen_last_gen_audit');
        }
        sessionStorage.setItem(
          'quizgen_last_gen_request',
          JSON.stringify({
            documentId: effBookId,
            documentIds: effBookIds.length > 0 ? effBookIds : [effBookId],
            documentName: bookName,
            chapters: effChapters,
            domain: data?.generationAudit?.effectiveDomain || effDomain || 'auto',
            pedagogicalPrompt: effPrompt.trim(),
            defaultChapter,
          })
        );
      } catch {}

      const resolvedBlueprint = effIsCustomBlueprint && effBlueprint
        ? { ...effBlueprint, defaultBloomRatio: effBlueprint.defaultBloomRatio || defaultBloomRatio }
        : undefined;
      const newRecord: GenerationHistoryRecord = {
        id: `gen-${Date.now()}`,
        jobId: data?.jobId,
        documentId: effBookId,
        documentName: bookName,
        chapters: [...effChapters],
        bloomDistribution: { ...effBloom },
        blueprint: resolvedBlueprint,
        isCustomBlueprint: effIsCustomBlueprint,
        domain: data?.generationAudit?.effectiveDomain || effDomain,
        pedagogicalPrompt: effPrompt.trim() || undefined,
        totalQuestions: mappedQuestions.length,
        questions: mappedQuestions,
        createdAt: new Date().toLocaleString('vi-VN'),
        status: 'success',
      };
      saveHistoryRecord(newRecord);
      try {
        const metaKey = `quizgen_active_exam_meta_${currentUser?.id || 'guest'}`;
        localStorage.setItem(
          metaKey,
          JSON.stringify({
            examTitle: effIsCustomBlueprint && effBlueprint?.title ? effBlueprint.title : 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN',
            subjectName: effIsCustomBlueprint && effBlueprint?.subject && effBlueprint.subject !== 'Môn học'
              ? effBlueprint.subject
              : bookName.replace(/\.[^/.]+$/, ''),
            examDuration: effIsCustomBlueprint && effBlueprint?.durationMinutes
              ? effBlueprint.durationMinutes
              : activePreset === 'quiz15p'
              ? 15
              : 60,
            examStandard: effIsCustomBlueprint ? (effBlueprint?.examStandard || 'UNIVERSITY_ABCD') : 'UNIVERSITY_ABCD',
            partNumberingMode: effIsCustomBlueprint ? (effBlueprint?.partNumberingMode || 'restart') : 'restart',
            includeOmrDefault: effIsCustomBlueprint && effBlueprint?.includeOmrDefault !== undefined
              ? effBlueprint.includeOmrDefault
              : effBlueprint?.examStandard !== 'GENERAL_PAPER',
          })
        );
      } catch {}

      setGenerationProgress(100);

      setTimeout(() => {
        setIsGenerating(false);
        const fbCnt = Number(data?.generationAudit?.fallbackCount || 0);
        const flagCnt = Number(data?.generationAudit?.criticFlaggedCount || 0);
        if (!countOutcome.matched) {
          onShowToast(
            'warning',
            `Số câu lệch yêu cầu (${countOutcome.actual}/${countOutcome.requested} câu)`,
            countOutcome.warningMessage
          );
        } else if (fbCnt > 0 || flagCnt > 0) {
          onShowToast(
            'warning',
            `Đã sinh ${mappedQuestions.length} câu — Có ${flagCnt} câu cần rà soát`,
            fbCnt > 0
              ? `Phát hiện ${fbCnt} câu mẫu Fallback và ${Math.max(0, flagCnt - fbCnt)} câu cần kiểm tra lại ở Bước 3.`
              : `AI Critic & Bộ kiểm tra độc lập gắn cờ ${flagCnt} câu nên xem kỹ ở Bước 3 trước khi xuất đề.`
          );
        } else {
          onShowToast(
            'success',
            'Sinh câu hỏi AI hoàn tất!',
            `Đã khởi tạo & kiểm tra xong ${mappedQuestions.length} câu hỏi từ Quanta AI. Đang chuyển sang Không gian Kiểm duyệt...`
          );
        }
        if (effBookId) {
          void runCommand('exam.generate', {
            action: 'increment_usage',
            documentId: effBookId,
            skipVisual: true,
            skipNavigate: true,
            silentSync: true,
          }).catch(() => {});
        }
        onGenerateSuccess(mappedQuestions, undefined, shouldAppend ? { append: true } : undefined);
        onNavigate('review');
      }, 500);
    } catch (err: any) {
      clearTimeout(timeoutId);
      clearInterval(progressTimer);
      clearTimeout(stepTimer2);
      clearTimeout(stepTimer3);

      const abortReason = abortReasonRef.current;
      const isCancelledAbort =
        abortReason === 'user_cancelled' ||
        abortReason === 'unmounted' ||
        (err?.name === 'AbortError' && abortReason !== 'timeout');

      if (isCancelledAbort) {
        clearActiveGenTimers();
        activeAbortRef.current = null;
        abortReasonRef.current = null;
        setIsGenerating(false);
        return;
      }

      let msg = '';
      const isNetworkErr =
        err.name === 'TypeError' ||
        err.message?.toLowerCase().includes('fetch') ||
        err.message?.toLowerCase().includes('network') ||
        err.message?.toLowerCase().includes('failed to fetch');

      if (err.name === 'AbortError' && abortReason === 'timeout') {
        msg = 'Yêu cầu sinh câu hỏi quá thời gian chờ (Timeout > 5 phút). Vui lòng thử lại với số lượng câu hỏi ít hơn hoặc kiểm tra kết nối mạng.';
      } else if (isNetworkErr) {
        msg = 'Không thể kết nối đến máy chủ AI Gateway. Vui lòng kiểm tra trạng thái mạng hoặc liên hệ quản trị viên.';
      } else {
        msg = err.message || 'Lỗi không xác định khi gọi AI Service.';
      }

      clearActiveGenTimers();
      activeAbortRef.current = null;
      abortReasonRef.current = null;
      setIsGenerating(false);
      // Đợt C3: Luôn hiển thị lỗi 429 TOKEN_QUOTA_EXCEEDED trong modal để giảng viên biết rõ nguyên nhân
      setGenerationError(msg);
      onShowToast(
        isNetworkErr ? 'warning' : 'error',
        isNetworkErr
          ? 'Backend AI Gateway đang ngoại tuyến'
          : err?.isQuotaExceeded
          ? 'Đã hết hạn mức Token AI'
          : 'Sinh câu hỏi AI thất bại',
        msg
      );
    }
  };

  // Bàn tay ảo Quanta: Điều khiển Ma trận Bloom & kích hoạt Sinh đề
  useQuantaAction(
    'SET_BLOOM_MATRIX',
    (payload) => {
      if (!payload || typeof payload !== 'object') return;
      setBloomDistribution((prev) => ({
        nhanBiet: typeof payload.nhanBiet === 'number' ? payload.nhanBiet : (typeof payload.remember === 'number' ? payload.remember : prev.nhanBiet),
        thongHieu: typeof payload.thongHieu === 'number' ? payload.thongHieu : (typeof payload.understand === 'number' ? payload.understand : prev.thongHieu),
        vanDung: typeof payload.vanDung === 'number' ? payload.vanDung : (typeof payload.apply === 'number' ? payload.apply : prev.vanDung),
        phanTich: typeof payload.phanTich === 'number' ? payload.phanTich : (typeof payload.analyze === 'number' ? payload.analyze : prev.phanTich),
      }));
      onShowToast('info', 'Quanta Bàn tay ảo', 'Đã cập nhật tỷ lệ ma trận Bloom theo yêu cầu.');
    },
    [onShowToast]
  );

  useQuantaAction(
    'TRIGGER_GENERATE',
    (payload) => {
      void handleStartGenerate(payload);
    },
    [selectedChapters, totalQuestions, selectedBook, selectedBooks, selectedDocument, bloomDistribution, pedagogicalPrompt, isCustomBlueprint, blueprint, chaptersByDocument]
  );

  useQuantaStateObserver(
    'step2_generate',
    () => ({
      selectedBook,
      selectedBookName: selectedDocument?.name || null,
      selectedBooksCount: selectedBooks?.length || (selectedBook ? 1 : 0),
      selectedChapters,
      bloomDistribution,
      totalQuestions,
      isGenerating,
      generationError,
      generationRunSeq: generationRunSeqRef.current,
    }),
    [selectedBook, selectedDocument, selectedBooks, selectedChapters, bloomDistribution, totalQuestions, isGenerating, generationError]
  );

  const handleUseFallbackQuestions = () => {
    setIsGenerating(false);
    setGenerationError(null);
    const bookName = selectedDocument?.name || 'Tài liệu đã chọn';
    const fallbackQuestions = generateDraftQuestions(bookName, selectedChapters, bloomDistribution, isCustomBlueprint ? blueprint : null);
    const newRecord: GenerationHistoryRecord = {
      id: `gen-fb-${Date.now()}`,
      documentId: selectedBook,
      documentName: bookName,
      chapters: [...selectedChapters],
      bloomDistribution: { ...bloomDistribution },
      totalQuestions: fallbackQuestions.length,
      questions: fallbackQuestions,
      createdAt: new Date().toLocaleString('vi-VN'),
      status: 'success',
    };
    saveHistoryRecord(newRecord);

    onShowToast(
      'info',
      'Đã nạp bộ câu hỏi dự phòng',
      `Đã chuyển sang Không gian Kiểm duyệt với ${fallbackQuestions.length} câu hỏi dự phòng theo cấu hình Bloom.`
    );
    onGenerateSuccess(fallbackQuestions);
    onNavigate('review');
  };

  return (
    <div className="flex-1 p-3.5 sm:p-6 md:p-8 overflow-y-auto space-y-4 sm:space-y-6 bg-[#f7f9fb] text-slate-800 relative">
      {/* AI Generation Processing Overlay */}
      <GenerationProgressModal
        isGenerating={isGenerating}
        generationError={generationError}
        generationStep={generationStep}
        generationProgress={generationProgress}
        totalQuestions={isCustomBlueprint ? blueprint.sections.reduce((acc, s) => acc + (s.totalQuestions || 0), 0) || totalQuestions : totalQuestions}
        onRetry={handleStartGenerate}
        onUseFallback={handleUseFallbackQuestions}
        onCancel={() => {
          const jid = activeJobIdRef.current || resumableJob?.jobId;
          abortReasonRef.current = 'user_cancelled';
          activeAbortRef.current?.abort('user_cancelled');
          clearActiveGenTimers();
          activeJobIdRef.current = null;
          setResumableJob(null);
          try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
          if (jid) {
            void apiClient.fetch(`${API_BASE}/ai/jobs/${encodeURIComponent(jid)}/cancel`, { method: 'POST' }).catch(() => {});
          }
          setIsGenerating(false);
          setGenerationError(null);
          onShowToast('info', 'Đã hủy sinh đề', 'Đã dừng theo dõi và gửi yêu cầu hủy tác vụ sinh câu hỏi.');
        }}
        onClose={() => {
          abortReasonRef.current = 'user_cancelled';
          activeAbortRef.current?.abort('user_cancelled');
          clearActiveGenTimers();
          setIsGenerating(false);
          setGenerationError(null);
        }}
      />

      {!isGenerating && resumableJob && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-2xl bg-teal-50 border border-teal-200 text-teal-900 text-xs">
          <span>
            Phát hiện tác vụ sinh đề đang xử lý dở cho <strong>{resumableJob.bookName}</strong> ({resumableJob.totalQuestions} câu).
          </span>
          <button
            type="button"
            data-testid="aigen-job-resume-btn"
            onClick={async () => {
              const jid = resumableJob.jobId;
              setIsGenerating(true);
              setGenerationError(null);
              setGenerationStep('Đang khôi phục tiến trình sinh đề...');
              setGenerationProgress(60);
              try {
                const res = await apiClient.fetch(`${API_BASE}/ai/jobs/${encodeURIComponent(jid)}`, { method: 'GET' });
                if (!res.ok) throw new Error(`Không tìm thấy tiến trình (HTTP ${res.status}).`);
                const jData = await res.json();
                if (jData?.status === 'completed') {
                  let qs = jData?.result?.questions || [];
                  if (!Array.isArray(qs) || qs.length === 0) {
                    const qRes = await apiClient.fetch(`${API_BASE}/ai/jobs/${encodeURIComponent(jid)}/questions`);
                    if (qRes.ok) qs = (await qRes.json())?.questions || [];
                  }
                  if (Array.isArray(qs) && qs.length > 0) {
                    try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
                    setResumableJob(null);
                    setIsGenerating(false);
                    onGenerateSuccess(qs);
                    onNavigate('review');
                    return;
                  }
                }
                if (jData?.status === 'failed' || jData?.status === 'cancelled') {
                  try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
                  setResumableJob(null);
                  setIsGenerating(false);
                  setGenerationError(jData?.errorMessage || 'Tác vụ đã kết thúc hoặc bị hủy.');
                  return;
                }
                setGenerationStep('Tác vụ vẫn đang xử lý trên máy chủ — bấm lại sau ít giây...');
                setIsGenerating(false);
              } catch (e: any) {
                setIsGenerating(false);
                onShowToast('error', 'Không thể khôi phục tiến trình', e?.message || 'Vui lòng thử lại.');
              }
            }}
            className="px-3 py-1.5 rounded-lg bg-[#008689] text-white font-bold hover:bg-[#006f72] transition-colors cursor-pointer"
          >
            Khôi phục tiến trình
          </button>
        </div>
      )}

      {/* Header with Mode Tabs: Cấu hình mới & Lịch sử sinh câu hỏi */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4 pb-3 sm:pb-4 border-b border-slate-200">
        <div>
          <div className="flex items-center gap-2 mb-1.5">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-[11px] font-extrabold uppercase tracking-wider bg-blue-50 text-blue-700 border border-blue-200 shadow-2xs">
              <Sparkles className="w-3.5 h-3.5 text-blue-600" />
              Bước 2/4 • Sinh Câu Hỏi AI (Bloom)
            </span>
          </div>
          <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">
            Sinh câu hỏi AI theo Ma trận Bloom
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Chọn giáo trình, cấu hình ma trận Bloom hoặc tra cứu lại lịch sử các đợt sinh câu hỏi AI.
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Main Tab Switcher */}
          <div className="flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200">
            <button
              data-testid="aigen-header-tab-generate-btn"
              onClick={() => setActiveMainTab('generate')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                activeMainTab === 'generate'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Cấu hình sinh mới</span>
            </button>

            <button
              data-testid="aigen-header-tab-history-btn"
              onClick={() => setActiveMainTab('history')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                activeMainTab === 'history'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <History className="w-3.5 h-3.5" />
              <span>Lịch sử sinh câu hỏi</span>
              {generationHistory.length > 0 && (
                <span className="ml-1 px-1.5 py-0.2 rounded-full text-[10px] font-extrabold bg-blue-800 text-white">
                  {generationHistory.length}
                </span>
              )}
            </button>
          </div>

          {activeMainTab === 'generate' && (
            <div className="flex items-center gap-1.5">
              {[
                { id: 'giuaKy' as const, label: 'Giữa kỳ (20 câu)' },
                { id: 'cuoiKy' as const, label: 'Cuối kỳ (40 câu)' },
                { id: 'quiz15p' as const, label: '15p (10 câu)' },
              ].map((preset) => (
                <button
                  data-testid={`aigen-header-preset-${preset.id.toLowerCase()}-btn`}
                  key={preset.id}
                  onClick={() => applyPreset(preset.id)}
                  className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold transition-all ${
                    activePreset === preset.id
                      ? 'bg-[#008689] text-white shadow-sm'
                      : 'bg-white border border-slate-200 text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Main Tab Content */}
      {activeMainTab === 'history' ? (
        <GenerationHistoryDrawer
          history={generationHistory.map((h) => {
            if (h.documentName && !h.documentName.startsWith('Tài liệu #')) return h;
            const matchedDoc = documents.find((d) => d.id === h.documentId);
            return matchedDoc ? { ...h, documentName: matchedDoc.name } : h;
          })}
          onRestoreConfig={(record) => {
            setSelectedBook(record.documentId);
            setSelectedChapters(record.chapters);
            setBloomDistribution(record.bloomDistribution);
            setPedagogicalPrompt(record.pedagogicalPrompt || '');
            setSelectedDomain(record.domain || 'auto');
            if (record.blueprint && record.isCustomBlueprint) {
              setBlueprint(record.blueprint);
              setIsCustomBlueprint(true);
            } else {
              setIsCustomBlueprint(false);
            }
            setActiveMainTab('generate');
            onShowToast('info', 'Đã tải cấu hình', `Đã áp dụng cấu hình sinh câu hỏi từ ${record.documentName}.`);
          }}
          onApplyQuestions={(questions) => {
            onGenerateSuccess(questions);
            onShowToast(
              'success',
              'Đã nạp bộ câu hỏi',
              `Đã nạp ${questions.length} câu hỏi vào Không gian Kiểm duyệt.`
            );
            onNavigate('review');
          }}
          onOpenInStudio={(questions) => {
            onGenerateSuccess(questions);
            onShowToast(
              'success',
              'Đã mở Studio Đề thi (Bước 4)',
              `Đã nạp thẳng ${questions.length} câu hỏi vào Studio tùy biến & xuất bản.`
            );
            onNavigate('bank');
          }}
          onAssignToStudyGroup={(record) => setAssignHistoryRecord(record)}
          onDeleteRecord={deleteHistoryRecord}
          onNavigateToGenerate={() => setActiveMainTab('generate')}
        />
      ) : (
        <GenerationConfigPanel
          selectedBook={selectedBook}
          selectedBooks={selectedBooks}
          focusedBookId={focusedBookId || selectedBook}
          onFocusBook={(bId) => setFocusedBookId(bId)}
          onSwitchBookVersion={handleSwitchBookVersion}
          resolvedDocsById={resolvedDocsById}
          chaptersGroupedByDocument={chaptersGroupedByDocument}
          onRemoveBook={(bId) => {
            const removedChapters = new Set(chaptersByDocument[bId] || []);
            const remainingBooks = selectedBooks.filter((id) => id !== bId);
            const stillUsedChapters = new Set(
              remainingBooks.flatMap((id) => chaptersByDocument[id] || [])
            );
            const nextFocused = focusedBookId === bId ? (remainingBooks[0] || '') : focusedBookId;
            setSelectedBooks(remainingBooks);
            setFocusedBookId(nextFocused);
            persistSelectedBooks(remainingBooks, nextFocused);
            setSelectedChapters((prev) =>
              prev.filter((ch) => !removedChapters.has(ch) || stillUsedChapters.has(ch))
            );
          }}
          subscriptionInfo={subscriptionInfo}
          selectedDocument={selectedDocument}
          isLoadingDocuments={isLoadingDocuments}
          sharedDocuments={sharedDocuments}
          myDocuments={myDocuments}
          chaptersList={chaptersList}
          filteredChapters={filteredChapters}
          selectedChapters={selectedChapters}
          chapterSearchQuery={chapterSearchQuery}
          onChapterSearchChange={setChapterSearchQuery}
          onToggleChapter={handleToggleChapter}
          onToggleChaptersBatch={handleToggleChaptersBatch}
          onSelectAllChapters={handleSelectAllChapters}
          onOpenLibraryModal={(tab) => {
            setLibraryModalTab(tab);
            setIsLibraryModalOpen(true);
          }}
          onNavigateUpload={() => onNavigate('upload')}
          onViewOriginalDocument={handleViewOriginalDocument}
          bloomDistribution={bloomDistribution}
          onBloomDistributionChange={setBloomDistribution}
          totalQuestions={totalQuestions}
          pedagogicalPrompt={pedagogicalPrompt}
          onPedagogicalPromptChange={setPedagogicalPrompt}
          domain={selectedDomain}
          onDomainChange={setSelectedDomain}
          preflightStats={preflightStats}
          isGenerating={isGenerating}
          onStartGenerate={handleStartGenerate}
          blueprint={blueprint}
          isCustomBlueprint={isCustomBlueprint}
          defaultBloomRatio={defaultBloomRatio}
          onDefaultBloomRatioChange={setDefaultBloomRatio}
          onSelectBlueprintMode={(useBp) => {
            setIsCustomBlueprint(useBp);
          }}
          onResetBlueprint={() => {
            setIsCustomBlueprint(false);
            onShowToast('info', 'Đã quay về chế độ Ma trận Bloom', 'Hệ thống sẽ sinh câu hỏi theo tỷ lệ 4 mức Bloom.');
          }}
          onOpenBlueprintModal={() => setIsBlueprintModalOpen(true)}
        />
      )}

      {/* Multi-part Exam Blueprint Modal */}
      <ExamBlueprintModal
        isOpen={isBlueprintModalOpen}
        onClose={() => setIsBlueprintModalOpen(false)}
        blueprint={blueprint}
        defaultBloomRatio={defaultBloomRatio}
        onSaveBlueprint={(newBp) => {
          setBlueprint({ ...newBp, isCustom: true, defaultBloomRatio });
          setIsCustomBlueprint(true);
          const totalQ = newBp.sections.reduce((acc, s) => acc + (s.totalQuestions || 0), 0);
          onShowToast(
            'success',
            'Đã cập nhật cấu trúc đề',
            `Đề thi cấu hình ${newBp.sections.length} phần thi với ${totalQ} câu hỏi (áp dụng tỷ lệ Bloom đã thiết lập).`
          );
        }}
      />

      {/* Unified Textbook Picker Modal */}
      <TextbookLibraryModal
        isOpen={isLibraryModalOpen}
        onClose={() => setIsLibraryModalOpen(false)}
        libraryModalTab={libraryModalTab}
        onTabChange={setLibraryModalTab}
        librarySearchQuery={librarySearchQuery}
        onSearchChange={setLibrarySearchQuery}
        myDocuments={myDocuments}
        sharedDocuments={sharedDocuments}
        selectedBook={selectedBook}
        selectedBooks={selectedBooks}
        onSelectBook={handleSelectBook}
        onNavigateUpload={() => {
          setIsLibraryModalOpen(false);
          onNavigate('upload');
        }}
      />

      {/* Universal Document Preview Modal (Xem tập gốc) */}
      {previewDocumentFile && (
        <DocumentPreviewModal
          isOpen={Boolean(previewDocumentFile)}
          fileUrl={previewDocumentFile.url}
          fileName={previewDocumentFile.name}
          fileSize={previewDocumentFile.size}
          fileType={previewDocumentFile.type}
          onClose={() => setPreviewDocumentFile(null)}
          onDownload={() => {
            void downloadFileSafely(previewDocumentFile.name, previewDocumentFile.url, onShowToast);
          }}
        />
      )}

      <AssignToStudyGroupModal
        isOpen={Boolean(assignHistoryRecord)}
        onClose={() => setAssignHistoryRecord(null)}
        currentUser={currentUser ?? null}
        questions={assignHistoryRecord?.questions || []}
        defaultTitle={assignHistoryRecord?.documentName ? `Đề ôn tập - ${assignHistoryRecord.documentName}` : 'Bài kiểm tra ôn tập'}
        onShowToast={onShowToast}
      />
    </div>
  );
};
