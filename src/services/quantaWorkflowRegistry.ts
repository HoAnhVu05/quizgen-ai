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
    return QuantaDOMOperator.isVisualMode() ? normalDelayMs : 40;
  }

  /**
   * KỊCH BẢN 1: HỦY KẾT BẠN (Unfriend Macro)
   * Context-Aware: Nếu đang trong phòng chat với targetName thì bỏ qua bước tìm hội thoại
   */
  public static async executeUnfriend(
    targetName: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const cleanTarget = (targetName || '').trim();
    // Kiểm tra xem người dùng có ĐANG ở ngay trong cuộc trò chuyện với targetName hay không
    let isAlreadyInChat = false;
    const headerTitleEl = document.querySelector<HTMLElement>('h3.text-sm, [data-testid="chat-header-title"], .chat-header h3');
    if (headerTitleEl) {
      const headerText = (headerTitleEl.innerText || '').trim();
      if (
        headerText.toLowerCase().includes(cleanTarget.toLowerCase()) ||
        QuantaDOMOperator.matchTokenSet(cleanTarget, headerText).matched
      ) {
        isAlreadyInChat = true;
      }
    }

    const steps: WorkflowLiveStep[] = isAlreadyInChat
      ? [
          { id: '1', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'running' },
          { id: '2', label: 'Chọn lệnh "Hủy kết bạn" trong menu', status: 'pending' },
          { id: '3', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
        ]
      : [
          { id: '1', label: `Tìm và mở hội thoại với "${cleanTarget}"`, status: 'running' },
          { id: '2', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'pending' },
          { id: '3', label: 'Chọn lệnh "Hủy kết bạn" trong menu', status: 'pending' },
          { id: '4', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
        ];
    onUpdate?.([...steps]);

    try {
      if (!isAlreadyInChat) {
        // 1. Tìm và click người bạn trong danh sách (chờ đến 6s để dữ liệu sidebar tải xong)
        const friendEl = await QuantaDOMOperator.waitForElement(cleanTarget, { timeoutMs: 6000 });
        if (!friendEl) {
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        await QuantaDOMOperator.click(friendEl);
        steps[0].status = 'done';
        steps[1].status = 'running';
        onUpdate?.([...steps]);

        // Đảm bảo Header chat của người bạn đó đã mount thành công 100% vào DOM trước khi sang Bước 2
        await QuantaDOMOperator.waitForElement(
          'header [data-testid="chat-header-menu"], [data-testid="chat-header-menu"]',
          { timeoutMs: 3000 }
        );
        await new Promise((r) => setTimeout(r, Math.max(300, this.getStepDelay(350))));
      }

      const menuStepIdx = isAlreadyInChat ? 0 : 1;
      const unfriendItemStepIdx = isAlreadyInChat ? 1 : 2;
      const confirmStepIdx = isAlreadyInChat ? 2 : 3;

      // Click menu 3 chấm ở thanh header (chỉ dùng selector tường minh của Header, triệt tiêu Selector Hijack)
      const menuBtn = await QuantaDOMOperator.waitForElement(
        'header [data-testid="chat-header-menu"], [data-testid="chat-header-menu"], div.border-b [data-testid="chat-header-menu"]',
        { timeoutMs: 3500 }
      );
      if (menuBtn) {
        await QuantaDOMOperator.click(menuBtn);
      } else {
        // Fallback: tìm icon MoreVertical trong Header
        const anyMenu = document.querySelector<HTMLElement>('header button:has(svg), .chat-header button:has(svg), div.border-b button:has(svg)');
        if (anyMenu) await QuantaDOMOperator.click(anyMenu);
      }

      await new Promise((r) => setTimeout(r, Math.max(250, this.getStepDelay(300))));

      // Kiểm tra an toàn: nếu menu chưa mở (dropdown chưa xuất hiện) thì retry toggle lại 1 lần
      const menuWrapper = menuBtn?.closest('.relative') || menuBtn?.parentElement;
      const isDropdownOpen = !!(
        menuWrapper?.querySelector('div[class*="shadow"]') ||
        document.querySelector('[data-action="unfriend"]') ||
        document.querySelector('div.animate-fadeIn')
      );
      if (!isDropdownOpen) {
        const retryBtn = document.querySelector<HTMLElement>(
          'header [data-testid="chat-header-menu"], [data-testid="chat-header-menu"], div.border-b [data-testid="chat-header-menu"]'
        );
        if (retryBtn) {
          await QuantaDOMOperator.click(retryBtn);
          await new Promise((r) => setTimeout(r, Math.max(250, this.getStepDelay(300))));
        }
      }

      steps[menuStepIdx].status = 'done';
      steps[unfriendItemStepIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // Click "Hủy kết bạn" trong menu thả xuống
      const unfriendMenuItem = await QuantaDOMOperator.waitForElement(
        '[data-action="unfriend"], [data-testid="chat-header-unfriend-btn"], Hủy kết bạn',
        { timeoutMs: 3000 }
      );
      if (!unfriendMenuItem) {
        steps[unfriendItemStepIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      await QuantaDOMOperator.click(unfriendMenuItem);
      steps[unfriendItemStepIdx].status = 'done';
      steps[confirmStepIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(400)));

      // Bấm nút đỏ "Hủy kết bạn" trên Modal nổi (preferModal: true)
      const modalConfirmBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="confirm-modal-btn"], Hủy kết bạn, Xác nhận',
        { timeoutMs: 4000, preferModal: true }
      );
      if (modalConfirmBtn) {
        await QuantaDOMOperator.click(modalConfirmBtn);
        steps[confirmStepIdx].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }

      steps[confirmStepIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Unfriend:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN: RỜI KHỎI NHÓM Q-GROUP (Leave Group Macro)
   * Context-Aware: Nếu đang ở ngay trong nhóm cần rời thì bỏ qua bước chuyển màn hình và tìm nhóm!
   */
  public static async executeLeaveGroup(
    groupName?: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const cleanGroupName = (groupName || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('h3.text-sm, [data-testid="chat-header-title"], .chat-header h3');
    const currentChatText = headerTitleEl ? (headerTitleEl.innerText || '').toLowerCase() : '';

    const isAlreadyInTargetGroup = !!(
      headerTitleEl &&
      (!cleanGroupName || currentChatText.includes(cleanGroupName.toLowerCase()))
    );

    let steps: WorkflowLiveStep[];
    let currentIdx = 0;

    if (isAlreadyInTargetGroup) {
      steps = [
        { id: '1', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'running' },
        { id: '2', label: 'Chọn lệnh "Rời khỏi kênh/nhóm" trong menu', status: 'pending' },
        { id: '3', label: 'Bấm nút xác nhận Rời nhóm trên Modal', status: 'pending' },
      ];
    } else {
      steps = [
        { id: '1', label: 'Mở không gian học thuật Q-Group', status: 'running' },
        { id: '2', label: cleanGroupName ? `Tìm và mở nhóm "${cleanGroupName}"` : 'Chọn nhóm cần rời', status: 'pending' },
        { id: '3', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'pending' },
        { id: '4', label: 'Chọn lệnh "Rời khỏi kênh/nhóm" trong menu', status: 'pending' },
        { id: '5', label: 'Bấm nút xác nhận Rời nhóm trên Modal', status: 'pending' },
      ];
    }
    onUpdate?.([...steps]);

    try {
      if (!isAlreadyInTargetGroup) {
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(400)));

        if (cleanGroupName) {
          const groupEl = await QuantaDOMOperator.waitForElement(cleanGroupName, { timeoutMs: 5000 });
          if (!groupEl) {
            steps[currentIdx].status = 'failed';
            onUpdate?.([...steps]);
            return false;
          }
          await QuantaDOMOperator.click(groupEl);
        }
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(350)));
      }

      // Bấm menu 3 chấm ở thanh header
      const menuBtn = await QuantaDOMOperator.waitForElement(
        'header [data-testid="chat-header-menu"], [data-testid="chat-header-menu"], div.border-b [data-testid="chat-header-menu"]',
        { timeoutMs: 3500 }
      );
      if (menuBtn) {
        await QuantaDOMOperator.click(menuBtn);
      } else {
        const anyMenu = document.querySelector<HTMLElement>('header button:has(svg), .chat-header button:has(svg), div.border-b button:has(svg)');
        if (anyMenu) await QuantaDOMOperator.click(anyMenu);
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // Chọn "Rời khỏi kênh" hoặc "Rời khỏi nhóm"
      const leaveMenuItem = await QuantaDOMOperator.waitForElement(
        '[data-action="leave-group"], [data-testid="chat-header-leave-btn"], Rời khỏi kênh, Rời khỏi nhóm, Rời nhóm',
        { timeoutMs: 3000 }
      );
      if (!leaveMenuItem) {
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      await QuantaDOMOperator.click(leaveMenuItem);
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(400)));

      // Xác nhận trên ConfirmModal
      const confirmBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="confirm-modal-btn"], Rời khỏi kênh, Rời khỏi nhóm, Rời nhóm, Đồng ý, Xác nhận',
        { preferModal: true, timeoutMs: 4000 }
      );
      if (confirmBtn) {
        await QuantaDOMOperator.click(confirmBtn);
        steps[currentIdx].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
      steps[currentIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Leave Group:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 2: GỌI ĐIỆN / HUDDLE Q-GROUP (Huddle Call Macro)
   * Context-Aware: Nếu đang trong phòng chat với targetName thì bỏ qua bước tìm hội thoại
   */
  public static async executeHuddleCall(
    targetName: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const headerTitleEl = document.querySelector<HTMLElement>('h3.text-sm, [data-testid="chat-header-title"], .chat-header h3');
    const isAlreadyInChat = !!(headerTitleEl && (headerTitleEl.innerText || '').toLowerCase().includes(targetName.toLowerCase()));

    const steps: WorkflowLiveStep[] = isAlreadyInChat
      ? [{ id: '1', label: 'Bấm nút Bắt đầu Huddle / Cuộc gọi', status: 'running' }]
      : [
          { id: '1', label: `Mở cuộc trò chuyện với "${targetName}"`, status: 'running' },
          { id: '2', label: 'Bấm nút Bắt đầu Huddle / Cuộc gọi', status: 'pending' },
        ];
    onUpdate?.([...steps]);

    try {
      if (!isAlreadyInChat) {
        const friendEl = await QuantaDOMOperator.waitForElement(targetName, { timeoutMs: 3000 });
        if (friendEl) {
          await QuantaDOMOperator.click(friendEl);
          steps[0].status = 'done';
          steps[1].status = 'running';
          onUpdate?.([...steps]);
        }
        await new Promise((r) => setTimeout(r, this.getStepDelay(350)));
      }

      const huddleStepIdx = isAlreadyInChat ? 0 : 1;
      const huddleBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="huddle-btn"], button[title*="Huddle"], button[title*="thảo luận"]',
        { timeoutMs: 3000 }
      );
      if (huddleBtn) {
        await QuantaDOMOperator.click(huddleBtn);
        steps[huddleStepIdx].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }

      steps[huddleStepIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Huddle:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 3: ĐĂNG BÀI VIẾT DIỄN ĐÀN (Forum Post Macro)
   * Context-Aware: Nếu Modal mở sẵn hoặc đang ở màn hình Forum thì bỏ qua các bước thừa
   */
  public static async executeForumPost(
    postData: { title: string; content: string; category?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const isModalOpen = !!(document.getElementById('forum-post-title') || document.querySelector('.fixed.inset-0 textarea#forum-post-content'));
    const isAlreadyOnForum = isModalOpen || !!document.querySelector('[data-action="create-post"], #forum-search-input');

    let steps: WorkflowLiveStep[];
    let startStep = 0; // 0: navigate, 1: click create, 2: type title & content

    if (isModalOpen) {
      startStep = 2;
      steps = [
        { id: '1', label: `Gõ tiêu đề: "${postData.title.slice(0, 30)}..."`, status: 'running' },
        { id: '2', label: 'Soạn thảo nội dung học thuật chi tiết', status: 'pending' },
        { id: '3', label: 'Bấm nút "Đăng chủ đề"', status: 'pending' },
      ];
    } else if (isAlreadyOnForum) {
      startStep = 1;
      steps = [
        { id: '1', label: 'Bấm nút "Tạo bài viết mới"', status: 'running' },
        { id: '2', label: `Gõ tiêu đề: "${postData.title.slice(0, 30)}..."`, status: 'pending' },
        { id: '3', label: 'Soạn thảo nội dung học thuật chi tiết', status: 'pending' },
        { id: '4', label: 'Bấm nút "Đăng chủ đề"', status: 'pending' },
      ];
    } else {
      startStep = 0;
      steps = [
        { id: '1', label: 'Mở giao diện Diễn đàn học thuật', status: 'running' },
        { id: '2', label: 'Bấm nút "Tạo bài viết mới"', status: 'pending' },
        { id: '3', label: `Gõ tiêu đề: "${postData.title.slice(0, 30)}..."`, status: 'pending' },
        { id: '4', label: 'Soạn thảo nội dung học thuật chi tiết', status: 'pending' },
        { id: '5', label: 'Bấm nút "Đăng chủ đề"', status: 'pending' },
      ];
    }
    onUpdate?.([...steps]);

    try {
      let currentIdx = 0;
      if (startStep === 0) {
        // 1. Chuyển sang màn hình forum
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(400)));
      }

      if (startStep <= 1) {
        // 2. Bấm nút Tạo bài viết mới
        const createBtn = await QuantaDOMOperator.waitForElement(
          '[data-action="create-post"], [data-testid="create-post-btn"], button[title*="Tạo chủ đề"], Tạo thảo luận, Tạo bài viết',
          { timeoutMs: 3500 }
        );
        if (createBtn) {
          await QuantaDOMOperator.click(createBtn);
        } else {
          const fallbackBtn = document.querySelector<HTMLElement>('button[title*="Tạo chủ đề"], [data-action="create-post"]');
          if (fallbackBtn) await QuantaDOMOperator.click(fallbackBtn);
        }
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(400)));
      }

      // 3. Gõ tiêu đề (Typewriter)
      const titleInput = await QuantaDOMOperator.waitForElement(
        '#forum-post-title, input[placeholder*="Tiêu đề"], Tiêu đề',
        { timeoutMs: 3500 }
      ) as HTMLInputElement | null;
      if (titleInput) {
        await QuantaDOMOperator.humanType(titleInput, postData.title);
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      // 4. Gõ nội dung (Typewriter)
      const contentInput = await QuantaDOMOperator.waitForElement(
        '#forum-post-content, textarea[placeholder*="Nội dung"], Nội dung',
        { timeoutMs: 3500 }
      ) as HTMLTextAreaElement | null;
      if (contentInput) {
        await QuantaDOMOperator.humanType(contentInput, postData.content);
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // 5. Bấm nút Đăng chủ đề
      const submitBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="forum-post-submit"], button[type="submit"], Đăng chủ đề, Đăng bài, Xuất bản',
        { preferModal: true, timeoutMs: 4000 }
      );
      if (submitBtn) {
        await QuantaDOMOperator.click(submitBtn);
        steps[currentIdx].status = 'done';
        onUpdate?.([...steps]);
        return true;
      }
      steps[currentIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Forum Post:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 3B: XÓA CHỦ ĐỀ / BÀI VIẾT DIỄN ĐÀN (Delete Post Macro)
   */
  public static async executeDeletePost(
    postTitle?: string,
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const cleanTitle = (postTitle || '').trim();
    const steps: WorkflowLiveStep[] = [
      {
        id: '1',
        label: cleanTitle ? `Mở tùy chọn bài viết "${cleanTitle.slice(0, 30)}..."` : 'Mở tùy chọn bài viết',
        status: 'running',
      },
      { id: '2', label: 'Chọn lệnh "Xóa chủ đề" trong menu', status: 'pending' },
      { id: '3', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    try {
      // 1. Tìm nút menu 3 chấm của bài viết
      let optionsBtn: HTMLElement | null = null;
      if (cleanTitle) {
        const postCards = Array.from(
          document.querySelectorAll<HTMLElement>('article[data-post-id], [data-testid="forum-post-card"], article')
        );
        for (const card of postCards) {
          const titleEl = card.querySelector<HTMLElement>('h2, [data-testid="forum-post-title"], h3');
          const titleText = (titleEl?.innerText || '').trim();
          if (
            titleText.toLowerCase().includes(cleanTitle.toLowerCase()) ||
            QuantaDOMOperator.matchTokenSet(cleanTitle, titleText).matched
          ) {
            optionsBtn = card.querySelector<HTMLElement>('[data-testid="post-options-btn"], button[title="Tùy chọn"]');
            if (optionsBtn) break;
          }
        }
      }

      if (!optionsBtn) {
        optionsBtn = await QuantaDOMOperator.waitForElement(
          '[data-testid="post-options-btn"], button[title="Tùy chọn"]',
          { timeoutMs: 4000 }
        );
      }

      if (!optionsBtn) {
        steps[0].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }

      await QuantaDOMOperator.click(optionsBtn);
      steps[0].status = 'done';
      steps[1].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      // 2. Click "Xóa chủ đề" trong menu
      const deleteMenuItem = await QuantaDOMOperator.waitForElement(
        '[data-testid="post-delete-btn"], Xóa chủ đề',
        { timeoutMs: 3000 }
      );
      if (!deleteMenuItem) {
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }

      await QuantaDOMOperator.click(deleteMenuItem);
      steps[1].status = 'done';
      steps[2].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      // 3. Click nút đỏ xác nhận trên Modal
      const confirmBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="forum-confirm-delete-btn"], Xóa chủ đề, Xác nhận',
        { timeoutMs: 3500, preferModal: true }
      );
      if (!confirmBtn) {
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }

      await QuantaDOMOperator.click(confirmBtn);
      steps[2].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Delete Post:', err);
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
   * Context-Aware: Nếu đang ở Bước 2 rồi thì bỏ qua bước chuyển bước
   */
  public static async executeExamGeneration(
    params: { bookName?: string; chapterTitle?: string; count?: number },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const isAlreadyAtStep2 = !!(
      document.querySelector('button[title*="sinh đề"], [data-step="2"]') ||
      QuantaDOMOperator.findInteractiveElement('Bắt đầu sinh đề, Sinh đề AI, ⚡ Bắt đầu sinh đề AI')
    );

    let steps: WorkflowLiveStep[];
    let currentIdx = 0;

    if (isAlreadyAtStep2) {
      steps = [
        { id: '1', label: params.bookName ? `Chọn giáo trình "${params.bookName}"` : 'Chọn giáo trình phù hợp', status: 'running' },
        { id: '2', label: params.chapterTitle ? `Chọn phạm vi: "${params.chapterTitle}"` : 'Cấu hình ma trận Bloom', status: 'pending' },
        { id: '3', label: 'Bấm nút [⚡ Bắt đầu sinh đề AI]', status: 'pending' },
        { id: '4', label: 'Chờ hoàn tất và chuyển sang Bước 3 Duyệt đề', status: 'pending' },
      ];
    } else {
      steps = [
        { id: '1', label: 'Chuyển sang Bước 2 (Cấu hình đề)', status: 'running' },
        { id: '2', label: params.bookName ? `Chọn giáo trình "${params.bookName}"` : 'Chọn giáo trình phù hợp', status: 'pending' },
        { id: '3', label: params.chapterTitle ? `Chọn phạm vi: "${params.chapterTitle}"` : 'Cấu hình ma trận Bloom', status: 'pending' },
        { id: '4', label: 'Bấm nút [⚡ Bắt đầu sinh đề AI]', status: 'pending' },
        { id: '5', label: 'Chờ hoàn tất và chuyển sang Bước 3 Duyệt đề', status: 'pending' },
      ];
    }
    onUpdate?.([...steps]);

    try {
      if (!isAlreadyAtStep2) {
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_STEP', payload: { step: 2 } });
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(450)));
      }

      if (params.bookName) {
        const bookEl = await QuantaDOMOperator.waitForElement(params.bookName, { timeoutMs: 2500 });
        if (bookEl) await QuantaDOMOperator.click(bookEl);
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(300)));

      if (params.chapterTitle) {
        const chapEl = await QuantaDOMOperator.waitForElement(params.chapterTitle, { timeoutMs: 2500 });
        if (chapEl) await QuantaDOMOperator.click(chapEl);
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      const generateBtn = await QuantaDOMOperator.waitForElement(
        'button[title*="sinh đề"], [data-action="generate-exam"], ⚡ Bắt đầu sinh đề AI, Bắt đầu sinh đề, Sinh đề AI',
        { timeoutMs: 3500 }
      );
      if (generateBtn) {
        await QuantaDOMOperator.click(generateBtn);
        steps[currentIdx].status = 'done';
        currentIdx++;
        if (steps[currentIdx]) steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        return true;
      }
      steps[currentIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Sinh đề:', err);
      return false;
    }
  }
}
