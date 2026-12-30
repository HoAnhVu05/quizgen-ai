export type UploadProgressPhase = 'uploading' | 'reconnecting' | 'assembling';

export interface ChunkedUploadProgress {
  loadedBytes: number;
  totalBytes: number;
  percent: number;
  speedMBs: string;
  phase: UploadProgressPhase;
  parallelStreams: number;
}

export interface ChunkedUploadParams {
  apiBase: string;
  file: File;
  headers: Record<string, string>;
  scanLanguage: string;
  parentDocumentId?: string;
  versionNote?: string;
  concurrency?: number;
  refreshAuthHeaders?: () => Promise<Record<string, string> | null>;
  onProgress: (info: ChunkedUploadProgress) => void;
  onRegisterAbort: (abortFn: () => void) => void;
}

const CHUNKED_THRESHOLD_BYTES = 2 * 1024 * 1024;
const DEFAULT_CHUNK_SIZE = 512 * 1024;
const DEFAULT_CONCURRENCY = 2;
const MAX_CHUNK_RETRIES = 3;
const CHUNK_TIMEOUT_MS = 45_000;
const SPEED_WINDOW_MS = 3_000;
const LOW_SPEED_DOWNGRADE_MBS = 0.25;

export function formatUploadProgressStage(info: Pick<ChunkedUploadProgress, 'loadedBytes' | 'totalBytes' | 'percent' | 'speedMBs' | 'phase'>): string {
  if (info.phase === 'assembling' || info.percent >= 100) {
    return 'Đã truyền xong 100%! Đang kiểm tra tệp...';
  }
  const loadedMB = (info.loadedBytes / (1024 * 1024)).toFixed(1);
  const totalMB = (info.totalBytes / (1024 * 1024)).toFixed(1);
  if (info.phase === 'reconnecting') {
    return `Đang ổn định kết nối tải lên... (${loadedMB}/${totalMB} MB)`;
  }
  if (Number(info.speedMBs) >= 0.1) {
    return `Đang tải lên: ${loadedMB}/${totalMB} MB (${info.speedMBs} MB/s)`;
  }
  return `Đang tải lên: ${loadedMB}/${totalMB} MB`;
}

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
  const { apiBase, file, scanLanguage, parentDocumentId, versionNote, onProgress, onRegisterAbort, refreshAuthHeaders } = params;
  const formData = new FormData();
  formData.append('file', file);
  formData.append('subject_code', 'GEN001');
  formData.append('scan_language', scanLanguage || 'auto');
  if (parentDocumentId) formData.append('parent_document_id', parentDocumentId);
  if (versionNote) formData.append('version_note', versionNote);

  const attemptSend = (activeHeaders: Record<string, string>, allowRefresh: boolean): Promise<any> =>
    new Promise<any>((resolve, reject) => {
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
        } else if (xhr.status === 401 && allowRefresh && refreshAuthHeaders) {
          void refreshAuthHeaders()
            .then((nextHeaders) => {
              if (!nextHeaders) {
                reject(new Error(extractErrorDetail(xhr.responseText, `Không thể nạp tệp "${file.name}".`)));
                return;
              }
              return attemptSend(nextHeaders, false).then(resolve, reject);
            })
            .catch(() => reject(new Error(extractErrorDetail(xhr.responseText, `Không thể nạp tệp "${file.name}".`))));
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
      Object.entries(activeHeaders).forEach(([k, v]) => xhr.setRequestHeader(k, v));
      xhr.send(formData);
    });

  return attemptSend({ ...params.headers }, true);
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
        const err: any = new Error(extractErrorDetail(xhr.responseText, `Lỗi gửi dữ liệu tải lên (HTTP ${xhr.status}).`));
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
      const err: any = new Error('Lỗi kết nối mạng khi tải tệp lên.');
      err.status = 0;
      reject(err);
    };
    xhr.ontimeout = () => {
      activeXhrs.delete(xhr);
      const err: any = new Error('Quá thời gian truyền dữ liệu lên máy chủ.');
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
  const { apiBase, file, scanLanguage, parentDocumentId, versionNote, onProgress, onRegisterAbort, refreshAuthHeaders } = params;
  if (file.size < CHUNKED_THRESHOLD_BYTES) {
    return sendSingleDirectUpload(params);
  }

  let activeHeaders: Record<string, string> = { ...params.headers };
  let aborted = false;
  let uploadId = '';
  let cleanupSent = false;
  const activeXhrs = new Set<XMLHttpRequest>();
  const initController = new AbortController();
  const cleanupUploadSession = () => {
    if (!uploadId || cleanupSent) return;
    cleanupSent = true;
    void fetch(`${apiBase}/documents/upload/chunk/${encodeURIComponent(uploadId)}`, {
      method: 'DELETE',
      headers: activeHeaders,
      keepalive: true,
    }).catch(() => undefined);
  };
  const abortActiveXhrs = () => {
    activeXhrs.forEach((x) => {
      try { x.abort(); } catch { /* Ignore abort races */ }
    });
    activeXhrs.clear();
  };
  const tryRefreshHeaders = async (): Promise<boolean> => {
    if (!refreshAuthHeaders) return false;
    try {
      const next = await refreshAuthHeaders();
      if (next && Object.keys(next).length > 0) {
        activeHeaders = { ...next };
        return true;
      }
    } catch { /* Ignore refresh failure; caller surfaces original 401 error */ }
    return false;
  };
  onRegisterAbort(() => {
    aborted = true;
    initController.abort();
    abortActiveXhrs();
    cleanupUploadSession();
  });

  const doInit = () =>
    fetch(`${apiBase}/documents/upload/chunk/init`, {
      method: 'POST',
      headers: { ...activeHeaders, 'Content-Type': 'application/json' },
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

  let initRes = await doInit();
  if (initRes.status === 401 && (await tryRefreshHeaders())) {
    initRes = await doInit();
  }

  if (initRes.status === 404 || initRes.status === 405) {
    return sendSingleDirectUpload({ ...params, headers: activeHeaders });
  }
  if (!initRes.ok) {
    const rawErr = await initRes.text().catch(() => '');
    throw new Error(extractErrorDetail(rawErr, `Không thể khởi tạo phiên tải tệp "${file.name}".`));
  }

  const initData = await initRes.json();
  uploadId = String(initData?.uploadId || '').trim();
  if (!uploadId) {
    throw new Error(`Máy chủ không trả về mã phiên tải tệp "${file.name}".`);
  }
  const chunkSize = Math.max(256 * 1024, Number(initData?.chunkSize || DEFAULT_CHUNK_SIZE));
  const totalChunks = Math.max(1, Number(initData?.totalChunks || Math.ceil(file.size / chunkSize)));
  let activeLimit = Math.max(1, Math.min(totalChunks, params.concurrency || DEFAULT_CONCURRENCY));
  const maxWorkers = activeLimit;

  const chunkProgress = new Array<number>(totalChunks).fill(0);
  const startTime = Date.now();
  let maxLoadedReported = 0;
  let completedChunks = 0;
  const speedSamples: Array<{ ts: number; bytes: number }> = [];

  let inFlight = 0;
  const slotWaiters: Array<() => void> = [];
  const notifySlotWaiters = () => {
    while (slotWaiters.length > 0) {
      const wake = slotWaiters.shift();
      wake?.();
    }
  };
  const downgradeConcurrency = () => {
    if (activeLimit > 1) {
      activeLimit = 1;
    }
  };

  const computeSlidingSpeed = (now: number, totalLoaded: number): number => {
    const cutoff = now - SPEED_WINDOW_MS;
    while (speedSamples.length > 0 && speedSamples[0].ts < cutoff) {
      speedSamples.shift();
    }
    if (speedSamples.length === 0) {
      const elapsedSec = Math.max(0.25, (now - startTime) / 1000);
      return totalLoaded / (1024 * 1024) / elapsedSec;
    }
    const windowBytes = speedSamples.reduce((acc, s) => acc + s.bytes, 0);
    const spanSec = Math.max(0.25, (now - speedSamples[0].ts) / 1000);
    return windowBytes / (1024 * 1024) / spanSec;
  };

  const emitProgress = (phase: UploadProgressPhase) => {
    const now = Date.now();
    const sumBytes = chunkProgress.reduce((acc, v) => acc + v, 0);
    const nextLoaded = Math.max(maxLoadedReported, Math.min(file.size, sumBytes));
    const delta = nextLoaded - maxLoadedReported;
    if (delta > 0) {
      speedSamples.push({ ts: now, bytes: delta });
      maxLoadedReported = nextLoaded;
    }
    const rawSpeed = computeSlidingSpeed(now, maxLoadedReported);
    if (
      phase === 'uploading' &&
      rawSpeed < LOW_SPEED_DOWNGRADE_MBS &&
      (completedChunks >= 1 || now - startTime >= 1500)
    ) {
      downgradeConcurrency();
    }
    const speedMBs = rawSpeed.toFixed(1);
    const percent = Math.min(100, Math.round((maxLoadedReported / Math.max(1, file.size)) * 100));
    onProgress({
      loadedBytes: maxLoadedReported,
      totalBytes: file.size,
      percent,
      speedMBs,
      phase,
      parallelStreams: activeLimit,
    });
  };

  let nextIdx = 0;
  let fatalError: unknown = null;

  const acquireSlot = async (): Promise<boolean> => {
    while (!aborted && !fatalError && nextIdx < totalChunks && inFlight >= activeLimit) {
      await new Promise<void>((resolve) => {
        slotWaiters.push(resolve);
      });
    }
    if (aborted || fatalError || nextIdx >= totalChunks) return false;
    inFlight += 1;
    return true;
  };

  const releaseSlot = () => {
    inFlight = Math.max(0, inFlight - 1);
    notifySlotWaiters();
  };

  const runWorker = async () => {
    while (await acquireSlot()) {
      const idx = nextIdx++;
      if (idx >= totalChunks) {
        releaseSlot();
        return;
      }
      const start = idx * chunkSize;
      const end = Math.min(file.size, start + chunkSize);
      const sliceBlob = file.slice(start, end);
      const partUrl = `${apiBase}/documents/upload/chunk/${uploadId}/${idx}`;

      let attempt = 0;
      let refreshedOn401 = false;
      try {
        while (true) {
          if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');
          try {
            await sendXhrChunk(
              partUrl,
              activeHeaders,
              sliceBlob,
              `${file.name}.part${idx}`,
              CHUNK_TIMEOUT_MS,
              activeXhrs,
              (loaded) => {
                chunkProgress[idx] = Math.max(chunkProgress[idx], loaded);
                emitProgress('uploading');
              }
            );
            completedChunks += 1;
            break;
          } catch (err: any) {
            if (aborted || err?.message === 'UPLOAD_ABORTED_BY_USER') {
              throw new Error('UPLOAD_ABORTED_BY_USER');
            }
            const status = Number(err?.status ?? 0);
            if (status === 401 && !refreshedOn401 && (await tryRefreshHeaders())) {
              refreshedOn401 = true;
              continue;
            }
            const isTransient = status === 0 || status >= 500 || status === 429;
            if (isTransient) {
              downgradeConcurrency();
            }
            if (!isTransient || attempt >= MAX_CHUNK_RETRIES) {
              throw err;
            }
            attempt += 1;
            emitProgress('reconnecting');
            await new Promise((r) => setTimeout(r, attempt * 600));
            if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');
            emitProgress('uploading');
          }
        }
      } catch (err) {
        fatalError = err;
        notifySlotWaiters();
        throw err;
      } finally {
        releaseSlot();
      }
    }
  };

  try {
    await Promise.all(Array.from({ length: maxWorkers }, () => runWorker()));
    if (aborted) throw new Error('UPLOAD_ABORTED_BY_USER');

    emitProgress('assembling');
    const completeController = new AbortController();
    onRegisterAbort(() => {
      aborted = true;
      completeController.abort();
      cleanupUploadSession();
    });
    const doComplete = () =>
      fetch(`${apiBase}/documents/upload/chunk/${encodeURIComponent(uploadId)}/complete`, {
        method: 'POST',
        headers: activeHeaders,
        signal: completeController.signal,
      }).catch((err) => {
        if (aborted || err?.name === 'AbortError') throw new Error('UPLOAD_ABORTED_BY_USER');
        throw err;
      });
    let compRes = await doComplete();
    if (compRes.status === 401 && (await tryRefreshHeaders())) compRes = await doComplete();
    if (!compRes.ok) {
      const rawCompErr = await compRes.text().catch(() => '');
      throw new Error(extractErrorDetail(rawCompErr, `Không thể ghép tệp "${file.name}" trên máy chủ.`));
    }
    return await compRes.json().catch(() => ({}));
  } catch (err) {
    abortActiveXhrs();
    if (!aborted) cleanupUploadSession();
    throw err;
  }
}
