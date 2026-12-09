/**
 * Quanta Lecturer Workflows (Visual / Tree-Runner Driven)
 * Phủ đầy đủ các nghiệp vụ Giảng viên:
 * - Gửi tin nhắn Q-Group, Kết bạn, Phản hồi lời mời, Tạo nhóm mới
 * - Mở xem trước / Xóa giáo trình (Bước 1)
 * - Duyệt hàng loạt / Phê duyệt câu hỏi / Chuyển sang Bước 4 (Bước 3)
 * - Xem kho đề đã lưu / Trộn đề / Xuất Word-PDF-QTI (Bước 4)
 */

import { QuantaTreeRunner, TreeExecOptions } from './quantaTreeRunner';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { WorkflowLiveStep, WorkflowStepCallback } from './quantaWorkflowRegistry';
import apiClient, { API_BASE } from './apiClient';

export class QuantaLecturerWorkflows {
  public static async executeSendQGroupMessage(
    params: { targetId?: string; targetEmail?: string; targetName?: string; message: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Mở hội thoại Q-Group: ${params.targetName || params.targetEmail || params.targetId || 'mục tiêu'}`, status: 'running' },
      { id: '2', label: 'Soạn nội dung tin nhắn vào khung chat', status: 'pending' },
      { id: '3', label: 'Bấm gửi tin nhắn', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      targetGroupId: params.targetId,
      targetPartnerEmail: params.targetEmail,
      targetGroupName: params.targetName,
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.ensureZoneOpen('qgroup.chat_header', makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const step2 = await QuantaTreeRunner.typeAddress('qgroup-composer-message-input', params.message, {
      ...makeOpts(1),
      mode: 'replace',
    });
    if (!step2.ok) {
      steps[1].label = step2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    // Chờ nút gửi mở khóa trước khi bấm và xác nhận ô nhập đã gửi sạch
    await QuantaNetworkMonitor.waitForCondition(
      () => {
        const b = document.querySelector<HTMLElement>('[data-testid="qgroup-composer-send-btn"]');
        return b && QuantaDOMOperator.isVisible(b) && !QuantaDOMOperator.isElementDisabled(b) ? b : null;
      },
      { timeoutMs: 1500, label: 'nút Gửi tin nhắn' }
    );

    const step3 = await QuantaTreeRunner.clickAddress('qgroup-composer-send-btn', makeOpts(2));
    if (!step3.ok) {
      steps[2].label = step3.error || steps[2].label;
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    await QuantaNetworkMonitor.waitForCondition(
      () => {
        const inp = document.querySelector<HTMLInputElement | HTMLTextAreaElement>('[data-testid="qgroup-composer-message-input"]');
        return !inp || inp.value.trim() === '' ? (inp || document.body) : null;
      },
      { timeoutMs: 2500, label: 'xác nhận tin nhắn đã gửi' }
    );
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * Xuất đề thi đã lưu thành tệp thật (.docx/.pdf) và đính kèm gửi trực tiếp vào phòng chat Q-Group.
   */
  public static async executeSendQGroupExam(
    params: {
      targetId?: string;
      targetEmail?: string;
      targetName?: string;
      examId?: string;
      examTitle?: string;
      examSubject?: string;
      format?: string;
      questions?: any[];
      message?: string;
    },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Mở hội thoại Q-Group: ${params.targetName || params.targetEmail || params.targetId || 'mục tiêu'}`, status: 'running' },
      { id: '2', label: `Đóng gói tệp đề "${params.examTitle || 'Đề thi'}" và đính kèm vào khung chat`, status: 'pending' },
      { id: '3', label: 'Gửi tệp đề thi sang Q-Group', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      targetGroupId: params.targetId,
      targetPartnerEmail: params.targetEmail,
      targetGroupName: params.targetName,
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.ensureZoneOpen('qgroup.chat_header', makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const qs = Array.isArray(params.questions) ? params.questions : [];
    if (qs.length === 0) {
      steps[1].label = 'Bộ đề thi chưa có câu hỏi để tạo tệp đính kèm.';
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    const fmt = (params.format || 'docx').toLowerCase() === 'pdf' ? 'pdf' : 'docx';
    const examTitle = params.examTitle || params.examSubject || 'De_Thi_QuizGen_AI';
    try {
      const endpoint = fmt === 'pdf' ? `${API_BASE}/exams/export` : `${API_BASE}/ai/chat/export-docx`;
      const bodyPayload =
        fmt === 'pdf'
          ? {
              examTitle,
              title: examTitle,
              subjectName: params.examSubject || examTitle,
              subject: params.examSubject || examTitle,
              format: 'pdf',
              questions: qs,
              includeAnswerKey: true,
            }
          : { title: examTitle, questions: qs };
      const resp = await apiClient.fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyPayload),
      });
      if (!resp.ok) {
        throw new Error(`Không thể xuất tệp đề (${resp.status}).`);
      }
      const blob = await resp.blob();
      const safeNameBase =
        examTitle
          .normalize('NFD')
          .replace(/[\u0300-\u036f]/g, '')
          .replace(/[^a-zA-Z0-9_-]+/g, '_')
          .replace(/^_+|_+$/g, '')
          .slice(0, 60) || 'De_Thi_QuizGen_AI';
      const mimeType =
        fmt === 'pdf'
          ? 'application/pdf'
          : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
      const file = new File([blob], `${safeNameBase}.${fmt}`, { type: mimeType });

      const fileInput = document.querySelector<HTMLInputElement>('[data-testid="qgroup-composer-file-input"]');
      if (!fileInput || typeof DataTransfer === 'undefined') {
        throw new Error('Không tìm thấy ô đính kèm tệp trong khung chat Q-Group.');
      }
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      fileInput.dispatchEvent(new Event('change', { bubbles: true }));

      await QuantaNetworkMonitor.waitForCondition(
        () => document.querySelector<HTMLElement>('[data-testid^="qgroup-composer-remove-att-btn-"]'),
        { timeoutMs: 2500, label: 'xác nhận tệp đề đã đính kèm' }
      );
    } catch (err: any) {
      steps[1].label = err?.message || 'Lỗi tạo hoặc đính kèm tệp đề thi.';
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    if (params.message && params.message.trim()) {
      const typed = await QuantaTreeRunner.typeAddress('qgroup-composer-message-input', params.message.trim(), {
        ...makeOpts(1),
        mode: 'replace',
      });
      if (!typed.ok) {
        steps[1].label = typed.error || steps[1].label;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
    }

    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    await QuantaNetworkMonitor.waitForCondition(
      () => {
        const b = document.querySelector<HTMLElement>('[data-testid="qgroup-composer-send-btn"]');
        return b && QuantaDOMOperator.isVisible(b) && !QuantaDOMOperator.isElementDisabled(b) ? b : null;
      },
      { timeoutMs: 2000, label: 'nút Gửi tệp đề' }
    );

    const step3 = await QuantaTreeRunner.clickAddress('qgroup-composer-send-btn', makeOpts(2));
    if (!step3.ok) {
      steps[2].label = step3.error || steps[2].label;
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeSendFriendRequest(
    params: { targetEmail?: string; targetName?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const query = (params.targetEmail || params.targetName || '').trim();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở hộp thoại Thêm Đồng Nghiệp Mới', status: 'running' },
      { id: '2', label: `Tìm đồng nghiệp "${query}"`, status: 'pending' },
      { id: '3', label: 'Bấm gửi lời mời kết bạn', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.clickAddress('qgroup-add-friend-btn', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const s2 = await QuantaTreeRunner.typeAddress('qgroup-friend-search-input', query, {
      ...makeOpts(1),
      mode: 'replace',
    });
    if (!s2.ok) {
      steps[1].label = s2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    const normQuery = QuantaDOMOperator.normalizeStr(query);
    let friendStatusNote = '';
    const { element: actionBtn, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const direct = document.querySelector<HTMLElement>(
          '[data-testid="qgroup-friend-lookedup-add-btn"], [data-testid="qgroup-friend-lookedup-accept-btn"]'
        );
        if (direct && QuantaDOMOperator.isVisible(direct)) return direct;

        const colleagueBtns = Array.from(
          document.querySelectorAll<HTMLElement>(
            '[data-testid^="qgroup-friend-colleague-add-btn-"], [data-testid^="qgroup-friend-colleague-accept-btn-"]'
          )
        ).filter((b) => QuantaDOMOperator.isVisible(b));
        for (const btn of colleagueBtns) {
          const card = btn.closest<HTMLElement>('div.flex.items-center.justify-between, div.rounded-xl') || btn.parentElement;
          const cardText = card?.innerText || btn.getAttribute('data-testid') || '';
          if (!query || QuantaDOMOperator.normalizeStr(cardText).includes(normQuery) || QuantaDOMOperator.matchTokenSet(query, cardText).matched) {
            return btn;
          }
        }

        // Kiểm tra xem đồng nghiệp khớp đã là bạn bè hoặc đang chờ duyệt chưa
        const modal = document.querySelector<HTMLElement>('[data-testid="qgroup-add-friend-modal"], [role="dialog"]');
        if (modal) {
          const cards = Array.from(modal.querySelectorAll<HTMLElement>('div.rounded-xl, div.border'));
          for (const c of cards) {
            const ct = c.innerText || '';
            if (query && (QuantaDOMOperator.normalizeStr(ct).includes(normQuery) || QuantaDOMOperator.matchTokenSet(query, ct).matched)) {
              if (/đã là bạn bè|đang chờ duyệt/i.test(ct)) {
                friendStatusNote = ct.includes('Đã là bạn bè') ? 'Người dùng này đã là bạn bè của Thầy rồi.' : 'Đã có lời mời kết bạn đang chờ duyệt với người dùng này.';
              }
            }
          }
        }
        return null;
      },
      { timeoutMs: 4000, label: 'nút Kết bạn trong kết quả tìm kiếm', onStatus: makeOpts(2).onStatus }
    );
    if (!actionBtn) {
      steps[2].label = friendStatusNote || reason || 'Không tìm thấy nút Kết bạn cho tài khoản vừa nhập.';
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    const clickedAdd = await QuantaDOMOperator.click(actionBtn);
    if (!clickedAdd) {
      steps[2].label = 'Không bấm được nút Kết bạn.';
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeRespondFriendRequest(
    params: { decision?: 'accept' | 'reject' | 'decline'; requestId?: string; senderEmail?: string; senderName?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const decision = params.decision === 'reject' || params.decision === 'decline' ? 'reject' : 'accept';
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở danh sách Lời mời kết bạn & vào nhóm Q-Group', status: 'running' },
      { id: '2', label: decision === 'accept' ? 'Bấm Chấp nhận lời mời' : 'Bấm Từ chối lời mời', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.clickAddress('qgroup-filter-invitations-btn', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    const sTab = await QuantaTreeRunner.clickAddress('qgroup-invite-tab-received-btn', makeOpts(0));
    if (!sTab.ok) {
      steps[0].label = sTab.error || 'Không chuyển được sang tab Lời mời đã nhận.';
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const actionPrefix = decision === 'accept' ? 'qgroup-invite-accept-' : 'qgroup-invite-reject-';
    const q = (params.senderEmail || params.senderName || '').trim();
    const { element: targetBtn, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        if (params.requestId) {
          const exact = document.querySelector<HTMLElement>(
            `[data-testid="${actionPrefix}friend-btn-${params.requestId}"], [data-testid="${actionPrefix}group-btn-${params.requestId}"]`
          );
          if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
        }
        const candidates = Array.from(
          document.querySelectorAll<HTMLElement>(`[data-testid^="${actionPrefix}"]`)
        ).filter((b) => QuantaDOMOperator.isVisible(b));
        if (q) {
          for (const btn of candidates) {
            const cardTxt = (
              btn.closest<HTMLElement>('div.rounded-xl, div.border')?.innerText ||
              btn.closest<HTMLElement>('div')?.parentElement?.innerText ||
              ''
            ).trim();
            if (QuantaDOMOperator.normalizeStr(cardTxt).includes(QuantaDOMOperator.normalizeStr(q)) || QuantaDOMOperator.matchTokenSet(q, cardTxt).matched) {
              return btn;
            }
          }
          return null;
        }
        return params.requestId ? null : (candidates[0] || null);
      },
      { timeoutMs: 4500, label: 'lời mời kết bạn chờ xử lý', onStatus: makeOpts(1).onStatus }
    );
    if (!targetBtn) {
      steps[1].label = reason || `Không tìm thấy lời mời đang chờ nào khớp "${q || params.requestId || 'yêu cầu'}".`;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    await QuantaDOMOperator.click(targetBtn);
    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeCreateQGroup(
    params: { groupName: string; department?: string; description?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở hộp thoại Tạo kênh Q-Group mới', status: 'running' },
      { id: '2', label: `Điền tên nhóm "${params.groupName}"`, status: 'pending' },
      { id: '3', label: 'Bấm Tạo kênh xác nhận', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.clickAddress('qgroup-create-group-btn', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    await QuantaTreeRunner.clickAddress('qgroup-create-tab-create-btn', makeOpts(0));
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const s2 = await QuantaTreeRunner.typeAddress('qgroup-create-name-input', params.groupName, makeOpts(1));
    if (!s2.ok) {
      steps[1].label = s2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    if (params.department) {
      await QuantaTreeRunner.typeAddress('qgroup-create-dept-input', params.department, makeOpts(1));
    }
    if (params.description) {
      await QuantaTreeRunner.typeAddress('qgroup-create-desc-input', params.description, makeOpts(1));
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    const s3 = await QuantaTreeRunner.clickAddress('qgroup-create-submit-btn', makeOpts(2));
    if (!s3.ok) {
      steps[2].label = s3.error || steps[2].label;
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeTextbookAction(
    mode: 'preview' | 'delete',
    params: { documentId?: string; documentName?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở Kho Giáo trình (Bước 1)', status: 'running' },
      { id: '2', label: mode === 'delete' ? 'Tìm giáo trình & bấm Xóa' : 'Tìm giáo trình & mở Xem chi tiết', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.ensureZoneOpen('textbook.my_tab', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const findRowButton = (
      prefixes: string[],
      rowSelector: string,
      timeoutMs: number
    ) =>
      QuantaNetworkMonitor.waitForCondition(
        () => {
          if (params.documentId) {
            for (const pfx of prefixes) {
              const exact = document.querySelector<HTMLElement>(`[data-testid="${pfx}${params.documentId}"]`);
              if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
            }
          }
          const rows = Array.from(document.querySelectorAll<HTMLElement>(rowSelector)).filter((r) =>
            QuantaDOMOperator.isVisible(r)
          );
          for (const row of rows) {
            const id = row.getAttribute('data-doc-id');
            if (!id) continue;
            if (!params.documentName || QuantaDOMOperator.matchTokenSet(params.documentName, row.innerText || '').matched) {
              for (const pfx of prefixes) {
                const btn = row.querySelector<HTMLElement>(`[data-testid="${pfx}${id}"]`);
                if (btn && QuantaDOMOperator.isVisible(btn)) return btn;
              }
            }
          }
          return null;
        },
        { timeoutMs, label: params.documentName || 'giáo trình mục tiêu', onStatus: makeOpts(1).onStatus }
      );

    // 1. Kiểm tra tab "Giáo Trình Của Tôi" trước
    const myPrefix =
      mode === 'delete'
        ? ['textbook-my-delete-btn-']
        : ['textbook-my-view-original-btn-', 'textbook-my-inspect-btn-'];
    const alreadyVisibleById = params.documentId
      ? document.querySelector<HTMLElement>(`[data-doc-id="${params.documentId}"]`)
      : null;
    if (params.documentName && !(alreadyVisibleById && QuantaDOMOperator.isVisible(alreadyVisibleById))) {
      const cleanName = params.documentName.replace(/\.(pdf|docx?|txt|pptx?)\b/gi, '').trim() || params.documentName;
      await QuantaTreeRunner.typeAddress('textbook-my-search-input', cleanName, makeOpts(1));
    }
    let { element: rowBtn, reason } = await findRowButton(myPrefix, 'tr[data-doc-id]', mode === 'preview' ? 1600 : 4000);

    // 2. Nếu không có trong Giáo Trình Của Tôi & là chế độ xem trước -> tự chuyển sang tab "Thư Viện Giáo Trình"
    if (!rowBtn && mode === 'preview') {
      const libOpen = await QuantaTreeRunner.ensureZoneOpen('textbook.library_tab', makeOpts(1));
      if (libOpen.ok) {
        const libVisibleById = params.documentId
          ? document.querySelector<HTMLElement>(`[data-doc-id="${params.documentId}"]`)
          : null;
        if (params.documentName && !(libVisibleById && QuantaDOMOperator.isVisible(libVisibleById))) {
          const cleanName = params.documentName.replace(/\.(pdf|docx?|txt|pptx?)\b/gi, '').trim() || params.documentName;
          await QuantaTreeRunner.typeAddress('textbook-library-search-input', cleanName, makeOpts(1));
        }
        const libSearch = await findRowButton(
          ['textbook-library-view-original-btn-', 'textbook-library-inspect-btn-'],
          '[data-doc-id]',
          4000
        );
        rowBtn = libSearch.element;
        reason = libSearch.reason;
      }
    }
    if (!rowBtn) {
      steps[1].label = reason || 'Không tìm thấy giáo trình phù hợp trong danh sách.';
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    await QuantaDOMOperator.click(rowBtn);
    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeQuestionBankAction(
    params: { bankAction?: string; examId?: string; examTitle?: string; format?: string; keyword?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const act = (params.bankAction || 'view').toLowerCase();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở Bước 4: Đóng gói & Ngân hàng Đề', status: 'running' },
      { id: '2', label: `Thực hiện thao tác "${act}" trên Ngân hàng Đề`, status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.ensureZoneOpen('qbank.main', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const waitEnabledClick = async (elementId: string, labelWait: string): Promise<{ ok: boolean; error?: string }> => {
      const { element: readyBtn } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          const sel = QuantaTreeRunner.getElementDef(elementId)?.selector;
          if (!sel) return null;
          const b = document.querySelector<HTMLElement>(sel);
          return b && QuantaDOMOperator.isVisible(b) && !QuantaDOMOperator.isElementDisabled(b) ? b : null;
        },
        { timeoutMs: 8000, label: labelWait, onStatus: makeOpts(1).onStatus }
      );
      if (!readyBtn) {
        return { ok: false, error: `Nút ${labelWait} hiện đang bận hoặc bị khóa (chưa có câu hỏi trong đề).` };
      }
      return await QuantaTreeRunner.clickAddress(elementId, makeOpts(1));
    };

    if (act === 'export') {
      const fmt = (params.format || 'docx').toLowerCase();
      if (fmt === 'bundle' || fmt === 'zip') {
        const expDocx = await waitEnabledClick('qbank-header-export-docx-btn', 'Xuất Word trong gói');
        if (!expDocx.ok) {
          steps[1].label = expDocx.error || steps[1].label;
          steps[1].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        const expPdf = await waitEnabledClick('qbank-header-export-pdf-btn', 'Xuất PDF trong gói');
        if (!expPdf.ok) {
          steps[1].label = expPdf.error || steps[1].label;
          steps[1].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        await waitEnabledClick('qbank-header-download-key-btn', 'Tải Bảng đáp án');
        steps[1].label = 'Đã xuất gói đề thi Word + PDF + Đáp án thành công';
        steps[1].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
      if (fmt === 'answer_key') {
        const resKey = await waitEnabledClick('qbank-header-download-key-btn', 'Tải Bảng đáp án');
        steps[1].status = resKey.ok ? 'done' : 'failed';
        if (!resKey.ok) steps[1].label = resKey.error || steps[1].label;
        onUpdate?.([...steps]);
        return resKey.ok;
      }
      const exportId =
        fmt === 'pdf'
          ? 'qbank-header-export-pdf-btn'
          : fmt === 'qti'
          ? 'qbank-header-export-qti-btn'
          : 'qbank-header-export-docx-btn';
      const s2 = await waitEnabledClick(exportId, `Xuất ${fmt.toUpperCase()}`);
      if (!s2.ok) {
        steps[1].label = s2.error || steps[1].label;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      if (fmt === 'qti') {
        await new Promise((r) => setTimeout(r, 350));
        const maintClose = document.querySelector<HTMLElement>('[data-testid="maintenance-qti-close-btn"]');
        if (maintClose && QuantaDOMOperator.isVisible(maintClose)) {
          await QuantaDOMOperator.click(maintClose, { highlightFirst: false });
          steps[1].label = 'Tính năng xuất gói QTI 2.1 đang tạm bảo trì trên hệ thống.';
          steps[1].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
      }
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      return true;
    }

    if (act === 'filter') {
      const tabRes = await QuantaTreeRunner.clickAddress('qbank-header-tab-question_list-btn', makeOpts(1));
      if (!tabRes.ok) {
        steps[1].label = tabRes.error || steps[1].label;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      if (params.keyword) {
        const typeRes = await QuantaTreeRunner.typeAddress('qbank-list-search-input', params.keyword, {
          ...makeOpts(1),
          mode: 'replace',
        });
        if (!typeRes.ok) {
          steps[1].label = typeRes.error || steps[1].label;
          steps[1].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
      }
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      return true;
    }

    if (act === 'reshuffle') {
      const s2 = await QuantaTreeRunner.clickAddress('qbank-header-reshuffle-btn', makeOpts(1));
      steps[1].status = s2.ok ? 'done' : 'failed';
      if (!s2.ok) steps[1].label = s2.error || steps[1].label;
      onUpdate?.([...steps]);
      return s2.ok;
    }

    // view / delete / load saved exam
    const openModal = await QuantaTreeRunner.clickAddress('qbank-header-saved-exams-btn', makeOpts(1));
    if (!openModal.ok) {
      steps[1].label = openModal.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    if (act === 'delete' || params.examId || params.examTitle) {
      const btnPrefix = act === 'delete' ? 'qbank-saved-delete-' : 'qbank-saved-load-';
      const { element: targetBtn, reason } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          if (params.examId) {
            const exact = document.querySelector<HTMLElement>(`[data-testid="${btnPrefix}${params.examId}-btn"]`);
            if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
          }
          const cards = Array.from(document.querySelectorAll<HTMLElement>('[data-testid="qbank-saved-exams-modal"] [data-exam-id]'));
          for (const card of cards) {
            const eid = card.getAttribute('data-exam-id');
            if (!eid) continue;
            if (!params.examTitle || QuantaDOMOperator.matchTokenSet(params.examTitle, card.innerText || '').matched) {
              const b = card.querySelector<HTMLElement>(`[data-testid="${btnPrefix}${eid}-btn"]`);
              if (b && QuantaDOMOperator.isVisible(b)) return b;
            }
          }
          return null;
        },
        { timeoutMs: 4000, label: params.examTitle || params.examId || 'đề thi đã lưu', onStatus: makeOpts(1).onStatus }
      );
      if (!targetBtn) {
        steps[1].label = reason || `Không tìm thấy đề thi "${params.examTitle || params.examId || ''}" trong kho đề đã lưu.`;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      await QuantaDOMOperator.click(targetBtn);
    }

    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeReviewAction(
    params: { reviewAction?: string; questionId?: string; questionIndex?: number; note?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const act = (params.reviewAction || 'approve_all').toLowerCase();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở Không gian Đối soát & Duyệt đề (Bước 3)', status: 'running' },
      { id: '2', label: `Thực hiện thao tác duyệt đề (${act})`, status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const s1 = await QuantaTreeRunner.ensureZoneOpen('review.main', makeOpts(0));
    if (!s1.ok) {
      steps[0].label = s1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    if (act === 'select_question' || params.questionId || (typeof params.questionIndex === 'number' && params.questionIndex > 0)) {
      let targetQCard: HTMLElement | null = null;
      if (params.questionId) {
        targetQCard = document.querySelector<HTMLElement>(`[data-question-id="${params.questionId}"]`);
      }
      if (!targetQCard && typeof params.questionIndex === 'number' && params.questionIndex > 0) {
        const cards = Array.from(document.querySelectorAll<HTMLElement>('[data-question-id]')).filter((el) =>
          QuantaDOMOperator.isVisible(el)
        );
        targetQCard = cards[params.questionIndex - 1] || null;
      }
      if (targetQCard && QuantaDOMOperator.isVisible(targetQCard)) {
        await QuantaDOMOperator.click(targetQCard, { label: 'Chọn câu hỏi mục tiêu' });
        await new Promise((r) => setTimeout(r, 150));
      } else if (act === 'select_question') {
        steps[1].label = `Không tìm thấy câu hỏi "${params.questionId || `#${params.questionIndex || '?'}`}" trên màn Duyệt.`;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      if (act === 'select_question') {
        steps[1].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
    }

    if (act === 'approve_all') {
      const batchBtn = document.querySelector<HTMLElement>('[data-testid="review-batch-approve-btn"]');
      if (!batchBtn || !QuantaDOMOperator.isVisible(batchBtn)) {
        const proceedBtn = document.querySelector<HTMLElement>('[data-testid="review-proceed-export-btn"]');
        if (proceedBtn && QuantaDOMOperator.isVisible(proceedBtn)) {
          steps[1].label = 'Toàn bộ câu hỏi đã ở trạng thái đã duyệt sẵn sàng sang Bước 4';
          steps[1].status = 'done';
          onUpdate?.([...steps]);
          return true;
        }
      }
    }

    const idMap: Record<string, string> = {
      approve_all: 'review-batch-approve-btn',
      proceed_to_bank: 'review-proceed-export-btn',
      approve: 'review-decision-approve-btn',
      reject: 'review-decision-reject-btn',
    };
    const btnId = idMap[act] || 'review-batch-approve-btn';
    const s2 = await QuantaTreeRunner.clickAddress(btnId, makeOpts(1));
    if (!s2.ok) {
      steps[1].label = s2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    if (act === 'proceed_to_bank') {
      const { element: bankMounted } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          const el = document.querySelector<HTMLElement>('[data-testid="qbank-studio-header"], [data-testid="qbank-header-export-docx-btn"]');
          return el && QuantaDOMOperator.isVisible(el) ? el : null;
        },
        { timeoutMs: 4000, label: 'chuyển sang Bước 4 Ngân hàng Đề', onStatus: makeOpts(1).onStatus }
      );
      if (!bankMounted) {
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'bank' } });
        await QuantaNetworkMonitor.waitForCondition(
          () => {
            const el = document.querySelector<HTMLElement>('[data-testid="qbank-studio-header"], [data-testid="qbank-header-export-docx-btn"]');
            return el && QuantaDOMOperator.isVisible(el) ? el : null;
          },
          { timeoutMs: 3000, label: 'chờ Bước 4 Ngân hàng Đề' }
        );
      }
    }

    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }
}
