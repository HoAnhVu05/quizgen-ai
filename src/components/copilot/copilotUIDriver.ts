/**
 * Copilot UI Driver - Phân tích ý định & Chuyển đổi thành Bàn tay ảo QuantaUIDispatcher
 * Hỗ trợ Universal DOM Clicker, Synthetic Typing, Forum Posting & Unfriend Actions
 */

import { quantaUIDispatcher, QuantaUIAction } from '../../services/quantaUIDispatcher';
import { QuantaWorkflowRegistry, WorkflowLiveStep } from '../../services/quantaWorkflowRegistry';
import { QuantaForumWorkflows } from '../../services/quantaForumWorkflows';
import { QuantaSupportBillingWorkflows } from '../../services/quantaSupportBillingWorkflows';
import { QuantaLecturerWorkflows } from '../../services/quantaLecturerWorkflows';
import { QuantaDOMOperator } from '../../services/quantaDOMOperator';
import { QuantaTreeRunner } from '../../services/quantaTreeRunner';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { BloomLevel, ScreenId } from '../../types';

interface DriverExecutionParams {
  userText: string;
  replyContent?: string;
  currentScreen: ScreenId;
  structuredActions?: any[];
  chatHistory?: Array<{ sender?: string; text?: string; role?: string; content?: string }>;
  onNavigate?: (screen: ScreenId) => void;
}

function cleanTargetName(rawName: string): string {
  return (rawName || '')
    .replace(/^(?:con|thằng|anh|chị|bạn|em|ông|bà)\s+/i, '')
    .replace(/(?:dc chưa|được chưa|chưa|cho tao|cho tôi|cho mình|hộ anh|hộ em|giúp anh|giúp em|giùm anh|giùm em|dùm anh|dùm em|nhé anh|nhé em|nhé|nha|với|nhanh|ngay|luôn|đi|ạ)$/gi, '')
    .trim();
}

export function resolveSafeBankExamTitle(explicitExamTitle?: string, rawTargetLabel?: string): string | undefined {
  const cleanExplicit = String(explicitExamTitle || '').trim();
  if (cleanExplicit) return cleanExplicit;
  const cleanTarget = String(rawTargetLabel || '').trim();
  if (cleanTarget && !/^(?:bước\s*\d|ngân\s*hàng|đóng\s*gói|kho\s*đề)/i.test(cleanTarget)) {
    return cleanTarget;
  }
  return undefined;
}

function dispatchWorkflowUpdate(workflowName: string, steps: WorkflowLiveStep[]): void {
  const currentRunning = steps.find((s) => s.status === 'running');
  const currentFailed = steps.find((s) => s.status === 'failed');
  const allDone = steps.length > 0 && steps.every((s) => s.status === 'done');
  const anyFailed = steps.some((s) => s.status === 'failed');
  const completedCount = steps.filter((s) => s.status === 'done').length;
  const status: 'running' | 'completed' | 'failed' | 'aborted' = allDone
    ? 'completed'
    : anyFailed
    ? 'failed'
    : 'running';

  window.dispatchEvent(
    new CustomEvent('quanta:workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription: currentRunning
          ? currentRunning.label
          : anyFailed
          ? currentFailed?.label || 'Thao tác gặp lỗi.'
          : allDone
          ? 'Đã hoàn tất toàn bộ các bước!'
          : 'Đang xử lý...',
        status,
        steps: steps.map((s, idx) => ({ index: idx + 1, label: s.label, status: s.status })),
      },
    })
  );
}

function dispatchAbortedWorkflowUpdate(
  workflowName: string,
  steps: WorkflowLiveStep[],
  reason = 'Đã dừng theo yêu cầu.'
): void {
  const completedCount = steps.filter((s) => s.status === 'done').length;
  window.dispatchEvent(
    new CustomEvent('quanta:workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription: reason,
        status: 'aborted' as const,
        steps: steps.map((s, idx) => ({
          index: idx + 1,
          label: s.label,
          status: s.status === 'running' ? ('failed' as const) : s.status,
        })),
      },
    })
  );
}

interface SingleActionContext {
  text: string;
  replyContent: string;
  activeScreen: ScreenId;
  onScreenChange: (nextScreen: ScreenId) => void;
  chatHistory: Array<{ sender?: string; text?: string; role?: string; content?: string }>;
  onNavigate?: (screen: ScreenId) => void;
  isVisual: boolean;
  isMultiStep: boolean;
  isFirstStepInChain?: boolean;
  onProgress?: (label: string) => void;
  onError?: (err: string) => void;
}

/**
 * Tự động đóng các Popup / Global Modal đang mở chắn đường (vd: PricingPlansModal, PaymentQRModal, ProfileModal, popup cục bộ)
 * TRỪ KHI action hiện tại chủ ý thao tác lên phần tử nằm bên trong chính modal đó hoặc đang mở modal đó.
 */
async function dismissBlockingModalsIfNeeded(
  actionType: string,
  resolvedTarget: string,
  targetScreen?: ScreenId
): Promise<void> {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (actionType === 'wait_for' || actionType === 'open_pricing' || actionType === 'open_billing' || actionType === 'open_profile') {
    return;
  }

  // Kiểm tra xem target có nằm trong một modal/dialog đang mở hoặc thuộc zone modal không
  if (resolvedTarget) {
    const def = QuantaTreeRunner.getElementDef(resolvedTarget);
    if (def && /(?:modal|dialog|popup)/i.test(def.zone || '')) {
      return;
    }
    try {
      const escaped = typeof CSS !== 'undefined' && CSS.escape ? CSS.escape(resolvedTarget) : resolvedTarget;
      const directEl =
        document.querySelector<HTMLElement>(`[data-testid="${escaped}"]`) ||
        (resolvedTarget.startsWith('[') || resolvedTarget.startsWith('#') || resolvedTarget.startsWith('.')
          ? document.querySelector<HTMLElement>(resolvedTarget)
          : null);
      if (directEl && QuantaDOMOperator.isVisible(directEl)) {
        const insideModal = directEl.closest('[role="dialog"], [aria-modal="true"], .fixed.inset-0');
        if (insideModal && !insideModal.closest('[data-quanta-copilot-panel="true"]')) {
          return;
        }
      }
    } catch {
      // Bỏ qua selector không hợp lệ
    }
  }

  const findBlockingOverlays = (): HTMLElement[] => {
    const candidates = Array.from(
      document.querySelectorAll<HTMLElement>('[role="dialog"], [aria-modal="true"], div.fixed.inset-0')
    );
    return candidates.filter((el) => {
      if (!QuantaDOMOperator.isVisible(el)) return false;
      if (el.closest('[data-quanta-copilot-panel="true"]') || el.querySelector('[data-quanta-copilot-panel="true"]')) {
        return false;
      }
      const rect = el.getBoundingClientRect();
      return rect.width >= 260 && rect.height >= 160;
    });
  };

  const hadOverlay = findBlockingOverlays().length > 0;
  window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen } }));

  if (!hadOverlay) return;

  await new Promise((r) => setTimeout(r, 90));
  const remaining = findBlockingOverlays();
  if (remaining.length > 0) {
    for (const overlay of remaining) {
      const closeBtn = overlay.querySelector<HTMLElement>(
        '[data-testid$="-close-btn"], [data-testid*="close"], button[aria-label*="Đóng" i], button[aria-label*="Close" i]'
      );
      if (closeBtn && QuantaDOMOperator.isVisible(closeBtn)) {
        closeBtn.click();
      }
    }
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await new Promise((r) => setTimeout(r, 110));
  }
}

function makeStepReporter(
  workflowTitle: string,
  isMultiStep: boolean,
  ctx: SingleActionContext
) {
  return (steps: WorkflowLiveStep[]) => {
    const failedStep = steps.find((s) => s.status === 'failed');
    if (failedStep?.label) {
      ctx.onError?.(failedStep.label);
    }
    if (isMultiStep) {
      const activeSub =
        steps.find((s) => s.status === 'running') ||
        failedStep ||
        steps[steps.length - 1];
      if (activeSub?.label) ctx.onProgress?.(activeSub.label);
      return;
    }
    dispatchWorkflowUpdate(workflowTitle, steps);
  };
}

async function executeSingleVirtualHandAction(
  act: any,
  ctx: SingleActionContext
): Promise<boolean> {
  if (!act || act.type !== 'virtual_hands' || !act.data) return false;
  const { text, replyContent, activeScreen, onScreenChange, onNavigate, isVisual, isMultiStep, onProgress } = ctx;
  const data = act.data as any;
  const targetScreen = data.targetScreen as ScreenId | undefined;
  const actionType = data.actionType;
  const payload = data.payload || {};
  const preResolvedTarget = String(
    data.selector || data.targetName || payload.elementId || payload.label || payload.targetName || payload.selector || ''
  );

  const shouldDismissModals =
    ctx.isFirstStepInChain !== false ||
    actionType === 'navigate' ||
    Boolean(targetScreen && targetScreen !== activeScreen);

  if (shouldDismissModals) {
    await dismissBlockingModalsIfNeeded(actionType, preResolvedTarget, targetScreen || activeScreen);
  }

  if (actionType === 'unfriend') {
    const extractedTarget = /(?:xóa kết bạn|hủy kết bạn|xóa kêt bạn|hủy kêt bạn|xóa bạn|hủy kb|xóa kb)\s+(?:với\s+|của\s+|cho\s+|cùng\s+)?(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+|em\s+|ông\s+|bà\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text)?.[1];
    const targetName = cleanTargetName(data.selector || data.targetName || payload.targetName || payload.name || payload.label || payload.selector || extractedTarget || text);
    const targetId = payload.targetId || data.targetId || undefined;

    if (targetScreen && targetScreen !== activeScreen) {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: targetScreen } });
      onScreenChange(targetScreen);
    } else if (activeScreen !== 'qgroup') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
      onScreenChange('qgroup');
    }
    return await QuantaWorkflowRegistry.executeUnfriend(
      targetName,
      makeStepReporter('Bàn tay ảo: Hủy kết bạn Q-Group', isMultiStep, ctx),
      targetId
    );
  }

  if (actionType === 'post_forum') {
    const rawTitle = payload.title || 'Chia sẻ phương pháp học thuật & Khảo thí';
    const title = String(rawTitle).replace(/!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$/g, '').trim() || 'Chia sẻ phương pháp học thuật';
    let content = payload.content || text;
    if (!payload.content && replyContent && replyContent.length > 50) {
      content = replyContent.replace(/```[\s\S]*?```/g, '').trim();
    }
    content = String(content || '').replace(/!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$/g, '').trim();
    const rawImageUrl = String(payload.imageUrl || payload.image_url || '').trim();
    const imageUrl = rawImageUrl && !rawImageUrl.includes('$IMAGE_') ? rawImageUrl : undefined;
    if (targetScreen && targetScreen !== activeScreen) {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: targetScreen } });
      onScreenChange(targetScreen);
    } else if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaWorkflowRegistry.executeForumPost(
      { title, content, imageUrl },
      makeStepReporter('Bàn tay ảo: Đăng bài Diễn đàn', isMultiStep, ctx)
    );
  }

  if (actionType === 'edit_post') {
    const postId = payload.postId || payload.targetId || data.targetId || undefined;
    let postTitle = (payload.postTitle || data.targetName || '').trim();
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(postTitle)) {
      postTitle = '';
    }
    const mode: 'replace' | 'append' = payload.mode === 'replace' ? 'replace' : 'append';
    const content = payload.content || payload.text || '';

    if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaForumWorkflows.executeEditPost(
      { postId, postTitle, title: payload.title, content, mode },
      makeStepReporter('Bàn tay ảo: Chỉnh sửa bài Diễn đàn', isMultiStep, ctx)
    );
  }

  if (actionType === 'like_comment_post') {
    const postId = payload.postId || payload.targetId || data.targetId || undefined;
    let postTitle = (payload.postTitle || data.targetName || '').trim();
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(postTitle)) {
      postTitle = '';
    }
    const commentText = payload.commentText || payload.content || payload.text || '';

    if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaForumWorkflows.executeLikeAndComment(
      { postId, postTitle, doLike: true, commentText },
      makeStepReporter('Bàn tay ảo: Tương tác Diễn đàn', isMultiStep, ctx)
    );
  }

  if (actionType === 'delete_forum_comment') {
    const postId = payload.postId || payload.targetId || data.targetId || undefined;
    let postTitle = (payload.postTitle || data.targetName || '').trim();
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(postTitle)) {
      postTitle = '';
    }
    const commentId = payload.commentId || undefined;

    if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaForumWorkflows.executeDeleteComment(
      { postId, postTitle, commentId, userEmail: payload.userEmail || payload.targetEmail },
      makeStepReporter('Bàn tay ảo: Xóa bình luận Diễn đàn', isMultiStep, ctx)
    );
  }

  if (actionType === 'share_post') {
    const postId = payload.postId || payload.targetId || data.targetId || undefined;
    let postTitle = (payload.postTitle || payload.title || '').trim();
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(postTitle)) {
      postTitle = '';
    }
    const recipientId = payload.recipientId || undefined;
    const recipientName = cleanTargetName(payload.recipientName || payload.targetName || data.targetName || '');
    const recipientEmail = payload.recipientEmail || payload.targetEmail || undefined;

    if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaForumWorkflows.executeSharePost(
      { postId, postTitle, recipientId, recipientName, recipientEmail, note: payload.note || payload.text },
      makeStepReporter('Bàn tay ảo: Chia sẻ bài viết', isMultiStep, ctx)
    );
  }

  if (actionType === 'delete_post') {
    const postId = payload.postId || payload.targetId || data.targetId || undefined;
    let postTitle = (data.selector || data.targetName || payload.postTitle || payload.title || payload.label || payload.targetName || payload.selector || '').trim();
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(postTitle)) {
      postTitle = '';
    }
    if (targetScreen && targetScreen !== activeScreen) {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: targetScreen } });
      onScreenChange(targetScreen);
    } else if (activeScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      onScreenChange('forum');
    }
    return await QuantaWorkflowRegistry.executeDeletePost(
      postTitle,
      makeStepReporter('Bàn tay ảo: Xóa bài Diễn đàn', isMultiStep, ctx),
      postId
    );
  }

  if (actionType === 'call_huddle' || actionType === 'record_voice') {
    const isVoice = actionType === 'record_voice';
    const extractedTarget = (
      isVoice
        ? /(?:ghi\s*âm|thu\s*âm|tin\s*nhắn\s*thoại|voice(?:\s*note)?)\s+(?:vào\s+|cho\s+|trong\s+|ở\s+)?(?:nhóm\s+|group\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text)?.[1]
        : /(?:gọi cho|gọi điện cho|huddle với|gọi huddle cho|huddle cho)\s+(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text)?.[1]
    );
    const targetName = cleanTargetName(data.selector || data.targetName || payload.targetName || payload.groupName || payload.name || payload.label || payload.selector || extractedTarget || text);
    const targetId = payload.targetId || data.targetId || undefined;
    if (targetScreen && targetScreen !== activeScreen) {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: targetScreen } });
      onScreenChange(targetScreen);
    }
    const ok = isVoice
      ? await QuantaWorkflowRegistry.executeRecordVoice(
          targetName,
          makeStepReporter('Bàn tay ảo: Ghi âm tin nhắn thoại Q-Group', isMultiStep, ctx),
          targetId
        )
      : await QuantaWorkflowRegistry.executeHuddleCall(
          targetName,
          makeStepReporter('Bàn tay ảo: Gọi Huddle Q-Group', isMultiStep, ctx),
          targetId
        );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'open_profile') {
    const wantSecurity =
      payload.tab === 'security' ||
      /(?:mật\s*khẩu|đổi\s*mk|bảo\s*mật)/i.test(text);
    return await QuantaForumWorkflows.executeOpenProfile(
      makeStepReporter(
        wantSecurity ? 'Bàn tay ảo: Mở Hồ sơ & Bảo mật' : 'Bàn tay ảo: Mở Hồ sơ & Đổi Avatar',
        isMultiStep,
        ctx
      ),
      { tab: wantSecurity ? 'security' : 'profile' }
    );
  }

  if (actionType === 'open_billing') {
    return await QuantaSupportBillingWorkflows.executeOpenBilling(
      makeStepReporter('Bàn tay ảo: Mở Gói cước & Lịch sử thanh toán', isMultiStep, ctx)
    );
  }

  if (actionType === 'open_pricing') {
    return await QuantaSupportBillingWorkflows.executeOpenPricing(
      { planCode: payload.planCode || data.planCode },
      makeStepReporter('Bàn tay ảo: Mở Bảng giá nâng cấp gói', isMultiStep, ctx)
    );
  }

  if (actionType === 'open_support_tab') {
    const ok = await QuantaSupportBillingWorkflows.executeSupportTab(
      {
        tab: payload.tab || data.tab,
        text: payload.text || data.text,
        title: payload.title || data.title,
        description: payload.description || data.description,
      },
      makeStepReporter('Bàn tay ảo: Trung tâm Hỗ trợ kỹ thuật', isMultiStep, ctx)
    );
    if (ok) onScreenChange('support');
    return ok;
  }

  if (actionType === 'send_qgroup_message') {
    const ok = await QuantaLecturerWorkflows.executeSendQGroupMessage(
      {
        targetId: payload.targetId || data.targetId,
        targetEmail: payload.targetEmail || data.targetEmail,
        targetName: payload.targetName || data.targetName || data.target,
        message: payload.message || payload.text || payload.content || data.message || text,
      },
      makeStepReporter('Bàn tay ảo: Nhắn tin Q-Group', isMultiStep, ctx)
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'send_qgroup_exam') {
    const ok = await QuantaLecturerWorkflows.executeSendQGroupExam(
      {
        targetId: payload.targetId || data.targetId,
        targetEmail: payload.targetEmail || data.targetEmail,
        targetName: payload.targetName || data.targetName || data.target,
        examId: payload.examId || data.examId,
        examTitle: payload.examTitle || data.examTitle,
        examSubject: payload.examSubject,
        format: payload.format,
        questions: payload.questions,
        message: payload.message || payload.text || payload.content,
      },
      makeStepReporter('Bàn tay ảo: Gửi tệp đề thi sang Q-Group', isMultiStep, ctx)
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'send_friend_request') {
    const ok = await QuantaLecturerWorkflows.executeSendFriendRequest(
      { targetEmail: payload.targetEmail || data.targetEmail, targetName: payload.targetName || data.targetName },
      makeStepReporter('Bàn tay ảo: Gửi lời mời kết bạn', isMultiStep, ctx)
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'respond_friend_request') {
    const ok = await QuantaLecturerWorkflows.executeRespondFriendRequest(
      {
        decision: payload.decision || data.decision,
        requestId: payload.requestId || data.requestId,
        senderEmail: payload.senderEmail || data.senderEmail,
        senderName: payload.senderName || data.senderName,
      },
      makeStepReporter('Bàn tay ảo: Phản hồi lời mời Q-Group', isMultiStep, ctx)
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'create_qgroup') {
    const ok = await QuantaLecturerWorkflows.executeCreateQGroup(
      {
        groupName: payload.groupName || data.targetName || 'Nhóm học thuật mới',
        department: payload.department,
        description: payload.description,
      },
      makeStepReporter('Bàn tay ảo: Tạo nhóm Q-Group', isMultiStep, ctx)
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'open_document_preview' || actionType === 'delete_document') {
    const ok = await QuantaLecturerWorkflows.executeTextbookAction(
      actionType === 'delete_document' ? 'delete' : 'preview',
      { documentId: payload.documentId || data.documentId, documentName: payload.documentName || data.targetName },
      makeStepReporter(
        actionType === 'delete_document' ? 'Bàn tay ảo: Xóa giáo trình' : 'Bàn tay ảo: Xem chi tiết giáo trình',
        isMultiStep,
        ctx
      )
    );
    if (ok) onScreenChange('upload');
    return ok;
  }

  if (actionType === 'manage_question_bank') {
    const safeExamTitle = resolveSafeBankExamTitle(payload.examTitle, data.targetName);
    const ok = await QuantaLecturerWorkflows.executeQuestionBankAction(
      {
        bankAction: payload.bankAction || data.bankAction,
        examId: payload.examId || data.examId,
        examTitle: safeExamTitle,
        format: payload.format,
        keyword: payload.keyword || data.keyword,
      },
      makeStepReporter('Bàn tay ảo: Ngân hàng Đề thi', isMultiStep, ctx)
    );
    if (ok) onScreenChange('bank');
    return ok;
  }

  if (actionType === 'review_workspace_action') {
    const reviewAction = payload.reviewAction || data.reviewAction;
    const ok = await QuantaLecturerWorkflows.executeReviewAction(
      {
        reviewAction,
        questionId: payload.questionId || data.questionId,
        questionIndex: payload.questionIndex ?? data.questionIndex,
        note: payload.note || data.note,
      },
      makeStepReporter('Bàn tay ảo: Duyệt câu hỏi Bước 3', isMultiStep, ctx)
    );
    if (ok) {
      onScreenChange(String(reviewAction || '').toLowerCase() === 'proceed_to_bank' ? 'bank' : 'review');
    }
    return ok;
  }

  if (actionType === 'toggle_particles') {
    const wantEnabled = typeof payload.enabled === 'boolean' ? payload.enabled : !/(?:tắt|ẩn|dừng)/i.test(text);
    const btn = document.querySelector<HTMLButtonElement>('[data-testid="topheader-particle-toggle-btn"]');
    const label = wantEnabled ? 'Bật hiệu ứng hạt nền' : 'Tắt hiệu ứng hạt nền';
    const steps: WorkflowLiveStep[] = [{ id: '1', label, status: 'running' }];
    if (!isMultiStep) dispatchWorkflowUpdate(`Bàn tay ảo: ${label}`, [...steps]);
    if (btn && QuantaDOMOperator.isVisible(btn)) {
      const isCurrentlyOn = (btn.getAttribute('title') || '').includes('tắt');
      if (isCurrentlyOn !== wantEnabled) {
        await QuantaDOMOperator.click(btn);
      }
    } else if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quanta:set-particles', { detail: { enabled: wantEnabled } }));
    }
    steps[0].status = 'done';
    if (!isMultiStep) dispatchWorkflowUpdate(`Bàn tay ảo: ${label}`, [...steps]);
    return true;
  }

  if (actionType === 'navigate') {
    const dest = (targetScreen || payload.targetScreen || 'dashboard') as ScreenId;
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Điều hướng tới màn hình "${dest}"`, status: 'running' },
    ];
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Điều hướng màn hình', [...steps]);
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen: dest } }));
    }
    const navOk = await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: dest } });
    if (!navOk && onNavigate) {
      onNavigate(dest);
    }
    const succeeded = navOk || !!onNavigate;
    if (succeeded) onScreenChange(dest);
    steps[0].status = succeeded ? 'done' : 'failed';
    if (!succeeded) ctx.onError?.(`Không thể điều hướng tới màn hình "${dest}".`);
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Điều hướng màn hình', [...steps]);
    return succeeded;
  }

  if (actionType === 'exam_generation') {
    if (activeScreen !== 'generate' || !document.querySelector('[data-testid="generate-exam-start-btn"], [data-testid="aigen-config-choose-library-btn"], [data-testid="aigen-config-add-book-banner-btn"]')) {
      const navOk = await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'generate' } });
      if (!navOk && onNavigate) onNavigate('generate');
      onScreenChange('generate');
      await QuantaDOMOperator.waitForElement(
        '[data-testid="generate-exam-start-btn"], [data-testid="aigen-config-choose-library-btn"], [data-testid="aigen-config-add-book-banner-btn"]',
        { timeoutMs: 5000 }
      );
    }
    const rawTargetName = String(data.targetName || payload.targetName || '').trim();
    const resolvedBookName =
      payload.bookName ||
      (rawTargetName && !/^(?:generate-exam-start-btn|aigen-|bước\s*2)/i.test(rawTargetName) ? rawTargetName : undefined);
    const resolvedCount = Number(payload.questionCount ?? payload.count ?? payload.numQuestions ?? 0) || undefined;
    const ok = await QuantaWorkflowRegistry.executeExamGeneration(
      {
        bookName: resolvedBookName,
        chapterTitle: payload.chapterTitle,
        count: resolvedCount,
        bloomRatio: payload.bloomRatio,
        pedagogicalPrompt: payload.pedagogicalPrompt,
      },
      makeStepReporter('Bàn tay ảo: Tạo đề thi Khảo thí', isMultiStep, ctx)
    );
    if (ok) onScreenChange('generate');
    return ok;
  }

  if (actionType === 'leave_group') {
    const extractedGroup = /(?:rời nhóm|rời khỏi nhóm|thoát nhóm|out nhóm)\s*(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?(.*)/i.exec(text)?.[1];
    const groupName = cleanTargetName(data.selector || data.targetName || payload.groupName || payload.name || payload.label || payload.selector || extractedGroup || text);
    const targetId = payload.targetId || data.targetId || undefined;
    const ok = await QuantaWorkflowRegistry.executeLeaveGroup(
      groupName,
      makeStepReporter('Bàn tay ảo: Rời nhóm Q-Group', isMultiStep, ctx),
      targetId
    );
    if (ok) onScreenChange('qgroup');
    return ok;
  }

  if (actionType === 'wait_for') {
    const waitScreen = (payload.waitScreen || data.waitScreen || targetScreen) as ScreenId | undefined;
    const waitZone = payload.waitZone || data.waitZone;
    const selector = payload.selector || data.selector;
    const waitText = payload.text || data.text;
    const timeoutMs = payload.timeoutMs || data.timeoutMs;
    const waitLabel = `Chờ "${waitText || waitZone || waitScreen || selector || 'giao diện'}"`;
    const steps: WorkflowLiveStep[] = [{ id: '1', label: waitLabel, status: 'running' }];
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Chờ trạng thái giao diện', [...steps]);
    const res = await QuantaTreeRunner.waitForTarget({
      waitScreen,
      waitZone,
      selector,
      text: waitText,
      timeoutMs,
      onStatus: (msg) => {
        steps[0].label = msg;
        if (isMultiStep) onProgress?.(msg);
        else dispatchWorkflowUpdate('Bàn tay ảo: Chờ trạng thái giao diện', [...steps]);
      },
    });
    if (res.ok && waitScreen) onScreenChange(waitScreen);
    steps[0].status = res.ok ? 'done' : 'failed';
    if (!res.ok && res.error) {
      steps[0].label = res.error;
      ctx.onError?.(res.error);
    }
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Chờ trạng thái giao diện', [...steps]);
    return res.ok;
  }

  // Các hành động phổ quát dựa trên File Địa Chỉ & DOM (click / type / set_value / select_item)
  if (targetScreen && targetScreen !== activeScreen) {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen } }));
    }
    await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: targetScreen } });
    onNavigate?.(targetScreen);
    onScreenChange(targetScreen);
    if (isVisual) await new Promise((r) => setTimeout(r, 250));
  }

  const resolvedTarget = data.selector || data.targetName || payload.elementId || payload.label || payload.targetName || payload.selector || '';

  if (actionType === 'select_item') {
    const itemTarget = data.selector || payload.selector || payload.elementId || payload.kind || '';
    const matchQuery = payload.itemId || payload.targetId || data.targetId || data.targetName || payload.targetName || payload.label || payload.text || '';
    const label = `Chọn mục "${matchQuery || itemTarget}"`;
    const steps: WorkflowLiveStep[] = [{ id: '1', label, status: 'running' }];
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Chọn mục dữ liệu', [...steps]);
    const res = await QuantaTreeRunner.selectDynamicItem(itemTarget, String(matchQuery), {
      currentScreen: activeScreen,
      onStatus: (msg) => {
        steps[0].label = msg;
        if (isMultiStep) onProgress?.(msg);
        else dispatchWorkflowUpdate('Bàn tay ảo: Chọn mục dữ liệu', [...steps]);
      },
    });
    steps[0].status = res.ok ? 'done' : 'failed';
    if (!res.ok && res.error) {
      steps[0].label = res.error;
      ctx.onError?.(res.error);
    }
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Chọn mục dữ liệu', [...steps]);
    return res.ok;
  }

  if (actionType === 'set_value') {
    const val = payload.value !== undefined ? payload.value : payload.text !== undefined ? payload.text : data.value ?? data.text ?? '';
    const def = resolvedTarget ? QuantaTreeRunner.getElementDef(resolvedTarget) : null;
    if (def) {
      const steps: WorkflowLiveStep[] = [{ id: '1', label: def.label, status: 'running' }];
      if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Thiết lập giá trị', [...steps]);
      const res = await QuantaTreeRunner.setAddressValue(resolvedTarget, val, {
        checked: payload.checked,
        onStatus: (msg) => {
          steps[0].label = msg;
          if (isMultiStep) onProgress?.(msg);
          else dispatchWorkflowUpdate('Bàn tay ảo: Thiết lập giá trị', [...steps]);
        },
      });
      steps[0].status = res.ok ? 'done' : 'failed';
      if (!res.ok && res.error) {
        steps[0].label = res.error;
        ctx.onError?.(res.error);
      }
      if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Thiết lập giá trị', [...steps]);
      return res.ok;
    }
    if (resolvedTarget) {
      return await quantaUIDispatcher.dispatch({
        type: 'DOM_TYPE',
        payload: { label: resolvedTarget, text: String(val ?? '') },
      });
    }
    return false;
  }

  if (resolvedTarget && QuantaTreeRunner.getElementDef(resolvedTarget)) {
    const def = QuantaTreeRunner.getElementDef(resolvedTarget)!;
    const steps: WorkflowLiveStep[] = [{ id: '1', label: def.label, status: 'running' }];
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Thao tác theo Địa chỉ', [...steps]);
    const treeRes =
      actionType === 'type'
        ? await QuantaTreeRunner.typeAddress(resolvedTarget, payload.text || data.text || '', {
            mode: payload.mode === 'append' ? 'append' : undefined,
            onStatus: (msg) => {
              steps[0].label = msg;
              if (isMultiStep) onProgress?.(msg);
              else dispatchWorkflowUpdate('Bàn tay ảo: Thao tác theo Địa chỉ', [...steps]);
            },
          })
        : await QuantaTreeRunner.clickAddress(resolvedTarget, {
            onStatus: (msg) => {
              steps[0].label = msg;
              if (isMultiStep) onProgress?.(msg);
              else dispatchWorkflowUpdate('Bàn tay ảo: Thao tác theo Địa chỉ', [...steps]);
            },
          });
    steps[0].status = treeRes.ok ? 'done' : 'failed';
    if (!treeRes.ok && treeRes.error) {
      steps[0].label = treeRes.error;
      ctx.onError?.(treeRes.error);
    }
    if (!isMultiStep) dispatchWorkflowUpdate('Bàn tay ảo: Thao tác theo Địa chỉ', [...steps]);
    return treeRes.ok;
  }

  if (actionType === 'click' && resolvedTarget) {
    return await quantaUIDispatcher.dispatch({ type: 'DOM_CLICK', payload: { label: resolvedTarget } });
  }
  if (actionType === 'type' && resolvedTarget) {
    return await quantaUIDispatcher.dispatch({
      type: 'DOM_TYPE',
      payload: { label: resolvedTarget, text: payload.text || data.text || '' },
    });
  }

  return false;
}

export async function executeVirtualHandActions({
  userText,
  replyContent = '',
  currentScreen,
  structuredActions = [],
  chatHistory = [],
  onNavigate,
}: DriverExecutionParams): Promise<boolean> {
  const text = (userText || '').trim();
  const lower = text.toLowerCase();

  const isVisual = QuantaDOMOperator.isVisualMode();

  // 0. Xử lý tuần tự toàn bộ chuỗi Structured Actions phát ra từ Backend (execute_virtual_hands 1..N)
  const virtualHandsActs = (structuredActions || []).filter((a) => a && a.type === 'virtual_hands' && a.data);
  if (virtualHandsActs.length > 0) {
    const taskId = quantaRecoveryBus.beginTask(text);
    let activeScreen: ScreenId = currentScreen;
    const isMulti = virtualHandsActs.length > 1;
    const outerSteps: WorkflowLiveStep[] = virtualHandsActs.map((act, idx) => {
      const d = (act.data || {}) as any;
      const p = d.payload || {};
      const target = p.targetName || d.targetName || p.label || d.selector || d.targetScreen || '';
      const friendlyMap: Record<string, string> = {
        navigate: `Điều hướng tới ${d.targetScreen || target}`,
        click: `Bấm ${target}`,
        type: `Nhập vào ${target}`,
        set_value: `Đặt giá trị ${target}`,
        select_item: `Chọn mục ${p.itemId || target}`,
        wait_for: `Chờ ${p.text || p.waitZone || p.waitScreen || d.selector || 'giao diện'}`,
        exam_generation: `Cấu hình & sinh đề thi${p.bookName ? ` (${p.bookName})` : ''}`,
        review_workspace_action: `Duyệt câu hỏi Bước 3 & chuyển Xuất đề`,
        manage_question_bank: `Thao tác Bước 4 (${p.bankAction === 'export' ? `Xuất đề ${(p.format || 'docx').toUpperCase()}` : p.bankAction || 'Ngân hàng Đề'})`,
        send_qgroup_message: `Nhắn tin tới ${p.targetName || target || 'Q-Group'}`,
        toggle_particles: `Hiệu ứng hạt nền`,
      };
      return {
        id: String(idx + 1),
        label: friendlyMap[d.actionType] || `${d.actionType}${target ? `: ${target}` : ''}`,
        status: idx === 0 ? 'running' : 'pending',
      };
    });

    if (isMulti) {
      dispatchWorkflowUpdate('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
    }

    let failedCount = 0;
    try {
      for (let i = 0; i < virtualHandsActs.length; i++) {
        if (quantaRecoveryBus.isAborted()) {
          failedCount += 1;
          dispatchAbortedWorkflowUpdate(
            isMulti ? 'Bàn tay ảo: Chuỗi hành động đa bước' : 'Bàn tay ảo: Thao tác hiện tại',
            isMulti
              ? outerSteps
              : [{ id: '1', label: outerSteps[i]?.label || 'Đã dừng theo yêu cầu.', status: 'failed' }]
          );
          break;
        }
        if (isMulti) {
          outerSteps[i].status = 'running';
          dispatchWorkflowUpdate('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
        }

        let stepError = '';
        const ok = await executeSingleVirtualHandAction(virtualHandsActs[i], {
          text,
          replyContent,
          activeScreen,
          onScreenChange: (next) => {
            activeScreen = next;
          },
          chatHistory,
          onNavigate,
          isVisual,
          isMultiStep: isMulti,
          isFirstStepInChain: i === 0,
          onProgress: isMulti
            ? (msg) => {
                outerSteps[i].label = msg;
                dispatchWorkflowUpdate('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
              }
            : undefined,
          onError: (err) => {
            stepError = err;
          },
        });

        if (isMulti) {
          outerSteps[i].status = ok ? 'done' : 'failed';
          if (ok && i + 1 < outerSteps.length) {
            outerSteps[i + 1].status = 'running';
          }
          dispatchWorkflowUpdate('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
        }

        if (!ok) {
          const isUserLeftScreen = stepError.startsWith('__USER_LEFT_SCREEN__:');
          if (isUserLeftScreen) {
            const cleanReason = stepError.replace('__USER_LEFT_SCREEN__:', '').trim();
            if (isMulti) {
              outerSteps[i].status = 'failed';
              outerSteps[i].label = cleanReason;
              dispatchAbortedWorkflowUpdate('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
            }
            failedCount += 1;
            break;
          }
          failedCount += 1;
          const actType = (virtualHandsActs[i]?.data as any)?.actionType;
          const latestInc = quantaRecoveryBus.getLatestIncident();
          const alreadyReportedApiRecently =
            actType === 'wait_for' &&
            latestInc &&
            (latestInc.source === 'exam_generation' || latestInc.source === 'textbook_upload' || latestInc.source === 'api_error') &&
            latestInc.timestamp &&
            Date.now() - latestInc.timestamp < 2500;

          if (!quantaRecoveryBus.isAborted() && !alreadyReportedApiRecently) {
            quantaRecoveryBus.reportIncident({
              source: actType === 'wait_for' ? 'wait_for' : 'virtual_hands',
              operationLabel: outerSteps[i].label,
              errorMessage:
                stepError || `Bước "${outerSteps[i].label}" không thực hiện được trên màn hình ${activeScreen}.`,
              screen: activeScreen,
              failedStep: outerSteps[i].label,
              remainingSteps: outerSteps.slice(i + 1).map((s) => s.label),
              originalGoal: text,
            });
          }
          // Bán theo dõi: dừng chuỗi tại bước lỗi thay vì bấm mù sang các bước sau
          break;
        }

        if (i + 1 < virtualHandsActs.length) {
          await new Promise((r) => setTimeout(r, isVisual ? 300 : 100));
        }
      }
    } finally {
      quantaRecoveryBus.endTask(taskId);
    }

    return failedCount === 0;
  }

  if (!/(?:mở|xem)\s*(?:gói|bảng giá|nâng cấp|thanh toán|hồ sơ|profile)/i.test(lower)) {
    await dismissBlockingModalsIfNeeded('fallback_macro', '', currentScreen);
  }

  // A. Kịch bản Macro 1: HỦY KẾT BẠN (Unfriend Macro)
  const unfriendMatch = /(?:xóa kết bạn|hủy kết bạn|xóa kêt bạn|hủy kêt bạn|xóa bạn|hủy kb|xóa kb)\s+(?:với\s+|của\s+|cho\s+|cùng\s+)?(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+|em\s+|ông\s+|bà\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text);
  if (unfriendMatch) {
    const targetName = cleanTargetName(unfriendMatch[1]);
    if (currentScreen !== 'qgroup') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
      await new Promise((r) => setTimeout(r, 400));
    }
    return await QuantaWorkflowRegistry.executeUnfriend(targetName, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Hủy kết bạn Q-Group', steps)
    );
  }

  // B. Kịch bản Macro 2: GỌI ĐIỆN / HUDDLE Q-GROUP
  const callMatch = /(?:gọi cho|gọi điện cho|huddle với|gọi huddle cho)\s+(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text);
  if (callMatch) {
    const targetName = cleanTargetName(callMatch[1]);
    if (currentScreen !== 'qgroup') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
      await new Promise((r) => setTimeout(r, 400));
    }
    return await QuantaWorkflowRegistry.executeHuddleCall(targetName, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Gọi Huddle Q-Group', steps)
    );
  }

  // C. Kịch bản Macro 3: ĐĂNG BÀI DIỄN ĐÀN (Forum Post Macro)
  if (/(đăng lên diễn đàn|đăng bài|viết bài.*?đăng|ok,?\s*đăng đi|đăng đi)/i.test(lower)) {
    const titleMatch = /tiêu đề[:\s]+["'“]?([^"'”\n]+)/i.exec(text);
    let title = titleMatch ? titleMatch[1].trim() : '';
    let content = text;

    if (!content || content.length < 20 || /^(đăng|đăng bài|đăng lên diễn đàn|ok,?\s*đăng đi|đăng đi)$/i.test(content.trim())) {
      if (replyContent && replyContent.length > 30 && !/(tôi sẽ đăng|đang đăng|bắt đầu đăng|tiến hành đăng)/i.test(replyContent)) {
        content = replyContent.replace(/```[\s\S]*?```/g, '').trim();
      } else if (chatHistory && chatHistory.length > 0) {
        // Tìm tin nhắn gần nhất của bot chứa nội dung bài viết/thơ/học thuật
        for (let i = chatHistory.length - 1; i >= 0; i--) {
          const msg = chatHistory[i];
          const isBot = msg.sender === 'bot' || msg.sender === 'quanta' || msg.role === 'assistant';
          const msgText = (msg.text || msg.content || '').replace(/```[\s\S]*?```/g, '').trim();
          if (isBot && msgText.length > 20) {
            content = msgText;
            break;
          }
        }
      }
    }

    if (!title) {
      const firstLine = content.split('\n').find((l) => l.trim().length > 3)?.trim() || '';
      if (firstLine && firstLine.length < 60) {
        title = firstLine.replace(/^[#*-\s]+/, '');
      } else {
        title = 'Chia sẻ phương pháp học thuật & Khảo thí';
      }
    }

    if (currentScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      await new Promise((r) => setTimeout(r, 400));
    }

    return await QuantaWorkflowRegistry.executeForumPost({ title, content }, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Đăng bài Diễn đàn', steps)
    );
  }

  // C2. Kịch bản Macro 3B: XÓA BÀI VIẾT DIỄN ĐÀN (Delete Post Macro)
  const deletePostMatch = /(?:xóa bài|xóa chủ đề|gỡ bài|delete post)(?:\s+(?:vừa đăng|mới đăng|này|kia|có tiêu đề|với tiêu đề|về)?\s*(.*))?/i.exec(text);
  if (deletePostMatch) {
    let rawTarget = deletePostMatch[1] ? cleanTargetName(deletePostMatch[1]) : '';
    if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(rawTarget)) {
      rawTarget = '';
    }
    if (currentScreen !== 'forum') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' } });
      await new Promise((r) => setTimeout(r, 400));
    }
    return await QuantaWorkflowRegistry.executeDeletePost(rawTarget, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Xóa bài Diễn đàn', steps)
    );
  }

  // D. Kịch bản Macro 4: KÍCH HOẠT SINH ĐỀ AI (Exam Generation Macro)
  if (/(bắt đầu sinh đề|ấn sinh đề|bấm sinh đề|kích hoạt sinh đề|sinh cho anh|sinh \d+ câu hỏi|ra \d+ câu hỏi|tạo cho anh \d+ câu hỏi)/i.test(lower)) {
    return await QuantaWorkflowRegistry.executeExamGeneration({}, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Tạo đề thi Khảo thí', steps)
    );
  }

  // E. Kịch bản Macro 5: RỜI KHỎI NHÓM Q-GROUP (Leave Group Macro)
  const leaveGroupMatch = /(?:rời nhóm|rời khỏi nhóm|thoát nhóm|out nhóm)\s*(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?(.*)/i.exec(text);
  if (leaveGroupMatch) {
    const rawTarget = leaveGroupMatch[1] ? cleanTargetName(leaveGroupMatch[1]) : '';
    return await QuantaWorkflowRegistry.executeLeaveGroup(rawTarget, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Rời nhóm Q-Group', steps)
    );
  }

  const sequence: QuantaUIAction[] = [];

  // 1. Phân tích lệnh bấm nút trực tiếp bất kỳ trên màn hình (Universal DOM Click)
  // Ví dụ: "bấm nút Lưu", "ấn nút Xác nhận", "click vào Xuất Word", "bấm Tạo bài viết"
  const clickMatch = /(?:bấm nút|ấn nút|click vào|nhấn nút|bấm vào nút|chọn nút)\s+["'“]?([^"'”\n,.]+)/i.exec(text);
  if (clickMatch) {
    const btnLabel = clickMatch[1].trim();
    if (btnLabel.length > 1) {
      sequence.push({
        type: 'DOM_CLICK',
        payload: { label: btnLabel },
        label: `Bấm nút "${btnLabel}"`,
      });
    }
  }

  // 2. Phân tích lệnh điền dữ liệu vào form (Universal DOM Type)
  // Ví dụ: "điền vào ô Tiêu đề là Đề thi Giữa kỳ", "nhập vào ô Ghi chú: Chú ý công thức"
  const typeMatch = /(?:điền vào ô|nhập vào ô|gõ vào ô)\s+["'“]?([^"'”\n,:]+)["'”]?\s+(?:là|nội dung là|:)\s+["'“]?([^"'”\n]+)/i.exec(text);
  if (typeMatch) {
    const inputLabel = typeMatch[1].trim();
    const inputValue = typeMatch[2].trim();
    sequence.push({
      type: 'DOM_TYPE',
      payload: { label: inputLabel, text: inputValue },
      label: `Điền vào ô "${inputLabel}"`,
    });
  }

  // 3. Phân tích điều hướng Bước (Step 1 -> 4) hoặc Màn hình
  if (/(bước 1|step 1|tải giáo trình|upload sách|upload tài liệu)/i.test(lower)) {
    if (currentScreen !== 'upload') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 1 }, label: 'Chuyển sang Bước 1 (Tải giáo trình)' });
    }
  } else if (/(bước 2|step 2|sang sinh đề|vào sinh đề|cấu hình ma trận)/i.test(lower)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Chuyển sang Bước 2 (Cấu hình Bloom)' });
    }
  } else if (/(bước 3|step 3|kiểm duyệt|duyệt câu hỏi|workspace duyệt)/i.test(lower)) {
    if (currentScreen !== 'review') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 3 }, label: 'Chuyển sang Bước 3 (Không gian duyệt đề)' });
    }
  } else if (/(bước 4|step 4|ngân hàng đề|kho đề|xuất bản đề)/i.test(lower)) {
    if (currentScreen !== 'bank') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 4 }, label: 'Chuyển sang Bước 4 (Ngân hàng đề)' });
    }
  } else if (/(vào q-group|sang qgroup|nhóm học thuật|mở nhóm)/i.test(lower)) {
    if (currentScreen !== 'qgroup') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' }, label: 'Mở nhóm học thuật Q-Group' });
    }
  } else if (/(vào diễn đàn|sang forum|mở diễn đàn)/i.test(lower)) {
    if (currentScreen !== 'forum') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' }, label: 'Mở Diễn đàn trao đổi' });
    }
  }

  // 6. Phân tích điều khiển ma trận Bloom
  const bloomMatch = /(?:ma trận|bloom)[\s:]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)/i.exec(text);
  if (bloomMatch) {
    const nb = parseInt(bloomMatch[1], 10);
    const th = parseInt(bloomMatch[2], 10);
    const vd = parseInt(bloomMatch[3], 10);
    const pt = parseInt(bloomMatch[4], 10);
    if (!isNaN(nb) && !isNaN(th) && !isNaN(vd) && !isNaN(pt)) {
      if (currentScreen !== 'generate') {
        sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Mở giao diện Cấu hình Bloom' });
      }
      sequence.push({
        type: 'SET_BLOOM_MATRIX',
        payload: { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt },
        label: `Cập nhật ma trận Bloom [${nb} - ${th} - ${vd} - ${pt}]`,
      });
    }
  }

  // 7. Phân tích lệnh kích hoạt Sinh đề
  if (/(bắt đầu sinh đề|ấn sinh đề|bấm sinh đề|kích hoạt sinh đề|sinh đề cho)/i.test(lower)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Mở giao diện Sinh đề AI' });
    }
    sequence.push({
      type: 'TRIGGER_GENERATE',
      payload: {},
      label: 'Kích hoạt nút Bắt đầu sinh đề AI',
    });
  }

  // 8. Phân tích lệnh lọc câu hỏi ở Step 3
  if (/(lọc|chỉ xem|hiển thị các câu)/i.test(lower)) {
    let bloomLevel: BloomLevel | undefined;
    if (/nhận biết/i.test(lower)) bloomLevel = 'Nhận biết';
    else if (/thông hiểu/i.test(lower)) bloomLevel = 'Thông hiểu';
    else if (/vận dụng cao|phân tích/i.test(lower)) bloomLevel = 'Phân tích';
    else if (/vận dụng/i.test(lower)) bloomLevel = 'Vận dụng';

    let status: any = undefined;
    if (/chờ duyệt|pending/i.test(lower)) status = 'pending';
    else if (/đã duyệt|approved/i.test(lower)) status = 'approved';
    else if (/từ chối|rejected/i.test(lower)) status = 'rejected';

    if (bloomLevel || status) {
      if (currentScreen !== 'review') {
        sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 3 }, label: 'Mở Không gian duyệt đề' });
      }
      sequence.push({
        type: 'FILTER_QUESTIONS',
        payload: { bloomLevel, status },
        label: `Lọc câu hỏi: ${bloomLevel || ''} ${status || ''}`,
      });
    }
  }

  // Kích hoạt chuỗi thao tác Bàn tay ảo kèm Live Card minh bạch từng bước
  if (sequence.length > 0) {
    const liveSteps: WorkflowLiveStep[] = sequence.map((s, idx) => ({
      id: String(idx + 1),
      label: s.label || s.type,
      status: idx === 0 ? 'running' : 'pending',
    }));
    dispatchWorkflowUpdate('Bàn tay ảo: Thao tác giao diện', [...liveSteps]);

    for (let i = 0; i < sequence.length; i++) {
      liveSteps[i].status = 'running';
      dispatchWorkflowUpdate('Bàn tay ảo: Thao tác giao diện', [...liveSteps]);
      const ok = await quantaUIDispatcher.dispatch(sequence[i]);
      if (!ok) {
        liveSteps[i].label = `Không tìm thấy hoặc không thể thao tác: ${liveSteps[i].label}`;
        liveSteps[i].status = 'failed';
        dispatchWorkflowUpdate('Bàn tay ảo: Thao tác giao diện', [...liveSteps]);
        return false;
      }
      liveSteps[i].status = 'done';
      if (i + 1 < liveSteps.length) {
        liveSteps[i + 1].status = 'running';
      }
      dispatchWorkflowUpdate('Bàn tay ảo: Thao tác giao diện', [...liveSteps]);
      if (QuantaDOMOperator.isVisualMode() && i + 1 < sequence.length) {
        await new Promise((r) => setTimeout(r, 250));
      }
    }
    return true;
  }

  return false;
}
