/**
 * Quanta Workflow Registry - Hệ thống Kịch bản Macro Đa Bước Tự động hóa
 * 
 * Mỗi kịch bản là một chuỗi hành động DOM thật kết hợp phát tín hiệu tiến trình
 * thời gian thực cho Thẻ Song Hành trong khung chat (Dual-Sync).
 */
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';

export type StepStatus = 'pending' | 'running' | 'done' | 'failed';

export interface WorkflowLiveStep {
  id: string;
  label: string;
  status: StepStatus;
}

export type WorkflowStepCallback = (steps: WorkflowLiveStep[]) => void;

export class QuantaWorkflowRegistry {
  private static getStepDelay(normalDelayMs = 350): number {
    return QuantaDOMOperator.isTurboMode() ? 40 : normalDelayMs;
  }

  /**
   * KỊCH BẢN 1: HỦY KẾT BẠN (Unfriend Macro)
   * Click người bạn -> Click menu 3 chấm -> Click "Hủy kết bạn" -> Click nút đỏ xác nhận trên Modal
   */
  public static async executeUnfriend(
    targetName: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Tìm và mở hội thoại với "${targetName}"`, status: 'running' },
      { id: '2', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'pending' },
      { id: '3', label: 'Chọn lệnh "Hủy kết bạn" trong menu', status: 'pending' },
      { id: '4', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      // 1. Tìm và click người bạn trong danh sách
      const friendEl = await QuantaDOMOperator.waitForElement(targetName, { timeoutMs: 3000 });
      if (!friendEl) {
        steps[0].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      await QuantaDOMOperator.click(friendEl);
      steps[0].status = 'done';
      steps[1].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // 2. Click menu 3 chấm ở thanh header
      const menuBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="chat-header-menu"], button[title="Tùy chọn"], button[title*="menu"]',
        { timeoutMs: 2500 }
      );
      if (!menuBtn) {
        // Fallback: tìm icon MoreVertical
        const anyMenu = document.querySelector<HTMLElement>('header button:has(svg), .chat-header button:has(svg)');
        if (anyMenu) await QuantaDOMOperator.click(anyMenu);
      } else {
        await QuantaDOMOperator.click(menuBtn);
      }
      steps[1].status = 'done';
      steps[2].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(250)));

      // 3. Click "Hủy kết bạn" trong menu thả xuống
      const unfriendMenuItem = await QuantaDOMOperator.waitForElement('Hủy kết bạn', { timeoutMs: 2000 });
      if (!unfriendMenuItem) {
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      await QuantaDOMOperator.click(unfriendMenuItem);
      steps[2].status = 'done';
      steps[3].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      // 4. Bấm nút đỏ "Hủy kết bạn" trên Modal nổi (preferModal: true)
      const modalConfirmBtn = await QuantaDOMOperator.waitForElement('Hủy kết bạn', {
        timeoutMs: 3000,
        preferModal: true,
      });
      if (modalConfirmBtn) {
        await QuantaDOMOperator.click(modalConfirmBtn);
        steps[3].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }

      steps[3].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Unfriend:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 2: GỌI ĐIỆN / HUDDLE Q-GROUP (Huddle Call Macro)
   * Click người bạn -> Click nút Huddle
   */
  public static async executeHuddleCall(
    targetName: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Mở cuộc trò chuyện với "${targetName}"`, status: 'running' },
      { id: '2', label: 'Bấm nút Bắt đầu Huddle / Cuộc gọi', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      const friendEl = await QuantaDOMOperator.waitForElement(targetName, { timeoutMs: 3000 });
      if (friendEl) {
        await QuantaDOMOperator.click(friendEl);
        steps[0].status = 'done';
        steps[1].status = 'running';
        onUpdate?.([...steps]);
      }

      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      const huddleBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="huddle-btn"], button[title*="Huddle"], button[title*="thảo luận"]',
        { timeoutMs: 3000 }
      );
      if (huddleBtn) {
        await QuantaDOMOperator.click(huddleBtn);
        steps[1].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }

      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Huddle:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 3: ĐĂNG BÀI VIẾT DIỄN ĐÀN (Forum Post Macro)
   * Chuyển Diễn đàn -> Bấm Tạo bài -> Gõ từng chữ Tiêu đề & Nội dung -> Bấm Đăng
   */
  public static async executeForumPost(
    postData: { title: string; content: string; category?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở giao diện Diễn đàn học thuật', status: 'running' },
      { id: '2', label: 'Bấm nút "Tạo bài viết mới"', status: 'pending' },
      { id: '3', label: `Gõ tiêu đề: "${postData.title.slice(0, 30)}..."`, status: 'pending' },
      { id: '4', label: 'Soạn thảo nội dung học thuật chi tiết', status: 'pending' },
      { id: '5', label: 'Bấm nút "Đăng bài"', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      // 1. Chuyển sang màn hình forum
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      steps[0].status = 'done'; steps[1].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(400)));

      // 2. Bấm nút Tạo bài viết mới
      const createBtn = await QuantaDOMOperator.waitForElement('Tạo bài viết, Tạo thảo luận, Viết bài, + Bài viết mới', { timeoutMs: 3000 });
      if (createBtn) await QuantaDOMOperator.click(createBtn);
      steps[1].status = 'done'; steps[2].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      // 3. Gõ tiêu đề (Typewriter)
      const titleInput = QuantaDOMOperator.findInputElement('Tiêu đề, Tiêu đề bài viết, title');
      if (titleInput) {
        await QuantaDOMOperator.humanType(titleInput, postData.title, { delayPerCharMs: 20 });
      }
      steps[2].status = 'done'; steps[3].status = 'running'; onUpdate?.([...steps]);

      // 4. Gõ nội dung (Typewriter)
      const contentInput = QuantaDOMOperator.findInputElement('Nội dung, Nội dung thảo luận, content');
      if (contentInput) {
        await QuantaDOMOperator.humanType(contentInput, postData.content, { delayPerCharMs: 15 });
      }
      steps[3].status = 'done'; steps[4].status = 'running'; onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // 5. Bấm nút Đăng bài
      const submitBtn = await QuantaDOMOperator.waitForElement('Đăng bài, Đăng thảo luận, Xuất bản', { preferModal: true, timeoutMs: 3000 });
      if (submitBtn) {
        await QuantaDOMOperator.click(submitBtn);
        steps[4].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Forum Post:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 4: SOẠN & GỬI TICKET HỖ TRỢ (Support Ticket Macro)
   */
  public static async executeSupportTicket(
    ticket: { subject: string; message: string; category?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở Trung tâm Hỗ trợ kỹ thuật', status: 'running' },
      { id: '2', label: 'Bấm nút "Tạo phiếu hỗ trợ"', status: 'pending' },
      { id: '3', label: `Gõ chủ đề: "${ticket.subject.slice(0, 30)}..."`, status: 'pending' },
      { id: '4', label: 'Gõ mô tả sự cố kỹ thuật', status: 'pending' },
      { id: '5', label: 'Bấm nút "Gửi phiếu hỗ trợ"', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'support' } });
      steps[0].status = 'done'; steps[1].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(400)));

      const createTicketBtn = await QuantaDOMOperator.waitForElement('Tạo phiếu, Tạo ticket, Gửi yêu cầu', { timeoutMs: 3000 });
      if (createTicketBtn) await QuantaDOMOperator.click(createTicketBtn);
      steps[1].status = 'done'; steps[2].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      const subjInput = QuantaDOMOperator.findInputElement('Chủ đề, Tiêu đề, subject');
      if (subjInput) await QuantaDOMOperator.humanType(subjInput, ticket.subject, { delayPerCharMs: 20 });
      steps[2].status = 'done'; steps[3].status = 'running'; onUpdate?.([...steps]);

      const descInput = QuantaDOMOperator.findInputElement('Mô tả, Chi tiết sự cố, message, description');
      if (descInput) await QuantaDOMOperator.humanType(descInput, ticket.message, { delayPerCharMs: 15 });
      steps[3].status = 'done'; steps[4].status = 'running'; onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      const sendBtn = await QuantaDOMOperator.waitForElement('Gửi yêu cầu, Gửi phiếu, Xác nhận', { preferModal: true, timeoutMs: 3000 });
      if (sendBtn) {
        await QuantaDOMOperator.click(sendBtn);
        steps[4].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Support Ticket:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 5: SINH ĐỀ KHẢO THÍ BƯỚC 2 (Exam Generation Macro)
   */
  public static async executeExamGeneration(
    params: { bookName?: string; chapterTitle?: string; count?: number },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Chuyển sang Bước 2 (Cấu hình đề)', status: 'running' },
      { id: '2', label: params.bookName ? `Chọn giáo trình "${params.bookName}"` : 'Chọn giáo trình phù hợp', status: 'pending' },
      { id: '3', label: params.chapterTitle ? `Chọn phạm vi: "${params.chapterTitle}"` : 'Cấu hình ma trận Bloom', status: 'pending' },
      { id: '4', label: 'Bấm nút [⚡ Bắt đầu sinh đề AI]', status: 'pending' },
      { id: '5', label: 'Chờ hoàn tất và chuyển sang Bước 3 Duyệt đề', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_STEP', payload: { step: 2 } });
      steps[0].status = 'done'; steps[1].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(450)));

      if (params.bookName) {
        const bookEl = await QuantaDOMOperator.waitForElement(params.bookName, { timeoutMs: 2500 });
        if (bookEl) await QuantaDOMOperator.click(bookEl);
      }
      steps[1].status = 'done'; steps[2].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      if (params.chapterTitle) {
        const chapEl = await QuantaDOMOperator.waitForElement(params.chapterTitle, { timeoutMs: 2500 });
        if (chapEl) await QuantaDOMOperator.click(chapEl);
      }
      steps[2].status = 'done'; steps[3].status = 'running'; onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      const generateBtn = await QuantaDOMOperator.waitForElement(
        'Bắt đầu sinh đề, Sinh đề AI, ⚡ Bắt đầu sinh đề AI',
        { timeoutMs: 3000 }
      );
      if (generateBtn) {
        await QuantaDOMOperator.click(generateBtn);
        steps[3].status = 'done'; steps[4].status = 'running'; onUpdate?.([...steps]);
        return true;
      }
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Sinh đề:', err);
      return false;
    }
  }
}
