import React from 'react';
import { readFileSync } from 'fs';
import { resolve } from 'path';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  allocateBloomByRatio,
  normalizeResumedJobQuestions,
  resolveEffectiveBloomRatioPct,
  scaleBloomToTotal,
} from '../../src/components/aigen/aigenJobHelpers';
import { buildCustomBlueprintFromSpec } from '../../src/components/aigen/blueprintSpecBuilder';
import {
  fetchChaptersForBook,
  fetchMyAndSharedDocuments,
  resolveSinglePersistedDocument,
} from '../../src/components/aigen/aigenDocFetchHelpers';
import {
  extractRecordTimestamp,
  useGenerationHistory,
} from '../../src/components/aigen/useGenerationHistory';
import { useBlueprintDraft } from '../../src/components/aigen/useBlueprintDraft';
import type { ExamBlueprint } from '../../src/types/examBlueprint';

const mockApiFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  default: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
  apiClient: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
}));

const baseBlueprint: ExamBlueprint = {
  id: 'bp-base',
  title: 'Đề chuẩn',
  subject: 'Môn học',
  durationMinutes: 60,
  totalScore: 10,
  examStandard: 'UNIVERSITY_ABCD',
  sections: [
    {
      id: 'sec-1',
      order: 1,
      title: 'PHẦN I: TRẮC NGHIỆM KHÁCH QUAN',
      instruction: 'Chọn đáp án đúng.',
      questionType: 'SINGLE_CHOICE',
      answerMode: 'MCQ_OMR',
      scorePerQuestion: 0.5,
      totalQuestions: 10,
      questions: [],
    },
    {
      id: 'sec-2',
      order: 2,
      title: 'PHẦN II: TỰ LUẬN',
      instruction: 'Trình bày lời giải.',
      questionType: 'ESSAY',
      answerMode: 'WRITTEN',
      scorePerQuestion: 1.0,
      totalQuestions: 5,
      questions: [],
    },
  ],
};

async function flushPromises(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe('Wave 8C-2 — Frontend Step 2 AI Generation Studio', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockApiFetch.mockReset();
    localStorage.clear();
    sessionStorage.clear();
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

  it('1. allocateBloomByRatio, scaleBloomToTotal & resolveEffectiveBloomRatioPct keep zero weights strictly 0', () => {
    // Previously 100 - 33 - 33 - 33 invented phantom phanTich: 1%
    const pct = resolveEffectiveBloomRatioPct(
      undefined,
      { nhanBiet: 3, thongHieu: 3, vanDung: 3, phanTich: 0 },
      9,
      { nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 }
    );
    expect(pct.phanTich).toBe(0);
    expect(pct.nhanBiet + pct.thongHieu + pct.vanDung + pct.phanTich).toBe(100);

    // Previously ratio.know || 25 turned 0 into 25!
    const applyOnly = allocateBloomByRatio(10, {
      nhanBiet: 0,
      thongHieu: 0,
      vanDung: 100,
      phanTich: 0,
    });
    expect(applyOnly).toEqual({ nhanBiet: 0, thongHieu: 0, vanDung: 10, phanTich: 0 });

    const scaled40 = scaleBloomToTotal(40, { nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 });
    expect(scaled40).toEqual({ nhanBiet: 12, thongHieu: 16, vanDung: 8, phanTich: 4 });
  });

  it('2. buildCustomBlueprintFromSpec preserves snake_case score_per_question and labels GROUP_PASSAGE properly', () => {
    const built = buildCustomBlueprintFromSpec(
      {
        sections: [
          { question_type: 'GROUP_PASSAGE', total_questions: 5, score_per_question: 0.4 },
          { question_type: 'ESSAY', total_questions: 2, score_per_question: 4.0 },
        ],
      },
      baseBlueprint,
      { nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 },
      7
    );
    expect(built).toBeDefined();
    expect(built!.sections[0].questionType).toBe('GROUP_PASSAGE');
    expect(built!.sections[0].title).toContain('ĐỌC HIỂU / ĐỤC LỖ');
    expect(built!.sections[0].scorePerQuestion).toBe(0.4);
    expect(built!.sections[1].scorePerQuestion).toBe(4.0);
  });

  it('3. normalizeResumedJobQuestions converts raw snake_case questions cleanly', () => {
    const out = normalizeResumedJobQuestions(
      [
        {
          id: 'q-raw-1',
          question_text: 'Giao thức TCP hoạt động ở tầng nào?',
          question_type: 'SINGLE_CHOICE',
          bloom_level: 'Nhận biết',
          options: [
            { id: 'A', text: 'Tầng vật lý' },
            { id: 'B', text: 'Tầng giao vận' },
            { id: 'C', text: 'Tầng mạng' },
            { id: 'D', text: 'Tầng ứng dụng' },
          ],
          correct_answer_id: 'B',
          explanation: 'TCP thuộc tầng Transport.',
        },
      ],
      'MangMayTinh.pdf',
      'Chương 3'
    );
    expect(out).toHaveLength(1);
    expect(out[0].textbookName).toBe('MangMayTinh.pdf');
    expect(out[0].chapter).toBe('Chương 3');
    expect(out[0].question).toContain('TCP');
    expect(out[0].correctAnswerId).toBe('B');
    expect(out[0].options.find((o) => o.id === 'B')?.isCorrect).toBe(true);
    expect(out[0].options.find((o) => o.id === 'A')?.isCorrect).toBe(false);
  });

  it('4. aigenDocFetchHelpers preserves versionCount=1 and encodes IDs safely', async () => {
    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ id: 'doc-single', name: 'SachDon.pdf', versionCount: 1, totalPages: 40, chaptersCount: 3 }),
    });
    const resolved = await resolveSinglePersistedDocument('/api/v1', 'doc-single');
    expect(resolved?.versionCount).toBe(1);

    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ chapters: ['Chương 1'] }),
    });
    await fetchChaptersForBook('/api/v1', 'doc/1?x=2');
    expect(mockApiFetch).toHaveBeenLastCalledWith('/api/v1/documents/documents/doc%2F1%3Fx%3D2');

    mockApiFetch.mockResolvedValue({ ok: true, json: async () => [] });
    await fetchMyAndSharedDocuments('/api/v1', { id: 'u/1&a=2', email: 'a@b.vn' } as any, 'cache-key');
    expect(String(mockApiFetch.mock.calls.find((c) => String(c[0]).includes('scope=my'))?.[0])).toContain(
      'user_id=u%2F1%26a%3D2'
    );
  });

  it('5. useGenerationHistory deletes backend jobId (not local gen-<ts> id) and sorts chronologically desc', async () => {
    const localOlder = {
      id: 'gen-1700000000000',
      jobId: 'job-uuid-old',
      documentId: 'doc-1',
      documentName: 'Cũ.pdf',
      chapters: ['C1'],
      bloomDistribution: { nhanBiet: 1, thongHieu: 0, vanDung: 0, phanTich: 0 },
      totalQuestions: 1,
      questions: [],
      createdAt: '10:00 01/01/2025',
      status: 'success' as const,
    };
    localStorage.setItem('quizgen_generation_history_u1', JSON.stringify([localOlder]));

    mockApiFetch.mockImplementation(async (url: string, init?: RequestInit) => {
      if (init?.method === 'DELETE') return { ok: true, json: async () => ({}) };
      if (String(url).includes('/ai/history')) {
        return {
          ok: true,
          json: async () => [
            {
              id: 'job-uuid-new',
              documentId: 'doc-2',
              documentName: 'Mới.pdf',
              chapters: ['C2'],
              totalGenerated: 5,
              createdAt: '2026-12-30T10:00:00Z',
              status: 'completed',
            },
          ],
        };
      }
      return { ok: true, json: async () => ({}) };
    });

    let hookApi: ReturnType<typeof useGenerationHistory> | null = null;
    const Harness = () => {
      hookApi = useGenerationHistory('/api/v1', { id: 'u1' } as any, vi.fn());
      return null;
    };
    await act(async () => {
      root.render(React.createElement(Harness));
    });
    await flushPromises();

    // Newest API record comes before older local gen-1700000000000 record!
    expect(hookApi!.generationHistory.map((r) => r.documentName)).toEqual(['Mới.pdf', 'Cũ.pdf']);
    expect(extractRecordTimestamp(hookApi!.generationHistory[0])).toBeGreaterThan(
      extractRecordTimestamp(hookApi!.generationHistory[1])
    );

    await act(async () => {
      hookApi!.deleteHistoryRecord('gen-1700000000000');
    });
    await flushPromises();

    const deleteCall = mockApiFetch.mock.calls.find((c) => c[1]?.method === 'DELETE');
    expect(deleteCall?.[0]).toBe('/api/v1/ai/history/job-uuid-old');
  });

  it('6. useBlueprintDraft renumbers auto Roman titles on move and balances to 10 without NaN', async () => {
    let draftApi: ReturnType<typeof useBlueprintDraft> | null = null;
    const Harness = () => {
      draftApi = useBlueprintDraft(true, baseBlueprint, undefined, vi.fn(), vi.fn());
      return null;
    };
    await act(async () => {
      root.render(React.createElement(Harness));
    });

    await act(async () => {
      draftApi!.handleMoveSection(1, 'up');
    });
    expect(draftApi!.sections[0].title).toBe('PHẦN I: TỰ LUẬN');
    expect(draftApi!.sections[0].order).toBe(1);
    expect(draftApi!.sections[1].title).toBe('PHẦN II: TRẮC NGHIỆM KHÁCH QUAN');
    expect(draftApi!.sections[1].order).toBe(2);

    await act(async () => {
      draftApi!.handleBalanceToTen();
    });
    expect(draftApi!.sections.every((s) => Number.isFinite(s.scorePerQuestion) && s.scorePerQuestion > 0)).toBe(true);
    const total = draftApi!.sections.reduce((acc, s) => acc + s.totalQuestions * s.scorePerQuestion, 0);
    expect(total).toBeCloseTo(10, 2);
  });

  it('7. Source guards: useAIGenerationJob, useDocumentChaptersLoader & useAIGenQuantaBridge keep root-cause fixes', () => {
    const jobSrc = readFileSync(resolve(process.cwd(), 'src/components/aigen/useAIGenerationJob.ts'), 'utf8');
    expect(jobSrc).toContain('isGeneratingRef.current');
    expect(jobSrc).toContain('navTimer');
    expect(jobSrc).toContain('normalizeResumedJobQuestions');
    expect(jobSrc).toContain('if (!effBookId)');

    const loaderSrc = readFileSync(resolve(process.cwd(), 'src/components/aigen/useDocumentChaptersLoader.ts'), 'utf8');
    expect(loaderSrc).toContain('inFlightChapterIdsRef');
    expect(loaderSrc).toContain('allocateBloomByRatio');

    const bridgeSrc = readFileSync(resolve(process.cwd(), 'src/components/aigen/useAIGenQuantaBridge.ts'), 'utf8');
    expect(bridgeSrc).toContain('allocateBloomByRatio');
    expect(bridgeSrc).toContain('setPedagogicalPrompt');
  });
});
