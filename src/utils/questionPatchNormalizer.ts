import type { Question, QuestionOption } from '../types';

export type QuestionType = NonNullable<Question['questionType']>;
export type AnswerMode = NonNullable<Question['answerMode']>;

export const QUESTION_TYPES_WITH_OPTIONS = new Set<QuestionType>([
  'SINGLE_CHOICE',
  'MULTIPLE_RESPONSE',
  'GROUP_PASSAGE',
]);

export function defaultAnswerModeForType(questionType?: QuestionType): AnswerMode {
  switch (questionType) {
    case 'ESSAY':
      return 'WRITTEN';
    case 'TRUE_FALSE_GROUP':
    case 'SHORT_ANSWER':
      return 'OMR_2025';
    default:
      return 'MCQ_OMR';
  }
}

function normalizeOptions(raw: any): QuestionOption[] {
  if (!Array.isArray(raw)) return [];
  return raw.map((o: any, idx: number) => {
    const fallback = String.fromCharCode(65 + idx);
    if (typeof o === 'string') {
      return { id: fallback, label: fallback, text: o };
    }
    const id = String(o?.id || o?.label || fallback);
    return {
      id,
      label: String(o?.label || id),
      text: String(o?.text ?? ''),
    };
  });
}

/**
 * Chuẩn hóa payload patch câu hỏi để khi đổi `questionType` hoặc truyền `options: []`,
 * các trường độc quyền của loại câu cũ được dọn sạch thay vì dính lại dữ liệu cũ.
 */
export function normalizeQuestionPatch(
  rawPatch: Record<string, any> | null | undefined,
  previousType?: QuestionType,
): Record<string, any> {
  const p = rawPatch && typeof rawPatch === 'object' ? rawPatch : {};
  const out: Record<string, any> = {};

  if (p.question !== undefined) out.question = p.question;
  else if (p.questionText !== undefined) out.question = p.questionText;

  if (p.explanation !== undefined) out.explanation = p.explanation;
  if (p.bloomLevel !== undefined) out.bloomLevel = p.bloomLevel;
  if (p.points !== undefined) out.points = p.points;
  if (p.sectionTitle !== undefined) out.sectionTitle = p.sectionTitle;
  if (p.sectionId !== undefined) out.sectionId = p.sectionId;
  if (p.sectionOrder !== undefined) out.sectionOrder = p.sectionOrder;
  if (p.examStandard !== undefined) out.examStandard = p.examStandard;
  if (p.confidenceScore !== undefined) out.confidenceScore = p.confidenceScore;
  if (p.textbookName !== undefined) out.textbookName = p.textbookName;
  if (p.chapter !== undefined) out.chapter = p.chapter;
  if (p.status !== undefined) out.status = p.status;
  if (p.sourceChunkId !== undefined) out.sourceChunkId = p.sourceChunkId;
  if (p.imageUrl !== undefined) out.imageUrl = p.imageUrl;
  if (p.imageCaption !== undefined) out.imageCaption = p.imageCaption;
  if (p.imageWidthPct !== undefined) out.imageWidthPct = p.imageWidthPct;
  if (p.imagePositionPct !== undefined) out.imagePositionPct = p.imagePositionPct;
  if (p.imageAlign !== undefined) out.imageAlign = p.imageAlign;
  if (p.imageOffsetPct !== undefined) out.imageOffsetPct = p.imageOffsetPct;
  if (p.answerLineSpacing !== undefined) out.answerLineSpacing = p.answerLineSpacing;
  if (p.answerLineWidthPct !== undefined) out.answerLineWidthPct = p.answerLineWidthPct;
  if (p.hasFormula !== undefined) out.hasFormula = p.hasFormula;
  if (p.passageData !== undefined) out.passageData = p.passageData;

  const nextType = (p.questionType as QuestionType | undefined) ?? undefined;
  const typeChanged = Boolean(nextType && nextType !== previousType);

  if (nextType) {
    out.questionType = nextType;
    out.answerMode = (p.answerMode as AnswerMode | undefined) ?? defaultAnswerModeForType(nextType);
  } else if (p.answerMode !== undefined) {
    out.answerMode = p.answerMode;
  }

  // Copy explicitly provided type-specific fields
  if (Array.isArray(p.options)) {
    out.options = normalizeOptions(p.options);
  }
  if (p.correctAnswerId !== undefined) out.correctAnswerId = p.correctAnswerId;
  if (Array.isArray(p.correctAnswerIds)) out.correctAnswerIds = [...p.correctAnswerIds];
  if (Array.isArray(p.statements)) out.statements = p.statements;
  if (Array.isArray(p.matchingPairs)) out.matchingPairs = p.matchingPairs;
  if (p.shortAnswer !== undefined) out.shortAnswer = p.shortAnswer;
  if (p.sampleAnswer !== undefined) out.sampleAnswer = p.sampleAnswer;
  if (Array.isArray(p.essayRubric)) out.essayRubric = p.essayRubric;
  if (p.answerLines !== undefined) out.answerLines = p.answerLines;

  // Clear incompatible old-type fields when converting questionType
  if (typeChanged && nextType) {
    if (!QUESTION_TYPES_WITH_OPTIONS.has(nextType)) {
      if (!Array.isArray(p.options)) out.options = [];
      if (p.correctAnswerId === undefined) out.correctAnswerId = '';
      if (!Array.isArray(p.correctAnswerIds)) out.correctAnswerIds = undefined;
    } else if (nextType !== 'MULTIPLE_RESPONSE' && !Array.isArray(p.correctAnswerIds)) {
      out.correctAnswerIds = undefined;
    }
    if (nextType !== 'TRUE_FALSE_GROUP' && !Array.isArray(p.statements)) {
      out.statements = undefined;
    }
    if (nextType !== 'MATCHING' && !Array.isArray(p.matchingPairs)) {
      out.matchingPairs = undefined;
    }
    if (nextType !== 'SHORT_ANSWER' && p.shortAnswer === undefined) {
      out.shortAnswer = undefined;
    }
    if (nextType !== 'ESSAY') {
      if (p.sampleAnswer === undefined) out.sampleAnswer = undefined;
      if (!Array.isArray(p.essayRubric)) out.essayRubric = undefined;
      if (p.answerLines === undefined) out.answerLines = undefined;
    }
  }

  // Keep correctAnswerId aligned with correctAnswerIds for MULTIPLE_RESPONSE
  if (
    (nextType === 'MULTIPLE_RESPONSE' || (!nextType && Array.isArray(out.correctAnswerIds))) &&
    Array.isArray(out.correctAnswerIds) &&
    out.correctAnswerIds.length > 0 &&
    !out.correctAnswerId
  ) {
    out.correctAnswerId = String(out.correctAnswerIds[0]);
  }

  // Keep options[].isCorrect strictly aligned with correctAnswerId / correctAnswerIds
  if (Array.isArray(out.options) && out.options.length > 0) {
    const hasMulti = Array.isArray(out.correctAnswerIds) && out.correctAnswerIds.length > 0;
    const hasSingle = typeof out.correctAnswerId === 'string' && out.correctAnswerId.trim() !== '';
    if (hasMulti || hasSingle) {
      const targetIds = hasMulti
        ? (out.correctAnswerIds as string[]).map((id) => String(id).trim()).filter(Boolean)
        : [String(out.correctAnswerId).trim()];
      out.options = out.options.map((opt: any) => {
        const oid = String(opt?.id || '').trim();
        const olabel = String(opt?.label || '').trim().toUpperCase();
        const matched = targetIds.some((cid) => {
          const cleanCid = cid.replace(/^opt[-_]/i, '').toUpperCase();
          return cid === oid || (Boolean(olabel) && cleanCid === olabel);
        });
        return { ...opt, isCorrect: matched };
      });
    }
  }

  return out;
}

/**
 * Tạo payload gửi API PUT /questions/{id} từ patch đã chuẩn hóa,
 * chuyển `undefined` của các trường đã xóa sang giá trị rỗng tường minh để backend xóa sạch trong DB.
 */
export function toApiQuestionPatchBody(
  normalizedPatch: Record<string, any>,
  typeChanged: boolean,
): Record<string, any> {
  const body: Record<string, any> = {};
  const copyKeys = [
    'options', 'correctAnswerId', 'correctAnswerIds', 'explanation', 'bloomLevel',
    'questionType', 'answerMode', 'points', 'sectionTitle', 'sectionId', 'sectionOrder',
    'examStandard', 'passageData', 'shortAnswer', 'sampleAnswer', 'essayRubric',
    'statements', 'matchingPairs', 'answerLines', 'answerLineSpacing', 'answerLineWidthPct',
    'confidenceScore', 'textbookName', 'chapter', 'status', 'sourceChunkId',
    'imageUrl', 'imageCaption', 'imageWidthPct', 'imagePositionPct', 'imageAlign',
    'imageOffsetPct', 'hasFormula',
  ];
  if (normalizedPatch.question !== undefined) {
    body.questionText = normalizedPatch.question;
  }
  for (const k of copyKeys) {
    if (k in normalizedPatch && normalizedPatch[k] !== undefined) {
      body[k] = normalizedPatch[k];
    }
  }
  if (typeChanged) {
    const t = normalizedPatch.questionType as QuestionType | undefined;
    if (t && !QUESTION_TYPES_WITH_OPTIONS.has(t) && !('options' in body)) body.options = [];
    if (t && !QUESTION_TYPES_WITH_OPTIONS.has(t) && !('correctAnswerId' in body)) body.correctAnswerId = '';
    if (t !== 'MULTIPLE_RESPONSE' && !('correctAnswerIds' in body)) body.correctAnswerIds = [];
    if (t !== 'TRUE_FALSE_GROUP' && !('statements' in body)) body.statements = [];
    if (t !== 'MATCHING' && !('matchingPairs' in body)) body.matchingPairs = [];
    if (t !== 'SHORT_ANSWER' && !('shortAnswer' in body)) body.shortAnswer = '';
    if (t !== 'ESSAY') {
      if (!('sampleAnswer' in body)) body.sampleAnswer = '';
      if (!('essayRubric' in body)) body.essayRubric = [];
      if (!('answerLines' in body)) body.answerLines = 0;
    }
  }
  return body;
}

export function applyNormalizedQuestionPatch(
  targetQ: Question,
  rawPatch: Record<string, any> | null | undefined,
): Question {
  const norm = normalizeQuestionPatch(rawPatch, targetQ.questionType);
  const merged = {
    ...targetQ,
    ...norm,
  } as Question;
  if (
    !('options' in norm) &&
    Array.isArray(merged.options) &&
    merged.options.length > 0 &&
    (norm.correctAnswerId !== undefined || norm.correctAnswerIds !== undefined)
  ) {
    const hasMulti = Array.isArray(merged.correctAnswerIds) && merged.correctAnswerIds.length > 0;
    const hasSingle = typeof merged.correctAnswerId === 'string' && merged.correctAnswerId.trim() !== '';
    if (hasMulti || hasSingle) {
      const targetIds = hasMulti
        ? (merged.correctAnswerIds as string[]).map((id) => String(id).trim()).filter(Boolean)
        : [String(merged.correctAnswerId).trim()];
      merged.options = merged.options.map((opt) => {
        const oid = String(opt?.id || '').trim();
        const olabel = String(opt?.label || '').trim().toUpperCase();
        const matched = targetIds.some((cid) => {
          const cleanCid = cid.replace(/^opt[-_]/i, '').toUpperCase();
          return cid === oid || (Boolean(olabel) && cleanCid === olabel);
        });
        return { ...opt, isCorrect: matched };
      });
    }
  }
  return merged;
}
