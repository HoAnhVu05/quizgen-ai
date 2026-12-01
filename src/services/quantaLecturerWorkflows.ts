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
import { WorkflowLiveStep, WorkflowStepCallback } from './quantaWorkflowRegistry';

export class QuantaLecturerWorkflows {
  public static async executeSendQGroupMessage(
    params: { targetId?: string; targetName?: string; message: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Mở hội thoại Q-Group: ${params.targetName || params.targetId || 'mục tiêu'}`, status: 'running' },
      { id: '2', label: 'Soạn nội dung tin nhắn vào khung chat', status: 'pending' },
      { id: '3', label: 'Bấm gửi tin nhắn', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      targetGroupId: params.targetId,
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

    const { element: actionBtn, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el = document.querySelector<HTMLElement>(
          '[data-testid="qgroup-friend-lookedup-add-btn"], [data-testid="qgroup-friend-lookedup-accept-btn"]'
        );
        return el && QuantaDOMOperator.isVisible(el) ? el : null;
      },
      { timeoutMs: 4000, label: 'nút Kết bạn trong kết quả tìm kiếm', onStatus: makeOpts(2).onStatus }
    );
    if (!actionBtn) {
      steps[2].label = reason || 'Không tìm thấy nút Kết bạn cho tài khoản vừa nhập.';
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    await QuantaDOMOperator.click(actionBtn);
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeRespondFriendRequest(
    params: { decision?: 'accept' | 'reject'; requestId?: string; senderEmail?: string; senderName?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const decision = params.decision === 'reject' ? 'reject' : 'accept';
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
    await QuantaTreeRunner.clickAddress('qgroup-invite-tab-received-btn', makeOpts(0));
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const actionPrefix = decision === 'accept' ? 'qgroup-invite-accept-' : 'qgroup-invite-reject-';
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
        const q = (params.senderEmail || params.senderName || '').trim();
        if (q) {
          for (const btn of candidates) {
            const cardTxt = (btn.closest('div')?.parentElement?.innerText || '').trim();
            if (QuantaDOMOperator.matchTokenSet(q, cardTxt).matched) return btn;
          }
        }
        return candidates[0] || null;
      },
      { timeoutMs: 4500, label: 'lời mời kết bạn chờ xử lý', onStatus: makeOpts(1).onStatus }
    );
    if (!targetBtn) {
      steps[1].label = reason || 'Không tìm thấy lời mời đang chờ nào khớp yêu cầu.';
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
    const myPrefix = mode === 'delete' ? ['textbook-my-delete-btn-'] : ['textbook-my-inspect-btn-'];
    if (params.documentName) {
      await QuantaTreeRunner.typeAddress('textbook-my-search-input', params.documentName, makeOpts(1));
    }
    let { element: rowBtn, reason } = await findRowButton(myPrefix, 'tr[data-doc-id]', mode === 'preview' ? 1600 : 4000);

    // 2. Nếu không có trong Giáo Trình Của Tôi & là chế độ xem trước -> tự chuyển sang tab "Thư Viện Giáo Trình"
    if (!rowBtn && mode === 'preview') {
      const libOpen = await QuantaTreeRunner.ensureZoneOpen('textbook.library_tab', makeOpts(1));
      if (libOpen.ok) {
        if (params.documentName) {
          await QuantaTreeRunner.typeAddress('textbook-library-search-input', params.documentName, makeOpts(1));
        }
        const libSearch = await findRowButton(['textbook-library-inspect-btn-'], '[data-doc-id]', 4000);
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
    params: { bankAction?: string; examId?: string; examTitle?: string; format?: string },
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

    if (act === 'export') {
      const fmt = (params.format || 'docx').toLowerCase();
      const exportId =
        fmt === 'pdf'
          ? 'qbank-header-export-pdf-btn'
          : fmt === 'qti' || fmt === 'zip'
          ? 'qbank-header-export-qti-btn'
          : 'qbank-header-export-docx-btn';
      const s2 = await QuantaTreeRunner.clickAddress(exportId, makeOpts(1));
      steps[1].status = s2.ok ? 'done' : 'failed';
      if (!s2.ok) steps[1].label = s2.error || steps[1].label;
      onUpdate?.([...steps]);
      return s2.ok;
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
      const { element: targetBtn } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          if (params.examId) {
            const exact = document.querySelector<HTMLElement>(`[data-testid="${btnPrefix}${params.examId}"]`);
            if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
          }
          const cards = Array.from(document.querySelectorAll<HTMLElement>('[data-testid="qbank-saved-exams-modal"] [data-exam-id]'));
          for (const card of cards) {
            const eid = card.getAttribute('data-exam-id');
            if (!eid) continue;
            if (!params.examTitle || QuantaDOMOperator.matchTokenSet(params.examTitle, card.innerText || '').matched) {
              const b = card.querySelector<HTMLElement>(`[data-testid="${btnPrefix}${eid}"]`);
              if (b && QuantaDOMOperator.isVisible(b)) return b;
            }
          }
          return null;
        },
        { timeoutMs: 4000, label: params.examTitle || 'đề thi đã lưu', onStatus: makeOpts(1).onStatus }
      );
      if (targetBtn) {
        await QuantaDOMOperator.click(targetBtn);
      }
    }

    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  public static async executeReviewAction(
    params: { reviewAction?: string; questionId?: string },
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
    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }
}
