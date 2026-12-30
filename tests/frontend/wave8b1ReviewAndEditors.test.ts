import React, { useState } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Question } from '../../src/types';
import { useReviewEditBuffer } from '../../src/components/review/useReviewEditBuffer';
import {
  formatQuestionForClipboard,
  formatShortAnswerValue,
  parseDecimalPoints,
} from '../../src/components/questionbank/questionDetailHelpers';
import { QuestionDetailModal } from '../../src/components/questionbank/QuestionDetailModal';
import { InlineQuestionTypeEditors } from '../../src/components/questionbank/InlineQuestionTypeEditors';
import { useSectionStructureDraft } from '../../src/components/questionbank/useSectionStructureDraft';

function makeQuestion(overrides: Partial<Question> = {}): Question {
  return {
    id: 'q-1',
    question: 'Câu hỏi mẫu?',
    options: [
      { id: 'opt-a', label: 'A', text: 'Đáp án A' },
      { id: 'opt-b', label: 'B', text: 'Đáp án B' },
      { id: 'opt-c', label: 'C', text: 'Đáp án C' },
      { id: 'opt-d', label: 'D', text: 'Đáp án D' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Giải thích mẫu',
    bloomLevel: 'Thông hiểu',
    confidenceScore: 95,
    textbookName: 'GiaoTrinh.pdf',
    chapter: 'Chương 1',
    sourceChunkId: 'chunk-1',
    status: 'pending',
    questionType: 'SINGLE_CHOICE',
    answerMode: 'MCQ_OMR',
    ...overrides,
  };
}

describe('Wave 8B-1 — Review Buffer, QuestionDetailModal, Inline Editors & Section Draft', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    localStorage.clear();
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.restoreAllMocks();
  });

  it('useReviewEditBuffer preserves MULTIPLE_RESPONSE/GROUP_PASSAGE WRITTEN answers, comma points & detects option-only draft', () => {
    const updated: Question[] = [];
    const onToast = vi.fn();
    let api!: ReturnType<typeof useReviewEditBuffer>;

    const Harness: React.FC<{ q: Question }> = ({ q }) => {
      api = useReviewEditBuffer({
        activeQuestion: q,
        onUpdateQuestion: (u) => updated.push(u),
        onShowToast: onToast,
      });
      return null;
    };

    // 1. MULTIPLE_RESPONSE WRITTEN preserves sampleAnswer + comma-decimal points
    act(() => {
      root.render(
        React.createElement(Harness, {
          q: makeQuestion({
            id: 'q-mr-w',
            questionType: 'MULTIPLE_RESPONSE',
            answerMode: 'WRITTEN',
            sampleAnswer: 'Ý cũ',
          }),
        })
      );
    });
    act(() => {
      api.setEditSampleAnswer('Ý mới 1, Ý mới 2');
      api.setEditPoints('0,75');
    });
    act(() => {
      api.handleSaveEdit();
    });
    expect(updated[0]?.sampleAnswer).toBe('Ý mới 1, Ý mới 2');
    expect(updated[0]?.points).toBe(0.75);

    // 2. GROUP_PASSAGE WRITTEN preserves shortAnswer
    act(() => {
      root.render(
        React.createElement(Harness, {
          q: makeQuestion({
            id: 'q-gp-w',
            questionType: 'GROUP_PASSAGE',
            answerMode: 'WRITTEN',
            shortAnswer: 'Cũ',
          }),
        })
      );
    });
    act(() => {
      api.setEditShortAnswer('Mới');
    });
    act(() => {
      api.handleSaveEdit();
    });
    expect(updated[1]?.shortAnswer).toBe('Mới');

    // 3. Draft restore detects option-only change
    const qOpt = makeQuestion({ id: 'q-opt-draft' });
    localStorage.setItem(
      'quizgen_draft_q_q-opt-draft',
      JSON.stringify({
        options: [
          { id: 'opt-a', label: 'A', text: 'Đã sửa phương án A' },
          ...qOpt.options.slice(1),
        ],
      })
    );
    act(() => {
      root.render(React.createElement(Harness, { q: qOpt }));
    });
    expect(api.isEditing).toBe(true);
    expect(api.editOptions[0]?.text).toBe('Đã sửa phương án A');
  });

  it('questionDetailHelpers preserves numeric 0, parses comma points & formats all question types for clipboard', () => {
    expect(formatShortAnswerValue(0)).toBe('0');
    expect(formatShortAnswerValue('null')).toBe('');
    expect(parseDecimalPoints('1,25')).toBe(1.25);
    expect(parseDecimalPoints('-1')).toBeUndefined();

    expect(
      formatQuestionForClipboard(
        makeQuestion({ questionType: 'SHORT_ANSWER', answerMode: 'OMR_2025', shortAnswer: 0 as any })
      )
    ).toContain('Đáp án ngắn: 0');
    expect(
      formatQuestionForClipboard(
        makeQuestion({
          questionType: 'MATCHING',
          answerMode: 'WRITTEN',
          matchingPairs: [{ id: 'm1', leftText: 'CPU', rightText: 'Xử lý' }],
        })
      )
    ).toContain('1. CPU ↔ A. Xử lý');
    expect(
      formatQuestionForClipboard(
        makeQuestion({
          questionType: 'MULTIPLE_RESPONSE',
          answerMode: 'MCQ_OMR',
          correctAnswerIds: ['opt-a', 'opt-c'],
        })
      )
    ).toContain('Đáp án đúng: A, C');
  });

  it('QuestionDetailModal shows 0 shortAnswer, closes on Escape, converts AnswerMode & edits MATCHING pairs', () => {
    const onClose = vi.fn();
    const onSave = vi.fn();

    act(() => {
      root.render(
        React.createElement(QuestionDetailModal, {
          question: makeQuestion({
            questionType: 'SHORT_ANSWER',
            answerMode: 'OMR_2025',
            shortAnswer: 0 as any,
          }),
          isOpen: true,
          onClose,
          onSave,
        })
      );
    });
    expect(container.textContent).toContain('Đáp án ngắn: 0');

    act(() => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    });
    expect(onClose).toHaveBeenCalledTimes(1);

    // MATCHING edit mode saves updated matchingPairs
    act(() => {
      root.render(
        React.createElement(QuestionDetailModal, {
          question: makeQuestion({
            id: 'q-match-1',
            questionType: 'MATCHING',
            answerMode: 'WRITTEN',
            options: [],
            matchingPairs: [{ id: 'p1', leftText: 'RAM', rightText: 'Bộ nhớ tạm' }],
          }),
          isOpen: true,
          initialEditMode: true,
          onClose,
          onSave,
        })
      );
    });
    const leftInput = container.querySelector('[data-testid="qbank-detail-match-left-0-input"]') as HTMLInputElement;
    expect(leftInput).not.toBeNull();
    act(() => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!;
      setter.call(leftInput, 'ROM');
      leftInput.dispatchEvent(new Event('input', { bubbles: true }));
    });
    act(() => {
      (container.querySelector('[data-testid="qbank-detail-save-btn"]') as HTMLButtonElement).click();
    });
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        matchingPairs: [expect.objectContaining({ leftText: 'ROM', rightText: 'Bộ nhớ tạm' })],
      })
    );

    // AnswerMode switch converts TRUE_FALSE_GROUP OMR_2025 -> MCQ_OMR with options
    act(() => {
      root.render(
        React.createElement(QuestionDetailModal, {
          question: makeQuestion({
            id: 'q-tf-1',
            questionType: 'TRUE_FALSE_GROUP',
            answerMode: 'OMR_2025',
            options: [],
            statements: [
              { id: 's1', label: 'a', text: 'A', isCorrect: true },
              { id: 's2', label: 'b', text: 'B', isCorrect: false },
              { id: 's3', label: 'c', text: 'C', isCorrect: true },
              { id: 's4', label: 'd', text: 'D', isCorrect: false },
            ],
          }),
          isOpen: true,
          initialEditMode: true,
          onClose,
          onSave,
        })
      );
    });
    const amodeSelect = container.querySelector('[data-testid="qbank-detail-amode-select"]') as HTMLSelectElement;
    act(() => {
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!;
      setter.call(amodeSelect, 'MCQ_OMR');
      amodeSelect.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(container.querySelector('[data-testid="qbank-detail-opt-text-0-input"]')).not.toBeNull();
  });

  it('InlineQuestionTypeEditors uses radio for SINGLE_CHOICE, avoids duplicate option IDs & supports MULTIPLE_RESPONSE WRITTEN', () => {
    let latestOptions: any[] = [];
    const TestOptions: React.FC = () => {
      const [opts, setOpts] = useState([
        { id: 'opt-a', label: 'A', text: 'A', isCorrect: true },
        { id: 'opt-b', label: 'B', text: 'B', isCorrect: false },
        { id: 'opt-c', label: 'C', text: 'C', isCorrect: false },
        { id: 'opt-d', label: 'D', text: 'D', isCorrect: false },
      ]);
      const [corrId, setCorrId] = useState('opt-a');
      const [corrIds, setCorrIds] = useState(['opt-a', 'opt-b']); // stale multi IDs
      latestOptions = opts;
      return React.createElement(InlineQuestionTypeEditors, {
        q: makeQuestion({ id: 'q-inline-1' }) as any,
        editQuestionType: 'SINGLE_CHOICE',
        editAnswerMode: 'MCQ_OMR',
        editStatements: [],
        setEditStatements: () => {},
        editShortAnswer: '',
        setEditShortAnswer: () => {},
        editMatchingPairs: [],
        setEditMatchingPairs: () => {},
        editSampleAnswer: '',
        setEditSampleAnswer: () => {},
        editEssayRubric: [],
        setEditEssayRubric: () => {},
        editOptions: opts,
        setEditOptions: setOpts,
        editCorrectId: corrId,
        setEditCorrectId: setCorrId,
        editCorrectIds: corrIds,
        setEditCorrectIds: setCorrIds,
        editAnswerLines: 3,
        setEditAnswerLines: () => {},
        editAnswerLineSpacing: 'normal',
        setEditAnswerLineSpacing: () => {},
        editAnswerLineWidthPct: 100,
        setEditAnswerLineWidthPct: () => {},
        setActiveFocusField: () => {},
      });
    };

    act(() => {
      root.render(React.createElement(TestOptions));
    });
    const firstInput = container.querySelector(
      '[data-testid="qbank-preview-edit-opt-correct-q-inline-1-0-input"]'
    ) as HTMLInputElement;
    expect(firstInput.type).toBe('radio');

    // Remove opt-b, then add new option -> must NOT collide with opt-d
    act(() => {
      (container.querySelector('[data-testid="qbank-preview-edit-opt-remove-q-inline-1-1-btn"]') as HTMLButtonElement).click();
    });
    act(() => {
      (container.querySelector('[data-testid="qbank-preview-edit-add-opt-q-inline-1-btn"]') as HTMLButtonElement).click();
    });
    const ids = latestOptions.map((o) => o.id);
    expect(new Set(ids).size).toBe(ids.length);

    // MULTIPLE_RESPONSE in WRITTEN mode renders sample textarea
    act(() => {
      root.render(
        React.createElement(InlineQuestionTypeEditors, {
          q: makeQuestion({ id: 'q-mr-in' }) as any,
          editQuestionType: 'MULTIPLE_RESPONSE',
          editAnswerMode: 'WRITTEN',
          editStatements: [],
          setEditStatements: () => {},
          editShortAnswer: '',
          setEditShortAnswer: () => {},
          editMatchingPairs: [],
          setEditMatchingPairs: () => {},
          editSampleAnswer: 'Đáp án mẫu MR',
          setEditSampleAnswer: () => {},
          editEssayRubric: [],
          setEditEssayRubric: () => {},
          editOptions: [],
          setEditOptions: () => {},
          editCorrectId: '',
          setEditCorrectId: () => {},
          editCorrectIds: [],
          setEditCorrectIds: () => {},
          editAnswerLines: 2,
          setEditAnswerLines: () => {},
          editAnswerLineSpacing: 'normal',
          setEditAnswerLineSpacing: () => {},
          editAnswerLineWidthPct: 100,
          setEditAnswerLineWidthPct: () => {},
          setActiveFocusField: () => {},
        })
      );
    });
    expect(
      container.querySelector('[data-testid="qbank-preview-edit-multi-sample-q-mr-in-textarea"]')
    ).not.toBeNull();
  });

  it('useSectionStructureDraft handleMoveQuestionInside stays strictly within its section', () => {
    let api!: ReturnType<typeof useSectionStructureDraft>;
    const initial: Question[] = [
      makeQuestion({ id: 's1-q1', sectionTitle: 'PHẦN I' }),
      makeQuestion({ id: 's1-q2', sectionTitle: 'PHẦN I' }),
      makeQuestion({ id: 's2-q1', sectionTitle: 'PHẦN II' }),
      makeQuestion({ id: 's2-q2', sectionTitle: 'PHẦN II' }),
    ];

    const Harness: React.FC = () => {
      api = useSectionStructureDraft({
        isOpen: true,
        questions: initial,
        examStandard: 'standard',
        paperConfig: { showPoints: true } as any,
        onApplyQuestions: () => {},
        onExamStandardChange: () => {},
        onPaperConfigChange: () => {},
        onClose: () => {},
      });
      return null;
    };

    act(() => {
      root.render(React.createElement(Harness));
    });

    // Moving first item of Section II up must NOT cross into Section I
    act(() => {
      api.handleMoveQuestionInside('s2-q1', -1);
    });
    expect(api.draftQuestions.map((q) => q.id)).toEqual(['s1-q1', 's1-q2', 's2-q1', 's2-q2']);

    // Moving second item of Section II up swaps only within Section II
    act(() => {
      api.handleMoveQuestionInside('s2-q2', -1);
    });
    expect(api.draftQuestions.map((q) => q.id)).toEqual(['s1-q1', 's1-q2', 's2-q2', 's2-q1']);
  });
});
