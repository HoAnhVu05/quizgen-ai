import { hasCommand } from '../../services/quantaCommandRegistry';
import { isValidScreenId, normalizeVisualSteps } from '../../services/quantaCommands/helpers';
import { ScreenId } from '../../types';

export interface SingleActionContext {
  text: string;
  replyContent: string;
  activeScreen: ScreenId;
  onScreenChange: (nextScreen: ScreenId) => void;
  onNavigate?: (screen: ScreenId) => void;
  isVisual: boolean;
  isMultiStep: boolean;
  isFirstStepInChain?: boolean;
  onProgress?: (label: string) => void;
  onError?: (err: string) => void;
}

export interface MappedCommand {
  commandId: string;
  params: any;
  screen?: ScreenId;
  spotlightTestId?: string;
  label: string;
  title: string;
}

const SKIP_SCREEN_NAV_ACTIONS = new Set([
  'wait_for', 'toggle_particles', 'open_profile', 'get_profile', 'update_profile', 'revoke_sessions',
  'open_pricing', 'open_billing', 'list_plans', 'my_subscription', 'order_history', 'create_order', 'validate_voucher',
  'billing.read', 'billing_read',
]);

const QGROUP_ACTION_MAP: Record<string, string> = {
  unfriend: 'unfriend', send_friend_request: 'add_friend', respond_friend_request: 'respond_friend',
  create_qgroup: 'create_group', join_qgroup: 'join_qgroup', leave_group: 'leave_group',
  invite_member: 'invite_member', clear_messages: 'clear_messages', disband_group: 'disband_group',
};

const FORUM_ACTION_MAP: Record<string, string> = {
  post_forum: 'create', edit_post: 'edit', delete_post: 'delete',
  like_comment_post: 'like_comment', delete_forum_comment: 'delete_comment', share_post: 'share',
};

const ACCOUNT_ACTIONS = new Set(['get_profile', 'update_profile', 'revoke_sessions', 'set_prefs', 'set_preferences']);
const PAYMENT_ACTIONS = new Set(['validate_voucher', 'create_order', 'list_plans', 'my_subscription', 'order_history']);
const BILLING_READ_ACTIONS = new Set(['billing_read', 'billing.read']);
const STUDY_GROUP_ACTIONS = new Set(['study_group_list', 'study_group_manage', 'create_study_group', 'assign_study_exam']);
const OPEN_VIEW_ACTIONS = new Set([
  'open_profile', 'open_billing', 'open_pricing', 'toggle_particles', 'open_textbook_snipper', 'refresh_dashboard', 'navigate',
]);

export function cleanTargetName(rawName: string): string {
  return (rawName || '')
    .replace(/^(?:con|thằng|anh|chị|bạn|em|ông|bà)\s+/i, '')
    .replace(/(?:dc chưa|được chưa|chưa|cho tao|cho tôi|cho mình|hộ anh|hộ em|giúp anh|giúp em|giùm anh|giùm em|dùm anh|dùm em|nhé anh|nhé em|nhé|nha|với|nhanh|ngay|luôn|đi|ạ)$/gi, '')
    .trim();
}

export function cleanPostTitleRef(raw: string): string {
  const s = (raw || '').trim();
  return /^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(s) ? '' : s;
}

export function resolveSafeBankExamTitle(explicitExamTitle?: string, rawTargetLabel?: string): string | undefined {
  const cleanExplicit = String(explicitExamTitle || '').trim();
  if (cleanExplicit) return cleanExplicit;
  const cleanTarget = String(rawTargetLabel || '').trim();
  if (cleanTarget && !/^(?:bước\s*\d|ngân\s*hàng|đóng\s*gói|kho\s*đề)/i.test(cleanTarget)) return cleanTarget;
  return undefined;
}

function buildActionMetaParams(payload: any, data: any) {
  const rawSteps = payload.visualSteps ?? data.visualSteps;
  return {
    deltaPayload: payload.deltaPayload ?? data.deltaPayload,
    visualSteps: rawSteps ? normalizeVisualSteps(rawSteps) : undefined,
    alreadyExecutedByBackend: payload.alreadyExecutedByBackend ?? data.alreadyExecutedByBackend,
  };
}

function mapV3Command(data: any, payload: any, actionType: string): MappedCommand | null {
  const v3 = data.v3Command || {};
  const rawCommandId = String(payload.commandId || data.commandId || v3.command || v3.commandId || '').trim();
  if (!rawCommandId) return null;
  const v3Params = v3.params && typeof v3.params === 'object' ? v3.params : null;
  const mergedPayload = { ...payload };
  delete mergedPayload.commandId;
  delete mergedPayload.command;
  const rawParams = payload.params ?? payload.args ?? data.params ?? (v3Params ? { ...v3Params, ...mergedPayload } : v3);

  const rawVisualSteps = rawParams?.visualSteps ?? payload.visualSteps ?? data.visualSteps ?? v3.visualSteps;
  const normalizedSteps = rawVisualSteps ? normalizeVisualSteps(rawVisualSteps) : undefined;
  const deltaFallback = payload.deltaPayload ?? data.deltaPayload ?? v3.deltaPayload;
  const execFallback = payload.alreadyExecutedByBackend ?? data.alreadyExecutedByBackend ?? v3.alreadyExecutedByBackend;
  const syncFallback = payload.syncDomain ?? data.syncDomain ?? v3.syncDomain;

  const baseParams = rawParams && typeof rawParams === 'object' ? rawParams : {};
  const rawScreenCandidate = String(baseParams?.targetScreen || payload.targetScreen || data.targetScreen || v3.targetScreen || '').trim();
  const enrichedParams = {
    ...baseParams,
    ...(rawScreenCandidate && !baseParams?.targetScreen ? { targetScreen: rawScreenCandidate } : {}),
    ...(normalizedSteps && normalizedSteps.length > 0 ? { visualSteps: normalizedSteps } : {}),
    ...(baseParams?.deltaPayload === undefined && deltaFallback !== undefined ? { deltaPayload: deltaFallback } : {}),
    ...(baseParams?.alreadyExecutedByBackend === undefined && execFallback !== undefined ? { alreadyExecutedByBackend: execFallback } : {}),
    ...(baseParams?.syncDomain === undefined && syncFallback ? { syncDomain: syncFallback } : {}),
  };

  const resolvedActionType = String(enrichedParams?.actionType || enrichedParams?.action || actionType || '').trim();
  const safeScreen = !SKIP_SCREEN_NAV_ACTIONS.has(resolvedActionType) && isValidScreenId(rawScreenCandidate) ? rawScreenCandidate : undefined;
  const isOpenApiSync = (rawCommandId.startsWith('api.') && !hasCommand(rawCommandId)) || resolvedActionType === 'openapi_sync';

  return {
    commandId: isOpenApiSync ? 'openapi.sync' : rawCommandId,
    params: isOpenApiSync
      ? { ...enrichedParams, originalCommandId: rawCommandId, targetScreen: rawScreenCandidate || undefined, alreadyExecutedByBackend: enrichedParams.alreadyExecutedByBackend ?? true }
      : enrichedParams,
    screen: safeScreen,
    spotlightTestId: payload.spotlightTestId || data.spotlightTestId || data.selector || (resolvedActionType === 'toggle_particles' ? 'topheader-particle-toggle-btn' : undefined),
    label: payload.label || data.label || data.intentSummary || rawCommandId,
    title: isOpenApiSync ? 'Bàn tay ảo: Đồng bộ OpenAPI' : 'Bàn tay ảo: Lệnh Quanta v3',
  };
}

function mapQGroupCommand(actionType: string, data: any, payload: any, text: string, targetScreen?: ScreenId): MappedCommand | null {
  if (actionType === 'set_qgroup_mute' || actionType === 'set_qgroup_pin') {
    const isPin = actionType === 'set_qgroup_pin';
    return {
      commandId: 'qgroup.setPreference',
      params: { action: isPin ? 'pin' : 'mute', groupId: payload.groupId || payload.targetId || data.targetId, value: isPin ? payload.pinned ?? payload.value ?? true : payload.muted ?? payload.value ?? true, userEmail: payload.userEmail },
      screen: 'qgroup',
      spotlightTestId: isPin ? 'qgroup-menu-pin-btn' : 'qgroup-header-mute-btn',
      label: data.intentSummary || (isPin ? 'Ghim hội thoại Q-Group' : 'Thiết lập thông báo Q-Group'),
      title: 'Bàn tay ảo: Tùy chọn Q-Group',
    };
  }
  if (actionType === 'send_qgroup_message' || actionType === 'broadcast_qgroup_message' || actionType === 'send_qgroup_exam') {
    const rawAttachments = Array.isArray(payload.attachments) ? payload.attachments : Array.isArray(data.attachments) ? data.attachments : undefined;
    return {
      commandId: 'qgroup.sendMessage',
      params: {
        targetId: payload.targetId || data.targetId, targetEmail: payload.targetEmail || data.targetEmail,
        targetName: payload.targetName || data.targetName || data.target,
        message: payload.message || payload.text || payload.content || data.message || (actionType === 'send_qgroup_message' ? text : ''),
        attachment: payload.attachment || data.attachment || rawAttachments?.[0], attachments: rawAttachments,
        examId: payload.examId || data.examId, examTitle: payload.examTitle || data.examTitle, examSubject: payload.examSubject,
        format: payload.format, questions: payload.questions,
        scope: payload.scope || (actionType === 'broadcast_qgroup_message' ? 'all' : 'single'),
      },
      screen: 'qgroup',
      spotlightTestId: 'qgroup-composer-send-btn',
      label: data.intentSummary || 'Gửi tin nhắn Q-Group',
      title: 'Bàn tay ảo: Q-Group',
    };
  }
  if (QGROUP_ACTION_MAP[actionType]) {
    const membershipAction = QGROUP_ACTION_MAP[actionType];
    const extractedName = cleanTargetName(data.selector || data.targetName || payload.targetName || payload.groupName || payload.name || payload.label || '');
    return {
      commandId: 'qgroup.membership',
      params: {
        ...payload, operation: actionType, action: membershipAction,
        targetId: payload.targetId || data.targetId, targetEmail: payload.targetEmail || data.targetEmail,
        targetName: extractedName, groupName: payload.groupName || extractedName || 'Nhóm học thuật mới',
      },
      screen: 'qgroup',
      spotlightTestId:
        membershipAction === 'add_friend' ? 'qgroup-add-friend-btn'
          : membershipAction === 'create_group' ? 'qgroup-create-group-btn'
          : membershipAction === 'join_qgroup' ? 'qgroup-join-code-btn'
          : membershipAction === 'clear_messages' ? 'qgroup-details-delete-dm-btn'
          : membershipAction === 'disband_group' ? 'qgroup-menu-disband-group-btn'
          : 'qgroup-chat-header',
      label: data.intentSummary || `Thao tác Q-Group (${membershipAction})`,
      title: 'Bàn tay ảo: Thành viên Q-Group',
    };
  }
  if (actionType === 'call_huddle' || actionType === 'record_voice') {
    const isVoice = actionType === 'record_voice';
    return {
      commandId: 'ui.interact',
      params: {
        actionType: 'click', targetScreen: targetScreen || 'qgroup',
        elementId: isVoice ? 'qgroup-composer-record-btn' : 'qgroup-header-huddle-btn',
        targetGroupId: payload.targetId || data.targetId,
        targetGroupName: cleanTargetName(data.targetName || payload.targetName || payload.groupName || payload.name || ''),
      },
      screen: targetScreen || 'qgroup',
      spotlightTestId: isVoice ? 'qgroup-composer-record-btn' : 'qgroup-header-huddle-btn',
      label: isVoice ? 'Ghi âm tin nhắn thoại' : 'Gọi Huddle Q-Group',
      title: isVoice ? 'Bàn tay ảo: Ghi âm Q-Group' : 'Bàn tay ảo: Gọi Huddle Q-Group',
    };
  }
  return null;
}

function mapDomainWorkflowCommand(actionType: string, data: any, payload: any, text: string, replyContent: string): MappedCommand | null {
  if (FORUM_ACTION_MAP[actionType]) {
    const fAction = FORUM_ACTION_MAP[actionType];
    const cleanImg = String(payload.imageUrl || payload.image_url || '').trim();
    return {
      commandId: 'forum.managePost',
      params: {
        action: fAction, postId: payload.postId || payload.targetId || data.targetId,
        postTitle: cleanPostTitleRef(payload.postTitle || data.targetName || payload.title || ''), title: payload.title,
        content: payload.content || payload.text || (fAction === 'create' ? (replyContent && replyContent.length > 50 ? replyContent : text) : ''),
        commentText: payload.commentText || payload.content || payload.text, commentId: payload.commentId,
        userEmail: payload.userEmail || payload.targetEmail, mode: payload.mode === 'replace' ? 'replace' : 'append',
        imageUrl: cleanImg && !cleanImg.includes('$IMAGE_') ? cleanImg : undefined, recipientId: payload.recipientId,
        recipientName: cleanTargetName(payload.recipientName || payload.targetName || data.targetName || ''),
        recipientEmail: payload.recipientEmail || payload.targetEmail, note: payload.note || payload.text,
      },
      screen: 'forum',
      spotlightTestId: 'forum-main-feed',
      label: data.intentSummary || `Thao tác Diễn đàn (${fAction})`,
      title: 'Bàn tay ảo: Diễn đàn Học thuật',
    };
  }
  if (actionType === 'open_document_preview' || actionType === 'delete_document') {
    const isDelete = actionType === 'delete_document';
    return {
      commandId: 'doc.manage',
      params: { action: isDelete ? 'delete' : 'preview', documentId: payload.documentId || data.documentId, documentName: payload.documentName || data.targetName, pageNumber: payload.pageNumber },
      screen: 'upload',
      label: isDelete ? 'Xóa giáo trình' : 'Xem chi tiết giáo trình',
      title: isDelete ? 'Bàn tay ảo: Xóa giáo trình' : 'Bàn tay ảo: Xem giáo trình',
    };
  }
  if (actionType === 'exam_generation') {
    const rawTarget = String(data.targetName || payload.targetName || '').trim();
    const bookName = payload.bookName || (rawTarget && !/^(?:generate-exam-start-btn|aigen-|bước\s*2)/i.test(rawTarget) ? rawTarget : undefined);
    return {
      commandId: 'exam.generate',
      params: {
        bookId: payload.bookId || data.bookId,
        bookName,
        chapterTitle: payload.chapterTitle || payload.chapter,
        questionCount: Number(payload.questionCount ?? payload.count ?? payload.numQuestions ?? 0) || undefined,
        bloomRatio: payload.bloomRatio,
        know: payload.know,
        understand: payload.understand,
        apply: payload.apply,
        analyze: payload.analyze,
        pedagogicalPrompt: payload.pedagogicalPrompt,
        mcqCount: payload.mcqCount ?? payload.mcq_count,
        essayCount: payload.essayCount ?? payload.essay_count,
        trueFalseCount: payload.trueFalseCount ?? payload.true_false_count,
        shortAnswerCount: payload.shortAnswerCount ?? payload.short_answer_count,
        matchingCount: payload.matchingCount ?? payload.matching_count,
        sections: payload.sections,
        examStandard: payload.examStandard ?? payload.exam_standard,
        domain: payload.domain,
      },
      screen: 'generate',
      spotlightTestId: 'generate-exam-start-btn',
      label: `Cấu hình & sinh đề thi${bookName ? ` (${bookName})` : ''}`,
      title: 'Bàn tay ảo: Tạo đề thi Khảo thí',
    };
  }
  if (actionType === 'review_workspace_action') {
    const reviewAction = String(payload.reviewAction || data.reviewAction || 'approve_all').trim();
    return {
      commandId: 'exam.review',
      params: { action: reviewAction, questionId: payload.questionId || data.questionId, questionIndex: payload.questionIndex ?? data.questionIndex, note: payload.note || data.note },
      screen: reviewAction.toLowerCase() === 'proceed_to_bank' ? 'bank' : 'review',
      spotlightTestId: reviewAction.toLowerCase() === 'proceed_to_bank' ? 'qbank-studio-header' : 'review-main-workspace',
      label: `Duyệt câu hỏi Bước 3 (${reviewAction})`,
      title: 'Bàn tay ảo: Duyệt câu hỏi Bước 3',
    };
  }
  if (actionType === 'manage_question_bank') {
    return {
      commandId: 'exam.export',
      params: { bankAction: payload.bankAction || data.bankAction || 'view', examId: payload.examId || data.examId, examTitle: resolveSafeBankExamTitle(payload.examTitle, data.targetName), format: payload.format, keyword: payload.keyword || data.keyword },
      screen: 'bank',
      spotlightTestId: 'qbank-header-export-docx-btn',
      label: 'Thao tác Ngân hàng Đề Bước 4',
      title: 'Bàn tay ảo: Ngân hàng Đề thi',
    };
  }
  if (actionType === 'open_support_tab') {
    return {
      commandId: 'support.ticket',
      params: { tab: payload.tab || data.tab, keyword: payload.keyword || payload.text || data.text, title: payload.title || data.title, description: payload.description || data.description },
      screen: 'support',
      spotlightTestId: 'support-main-screen',
      label: 'Mở Trung tâm Hỗ trợ kỹ thuật',
      title: 'Bàn tay ảo: Trung tâm Hỗ trợ',
    };
  }
  return null;
}

export function mapVirtualHandToCommand(act: any, ctx: SingleActionContext): MappedCommand | null {
  const data = act.data || {};
  const payload = data.payload || {};
  const actionType = String(data.actionType || '').trim();
  const targetScreen = data.targetScreen as ScreenId | undefined;
  const { text, replyContent } = ctx;

  if (actionType === 'v3_command' || data.v3Command?.command) return mapV3Command(data, payload, actionType);

  if (actionType === 'openapi_sync' || actionType.startsWith('api.')) {
    const rawScreen = String(payload.targetScreen || data.targetScreen || '').trim();
    const meta = buildActionMetaParams(payload, data);
    return {
      commandId: 'openapi.sync',
      params: { ...payload, ...meta, syncDomain: payload.syncDomain || data.syncDomain, alreadyExecutedByBackend: meta.alreadyExecutedByBackend ?? true, targetScreen: rawScreen || undefined },
      screen: isValidScreenId(rawScreen) ? rawScreen : undefined,
      spotlightTestId: payload.spotlightTestId || data.spotlightTestId,
      label: data.intentSummary || payload.label || 'Đồng bộ dữ liệu OpenAPI',
      title: 'Bàn tay ảo: Đồng bộ OpenAPI',
    };
  }
  if (ACCOUNT_ACTIONS.has(actionType)) {
    return {
      commandId: 'account.manage',
      params: { ...payload, action: actionType, ...buildActionMetaParams(payload, data) },
      spotlightTestId: actionType === 'get_profile' ? 'profile-avatar-upload-btn' : 'profile-save-btn',
      label: data.intentSummary || `Quản lý tài khoản (${actionType})`,
      title: 'Bàn tay ảo: Tài khoản Giảng viên',
    };
  }
  if (PAYMENT_ACTIONS.has(actionType)) {
    return {
      commandId: 'payment.manage',
      params: { ...payload, action: actionType, ...buildActionMetaParams(payload, data) },
      spotlightTestId: actionType === 'create_order' ? 'payment-qr-modal' : 'pricing-modal',
      label: data.intentSummary || `Quản lý gói cước & thanh toán (${actionType})`,
      title: 'Bàn tay ảo: Thanh toán & Gói cước',
    };
  }
  if (BILLING_READ_ACTIONS.has(actionType)) {
    return {
      commandId: 'billing.read',
      params: { ...payload, action: payload.action || 'summary', ...buildActionMetaParams(payload, data) },
      spotlightTestId: 'sidebar-account-modal',
      label: data.intentSummary || 'Xem thông tin gói cước & lịch sử thanh toán',
      title: 'Bàn tay ảo: Gói cước & Thanh toán',
    };
  }
  if (STUDY_GROUP_ACTIONS.has(actionType)) {
    const isList = actionType === 'study_group_list';
    return {
      commandId: isList ? 'studyGroup.list' : 'studyGroup.manage',
      params: {
        ...payload,
        action: payload.action || (actionType === 'assign_study_exam' ? 'assign_exam' : actionType === 'create_study_group' ? 'create' : undefined),
        ...buildActionMetaParams(payload, data),
      },
      screen: targetScreen || 'qgroup',
      spotlightTestId: 'qgroup-sidebar-create-study-btn',
      label: data.intentSummary || (isList ? 'Xem danh sách lớp học tập' : 'Quản lý lớp học tập'),
      title: 'Bàn tay ảo: Lớp học tập HS/SV',
    };
  }

  const qgroupMapped = mapQGroupCommand(actionType, data, payload, text, targetScreen);
  if (qgroupMapped) return qgroupMapped;

  const domainMapped = mapDomainWorkflowCommand(actionType, data, payload, text, replyContent);
  if (domainMapped) return domainMapped;

  if (OPEN_VIEW_ACTIONS.has(actionType)) {
    const wantSec = payload.tab === 'security' || /(?:mật\s*khẩu|đổi\s*mk|bảo\s*mật)/i.test(text);
    const wantParticles = typeof payload.enabled === 'boolean' ? payload.enabled : !/(?:tắt|ẩn|dừng)/i.test(text);
    const rawDest = String(targetScreen || payload.targetScreen || 'dashboard').trim();
    const safeDest = isValidScreenId(rawDest) ? rawDest : undefined;
    return {
      commandId: 'ui.openView',
      params: {
        actionType, targetScreen: rawDest, tab: actionType === 'open_profile' ? (wantSec ? 'security' : 'profile') : payload.tab,
        planCode: payload.planCode || data.planCode, documentId: payload.documentId || data.documentId,
        pageNumber: payload.pageNumber || data.pageNumber, deltaPayload: payload.deltaPayload ?? data.deltaPayload,
        enabled: actionType === 'toggle_particles' ? wantParticles : payload.enabled,
      },
      screen: actionType === 'navigate' || actionType === 'refresh_dashboard' ? safeDest : undefined,
      label: data.intentSummary || `Điều hướng ${rawDest}`,
      title: 'Bàn tay ảo: Điều hướng giao diện',
    };
  }

  const resolvedTarget = String(data.selector || data.targetName || payload.elementId || payload.label || payload.targetName || payload.selector || '').trim();
  return {
    commandId: 'ui.interact',
    params: {
      ...payload, actionType: actionType || 'click',
      targetScreen: targetScreen || (payload.waitScreen as ScreenId | undefined),
      elementId: payload.elementId || resolvedTarget, selector: payload.selector || data.selector || resolvedTarget,
      targetName: payload.targetName || data.targetName, targetId: payload.targetId || data.targetId,
      value: payload.value ?? data.value, text: payload.text ?? data.text,
      waitScreen: payload.waitScreen || data.waitScreen || targetScreen, waitZone: payload.waitZone || data.waitZone,
      timeoutMs: payload.timeoutMs || data.timeoutMs,
    },
    screen: actionType === 'wait_for' ? undefined : targetScreen,
    label: data.intentSummary || `Thao tác ${resolvedTarget || actionType}`,
    title: 'Bàn tay ảo: Thao tác giao diện',
  };
}
