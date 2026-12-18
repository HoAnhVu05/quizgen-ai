import { afterEach, describe, expect, it, vi } from 'vitest';
import { uploadFileSmart } from '../../src/components/textbook/chunkedUploadClient';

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
});
