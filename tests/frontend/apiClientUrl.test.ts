import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { API_BASE, apiClient } from '../../src/services/apiClient';
import { CopilotFab } from '../../src/components/copilot/CopilotFab';
import { ThemeProvider } from '../../src/context/ThemeContext';
import { quantaRecoveryBus } from '../../src/services/quantaRecoveryBus';

describe('Đợt C2 — apiClient URL resolution & CopilotFab nudge removal', () => {
  let root: Root | null = null;
  let host: HTMLDivElement | null = null;

  afterEach(() => {
    if (root) {
      act(() => {
        root?.unmount();
      });
      root = null;
    }
    if (host) {
      host.remove();
      host = null;
    }
    vi.restoreAllMocks();
  });

  it('resolveEndpointUrl never duplicates /api/v1 prefix', () => {
    expect(apiClient.resolveEndpointUrl('/documents/qgroups/upload-attachment')).toBe(
      `${API_BASE}/documents/qgroups/upload-attachment`
    );
    expect(apiClient.resolveEndpointUrl(`${API_BASE}/documents/qgroups/upload-attachment`)).toBe(
      '/api/v1/documents/qgroups/upload-attachment'
    );
    expect(apiClient.resolveEndpointUrl('/api/v1/documents/qgroups/upload-attachment')).toBe(
      '/api/v1/documents/qgroups/upload-attachment'
    );
    expect(apiClient.resolveEndpointUrl('documents/qgroups/upload-attachment')).toBe(
      `${API_BASE}/documents/qgroups/upload-attachment`
    );
    expect(apiClient.resolveEndpointUrl('https://example.com/upload')).toBe('https://example.com/upload');
  });

  it('uploadWithProgress sends single /api/v1 prefix even when caller passes API_BASE', async () => {
    const openedUrls: string[] = [];
    const OriginalXHR = globalThis.XMLHttpRequest;

    class MockXHR {
      public status = 200;
      public statusText = 'OK';
      public responseText = JSON.stringify({ ok: true });
      public upload = { onprogress: null as ((ev: any) => void) | null };
      public onload: (() => void) | null = null;
      public onerror: (() => void) | null = null;
      public open(_method: string, url: string) {
        openedUrls.push(url);
      }
      public setRequestHeader() {}
      public getResponseHeader() {
        return 'application/json';
      }
      public send() {
        setTimeout(() => this.onload?.(), 0);
      }
    }

    vi.stubGlobal('XMLHttpRequest', MockXHR as any);
    try {
      const fd = new FormData();
      fd.append('file', new Blob(['hello'], { type: 'text/plain' }), 'voice.webm');
      const res = await apiClient.uploadWithProgress(`${API_BASE}/documents/qgroups/upload-attachment`, fd);
      expect(res.ok).toBe(true);
      expect(openedUrls).toHaveLength(1);
      expect(openedUrls[0]).toBe('/api/v1/documents/qgroups/upload-attachment');
      expect(openedUrls[0]).not.toContain('/api/v1/api/v1/');
    } finally {
      vi.stubGlobal('XMLHttpRequest', OriginalXHR);
    }
  });

  it('apiClient.post sends single /api/v1 prefix even when caller passes API_BASE', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );
    await apiClient.post(`${API_BASE}/documents/qgroups/upload-attachment`, { hello: 1 });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const reqUrl = String(fetchSpy.mock.calls[0][0]);
    expect(reqUrl).toBe('/api/v1/documents/qgroups/upload-attachment');
    expect(reqUrl).not.toContain('/api/v1/api/v1/');
  });

  it('CopilotFab no longer renders proactive nudge popover or nudge buttons', () => {
    host = document.createElement('div');
    document.body.appendChild(host);
    root = createRoot(host);
    const ref = React.createRef<HTMLDivElement>();

    act(() => {
      root!.render(
        React.createElement(
          ThemeProvider,
          null,
          React.createElement(CopilotFab, {
            fabElementRef: ref,
            fabStyle: { right: 20, bottom: 20 },
            snapSide: 'right',
            isCurrentlyDragging: false,
            isOpen: false,
            activeThemeId: 'default',
            onPointerDown: () => {},
          })
        )
      );
    });

    const nudgeEvents: Event[] = [];
    const listener = (ev: Event) => nudgeEvents.push(ev);
    window.addEventListener('quanta:proactive-help-nudge', listener);
    try {
      act(() => {
        quantaRecoveryBus.notifyProactiveNudge({
          source: 'api_error',
          title: 'Lỗi kết nối (404)',
          detail: 'Not Found',
        });
        window.dispatchEvent(
          new CustomEvent('quanta:proactive-help-nudge', {
            detail: { source: 'api_error', title: 'Lỗi kết nối (404)', detail: 'Not Found', timestamp: Date.now() },
          })
        );
      });
      expect(nudgeEvents).toHaveLength(1);
      expect(host.textContent || '').not.toContain('Quanta thấy có sự cố');
      expect(host.querySelector('[data-testid="copilot-nudge-dismiss-btn"]')).toBeNull();
      expect(host.querySelector('[data-testid="copilot-nudge-assist-btn"]')).toBeNull();
      expect(host.querySelector('[data-testid="copilot-fab-open-btn"]')).not.toBeNull();
    } finally {
      window.removeEventListener('quanta:proactive-help-nudge', listener);
    }
  });
});
