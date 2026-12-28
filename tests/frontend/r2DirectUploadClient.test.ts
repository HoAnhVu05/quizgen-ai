import { afterEach, describe, expect, it, vi } from 'vitest';
import { tryUploadDocumentViaR2 } from '../../src/components/textbook/r2DirectUploadClient';

const makeFile = () => new File([new Uint8Array(1024)], 'giao_trinh.pdf', { type: 'application/pdf' });

function makeBaseParams(overrides: Record<string, any> = {}) {
  return {
    apiBase: '/api/v1',
    file: makeFile(),
    headers: { Authorization: 'Bearer tok' },
    scanLanguage: 'auto',
    onProgress: vi.fn(),
    onRegisterAbort: vi.fn(),
    ...overrides,
  };
}

class FakeXHR {
  static mode: 'ok' | 'network_error' | 'abort' = 'ok';
  status = 200;
  timeout = 0;
  upload = { onprogress: null as ((ev: any) => void) | null };
  onabort: (() => void) | null = null;
  onerror: (() => void) | null = null;
  ontimeout: (() => void) | null = null;
  onload: (() => void) | null = null;
  open() {}
  setRequestHeader() {}
  abort() {
    this.onabort?.();
  }
  send() {
    if (FakeXHR.mode === 'network_error') {
      this.onerror?.();
      return;
    }
    if (FakeXHR.mode === 'abort') {
      this.onabort?.();
      return;
    }
    this.upload.onprogress?.({ lengthComputable: true, loaded: 512, total: 1024 });
    this.status = 200;
    this.onload?.();
  }
}

describe('tryUploadDocumentViaR2', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    FakeXHR.mode = 'ok';
  });

  it('falls back seamlessly when R2 is disabled on backend', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ enabled: false }), { status: 200 }))
    );
    const res = await tryUploadDocumentViaR2(makeBaseParams());
    expect(res).toEqual({ fallback: true });
  });

  it('completes direct R2 upload when enabled and PUT succeeds', async () => {
    FakeXHR.mode = 'ok';
    vi.stubGlobal('XMLHttpRequest', FakeXHR);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            enabled: true,
            upload_id: 'r2-0123456789abcdef',
            put_url: 'https://acct.r2.cloudflarestorage.com/bucket/key',
            content_type: 'application/pdf',
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: 'doc-1', status: 'screening' }), { status: 202 })
      );
    vi.stubGlobal('fetch', fetchMock);
    const onProgress = vi.fn();

    const res = await tryUploadDocumentViaR2(makeBaseParams({ onProgress }));
    expect(res).toEqual({ fallback: false, data: { id: 'doc-1', status: 'screening' } });
    expect(onProgress).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('falls back to chunked upload when PUT fails due to network/CORS', async () => {
    FakeXHR.mode = 'network_error';
    vi.stubGlobal('XMLHttpRequest', FakeXHR);
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            enabled: true,
            upload_id: 'r2-0123456789abcdef',
            put_url: 'https://acct.r2.cloudflarestorage.com/bucket/key',
            content_type: 'application/pdf',
          }),
          { status: 200 }
        )
      )
    );
    vi.spyOn(console, 'warn').mockImplementation(() => {});

    const res = await tryUploadDocumentViaR2(makeBaseParams());
    expect(res).toEqual({ fallback: true });
  });

  it('propagates user abort without falling back', async () => {
    FakeXHR.mode = 'abort';
    vi.stubGlobal('XMLHttpRequest', FakeXHR);
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            enabled: true,
            upload_id: 'r2-0123456789abcdef',
            put_url: 'https://acct.r2.cloudflarestorage.com/bucket/key',
            content_type: 'application/pdf',
          }),
          { status: 200 }
        )
      )
    );

    await expect(tryUploadDocumentViaR2(makeBaseParams())).rejects.toThrow('UPLOAD_ABORTED_BY_USER');
  });
});
