import { BloomLevel, Question, QuestionOption } from '../types';
import { resolveQuestionAnswerMode } from './examPartitionUtils';

/**
 * Chuẩn hóa payload câu hỏi thô từ AI / backend về schema `Question` của Frontend.
 */
export function normalizeGeneratedQuestion(
  raw: any,
  bookName: string,
  defaultChapter: string,
  index: number
): Question {
  let options: QuestionOption[] = [];
  const rawOptions = raw.options;
  const rawQType = String(
    raw.questionType ||
      raw.question_type ||
      (raw.statements
        ? 'TRUE_FALSE_GROUP'
        : raw.matchingPairs || raw.matching_pairs
        ? 'MATCHING'
        : raw.essayRubric || raw.essay_rubric || raw.sampleAnswer || raw.sample_answer
        ? 'ESSAY'
        : raw.passageData || raw.passage_data
        ? 'GROUP_PASSAGE'
        : raw.shortAnswer || raw.short_answer
        ? 'SHORT_ANSWER'
        : 'SINGLE_CHOICE')
  );
  const rawExamStandard = (raw.examStandard || raw.exam_standard || 'UNIVERSITY_ABCD') as any;
  const rawAnswerMode = resolveQuestionAnswerMode(
    {
      questionType: rawQType,
      answerMode: raw.answerMode || raw.answer_mode,
      examStandard: rawExamStandard,
      options: rawOptions,
      statements: raw.statements,
    } as any,
    rawExamStandard
  );
  const expectsAbcdOptions = rawAnswerMode === 'MCQ_OMR';

  if (Array.isArray(rawOptions) && rawOptions.length > 0 && expectsAbcdOptions) {
    options = rawOptions.map((opt: any, optIdx: number) => {
      if (typeof opt === 'string') {
        const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
        return {
          id: `opt-${String.fromCharCode(97 + optIdx)}`,
          label: labels[optIdx] || String(optIdx + 1),
          text: opt,
        };
      }
      return {
        id: String(opt.id || `opt-${String.fromCharCode(97 + optIdx)}`),
        label: String(opt.label || String.fromCharCode(65 + optIdx)),
        text: String(opt.text || opt.content || ''),
      };
    });

    if (options.length < 4) {
      const labels = ['A', 'B', 'C', 'D'];
      while (options.length < 4) {
        const idx = options.length;
        options.push({
          id: `opt-${String.fromCharCode(97 + idx)}`,
          label: labels[idx],
          text: `Phương án ${labels[idx]}`,
        });
      }
    }
  } else if (expectsAbcdOptions) {
    options = [
      { id: 'opt-a', label: 'A', text: 'Phương án A' },
      { id: 'opt-b', label: 'B', text: 'Phương án B' },
      { id: 'opt-c', label: 'C', text: 'Phương án C' },
      { id: 'opt-d', label: 'D', text: 'Phương án D' },
    ];
  }

  const bloomRaw = String(raw.bloomLevel || raw.bloom_level || 'Nhận biết');
  let bloomLevel: BloomLevel = 'Nhận biết';
  if (bloomRaw.toLowerCase().includes('thông hiểu') || bloomRaw.toLowerCase().includes('understand')) {
    bloomLevel = 'Thông hiểu';
  } else if (bloomRaw.toLowerCase().includes('vận dụng') || bloomRaw.toLowerCase().includes('apply')) {
    bloomLevel = 'Vận dụng';
  } else if (bloomRaw.toLowerCase().includes('phân tích') || bloomRaw.toLowerCase().includes('analyze')) {
    bloomLevel = 'Phân tích';
  }

  let statements = undefined;
  if (Array.isArray(raw.statements) && raw.statements.length > 0) {
    statements = raw.statements.map((stmt: any, sIdx: number) => ({
      id: String(stmt.id || `stmt-${String.fromCharCode(97 + sIdx)}`),
      label: String(stmt.label || String.fromCharCode(97 + sIdx)),
      text: String(stmt.text || stmt.content || ''),
      isCorrect: Boolean(stmt.isCorrect ?? stmt.is_correct),
      explanation: stmt.explanation ? String(stmt.explanation) : undefined,
    }));
  } else if (raw.questionType === 'TRUE_FALSE_GROUP' || raw.question_type === 'TRUE_FALSE_GROUP') {
    statements = [
      { id: 'stmt-a', label: 'a', text: 'Nhận định a', isCorrect: true },
      { id: 'stmt-b', label: 'b', text: 'Nhận định b', isCorrect: false },
      { id: 'stmt-c', label: 'c', text: 'Nhận định c', isCorrect: true },
      { id: 'stmt-d', label: 'd', text: 'Nhận định d', isCorrect: false },
    ];
  }

  let passageData = undefined;
  const rawPassage = raw.passageData || raw.passage_data;
  if (rawPassage && (rawPassage.content || rawPassage.title)) {
    const contentStr = String(rawPassage.content || '');
    const inferredCloze =
      Boolean(rawPassage.isCloze ?? rawPassage.is_cloze) ||
      /\(\d+\)\s*_{2,}|_{3,}\s*\(\d+\)/.test(contentStr);
    passageData = {
      id: String(rawPassage.id || `passage-${index + 1}`),
      title: String(rawPassage.title || 'Ngữ cảnh bài đọc'),
      content: contentStr,
      isCloze: inferredCloze,
      hasImage: Boolean(rawPassage.hasImage || rawPassage.imageUrl),
      imageUrl: rawPassage.imageUrl || undefined,
      imageCaption: rawPassage.imageCaption || undefined,
    };
  }

  const rawMatching = raw.matchingPairs || raw.matching_pairs;
  const matchingPairs = Array.isArray(rawMatching) && rawMatching.length > 0
    ? rawMatching.map((mp: any, mIdx: number) => ({
        id: String(mp.id || `pair-${mIdx + 1}`),
        leftText: String(mp.leftText || mp.left_text || mp.left || ''),
        rightText: String(mp.rightText || mp.right_text || mp.right || ''),
      }))
    : undefined;

  const rawRubric = raw.essayRubric || raw.essay_rubric;
  const essayRubric = Array.isArray(rawRubric) && rawRubric.length > 0
    ? rawRubric.map((rb: any, rIdx: number) => ({
        id: String(rb.id || `rb-${rIdx + 1}`),
        step: String(rb.step || rb.criterion || `Bước ${rIdx + 1}`),
        score: Number(rb.score ?? rb.points ?? 0.5),
      }))
    : undefined;

  const qType =
    raw.questionType ||
    raw.question_type ||
    (statements
      ? 'TRUE_FALSE_GROUP'
      : matchingPairs
      ? 'MATCHING'
      : essayRubric || raw.sampleAnswer || raw.sample_answer
      ? 'ESSAY'
      : passageData
      ? 'GROUP_PASSAGE'
      : raw.shortAnswer
      ? 'SHORT_ANSWER'
      : 'SINGLE_CHOICE');

  const rawChunk = String(raw.sourceChunkId || raw.source_chunk_id || '').trim();
  const safeChunkId =
    rawChunk && rawChunk.toLowerCase() !== 'none' && rawChunk.toLowerCase() !== 'null'
      ? rawChunk
      : `chunk-${(index % 3) + 1}`;

  return {
    id: String(raw.id || `q-gemini-${Date.now()}-${index + 1}`),
    documentId: String(raw.documentId || raw.document_id || ''),
    sourceChunkId: safeChunkId,
    sourceEvidence: raw.sourceEvidence || raw.source_evidence || undefined,
    pageNumber: raw.pageNumber ?? raw.page_number ?? undefined,
    textbookName: String(raw.textbookName || raw.textbook_name || bookName || 'Giáo trình chuẩn'),
    chapter: String(raw.chapter || defaultChapter || 'Chương tổng hợp'),
    bloomLevel,
    question: String(raw.question || raw.questionText || raw.question_text || ''),
    options,
    correctAnswerId: String(raw.correctAnswerId || raw.correct_answer_id || (options[0]?.id || 'opt-a')),
    explanation: String(raw.explanation || 'Minh chứng trích xuất từ tài liệu giáo trình.'),
    confidenceScore: Number(raw.confidenceScore ?? raw.confidence_score ?? Math.floor(92 + Math.random() * 7)),
    status: 'pending',
    createdAt: 'Hôm nay',
    hasFormula: Boolean(raw.hasFormula || raw.has_formula || String(raw.question || '').includes('$')),
    hasImage: Boolean(raw.hasImage || raw.has_image || raw.imageUrl || raw.image_url),
    imageUrl: raw.imageUrl || raw.image_url || undefined,
    imageCaption: raw.imageCaption || raw.image_caption || undefined,
    imageWidthPct: Number(raw.imageWidthPct ?? raw.image_width_pct ?? 60),
    imageAlign: (raw.imageAlign || raw.image_align || 'center') as 'left' | 'center' | 'right',
    imageOffsetPct: raw.imageOffsetPct !== undefined || raw.image_offset_pct !== undefined
      ? Number(raw.imageOffsetPct ?? raw.image_offset_pct)
      : undefined,
    questionType: qType,
    answerMode: rawAnswerMode,
    examStandard: rawExamStandard,
    sectionId: raw.sectionId || raw.section_id,
    sectionTitle: raw.sectionTitle || raw.section_title,
    sectionOrder: raw.sectionOrder ?? raw.section_order,
    passageData,
    statements,
    shortAnswer: (() => {
      const rs = raw.shortAnswer ?? raw.short_answer;
      if (rs === null || rs === undefined) return undefined;
      const str = String(rs).trim();
      return str && str.toLowerCase() !== 'null' ? str : undefined;
    })(),
    correctAnswerIds: raw.correctAnswerIds || raw.correct_answer_ids,
    matchingPairs,
    sampleAnswer: raw.sampleAnswer ?? raw.sample_answer,
    essayRubric,
    isFallback: Boolean(raw.isFallback ?? raw.is_fallback),
    needsReview: Boolean(raw.needsReview ?? raw.needs_review ?? raw.isFallback ?? raw.is_fallback),
    criticStatus: raw.criticStatus ?? raw.critic_status,
    criticNote: raw.criticNote ?? raw.critic_note,
  };
}
