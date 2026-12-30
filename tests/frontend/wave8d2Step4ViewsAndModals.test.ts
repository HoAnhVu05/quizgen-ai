import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SavedExamsModal } from '../../src/components/questionbank/SavedExamsModal';
import { ExportConfigModal } from '../../src/components/questionbank/ExportConfigModal';
import { ExamAnalyticsView } from '../../src/components/questionbank/ExamAnalyticsView';
import { QuestionPaperItemView } from '../../src/components/questionbank/QuestionPaperItemView';
import type { Question } from '../../src/types';
import type { SavedExamItem } from '../../src/components/questionbank/types';

const mockApiFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  resolveImageUrl: (u: string) => u,
  default: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
  apiClient: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
}));

const makeQ = (id: string, overrides: Partial<Question> = {}): Question => ({
  id,
  textbookName: 'VatLy.pdf',
  chapter: 'Chương 1',
  bloomLevel: 'Nhận biết',
  question: `Câu hỏi ${id}`,
  questionType: 'SINGLE_CHOICE',
  answerMode: 'MCQ_OMR',
  options: [
    { id: 'A', label: 'A', text: '1' },
    { id: 'B', label: 'B', text: '2' },
    { id: 'C', label: 'C', text: '3' },
    { id: 'D', label: 'D', text: '4' },
  ],
  correctAnswerId: 'A',
  explanation: '',
  confidenceScore: 95,
  status: 'approved',
  ...overrides,
});

async function flushPromises(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe('Wave 8D-2 — Secondary Step 4 Views & Modals', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockApiFetch.mockReset();
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.restoreAllMocks();
  });

  it('1. SavedExamsModal renders MATCHING pairs, SHORT_ANSWER "0", encodes exam.id, and Escape steps back before closing', async () => {
    const onClose = vi.fn();
    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        questions: [
          makeQ('qm', {
            questionType: 'MATCHING',
            matchingPairs: [{ id: 'p1', leftText: 'TCP', rightText: 'Tin cậy' }],
            options: [],
          }),
          makeQ('qs', {
            questionType: 'SHORT_ANSWER',
            shortAnswer: '0',
            options: [],
          }),
        ],
      }),
    });

    const exam: SavedExamItem = {
      id: 'ex/1?v=2',
      title: 'Đề giữa kỳ',
      subject: 'Mạng máy tính',
      university: 'UTH',
      faculty: 'CNTT',
      durationMinutes: 60,
      questionCount: 2,
      examCodes: ['101'],
      createdAt: '30/12/2026',
    };

    await act(async () => {
      root.render(
        React.createElement(SavedExamsModal, {
          isOpen: true,
          onClose,
          savedExams: [exam],
          onLoadExam: vi.fn(),
          onDeleteExam: vi.fn(),
        })
      );
    });

    const previewBtn = container.querySelector('[data-testid="qbank-saved-preview-ex/1?v=2-btn"]') as HTMLButtonElement;
    await act(async () => { previewBtn.click(); });
    await flushPromises();

    expect(mockApiFetch).toHaveBeenCalledWith('/api/v1/exams/ex%2F1%3Fv%3D2');
    expect(container.textContent).toContain('TCP');
    expect(container.textContent).toContain('Tin cậy');
    expect(container.textContent).toContain('Đáp án ngắn: 0');

    // First Escape returns from preview to list without closing modal
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(onClose).not.toHaveBeenCalled();
    expect(container.querySelector('[data-testid="qbank-saved-preview-back-btn"]')).toBeNull();

    // Second Escape closes modal
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('2. ExportConfigModal normalizes stale zip/OMR flags and blocks closing while exporting', async () => {
    const onConfirm = vi.fn();
    const onClose = vi.fn();

    await act(async () => {
      root.render(
        React.createElement(ExportConfigModal, {
          isOpen: true,
          initialAction: 'pdf',
          availableCodes: ['101', '102'],
          activeExamCode: '101',
          hasOmrQuestions: true,
          omrCount: 10,
          writtenCount: 2,
          defaultPartScope: 'all',
          defaultIncludeOmr: true,
          isExporting: false,
          onClose,
          onConfirm,
        })
      );
    });

    // Pick ZIP while 2 codes selected, then switch back to 1 code -> must emit mergeMode: 'single'
    await act(async () => {
      (container.querySelector('[data-testid="qbank-export-modal-merge-zip-btn"]') as HTMLButtonElement).click();
    });
    await act(async () => {
      (container.querySelector('[data-testid="qbank-export-modal-select-current-btn"]') as HTMLButtonElement).click();
    });
    await act(async () => {
      (container.querySelector('[data-testid="qbank-export-modal-confirm-btn"]') as HTMLButtonElement).click();
    });
    expect(onConfirm).toHaveBeenLastCalledWith(expect.objectContaining({ mergeMode: 'single', selectedCodes: ['101'] }));

    // Switch action to moodle_xml -> includeOmrSheet MUST be false even when defaultIncludeOmr=true
    await act(async () => {
      root.render(
        React.createElement(ExportConfigModal, {
          isOpen: true,
          initialAction: 'moodle_xml',
          availableCodes: ['101'],
          activeExamCode: '101',
          hasOmrQuestions: true,
          defaultIncludeOmr: true,
          isExporting: true,
          onClose,
          onConfirm,
        })
      );
    });
    const cancelBtn = container.querySelector('[data-testid="qbank-export-modal-cancel-btn"]') as HTMLButtonElement;
    expect(cancelBtn.disabled).toBe(true);
    await act(async () => { cancelBtn.click(); });
    expect(onClose).not.toHaveBeenCalled();

    await act(async () => {
      root.render(
        React.createElement(ExportConfigModal, {
          isOpen: true,
          initialAction: 'moodle_xml',
          availableCodes: ['101'],
          activeExamCode: '101',
          hasOmrQuestions: true,
          defaultIncludeOmr: true,
          isExporting: false,
          onClose,
          onConfirm,
        })
      );
    });
    await act(async () => {
      (container.querySelector('[data-testid="qbank-export-modal-confirm-btn"]') as HTMLButtonElement).click();
    });
    expect(onConfirm).toHaveBeenLastCalledWith(expect.objectContaining({ action: 'moodle_xml', includeOmrSheet: false }));
  });

  it('3. ExamAnalyticsView sums Bloom percentages strictly to 100% and avoids double-counting formula+image KPI', async () => {
    const qs: Question[] = [
      makeQ('q1', { bloomLevel: 'Nhận biết', question: 'Tính $x^2$', hasImage: true, imageUrl: '/img/1.png' }),
      makeQ('q2', { bloomLevel: 'Nhận biết' }),
      makeQ('q3', { bloomLevel: 'Nhận biết' }),
      makeQ('q4', { bloomLevel: 'Thông hiểu' }),
      makeQ('q5', { bloomLevel: 'Thông hiểu' }),
      makeQ('q6', { bloomLevel: 'Thông hiểu' }),
      makeQ('q7', { bloomLevel: 'Vận dụng' }),
      makeQ('q8', { bloomLevel: 'Vận dụng' }),
      makeQ('q9', { bloomLevel: 'Vận dụng' }),
    ];

    await act(async () => {
      root.render(React.createElement(ExamAnalyticsView, { questions: qs, examDuration: 60, subjectName: 'Toán' }));
    });

    const text = container.textContent || '';
    // 3/3/3/0 -> 34%/33%/33%/0% (sums to 100%, NEVER phantom Phân tích > 0%)
    expect(text).toContain('34%');
    expect(text).toContain('33%');
    expect(text).toContain('0%');
    // 1 question with both formula AND image -> KPI shows "1" (1 công thức · 1 hình ảnh), not "2"
    expect(text).toContain('1 công thức · 1 hình ảnh');
    expect(text).toContain('Toán & Sơ đồ11 công thức · 1 hình ảnh');
  });

  it('4. QuestionPaperItemView falls back empty shortAnswer to sampleAnswer and uses displayNum in image fallback', async () => {
    const q = makeQ('q-short', {
      questionType: 'SHORT_ANSWER',
      answerMode: 'WRITTEN',
      shortAnswer: '   ',
      sampleAnswer: '$42$',
      imageUrl: '/missing.png',
    });

    await act(async () => {
      root.render(
        React.createElement(QuestionPaperItemView, {
          q: q as any,
          index: 9,
          displayNum: 2,
          qMode: 'WRITTEN',
          isWrittenQ: true,
          isEn: false,
          brokenImage: true,
          onImageError: vi.fn(),
          onImageClick: vi.fn(),
          onStartEdit: vi.fn(),
          pendingDeleteQId: null,
          setPendingDeleteQId: vi.fn(),
        })
      );
    });

    const text = container.textContent || '';
    expect(text).toContain('Sơ đồ câu 2');
    expect(text).not.toContain('Sơ đồ câu 10');
    expect(text).toContain('42');
  });
});
