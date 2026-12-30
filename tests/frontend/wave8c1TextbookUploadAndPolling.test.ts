import React from 'react';
import { readFileSync } from 'fs';
import { resolve } from 'path';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tryUploadDocumentViaR2 } from '../../src/components/textbook/r2DirectUploadClient';
import { uploadFileSmart } from '../../src/components/textbook/chunkedUploadClient';
import { pollSingleTextbookProgress } from '../../src/components/textbook/textbookPollHelpers';
import { BookLineageModal } from '../../src/components/textbook/BookLineageModal';
import { TextbookReportModal } from '../../src/components/textbook/TextbookReportModal';
import type { TextbookFile } from '../../src/types';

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

vi.mock('../../src/services/quantaCommandRegistry', () => ({
  runCommand: vi.fn().mockResolvedValue({ ok: true, data: { message: 'ok' } }),
}));

const makeFile = (size = 1024, name = 'giao_trinh.pdf') =>
  new File([new Uint8Array(size)], name, { type: 'application/pdf' });

const baseBook: TextbookFile = {
  id: 'doc-a',
  name: 'GiaiTich.pdf',
  size: '2.0 MB',
  totalPages: 120,
  chaptersCount: 5,
  status: 'extracting',
  progress: 40,
  uploadedAt: '30/12/2026',
  lineageId: 'lin-a',
  versionNumber: 1,
  versionCount: 1,
  isActiveVersion: true,
};

async function flushPromises(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe('Wave 8C-1 — Frontend Step 1 Upload, Polling, Moderation & Lineage', () => {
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
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it('1. r2DirectUploadClient: abort during r2/init throws UPLOAD_ABORTED_BY_USER (no fallback)', async () => {
    let abortFn: (() => void) | null = null;
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init?: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
          });
        });
      })
    );

    const promise = tryUploadDocumentViaR2({
      apiBase: '/api/v1',
      file: makeFile(3 * 1024 * 1024),
      headers: { Authorization: 'Bearer tok' },
      scanLanguage: 'auto',
      onProgress: vi.fn(),
      onRegisterAbort: (fn) => {
        abortFn = fn;
      },
    });

    expect(abortFn).toBeTypeOf('function');
    abortFn!();
    await expect(promise).rejects.toThrow('UPLOAD_ABORTED_BY_USER');
  });

  it('2. r2DirectUploadClient: propagates refreshed Authorization from r2/init 401 retry into r2/complete', async () => {
    const seenCompleteAuth: string[] = [];
    let initCalls = 0;

    class OkPutXHR {
      status = 200;
      timeout = 0;
      upload = { onprogress: null as ((ev: any) => void) | null };
      onabort: (() => void) | null = null;
      onerror: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      onload: (() => void) | null = null;
      open() {}
      setRequestHeader() {}
      abort() { this.onabort?.(); }
      send() {
        this.status = 200;
        this.onload?.();
      }
    }
    vi.stubGlobal('XMLHttpRequest', OkPutXHR as any);

    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const hdrs = (init?.headers || {}) as Record<string, string>;
      if (url.endsWith('/r2/init')) {
        initCalls += 1;
        if (initCalls === 1) {
          return new Response(JSON.stringify({ detail: 'expired' }), { status: 401 });
        }
        return new Response(
          JSON.stringify({
            enabled: true,
            upload_id: 'r2-refresh-1',
            put_url: 'https://acct.r2.cloudflarestorage.com/bucket/key',
            content_type: 'application/pdf',
          }),
          { status: 200 }
        );
      }
      if (url.endsWith('/r2/complete')) {
        seenCompleteAuth.push(hdrs.Authorization || '');
        return new Response(JSON.stringify({ id: 'doc-r2-ok', status: 'screening' }), { status: 202 });
      }
      return new Response('{}', { status: 200 });
    });
    vi.stubGlobal('fetch', fetchMock);

    const refreshAuthHeaders = vi.fn(async () => ({ Authorization: 'Bearer refreshed-jwt' }));
    const res = await tryUploadDocumentViaR2({
      apiBase: '/api/v1',
      file: makeFile(3 * 1024 * 1024),
      headers: { Authorization: 'Bearer old-jwt' },
      scanLanguage: 'auto',
      refreshAuthHeaders,
      onProgress: vi.fn(),
      onRegisterAbort: vi.fn(),
    });

    expect(res).toEqual({ fallback: false, data: { id: 'doc-r2-ok', status: 'screening' } });
    expect(refreshAuthHeaders).toHaveBeenCalledTimes(1);
    expect(seenCompleteAuth).toEqual(['Bearer refreshed-jwt']);
  });

  it('3. r2DirectUploadClient: abort during r2/complete throws UPLOAD_ABORTED_BY_USER', async () => {
    let abortFn: (() => void) | null = null;
    class OkPutXHR {
      status = 200;
      timeout = 0;
      upload = { onprogress: null as ((ev: any) => void) | null };
      onabort: (() => void) | null = null;
      onerror: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      onload: (() => void) | null = null;
      open() {}
      setRequestHeader() {}
      abort() { this.onabort?.(); }
      send() {
        this.status = 200;
        this.onload?.();
      }
    }
    vi.stubGlobal('XMLHttpRequest', OkPutXHR as any);

    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith('/r2/init')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                enabled: true,
                upload_id: 'r2-cancel-complete',
                put_url: 'https://acct.r2.cloudflarestorage.com/bucket/key',
                content_type: 'application/pdf',
              }),
              { status: 200 }
            )
          );
        }
        return new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
          });
        });
      })
    );

    const promise = tryUploadDocumentViaR2({
      apiBase: '/api/v1',
      file: makeFile(3 * 1024 * 1024),
      headers: { Authorization: 'Bearer tok' },
      scanLanguage: 'auto',
      onProgress: vi.fn(),
      onRegisterAbort: (fn) => {
        abortFn = fn;
      },
    });

    await new Promise((r) => setTimeout(r, 10));
    abortFn!();
    await expect(promise).rejects.toThrow('UPLOAD_ABORTED_BY_USER');
  });

  it('4. chunkedUploadClient: throws explicit error when chunk/init returns empty uploadId', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({
        ok: true,
        status: 200,
        json: async () => ({ uploadId: '   ', chunkSize: 1024 * 1024, totalChunks: 3 }),
      })) as any
    );

    await expect(
      uploadFileSmart({
        apiBase: '/api/v1',
        file: makeFile(2.5 * 1024 * 1024, 'empty-id.pdf'),
        headers: {},
        scanLanguage: 'vi',
        onRegisterAbort: vi.fn(),
        onProgress: vi.fn(),
      })
    ).rejects.toThrow('không trả về mã phiên tải tệp');
  });

  it('5. chunkedUploadClient: aborts sibling XHRs on fatal 400 and cleans up session once', async () => {
    const deleteCalls: string[] = [];
    let abortedSiblings = 0;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.endsWith('/chunk/init')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ uploadId: 'chk-fatal-400', chunkSize: 1024 * 1024, totalChunks: 3 }),
          } as any;
        }
        if (init?.method === 'DELETE') {
          deleteCalls.push(url);
          return { ok: true, status: 200, json: async () => ({}) } as any;
        }
        return { ok: true, status: 200, json: async () => ({}) } as any;
      }) as any
    );

    class SiblingAbortXHR {
      url = '';
      upload = { onprogress: null as ((e: any) => void) | null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 200;
      responseText = '{}';
      timeout = 0;
      open(_m: string, url: string) {
        this.url = url;
      }
      setRequestHeader() {}
      send() {
        if (this.url.endsWith('/0')) {
          setTimeout(() => {
            this.status = 400;
            this.responseText = JSON.stringify({ detail: 'Invalid chunk signature' });
            this.onload?.();
          }, 5);
        }
        // Chunk 1 stays pending until aborted by fatal error cleanup
      }
      abort() {
        if (this.url.endsWith('/1')) abortedSiblings += 1;
        this.onabort?.();
      }
    }
    vi.stubGlobal('XMLHttpRequest', SiblingAbortXHR as any);

    await expect(
      uploadFileSmart({
        apiBase: '/api/v1',
        file: makeFile(2.5 * 1024 * 1024),
        headers: {},
        scanLanguage: 'vi',
        concurrency: 2,
        onRegisterAbort: vi.fn(),
        onProgress: vi.fn(),
      })
    ).rejects.toThrow('Invalid chunk signature');

    expect(abortedSiblings).toBe(1);
    expect(deleteCalls).toEqual(['/api/v1/documents/upload/chunk/chk-fatal-400']);
  });

  it('6. chunkedUploadClient: sends DELETE cleanup when user aborts during complete phase', async () => {
    const deleteCalls: string[] = [];
    let abortFn: (() => void) | null = null;

    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith('/chunk/init')) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({ uploadId: 'chk-abort-comp', chunkSize: 1024 * 1024, totalChunks: 2 }),
          } as any);
        }
        if (url.endsWith('/complete')) {
          return new Promise((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () => {
              const err = new Error('Aborted');
              err.name = 'AbortError';
              reject(err);
            });
          });
        }
        if (init?.method === 'DELETE') {
          deleteCalls.push(url);
          return Promise.resolve({ ok: true, status: 200, json: async () => ({}) } as any);
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => ({}) } as any);
      }) as any
    );

    class InstantChunkXHR {
      upload = { onprogress: null as ((e: any) => void) | null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 200;
      responseText = '{}';
      timeout = 0;
      open() {}
      setRequestHeader() {}
      send(fd: FormData) {
        const blob = fd.get('file') as Blob;
        this.upload.onprogress?.({ lengthComputable: true, loaded: blob.size, total: blob.size });
        this.onload?.();
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', InstantChunkXHR as any);

    const promise = uploadFileSmart({
      apiBase: '/api/v1',
      file: makeFile(2.1 * 1024 * 1024),
      headers: {},
      scanLanguage: 'vi',
      concurrency: 2,
      onRegisterAbort: (fn) => {
        abortFn = fn;
      },
      onProgress: vi.fn(),
    });

    await new Promise((r) => setTimeout(r, 15));
    abortFn!();
    await expect(promise).rejects.toThrow('UPLOAD_ABORTED_BY_USER');
    expect(deleteCalls).toEqual(['/api/v1/documents/upload/chunk/chk-abort-comp']);
  });

  it('7. pollSingleTextbookProgress: handles snake_case ocr_meta/similar_meta, encodes docId, and clears stale errorMessage on ready', async () => {
    const patchBookAcrossLists = vi.fn();
    const openSimilarConfirmModal = vi.fn();
    const setOcrConfirmBook = vi.fn();

    // Main doc awaiting_lineage_confirm with snake_case similar_meta & special chars in ID
    const simMeta = {
      matchedDocId: 'doc-orig',
      matchedDocName: 'Orig.pdf',
      matchedLineageId: 'lin-orig',
      matchedVersionNumber: 1,
      nextVersionNumber: 2,
      similarityPct: 92,
      containmentPct: 95,
      jaccardPct: 82,
      simhashPct: 88,
      matchedPageCount: 20,
      newPageCount: 22,
      isSameOwner: true,
    };
    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: 'awaiting_lineage_confirm',
        progress: 40,
        similar_meta: simMeta,
      }),
    });

    const finishedMain = await pollSingleTextbookProgress({
      book: { ...baseBook, id: 'doc/1?x=2', status: 'awaiting_lineage_confirm', progress: 40 },
      patchBookAcrossLists,
      openSimilarConfirmModal,
      setOcrConfirmBook,
      seenOcrConfirmIdsRef: { current: new Set() },
      seenSimilarConfirmIdsRef: { current: new Set() },
      seenParseWarnIdsRef: { current: new Set() },
      onWarn: vi.fn(),
    });
    expect(finishedMain).toBe(true);
    expect(mockApiFetch).toHaveBeenCalledWith('/api/v1/documents/documents/doc%2F1%3Fx%3D2/progress');
    expect(openSimilarConfirmModal).toHaveBeenCalledWith('doc/1?x=2', 'GiaiTich.pdf', simMeta, expect.objectContaining({ similarMeta: simMeta }));

    // Pending version with snake_case ocr_meta
    const ocrMeta = { totalPages: 50, ocrNeededPages: 12 };
    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: 'awaiting_ocr_confirm',
        progress: 30,
        ocr_meta: ocrMeta,
      }),
    });
    await pollSingleTextbookProgress({
      book: {
        ...baseBook,
        id: 'doc-parent',
        status: 'ready',
        pendingVersion: {
          id: 'doc-pv-2',
          name: 'GiaiTich-v2.pdf',
          versionNumber: 2,
          status: 'extracting',
          progress: 30,
        },
      },
      patchBookAcrossLists,
      openSimilarConfirmModal,
      setOcrConfirmBook,
      seenOcrConfirmIdsRef: { current: new Set() },
      seenSimilarConfirmIdsRef: { current: new Set() },
      seenParseWarnIdsRef: { current: new Set() },
      onWarn: vi.fn(),
    });
    expect(setOcrConfirmBook).toHaveBeenCalledWith(expect.objectContaining({ id: 'doc-pv-2', ocrMeta }));

    // Ready clears stale errorMessage
    mockApiFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: 'ready', progress: 100 }),
    });
    await pollSingleTextbookProgress({
      book: { ...baseBook, id: 'doc-retry', status: 'extracting', progress: 80, errorMessage: 'Lỗi cũ trước khi quét lại' },
      patchBookAcrossLists,
      openSimilarConfirmModal,
      setOcrConfirmBook,
      seenOcrConfirmIdsRef: { current: new Set() },
      seenSimilarConfirmIdsRef: { current: new Set() },
      seenParseWarnIdsRef: { current: new Set() },
      onWarn: vi.fn(),
    });
    expect(patchBookAcrossLists).toHaveBeenLastCalledWith(
      'doc-retry',
      expect.objectContaining({ status: 'ready', progress: 100, errorMessage: undefined })
    );
  });

  it('8. BookLineageModal: restricts file input to .pdf,.docx,.txt and prevents overlapping /versions polls', async () => {
    vi.useFakeTimers();
    let resolveSecondPoll: ((v: any) => void) | null = null;
    let versionFetchCount = 0;

    mockApiFetch.mockImplementation((url: string) => {
      if (url.includes('/versions')) {
        versionFetchCount += 1;
        if (versionFetchCount === 1) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              canSetDefault: true,
              versions: [
                {
                  id: 'doc-v1',
                  name: 'Sach-v1.pdf',
                  size: '1 MB',
                  totalPages: 10,
                  chaptersCount: 2,
                  status: 'extracting',
                  progress: 35,
                  lineageId: 'lin-a',
                  versionNumber: 1,
                  isActiveVersion: true,
                  uploadedAt: '30/12/2026',
                },
              ],
            }),
          });
        }
        return new Promise((resolveFn) => {
          resolveSecondPoll = resolveFn;
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });

    await act(async () => {
      root.render(
        React.createElement(BookLineageModal, {
          book: baseBook,
          onClose: vi.fn(),
          onUseBook: vi.fn(),
          onViewOriginalDocument: vi.fn(),
          onUploadNewVersion: vi.fn().mockResolvedValue(undefined),
          onRefreshDocuments: vi.fn().mockResolvedValue(undefined),
          onShowToast: vi.fn(),
        })
      );
    });
    await flushPromises();

    const fileInput = container.querySelector('[data-testid="textbook-lineage-upload-input"]') as HTMLInputElement;
    expect(fileInput?.getAttribute('accept')).toBe('.pdf,.docx,.txt');
    expect(versionFetchCount).toBe(1);

    // First poll fires and stays pending
    await act(async () => {
      vi.advanceTimersByTime(2500);
    });
    expect(versionFetchCount).toBe(2);

    // Second tick while first poll is still pending MUST NOT stack another request
    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    expect(versionFetchCount).toBe(2);

    // Finish pending poll cleanly
    await act(async () => {
      resolveSecondPoll?.({
        ok: true,
        json: async () => ({
          canSetDefault: true,
          versions: [
            {
              id: 'doc-v1',
              name: 'Sach-v1.pdf',
              size: '1 MB',
              totalPages: 10,
              chaptersCount: 2,
              status: 'ready',
              progress: 100,
              lineageId: 'lin-a',
              versionNumber: 1,
              isActiveVersion: true,
              uploadedAt: '30/12/2026',
            },
          ],
        }),
      });
    });
    await flushPromises();
  });

  it('9. TextbookReportModal: resets reason and pageHint when switching to a different book', async () => {
    const bookB: TextbookFile = { ...baseBook, id: 'doc-b', name: 'VatLy.pdf' };
    await act(async () => {
      root.render(React.createElement(TextbookReportModal, { book: baseBook, onClose: vi.fn() }));
    });

    const pageInput = container.querySelector('[data-testid="textbook-report-page-input"]') as HTMLInputElement;
    const reasonInput = container.querySelector('[data-testid="textbook-report-reason-input"]') as HTMLTextAreaElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(pageInput, 'Trang 12');
      pageInput.dispatchEvent(new Event('input', { bubbles: true }));
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')?.set?.call(reasonInput, 'Mất công thức');
      reasonInput.dispatchEvent(new Event('input', { bubbles: true }));
    });
    expect(pageInput.value).toBe('Trang 12');
    expect(reasonInput.value).toBe('Mất công thức');

    await act(async () => {
      root.render(React.createElement(TextbookReportModal, { book: bookB, onClose: vi.fn() }));
    });
    const pageInputAfter = container.querySelector('[data-testid="textbook-report-page-input"]') as HTMLInputElement;
    const reasonInputAfter = container.querySelector('[data-testid="textbook-report-reason-input"]') as HTMLTextAreaElement;
    expect(pageInputAfter.value).toBe('');
    expect(reasonInputAfter.value).toBe('');
  });

  it('10. Source guards: useTextbookUploadQueue & TextbookUploadScreen enforce root-cause protections', () => {
    const queueSrc = readFileSync(resolve(process.cwd(), 'src/components/textbook/useTextbookUploadQueue.ts'), 'utf8');
    expect(queueSrc).toContain("const lastDot = f.name.lastIndexOf('.');");
    expect(queueSrc).toContain('if (f.size <= 0)');
    expect(queueSrc).toContain('isUploadingRef.current');
    expect(queueSrc).toContain('hideProgressTimerRef');
    expect(queueSrc).toContain("'super_admin'");
    expect(queueSrc).toContain('batchMaxPct = fileStartBatchPct;');

    const screenSrc = readFileSync(resolve(process.cwd(), 'src/components/TextbookUploadScreen.tsx'), 'utf8');
    expect(screenSrc).toContain('docState.patchBookAcrossLists(updated.id, updated)');
    expect(screenSrc).toContain("['admin', 'super_admin']");
  });
});
