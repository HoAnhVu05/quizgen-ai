import { BloomLevel, Question } from '../../types';
import { isQuestionVietnamese, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';

export const BLOOM_COLOR_MAP: Record<BloomLevel, { bg: string; text: string; border: string }> = {
  'Nhận biết': { bg: 'bg-sky-50', text: 'text-sky-700', border: 'border-sky-200' },
  'Thông hiểu': { bg: 'bg-teal-50', text: 'text-[#008689]', border: 'border-teal-200' },
  'Vận dụng': { bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200' },
  'Phân tích': { bg: 'bg-indigo-50', text: 'text-indigo-700', border: 'border-indigo-200' },
};

export function formatShortAnswerValue(val: unknown): string {
  if (val === undefined || val === null) return '';
  const str = String(val);
  return str.trim().toLowerCase() === 'null' ? '' : str;
}

export function parseDecimalPoints(raw: string): number | undefined {
  const clean = (raw || '').trim().replace(',', '.');
  if (!clean) return undefined;
  const parsed = Number.parseFloat(clean);
  if (!Number.isFinite(parsed) || parsed < 0) return undefined;
  return Math.round(parsed * 100) / 100;
}

export function formatQuestionForClipboard(question: Question): string {
  const qType = question.questionType || 'SINGLE_CHOICE';
  const qMode = resolveQuestionAnswerMode(question);
  const lines: string[] = [`Câu hỏi: ${question.question}`];

  if (qMode === 'MCQ_OMR' && Array.isArray(question.options) && question.options.length > 0) {
    question.options.forEach((opt) => {
      lines.push(`${opt.label}. ${opt.text}`);
    });
    if (qType === 'MULTIPLE_RESPONSE') {
      const ids =
        question.correctAnswerIds && question.correctAnswerIds.length > 0
          ? question.correctAnswerIds
          : question.correctAnswerId
          ? [question.correctAnswerId]
          : [];
      const labels = question.options.filter((o) => ids.includes(o.id)).map((o) => o.label);
      lines.push(`Đáp án đúng: ${labels.join(', ')}`);
    } else {
      const found = question.options.find((o) => o.id === question.correctAnswerId);
      lines.push(`Đáp án đúng: ${found?.label || ''}`);
    }
  } else if (qType === 'TRUE_FALSE_GROUP' && Array.isArray(question.statements) && question.statements.length > 0) {
    const isVi = isQuestionVietnamese(question);
    question.statements.forEach((s, idx) => {
      const lbl = s.label || String.fromCharCode(97 + idx);
      const ans = s.isCorrect ? (isVi ? 'ĐÚNG' : 'TRUE') : isVi ? 'SAI' : 'FALSE';
      lines.push(`${lbl}) ${s.text} — ${ans}`);
    });
  } else if (qType === 'SHORT_ANSWER' || (qType === 'GROUP_PASSAGE' && qMode === 'WRITTEN')) {
    lines.push(`Đáp án ngắn: ${formatShortAnswerValue(question.shortAnswer ?? question.sampleAnswer)}`);
  } else if (qType === 'MATCHING' && Array.isArray(question.matchingPairs) && question.matchingPairs.length > 0) {
    question.matchingPairs.forEach((p, idx) => {
      lines.push(`${idx + 1}. ${p.leftText} ↔ ${String.fromCharCode(65 + idx)}. ${p.rightText}`);
    });
  } else if (qType === 'ESSAY') {
    if (question.sampleAnswer) lines.push(`Đáp án mẫu: ${question.sampleAnswer}`);
    if (Array.isArray(question.essayRubric) && question.essayRubric.length > 0) {
      lines.push(
        `Thang điểm: ${question.essayRubric.map((rb) => `${rb.step} (${rb.score}đ)`).join('; ')}`
      );
    }
  } else if (question.sampleAnswer) {
    lines.push(`Đáp án mẫu: ${question.sampleAnswer}`);
  }

  if (question.explanation) {
    lines.push(`Giải thích: ${question.explanation}`);
  }
  return lines.join('\n');
}
