import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  resolveDocumentTarget,
  spotlightIfVisible,
  waitForScreenReady,
} from './helpers';
import type { DocActionCtx, RegisterFn } from './docAndSupportCommandsHelpers';
import { handleDocPrimaryAction } from './docAndSupportCommandsDoc';
import { handleDocSecondaryAction } from './docAndSupportCommandsDocExtra';
import { registerSupportTicketCommand } from './docAndSupportCommandsSupport';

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

    const ctx: DocActionCtx = {
      user,
      params,
      action,
      effectiveIsShared,
      alreadyExecuted,
      skipVisual,
      skipNavigate,
      silentSync,
      delta,
      docId,
      docName,
    };

    const primaryRes = await handleDocPrimaryAction(ctx);
    if (primaryRes) return primaryRes;

    const secondaryRes = await handleDocSecondaryAction(ctx);
    if (secondaryRes) return secondaryRes;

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

  registerSupportTicketCommand(register);
}
