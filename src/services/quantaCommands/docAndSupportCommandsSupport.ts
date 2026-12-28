import apiClient, { API_BASE } from '../apiClient';
import type { VisualStep } from '../quantaVisualPlayer';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
  waitForScreenReady,
} from './helpers';
import {
  buildUserHeaders,
  extractApiError,
  parseJsonSafe,
  type RegisterFn,
} from './docAndSupportCommandsHelpers';

export function registerSupportTicketCommand(register: RegisterFn): void {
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
