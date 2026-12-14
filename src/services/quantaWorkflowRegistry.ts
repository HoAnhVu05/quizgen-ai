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
    const chatHdrEl = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
    const hdrGroupId = (chatHdrEl?.getAttribute('data-group-id') || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInChat = !!(
      chatHdrEl &&
      QuantaDOMOperator.isVisible(chatHdrEl) &&
      (targetGroupId
        ? hdrGroupId === targetGroupId
        : cleanTarget && headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)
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
    } catch (err: any) {
      console.error('[QuantaWorkflowRegistry] Lỗi Unfriend:', err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || 'Lỗi không xác định khi hủy kết bạn.';
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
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
    const chatHdrEl = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
    const hdrGroupId = (chatHdrEl?.getAttribute('data-group-id') || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInTargetGroup = !!(
      chatHdrEl &&
      QuantaDOMOperator.isVisible(chatHdrEl) &&
      (targetGroupId
        ? hdrGroupId === targetGroupId
        : cleanGroupName && headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)
          ? QuantaDOMOperator.matchTokenSet(cleanGroupName, headerTitleEl.innerText || '').matched
          : hdrGroupId.startsWith('qg-') || Boolean(headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)))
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
        const disbandBtn = document.querySelector<HTMLElement>('[data-testid="qgroup-menu-disband-group-btn"]');
        steps[currentIdx].label =
          disbandBtn && QuantaDOMOperator.isVisible(disbandBtn)
            ? 'Bạn đang là Trưởng nhóm nên không thể rời nhóm trực tiếp (chỉ có thể giải tán nhóm hoặc chuyển quyền trưởng nhóm).'
            : leaveRes.error || steps[currentIdx].label;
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
    } catch (err: any) {
      console.error('[QuantaWorkflowRegistry] Lỗi Leave Group:', err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || 'Lỗi không xác định khi rời nhóm Q-Group.';
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  private static async executeQGroupRoomButtonAction(
    config: {
      zoneId: 'qgroup.chat_header' | 'qgroup.composer';
      buttonId: string;
      buttonLabel: string;
      errPrefix: string;
    },
    targetName: string,
    onUpdate?: WorkflowStepCallback,
    targetGroupId?: string
  ): Promise<boolean> {
    const cleanTarget = (targetName || '').trim();
    const chatHdrEl = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
    const hdrGroupId = (chatHdrEl?.getAttribute('data-group-id') || '').trim();
    const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
    const isAlreadyInChat = !!(
      chatHdrEl &&
      QuantaDOMOperator.isVisible(chatHdrEl) &&
      (targetGroupId
        ? hdrGroupId === targetGroupId
        : cleanTarget && headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)
          ? QuantaDOMOperator.matchTokenSet(cleanTarget, headerTitleEl.innerText || '').matched
          : !cleanTarget)
    );

    const steps: WorkflowLiveStep[] = isAlreadyInChat
      ? [{ id: '1', label: config.buttonLabel, status: 'running' }]
      : [
          { id: '1', label: `Mở cuộc trò chuyện với "${cleanTarget}"`, status: 'running' },
          { id: '2', label: config.buttonLabel, status: 'pending' },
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
      let btnIdx = 0;
      if (!isAlreadyInChat) {
        const ready = await QuantaTreeRunner.ensureZoneOpen(config.zoneId, makeOpts(0));
        if (!ready.ok) {
          steps[0].label = ready.error || steps[0].label;
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[0].status = 'done';
        btnIdx = 1;
        steps[1].status = 'running';
        onUpdate?.([...steps]);
      }

      const btnRes = await QuantaTreeRunner.clickAddress(config.buttonId, makeOpts(btnIdx));
      if (!btnRes.ok) {
        steps[btnIdx].label = btnRes.error || steps[btnIdx].label;
        steps[btnIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[btnIdx].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err: any) {
      console.error(`[QuantaWorkflowRegistry] Lỗi ${config.errPrefix}:`, err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || `Lỗi không xác định khi ${config.errPrefix}.`;
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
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
    return this.executeQGroupRoomButtonAction(
      {
        zoneId: 'qgroup.chat_header',
        buttonId: 'qgroup-header-huddle-btn',
        buttonLabel: 'Bấm nút Bắt đầu đàm thoại Huddle',
        errPrefix: 'gọi Huddle',
      },
      targetName,
      onUpdate,
      targetGroupId
    );
  }

  /**
   * KỊCH BẢN 2B: BẬT GHI ÂM TIN NHẮN THOẠI (VOICE NOTE) TRONG Q-GROUP
   */
  public static async executeRecordVoice(
    targetName: string,
    onUpdate?: WorkflowStepCallback,
    targetGroupId?: string
  ): Promise<boolean> {
    return this.executeQGroupRoomButtonAction(
      {
        zoneId: 'qgroup.composer',
        buttonId: 'qgroup-composer-record-btn',
        buttonLabel: 'Bấm nút Micro ghi âm tin nhắn thoại',
        errPrefix: 'bật ghi âm tin nhắn thoại',
      },
      targetName,
      onUpdate,
      targetGroupId
    );
  }

  /**
   * KỊCH BẢN 3: ĐĂNG BÀI VIẾT DIỄN ĐÀN (Forum Post Macro)
   * Context-Aware: Nếu Modal mở sẵn hoặc đang ở màn hình Forum thì bỏ qua các bước thừa
   */
  public static async executeForumPost(
    postData: { title: string; content: string; category?: string; imageUrl?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const isModalOpen = !!document.querySelector('[data-testid="forum-composer-title-input"], #forum-post-title, [data-testid="forum-composer-content-input"]');
    const isAlreadyOnForum = isModalOpen || !!document.querySelector('[data-testid="create-post-btn"], [data-testid="forum-search-input"], [data-testid="forum-main-feed"]');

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
        // 1. Chuyển sang màn hình forum (1 lần) và chờ mount thật
        await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
        const mounted = await QuantaDOMOperator.waitForElement(
          '[data-testid="create-post-btn"], [data-testid="forum-main-feed"], [data-testid="maintenance-forum-back-btn"]',
          { timeoutMs: 5000 }
        );
        if (!mounted) {
          steps[currentIdx].label = 'Không mở được màn hình Diễn đàn học thuật.';
          steps[currentIdx].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
        steps[currentIdx].status = 'done';
        currentIdx++;
        steps[currentIdx].status = 'running';
        onUpdate?.([...steps]);
        await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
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
          '[data-testid="create-post-btn"], [data-action="create-post"], button[title*="Tạo chủ đề"]',
          { timeoutMs: 4500 }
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
        await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
      }

      // 3. Gõ tiêu đề
      const titleInput = await QuantaDOMOperator.waitForElement(
        '[data-testid="forum-composer-title-input"], #forum-post-title, input[placeholder*="Tiêu đề"]',
        { timeoutMs: 4000, preferModal: true }
      ) as HTMLInputElement | null;
      if (!titleInput) {
        steps[currentIdx].label = 'Không tìm thấy ô nhập tiêu đề bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const typedTitle = await QuantaDOMOperator.humanType(titleInput, postData.title);
      if (!typedTitle) {
        steps[currentIdx].label = 'Không thể nhập tiêu đề bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      // 4. Gõ nội dung
      const contentInput = await QuantaDOMOperator.waitForElement(
        '[data-testid="forum-composer-content-input"], #forum-post-content, textarea[placeholder*="Nội dung"]',
        { timeoutMs: 4000, preferModal: true }
      ) as HTMLTextAreaElement | null;
      if (!contentInput) {
        steps[currentIdx].label = 'Không tìm thấy ô nhập nội dung bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const cleanedContent = (postData.content || '').replace(/!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$/g, '').trim();
      const typedContent = await QuantaDOMOperator.humanType(contentInput, cleanedContent || postData.title);
      if (!typedContent) {
        steps[currentIdx].label = 'Không thể nhập nội dung bài viết Diễn đàn.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }

      if (postData.imageUrl && !postData.imageUrl.includes('$IMAGE_')) {
        let imgInput = document.querySelector<HTMLInputElement>('[data-testid="forum-composer-image-url-input"]');
        if (!imgInput || !QuantaDOMOperator.isVisible(imgInput)) {
          const toggleImgBtn = document.querySelector<HTMLElement>('[data-testid="forum-composer-toggle-image-btn"]');
          if (toggleImgBtn) {
            await QuantaDOMOperator.click(toggleImgBtn, { label: 'Mở đính kèm link ảnh' });
            imgInput = await QuantaDOMOperator.waitForElement(
              '[data-testid="forum-composer-image-url-input"]',
              { timeoutMs: 2500, preferModal: true }
            ) as HTMLInputElement | null;
          }
        }
        if (imgInput) {
          await QuantaDOMOperator.humanType(imgInput, postData.imageUrl);
        }
      }
      steps[currentIdx].status = 'done';
      currentIdx++;
      steps[currentIdx].status = 'running';
      onUpdate?.([...steps]);

      // 5. Chờ nút Đăng chủ đề mở khóa & bấm, sau đó xác nhận form đóng lại
      const { element: submitBtn, reason: submitReason } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          const btn = document.querySelector<HTMLElement>('[data-testid="forum-post-submit"], button[type="submit"]');
          return btn && QuantaDOMOperator.isVisible(btn) && !QuantaDOMOperator.isElementDisabled(btn) ? btn : null;
        },
        { timeoutMs: 2500, label: 'nút Đăng chủ đề' }
      );
      if (!submitBtn) {
        steps[currentIdx].label = submitReason || 'Nút Đăng chủ đề đang bị khóa hoặc không tìm thấy (thiếu tiêu đề/nội dung).';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const clickedSubmit = await QuantaDOMOperator.click(submitBtn, { label: 'Đăng chủ đề' });
      if (!clickedSubmit) {
        steps[currentIdx].label = 'Không bấm được nút Đăng chủ đề.';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      const { element: closedCheck } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          const stillOpen = document.querySelector<HTMLElement>('[data-testid="forum-composer-title-input"], #forum-post-title');
          return !stillOpen || !QuantaDOMOperator.isVisible(stillOpen) ? document.body : null;
        },
        { timeoutMs: 4000, label: 'xác nhận bài viết đã đăng' }
      );
      if (!closedCheck) {
        steps[currentIdx].label = 'Đã bấm Đăng chủ đề nhưng khung soạn bài vẫn chưa đóng (kiểm tra lỗi dữ liệu).';
        steps[currentIdx].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[currentIdx].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err: any) {
      console.error('[QuantaWorkflowRegistry] Lỗi Forum Post:', err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || 'Lỗi không xác định khi đăng bài Diễn đàn.';
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  /**
   * KỊCH BẢN 3B: XÓA CHỦ ĐỀ / BÀI VIẾT DIỄN ĐÀN (Delete Post Macro)
   */
  public static async executeDeletePost(
    postTitle?: string,
    onUpdate?: WorkflowStepCallback,
    postId?: string
  ): Promise<boolean> {
    const cleanTitle = (postTitle || '').trim();
    const cleanPostId = (postId || '').trim();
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
      // 1. Tìm nút menu 3 chấm của đúng bài viết mục tiêu (KHÔNG xóa nhầm bài đầu tiên nếu không khớp!)
      let optionsBtn: HTMLElement | null = null;
      if (cleanPostId) {
        const byIdCard = document.querySelector<HTMLElement>(`article[data-post-id="${cleanPostId}"]`);
        if (byIdCard && QuantaDOMOperator.isVisible(byIdCard)) {
          optionsBtn = byIdCard.querySelector<HTMLElement>('[data-testid="post-options-btn"], button[title="Tùy chọn"]');
        }
      }
      if (!optionsBtn && cleanTitle) {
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

      if (!optionsBtn && !cleanPostId && !cleanTitle) {
        optionsBtn = await QuantaDOMOperator.waitForElement(
          '[data-testid="post-options-btn"], button[title="Tùy chọn"]',
          { timeoutMs: 4000 }
        );
      }

      if (!optionsBtn) {
        steps[0].label = `Không tìm thấy bài viết "${cleanTitle || cleanPostId}" để xóa trên Diễn đàn.`;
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
        steps[1].label = 'Không tìm thấy nút "Xóa chủ đề" trong menu bài viết (có thể bạn không phải tác giả).';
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
        steps[2].label = 'Không thấy nút xác nhận xóa bài viết.';
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }

      const confirmed = await QuantaDOMOperator.click(confirmBtn);
      if (!confirmed) {
        steps[2].label = 'Không bấm được nút xác nhận xóa.';
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[2].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch (err: any) {
      console.error('[QuantaWorkflowRegistry] Lỗi Delete Post:', err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || 'Lỗi không xác định khi xóa bài viết.';
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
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
    params: { bookName?: string; chapterTitle?: string; count?: number; bloomRatio?: any; pedagogicalPrompt?: string },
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
        const stripDocExt = (s: string) => s.replace(/\.(pdf|docx?|txt|pptx?)\b/gi, '').trim();
        const searchWanted = stripDocExt(params.bookName) || params.bookName;
        const normWanted = QuantaDOMOperator.normalizeStr(searchWanted);
        const isCurrentBookMatching = () => {
          const bannerTitle = document.querySelector<HTMLElement>('[data-testid="aigen-config-add-book-banner-btn"]')?.closest<HTMLElement>('div.bg-white, div.rounded-2xl')?.textContent || '';
          const connectedChips = Array.from(document.querySelectorAll<HTMLElement>('[data-doc-id]')).filter(
            (el) => !QuantaDOMOperator.isInsideCopilotUI(el) && QuantaDOMOperator.isVisible(el)
          );
          if (connectedChips.length > 0) {
            return connectedChips.some((c) => {
              const txt = QuantaDOMOperator.normalizeStr(stripDocExt(c.innerText || ''));
              return txt.includes(normWanted) || QuantaDOMOperator.matchTokenSet(searchWanted, txt).matched;
            });
          }
          const cleanBanner = QuantaDOMOperator.normalizeStr(stripDocExt(bannerTitle));
          return cleanBanner.includes(normWanted) || QuantaDOMOperator.matchTokenSet(searchWanted, cleanBanner).matched;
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

          const scanBookCardsInTab = async (): Promise<boolean> => {
            const cards = Array.from(modalEl.querySelectorAll<HTMLElement>('[data-doc-id]')).filter((c) =>
              QuantaDOMOperator.isVisible(c)
            );
            for (const card of cards) {
              const cardRaw = stripDocExt(card.innerText || '');
              const cardText = QuantaDOMOperator.normalizeStr(cardRaw);
              if (cardText.includes(normWanted) || QuantaDOMOperator.matchTokenSet(searchWanted, cardRaw).matched) {
                const selectBtn = card.querySelector<HTMLElement>('[data-testid^="aigen-library-select-"][data-testid$="-btn"]');
                if (selectBtn && QuantaDOMOperator.isVisible(selectBtn)) {
                  await QuantaDOMOperator.click(selectBtn, { label: `Chọn ${searchWanted}` });
                  return true;
                }
                if (cardText.includes('dang chon')) {
                  return true;
                }
              }
            }
            return false;
          };

          const tryPickBookInCurrentTab = async (): Promise<boolean> => {
            const searchInp = modalEl.querySelector<HTMLInputElement>('[data-testid="aigen-library-search-input"]');
            if (searchInp && QuantaDOMOperator.isVisible(searchInp)) {
              await QuantaDOMOperator.humanType(searchInp, searchWanted, { mode: 'replace' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(250)));
            }
            if (await scanBookCardsInTab()) return true;
            if (searchInp && QuantaDOMOperator.isVisible(searchInp) && searchInp.value.trim()) {
              await QuantaDOMOperator.humanType(searchInp, '', { mode: 'replace', delayPerCharMs: 0 });
              await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
              if (await scanBookCardsInTab()) return true;
            }
            return false;
          };

          let picked = await tryPickBookInCurrentTab();
          if (!picked) {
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
          await new Promise((r) => setTimeout(r, this.getStepDelay(300)));
          const stillOpenModal = document.querySelector<HTMLElement>('[data-testid="aigen-library-modal"]');
          if (stillOpenModal && QuantaDOMOperator.isVisible(stillOpenModal)) {
            const closeBtn = stillOpenModal.querySelector<HTMLElement>('[data-testid="aigen-library-close-btn"], [data-testid="aigen-library-close-x-btn"]');
            if (closeBtn && QuantaDOMOperator.isVisible(closeBtn)) {
              await QuantaDOMOperator.click(closeBtn, { label: 'Đóng Kho Giáo Trình' });
              await new Promise((r) => setTimeout(r, this.getStepDelay(220)));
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
            const cText = QuantaDOMOperator.normalizeStr(stripDocExt(holder?.innerText || ''));
            if (holder && !cText.includes(normWanted) && !QuantaDOMOperator.matchTokenSet(searchWanted, cText).matched) {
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

      await QuantaNetworkMonitor.waitForCondition(
        () => document.querySelector<HTMLElement>('[data-testid^="aigen-config-chapter-item-"], [data-testid^="aigen-config-grouped-chapter-"]'),
        { timeoutMs: 3000, label: 'Danh sách chương' }
      );
      const toggleAllBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-toggle-all-chapters-btn"]');
      if (params.chapterTitle) {
        const normChap = QuantaDOMOperator.normalizeStr(params.chapterTitle);
        const isAllChapters = /(?:toan\s*bo|tat\s*ca|\ball\b|\bfull\b|ca\s*(?:giao\s*trinh|sach|tai\s*lieu))/.test(normChap);
        if (isAllChapters) {
          if (toggleAllBtn && QuantaDOMOperator.isVisible(toggleAllBtn) && /chọn tất cả/i.test(toggleAllBtn.innerText || '')) {
            await QuantaDOMOperator.click(toggleAllBtn, { label: 'Chọn tất cả chương' });
            await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
          }
        } else {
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
          const isChapChecked = (el: HTMLElement) =>
            el.className.includes('#008689') || el.className.includes('#e0f7fa') || el.getAttribute('aria-pressed') === 'true';

          // Bỏ tick các chương không khớp đang lỡ chọn trước đó
          for (const item of chapItems) {
            const itemTxt = QuantaDOMOperator.normalizeStr(item.innerText || '');
            const matchesThis =
              itemTxt.includes(normChap) || QuantaDOMOperator.matchTokenSet(params.chapterTitle, item.innerText || '').matched;
            if (!matchesThis && isChapChecked(item)) {
              await QuantaDOMOperator.click(item, { highlightFirst: false });
              await new Promise((r) => setTimeout(r, 80));
            }
          }

          const matchedChap =
            chapItems.find((c) => QuantaDOMOperator.normalizeStr(c.innerText || '').includes(normChap)) ||
            chapItems.find((c) => QuantaDOMOperator.matchTokenSet(params.chapterTitle || '', c.innerText || '').matched);
          if (matchedChap) {
            if (!isChapChecked(matchedChap)) {
              await QuantaDOMOperator.click(matchedChap, { label: params.chapterTitle });
            }
          } else {
            const chapEl = await QuantaDOMOperator.waitForElement(params.chapterTitle, { timeoutMs: 1500 });
            if (chapEl) {
              if (!isChapChecked(chapEl)) await QuantaDOMOperator.click(chapEl, { label: params.chapterTitle });
            } else {
              if (chapSearch && QuantaDOMOperator.isVisible(chapSearch) && chapSearch.value.trim()) {
                await QuantaDOMOperator.humanType(chapSearch, '', { mode: 'replace', delayPerCharMs: 0 });
              }
              steps[currentIdx].label = `Không tìm thấy chương "${params.chapterTitle}" trong giáo trình đã chọn.`;
              steps[currentIdx].status = 'failed';
              onUpdate?.([...steps]);
              return false;
            }
          }
          if (chapSearch && QuantaDOMOperator.isVisible(chapSearch) && chapSearch.value.trim()) {
            await QuantaDOMOperator.humanType(chapSearch, '', { mode: 'replace', delayPerCharMs: 0 });
          }
        }
      } else {
        // Không chỉ định chương: nếu chưa có chương nào đang chọn, bấm Chọn tất cả
        const chapItems = Array.from(
          document.querySelectorAll<HTMLElement>('[data-testid^="aigen-config-chapter-item-"], [data-testid^="aigen-config-grouped-chapter-"]')
        ).filter((el) => QuantaDOMOperator.isVisible(el));
        const anyChecked = chapItems.some((el) => el.className.includes('#008689') || el.className.includes('#e0f7fa'));
        if (!anyChecked && toggleAllBtn && QuantaDOMOperator.isVisible(toggleAllBtn) && /chọn tất cả/i.test(toggleAllBtn.innerText || '')) {
          await QuantaDOMOperator.click(toggleAllBtn, { label: 'Chọn tất cả chương' });
        }
      }
      if (typeof params.count === 'number' && params.count > 0 || params.bloomRatio) {
        const bloomModeBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-mode-bloom-btn"]');
        if (bloomModeBtn && QuantaDOMOperator.isVisible(bloomModeBtn)) {
          const isAlreadyBloom = bloomModeBtn.className.includes('text-[#008689]');
          if (!isAlreadyBloom) {
            await QuantaDOMOperator.click(bloomModeBtn, { label: 'Chế độ Bloom' });
            await new Promise((r) => setTimeout(r, this.getStepDelay(200)));
          }
        }

        let parsedBloom: Record<string, number> | null = null;
        if (params.bloomRatio) {
          try {
            const rawObj = typeof params.bloomRatio === 'string' ? JSON.parse(params.bloomRatio) : params.bloomRatio;
            if (rawObj && typeof rawObj === 'object') {
              const nb = Number(rawObj.nhanBiet ?? rawObj.know ?? rawObj.remember ?? 0) || 0;
              const th = Number(rawObj.thongHieu ?? rawObj.understand ?? 0) || 0;
              const vd = Number(rawObj.vanDung ?? rawObj.apply ?? 0) || 0;
              const pt = Number(rawObj.phanTich ?? rawObj.analyze ?? rawObj.vanDungCao ?? 0) || 0;
              if (nb + th + vd + pt > 0) {
                parsedBloom = { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt };
              }
            }
          } catch {}
        }

        const sliderKeys: Array<['nhanBiet' | 'thongHieu' | 'vanDung' | 'phanTich', string, string]> = [
          ['nhanBiet', 'aigen-config-bloom-nhanbiet-slider', 'aigen-config-single-bloom-pct-nhanbiet-input'],
          ['thongHieu', 'aigen-config-bloom-thonghieu-slider', 'aigen-config-single-bloom-pct-thonghieu-input'],
          ['vanDung', 'aigen-config-bloom-vandung-slider', 'aigen-config-single-bloom-pct-vandung-input'],
          ['phanTich', 'aigen-config-bloom-phantich-slider', 'aigen-config-single-bloom-pct-phantich-input'],
        ];
        const totalTarget = Number(params.count || 0) || (parsedBloom ? parsedBloom.nhanBiet + parsedBloom.thongHieu + parsedBloom.vanDung + parsedBloom.phanTich : 0);

        if (parsedBloom && totalTarget > 0) {
          const rawSum = parsedBloom.nhanBiet + parsedBloom.thongHieu + parsedBloom.vanDung + parsedBloom.phanTich;
          // Chuyển thành số câu cụ thể cho từng mức khi rawSum khớp totalTarget (hoặc hiểu là tỉ lệ %)
          const counts = { ...parsedBloom };
          if (rawSum !== totalTarget) {
            counts.nhanBiet = Math.round((totalTarget * parsedBloom.nhanBiet) / rawSum);
            counts.thongHieu = Math.round((totalTarget * parsedBloom.thongHieu) / rawSum);
            counts.vanDung = Math.round((totalTarget * parsedBloom.vanDung) / rawSum);
            counts.phanTich = Math.max(0, totalTarget - counts.nhanBiet - counts.thongHieu - counts.vanDung);
          }
          const canUseSliders =
            counts.nhanBiet <= 20 && counts.thongHieu <= 20 && counts.vanDung <= 20 && counts.phanTich <= 20 &&
            !!document.querySelector('[data-testid="aigen-config-bloom-nhanbiet-slider"]');
          const bloomOpts: TreeExecOptions = {
            onStatus: (msg) => {
              steps[currentIdx].label = msg;
              onUpdate?.([...steps]);
            },
          };
          if (canUseSliders) {
            for (const [k, sliderId] of sliderKeys) {
              await QuantaTreeRunner.setAddressValue(sliderId, String(counts[k]), bloomOpts);
            }
          } else {
            let totalInput = document.querySelector<HTMLInputElement>('[data-testid="aigen-config-single-bloom-total-input"]');
            if (!totalInput || !QuantaDOMOperator.isVisible(totalInput)) {
              const switchInputModeBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-single-bloom-mode-btn"]');
              if (switchInputModeBtn && QuantaDOMOperator.isVisible(switchInputModeBtn)) {
                await QuantaDOMOperator.click(switchInputModeBtn, { label: 'Chuyển chế độ nhập %' });
                totalInput = (await QuantaDOMOperator.waitForElement('[data-testid="aigen-config-single-bloom-total-input"]', { timeoutMs: 1500 })) as HTMLInputElement | null;
              }
            }
            if (totalInput && QuantaDOMOperator.isVisible(totalInput) && !QuantaDOMOperator.isElementDisabled(totalInput)) {
              await QuantaDOMOperator.humanType(totalInput, String(totalTarget), { mode: 'replace' });
            }
            for (const [k, , pctId] of sliderKeys) {
              const pctVal = Math.round((counts[k] / totalTarget) * 100);
              await QuantaTreeRunner.setAddressValue(pctId, String(pctVal), bloomOpts);
            }
          }
        } else if (typeof params.count === 'number' && params.count > 0) {
          let totalInput = document.querySelector<HTMLInputElement>('[data-testid="aigen-config-single-bloom-total-input"]');
          if (!totalInput || !QuantaDOMOperator.isVisible(totalInput)) {
            const switchInputModeBtn = document.querySelector<HTMLElement>('[data-testid="aigen-config-single-bloom-mode-btn"]');
            if (switchInputModeBtn && QuantaDOMOperator.isVisible(switchInputModeBtn)) {
              await QuantaDOMOperator.click(switchInputModeBtn, { label: 'Chuyển chế độ nhập %' });
              totalInput = (await QuantaDOMOperator.waitForElement(
                '[data-testid="aigen-config-single-bloom-total-input"]',
                { timeoutMs: 1500 }
              )) as HTMLInputElement | null;
            }
          }
          if (totalInput && QuantaDOMOperator.isVisible(totalInput) && !QuantaDOMOperator.isElementDisabled(totalInput)) {
            await QuantaDOMOperator.humanType(totalInput, String(params.count), { mode: 'replace' });
          }
        }
      }
      if (params.pedagogicalPrompt && params.pedagogicalPrompt.trim()) {
        const promptBox = (await QuantaDOMOperator.waitForElement(
          '[data-testid="aigen-prompt-textarea"]',
          { timeoutMs: 2500 }
        )) as HTMLTextAreaElement | null;
        if (promptBox && QuantaDOMOperator.isVisible(promptBox) && !QuantaDOMOperator.isElementDisabled(promptBox)) {
          await QuantaDOMOperator.humanType(promptBox, params.pedagogicalPrompt.trim(), { mode: 'replace' });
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
    } catch (err: any) {
      console.error('[QuantaWorkflowRegistry] Lỗi Sinh đề:', err);
      const runningIdx = steps.findIndex((s) => s.status === 'running');
      const idx = runningIdx >= 0 ? runningIdx : Math.max(0, steps.length - 1);
      steps[idx].label = err?.message || 'Lỗi không xác định khi cấu hình sinh đề AI.';
      steps[idx].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }
}
