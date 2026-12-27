import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import { dispatchWindowEvent, playCommandWithReplay, spotlightIfVisible } from './helpers';
import {
  buildUserHeaders,
  type DocActionCtx,
  extractApiError,
  parseJsonSafe,
} from './docAndSupportCommandsHelpers';

export async function handleDocPrimaryAction(ctx: DocActionCtx): Promise<CommandResult | null> {
  const { user, params, action, effectiveIsShared, alreadyExecuted, skipVisual, silentSync, delta, docId, docName } = ctx;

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

  return null;
}
