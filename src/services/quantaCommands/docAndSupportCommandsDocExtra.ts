import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import { dispatchWindowEvent, playCommandWithReplay } from './helpers';
import {
  buildUserHeaders,
  type DocActionCtx,
  extractApiError,
  parseJsonSafe,
} from './docAndSupportCommandsHelpers';

export async function handleDocSecondaryAction(ctx: DocActionCtx): Promise<CommandResult | null> {
  const { user, params, action, alreadyExecuted, skipVisual, silentSync, delta, docId } = ctx;

  if (action === 'share_email') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để chia sẻ qua email.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const recipientEmails: string[] = Array.isArray(params?.recipientEmails)
            ? params.recipientEmails
            : params?.recipientEmail
            ? [String(params.recipientEmail)]
            : [];
          const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/share-email`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
            body: JSON.stringify({
              recipient_email: params?.recipientEmail || recipientEmails[0] || '',
              recipient_emails: recipientEmails,
              message: String(params?.message ?? ''),
              attach_file: Boolean(params?.attachFile ?? params?.attach_file),
            }),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Gửi email thất bại (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        return {
          ok: true,
          status: 'shared_email',
          data: {
            action: 'share_email',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'confirm_ocr') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để xác nhận OCR.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        const ocrAction = params?.ocrAction === 'cancel' || params?.decision === 'cancel' ? 'cancel' : 'proceed';
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/confirm-ocr`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
            body: JSON.stringify({ action: ocrAction }),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Xác nhận OCR thất bại (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', { documentId: docId, ocrAction, ...(delta || {}) });
        }
        return {
          ok: true,
          status: 'ocr_confirmed',
          data: {
            action: 'confirm_ocr',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'cancel' || action === 'cancel_processing') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để dừng xử lý.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/cancel`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
            body: JSON.stringify({}),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Không thể dừng tác vụ (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', {
            updatedDoc: { id: docId, status: 'cancelled', progress: 0 },
            ...(delta || {}),
          });
        }
        return {
          ok: true,
          status: 'cancelled',
          data: {
            action: 'cancel',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'retry_scan') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để quét lại.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/retry-scan`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Không thể chạy quét lại (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', {
            updatedDoc: { id: docId, status: 'screening', progress: 10 },
            ...(delta || {}),
          });
        }
        return {
          ok: true,
          status: 'retrying',
          data: {
            action: 'retry_scan',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'reprocess') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để phục hồi font.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const mode = encodeURIComponent(String(params?.mode || 'unified'));
          const forceReparse = params?.forceReparse !== false;
          const background = params?.background !== false;
          const res = await apiClient.fetch(
            `${API_BASE}/documents/documents/${encodeURIComponent(docId)}/reprocess?mode=${mode}&force_reparse=${forceReparse}&background=${background}`,
            {
              method: 'POST',
              headers: buildUserHeaders(user, params),
            }
          );
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Không thể phục hồi font giáo trình (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', {
            documentId: docId,
            reprocessed: true,
            ...(resJson && typeof resJson === 'object' ? { updatedDoc: { id: docId, ...resJson } } : {}),
            ...(delta || {}),
          });
        }
        return {
          ok: true,
          status: 'reprocessing',
          data: {
            action: 'reprocess',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'resolve_similar') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình chờ xác nhận trùng lặp.' };
    }
    const resolveAction = String(params?.resolveAction || params?.resolve_action || '').trim().toLowerCase();
    if (!['attach_lineage', 'keep_independent', 'discard_use_existing'].includes(resolveAction)) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu lựa chọn xử lý trùng lặp hợp lệ.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/resolve-similar`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
            body: JSON.stringify({
              action: resolveAction,
              version_note: params?.versionNote || params?.version_note || undefined,
            }),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Không thể xử lý xác nhận trùng lặp (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', { updatedDocId: docId, ...(delta || {}) });
        }
        return {
          ok: true,
          status: 'resolved',
          data: {
            action: 'resolve_similar',
            documentId: docId,
            resolveAction,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  if (action === 'analyze_metadata') {
    if (!docId) {
      return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để phân tích siêu dữ liệu.' };
    }
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resJson: any = null;
        let httpStatus = 200;
        if (!alreadyExecuted) {
          const res = await apiClient.fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/analyze-metadata`, {
            method: 'POST',
            headers: buildUserHeaders(user, params, { includeContentType: true }),
          });
          httpStatus = res.status;
          resJson = await parseJsonSafe(res);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              error: extractApiError(resJson, `Không thể phân tích siêu dữ liệu (${res.status}).`),
              data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
            };
          }
        }
        const updatedMeta =
          delta && typeof delta === 'object'
            ? { id: docId, ...delta }
            : { id: docId, ...(resJson && typeof resJson === 'object' ? resJson : {}) };
        if (!silentSync) {
          dispatchWindowEvent('quanta:textbook-sync', { updatedDoc: updatedMeta, ...(delta || {}) });
        }
        return {
          ok: true,
          status: 'analyzed',
          data: {
            action: 'analyze_metadata',
            documentId: docId,
            httpStatus,
            ...(resJson && typeof resJson === 'object' ? resJson : {}),
          },
        };
      },
      { skipVisual }
    );
  }

  return null;
}
