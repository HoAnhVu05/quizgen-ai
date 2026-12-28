import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import {
  type AdminExecCallbacks,
  delay,
  emitWorkflowProgress,
  getCurrentAdminInfo,
  switchAdminTabAndWait,
  type WorkflowLiveStep,
} from './quantaAdminExecutorHelpers';

export async function runResolveTicketWorkflow(data: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
  const p = data.payload || {};
  const admin = getCurrentAdminInfo();
  const visual = QuantaDOMOperator.isVisualMode();
  const headers = {
    'Content-Type': 'application/json',
    'x-user-role': 'ADMIN',
    'x-user-email': admin.email,
    'x-user-id': admin.id,
  };

  const tRes = await apiClient.fetch(`${API_BASE}/support/tickets`, { headers });
  if (!tRes.ok) {
    callbacks?.onShowToast?.('error', 'Không tải được phiếu hỗ trợ', `HTTP ${tRes.status}`);
    return false;
  }
  const rawData = await tRes.json();
  const tickets: any[] = Array.isArray(rawData) ? rawData : (rawData?.tickets || []);

  const rawKey = String(p.ticketId || p.ticketCode || p.ticketIdOrCode || data.targetName || '')
    .trim()
    .replace(/^#/, '')
    .toLowerCase();

  const tk =
    !rawKey || rawKey === 'latest'
      ? tickets.find((t) => t.status === 'OPEN' || t.status === 'IN_PROGRESS') || tickets[0]
      : tickets.find((t) => {
          const id = String(t.id || '').toLowerCase();
          const code = String(t.ticket_code || '').toLowerCase();
          const email = String(t.user_email || '').toLowerCase();
          const subj = String(t.subject || t.title || '').toLowerCase();
          return (
            id === rawKey ||
            id.startsWith(rawKey) ||
            code === rawKey ||
            email === rawKey ||
            email.includes(rawKey) ||
            subj.includes(rawKey)
          );
        });

  if (!tk) {
    callbacks?.onShowToast?.('warning', 'Không tìm thấy phiếu hỗ trợ', `Không có phiếu nào khớp "${rawKey || 'mới nhất'}".`);
    return false;
  }

  const replyText = String(p.replyMessage || p.reply || p.message || p.content || '').trim();
  const requestedStatus = p.status ? String(p.status).toUpperCase() : '';
  const alreadyExecuted = Boolean(p.alreadyExecuted);
  const currentStatusUpper = String(p.finalStatus || tk.status || '').toUpperCase();
  const targetStatus = requestedStatus || (!replyText ? 'RESOLVED' : tk.status === 'OPEN' ? 'IN_PROGRESS' : '');
  const needsReopenBeforeReply = Boolean(
    !alreadyExecuted && replyText && ['CLOSED', 'CANCELLED'].includes(String(tk.status || '').toUpperCase())
  );
  const shortCode = `#${tk.ticket_code || String(tk.id || '').slice(0, 8)}`;
  const title = `Kế hoạch A–Z: Xử lý phiếu ${shortCode}`;

  const steps: WorkflowLiveStep[] = visual
    ? [
        { index: 1, label: 'Mở tab Hỗ trợ Kỹ thuật (Helpdesk)', status: 'running' },
        { index: 2, label: `Mở hồ sơ phiếu ${shortCode} (${tk.user_email || ''})`, status: 'pending' },
        ...(replyText
          ? [
              {
                index: 3,
                label: alreadyExecuted
                  ? 'Đồng bộ phản hồi Admin đã gửi lên luồng trao đổi'
                  : 'Gửi tin nhắn phản hồi vai trò Admin vào phiếu',
                status: 'pending' as const,
              },
            ]
          : []),
        ...(targetStatus && (alreadyExecuted || targetStatus !== tk.status || needsReopenBeforeReply)
          ? [{ index: replyText ? 4 : 3, label: `Trạng thái phiếu: ${p.finalStatus || targetStatus}`, status: 'pending' as const }]
          : []),
      ]
    : [{ index: 1, label: `${replyText ? 'Gửi phản hồi & xử lý' : 'Cập nhật'} phiếu ${shortCode}`, status: 'running' }];

  emitWorkflowProgress(title, steps);

  let postMsgStatusAfterSend = String(tk.status || '').toUpperCase();
  if (!alreadyExecuted) {
    if (needsReopenBeforeReply) {
      const rRes = await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/status`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({ status: 'IN_PROGRESS', note: 'Mở lại tạm thời để Admin Quanta phản hồi' }),
      });
      if (!rRes.ok) {
        steps[0].status = 'failed';
        emitWorkflowProgress(title, steps);
        callbacks?.onShowToast?.('error', 'Không mở lại được phiếu', `HTTP ${rRes.status}`);
        return false;
      }
      postMsgStatusAfterSend = 'IN_PROGRESS';
    }

    if (replyText) {
      const mRes = await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/messages`, {
        method: 'POST',
        headers,
        body: JSON.stringify({
          sender_role: 'ADMIN',
          sender_name: admin.fullName || 'Chuyên viên Hỗ trợ Kỹ thuật QuizGen AI',
          content: replyText,
          message_body: replyText,
          message: replyText,
        }),
      });
      if (!mRes.ok) {
        const errBody = await mRes.json().catch(() => ({}));
        steps[0].status = 'failed';
        emitWorkflowProgress(title, steps);
        callbacks?.onShowToast?.('error', 'Gửi phản hồi thất bại', String(errBody?.detail || `HTTP ${mRes.status}`));
        return false;
      }
      if (!tk.first_responded_at) postMsgStatusAfterSend = 'WAITING_USER';
    }

    if (targetStatus && (targetStatus !== postMsgStatusAfterSend || needsReopenBeforeReply)) {
      const sRes = await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/status`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({ status: targetStatus, note: `Cập nhật bởi Quanta Admin (${admin.fullName})` }),
      });
      if (!sRes.ok) {
        steps[0].status = 'failed';
        emitWorkflowProgress(title, steps);
        callbacks?.onShowToast?.('error', 'Cập nhật trạng thái thất bại', `HTTP ${sRes.status}`);
        return false;
      }
    }
  }

  if (!visual) {
    await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
    steps[0].status = 'done';
    emitWorkflowProgress(title, steps);
    callbacks?.onShowToast?.(
      'success',
      `Đã xử lý ${shortCode}`,
      replyText ? 'Đã gửi phản hồi thật vào luồng chat giảng viên.' : `Đã chuyển sang ${targetStatus || currentStatusUpper}.`
    );
    return true;
  }

  await switchAdminTabAndWait('support');
  steps[0].status = 'done';
  steps[1].status = 'running';
  emitWorkflowProgress(title, steps);

  await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
  await delay(200);

  let ticketBtn = document.querySelector<HTMLElement>(`[data-ticket-id="${tk.id}"]`);
  if (!ticketBtn || !QuantaDOMOperator.isVisible(ticketBtn)) {
    const allFilterBtn = document.querySelector<HTMLElement>('[data-testid="admin-support-filter-all-btn"]');
    if (allFilterBtn) {
      await QuantaDOMOperator.click(allFilterBtn);
      await delay(180);
    }
    ticketBtn = document.querySelector<HTMLElement>(`[data-ticket-id="${tk.id}"]`);
    if (!ticketBtn || !QuantaDOMOperator.isVisible(ticketBtn)) {
      const searchInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-search-input"]', {
        timeoutMs: 1800,
        preferModal: false,
      });
      if (searchInput && searchInput instanceof HTMLInputElement) {
        await QuantaDOMOperator.type(searchInput, String(tk.user_email || tk.id.slice(0, 8)));
        await delay(220);
        ticketBtn = document.querySelector<HTMLElement>(`[data-ticket-id="${tk.id}"]`);
      }
    }
  }

  if (ticketBtn) {
    await QuantaDOMOperator.click(ticketBtn);
    await delay(280);
    await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
    await delay(220);
  }

  for (let i = 1; i < steps.length; i++) steps[i].status = 'done';
  const replyInputEl = document.querySelector<HTMLElement>('[data-testid="admin-support-reply-input"]');
  if (replyInputEl) await QuantaDOMOperator.highlight(replyInputEl, 300);
  emitWorkflowProgress(title, steps);
  callbacks?.onShowToast?.(
    'success',
    `Đã xử lý ${shortCode}`,
    replyText ? 'Tin nhắn phản hồi của Admin đã được gửi thật tới giảng viên.' : `Đã cập nhật trạng thái ${shortCode}.`
  );
  return true;
}
