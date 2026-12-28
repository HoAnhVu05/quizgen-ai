import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createRoot } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthSplashFallback } from '../../src/components/common/AuthSplashFallback';
import { ScreenFallbackSkeleton } from '../../src/components/common/Skeleton';

describe('AuthSplashFallback & ScreenFallbackSkeleton', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = '';
  });

  it('AuthSplashFallback renders branded QuizGen AI splash with status role', () => {
    const html = renderToStaticMarkup(React.createElement(AuthSplashFallback));
    expect(html).toContain('QuizGen AI');
    expect(html).toContain('role="status"');
    expect(html).toContain('/favicon.png');
  });

  it('ScreenFallbackSkeleton stays hidden before 120ms and renders after 120ms', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    const root = createRoot(container);

    act(() => {
      root.render(React.createElement(ScreenFallbackSkeleton, { screen: 'qgroup' }));
    });
    expect(container.innerHTML).toBe('');

    act(() => {
      vi.advanceTimersByTime(119);
    });
    expect(container.innerHTML).toBe('');

    act(() => {
      vi.advanceTimersByTime(1);
    });
    const el = container.querySelector('[data-skeleton-variant="qgroup"]');
    expect(el).not.toBeNull();
    expect(el?.getAttribute('role')).toBe('status');

    act(() => {
      root.unmount();
    });
  });

  it('ScreenFallbackSkeleton renders distinct layout variants for each major screen', () => {
    const screens = ['qgroup', 'forum', 'upload', 'generate', 'review', 'bank', 'dashboard'] as const;
    const htmlByScreen = new Map<string, string>();

    for (const screen of screens) {
      const html = renderToStaticMarkup(
        React.createElement(ScreenFallbackSkeleton, { screen, delayMs: 0 })
      );
      expect(html).toContain(`data-skeleton-variant="${screen}"`);
      expect(html).toContain('role="status"');
      htmlByScreen.set(screen, html);
    }

    const uniqueLayouts = new Set(htmlByScreen.values());
    expect(uniqueLayouts.size).toBe(screens.length);
  });
});
