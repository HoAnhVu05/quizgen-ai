/**
 * Quanta Workflow Registry - Hệ thống Kịch bản Macro Đa Bước Tự động hóa
 * 
 * Mỗi kịch bản là một chuỗi hành động DOM thật kết hợp phát tín hiệu tiến trình
 * thời gian thực cho Thẻ Song Hành trong khung chat (Dual-Sync).
 */
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { QuantaTreeRunner, TreeExecOptions } from './quantaTreeRunner';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';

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
   * KỊCH BẢN 1: HỦY KẾT BẠN (Unfriend Macro - Dùng Cây Địa Chỉ & Scoped Sidebar, 0% bấm nhầm TopHeader)
   */
  public static async executeUnfriend(
    targetName: string,
    onUpdate?: WorkflowStepCallback,
    targetGroupId?: string
  ): Promise<boolean> {
    const cleanTarget = (targetName || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInChat = !!(
      headerTitleEl &&
      QuantaDOMOperator.isVisible(headerTitleEl) &&
      (cleanTarget
        ? QuantaDOMOperator.matchTokenSet(cleanTarget, headerTitleEl.innerText || '').matched
        : false)
    );

    const steps: WorkflowLiveStep[] = isAlreadyInChat
      ? [
          { id: '1', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'running' },
          { id: '2', label: 'Chọn lệnh "Hủy kết bạn" trong menu', status: 'pending' },
          { id: '3', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
        ]
      : [
          { id: '1', label: `Mở hội thoại với "${cleanTarget}" trong Q-Group`, status: 'running' },
          { id: '2', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'pending' },
          { id: '3', label: 'Chọn lệnh "Hủy kết bạn" trong menu', status: 'pending' },
          { id: '4', label: 'Bấm nút đỏ xác nhận trên Modal', status: 'pending' },
        ];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetGroupId,
      targetGroupName: cleanTarget,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    try {
      if (!isAlreadyInChat) {
        // Đảm bảo đã ở Q-Group Sidebar và mở đúng dòng bạn bè (tuyệt đối không chạm TopHeader)
        const chatReady = await QuantaTreeRunner.ensureZoneOpen('qgroup.chat_header', makeOpts(0));
        if (!chatReady.ok) {
          steps[0].label = chatReady.error || steps[0].label;
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[0].status = 'done';
        steps[1].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
      }

      const menuStepIdx = isAlreadyInChat ? 0 : 1;
      const unfriendItemStepIdx = isAlreadyInChat ? 1 : 2;
      const confirmStepIdx = isAlreadyInChat ? 2 : 3;

      const menuRes = await QuantaTreeRunner.clickAddress('chat-header-menu', makeOpts(menuStepIdx));
      if (!menuRes.ok) {
        steps[menuStepIdx].label = menuRes.error || steps[menuStepIdx].label;
        steps[menuStepIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[menuStepIdx].status = 'done';
      steps[unfriendItemStepIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(220)));

      const unfriendRes = await QuantaTreeRunner.clickAddress(
        'chat-header-unfriend-btn',
        makeOpts(unfriendItemStepIdx)
      );
      if (!unfriendRes.ok) {
        steps[unfriendItemStepIdx].label = unfriendRes.error || steps[unfriendItemStepIdx].label;
        steps[unfriendItemStepIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[unfriendItemStepIdx].status = 'done';
      steps[confirmStepIdx].status = 'running';
      onUpdate?.([...steps]);

      await new Promise((r) => setTimeout(r, this.getStepDelay(250)));

      const confirmRes = await QuantaTreeRunner.clickAddress('confirm-modal-btn', makeOpts(confirmStepIdx));
      if (!confirmRes.ok) {
        steps[confirmStepIdx].label = confirmRes.error || steps[confirmStepIdx].label;
        steps[confirmStepIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[confirmStepIdx].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Unfriend:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN: RỜI KHỎI NHÓM Q-GROUP (Leave Group Macro - Dùng Cây Địa Chỉ)
   */
  public static async executeLeaveGroup(
    groupName?: string,
    onUpdate?: WorkflowStepCallback,
    targetGroupId?: string
  ): Promise<boolean> {
    const cleanGroupName = (groupName || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInTargetGroup = !!(
      headerTitleEl &&
      QuantaDOMOperator.isVisible(headerTitleEl) &&
      (!cleanGroupName ||
        QuantaDOMOperator.matchTokenSet(cleanGroupName, headerTitleEl.innerText || '').matched)
    );

    const steps: WorkflowLiveStep[] = isAlreadyInTargetGroup
      ? [
          { id: '1', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'running' },
          { id: '2', label: 'Chọn lệnh "Rời khỏi nhóm" trong menu', status: 'pending' },
          { id: '3', label: 'Bấm nút xác nhận Rời nhóm trên Modal', status: 'pending' },
        ]
      : [
          { id: '1', label: cleanGroupName ? `Mở nhóm "${cleanGroupName}" trong Q-Group` : 'Mở nhóm trong Q-Group', status: 'running' },
          { id: '2', label: 'Bấm nút Menu 3 chấm trên thanh tiêu đề', status: 'pending' },
          { id: '3', label: 'Chọn lệnh "Rời khỏi nhóm" trong menu', status: 'pending' },
          { id: '4', label: 'Bấm nút xác nhận Rời nhóm trên Modal', status: 'pending' },
        ];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetGroupId,
      targetGroupName: cleanGroupName,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    try {
      let currentIdx = 0;
      if (!isAlreadyInTargetGroup) {
        const ready = await QuantaTreeRunner.ensureZoneOpen('qgroup.chat_header', makeOpts(0));
        if (!ready.ok) {
          steps[0].label = ready.error || steps[0].label;
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[0].status = 'done';
        currentIdx = 1;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
      }

      const menuRes = await QuantaTreeRunner.clickAddress('chat-header-menu', makeOpts(currentIdx));
      if (!menuRes.ok) {
        steps[currentIdx].label = menuRes.error || steps[currentIdx].label;
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      const leaveRes = await QuantaTreeRunner.clickAddress('chat-header-leave-btn', makeOpts(currentIdx));
      if (!leaveRes.ok) {
        steps[currentIdx].label = leaveRes.error || steps[currentIdx].label;
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      const confirmRes = await QuantaTreeRunner.clickAddress('confirm-modal-btn', makeOpts(currentIdx));
      if (!confirmRes.ok) {
        steps[currentIdx].label = confirmRes.error || steps[currentIdx].label;
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Leave Group:', err);
      return false;
    }
  }

  /**
   * KỊCH BẢN 2: GỌI ĐIỆN / HUDDLE Q-GROUP (Dùng Cây Địa Chỉ & data-testid="qgroup-header-huddle-btn")
   */
  public static async executeHuddleCall(
    targetName: string,
    onUpdate?: WorkflowStepCallback,
    targetGroupId?: string
  ): Promise<boolean> {
    const cleanTarget = (targetName || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInChat = !!(
      headerTitleEl &&
      QuantaDOMOperator.isVisible(headerTitleEl) &&
      (!cleanTarget ||
        QuantaDOMOperator.matchTokenSet(cleanTarget, headerTitleEl.innerText || '').matched)
    );

    const steps: WorkflowLiveStep[] = isAlreadyInChat
      ? [{ id: '1', label: 'Bấm nút Bắt đầu đàm thoại Huddle', status: 'running' }]
      : [
          { id: '1', label: `Mở cuộc trò chuyện với "${cleanTarget}"`, status: 'running' },
          { id: '2', label: 'Bấm nút Bắt đầu đàm thoại Huddle', status: 'pending' },
        ];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetGroupId,
      targetGroupName: cleanTarget,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    try {
      let huddleIdx = 0;
      if (!isAlreadyInChat) {
        const ready = await QuantaTreeRunner.ensureZoneOpen('qgroup.chat_header', makeOpts(0));
        if (!ready.ok) {
          steps[0].label = ready.error || steps[0].label;
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[0].status = 'done';
        huddleIdx = 1;
        steps[1].status = 'running';
        onUpdate?.([...steps]);
      }

      const huddleRes = await QuantaTreeRunner.clickAddress('qgroup-header-huddle-btn', makeOpts(huddleIdx));
      if (!huddleRes.ok) {
        steps[huddleIdx].label = huddleRes.error || steps[huddleIdx].label;
        steps[huddleIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[huddleIdx].status = 'done';
      onUpdate?.([...steps]);
      return true;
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
        const maintBanner = document.querySelector<HTMLElement>('[data-testid="maintenance-forum-back-btn"], [data-testid^="maintenance-"]');
        if (maintBanner && QuantaDOMOperator.isVisible(maintBanner)) {
          steps[currentIdx].label = 'Diễn đàn Học thuật hiện đang trong chế độ Bảo trì.';
          steps[currentIdx].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        // 2. Bấm nút Tạo bài viết mới
        const createBtn = await QuantaDOMOperator.waitForElement(
          '[data-action="create-post"], [data-testid="create-post-btn"], button[title*="Tạo chủ đề"], Tạo thảo luận, Tạo bài viết',
          { timeoutMs: 3500 }
        );
        if (!createBtn) {
          steps[currentIdx].label = 'Không tìm thấy nút "Tạo bài viết mới" trên Diễn đàn (có thể đang bảo trì hoặc chưa tải xong).';
          steps[currentIdx].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        await QuantaDOMOperator.click(createBtn, { label: 'Tạo bài viết mới' });
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(400)));
      }

      // 3. Gõ tiêu đề (Typewriter — đã cách ly Copilot panel)
      const titleInput = await QuantaDOMOperator.waitForElement(
        '#forum-post-title, [data-testid="forum-post-title-input"], input[placeholder*="Tiêu đề"]',
        { timeoutMs: 3500, preferModal: true }
      ) as HTMLInputElement | null;
      if (!titleInput) {
        steps[currentIdx].label = 'Không tìm thấy ô nhập tiêu đề bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const typedTitle = await QuantaDOMOperator.humanType(titleInput, postData.title);
      if (!typedTitle) {
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      // 4. Gõ nội dung (Typewriter)
      const contentInput = await QuantaDOMOperator.waitForElement(
        '#forum-post-content, [data-testid="forum-post-content-input"], textarea[placeholder*="Nội dung"]',
        { timeoutMs: 3500, preferModal: true }
      ) as HTMLTextAreaElement | null;
      if (!contentInput) {
        steps[currentIdx].label = 'Không tìm thấy ô nhập nội dung bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const typedContent = await QuantaDOMOperator.humanType(contentInput, postData.content);
      if (!typedContent) {
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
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
      document.querySelector('[data-testid="generate-exam-start-btn"], button[title*="sinh đề"], [data-step="2"]') ||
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
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'generate' } });
        const step2Mounted = await QuantaDOMOperator.waitForElement(
          '[data-testid="generate-exam-start-btn"], [data-testid="aigen-config-choose-library-btn"], [data-testid="aigen-config-add-book-banner-btn"]',
          { timeoutMs: 5000 }
        );
        if (!step2Mounted) {
          steps[currentIdx].label = 'Không thể mở màn hình Bước 2 (Cấu hình sinh đề).';
          steps[currentIdx].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(350)));
      }

      if (params.bookName) {
        const normWanted = QuantaDOMOperator.normalizeStr(params.bookName);
        const isCurrentBookMatching = () => {
          const bannerTitle = document.querySelector<HTMLElement>('[data-testid="aigen-config-add-book-banner-btn"]')?.closest<HTMLElement>('div.bg-white, div.rounded-2xl')?.textContent || '';
          const connectedChips = Array.from(document.querySelectorAll<HTMLElement>('[data-doc-id]')).filter(
            (el) => !QuantaDOMOperator.isInsideCopilotUI(el) && QuantaDOMOperator.isVisible(el)
          );
          if (connectedChips.length > 0) {
            return connectedChips.some((c) => QuantaDOMOperator.normalizeStr(c.innerText || '').includes(normWanted));
          }
          return QuantaDOMOperator.normalizeStr(bannerTitle).includes(normWanted);
        };

        if (!isCurrentBookMatching()) {
          const openModalBtn = await QuantaDOMOperator.waitForElement(
            '[data-testid="aigen-config-choose-library-btn"], [data-testid="aigen-config-add-book-banner-btn"], [data-testid="aigen-config-add-more-book-btn"]',
            { timeoutMs: 3000 }
          );
          if (!openModalBtn) {
            steps[currentIdx].label = 'Không tìm thấy nút mở Kho Giáo Trình trên Bước 2.';
            steps[currentIdx].status = 'failed';
            onUpdate?.([...steps]);
            return false;
          }
          await QuantaDOMOperator.click(openModalBtn, { label: 'Mở Kho Giáo Trình' });
          await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

          const modalEl = await QuantaDOMOperator.waitForElement('[data-testid="aigen-library-modal"]', {
            timeoutMs: 3000,
            preferModal: true,
          });
          if (!modalEl) {
            steps[currentIdx].label = 'Modal Kho Giáo Trình không mở ra trên Bước 2.';
            steps[currentIdx].status = 'failed';
            onUpdate?.([...steps]);
            return false;
          }

          const tryPickBookInCurrentTab = async (): Promise<boolean> => {
            const searchInp = modalEl.querySelector<HTMLInputElement>('[data-testid="aigen-library-search-input"]');
            if (searchInp && QuantaDOMOperator.isVisible(searchInp)) {
              await QuantaDOMOperator.humanType(searchInp, params.bookName || '', { mode: 'replace' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
            }
            const selectBtns = Array.from(
              modalEl.querySelectorAll<HTMLElement>('[data-testid^="aigen-library-select-"][data-testid$="-btn"]')
            ).filter((b) => QuantaDOMOperator.isVisible(b));
            for (const btn of selectBtns) {
              const card = btn.closest('div.rounded-2xl, div.border') as HTMLElement | null;
              const cardText = QuantaDOMOperator.normalizeStr(card?.innerText || btn.getAttribute('data-testid') || '');
              if (cardText.includes(normWanted) || QuantaDOMOperator.matchTokenSet(params.bookName || '', cardText).matched) {
                await QuantaDOMOperator.click(btn, { label: `Chọn ${params.bookName}` });
                return true;
              }
            }
            return false;
          };

          let picked = await tryPickBookInCurrentTab();
          if (!picked) {
            // Thử chuyển tab giữa "Thư viện dùng chung" và "Giáo trình của tôi"
            const sharedTab = modalEl.querySelector<HTMLElement>('[data-testid="aigen-library-tab-shared-btn"]');
            const myTab = modalEl.querySelector<HTMLElement>('[data-testid="aigen-library-tab-my-btn"]');
            for (const tabBtn of [sharedTab, myTab]) {
              if (!tabBtn || !QuantaDOMOperator.isVisible(tabBtn)) continue;
              await QuantaDOMOperator.click(tabBtn, { label: tabBtn.innerText || 'Đổi tab thư viện' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
              picked = await tryPickBookInCurrentTab();
              if (picked) break;
            }
          }

          if (!picked) {
            const closeBtn = modalEl.querySelector<HTMLElement>('[data-testid="aigen-library-close-btn"], [data-testid="aigen-library-close-x-btn"]');
            if (closeBtn) await QuantaDOMOperator.click(closeBtn);
            steps[currentIdx].label = `Không tìm thấy giáo trình "${params.bookName}" trong Kho dùng chung lẫn Cá nhân.`;
            steps[currentIdx].status = 'failed';
            onUpdate?.([...steps]);
            return false;
          }
          await new Promise((r) => setTimeout(r, this.getStepDelay(350)));
          const stillOpenModal = document.querySelector<HTMLElement>('[data-testid="aigen-library-modal"]');
          if (stillOpenModal && QuantaDOMOperator.isVisible(stillOpenModal)) {
            const closeBtn = stillOpenModal.querySelector<HTMLElement>('[data-testid="aigen-library-close-btn"], [data-testid="aigen-library-close-x-btn"]');
            if (closeBtn && QuantaDOMOperator.isVisible(closeBtn)) {
              await QuantaDOMOperator.click(closeBtn, { label: 'Đóng Kho Giáo Trình' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
            }
          }
        }

        // Gỡ bỏ các sách thừa không khớp bookName nếu Step 2 bị ghép nhiều sách
        const chips = Array.from(document.querySelectorAll<HTMLElement>('[data-testid^="aigen-config-remove-book-"]')).filter(
          (el) => !QuantaDOMOperator.isInsideCopilotUI(el) && QuantaDOMOperator.isVisible(el)
        );
        if (chips.length > 1) {
          for (const rmBtn of chips) {
            const holder = rmBtn.closest<HTMLElement>('[data-doc-id], div');
            const cText = QuantaDOMOperator.normalizeStr(holder?.innerText || '');
            if (holder && !cText.includes(normWanted)) {
              await QuantaDOMOperator.click(rmBtn, { label: 'Gỡ sách khác' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
            }
          }
        }
      }

      // Chốt đảm bảo modal Kho Giáo Trình đã đóng hẳn trước khi qua chọn chương / sinh đề
      const strayLibModal = document.querySelector<HTMLElement>('[data-testid="aigen-library-modal"]');
      if (strayLibModal && QuantaDOMOperator.isVisible(strayLibModal)) {
        const closeBtn = strayLibModal.querySelector<HTMLElement>(
          '[data-testid="aigen-library-close-btn"], [data-testid="aigen-library-close-x-btn"]'
        );
        if (closeBtn && QuantaDOMOperator.isVisible(closeBtn)) {
          await QuantaDOMOperator.click(closeBtn, { label: 'Đóng Kho Giáo Trình' });
        } else {
          window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
          document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
        }
        const deadline = Date.now() + 1500;
        while (Date.now() < deadline) {
          const curModal = document.querySelector<HTMLElement>('[data-testid="aigen-library-modal"]');
          if (!curModal || !QuantaDOMOperator.isVisible(curModal)) break;
          await new Promise((r) => setTimeout(r, 80));
        }
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      if (params.chapterTitle) {
        await QuantaNetworkMonitor.waitForCondition(
          () => document.querySelector<HTMLElement>('[data-testid^="aigen-config-chapter-item-"], [data-testid^="aigen-config-grouped-chapter-"]'),
          { timeoutMs: 3000, label: 'Danh sách chương' }
        );
        const toggleAllBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-toggle-all-chapters-btn"]');
        if (toggleAllBtn && QuantaDOMOperator.isVisible(toggleAllBtn) && /bỏ chọn/i.test(toggleAllBtn.innerText || '')) {
          await QuantaDOMOperator.click(toggleAllBtn, { label: 'Bỏ chọn tất cả chương' });
          await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
        }
        const chapSearch = document.querySelector<HTMLInputElement>('[data-testid="aigen-config-chapter-search-input"]');
        if (chapSearch && QuantaDOMOperator.isVisible(chapSearch)) {
          await QuantaDOMOperator.humanType(chapSearch, params.chapterTitle, { mode: 'replace' });
          await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
        }
        const chapItems = Array.from(
          document.querySelectorAll<HTMLElement>('[data-testid^="aigen-config-chapter-item-"], [data-testid^="aigen-config-grouped-chapter-"]')
        ).filter((el) => QuantaDOMOperator.isVisible(el));
        const normChap = QuantaDOMOperator.normalizeStr(params.chapterTitle);
        const matchedChap =
          chapItems.find((c) => QuantaDOMOperator.normalizeStr(c.innerText || '').includes(normChap)) ||
          chapItems.find((c) => QuantaDOMOperator.matchTokenSet(params.chapterTitle || '', c.innerText || '').matched);
        if (matchedChap) {
          await QuantaDOMOperator.click(matchedChap, { label: params.chapterTitle });
        } else {
          const chapEl = await QuantaDOMOperator.waitForElement(params.chapterTitle, { timeoutMs: 2000 });
          if (chapEl) await QuantaDOMOperator.click(chapEl, { label: params.chapterTitle });
        }
      }
      if (typeof params.count === 'number' && params.count > 0) {
        const bloomModeBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-mode-bloom-btn"]');
        if (bloomModeBtn && QuantaDOMOperator.isVisible(bloomModeBtn)) {
          const isAlreadyBloom = bloomModeBtn.className.includes('text-[#008689]');
          if (!isAlreadyBloom) {
            await QuantaDOMOperator.click(bloomModeBtn, { label: 'Chế độ Bloom' });
            await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
          }
        }
        let totalInput = document.querySelector<HTMLInputElement>('[data-testid="aigen-config-single-bloom-total-input"]');
        if (!totalInput || !QuantaDOMOperator.isVisible(totalInput)) {
          const switchInputModeBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-single-bloom-mode-btn"]');
          if (switchInputModeBtn && QuantaDOMOperator.isVisible(switchInputModeBtn)) {
            await QuantaDOMOperator.click(switchInputModeBtn, { label: 'Chuyển chế độ nhập %' });
            await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
          }
          totalInput = document.querySelector<HTMLInputElement>('[data-testid="aigen-config-single-bloom-total-input"]');
        }
        if (totalInput && QuantaDOMOperator.isVisible(totalInput) && !QuantaDOMOperator.isElementDisabled(totalInput)) {
          await QuantaDOMOperator.humanType(totalInput, String(params.count), { mode: 'replace' });
        }
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);
      await new Promise((r) => setTimeout(r, this.getStepDelay(350)));

      const generateBtn = await QuantaDOMOperator.waitForElement(
        '[data-testid="generate-exam-start-btn"], [data-action="generate-exam"], button[title*="sinh đề"], ⚡ Bắt đầu sinh đề AI, Bắt đầu sinh đề, Sinh đề AI',
        { timeoutMs: 3500 }
      );
      if (generateBtn && !QuantaDOMOperator.isElementDisabled(generateBtn)) {
        const clicked = await QuantaDOMOperator.click(generateBtn, { label: 'Bắt đầu sinh đề AI' });
        if (clicked) {
          steps[currentIdx].status = 'done';
          currentIdx++;
          if (steps[currentIdx]) {
            steps[currentIdx].status = 'done';
            steps[currentIdx].label = 'Đã kích hoạt AI sinh câu hỏi — sẵn sàng chuyển Bước 3';
          }
          onUpdate?.([...steps]);
          return true;
        }
      }
      steps[currentIdx].label = generateBtn
        ? 'Nút [Bắt đầu sinh đề AI] đang bị khóa (có thể chưa chọn đủ giáo trình/chương).'
        : 'Không tìm thấy nút [Bắt đầu sinh đề AI] trên màn hình Bước 2.';
      steps[currentIdx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    } catch (err) {
      console.error('[QuantaWorkflowRegistry] Lỗi Sinh đề:', err);
      return false;
    }
  }
}
