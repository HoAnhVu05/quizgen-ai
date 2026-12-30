import type { ChunkedUploadParams } from './chunkedUploadClient';

export const R2_UPLOAD_THRESHOLD_BYTES = 2 * 1024 * 1024;
const R2_INIT_TIMEOUT_MS = 30_000;
const R2_PUT_TIMEOUT_MS = 180_000;
const R2_COMPLETE_TIMEOUT_MS = 120_000;

export type R2UploadAttemptResult =
  | { fallback: true }
  | { fallback: false; data: any };

function extractErrorDetail(rawText: string, fallback: string): string {
  try {
    const parsed = JSON.parse(rawText);
    if (parsed?.detail) return String(parsed.detail);
  } catch {
    // Non-JSON response body
  }
  return fallback;
}

function createTimedController(timeoutMs: number) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  return {
    controller,
    cleanup: () => clearTimeout(timer),
    timedOut: () => timedOut,
  };
}

async function fetchJsonWith401Retry(
  url: string,
  body: Record<string, unknown>,
  headers: Record<string, string>,
  refreshAuthHeaders?: () => Promise<Record<string, string> | null>,
  signal?: AbortSignal
): Promise<{ status: number; data: any; rawText: string; activeHeaders: Record<string, string> }> {
  let activeHeaders: Record<string, string> = { ...headers };
  const send = async (hdrs: Record<string, string>) => {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...hdrs },
      body: JSON.stringify(body),
      signal,
    });
    const rawText = await res.text();
    let data: any = null;
    try {
      data = rawText ? JSON.parse(rawText) : null;
    } catch {
      data = null;
    }
    return { status: res.status, data, rawText };
  };

  let result = await send(activeHeaders);
  if (result.status === 401 && refreshAuthHeaders) {
    const nextHeaders = await refreshAuthHeaders();
    if (nextHeaders) {
      activeHeaders = { ...nextHeaders };
      result = await send(activeHeaders);
    }
  }
  return { ...result, activeHeaders };
}

function putFileToPresignedUrl(
  putUrl: string,
  file: File,
  contentType: string,
  onProgress: ChunkedUploadParams['onProgress'],
  onRegisterAbort: ChunkedUploadParams['onRegisterAbort']
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const startedAt = Date.now();
    xhr.open('PUT', putUrl, true);
    xhr.timeout = R2_PUT_TIMEOUT_MS;
    if (contentType) {
      xhr.setRequestHeader('Content-Type', contentType);
    }

    onRegisterAbort(() => {
      xhr.abort();
    });

    xhr.upload.onprogress = (ev) => {
      if (!ev.lengthComputable || ev.total <= 0) return;
      const elapsedSec = Math.max(0.1, (Date.now() - startedAt) / 1000);
      const speedMBs = (ev.loaded / (1024 * 1024) / elapsedSec).toFixed(1);
      const percent = Math.min(96, Math.max(1, Math.round((ev.loaded / ev.total) * 96)));
      onProgress({
        loadedBytes: ev.loaded,
        totalBytes: ev.total,
        percent,
        speedMBs,
        phase: 'uploading',
        parallelStreams: 1,
      });
    };

    xhr.onabort = () => reject(new Error('UPLOAD_ABORTED_BY_USER'));
    xhr.onerror = () => reject(new Error('R2_PUT_NETWORK_ERROR'));
    xhr.ontimeout = () => reject(new Error('R2_PUT_TIMEOUT'));
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress({
          loadedBytes: file.size,
          totalBytes: file.size,
          percent: 98,
          speedMBs: '0.0',
          phase: 'assembling',
          parallelStreams: 1,
        });
        resolve();
        return;
      }
      reject(new Error(`R2_PUT_HTTP_${xhr.status}`));
    };
    xhr.send(file);
  });
}

export async function tryUploadDocumentViaR2(
  params: ChunkedUploadParams
): Promise<R2UploadAttemptResult> {
  const {
    apiBase,
    file,
    headers,
    scanLanguage,
    parentDocumentId,
    versionNote,
    refreshAuthHeaders,
    onProgress,
    onRegisterAbort,
  } = params;

  const base = apiBase.replace(/\/+$/, '');
  const initBody: Record<string, unknown> = {
    filename: file.name,
    total_size: file.size,
    scan_language: scanLanguage || 'auto',
  };
  if (parentDocumentId) initBody.parent_document_id = parentDocumentId;
  if (versionNote) initBody.version_note = versionNote;

  let aborted = false;
  const initTimed = createTimedController(R2_INIT_TIMEOUT_MS);
  onRegisterAbort(() => {
    aborted = true;
    initTimed.controller.abort();
  });

  let initRes: { status: number; data: any; rawText: string; activeHeaders: Record<string, string> };
  try {
    initRes = await fetchJsonWith401Retry(
      `${base}/documents/upload/r2/init`,
      initBody,
      headers,
      refreshAuthHeaders,
      initTimed.controller.signal
    );
  } catch (err) {
    if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');
    console.warn('[r2DirectUpload] init request failed, falling back to chunked upload:', err);
    return { fallback: true };
  } finally {
    initTimed.cleanup();
  }

  if ([400, 403, 413, 422].includes(initRes.status)) {
    throw new Error(extractErrorDetail(initRes.rawText, `Không thể khởi tạo tải tệp (HTTP ${initRes.status}).`));
  }
  if (initRes.status < 200 || initRes.status >= 300 || initRes.data?.enabled !== true || !initRes.data?.put_url) {
    return { fallback: true };
  }

  try {
    await putFileToPresignedUrl(
      String(initRes.data.put_url),
      file,
      String(initRes.data.content_type || file.type || 'application/octet-stream'),
      onProgress,
      (abortFn) => {
        onRegisterAbort(() => {
          aborted = true;
          abortFn();
        });
      }
    );
  } catch (err: any) {
    if (aborted || err?.message === 'UPLOAD_ABORTED_BY_USER') throw new Error('UPLOAD_ABORTED_BY_USER');
    console.warn('[r2DirectUpload] direct PUT to R2 failed, falling back to chunked upload:', err);
    return { fallback: true };
  }

  const completeTimed = createTimedController(R2_COMPLETE_TIMEOUT_MS);
  onRegisterAbort(() => {
    aborted = true;
    completeTimed.controller.abort();
  });
  let completeRes: { status: number; data: any; rawText: string; activeHeaders: Record<string, string> };
  try {
    completeRes = await fetchJsonWith401Retry(
      `${base}/documents/upload/r2/complete`,
      { upload_id: String(initRes.data.upload_id || '') },
      initRes.activeHeaders,
      refreshAuthHeaders,
      completeTimed.controller.signal
    );
  } catch (err) {
    if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');
    if (completeTimed.timedOut()) {
      throw new Error('Quá thời gian hoàn tất nạp giáo trình từ R2. Vui lòng kiểm tra lại danh sách tài liệu.');
    }
    throw err;
  } finally {
    completeTimed.cleanup();
  }
  if (completeRes.status < 200 || completeRes.status >= 300) {
    throw new Error(
      extractErrorDetail(completeRes.rawText, `Không thể hoàn tất nạp giáo trình từ R2 (HTTP ${completeRes.status}).`)
    );
  }
  return { fallback: false, data: completeRes.data };
}
