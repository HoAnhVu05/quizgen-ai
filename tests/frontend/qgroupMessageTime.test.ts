// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { formatMessageTime, resolveMessageDate } from '../../src/components/qgroup/qgroupHelpers';

describe('qgroupHelpers message time formatting', () => {
  it('formats createdAt UTC ISO into browser local time instead of raw UTC timestamp', () => {
    const iso = '2026-12-29T12:22:00Z';
    const expected = new Date(iso).toLocaleTimeString('vi-VN', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    const actual = formatMessageTime({
      id: 'qgmsg-manual',
      createdAt: iso,
      timestamp: '12:22',
    });
    expect(actual).toBe(expected);
  });

  it('recovers timestamp from 13-digit epoch inside legacy message id when createdAt is missing', () => {
    const epochMs = Date.UTC(2026, 11, 29, 12, 23, 0);
    const expected = new Date(epochMs).toLocaleTimeString('vi-VN', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    const dt = resolveMessageDate({ id: `qgmsg-${epochMs}` });
    expect(dt?.getTime()).toBe(epochMs);
    expect(
      formatMessageTime({
        id: `qgmsg-${epochMs}`,
        timestamp: '12:23',
      })
    ).toBe(expected);
  });

  it('falls back to msg.timestamp when neither createdAt nor epoch id exists', () => {
    expect(
      formatMessageTime({
        id: 'msg-1',
        timestamp: '09:15',
      })
    ).toBe('09:15');
  });
});
