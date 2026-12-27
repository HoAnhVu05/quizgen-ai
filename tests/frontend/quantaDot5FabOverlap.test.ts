import { describe, expect, it } from 'vitest';
import { getDefaultFabStyle } from '../../src/components/copilot/useDraggableFab';

describe('Đợt 5 — CopilotFab default position does not cover Q-Group Send button', () => {
  it('lifts default FAB above the Q-Group composer bar on qgroup screen', () => {
    const qgStyle = getDefaultFabStyle('qgroup');
    const otherStyle = getDefaultFabStyle('dashboard');
    expect(Number.parseInt(String(qgStyle.bottom), 10)).toBeGreaterThanOrEqual(120);
    expect(otherStyle.bottom).toBe('24px');
  });
});
