import React from 'react';
import { readFileSync } from 'fs';
import { resolve } from 'path';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ToastContainer } from '../../src/components/ToastContainer';

describe('Đợt 5B — Toast overlap & ChannelSettings reachability fixes', () => {
  it('positions ToastContainer away from top-right ChatHeader action buttons', () => {
    const html = renderToStaticMarkup(
      React.createElement(ToastContainer, {
        toasts: [{ id: 't1', type: 'warning', title: 'Test', message: 'Check overlap' }],
        onDismiss: () => {},
      })
    );
    expect(html).not.toContain('top-5 right-5');
    expect(html).toContain('bottom-5 right-5');
    expect(html).toContain('pointer-events-none');
  });

  it('wires qgroup-menu-channel-settings-btn to onOpenChannelSettings inside ChatHeader.tsx', () => {
    const src = readFileSync(resolve(process.cwd(), 'src/components/qgroup/ChatHeader.tsx'), 'utf8');
    expect(src).toContain('data-testid="qgroup-menu-channel-settings-btn"');
    expect(src).toContain('onOpenChannelSettings()');
  });
});
