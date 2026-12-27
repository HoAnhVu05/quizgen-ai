import apiClient, { API_BASE } from '../apiClient';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import type { CommandHandler } from '../quantaCommandRegistry';
import type { VisualStep } from '../quantaVisualPlayer';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  resolveDocumentTarget,
  spotlightIfVisible,
  waitForScreenReady,
} from './helpers';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;

function buildUserHeaders(
  user: ReturnType<typeof getCurrentUserFromStorage>,
  params: any,
  opts?: { lowercase?: boolean; includeContentType?: boolean }
): Record<string, string> {
  const headers: Record<string, string> = {};
  if (opts?.includeContentType) {
    headers['Content-Type'] = 'application/json';
  }
  const uid = params?.userId ?? user.id;
  const email = params?.userEmail ?? user.email;
  const role = params?.userRole;
  const tier = params?.userTier;
  if (opts?.lowercase) {
    if (uid) headers['x-user-id'] = String(uid);
    if (email) headers['x-user-email'] = String(email);
    if (role) headers['x-user-role'] = String(role).toUpperCase();
    if (tier) headers['x-user-tier'] = String(tier);
  } else {
    if (uid) headers['X-User-Id'] = String(uid);
    if (email) headers['X-User-Email'] = String(email);
    if (role) headers['X-User-Role'] = String(role);
  }
  return headers;
}

async function parseJsonSafe(res: Response): Promise<any> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

function extractApiError(errJson: any, fallback: string): string {
  if (!errJson || typeof errJson !== 'object') return fallback;
  if (typeof errJson.detail === 'string' && errJson.detail.trim()) return errJson.detail;
  if (typeof errJson.message === 'string' && errJson.message.trim()) return errJson.message;
  return fallback;
}

/**
 * Đăng ký lệnh Giáo trình & Trung tâm Hỗ trợ (`doc.manage`, `support.ticket`).
 */
export function registerDocAndSupportCommands(register: RegisterFn): void {
  register('doc.manage', async (params: any = {}) => {
    const rawAction = String(params?.action || 'preview').trim().toLowerCase();
    const actionAlias: Record<string, string> = {
      'set-default-version': 'set_default_version',
      cancel_ocr: 'cancel',
      retry: 'retry_scan',
      analyze: 'analyze_metadata',
      share: 'toggle_share',
      unshare: 'toggle_share',
      update_metadata: 'update',
      edit: 'update',
      inspect: 'preview',
      open: 'preview',
      view: 'preview',
    };
    const action = actionAlias[rawAction] || rawAction;
    if (rawAction === 'share') {
      if (params?.isShared === false || params?.is_shared === false || String(params?.sharingScope || params?.sharing_scope || '').toLowerCase() === 'private') {
        // Explicit private request wins even when action alias is 'share'
      }
    }
    const effectiveIsShared =
      rawAction === 'unshare'
        ? false
        : typeof params?.isShared === 'boolean'
        ? params.isShared
        : typeof params?.is_shared === 'boolean'
        ? params.is_shared
        : String(params?.sharingScope || params?.sharing_scope || '').toLowerCase() === 'private'
        ? false
        : rawAction === 'share'
        ? true
        : undefined;
    const user = getCurrentUserFromStorage();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const delta = params?.deltaPayload;
    let docId = String(delta?.deletedDocId || delta?.id || delta?.documentId || params?.documentId || '').trim();
    let docName = String(delta?.name || params?.documentName || '').trim();

    if (!skipNavigate) {
      await navigateToScreen('upload');
    }

    if (!docId && docName && !alreadyExecuted) {
      const found = await resolveDocumentTarget(undefined, docName);
      if (found) {
        docId = String(found.id || '');
        docName = String(found.name || docName);
      }
    }

    if (action === 'delete') {
      if (!docId) {
        return { ok: false, status: 'not_found', error: `Không tìm thấy giáo trình "${docName || ''}" để xóa.` };
      }
      const deleteScope = String(params?.deleteScope || params?.delete_scope || 'version').toLowerCase() === 'lineage' ? 'lineage' : 'version';
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}?scope=${encodeURIComponent(deleteScope)}`, {
              method: 'DELETE',
              headers: buildUserHeaders(user, params),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok && res.status !== 404) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Xóa giáo trình thất bại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          if (typeof localStorage !== 'undefined') {
            try {
              if (localStorage.getItem('quizgen_selected_book_id') === docId) {
                localStorage.removeItem('quizgen_selected_book_id');
                localStorage.removeItem('quizgen_selected_book_name');
              }
            } catch {}
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', { deletedDocId: docId, ...(delta || {}) });
          }
          if (!params?.visualSteps && !skipVisual) {
            await spotlightIfVisible(`textbook-my-delete-btn-${docId}`, 'Xóa giáo trình', 800, { skipVisual });
          }
          return {
            ok: true,
            status: 'deleted',
            data: {
              action: 'delete',
              documentId: docId,
              documentName: docName,
              httpStatus,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'toggle_share') {
      if (!docId && !alreadyExecuted) {
        return { ok: false, status: 'not_found', error: `Không tìm thấy giáo trình "${docName || ''}" để cập nhật chia sẻ.` };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const targetState =
              typeof effectiveIsShared === 'boolean'
                ? effectiveIsShared
                : typeof params?.is_shared === 'boolean'
                ? params.is_shared
                : true;
            const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/share`, {
              method: 'POST',
              headers: buildUserHeaders(user, params, { includeContentType: true }),
              body: JSON.stringify({
                is_shared: targetState,
                sharing_scope: params?.sharingScope || params?.sharing_scope || (targetState ? 'department' : 'private'),
                apply_scope: String(params?.applyScope || params?.apply_scope || 'lineage').toLowerCase() === 'version' ? 'version' : 'lineage',
                author_name: params?.authorName || params?.author_name || user.fullName || 'Giảng viên',
              }),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Cập nhật chia sẻ thất bại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          const updatedDoc =
            delta && typeof delta === 'object'
              ? delta
              : { id: docId, name: docName, ...(resJson && typeof resJson === 'object' ? resJson : {}), ...params?.updates };
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', { updatedDoc });
          }
          return {
            ok: true,
            status: 'updated',
            data: {
              action: 'toggle_share',
              documentId: docId,
              httpStatus,
              updatedDoc,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'update' || action === 'rename') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const updatedDoc = delta && typeof delta === 'object' ? delta : { id: docId, name: docName, ...params?.updates };
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', { updatedDoc });
          }
          return { ok: true, status: 'updated', data: { action, documentId: docId, updatedDoc } };
        },
        { skipVisual }
      );
    }

    if (action === 'set_default_version') {
      if (!docId) {
        return { ok: false, status: 'not_found', error: 'Thiếu mã phiên bản giáo trình để đặt làm mặc định.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/set-default-version`, {
              method: 'POST',
              headers: buildUserHeaders(user, params),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Không thể đặt bản mặc định (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', { updatedDoc: { id: docId, isActiveVersion: true }, ...(delta || {}) });
          }
          return {
            ok: true,
            status: 'default_version_set',
            data: {
              action: 'set_default_version',
              documentId: docId,
              httpStatus,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'approve_hod' || action === 'approve') {
      if (!docId) {
        return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để thẩm định HOD.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const targetApproved =
              typeof params?.isApproved === 'boolean'
                ? params.isApproved
                : typeof params?.is_approved === 'boolean'
                ? params.is_approved
                : true;
            const res = await apiClient.fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/approve`, {
              method: 'POST',
              headers: buildUserHeaders(user, params, { includeContentType: true }),
              body: JSON.stringify({ is_approved: targetApproved }),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Không thể đóng dấu thẩm định (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', {
              updatedDoc: {
                id: docId,
                isApproved: resJson?.isApproved,
                approvedBy: resJson?.approvedBy,
                approvedAt: resJson?.approvedAt,
              },
              ...(delta || {}),
            });
          }
          return {
            ok: true,
            status: 'hod_approved',
            data: {
              action: 'approve_hod',
              documentId: docId,
              httpStatus,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'report') {
      if (!docId) {
        return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để gửi báo cáo.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/report`, {
              method: 'POST',
              headers: buildUserHeaders(user, params, { includeContentType: true }),
              body: JSON.stringify({
                category: params?.category || 'font_or_math_error',
                pageHint: params?.pageHint ? String(params.pageHint).trim() : undefined,
                reason: String(params?.reason || '').trim(),
              }),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Không thể gửi báo cáo (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', { documentId: docId, reported: true, ...(delta || {}) });
          }
          return {
            ok: true,
            status: 'reported',
            data: {
              action: 'report',
              documentId: docId,
              httpStatus,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'appeal') {
      if (!docId) {
        return { ok: false, status: 'not_found', error: 'Thiếu mã giáo trình để gửi khiếu nại.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resJson: any = null;
          let httpStatus = 200;
          const reason = String(params?.reason || '').trim();
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}/appeal`, {
              method: 'POST',
              headers: buildUserHeaders(user, params, { includeContentType: true }),
              body: JSON.stringify({ reason }),
            });
            httpStatus = res.status;
            resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Không thể gửi khiếu nại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:textbook-sync', {
              updatedDoc: {
                id: docId,
                status: 'appealing',
                moderationStatus: 'appealing',
                appealStatus: 'pending',
                appealReason: reason,
              },
              ...(delta || {}),
            });
          }
          return {
            ok: true,
            status: 'appealed',
            data: {
              action: 'appeal',
              documentId: docId,
              httpStatus,
              ...(resJson && typeof resJson === 'object' ? resJson : {}),
            },
          };
        },
        { skipVisual }
      );
    }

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

    if (!docId && !docName) {
      return { ok: false, status: 'invalid_params', error: 'Thiếu documentId hoặc documentName để xem giáo trình.' };
    }
    const matchedDoc = alreadyExecuted ? null : await resolveDocumentTarget(docId, docName);
    if (!alreadyExecuted && !matchedDoc) {
      return { ok: false, status: 'not_found', error: `Không tìm thấy giáo trình "${docName || docId}" để mở xem.` };
    }
    const finalDocId = String(matchedDoc?.id || docId || '').trim();
    const finalDocName = String(matchedDoc?.name || docName || '').trim();
    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!skipNavigate) {
          await navigateToScreen('upload');
          await waitForScreenReady('upload');
        }
        dispatchWindowEvent('quanta:open-doc-preview', {
          documentId: finalDocId,
          documentName: finalDocName,
          pageNumber: params?.pageNumber,
        });
        if (finalDocId && !params?.visualSteps && !skipVisual) {
          await spotlightIfVisible(`textbook-my-view-original-btn-${finalDocId}`, 'Xem chi tiết giáo trình', 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'preview_opened',
          data: { action: 'preview', documentId: finalDocId, documentName: finalDocName, pageNumber: params?.pageNumber },
        };
      },
      { skipVisual, alreadyExecuted }
    );
  });

  register('support.ticket', async (params: any = {}) => {
    const action = String(params?.action || 'create').trim().toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const delta = params?.deltaPayload;
    const user = getCurrentUserFromStorage();

    const attachmentFiles: File[] = [
      ...(Array.isArray(params?.attachments) ? params.attachments : []),
      ...(params?.attachmentFile ? [params.attachmentFile] : []),
    ].filter(Boolean);

    if (action === 'reply') {
      const ticketId = String(params?.ticketId || params?.id || delta?.ticketId || delta?.id || '').trim();
      const msgBody = String(params?.messageBody || params?.message_body || params?.message || params?.text || '').trim();
      if (!ticketId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã phiếu hỗ trợ (ticketId) để gửi phản hồi.' };
      }
      if (!msgBody && attachmentFiles.length === 0) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu nội dung phản hồi hoặc tệp đính kèm.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let newMsg: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const headers = buildUserHeaders(user, params, { lowercase: true, includeContentType: true });
            const res = await apiClient.fetch(`${API_BASE}/support/tickets/${encodeURIComponent(ticketId)}/messages`, {
              method: 'POST',
              headers,
              body: JSON.stringify({ message_body: msgBody || 'Đã gửi ảnh/tệp minh chứng bổ sung.' }),
            });
            httpStatus = res.status;
            const resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Gửi phản hồi thất bại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail },
              };
            }
            newMsg = resJson;

            if (attachmentFiles.length > 0 && typeof FormData !== 'undefined') {
              const formData = new FormData();
              attachmentFiles.forEach((f: File) => formData.append('files', f));
              if (newMsg?.id) {
                formData.append('message_id', String(newMsg.id));
              }
              const attRes = await apiClient.fetch(
                `${API_BASE}/support/tickets/${encodeURIComponent(ticketId)}/attachments`,
                {
                  method: 'POST',
                  headers: buildUserHeaders(user, params, { lowercase: true }),
                  body: formData,
                }
              );
              if (attRes.ok) {
                const uploadedAtts = await parseJsonSafe(attRes);
                if (newMsg && typeof newMsg === 'object') {
                  newMsg.attachments = uploadedAtts;
                }
              }
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:support-sync', { ticketId, replyMessage: newMsg });
          }
          return {
            ok: true,
            status: 'replied',
            data: { action: 'reply', ticketId, message: newMsg, httpStatus },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'close' || action === 'resolve' || action === 'reopen' || action === 'update_status') {
      const ticketId = String(params?.ticketId || params?.id || delta?.ticketId || delta?.id || '').trim();
      if (!ticketId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã phiếu hỗ trợ (ticketId) để cập nhật trạng thái.' };
      }
      const targetStatus = String(
        params?.ticketStatus ||
          (action === 'close'
            ? 'CLOSED'
            : action === 'resolve'
            ? 'RESOLVED'
            : action === 'reopen'
            ? 'OPEN'
            : params?.status || 'CLOSED')
      )
        .trim()
        .toUpperCase();

      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let updatedTicket: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/support/tickets/${encodeURIComponent(ticketId)}/status`, {
              method: 'PATCH',
              headers: buildUserHeaders(user, params, { lowercase: true, includeContentType: true }),
              body: JSON.stringify({
                status: targetStatus,
                ...(params?.note ? { note: String(params.note) } : {}),
              }),
            });
            httpStatus = res.status;
            const resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Cập nhật trạng thái phiếu hỗ trợ thất bại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail },
              };
            }
            updatedTicket = resJson;
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:support-sync', { ticketId, updatedTicket });
          }
          return {
            ok: true,
            status: action === 'close' ? 'closed' : 'status_updated',
            data: { action, ticketId, ticket: updatedTicket, httpStatus },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'feedback' || action === 'csat') {
      const ticketId = String(params?.ticketId || params?.id || delta?.ticketId || delta?.id || '').trim();
      if (!ticketId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã phiếu hỗ trợ (ticketId) để gửi đánh giá.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let fbData: any = null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const rawRating = params?.ratingStars ?? params?.rating_stars ?? params?.rating;
            const ratingNum = rawRating === undefined || rawRating === null || rawRating === '' ? NaN : Number(rawRating);
            if (!Number.isInteger(ratingNum) || ratingNum < 1 || ratingNum > 5) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu số sao đánh giá hợp lệ (1-5).' };
            }
            const res = await apiClient.fetch(`${API_BASE}/support/tickets/${encodeURIComponent(ticketId)}/feedback`, {
              method: 'POST',
              headers: buildUserHeaders(user, params, { lowercase: true, includeContentType: true }),
              body: JSON.stringify({
                rating_stars: ratingNum,
                feedback_text: String(params?.feedbackText ?? params?.feedback_text ?? '').trim(),
                resolved_efficiently: params?.resolvedEfficiently ?? params?.resolved_efficiently ?? ratingNum >= 4,
              }),
            });
            httpStatus = res.status;
            const resJson = await parseJsonSafe(res);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: extractApiError(resJson, `Gửi đánh giá thất bại (${res.status}).`),
                data: { httpStatus: res.status, detail: resJson?.detail },
              };
            }
            fbData = resJson;
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:support-sync', { ticketId, feedback: fbData });
          }
          return {
            ok: true,
            status: 'feedback_submitted',
            data: { action: 'feedback', ticketId, feedback: fbData, httpStatus },
          };
        },
        { skipVisual }
      );
    }

    const subject = String(delta?.subject || delta?.title || params?.subject || params?.title || '').trim();
    const description = String(delta?.description || params?.description || '').trim();
    const tab = params?.tab || (alreadyExecuted ? 'my_tickets' : subject || description ? 'create_ticket' : 'faq');
    const keyword = params?.keyword || params?.text;

    const shouldReplayTicketForm = Boolean(!skipVisual && (params?.autoSubmit || alreadyExecuted) && (subject || description));
    const synthesizedSteps: VisualStep[] = shouldReplayTicketForm
      ? [
          ...(skipNavigate ? [] : [{ kind: 'navigate' as const, screen: 'support' as const, label: 'Mở Trung tâm Hỗ trợ' }]),
          {
            kind: 'open_modal',
            triggerTestId: 'support-tab-create-ticket-btn',
            modalTestId: 'support-ticket-subject-input',
            label: 'Mở biểu mẫu gửi phiếu hỗ trợ',
          },
          ...(subject
            ? [{ kind: 'type' as const, testId: 'support-ticket-subject-input', text: subject, mode: 'replace' as const, label: 'Nhập tiêu đề phiếu' }]
            : []),
          ...(description
            ? [{ kind: 'type' as const, testId: 'support-ticket-description-input', text: description, mode: 'replace' as const, label: 'Nhập mô tả vấn đề' }]
            : []),
          { kind: 'fake_click', testId: 'support-ticket-submit-btn', label: 'Gửi phiếu hỗ trợ' },
          { kind: 'sync_spotlight', testId: 'support-tab-my-tickets-btn', label: 'Đã đồng bộ phiếu hỗ trợ' },
        ]
      : [];

    const isDraftTicket = !alreadyExecuted && !params?.autoSubmit;
    const visualMode: 'ghost' | 'draft' | 'legacy' = alreadyExecuted
      ? 'ghost'
      : isDraftTicket
      ? 'draft'
      : 'legacy';

    const steps = skipVisual ? [] : params?.visualSteps || synthesizedSteps;

    return await playCommandWithReplay(
      steps,
      async () => {
        if (!skipNavigate) {
          await navigateToScreen('support');
          await waitForScreenReady('support');
        }
        if (alreadyExecuted) {
          const createdTicket = delta && typeof delta === 'object' ? delta : { subject, description };
          if (!silentSync) {
            dispatchWindowEvent('quanta:support-sync', { createdTicket });
            dispatchWindowEvent('quanta:open-support-tab', { tab: params?.tab || 'my_tickets' });
          }
          return {
            ok: true,
            status: 'submitted',
            data: { tab: params?.tab || 'my_tickets', ticketId: createdTicket?.id, createdTicket },
          };
        }

        if (params?.autoSubmit && subject && description) {
          const headers = buildUserHeaders(user, params, { lowercase: true, includeContentType: true });
          const bodyPayload: Record<string, any> = {
            subject,
            description,
            category: params.category || 'EXAM_EXPORT_ERROR',
            priority: params.priority || 'MEDIUM',
            ...(params?.userTier !== undefined ? { user_tier: params.userTier } : {}),
            ...(params?.errorContextJson !== undefined ? { error_context_json: params.errorContextJson } : {}),
          };
          const res = await apiClient.fetch(`${API_BASE}/support/tickets`, {
            method: 'POST',
            headers,
            body: JSON.stringify(bodyPayload),
          });
          if (!res.ok) {
            const errJson = await parseJsonSafe(res);
            return {
              ok: false,
              status: 'failed',
              error: `Gửi phiếu hỗ trợ thất bại (${res.status}).`,
              data: { detail: errJson?.detail, httpStatus: res.status },
            };
          }
          const created = await parseJsonSafe(res);

          if (attachmentFiles.length > 0 && created?.id && typeof FormData !== 'undefined') {
            const formData = new FormData();
            attachmentFiles.forEach((f: File) => formData.append('files', f));
            const attHeaders = buildUserHeaders(user, params, { lowercase: true });
            await apiClient.fetch(`${API_BASE}/support/tickets/${created.id}/attachments`, {
              method: 'POST',
              headers: attHeaders,
              body: formData,
            });
          }

          if (!silentSync) {
            dispatchWindowEvent('quanta:support-sync', { createdTicket: created });
            dispatchWindowEvent('quanta:open-support-tab', { tab: 'my_tickets' });
          }
          return {
            ok: true,
            status: 'submitted',
            data: { tab: 'my_tickets', ticketId: created?.id, createdTicket: created, httpStatus: res.status },
          };
        }

        if (!silentSync) {
          dispatchWindowEvent('quanta:open-support-tab', {
            tab,
            keyword,
            title: subject || undefined,
            description: description || undefined,
            category: params?.category,
            priority: params?.priority,
          });
        }

        const tabBtnMap: Record<string, string> = {
          faq: 'support-tab-faq-btn',
          my_tickets: 'support-tab-my-tickets-btn',
          create_ticket: 'support-tab-create-ticket-btn',
        };
        if (!params?.visualSteps && !skipVisual) {
          await spotlightIfVisible(tabBtnMap[tab] || 'support-tab-faq-btn', 'Trung tâm Hỗ trợ', 800, { skipVisual });
        }

        return {
          ok: true,
          status: 'prepared',
          data: { tab, keyword, title: subject, category: params?.category },
        };
      },
      { skipVisual, visualMode, alreadyExecuted, draftOnly: isDraftTicket }
    );
  });
}
