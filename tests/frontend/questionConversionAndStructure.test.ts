import { describe, expect, it } from 'vitest';
import { Question } from '../../types';
import { partitionExamQuestions } from '../../src/utils/examPartitionUtils';
import { buildExamVariants } from '../../src/components/questionbank/examShuffleUtils';
import {
  computeExamPointsSummary,
  convertQuestionType,
  createBlankQuestion,
  isValidOmr2025NumericAnswer,
} from '../../src/utils/questionConversionUtils';

function makeMcqQuestion(id: string, sectionTitle = 'PHẦN TRẮC NGHIỆM'): Question {
  return {
    id,
    sourceChunkId: 'chunk-1',
    textbookName: 'Toán cao cấp',
    chapter: 'Chương 1',
    bloomLevel: 'Thông hiểu',
    question: `Câu hỏi ${id}?`,
    options: [
      { id: 'opt-a', label: 'A', text: 'Đáp án đúng A' },
      { id: 'opt-b', label: 'B', text: 'Phương án nhiễu B' },
      { id: 'opt-c', label: 'C', text: 'Phương án nhiễu C' },
      { id: 'opt-d', label: 'D', text: 'Phương án nhiễu D' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Giải thích chuẩn.',
    confidenceScore: 95,
    status: 'approved',
    createdAt: '2026-12-08',
    questionType: 'SINGLE_CHOICE',
    answerMode: 'MCQ_OMR',
    sectionTitle,
  };
}

describe('questionConversionUtils & custom paper structure', () => {
  it('converts MCQ <-> ESSAY <-> SHORT_ANSWER <-> TRUE_FALSE_GROUP <-> MATCHING cleanly', () => {
    const base = makeMcqQuestion('q-1');
    const essay = convertQuestionType(base, 'ESSAY');
    expect(essay.questionType).toBe('ESSAY');
    expect(essay.answerMode).toBe('WRITTEN');
    expect(essay.sampleAnswer).toContain('Đáp án đúng A');
    expect(essay.answerLines).toBe(4);
    expect(essay.options).toEqual([]);

    const tf = convertQuestionType(base, 'TRUE_FALSE_GROUP', 'OMR_2025');
    expect(tf.questionType).toBe('TRUE_FALSE_GROUP');
    expect(tf.answerMode).toBe('OMR_2025');
    expect(tf.statements?.length).toBe(4);

    const shortAns = convertQuestionType(essay, 'SHORT_ANSWER', 'WRITTEN');
    expect(shortAns.questionType).toBe('SHORT_ANSWER');
    expect(String(shortAns.shortAnswer)).toContain('Đáp án đúng A');

    const matching = convertQuestionType(base, 'MATCHING', 'WRITTEN');
    expect(matching.questionType).toBe('MATCHING');
    expect(matching.matchingPairs?.length).toBeGreaterThanOrEqual(3);

    const backToMcq = convertQuestionType(essay, 'SINGLE_CHOICE', 'MCQ_OMR');
    expect(backToMcq.options.length).toBe(4);
    expect(backToMcq.options[0].text).toContain('Đáp án đúng A');

    // Converting TRUE_FALSE_GROUP back to SINGLE_CHOICE must clear stale statements
    const backFromTf = convertQuestionType(tf, 'SINGLE_CHOICE', 'MCQ_OMR');
    expect(backFromTf.statements).toBeUndefined();
    expect(backFromTf.options.length).toBe(4);
  });

  it('validates OMR 2025 4-char numeric answers and supports non-numeric custom exam codes in shuffle', () => {
    expect(isValidOmr2025NumericAnswer('2025')).toBe(true);
    expect(isValidOmr2025NumericAnswer('-1.5')).toBe(true);
    expect(isValidOmr2025NumericAnswer('Tập trung chủ yếu vào ba lực lượng chính')).toBe(false);
    expect(isValidOmr2025NumericAnswer('12345')).toBe(false);

    const qs = [makeMcqQuestion('q-1'), makeMcqQuestion('q-2'), makeMcqQuestion('q-3'), makeMcqQuestion('q-4')];
    const customVariants = buildExamVariants(['TTHCM-01', 'DE-A'], qs, 1, 'UNIVERSITY_ABCD');
    expect(customVariants['TTHCM-01'].length).toBe(4);
    expect(customVariants['DE-A'].length).toBe(4);
    expect(customVariants['TTHCM-01'][0].options.length).toBe(4);
  });

  it('preserves custom section order when preserveOrder / preserveSectionOrder is enabled', () => {
    const essayFirst = convertQuestionType(makeMcqQuestion('q-essay', 'PHẦN A: TỰ LUẬN'), 'ESSAY');
    const mcqSecond = makeMcqQuestion('q-mcq', 'PHẦN B: TRẮC NGHIỆM');

    const autoPart = partitionExamQuestions([essayFirst, mcqSecond], 'UNIVERSITY_ABCD', false);
    expect(autoPart.orderedQuestions.map((q) => q.id)).toEqual(['q-mcq', 'q-essay']);

    const customPart = partitionExamQuestions([essayFirst, mcqSecond], 'UNIVERSITY_ABCD', true);
    expect(customPart.orderedQuestions.map((q) => q.id)).toEqual(['q-essay', 'q-mcq']);

    const variantsKeep = buildExamVariants(
      ['101', '102'],
      [essayFirst, mcqSecond],
      1,
      'UNIVERSITY_ABCD',
      { preserveSectionOrder: true, shuffleMode: 'keep_order' }
    );
    expect(variantsKeep['101'].map((q) => q.id)).toEqual(['q-essay', 'q-mcq']);
    expect(variantsKeep['102'][1].options[0].text).toBe('Đáp án đúng A');
  });

  it('creates blank questions and summarizes explicit points cleanly', () => {
    const q1 = createBlankQuestion({ sectionTitle: 'Phần III', questionType: 'ESSAY', points: 2.5 });
    const q2 = { ...makeMcqQuestion('q-2'), points: 1.5 };
    const summary = computeExamPointsSummary([q1, q2]);
    expect(summary.hasExplicitPoints).toBe(true);
    expect(summary.totalPoints).toBe(4);
  });
});
