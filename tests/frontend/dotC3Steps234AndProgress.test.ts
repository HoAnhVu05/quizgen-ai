import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  computeBatchUploadProgress,
  mergeMonotonicDocList,
} from '../../src/components/textbook/useTextbookDocuments';
import {
  applyNormalizedQuestionPatch,
  normalizeQuestionPatch,
  toApiQuestionPatchBody,
} from '../../src/utils/questionPatchNormalizer';
import { buildExamVariants } from '../../src/components/questionbank/examShuffleUtils';
import { distribute10Points } from '../../src/components/questionbank/SectionStructureModal';
import { filterBankEligibleQuestions } from '../../src/components/QuestionBankScreen';
import { Question } from '../../src/types';

function makeMcq(id: string, overrides: Partial<Question> = {}): Question {
  return {
    id,
    textbookName: 'GiaoTrinh_Test.pdf',
    chapter: 'Chương 1',
    bloomLevel: 'Thông hiểu',
    question: `Câu hỏi ${id}`,
    questionType: 'SINGLE_CHOICE',
    answerMode: 'MCQ_OMR',
    options: [
      { id: 'opt-a', label: 'A', text: 'Đáp án A', isCorrect: true },
      { id: 'opt-b', label: 'B', text: 'Đáp án B', isCorrect: false },
      { id: 'opt-c', label: 'C', text: 'Đáp án C', isCorrect: false },
      { id: 'opt-d', label: 'D', text: 'Đáp án D', isCorrect: false },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Giải thích mẫu',
    confidenceScore: 0.95,
    status: 'approved',
    createdAt: '2026-12-26T00:00:00Z',
    ...overrides,
  };
}

describe('Đợt C3 — Steps 2/3/4, OMR & Monotonic Upload Progress', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('computeBatchUploadProgress is strictly monotonic across multi-file batches', () => {
    const p1 = computeBatchUploadProgress(0, 2, 100, 0);
    const p2 = computeBatchUploadProgress(1, 2, 0, p1);
    const p3 = computeBatchUploadProgress(1, 2, 40, p2);
    const p4 = computeBatchUploadProgress(1, 2, 100, p3);
    expect(p1).toBe(50);
    expect(p2).toBeGreaterThanOrEqual(p1);
    expect(p3).toBe(70);
    expect(p4).toBe(100);
  });

  it('mergeMonotonicDocList never regresses active upload progress on stale poll responses', () => {
    const prev: any[] = [
      { id: 'doc-1', name: 'Sach.pdf', status: 'extracting', progress: 42 },
      { id: 'doc-2', name: 'Sach2.pdf', status: 'ready', progress: 100 },
    ];
    const incoming: any[] = [
      { id: 'doc-1', name: 'Sach.pdf', status: 'extracting', progress: 30 },
      { id: 'doc-2', name: 'Sach2.pdf', status: 'ready', progress: 100 },
    ];
    const merged = mergeMonotonicDocList(prev, incoming);
    const d1 = merged.find((d: any) => d.id === 'doc-1');
    const d2 = merged.find((d: any) => d.id === 'doc-2');
    expect(d1.progress).toBe(42);
    expect(d2.status).toBe('ready');
    expect(d2.progress).toBe(100);
  });

  it('buildExamVariants uses correctAnswerId as single source of truth even with stale opt.isCorrect', () => {
    const q = makeMcq('q-stale-key', {
      correctAnswerId: 'opt-c',
      options: [
        { id: 'opt-a', label: 'A', text: 'Sai (cờ cũ)', isCorrect: true },
        { id: 'opt-b', label: 'B', text: 'Sai', isCorrect: false },
        { id: 'opt-c', label: 'C', text: 'Đúng thật', isCorrect: false },
        { id: 'opt-d', label: 'D', text: 'Sai', isCorrect: false },
      ],
    });
    const variants = buildExamVariants(['101'], [q], 1, 'UNIVERSITY_ABCD', {
      shuffleMode: 'keep_order',
    });
    const vq = variants['101'][0];
    expect(vq.correctLabel).toBe('C');
    expect(vq.options.find((o) => o.id === 'opt-c')?.isCorrect).toBe(true);
    expect(vq.options.find((o) => o.id === 'opt-a')?.isCorrect).toBe(false);
  });

  it('normalizeQuestionPatch & applyNormalizedQuestionPatch sync options[].isCorrect and preserve passageData/sectionId', () => {
    const orig = makeMcq('q-norm', {
      sectionId: 'sec-1',
      sectionOrder: 1,
      passageData: { id: 'p-1', title: 'Đoạn đọc', content: 'Nội dung đoạn văn' },
    });
    const updated = applyNormalizedQuestionPatch(orig, {
      correctAnswerId: 'opt-b',
      sectionId: 'sec-2',
      sectionOrder: 2,
      passageData: { id: 'p-1', title: 'Đoạn đọc mới', content: 'Nội dung mới' },
    });
    expect(updated.correctAnswerId).toBe('opt-b');
    expect(updated.options.find((o) => o.id === 'opt-b')?.isCorrect).toBe(true);
    expect(updated.options.find((o) => o.id === 'opt-a')?.isCorrect).toBe(false);
    expect(updated.sectionId).toBe('sec-2');
    expect(updated.sectionOrder).toBe(2);
    expect(updated.passageData?.title).toBe('Đoạn đọc mới');

    const normToEssay = normalizeQuestionPatch({ questionType: 'ESSAY', sampleAnswer: 'Mẫu trả lời' }, 'SINGLE_CHOICE');
    const apiBody = toApiQuestionPatchBody(normToEssay, true);
    expect(apiBody.options).toEqual([]);
    expect(apiBody.correctAnswerId).toBe('');
    expect(apiBody.sampleAnswer).toBe('Mẫu trả lời');
  });

  it('filterBankEligibleQuestions keeps only approved/locked_for_exam and never falls back to rejected', () => {
    const allRejected = [
      makeMcq('r1', { status: 'rejected' }),
      makeMcq('p1', { status: 'pending' }),
    ];
    expect(filterBankEligibleQuestions(allRejected)).toEqual([]);

    const mixed = [
      makeMcq('a1', { status: 'approved' }),
      makeMcq('l1', { status: 'locked_for_exam' }),
      makeMcq('r2', { status: 'rejected' }),
      makeMcq('p2', { status: 'pending' }),
    ];
    expect(filterBankEligibleQuestions(mixed).map((q) => q.id)).toEqual(['a1', 'l1']);
  });

  it('distribute10Points totals strictly 10.00 for 30 and 6 questions', () => {
    const q30 = distribute10Points(Array.from({ length: 30 }, (_, i) => ({ id: `q-${i}` })));
    const sum30 = Math.round(q30.reduce((acc, q) => acc + (q.points || 0), 0) * 100) / 100;
    expect(sum30).toBe(10);
    expect(q30.every((q) => (q.points || 0) > 0)).toBe(true);

    const q6 = distribute10Points(Array.from({ length: 6 }, (_, i) => ({ id: `q-${i}` })));
    const sum6 = Math.round(q6.reduce((acc, q) => acc + (q.points || 0), 0) * 100) / 100;
    expect(sum6).toBe(10);
    expect(q6[0].points).toBe(1.67);
    expect(q6[5].points).toBe(1.65);
  });

  it('examCommands supports format=omr and dispatches omrMode to qbank-action', async () => {
    const { registerExamCommands } = await import('../../src/services/quantaCommands/examCommands');
    const handlers = new Map<string, (params?: any) => Promise<any>>();
    registerExamCommands((name, handler) => handlers.set(name, handler));
    const exportHandler = handlers.get('exam.export');
    expect(exportHandler).toBeTypeOf('function');

    const events: any[] = [];
    const listener = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      events.push(detail);
      if (typeof detail?.ack === 'function') {
        detail.ack({ ok: true, status: 'exported' });
      }
    };
    window.addEventListener('quanta:qbank-action', listener);
    try {
      const res = await exportHandler!({
        bankAction: 'export',
        format: 'omr',
        omrMode: 'per_variant',
        viaUi: true,
        executeApi: false,
        skipVisual: true,
        skipNavigate: true,
      });
      expect(res.ok).toBe(true);
      expect(events.length).toBeGreaterThan(0);
      expect(events[0].format).toBe('omr');
      expect(events[0].omrMode).toBe('per_variant');
    } finally {
      window.removeEventListener('quanta:qbank-action', listener);
    }
  });
});
