/**
 * Quanta Forum & Profile Workflows (Visual Mode - Diễn hoạt theo Cây Địa Chỉ UI)
 * - Chạy tuần tự qua từng ID trong `quantaUIAddressMap.json`
 * - Tích hợp Network Monitor để báo trực tiếp lên Live Card khi mạng lag / đang tải API
 */

import { QuantaTreeRunner, TreeExecOptions } from './quantaTreeRunner';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import { WorkflowLiveStep, WorkflowStepCallback } from './quantaWorkflowRegistry';

export class QuantaForumWorkflows {
  /**
   * CHỈNH SỬA BÀI VIẾT DIỄN ĐÀN (hỗ trợ 'append' thêm đoạn/khổ thơ hoặc 'replace')
   */
  public static async executeEditPost(
    params: { postId?: string; postTitle?: string; title?: string; content: string; mode?: 'replace' | 'append' },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const mode = params.mode || 'append';
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở menu 3 chấm của bài viết mục tiêu', status: 'running' },
      { id: '2', label: 'Bấm "Chỉnh sửa chủ đề"', status: 'pending' },
      { id: '3', label: mode === 'append' ? 'Nối thêm nội dung mới vào bài viết' : 'Cập nhật nội dung bài viết', status: 'pending' },
      { id: '4', label: 'Bấm "Lưu thay đổi"', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetPostId: params.postId,
      targetPostTitle: params.postTitle,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.clickAddress('post-options-btn', makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const step2 = await QuantaTreeRunner.clickAddress('forum-post-edit-btn', makeOpts(1));
    if (!step2.ok) {
      steps[1].label = step2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    if (params.title) {
      const titleRes = await QuantaTreeRunner.typeAddress('forum-edit-title-input', params.title, {
        ...makeOpts(2),
        mode: 'replace',
      });
      if (!titleRes.ok) {
        steps[2].label = titleRes.error || steps[2].label;
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
    }
    if (params.content && params.content.trim()) {
      const step3 = await QuantaTreeRunner.typeAddress('forum-edit-content-input', params.content, {
        ...makeOpts(2),
        mode,
      });
      if (!step3.ok) {
        steps[2].label = step3.error || steps[2].label;
        steps[2].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
    }
    steps[2].status = 'done';
    steps[3].status = 'running';
    onUpdate?.([...steps]);

    const step4 = await QuantaTreeRunner.clickAddress('forum-edit-save-btn', makeOpts(3));
    if (!step4.ok) {
      steps[3].label = step4.error || steps[3].label;
      steps[3].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[3].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * THẢ TIM (THÍCH) & BÌNH LUẬN BÀI VIẾT DIỄN ĐÀN
   */
  public static async executeLikeAndComment(
    params: { postId?: string; postTitle?: string; doLike?: boolean; commentText?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const hasComment = Boolean(params.commentText && params.commentText.trim());
    const steps: WorkflowLiveStep[] = hasComment
      ? [
          { id: '1', label: 'Bấm nút Thích / Thả tim bài viết', status: 'running' },
          { id: '2', label: 'Mở khung bình luận và nhập phản hồi', status: 'pending' },
          { id: '3', label: 'Bấm nút Gửi bình luận', status: 'pending' },
        ]
      : [{ id: '1', label: 'Bấm nút Thích / Thả tim bài viết', status: 'running' }];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetPostId: params.postId,
      targetPostTitle: params.postTitle,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    if (params.doLike !== false) {
      const postCard = QuantaTreeRunner.findForumPostCard(makeOpts(0));
      const existingLikeBtn = postCard?.querySelector<HTMLElement>('[data-testid="forum-post-like-btn"]');
      const alreadyLiked = Boolean(existingLikeBtn && existingLikeBtn.className.includes('text-blue-600'));
      if (!alreadyLiked) {
        const likeRes = await QuantaTreeRunner.clickAddress('forum-post-like-btn', makeOpts(0));
        if (!likeRes.ok) {
          steps[0].label = likeRes.error || steps[0].label;
          steps[0].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
      }
    }
    steps[0].status = 'done';
    if (!hasComment) {
      onUpdate?.([...steps]);
      return true;
    }

    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const typeRes = await QuantaTreeRunner.typeAddress(
      'forum-comment-input',
      params.commentText!.trim(),
      { ...makeOpts(1), mode: 'replace' }
    );
    if (!typeRes.ok) {
      steps[1].label = typeRes.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    const sendRes = await QuantaTreeRunner.clickAddress('forum-comment-submit-btn', makeOpts(2));
    if (!sendRes.ok) {
      steps[2].label = sendRes.error || steps[2].label;
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * XÓA BÌNH LUẬN TRÊN BÀI VIẾT DIỄN ĐÀN
   */
  public static async executeDeleteComment(
    params: { postId?: string; postTitle?: string; commentId?: string; userEmail?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Tìm bài viết và mở danh sách bình luận', status: 'running' },
      { id: '2', label: 'Bấm nút xóa bình luận mục tiêu', status: 'pending' },
      { id: '3', label: 'Xác nhận bình luận đã được gỡ bỏ', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const findPostOpts: TreeExecOptions = {
      targetPostId: params.postId,
      targetPostTitle: params.postTitle,
    };

    const { element: postCard } = await QuantaNetworkMonitor.waitForCondition(
      () => QuantaTreeRunner.findForumPostCard(findPostOpts),
      { timeoutMs: 4500, label: 'bài viết Diễn đàn mục tiêu' }
    );
    if (!postCard) {
      steps[0].label = 'Không tìm thấy bài viết Diễn đàn mục tiêu.';
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    // Nếu danh sách bình luận chưa mở, bấm nút mở rộng bình luận
    const hasExpandedComments = Boolean(postCard.querySelector('[data-comment-id], [data-testid="forum-comment-input"]'));
    if (!hasExpandedComments) {
      const toggleBtn = postCard.querySelector<HTMLElement>('[data-testid="forum-post-comment-toggle-btn"]');
      if (toggleBtn) {
        await QuantaDOMOperator.click(toggleBtn, { label: 'Mở luồng bình luận' });
        await QuantaNetworkMonitor.waitForCondition(
          () => postCard.querySelector('[data-comment-id], [data-testid="forum-comment-input"]') as HTMLElement | null,
          { timeoutMs: 2500, label: 'khung bình luận mở ra' }
        );
      }
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const cleanCommentId = (params.commentId || '').trim();
    const cleanUserEmail = (params.userEmail || '').trim().toLowerCase();
    let deleteBtn: HTMLElement | null = null;

    if (cleanCommentId) {
      deleteBtn = postCard.querySelector<HTMLElement>(`[data-testid="forum-comment-delete-btn-${cleanCommentId}"]`);
    }
    if (!deleteBtn) {
      const commentNodes = Array.from(postCard.querySelectorAll<HTMLElement>('[data-comment-id]'));
      const matchingNodes = cleanUserEmail
        ? commentNodes.filter((n) => (n.getAttribute('data-comment-author-email') || '').trim().toLowerCase() === cleanUserEmail)
        : commentNodes;
      for (let i = matchingNodes.length - 1; i >= 0; i--) {
        const candidateBtn = matchingNodes[i].querySelector<HTMLElement>('[data-testid^="forum-comment-delete-btn-"]');
        if (candidateBtn) {
          deleteBtn = candidateBtn;
          break;
        }
      }
    }
    if (!deleteBtn) {
      const fallbackBtns = Array.from(postCard.querySelectorAll<HTMLElement>('[data-testid^="forum-comment-delete-btn-"]'));
      if (fallbackBtns.length > 0) {
        deleteBtn = fallbackBtns[fallbackBtns.length - 1];
      }
    }

    if (!deleteBtn) {
      steps[1].label = 'Không tìm thấy nút xóa bình luận của Thầy/Cô trong bài viết này.';
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    const deletedTestId = deleteBtn.getAttribute('data-testid') || '';
    const clicked = await QuantaDOMOperator.click(deleteBtn, { label: 'Xóa bình luận' });
    if (!clicked) {
      steps[1].label = 'Không bấm được nút xóa bình luận.';
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    if (deletedTestId) {
      await QuantaNetworkMonitor.waitForCondition(
        () => (!postCard.querySelector(`[data-testid="${deletedTestId}"]`) ? document.body : null),
        { timeoutMs: 3000, label: 'xác nhận bình luận đã bị xóa' }
      );
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * CHIA SẺ BÀI VIẾT DIỄN ĐÀN VÀO Q-GROUP
   */
  public static async executeSharePost(
    params: {
      postId?: string;
      postTitle?: string;
      recipientId?: string;
      recipientName?: string;
      recipientEmail?: string;
      note?: string;
    },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const recipientLabel = params.recipientName || params.recipientEmail || 'đồng nghiệp/nhóm';
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Bấm nút "Chia sẻ vào QGroup" trên bài viết', status: 'running' },
      { id: '2', label: `Chọn người nhận "${recipientLabel}"`, status: 'pending' },
      { id: '3', label: 'Bấm "Gửi vào chat"', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (stepIdx: number): TreeExecOptions => ({
      targetPostId: params.postId,
      targetPostTitle: params.postTitle,
      onStatus: (msg) => {
        steps[stepIdx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const openRes = await QuantaTreeRunner.clickAddress('forum-post-share-btn', makeOpts(0));
    if (!openRes.ok) {
      steps[0].label = openRes.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    // Chờ modal share xuất hiện và lọc tìm đúng người nhận theo ID, email hoặc tên
    await QuantaNetworkMonitor.waitForCondition(
      () => {
        const m = document.querySelector<HTMLElement>('[data-testid="forum-share-modal"]');
        return m && QuantaDOMOperator.isVisible(m) ? m : null;
      },
      { timeoutMs: 4000, label: 'hộp thoại Chia sẻ vào Q-Group', onStatus: makeOpts(1).onStatus }
    );
    const searchQuery = (params.recipientName || params.recipientEmail || '').trim();
    if (searchQuery && !params.recipientId) {
      const searchInput = document.querySelector<HTMLInputElement>('[data-testid="forum-share-search-input"]');
      if (searchInput && QuantaDOMOperator.isVisible(searchInput)) {
        await QuantaDOMOperator.humanType(searchInput, searchQuery, { mode: 'replace' });
        await new Promise((r) => setTimeout(r, 150));
      }
    }

    const hasSpecificTarget = Boolean(params.recipientId || params.recipientEmail || params.recipientName);
    const { element: recipientEl, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const modal = document.querySelector<HTMLElement>('[data-testid="forum-share-modal"]');
        if (!modal || !QuantaDOMOperator.isVisible(modal)) return null;

        if (params.recipientId) {
          const byId = modal.querySelector<HTMLElement>(
            `[data-share-recipient="true"][data-group-id="${params.recipientId}"]`
          );
          if (byId && QuantaDOMOperator.isVisible(byId)) return byId;
        }
        if (params.recipientEmail) {
          const byEmail = modal.querySelector<HTMLElement>(
            `[data-share-recipient="true"][data-partner-email="${params.recipientEmail.toLowerCase()}"]`
          );
          if (byEmail && QuantaDOMOperator.isVisible(byEmail)) return byEmail;
        }
        const rows = Array.from(modal.querySelectorAll<HTMLElement>('[data-share-recipient="true"]'));
        if (params.recipientName) {
          let best: HTMLElement | null = null;
          let bestScore = -1;
          for (const r of rows) {
            if (!QuantaDOMOperator.isVisible(r)) continue;
            const m = QuantaDOMOperator.matchTokenSet(params.recipientName, r.innerText || '');
            if (m.matched && m.score > bestScore) {
              bestScore = m.score;
              best = r;
            }
          }
          if (best) return best;
        }
        return hasSpecificTarget ? null : (rows[0] || null);
      },
      { timeoutMs: 5000, label: recipientLabel, onStatus: makeOpts(1).onStatus }
    );

    if (!recipientEl) {
      steps[1].label = reason || `Không tìm thấy "${recipientLabel}" trong danh sách chia sẻ.`;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    await QuantaDOMOperator.click(recipientEl);
    if (params.note) {
      await QuantaTreeRunner.typeAddress('forum-share-note-input', params.note, {
        ...makeOpts(1),
        mode: 'replace',
      });
    }
    steps[1].status = 'done';
    steps[2].status = 'running';
    onUpdate?.([...steps]);

    const sendRes = await QuantaTreeRunner.clickAddress('forum-share-submit-btn', makeOpts(2));
    if (!sendRes.ok) {
      steps[2].label = sendRes.error || steps[2].label;
      steps[2].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[2].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * MỞ HỘP THOẠI HỒ SƠ CÁ NHÂN (ĐỔI ẢNH ĐẠI DIỆN HOẶC TAB BẢO MẬT / ĐỔI MẬT KHẨU)
   */
  public static async executeOpenProfile(
    onUpdate?: WorkflowStepCallback,
    opts?: { tab?: 'profile' | 'security' }
  ): Promise<boolean> {
    const wantSecurity = opts?.tab === 'security';
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở cửa sổ Hồ sơ cá nhân', status: 'running' },
      {
        id: '2',
        label: wantSecurity
          ? 'Mở tab "Bảo mật" để đổi mật khẩu'
          : 'Định vị nút "Thay đổi ảnh / Tải ảnh lên"',
        status: 'pending',
      },
    ];
    onUpdate?.([...steps]);

    const targetSelectors = wantSecurity
      ? '[data-testid="profile-tab-security-btn"]'
      : '[data-testid="profile-avatar-upload-btn"], [data-testid="sidebar-profile-avatar-upload-btn"], [data-testid="sidebar-profile-avatar-cam-btn"]';

    const existingTarget = Array.from(document.querySelectorAll<HTMLElement>(targetSelectors)).find((el) =>
      QuantaDOMOperator.isVisible(el)
    );

    if (!existingTarget) {
      // Nếu Sidebar đang đóng trên màn mobile/tablet, tự mở Mobile Menu trước rồi mới tìm sidebar-profile-btn
      const sidebarBtn = document.querySelector<HTMLElement>('[data-testid="sidebar-profile-btn"]');
      if (!sidebarBtn || !QuantaDOMOperator.isVisible(sidebarBtn)) {
        const mobileMenuBtn = document.querySelector<HTMLElement>('[data-testid="topheader-mobile-menu-btn"]');
        if (mobileMenuBtn && QuantaDOMOperator.isVisible(mobileMenuBtn)) {
          await QuantaDOMOperator.click(mobileMenuBtn, { label: 'Mở menu điều hướng' });
          await QuantaNetworkMonitor.waitForCondition(
            () => {
              const b = document.querySelector<HTMLElement>('[data-testid="sidebar-profile-btn"]');
              return b && QuantaDOMOperator.isVisible(b) ? b : null;
            },
            { timeoutMs: 1800, label: 'nút Hồ sơ trên Sidebar' }
          );
        }
      }

      let triggerId = 'sidebar-profile-btn';
      const visibleSidebarBtn = document.querySelector<HTMLElement>('[data-testid="sidebar-profile-btn"]');
      if (!visibleSidebarBtn || !QuantaDOMOperator.isVisible(visibleSidebarBtn)) {
        const adminProfBtn = document.querySelector<HTMLElement>('[data-testid="topheader-admin-profile-btn"]');
        if (adminProfBtn && QuantaDOMOperator.isVisible(adminProfBtn)) {
          triggerId = 'topheader-admin-profile-btn';
        }
      }

      const step1 = await QuantaTreeRunner.clickAddress(triggerId, {
        onStatus: (msg) => {
          steps[0].label = msg;
          onUpdate?.([...steps]);
        },
      });
      if (!step1.ok) {
        steps[0].label = step1.error || steps[0].label;
        steps[0].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
    }

    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const { element: targetEl, reason } = await QuantaNetworkMonitor.waitForCondition(
      () =>
        Array.from(document.querySelectorAll<HTMLElement>(targetSelectors)).find((el) =>
          QuantaDOMOperator.isVisible(el)
        ) || null,
      {
        timeoutMs: 4000,
        label: wantSecurity ? 'tab Bảo mật trong Hồ sơ' : 'nút Tải ảnh đại diện',
      }
    );
    if (!targetEl) {
      steps[1].label =
        reason || (wantSecurity ? 'Không thấy tab Bảo mật.' : 'Không thấy nút tải ảnh đại diện.');
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    if (wantSecurity) {
      await QuantaDOMOperator.click(targetEl, { label: 'Tab Bảo mật' });
    } else {
      await QuantaDOMOperator.highlight(targetEl, 450);
    }
    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }
}
