import { describe, it, expect } from 'vitest';
import {
  normalizeQuestionPatch,
  applyNormalizedQuestionPatch,
} from '../../src/utils/questionPatchNormalizer';
import type { Question } from '../../src/types';

function makeMcqQuestion(): Question {
  return {
    id: 'q-mcq-1',
    sourceChunkId: 'c-1',
    textbookName: 'Kinh tế học',
    chapter: 'Chương 1',
    bloomLevel: 'Thông hiểu',
    questionType: 'SINGLE_CHOICE',
    answerMode: 'MCQ_OMR',
    points: 0.25,
    question: 'Cung tăng khi giá không đổi dẫn đến điều gì?',
    options: [
      { id: 'A', label: 'A', text: 'Dịch sang phải' },
      { id: 'B', label: 'B', text: 'Dịch sang trái' },
      { id: 'C', label: 'C', text: 'Không đổi' },
      { id: 'D', label: 'D', text: 'Bằng 0' },
    ],
    correctAnswerId: 'A',
    explanation: 'Đường cung dịch chuyển sang phải.',
    confidenceScore: 95,
    status: 'pending',
  };
}

describe('questionPatchNormalizer (Đợt 6 — multi-format conversion)', () => {
  it('clears stale MCQ options and correctAnswerId when switching SINGLE_CHOICE -> ESSAY', () => {
    const base = makeMcqQuestion();
    const res = applyNormalizedQuestionPatch(base, {
      questionType: 'ESSAY',
      question: 'Hãy phân tích các nhân tố làm dịch chuyển đường cung.',
      options: [],
      sampleAnswer: 'Gồm công nghệ, giá đầu vào, thuế/trợ cấp...',
      essayRubric: [{ step: 'Nêu đủ 3 nhân tố', score: 2.0 }],
      answerLines: 10,
    });

    expect(res.questionType).toBe('ESSAY');
    expect(res.answerMode).toBe('WRITTEN');
    expect(res.options).toEqual([]);
    expect(res.correctAnswerId).toBe('');
    expect(res.correctAnswerIds).toBeUndefined();
    expect(res.statements).toBeUndefined();
    expect(res.matchingPairs).toBeUndefined();
    expect(res.shortAnswer).toBeUndefined();
    expect(res.sampleAnswer).toContain('công nghệ');
    expect(res.essayRubric).toHaveLength(1);
    expect(res.answerLines).toBe(10);
  });

  it('clears stale MCQ options even if patch omits options when switching to ESSAY', () => {
    const base = makeMcqQuestion();
    const res = applyNormalizedQuestionPatch(base, {
      questionType: 'ESSAY',
      sampleAnswer: 'Bài giải mẫu tự luận',
    });

    expect(res.questionType).toBe('ESSAY');
    expect(res.answerMode).toBe('WRITTEN');
    expect(res.options).toEqual([]);
    expect(res.correctAnswerId).toBe('');
    expect(res.sampleAnswer).toBe('Bài giải mẫu tự luận');
  });

  it('clears ESSAY fields and restores MCQ answerMode when switching ESSAY -> SINGLE_CHOICE', () => {
    const essay = applyNormalizedQuestionPatch(makeMcqQuestion(), {
      questionType: 'ESSAY',
      options: [],
      sampleAnswer: 'Mẫu tự luận',
      essayRubric: [{ step: 'Ý 1', score: 1 }],
      answerLines: 8,
    });

    const back = applyNormalizedQuestionPatch(essay, {
      questionType: 'SINGLE_CHOICE',
      question: 'Câu trắc nghiệm mới?',
      options: [
        { id: 'A', label: 'A', text: 'Đáp án 1' },
        { id: 'B', label: 'B', text: 'Đáp án 2' },
      ],
      correctAnswerId: 'B',
    });

    expect(back.questionType).toBe('SINGLE_CHOICE');
    expect(back.answerMode).toBe('MCQ_OMR');
    expect(back.options).toHaveLength(2);
    expect(back.correctAnswerId).toBe('B');
    expect(back.sampleAnswer).toBeUndefined();
    expect(back.essayRubric).toBeUndefined();
    expect(back.answerLines).toBeUndefined();
  });

  it('sets OMR_2025 answerMode for TRUE_FALSE_GROUP and SHORT_ANSWER and clears incompatible fields', () => {
    const tf = applyNormalizedQuestionPatch(makeMcqQuestion(), {
      questionType: 'TRUE_FALSE_GROUP',
      statements: [
        { id: 's1', label: 'a', text: 'Mệnh đề a', isCorrect: true },
        { id: 's2', label: 'b', text: 'Mệnh đề b', isCorrect: false },
      ],
    });
    expect(tf.answerMode).toBe('OMR_2025');
    expect(tf.options).toEqual([]);
    expect(tf.correctAnswerId).toBe('');
    expect(tf.statements).toHaveLength(2);

    const sa = applyNormalizedQuestionPatch(tf, {
      questionType: 'SHORT_ANSWER',
      shortAnswer: '42',
    });
    expect(sa.answerMode).toBe('OMR_2025');
    expect(sa.statements).toBeUndefined();
    expect(sa.shortAnswer).toBe('42');
  });

  it('supports MATCHING and MULTIPLE_RESPONSE and clears old exclusive fields', () => {
    const match = applyNormalizedQuestionPatch(makeMcqQuestion(), {
      questionType: 'MATCHING',
      matchingPairs: [{ id: 'm1', leftText: 'A', rightText: '1' }],
    });
    expect(match.options).toEqual([]);
    expect(match.matchingPairs).toHaveLength(1);
    expect(match.correctAnswerId).toBe('');

    const mr = applyNormalizedQuestionPatch(match, {
      questionType: 'MULTIPLE_RESPONSE',
      options: [
        { id: 'A', label: 'A', text: '1' },
        { id: 'B', label: 'B', text: '2' },
        { id: 'C', label: 'C', text: '3' },
      ],
      correctAnswerIds: ['A', 'C'],
    });
    expect(mr.answerMode).toBe('MCQ_OMR');
    expect(mr.matchingPairs).toBeUndefined();
    expect(mr.correctAnswerIds).toEqual(['A', 'C']);
    expect(mr.correctAnswerId).toBe('A');
  });

  it('respects explicit empty options array even without changing questionType', () => {
    const out = normalizeQuestionPatch({ options: [] }, 'SINGLE_CHOICE');
    expect(out.options).toEqual([]);
  });

  it('accepts questionText alias into canonical question field', () => {
    const out = normalizeQuestionPatch({ questionText: 'Câu hỏi từ questionText' }, 'SINGLE_CHOICE');
    expect(out.question).toBe('Câu hỏi từ questionText');
  });

  it('QuantaTreeRunner resolves dynamic suffixed IDs via ^= selector prefix', async () => {
    const { QuantaTreeRunner } = await import('../../src/services/quantaTreeRunner');
    await QuantaTreeRunner.ensureMapLoaded();
    const resolved = QuantaTreeRunner.getElementDef('textbook-my-inspect-btn-doc-cap-pw-ready');
    expect(resolved).not.toBeNull();
    expect(resolved?.zone).toBe('textbook.row_actions_menu');
    expect(resolved?.selector).toBe('[data-testid="textbook-my-inspect-btn-doc-cap-pw-ready"]');
    expect(QuantaTreeRunner.getElementDef('completely-unknown-btn-999')).toBeNull();
  });
});
