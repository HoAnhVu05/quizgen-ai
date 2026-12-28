import { afterEach, describe, expect, it, vi } from 'vitest';
import { formatUploadProgressStage, uploadFileSmart } from '../../src/components/textbook/chunkedUploadClient';

describe('chunkedUploadClient', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('uses single direct XHR upload for small files under 2 MB', async () => {
    const openedUrls: string[] = [];
    class MockXHR {
      upload: { onprogress: ((e: any) => void) | null } = { onprogress: null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 202;
      responseText = JSON.stringify({ document: { id: 'tb-small-1', status: 'screening' } });
      timeout = 0;
      open(_method: string, url: string) {
        openedUrls.push(url);
      }
      setRequestHeader() {}
      send() {
        this.upload.onprogress?.({ lengthComputable: true, loaded: 1024, total: 1024 });
        this.onload?.();
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', MockXHR as any);

    const smallFile = new File([new Uint8Array(1024)], 'small.pdf', { type: 'application/pdf' });
    const progressEvents: number[] = [];
    const res = await uploadFileSmart({
      apiBase: '/api/v1',
      file: smallFile,
      headers: { Authorization: 'Bearer tok' },
      scanLanguage: 'vi',
      onRegisterAbort: () => {},
      onProgress: (p) => progressEvents.push(p.percent),
    });

    expect(openedUrls).toEqual(['/api/v1/documents/upload']);
    expect(res.document.id).toBe('tb-small-1');
    expect(progressEvents).toContain(100);
  });

  it('splits >=2 MB files into parallel chunks with retry and completes cleanly', async () => {
    const uploadedPartUrls: string[] = [];
    let failChunk0Once = true;

    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/documents/upload/chunk/init')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ uploadId: 'chk-0123456789abcdef', chunkSize: 1024 * 1024, totalChunks: 3 }),
        } as any;
      }
      if (url.endsWith('/documents/upload/chunk/chk-0123456789abcdef/complete') && init?.method === 'POST') {
        return {
          ok: true,
          status: 202,
          json: async () => ({ document: { id: 'tb-chunk-ok', status: 'screening' } }),
        } as any;
      }
      return { ok: true, status: 200, json: async () => ({}) } as any;
    });
    vi.stubGlobal('fetch', fetchMock);

    class MockChunkXHR {
      url = '';
      upload: { onprogress: ((e: any) => void) | null } = { onprogress: null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 200;
      responseText = '{}';
      timeout = 0;
      open(_method: string, url: string) {
        this.url = url;
        uploadedPartUrls.push(url);
      }
      setRequestHeader() {}
      send(fd: FormData) {
        const blob = fd.get('file') as Blob;
        if (this.url.endsWith('/0') && failChunk0Once) {
          failChunk0Once = false;
          this.status = 503;
          this.responseText = JSON.stringify({ detail: 'Transient 503' });
          this.onload?.();
          return;
        }
        this.upload.onprogress?.({ lengthComputable: true, loaded: blob.size, total: blob.size });
        this.status = 200;
        this.onload?.();
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', MockChunkXHR as any);

    const bigFile = new File([new Uint8Array(2.5 * 1024 * 1024)], 'big.docx');
    const res = await uploadFileSmart({
      apiBase: '/api/v1',
      file: bigFile,
      headers: {},
      scanLanguage: 'auto',
      concurrency: 3,
      onRegisterAbort: () => {},
      onProgress: () => {},
    });

    expect(res.document.id).toBe('tb-chunk-ok');
    expect(uploadedPartUrls.length).toBe(4); // 3 chunks + 1 transient retry on chunk 0
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/documents/upload/chunk/chk-0123456789abcdef/complete',
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('falls back seamlessly to direct upload if chunk/init returns 404', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({ ok: false, status: 404, text: async () => 'Not Found' })) as any
    );
    const openedUrls: string[] = [];
    class MockFallbackXHR {
      upload: { onprogress: ((e: any) => void) | null } = { onprogress: null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 202;
      responseText = JSON.stringify({ document: { id: 'tb-fallback-1' } });
      timeout = 0;
      open(_m: string, url: string) {
        openedUrls.push(url);
      }
      setRequestHeader() {}
      send() {
        this.onload?.();
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', MockFallbackXHR as any);

    const medFile = new File([new Uint8Array(2.1 * 1024 * 1024)], 'med.pdf');
    const res = await uploadFileSmart({
      apiBase: '/api/v1',
      file: medFile,
      headers: {},
      scanLanguage: 'vi',
      onRegisterAbort: () => {},
      onProgress: () => {},
    });

    expect(openedUrls).toEqual(['/api/v1/documents/upload']);
    expect(res.document.id).toBe('tb-fallback-1');
  });

  it('uses 512 KB fallback chunk size, downgrades concurrency to 1 after 5xx/timeout, and emits clean Vietnamese stage text', async () => {
    const chunkSizesSeen: number[] = [];
    let currentInFlight = 0;
    const inFlightAfterError: number[] = [];
    let sawTransientError = false;
    let failedOnce = false;
    const stages: string[] = [];

    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/documents/upload/chunk/init')) {
        return {
          ok: true,
          status: 200,
          // Server intentionally omits chunkSize so client must fall back to 512 KB
          json: async () => ({ uploadId: 'chk-abcdef0123456789' }),
        } as any;
      }
      if (url.endsWith('/complete') && init?.method === 'POST') {
        return {
          ok: true,
          status: 202,
          json: async () => ({ document: { id: 'tb-adaptive-1', status: 'screening' } }),
        } as any;
      }
      return { ok: true, status: 200, json: async () => ({}) } as any;
    });
    vi.stubGlobal('fetch', fetchMock);

    class AdaptiveXHR {
      url = '';
      upload: { onprogress: ((e: any) => void) | null } = { onprogress: null };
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
      send(fd: FormData) {
        const blob = fd.get('file') as Blob;
        chunkSizesSeen.push(blob.size);
        currentInFlight += 1;
        if (sawTransientError) {
          inFlightAfterError.push(currentInFlight);
        }
        setTimeout(() => {
          currentInFlight -= 1;
          if (!failedOnce) {
            failedOnce = true;
            sawTransientError = true;
            this.status = 503;
            this.responseText = JSON.stringify({ detail: 'Server busy' });
            this.onload?.();
            return;
          }
          this.upload.onprogress?.({ lengthComputable: true, loaded: blob.size, total: blob.size });
          this.status = 200;
          this.onload?.();
        }, 15);
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', AdaptiveXHR as any);

    const file2_5MB = new File([new Uint8Array(2.5 * 1024 * 1024)], 'adaptive.pdf');
    const res = await uploadFileSmart({
      apiBase: '/api/v1',
      file: file2_5MB,
      headers: { Authorization: 'Bearer old' },
      scanLanguage: 'vi',
      concurrency: 2,
      onRegisterAbort: () => {},
      onProgress: (p) => {
        stages.push(formatUploadProgressStage(p));
      },
    });

    expect(res.document.id).toBe('tb-adaptive-1');
    expect(Math.max(...chunkSizesSeen)).toBe(512 * 1024);
    expect(inFlightAfterError.length).toBeGreaterThan(0);
    expect(Math.max(...inFlightAfterError)).toBe(1);
    for (const s of stages) {
      expect(s).not.toContain('mảnh');
      expect(s).not.toContain('[Song song');
    }
    expect(stages.some((s) => s.includes('Đang ổn định kết nối'))).toBe(true);
    expect(
      formatUploadProgressStage({ loadedBytes: 1024 * 1024, totalBytes: 4 * 1024 * 1024, percent: 25, speedMBs: '0.0', phase: 'uploading' })
    ).toBe('Đang tải lên: 1.0/4.0 MB');
    expect(
      formatUploadProgressStage({ loadedBytes: 1024 * 1024, totalBytes: 4 * 1024 * 1024, percent: 25, speedMBs: '1.2', phase: 'uploading' })
    ).toBe('Đang tải lên: 1.0/4.0 MB (1.2 MB/s)');
    expect(
      formatUploadProgressStage({ loadedBytes: 4 * 1024 * 1024, totalBytes: 4 * 1024 * 1024, percent: 100, speedMBs: '1.2', phase: 'assembling' })
    ).toBe('Đã truyền xong 100%! Đang kiểm tra tệp...');
  });

  it('refreshes auth headers once on HTTP 401 during chunk/init and retries cleanly', async () => {
    let initCalls = 0;
    const seenAuth: string[] = [];
    const refreshAuthHeaders = vi.fn(async () => ({ Authorization: 'Bearer refreshed-jwt' }));

    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const hdrs = (init?.headers || {}) as Record<string, string>;
      if (hdrs.Authorization) seenAuth.push(hdrs.Authorization);
      if (url.endsWith('/documents/upload/chunk/init')) {
        initCalls += 1;
        if (initCalls === 1) {
          return { ok: false, status: 401, text: async () => JSON.stringify({ detail: 'Token expired' }) } as any;
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({ uploadId: 'chk-1111222233334444', chunkSize: 2 * 1024 * 1024, totalChunks: 2 }),
        } as any;
      }
      if (url.endsWith('/complete')) {
        return {
          ok: true,
          status: 202,
          json: async () => ({ document: { id: 'tb-auth-ok', status: 'screening' } }),
        } as any;
      }
      return { ok: true, status: 200, json: async () => ({}) } as any;
    });
    vi.stubGlobal('fetch', fetchMock);

    const chunkAuthHeaders: string[] = [];
    class AuthXHR {
      upload: { onprogress: ((e: any) => void) | null } = { onprogress: null };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onabort: (() => void) | null = null;
      ontimeout: (() => void) | null = null;
      status = 200;
      responseText = '{}';
      timeout = 0;
      open() {}
      setRequestHeader(k: string, v: string) {
        if (k === 'Authorization') chunkAuthHeaders.push(v);
      }
      send(fd: FormData) {
        const blob = fd.get('file') as Blob;
        this.upload.onprogress?.({ lengthComputable: true, loaded: blob.size, total: blob.size });
        this.onload?.();
      }
      abort() {}
    }
    vi.stubGlobal('XMLHttpRequest', AuthXHR as any);

    const file2_2MB = new File([new Uint8Array(2.2 * 1024 * 1024)], 'refresh.pdf');
    const res = await uploadFileSmart({
      apiBase: '/api/v1',
      file: file2_2MB,
      headers: { Authorization: 'Bearer expired-jwt' },
      scanLanguage: 'vi',
      refreshAuthHeaders,
      onRegisterAbort: () => {},
      onProgress: () => {},
    });

    expect(res.document.id).toBe('tb-auth-ok');
    expect(refreshAuthHeaders).toHaveBeenCalledTimes(1);
    expect(initCalls).toBe(2);
    expect(seenAuth).toContain('Bearer expired-jwt');
    expect(seenAuth).toContain('Bearer refreshed-jwt');
    expect(chunkAuthHeaders.every((h) => h === 'Bearer refreshed-jwt')).toBe(true);
  });
});
