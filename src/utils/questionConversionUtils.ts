import { Question, QuestionOption } from '../types';
import { AnswerMode, QuestionType } from '../types/examBlueprint';

export interface QuestionTypeOptionItem {
  value: QuestionType;
  label: string;
  shortLabel: string;
  allowedModes: AnswerMode[];
  defaultMode: AnswerMode;
}

export const QUESTION_TYPE_OPTIONS: QuestionTypeOptionItem[] = [
  {
    value: 'SINGLE_CHOICE',
    label: 'Trắc nghiệm 1 đáp án (A–D)',
    shortLabel: 'Trắc nghiệm A–D',
    allowedModes: ['MCQ_OMR'],
    defaultMode: 'MCQ_OMR',
  },
  {
    value: 'MULTIPLE_RESPONSE',
    label: 'Trắc nghiệm nhiều đáp án đúng',
    shortLabel: 'Nhiều đáp án',
    allowedModes: ['MCQ_OMR', 'WRITTEN'],
    defaultMode: 'MCQ_OMR',
  },
  {
    value: 'TRUE_FALSE_GROUP',
    label: 'Đúng / Sai 4 ý (a–d)',
    shortLabel: 'Đúng/Sai 4 ý',
    allowedModes: ['OMR_2025', 'WRITTEN', 'MCQ_OMR'],
    defaultMode: 'OMR_2025',
  },
  {
    value: 'SHORT_ANSWER',
    label: 'Trả lời ngắn / Điền khuyết',
    shortLabel: 'Trả lời ngắn',
    allowedModes: ['WRITTEN', 'OMR_2025', 'MCQ_OMR'],
    defaultMode: 'WRITTEN',
  },
  {
    value: 'MATCHING',
    label: 'Ghép đôi Cột A – Cột B',
    shortLabel: 'Ghép đôi',
    allowedModes: ['WRITTEN', 'MCQ_OMR'],
    defaultMode: 'WRITTEN',
  },
  {
    value: 'ESSAY',
    label: 'Tự luận / Viết bài giải chi tiết',
    shortLabel: 'Tự luận',
    allowedModes: ['WRITTEN'],
    defaultMode: 'WRITTEN',
  },
];

export function getAvailableAnswerModesForType(qType: QuestionType): AnswerMode[] {
  const found = QUESTION_TYPE_OPTIONS.find((item) => item.value === qType);
  return found ? found.allowedModes : ['MCQ_OMR', 'WRITTEN'];
}

export function isValidOmr2025NumericAnswer(val: unknown): boolean {
  if (val === null || val === undefined) return false;
  const s = String(val).trim();
  if (!s || s.length > 4) return false;
  return /^-?\d+([.,]\d+)?$/.test(s);
}

export function getAnswerModeShortLabel(mode: AnswerMode, qType?: QuestionType): string {
  if (mode === 'MCQ_OMR') return 'Tô OMR A–D';
  if (mode === 'OMR_2025') {
    if (qType === 'TRUE_FALSE_GROUP') return 'Ô Đúng/Sai Bộ GD 2025';
    if (qType === 'SHORT_ANSWER') return 'Ô điền số ≤4 ký tự (Bộ GD 2025)';
    return 'Ô OMR Bộ GD 2025';
  }
  return 'Làm trên giấy / Kẻ dòng chấm';
}

function defaultFourOptions(correctText?: string, seedTexts?: string[]): {
  options: QuestionOption[];
  correctAnswerId: string;
} {
  const labels = ['A', 'B', 'C', 'D'];
  const list: QuestionOption[] = labels.map((lbl, idx) => {
    const id = `opt-${lbl.toLowerCase()}`;
    const candidate = seedTexts && seedTexts[idx] ? seedTexts[idx].trim() : '';
    const text =
      idx === 0 && correctText?.trim()
        ? correctText.trim()
        : candidate || `Phương án ${lbl}`;
    return { id, label: lbl, text };
  });
  return { options: list, correctAnswerId: 'opt-a' };
}

function getBestCorrectOptionText(q: Question): string {
  const opts = Array.isArray(q.options) ? q.options : [];
  const corr = opts.find((o) => o.id === q.correctAnswerId) || opts[0];
  return (corr?.text || '').trim();
}

/**
 * Chuyển đổi linh hoạt 1 câu hỏi sang dạng câu hỏi (questionType) & hình thức (answerMode) bất kỳ
 * mà vẫn bảo toàn tối đa dữ liệu gốc (thân câu, giải thích, hình ảnh, công thức, nội dung đáp án).
 */
export function convertQuestionType<T extends Question>(
  q: T,
  targetType: QuestionType,
  targetAnswerMode?: AnswerMode
): T {
  const allowed = getAvailableAnswerModesForType(targetType);
  const resolvedMode: AnswerMode =
    targetAnswerMode && allowed.includes(targetAnswerMode)
      ? targetAnswerMode
      : QUESTION_TYPE_OPTIONS.find((item) => item.value === targetType)?.defaultMode || 'MCQ_OMR';

  const bestCorrectOptText = getBestCorrectOptionText(q);
  const existingStmtSummary = (q.statements || [])
    .map((s) => `${s.label}) ${s.text}: ${s.isCorrect ? 'Đúng' : 'Sai'}`)
    .join('; ');
  const existingPairSummary = (q.matchingPairs || [])
    .map((p, idx) => `${idx + 1}. ${p.leftText} -> ${p.rightText}`)
    .join('; ');

  const seedSummary =
    String(q.shortAnswer ?? '').trim() ||
    (q.sampleAnswer || '').trim() ||
    bestCorrectOptText ||
    existingStmtSummary ||
    existingPairSummary;

  const hasRealOptions = (opts?: Question['options']) =>
    Array.isArray(opts) &&
    opts.length >= 2 &&
    opts.some((o) => o.text && !/^Phương án [A-F]$/i.test(o.text.trim()));

  const restoredOpts = hasRealOptions(q.options)
    ? q.options!
    : hasRealOptions(q._preservedOptions)
    ? q._preservedOptions!
    : q.options || [];

  const preservedOptions = hasRealOptions(q.options)
    ? q.options!.map((o) => ({ ...o }))
    : q._preservedOptions;
  const preservedCorrectAnswerId =
    (hasRealOptions(q.options) ? q.correctAnswerId : undefined) || q._preservedCorrectAnswerId;
  const preservedCorrectAnswerIds =
    hasRealOptions(q.options) && Array.isArray(q.correctAnswerIds) && q.correctAnswerIds.length > 0
      ? [...q.correctAnswerIds]
      : q._preservedCorrectAnswerIds;
  const preservedStatements =
    Array.isArray(q.statements) && q.statements.length > 0 ? q.statements.map((s) => ({ ...s })) : q._preservedStatements;
  const preservedMatchingPairs =
    Array.isArray(q.matchingPairs) && q.matchingPairs.length > 0
      ? q.matchingPairs.map((p) => ({ ...p }))
      : q._preservedMatchingPairs;
  const preservedShortAnswer =
    q.shortAnswer !== undefined && String(q.shortAnswer).trim() !== '' ? q.shortAnswer : q._preservedShortAnswer;
  const preservedSampleAnswer = q.sampleAnswer && q.sampleAnswer.trim() ? q.sampleAnswer : q._preservedSampleAnswer;
  const preservedEssayRubric =
    Array.isArray(q.essayRubric) && q.essayRubric.length > 0 ? q.essayRubric.map((r) => ({ ...r })) : q._preservedEssayRubric;

  const base: T = {
    ...q,
    questionType: targetType,
    answerMode: resolvedMode,
    _preservedOptions: preservedOptions,
    _preservedCorrectAnswerId: preservedCorrectAnswerId,
    _preservedCorrectAnswerIds: preservedCorrectAnswerIds,
    _preservedStatements: preservedStatements,
    _preservedMatchingPairs: preservedMatchingPairs,
    _preservedShortAnswer: preservedShortAnswer,
    _preservedSampleAnswer: preservedSampleAnswer,
    _preservedEssayRubric: preservedEssayRubric,
  };

  if (targetType !== 'TRUE_FALSE_GROUP') {
    base.statements = undefined;
  }
  if (targetType !== 'MATCHING') {
    base.matchingPairs = undefined;
  }
  if (targetType !== 'SHORT_ANSWER' && targetType !== 'GROUP_PASSAGE') {
    base.shortAnswer = undefined;
  }
  if (targetType === 'SINGLE_CHOICE') {
    base.sampleAnswer = undefined;
    base.essayRubric = undefined;
  }

  if (resolvedMode === 'MCQ_OMR') {
    const hasEnoughOpts = Array.isArray(restoredOpts) && restoredOpts.length >= 2;
    if (hasEnoughOpts) {
      base.options = restoredOpts.map((o, idx) => ({
        id: o.id || `opt-${String.fromCharCode(97 + idx)}`,
        label: o.label || String.fromCharCode(65 + idx),
        text: o.text || `Phương án ${String.fromCharCode(65 + idx)}`,
      }));
      base.correctAnswerId =
        q.correctAnswerId ||
        preservedCorrectAnswerId ||
        base.options[0].id;
    } else {
      const generated = defaultFourOptions(
        seedSummary,
        (q.statements || preservedStatements || []).map((s) => s.text)
      );
      base.options = generated.options;
      base.correctAnswerId = generated.correctAnswerId;
    }
    if (targetType === 'MULTIPLE_RESPONSE') {
      base.correctAnswerIds =
        Array.isArray(q.correctAnswerIds) && q.correctAnswerIds.length > 0
          ? q.correctAnswerIds
          : Array.isArray(preservedCorrectAnswerIds) && preservedCorrectAnswerIds.length > 0
          ? preservedCorrectAnswerIds
          : [base.correctAnswerId];
    } else {
      base.correctAnswerIds = [base.correctAnswerId];
    }
  }

  if (targetType === 'TRUE_FALSE_GROUP') {
    const hasStmts = Array.isArray(q.statements) && q.statements.length > 0;
    if (!hasStmts && Array.isArray(preservedStatements) && preservedStatements.length > 0) {
      base.statements = preservedStatements.map((s) => ({ ...s }));
    } else if (!hasStmts) {
      const srcOpts = Array.isArray(restoredOpts) && restoredOpts.length >= 2 ? restoredOpts : defaultFourOptions(seedSummary).options;
      base.statements = ['a', 'b', 'c', 'd'].map((lbl, idx) => ({
        id: `stmt-${lbl}`,
        label: lbl,
        text: srcOpts[idx]?.text || `Nhận định ${lbl}) về nội dung câu hỏi`,
        isCorrect: srcOpts[idx]?.id === (q.correctAnswerId || preservedCorrectAnswerId) || idx === 0,
      }));
    }
    if (resolvedMode !== 'MCQ_OMR') {
      base.options = [];
    }
  } else if (targetType === 'SHORT_ANSWER') {
    if (q.shortAnswer === undefined || String(q.shortAnswer).trim() === '') {
      base.shortAnswer = preservedShortAnswer !== undefined && String(preservedShortAnswer).trim() !== ''
        ? preservedShortAnswer
        : (seedSummary || 'Đáp án ngắn');
    }
    if (resolvedMode === 'WRITTEN') {
      base.answerLines = q.answerLines ?? 2;
      base.answerLineWidthPct = q.answerLineWidthPct ?? 100;
      base.answerLineSpacing = q.answerLineSpacing ?? 'normal';
    }
    if (resolvedMode !== 'MCQ_OMR') {
      base.options = [];
    }
  } else if (targetType === 'MATCHING') {
    if (!Array.isArray(q.matchingPairs) || q.matchingPairs.length === 0) {
      if (Array.isArray(preservedMatchingPairs) && preservedMatchingPairs.length > 0) {
        base.matchingPairs = preservedMatchingPairs.map((p) => ({ ...p }));
      } else {
        const srcOpts = Array.isArray(restoredOpts) && restoredOpts.length >= 2 ? restoredOpts : [];
        base.matchingPairs =
          srcOpts.length >= 2
            ? srcOpts.slice(0, 4).map((o, idx) => ({
                id: `mp-${idx + 1}`,
                leftText: `Khái niệm ${idx + 1}`,
                rightText: o.text || `Nội dung tương ứng ${idx + 1}`,
              }))
            : [
                { id: 'mp-1', leftText: 'Mục A1', rightText: seedSummary || 'Đáp án tương ứng 1' },
                { id: 'mp-2', leftText: 'Mục A2', rightText: 'Đáp án tương ứng 2' },
                { id: 'mp-3', leftText: 'Mục A3', rightText: 'Đáp án tương ứng 3' },
              ];
      }
    }
    if (resolvedMode !== 'MCQ_OMR') {
      base.options = [];
    }
  } else if (targetType === 'ESSAY') {
    if (!q.sampleAnswer || !q.sampleAnswer.trim()) {
      base.sampleAnswer = preservedSampleAnswer || seedSummary || q.explanation || 'Bài giải mẫu chi tiết theo đáp án chuẩn.';
    }
    if (!Array.isArray(q.essayRubric) || q.essayRubric.length === 0) {
      base.essayRubric =
        Array.isArray(preservedEssayRubric) && preservedEssayRubric.length > 0
          ? preservedEssayRubric.map((r) => ({ ...r }))
          : [{ step: 'Trình bày đúng lập luận & kết quả trọng tâm', score: q.points ?? 1.0 }];
    }
    base.answerLines = q.answerLines ?? 4;
    base.answerLineWidthPct = q.answerLineWidthPct ?? 100;
    base.answerLineSpacing = q.answerLineSpacing ?? 'normal';
    base.options = [];
  } else if (targetType === 'MULTIPLE_RESPONSE' && resolvedMode === 'WRITTEN') {
    base.answerLines = q.answerLines ?? 3;
    base.answerLineWidthPct = q.answerLineWidthPct ?? 100;
    base.answerLineSpacing = q.answerLineSpacing ?? 'normal';
  }

  return base;
}

export function createBlankQuestion(opts?: {
  sectionId?: string;
  sectionTitle?: string;
  sectionOrder?: number;
  questionType?: QuestionType;
  answerMode?: AnswerMode;
  subjectName?: string;
  points?: number;
}): Question {
  const qType: QuestionType = opts?.questionType || 'SINGLE_CHOICE';
  const uid = `q-custom-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
  const seed: Question = {
    id: uid,
    sourceChunkId: 'manual-studio',
    textbookName: opts?.subjectName || 'Biên soạn trực tiếp',
    chapter: opts?.sectionTitle || 'Câu hỏi bổ sung',
    bloomLevel: 'Thông hiểu',
    question:
      qType === 'ESSAY'
        ? 'Trình bày và phân tích nội dung trọng tâm của vấn đề sau:'
        : 'Nội dung câu hỏi mới (bấm Sửa để biên tập):',
    options: [
      { id: 'opt-a', label: 'A', text: 'Phương án A' },
      { id: 'opt-b', label: 'B', text: 'Phương án B' },
      { id: 'opt-c', label: 'C', text: 'Phương án C' },
      { id: 'opt-d', label: 'D', text: 'Phương án D' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Đáp án được giảng viên biên soạn trực tiếp trong Studio.',
    confidenceScore: 100,
    status: 'approved',
    createdAt: new Date().toLocaleDateString('vi-VN'),
    sectionId: opts?.sectionId,
    sectionTitle: opts?.sectionTitle,
    sectionOrder: opts?.sectionOrder,
    points: opts?.points,
  };
  return convertQuestionType(seed, qType, opts?.answerMode);
}

export function computeExamPointsSummary(questions: Array<{ points?: number }>): {
  totalPoints: number;
  hasExplicitPoints: boolean;
  assignedCount: number;
} {
  let totalPoints = 0;
  let assignedCount = 0;
  for (const q of questions || []) {
    const pts = Number(q?.points);
    if (Number.isFinite(pts) && pts > 0) {
      totalPoints += pts;
      assignedCount += 1;
    }
  }
  return {
    totalPoints: Math.round(totalPoints * 100) / 100,
    hasExplicitPoints: assignedCount > 0,
    assignedCount,
  };
}
