import apiClient, { API_BASE } from '../apiClient';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { QuantaNetworkMonitor } from '../quantaNetworkMonitor';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';
import {
  normalizeQuestionPatch,
  toApiQuestionPatchBody,
} from '../../utils/questionPatchNormalizer';
import {
  getStoredQuestions,
  type RegisterFn,
  saveStoredQuestions,
  uploadQuestionImage,
} from './examCommandsHelpers';

export function registerExamReviewCommand(register: RegisterFn): void {
  register('exam.review', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const action = String(params?.action || params?.reviewAction || 'approve_all').trim().toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const skipStorageSync = Boolean(params?.skipStorageSync ?? silentSync);
    const delta = params?.deltaPayload;

    if (action === 'proceed_to_bank') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!skipNavigate) {
            await navigateToScreen('bank');
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-studio-header', 'Ngân hàng Đề thi Bước 4', 800, { skipVisual });
          }
          return { ok: true, status: 'navigated', data: { action: 'proceed_to_bank', screen: 'bank' } };
        },
        { skipVisual }
      );
    }

    if (action === 'save_diagram' || action === 'snip_question' || action === 'upload_image') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const uploadRes = await uploadQuestionImage(params);
          if (!uploadRes.ok) {
            return {
              ok: false,
              status: uploadRes.status,
              error: uploadRes.error,
              data: { action, ...(uploadRes.data || {}) },
            };
          }
          return {
            ok: true,
            status: 'uploaded',
            data: { action, ...(uploadRes.data || {}) },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'delete_exam') {
      const targetExamId = String(delta?.deletedExamId || delta?.examId || delta?.id || params?.examId || '').trim();
      if (!targetExamId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu examId để xóa đề thi.' };
      }
      if (!skipNavigate) {
        await navigateToScreen('bank');
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(targetExamId)}`, {
              method: 'DELETE',
              headers: user.id ? { 'X-User-Id': user.id } : {},
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Xóa đề thi thất bại (${res.status}).` };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              bankAction: 'delete',
              examId: targetExamId,
              deletedExamId: targetExamId,
            });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-header-saved-exams-btn', 'Xóa đề thi đã lưu', 800, { skipVisual });
          }
          return { ok: true, status: 'deleted', data: { action: 'delete_exam', examId: targetExamId, deletedExamId: targetExamId } };
        },
        { skipVisual }
      );
    }

    if (action === 'delete_question' || action === 'create_question' || action === 'generate_variants') {
      const targetBankScreen = params?.targetScreen === 'review' ? 'review' : 'bank';
      if (!skipNavigate) {
        await navigateToScreen(targetBankScreen);
      }
      const qId = String(delta?.deletedQuestionId || delta?.questionId || params?.questionId || '').trim();
      if (action === 'delete_question' && !qId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu questionId để xóa câu hỏi.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let payloadRes: any = delta && typeof delta === 'object' ? delta : null;
          if (!alreadyExecuted) {
            const endpoint =
              action === 'delete_question'
                ? `${API_BASE}/questions/${encodeURIComponent(qId)}`
                : action === 'create_question'
                ? `${API_BASE}/questions`
                : `${API_BASE}/generate-variants`;
            const method = action === 'delete_question' ? 'DELETE' : 'POST';
            const res = await apiClient.fetch(endpoint, {
              method,
              headers: {
                ...(method !== 'DELETE' ? { 'Content-Type': 'application/json' } : {}),
                ...(user.id ? { 'X-User-Id': user.id } : {}),
              },
              ...(method !== 'DELETE' ? { body: JSON.stringify(params?.payload || params?.question || params || {}) } : {}),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Thao tác ${action} thất bại (${res.status}).` };
            }
            payloadRes = await res.json().catch(() => payloadRes);
          }
          const storedNow = !skipStorageSync ? getStoredQuestions(user.id) : [];
          if (action === 'delete_question' && storedNow.length > 0) {
            const nextStored = storedNow.filter((q) => String(q?.id || '') !== qId);
            saveStoredQuestions(user.id, nextStored);
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: nextStored });
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              bankAction: action === 'generate_variants' ? 'reshuffle' : action,
              ...(action === 'delete_question' ? { deletedQuestionId: qId, questionId: qId } : {}),
              ...(payloadRes && typeof payloadRes === 'object' ? payloadRes : {}),
            });
          }
          return { ok: true, status: action === 'delete_question' ? 'deleted' : 'completed', data: { action, questionId: qId || undefined, ...(payloadRes && typeof payloadRes === 'object' ? payloadRes : {}) } };
        },
        { skipVisual }
      );
    }

    const reviewTargetScreen = params?.targetScreen === 'bank' ? 'bank' : 'review';
    if (!skipNavigate) {
      await navigateToScreen(reviewTargetScreen);
      if (reviewTargetScreen === 'review' && !silentSync && typeof document !== 'undefined' && !document.querySelector('[data-testid="review-main-workspace"]')) {
        await QuantaNetworkMonitor.waitForCondition(
          () => {
            const el = document.querySelector<HTMLElement>('[data-testid="review-main-workspace"]');
            return el && QuantaDOMOperator.isVisible(el) ? el : null;
          },
          { timeoutMs: 1500, label: 'Màn hình Bước 3 Thẩm định Câu hỏi' }
        );
      }
    }

    let targetQuestionId = String(delta?.questionId || params?.questionId || '').trim();
    const idxMatch = /^idx-(\d+)$/i.exec(targetQuestionId);
    const needIdxLookup =
      (idxMatch !== null) || (!targetQuestionId && typeof params?.questionIndex === 'number' && params.questionIndex > 0);
    const stored =
      !skipStorageSync || needIdxLookup
        ? getStoredQuestions(user.id)
        : [];
    if (idxMatch) {
      const resolvedItem = stored[Number(idxMatch[1]) - 1];
      if (resolvedItem?.id) targetQuestionId = String(resolvedItem.id);
    } else if (!targetQuestionId && typeof params?.questionIndex === 'number' && params.questionIndex > 0) {
      const item = stored[params.questionIndex - 1];
      if (item?.id) targetQuestionId = String(item.id);
    }

    if (action === 'select_question') {
      if (!targetQuestionId) {
        return { ok: false, status: 'not_found', error: 'Không xác định được câu hỏi cần chọn trên Bước 3.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!silentSync) {
            await quantaUIDispatcher.dispatch({ type: 'SELECT_QUESTION', payload: { questionId: targetQuestionId } });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('review-main-workspace', 'Chọn câu hỏi Bước 3', 800, { skipVisual });
          }
          return { ok: true, status: 'selected', data: { action: 'select_question', questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    if (action === 'patch_question') {
      if (!targetQuestionId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu questionId để cập nhật câu hỏi.' };
      }
      const patch = delta?.patch || params?.patch || params?.question || {};
      const prevType = params?.previousQuestionType;
      const normPatch = normalizeQuestionPatch(patch, prevType);
      const typeChanged = Boolean(normPatch.questionType && normPatch.questionType !== prevType);
      const resolvedUserId = String(params?.userId || user.id || '').trim();
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const bodyPayload = toApiQuestionPatchBody(normPatch, typeChanged);
            const res = await apiClient.fetch(`${API_BASE}/questions/${encodeURIComponent(targetQuestionId)}`, {
              method: 'PUT',
              headers: {
                'Content-Type': 'application/json',
                ...(resolvedUserId ? { 'X-User-Id': resolvedUserId } : {}),
              },
              body: JSON.stringify(bodyPayload),
            });
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { action: 'patch_question', questionId: targetQuestionId, httpStatus: res.status },
              };
            }
          }
          if (!silentSync) {
            await quantaUIDispatcher.dispatch({
              type: 'UPDATE_QUESTION',
              payload: { questionId: targetQuestionId, ...normPatch },
            });
            dispatchWindowEvent('quanta:qbank-action', {
              updatedQuestion: { id: targetQuestionId, ...normPatch },
            });
          }
          return { ok: true, status: 'patched', data: { action: 'patch_question', questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    if (action === 'approve_all') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const explicitIds = Array.isArray(params?.questionIds)
            ? params.questionIds.map((id: any) => String(id)).filter(Boolean)
            : Array.isArray(delta?.questionIds)
              ? delta.questionIds.map((id: any) => String(id)).filter(Boolean)
              : null;
          const pendingIds =
            explicitIds ?? stored.filter((q) => q?.status === 'pending' && q?.id).map((q) => String(q.id));
          if (pendingIds.length > 0 && !alreadyExecuted) {
            const lecturerId = params?.includeLecturerId === false ? undefined : params?.lecturerId || user.id || undefined;
            const res = await apiClient.fetch(`${API_BASE}/questions/batch-approve`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', ...(user.id ? { 'X-User-Id': user.id } : {}) },
              body: JSON.stringify({
                question_ids: pendingIds,
                ...(lecturerId ? { lecturerId } : {}),
              }),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Duyệt hàng loạt thất bại (${res.status}).` };
            }
          }
          if (stored.length > 0 && (!skipStorageSync || !silentSync) && (pendingIds.length > 0 || alreadyExecuted)) {
            const targetIdSet = explicitIds && explicitIds.length > 0 ? new Set(explicitIds) : null;
            const updated = stored.map((q) =>
              targetIdSet
                ? q?.id && targetIdSet.has(String(q.id))
                  ? { ...q, status: 'approved' }
                  : q
                : q?.status === 'pending'
                  ? { ...q, status: 'approved' }
                  : q
            );
            if (!skipStorageSync) {
              saveStoredQuestions(user.id, updated);
            }
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: updated });
            }
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('review-batch-approve-btn', 'Duyệt tất cả câu hỏi', 800, { skipVisual });
          }
          return {
            ok: true,
            status: pendingIds.length > 0 || alreadyExecuted ? 'approved_all' : 'already_approved',
            data: { action: 'approve_all', count: pendingIds.length, screen: 'review' },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'approve' || action === 'reject') {
      if (!targetQuestionId) {
        return { ok: false, status: 'invalid_params', error: `Thiếu questionId để thực hiện "${action}".` };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/questions/${encodeURIComponent(targetQuestionId)}/review`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', ...(user.id ? { 'X-User-Id': user.id } : {}) },
              body: JSON.stringify({
                action,
                lecturerId: user.id || undefined,
                comment: params?.note || undefined,
              }),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Đánh giá câu hỏi thất bại (${res.status}).` };
            }
          }
          const nextStatus = action === 'approve' ? 'approved' : 'rejected';
          if (stored.length > 0 && (!skipStorageSync || !silentSync)) {
            const updated = stored.map((q) => (q?.id === targetQuestionId ? { ...q, status: nextStatus } : q));
            if (!skipStorageSync) {
              saveStoredQuestions(user.id, updated);
            }
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: updated });
            }
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible(
              action === 'approve' ? 'review-decision-approve-btn' : 'review-decision-reject-btn',
              action === 'approve' ? 'Phê duyệt câu hỏi' : 'Từ chối câu hỏi',
              800,
              { skipVisual }
            );
          }
          return { ok: true, status: nextStatus, data: { action, questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    return { ok: false, status: 'invalid_params', error: `Hành động exam.review không hợp lệ: "${action}".` };
  });
}
