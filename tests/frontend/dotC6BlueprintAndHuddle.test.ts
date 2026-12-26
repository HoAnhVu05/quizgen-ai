import { readFileSync } from 'fs';
import { resolve } from 'path';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mockDispatch = vi.fn().mockResolvedValue(true);
const mockGetSnapshot = vi.fn().mockReturnValue({});

vi.mock('../../src/services/quantaUIDispatcher', () => ({
  quantaUIDispatcher: {
    dispatch: (...args: any[]) => mockDispatch(...args),
    getSnapshot: () => mockGetSnapshot(),
  },
}));

vi.mock('../../src/services/quantaNetworkMonitor', () => ({
  QuantaNetworkMonitor: {
    waitForCondition: vi.fn().mockResolvedValue({ element: null }),
  },
}));

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  default: {
    fetch: vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({}),
    }),
  },
}));

import { registerExamCommands } from '../../src/services/quantaCommands/examCommands';
import { registerQGroupCommands } from '../../src/services/quantaCommands/qgroupCommands';

describe('Dot C6 [SCRUM-275] — Blueprint bloomRatio, appendMode & atomic start_huddle', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('forwards bloomRatio and appendMode in exam.generate TRIGGER_GENERATE dispatch', async () => {
    const handlers = new Map<string, (p?: any) => Promise<any>>();
    const register = (id: string, fn: any) => {
      handlers.set(id, fn);
      return () => handlers.delete(id);
    };
    const run = vi.fn(async (id: string, params?: any) => {
      const h = handlers.get(id);
      return h ? h(params) : { ok: true, status: 'ok' };
    });

    registerExamCommands(register, run);
    const handler = handlers.get('exam.generate');
    expect(handler).toBeDefined();

    await handler!({
      bookId: 'tb-1',
      bookName: 'Mạng máy tính',
      questionCount: 5,
      bloomRatio: { know: 0, understand: 0, apply: 100, analyze: 0 },
      appendMode: true,
      skipVisual: true,
      skipNavigate: true,
    });

    const triggerCall = mockDispatch.mock.calls.find(
      (c) => c[0]?.type === 'TRIGGER_GENERATE'
    );
    expect(triggerCall).toBeTruthy();
    expect(triggerCall![0].payload.bloomRatio).toMatchObject({
      know: 0,
      understand: 0,
      apply: 100,
      analyze: 0,
    });
    expect(triggerCall![0].payload.appendMode).toBe(true);
  });

  it('routes qgroup.chatManage(action="start_huddle") through openView -> select_item -> wait_for -> click huddle btn', async () => {
    const handlers = new Map<string, (p?: any) => Promise<any>>();
    const calls: Array<{ id: string; params: any }> = [];
    const register = (id: string, fn: any) => {
      handlers.set(id, fn);
      return () => handlers.delete(id);
    };
    const run = vi.fn(async (id: string, params?: any) => {
      calls.push({ id, params });
      return { ok: true, status: 'ok' };
    });

    registerQGroupCommands(register, run);
    const handler = handlers.get('qgroup.chatManage');
    expect(handler).toBeDefined();

    const res = await handler!({
      action: 'start_huddle',
      targetId: 'dm-friend-1',
      targetName: 'Thầy Minh',
      targetEmail: 'minh@uth.edu.vn',
    });

    expect(res.ok).toBe(true);
    expect(res.status).toBe('huddle_started');
    expect(calls.some((c) => c.id === 'qgroup.sendMessage')).toBe(false);
    expect(calls.map((c) => `${c.id}:${c.params?.actionType || c.params?.screen}`)).toEqual([
      'ui.openView:qgroup',
      'ui.interact:select_item',
      'ui.interact:wait_for',
      'ui.interact:click',
    ]);
    expect(calls[3].params.elementId).toBe('qgroup-header-huddle-btn');
  });

  it('useWorkspaceQuestionsSync handleGenerateSuccess supports append merge with unique IDs and localStorage persistence', () => {
    const wsSrc = readFileSync(resolve(__dirname, '../../src/hooks/useWorkspaceQuestionsSync.ts'), 'utf-8');
    expect(wsSrc).toContain('opts?: { append?: boolean }');
    expect(wsSrc).toContain('const existingIds = new Set(questions.map');
    expect(wsSrc).toContain('return [...questions, ...newQuestions.map');
    expect(wsSrc).toContain('localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(next))');
    expect(wsSrc).toContain('persistQuestions(merged)');
  });

  it('useAIGenerationJob passes effBloomRatioPct to blueprint and forwards { append: true } on appendMode', () => {
    const aiSrc = readFileSync(resolve(__dirname, '../../src/components/aigen/useAIGenerationJob.ts'), 'utf-8');
    expect(aiSrc).toContain('const shouldAppend = Boolean(overrideObj?.appendMode);');
    expect(aiSrc).toContain('effBloomRatioPct');
    expect(aiSrc).toContain("p.onGenerateSuccess(mappedQuestions, undefined, shouldAppend ? { append: true } : undefined);");
  });
});
