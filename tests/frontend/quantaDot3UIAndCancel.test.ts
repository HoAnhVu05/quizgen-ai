import { describe, expect, it, vi, beforeEach } from 'vitest';
import uiVerbs from '../../src/config/quantaUIVerbs.json';
import {
  requestQuantaConfirmation,
  resolveQuantaConfirmation,
} from '../../src/utils/quantaConfirmBus';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';
import { registerUiCommands } from '../../src/services/quantaCommands/uiCommands';
import type { CommandHandler } from '../../src/services/quantaCommandRegistry';

describe('Đợt 3A — UI Verbs Single Source, select_item & Confirm Bus Dedup', () => {
  const handlers = new Map<string, CommandHandler>();

  beforeEach(() => {
    handlers.clear();
    const runFn = async (id: string, params?: any) => {
      const h = handlers.get(id);
      if (!h) return { ok: false, status: 'not_found', error: `Missing ${id}` };
      return await h(params);
    };
    registerUiCommands((id, h) => {
      handlers.set(id, h);
      return () => handlers.delete(id);
    }, runFn);
    vi.restoreAllMocks();
  });

  it('3A.1: ui.interact select_item ưu tiên targetName/elementId thay vì kind', async () => {
    const spy = vi
      .spyOn(QuantaTreeRunner, 'selectDynamicItem')
      .mockResolvedValue({ ok: true, id: 'dm-1795172998430', label: 'Nguyễn Văn Tân' } as any);

    const interactHandler = handlers.get('ui.interact');
    expect(interactHandler).toBeDefined();

    const res = await interactHandler!({
      actionType: 'select_item',
      targetName: 'qgroup-conversation-item',
      documentName: 'qgroup-conversation-item',
      itemId: 'dm-1795172998430',
      kind: 'qgroup',
      targetScreen: 'qgroup',
      skipVisual: true,
    });

    expect(res.ok).toBe(true);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.calls[0][0]).toBe('qgroup-conversation-item');
    expect(spy.mock.calls[0][1]).toBe('dm-1795172998430');
  });

  it('3A.1: ui.openView fallback khi nhận động từ trong interactVerbs (select_item)', async () => {
    const spy = vi
      .spyOn(QuantaTreeRunner, 'selectDynamicItem')
      .mockResolvedValue({ ok: true, id: 'dm-1795172998430', label: 'Nguyễn Văn Tân' } as any);

    expect(uiVerbs.interactVerbs).toContain('select_item');
    const openViewHandler = handlers.get('ui.openView');
    expect(openViewHandler).toBeDefined();

    const res = await openViewHandler!({
      actionType: 'select_item',
      targetName: 'qgroup-conversation-item',
      itemId: 'dm-1795172998430',
      kind: 'qgroup',
      targetScreen: 'qgroup',
      skipVisual: true,
    });

    expect(res.ok).toBe(true);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.calls[0][0]).toBe('qgroup-conversation-item');
    expect(spy.mock.calls[0][1]).toBe('dm-1795172998430');
  });

  it('3A.3: requestQuantaConfirmation dedup cùng sessionId (không auto-resolve false)', async () => {
    const p1 = requestQuantaConfirmation({
      sessionId: 'sess-dot3-dup-1',
      title: 'Xác nhận gửi tin nhắn hàng loạt',
      summary: 'Test dedup',
      dangerLevel: 'danger',
    });
    const p2 = requestQuantaConfirmation({
      sessionId: 'sess-dot3-dup-1',
      title: 'Xác nhận gửi tin nhắn hàng loạt',
      summary: 'Test dedup',
      dangerLevel: 'danger',
    });

    expect(p1).toBe(p2);
    resolveQuantaConfirmation(false);
    expect(await p1).toBe(false);
    expect(await p2).toBe(false);

    // Gọi lại lần nữa cho sessionId đã settle => không mở lại modal cũ (trả false ngay)
    const p3 = requestQuantaConfirmation({
      sessionId: 'sess-dot3-dup-1',
      title: 'Xác nhận gửi tin nhắn hàng loạt',
      summary: 'Test settled',
      dangerLevel: 'danger',
    });
    expect(await p3).toBe(false);
  });
});
