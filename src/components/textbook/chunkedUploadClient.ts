export interface ChunkedUploadParams {
  apiBase: string;
  file: File;
  headers: Record<string, string>;
  scanLanguage: string;
  parentDocumentId?: string;
  versionNote?: string;
  concurrency?: number;
  onProgress: (info: {
    loadedBytes: number;
    totalBytes: number;
    percent: number;
    speedMBs: string;
    phase: 'uploading' | 'assembling';
    parallelStreams: number;
  }) => void;
  onRegisterAbort: (abortFn: () => void) => void;
}

const CHUNKED_THRESHOLD_BYTES = 2 * 1024 * 1024;
const DEFAULT_CONCURRENCY = 3;
const MAX_CHUNK_RETRIES = 2;

function extractErrorDetail(rawText: string, fallback: string): string {
  try {
    const parsed = JSON.parse(rawText);
    if (parsed?.detail) return String(parsed.detail);
  } catch {
    // Ignore non-JSON bodies
  }
  return fallback;
}

function sendSingleDirectUpload(params: ChunkedUploadParams): Promise<any> {
  const { apiBase, file, headers, scanLanguage, parentDocumentId, versionNote, onProgress, onRegisterAbort } = params;
  const formData = new FormData();
  formData.append('file', file);
  formData.append('subject_code', 'GEN001');
  formData.append('scan_language', scanLanguage || 'auto');
  if (parentDocumentId) formData.append('parent_document_id', parentDocumentId);
  if (versionNote) formData.append('version_note', versionNote);

  return new Promise<any>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    onRegisterAbort(() => xhr.abort());
    const startTime = Date.now();
    let maxPct = 0;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        const rawPct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        maxPct = Math.max(maxPct, rawPct);
        const pct = maxPct;
        const elapsedSec = Math.max(0.1, (Date.now() - startTime) / 1000);
        const speedMBs = (event.loaded / (1024 * 1024) / elapsedSec).toFixed(1);
        onProgress({
          loadedBytes: Math.min(file.size, event.loaded),
          totalBytes: file.size,
          percent: pct,
          speedMBs,
          phase: pct < 100 ? 'uploading' : 'assembling',
          parallelStreams: 1,
        });
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          resolve({});
        }
      } else {
        reject(new Error(extractErrorDetail(xhr.responseText, `Không thể nạp tệp "${file.name}".`)));
      }
    };
    xhr.onabort = () => reject(new Error('UPLOAD_ABORTED_BY_USER'));
    xhr.onerror = () => reject(new Error(`Lỗi kết nối mạng khi tải tệp "${file.name}".`));
    xhr.ontimeout = () =>
      reject(
        new Error(
          `Quá thời gian chờ phản hồi từ máy chủ khi tải tệp "${file.name}" (210 giây). Vui lòng thử lại.`
        )
      );
    xhr.open('POST', `${apiBase}/documents/upload`);
    xhr.timeout = 210_000;
    Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));
    xhr.send(formData);
  });
}

function sendXhrChunk(
  url: string,
  headers: Record<string, string>,
  blob: Blob,
  fileName: string,
  timeoutMs: number,
  activeXhrs: Set<XMLHttpRequest>,
  onBytes: (loaded: number) => void
): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    const fd = new FormData();
    fd.append('file', blob, fileName);
    const xhr = new XMLHttpRequest();
    activeXhrs.add(xhr);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && ev.total > 0) {
        const capped = Math.min(blob.size, Math.round((ev.loaded / ev.total) * blob.size));
        onBytes(capped);
      }
    };
    xhr.onload = () => {
      activeXhrs.delete(xhr);
      if (xhr.status >= 200 && xhr.status < 300) {
        onBytes(blob.size);
        resolve();
      } else {
        const err: any = new Error(extractErrorDetail(xhr.responseText, `Lỗi gửi mảnh dữ liệu (HTTP ${xhr.status}).`));
        err.status = xhr.status;
        reject(err);
      }
    };
    xhr.onabort = () => {
      activeXhrs.delete(xhr);
      reject(new Error('UPLOAD_ABORTED_BY_USER'));
    };
    xhr.onerror = () => {
      activeXhrs.delete(xhr);
      const err: any = new Error('Lỗi kết nối mạng khi truyền mảnh tệp.');
      err.status = 0;
      reject(err);
    };
    xhr.ontimeout = () => {
      activeXhrs.delete(xhr);
      const err: any = new Error('Quá thời gian truyền mảnh tệp.');
      err.status = 0;
      reject(err);
    };
    xhr.open('POST', url);
    xhr.timeout = timeoutMs;
    Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));
    xhr.send(fd);
  });
}

export async function uploadFileSmart(params: ChunkedUploadParams): Promise<any> {
  const { apiBase, file, headers, scanLanguage, parentDocumentId, versionNote, onProgress, onRegisterAbort } = params;
  if (file.size < CHUNKED_THRESHOLD_BYTES) {
    return sendSingleDirectUpload(params);
  }

  let aborted = false;
  let uploadId = '';
  const activeXhrs = new Set<XMLHttpRequest>();
  const initController = new AbortController();

  onRegisterAbort(() => {
    aborted = true;
    initController.abort();
    activeXhrs.forEach((x) => {
      try {
        x.abort();
      } catch {
        // Ignore abort races
      }
    });
    activeXhrs.clear();
    if (uploadId) {
      void fetch(`${apiBase}/documents/upload/chunk/${uploadId}`, {
        method: 'DELETE',
        headers,
        keepalive: true,
      }).catch(() => undefined);
    }
  });

  const initRes = await fetch(`${apiBase}/documents/upload/chunk/init`, {
    method: 'POST',
    headers: { ...headers, 'Content-Type': 'application/json' },
    signal: initController.signal,
    body: JSON.stringify({
      filename: file.name,
      total_size: file.size,
      scan_language: scanLanguage || 'auto',
      parent_document_id: parentDocumentId || null,
      version_note: versionNote || null,
    }),
  }).catch((err) => {
    if (aborted || err?.name === 'AbortError') throw new Error('UPLOAD_ABORTED_BY_USER');
    throw err;
  });

  if (initRes.status === 404 || initRes.status === 405) {
    return sendSingleDirectUpload(params);
  }
  if (!initRes.ok) {
    const rawErr = await initRes.text().catch(() => '');
    throw new Error(extractErrorDetail(rawErr, `Không thể khởi tạo phiên tải tệp "${file.name}".`));
  }

  const initData = await initRes.json();
  uploadId = String(initData?.uploadId || '');
  const chunkSize = Math.max(256 * 1024, Number(initData?.chunkSize || CHUNKED_THRESHOLD_BYTES));
  const totalChunks = Math.max(1, Number(initData?.totalChunks || Math.ceil(file.size / chunkSize)));
  const concurrency = Math.max(1, Math.min(totalChunks, params.concurrency || DEFAULT_CONCURRENCY));

  const chunkProgress = new Array<number>(totalChunks).fill(0);
  const startTime = Date.now();
  let maxLoadedReported = 0;

  const emitProgress = (phase: 'uploading' | 'assembling') => {
    const sumBytes = chunkProgress.reduce((acc, v) => acc + v, 0);
    maxLoadedReported = Math.max(maxLoadedReported, Math.min(file.size, sumBytes));
    const elapsedSec = Math.max(0.1, (Date.now() - startTime) / 1000);
    const speedMBs = (maxLoadedReported / (1024 * 1024) / elapsedSec).toFixed(1);
    const percent = Math.min(100, Math.round((maxLoadedReported / Math.max(1, file.size)) * 100));
    onProgress({
      loadedBytes: maxLoadedReported,
      totalBytes: file.size,
      percent,
      speedMBs,
      phase,
      parallelStreams: concurrency,
    });
  };

  let nextIdx = 0;
  const runWorker = async () => {
    while (!aborted) {
      const idx = nextIdx++;
      if (idx >= totalChunks) return;
      const start = idx * chunkSize;
      const end = Math.min(file.size, start + chunkSize);
      const sliceBlob = file.slice(start, end);
      const partUrl = `${apiBase}/documents/upload/chunk/${uploadId}/${idx}`;

      let attempt = 0;
      while (true) {
        if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');
        try {
          await sendXhrChunk(
            partUrl,
            headers,
            sliceBlob,
            `${file.name}.part${idx}`,
            90_000,
            activeXhrs,
            (loaded) => {
              chunkProgress[idx] = Math.max(chunkProgress[idx], loaded);
              emitProgress('uploading');
            }
          );
          break;
        } catch (err: any) {
          if (aborted || err?.message === 'UPLOAD_ABORTED_BY_USER') {
            throw new Error('UPLOAD_ABORTED_BY_USER');
          }
          const status = Number(err?.status ?? 0);
          const isRetryable = status === 0 || status >= 500 || status === 429;
          if (!isRetryable || attempt >= MAX_CHUNK_RETRIES) {
            throw err;
          }
          attempt += 1;
          await new Promise((r) => setTimeout(r, attempt * 600));
        }
      }
    }
  };

  try {
    await Promise.all(Array.from({ length: concurrency }, () => runWorker()));
    if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');

    emitProgress('assembling');
    const completeController = new AbortController();
    onRegisterAbort(() => {
      aborted = true;
      completeController.abort();
    });
    const compRes = await fetch(`${apiBase}/documents/upload/chunk/${uploadId}/complete`, {
      method: 'POST',
      headers,
      signal: completeController.signal,
    }).catch((err) => {
      if (aborted || err?.name === 'AbortError') throw new Error('UPLOAD_ABORTED_BY_USER');
      throw err;
    });

    if (!compRes.ok) {
      const rawCompErr = await compRes.text().catch(() => '');
      throw new Error(extractErrorDetail(rawCompErr, `Không thể ghép tệp "${file.name}" trên máy chủ.`));
    }
    return await compRes.json().catch(() => ({}));
  } catch (err) {
    if (!aborted && uploadId) {
      void fetch(`${apiBase}/documents/upload/chunk/${uploadId}`, {
        method: 'DELETE',
        headers,
        keepalive: true,
      }).catch(() => undefined);
    }
    throw err;
  }
}
