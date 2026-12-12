import { useState, useEffect, useRef, useCallback } from 'react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { ScreenId, UserProfile, Question } from '../../types';
import { QuantaAction } from '../QuantaMarkdownRenderer';
import { ChatAttachment, ChatMessage, DEFAULT_WELCOME_MESSAGE } from './types';
import {
  readChatFiles,
  buildCopilotRequestBody,
  streamCopilotReply,
  buildCopilotErrorMessage,
  StreamReplyResult,
} from './copilotChatHelpers';

const DEFAULT_QUOTA_TIP =
  'Thầy/Cô hãy nâng cấp lên Gói PRO Giảng Viên / Khoa & Bộ Môn để tăng hạn mức lên 2.000.000 – 15.000.000 Token AI, hoặc liên hệ Quản trị viên để được cấp thêm Token / đặt lại chu kỳ.';

function formatQuotaExceededReply(q: { planName?: string; message?: string; tip?: string }): string {
  const cleanTip = String(q.tip || DEFAULT_QUOTA_TIP).replace(/^Mẹo mở khóa ngay:\s*/i, '').trim();
  return (
    `### ⚠️ Đã hết hạn mức Token AI (${q.planName || 'Gói hiện tại'})\n` +
    `${q.message || 'Tài khoản đã sử dụng hết số Token AI cho phép trong chu kỳ này.'}\n\n` +
    `> 💡 **Mẹo mở khóa ngay:** ${cleanTip}`
  );
}

function isTerminalWorkflowStatus(status: unknown): boolean {
  const s = String(status || '').trim().toLowerCase();
  return s === 'completed' || s === 'failed' || s === 'aborted';
}

/**
 * Loại bỏ các thẻ `workflow_live` đang ở trạng thái `running` bị bỏ lại từ phiên trước
 * khi nạp hoặc lưu cache cục bộ, tránh tạo zombie spinner xoay vô tận sau F5 / mở lại tab.
 */
export function sanitizeStaleWorkflowMessages(msgs: ChatMessage[]): ChatMessage[] {
  const cleaned: ChatMessage[] = [];
  for (const m of msgs) {
    if (!m || !Array.isArray(m.actions) || m.actions.length === 0) {
      cleaned.push(m);
      continue;
    }
    const nextActions = m.actions.filter(
      (a) => a?.type !== 'workflow_live' || isTerminalWorkflowStatus(a?.data?.status)
    );
    if (
      m.id?.startsWith('workflow-') &&
      nextActions.length === 0 &&
      !(m.content || '').trim()
    ) {
      continue;
    }
    if (nextActions.length !== m.actions.length) {
      cleaned.push({ ...m, actions: nextActions });
    } else {
      cleaned.push(m);
    }
  }
  return cleaned;
}

interface UseCopilotChatParams {
  isOpen: boolean;
  isMinimized: boolean;
  currentScreen: ScreenId;
  screenLabel: string;
  currentUser: UserProfile | null;
  userHonorific: string;
  userName: string;
  activeBook: any;
  uploadedBooks: any[];
  effectiveActiveQuestion: Question | null;
  questions?: Question[];
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useCopilotChat({
  isOpen,
  isMinimized,
  currentScreen,
  screenLabel,
  currentUser,
  userHonorific,
  userName,
  activeBook,
  uploadedBooks,
  effectiveActiveQuestion,
  questions = [],
  onShowToast,
}: UseCopilotChatParams) {
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [streamStatus, setStreamStatus] = useState<string>('');
  const [streamingBotMsgId, setStreamingBotMsgId] = useState<string | null>(null);
  const [pendingAttachments, setPendingAttachments] = useState<ChatAttachment[]>([]);
  const [academicMemory, setAcademicMemory] = useState<any>(null);
  const [hasMoreHistory, setHasMoreHistory] = useState(false);
  const [isLoadingOlder, setIsLoadingOlder] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const isLoadingRef = useRef(false);
  const lastLocalMutationAtRef = useRef<number>(0);
  const hasHydratedRef = useRef(false);
  const hasLiveWorkflowInSessionRef = useRef(false);
  const pendingResetMemoryAtRef = useRef<number>(0);
  const pendingClearHistoryAtRef = useRef<number>(0);
  const welcomeContextRef = useRef({
    userHonorific,
    screenLabel,
    activeBookName: activeBook?.name,
  });

  useEffect(() => {
    isLoadingRef.current = isLoading;
  }, [isLoading]);

  useEffect(() => {
    welcomeContextRef.current = {
      userHonorific,
      screenLabel,
      activeBookName: activeBook?.name,
    };
  }, [userHonorific, screenLabel, activeBook?.name]);

  const userChatKey = currentUser?.email
    ? `quizgen_copilot_chat_${currentUser.email.toLowerCase().trim()}`
    : 'quizgen_copilot_chat';

  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    try {
      const email = currentUser?.email?.toLowerCase().trim();
      const specificKey = email ? `quizgen_copilot_chat_${email}` : null;
      const saved = specificKey
        ? localStorage.getItem(specificKey) || sessionStorage.getItem(specificKey)
        : localStorage.getItem('quizgen_copilot_chat') || sessionStorage.getItem('quizgen_copilot_chat');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          const sanitized = sanitizeStaleWorkflowMessages(parsed);
          if (sanitized.length > 0) return sanitized;
        }
      }
    } catch {}
    return [DEFAULT_WELCOME_MESSAGE(userHonorific, screenLabel, activeBook?.name)];
  });

  const fetchServerHistory = useCallback(async (isCancelled?: () => boolean) => {
    if (isLoadingRef.current) return;
    const fetchStartedAt = Date.now();
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/history?limit=100`, { method: 'GET' });
      if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt || (isCancelled && isCancelled())) return;
      if (res.ok) {
        const data = await res.json();
        if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt || (isCancelled && isCancelled())) return;
        hasHydratedRef.current = true;
        setHasMoreHistory(Boolean(data?.hasMore));
        const serverMsgs: ChatMessage[] = Array.isArray(data?.messages) ? data.messages : [];
        if (serverMsgs.length > 0) {
          const badgePattern =
            /\n\n>\s*\*\*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*/;
          const stripConfirmBadge = (s: string) =>
            (s || '').replace(new RegExp(badgePattern.source, 'g'), '').trim();

          setMessages((prev) => {
            if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt) return prev;
            // Bảo tồn các thẻ Thao Tác Song Hành (workflow_live) và dấu xác nhận cục bộ trên tin nhắn
            const matchedLocalIds = new Set<string>();
            const mergedServerMsgs = serverMsgs.map((sMsg) => {
              const sClean = stripConfirmBadge(sMsg.content || '');
              const localMatch = prev.find(
                (p) =>
                  p.id === sMsg.id ||
                  (p.role === sMsg.role && stripConfirmBadge(p.content || '') === sClean && sClean !== '')
              );
              if (localMatch) {
                matchedLocalIds.add(localMatch.id);
                let nextMsg: ChatMessage = {
                  ...sMsg,
                  traceId: sMsg.traceId || localMatch.traceId,
                  userFeedback: sMsg.userFeedback || localMatch.userFeedback,
                };
                const badgeMatch = (localMatch.content || '').match(badgePattern);
                if (badgeMatch && !(sMsg.content || '').includes(badgeMatch[0].trim())) {
                  nextMsg = { ...nextMsg, content: `${sMsg.content}${badgeMatch[0]}` };
                }
                if (
                  hasLiveWorkflowInSessionRef.current &&
                  localMatch.actions &&
                  localMatch.actions.some((a) => a.type === 'workflow_live')
                ) {
                  const activeLiveActions = localMatch.actions.filter(
                    (a) => a.type === 'workflow_live' && !isTerminalWorkflowStatus(a.data?.status)
                  );
                  const sActions = nextMsg.actions || [];
                  const mergedActions = [
                    ...sActions.filter((a) => a.type !== 'workflow_live'),
                    ...activeLiveActions,
                  ];
                  return { ...nextMsg, actions: mergedActions };
                }
                return nextMsg;
              }
              return sMsg;
            });

            // Giữ lại các tin nhắn workflow độc lập cục bộ đang thực thi TRONG PHIÊN HIỆN TẠI, lọc sạch zombie workflow
            const localWorkflowMsgs = hasLiveWorkflowInSessionRef.current
              ? prev.filter((p) => {
                  if (
                    p.id.startsWith('welcome') ||
                    matchedLocalIds.has(p.id) ||
                    mergedServerMsgs.some((m) => m.id === p.id)
                  ) {
                    return false;
                  }
                  const isWorkflow =
                    p.id.startsWith('workflow-') || p.actions?.some((a) => a.type === 'workflow_live');
                  if (!isWorkflow) return false;

                  const liveAction = p.actions?.find((a) => a.type === 'workflow_live');
                  if (!liveAction || isTerminalWorkflowStatus(liveAction.data?.status)) {
                    return false;
                  }
                  return true;
                })
              : [];

            const prevNonWelcome = prev.filter((m) => !m.id.startsWith('welcome'));
            const newNonWelcome = [...mergedServerMsgs, ...localWorkflowMsgs];

            // Nếu nội dung và hành động hoàn toàn không đổi thì giữ nguyên prev để tránh re-render
            if (
              prevNonWelcome.length === newNonWelcome.length &&
              prevNonWelcome.every((pm, idx) => {
                const nm = newNonWelcome[idx];
                return (
                  pm.id === nm.id &&
                  pm.content === nm.content &&
                  pm.traceId === nm.traceId &&
                  pm.userFeedback === nm.userFeedback &&
                  JSON.stringify(pm.actions || []) === JSON.stringify(nm.actions || [])
                );
              })
            ) {
              return prev;
            }

            const { userHonorific: h, screenLabel: s, activeBookName: b } = welcomeContextRef.current;
            const welcome = DEFAULT_WELCOME_MESSAGE(h, s, b);
            if (newNonWelcome.length > 0) {
              welcome.timestamp = '';
            }
            return [welcome, ...newNonWelcome];
          });
        }
      }
    } catch {}
  }, []);

  const handleLoadOlderHistory = useCallback(async () => {
    if (isLoadingOlder || isLoadingRef.current) return;
    const oldestDated = messages.find((m) => !m.id.startsWith('welcome') && m.createdAt);
    if (!oldestDated?.createdAt) {
      setHasMoreHistory(false);
      return;
    }
    setIsLoadingOlder(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/ai/chat/history?limit=100&before=${encodeURIComponent(oldestDated.createdAt)}`,
        { method: 'GET' }
      );
      if (res.ok) {
        const data = await res.json();
        setHasMoreHistory(Boolean(data?.hasMore));
        const olderMsgs: ChatMessage[] = Array.isArray(data?.messages) ? data.messages : [];
        if (olderMsgs.length > 0) {
          setMessages((prev) => {
            const existingIds = new Set(prev.map((p) => p.id));
            const uniqueOlder = olderMsgs.filter((o) => !existingIds.has(o.id));
            if (uniqueOlder.length === 0) return prev;
            const welcomeIdx = prev.findIndex((m) => m.id.startsWith('welcome'));
            if (welcomeIdx >= 0) {
              const welcomeMsg = { ...prev[welcomeIdx], timestamp: '' };
              const rest = prev.filter((_, idx) => idx !== welcomeIdx);
              return [welcomeMsg, ...uniqueOlder, ...rest];
            }
            return [...uniqueOlder, ...prev];
          });
        }
      }
    } catch {} finally {
      setIsLoadingOlder(false);
    }
  }, [isLoadingOlder, messages]);

  useEffect(() => {
    let cancelled = false;
    hasHydratedRef.current = false;
    const syncHistoryFromBackend = async () => {
      if (currentUser?.email) {
        try {
          const specificKey = `quizgen_copilot_chat_${currentUser.email.toLowerCase().trim()}`;
          const saved = localStorage.getItem(specificKey);
          if (saved) {
            const parsed = JSON.parse(saved);
            if (Array.isArray(parsed) && parsed.length > 1 && !cancelled) {
              setMessages(sanitizeStaleWorkflowMessages(parsed));
            }
          }
        } catch {}
      }
      await fetchServerHistory(() => cancelled);
    };

    void syncHistoryFromBackend();
    return () => {
      cancelled = true;
    };
  }, [currentUser?.email, fetchServerHistory]);

  useEffect(() => {
    if (!isOpen || hasHydratedRef.current) return;
    let cancelled = false;
    void fetchServerHistory(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [isOpen, fetchServerHistory]);

  useEffect(() => {
    if (!messages || messages.length === 0) return;
    try {
      const compactMsgs = sanitizeStaleWorkflowMessages(messages.slice(-100)).map((m) => {
        if (!m.attachments || m.attachments.length === 0) return m;
        return {
          ...m,
          attachments: m.attachments.map((att) =>
            att.data && att.data.length > 65536
              ? { ...att, data: att.url ? undefined : att.data.slice(0, 65536) }
              : att
          ),
        };
      });
      const payload = JSON.stringify(compactMsgs);
      if (userChatKey) {
        localStorage.setItem(userChatKey, payload);
        sessionStorage.setItem(userChatKey, payload);
      }
    } catch (e) {
      console.warn('Lỗi lưu lịch sử chat Quanta:', e);
    }
  }, [messages, userChatKey]);

  // Lắng nghe sự kiện Bàn tay ảo Quanta để cập nhật Thẻ Song Hành trong khung chat
  useEffect(() => {
    const handleWorkflowUpdate = (e: Event) => {
      const customEvent = e as CustomEvent;
      const detail = customEvent.detail;
      if (!detail) return;
      hasLiveWorkflowInSessionRef.current = !isTerminalWorkflowStatus(detail?.status);
      lastLocalMutationAtRef.current = Date.now();
      setMessages((prev) => {
        if (prev.length === 0) return prev;

        // Xác định vị trí tin nhắn người dùng gần nhất để giới hạn trong phạm vi lượt hội thoại hiện tại
        let lastUserIdx = -1;
        for (let i = prev.length - 1; i >= 0; i--) {
          if (prev[i].role === 'user') {
            lastUserIdx = i;
            break;
          }
        }

        // 1. Quét trong phạm vi lượt hiện tại (> lastUserIdx) xem đã có tin nhắn nào chứa workflow_live hoặc id workflow- hay chưa
        let targetIdx = -1;
        for (let i = prev.length - 1; i > lastUserIdx; i--) {
          const msg = prev[i];
          if (
            msg.actions?.some((a) => a.type === 'workflow_live') ||
            msg.id.startsWith('workflow-')
          ) {
            targetIdx = i;
            break;
          }
        }

        // 2. Nếu chưa có tin nhắn workflow nào trong lượt hiện tại:
        if (targetIdx === -1) {
          const lastIdx = prev.length - 1;
          const lastMsg = prev[lastIdx];
          if (lastIdx > lastUserIdx && lastMsg && lastMsg.role === 'assistant') {
            targetIdx = lastIdx;
          } else {
            // Chưa có tin assistant nào trong lượt này -> tạo 1 tin nhắn assistant riêng biệt cho workflow
            const newWorkflowMsg: ChatMessage = {
              id: `workflow-${Date.now()}`,
              role: 'assistant',
              content: '',
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              actions: [{ type: 'workflow_live', data: detail }],
            };
            return [...prev, newWorkflowMsg];
          }
        }

        // 3. Cập nhật ĐÈ CHÍNH XÁC tin nhắn targetIdx, loại bỏ workflow_live thừa CHỈ trong lượt hiện tại (> lastUserIdx)
        // để bảo toàn nguyên vẹn lịch sử các lượt hội thoại trước đó!
        const updated = prev.map((msg, idx) => {
          if (idx === targetIdx) {
            const existingActions = msg.actions || [];
            const filtered = existingActions.filter((a) => a.type !== 'workflow_live');
            return {
              ...msg,
              actions: [...filtered, { type: 'workflow_live', data: detail }],
            };
          }
          // Chỉ loại bỏ workflow_live thừa trong phạm vi lượt hội thoại hiện tại
          if (idx > lastUserIdx && msg.actions?.some((a) => a.type === 'workflow_live')) {
            return {
              ...msg,
              actions: msg.actions.filter((a) => a.type !== 'workflow_live'),
            };
          }
          return msg;
        });

        // Lọc bỏ các tin nhắn workflow tạm thời không phải targetIdx mà rỗng nội dung và không còn action trong lượt hiện tại
        return updated.filter((msg, idx) => {
          if (
            idx > lastUserIdx &&
            idx !== targetIdx &&
            msg.id.startsWith('workflow-') &&
            (!msg.actions || msg.actions.length === 0) &&
            !msg.content?.trim()
          ) {
            return false;
          }
          return true;
        });
      });
    };

    window.addEventListener('quanta:workflow-update', handleWorkflowUpdate);
    return () => window.removeEventListener('quanta:workflow-update', handleWorkflowUpdate);
  }, []);

  const loadAcademicMemory = useCallback(async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/memory`, { method: 'GET' });
      if (res.ok) {
        const data = await res.json();
        setAcademicMemory(data?.memory || null);
      }
    } catch {}
  }, []);

  const handleResetAcademicMemory = useCallback(async () => {
    const now = Date.now();
    if (now - pendingResetMemoryAtRef.current > 4000) {
      pendingResetMemoryAtRef.current = now;
      onShowToast?.(
        'warning',
        'Xác nhận đặt lại trí nhớ',
        'Bấm nút Đặt lại trí nhớ thêm 1 lần nữa trong 4 giây để xác nhận.'
      );
      return;
    }
    pendingResetMemoryAtRef.current = 0;
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/memory`, { method: 'DELETE' });
      if (res.ok) {
        setAcademicMemory(null);
        onShowToast?.('info', 'Đã đặt lại trí nhớ Quanta', 'Hồ sơ học thuật động đã được làm mới.');
      }
    } catch {}
  }, [onShowToast]);

  const handleAddChatFiles = useCallback(
    async (fileList: FileList | File[]) => {
      const next = await readChatFiles(fileList, pendingAttachments.length, onShowToast);
      if (next.length > 0) setPendingAttachments((prev) => [...prev, ...next]);
    },
    [pendingAttachments.length, onShowToast]
  );

  const handleStopStreaming = useCallback(() => {
    lastLocalMutationAtRef.current = Date.now();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    quantaRecoveryBus.requestAbort();
    isLoadingRef.current = false;
    setIsLoading(false);
    setStreamStatus('');
    setStreamingBotMsgId(null);
  }, []);

  const handleSendMessage = useCallback(
    async (
      onAfterReply: (
        userText: string,
        replyContent: string,
        structuredActions?: QuantaAction[],
        botMsgId?: string
      ) => void,
      textToSend?: string,
      attachmentsOverride?: ChatAttachment[]
    ) => {
      const text = (textToSend || inputMessage).trim();
      const attachmentsToSend = attachmentsOverride
        ? [...attachmentsOverride]
        : textToSend
        ? []
        : [...pendingAttachments];
      if ((!text && attachmentsToSend.length === 0) || isLoadingRef.current || isLoading) return;

      if (text === '💎 Nâng cấp gói PRO ngay') {
        window.dispatchEvent(new CustomEvent('quizgen:open-pricing-modal'));
        return;
      }

      const isRecoveryWake = text.startsWith('[QUANTA_INCIDENT_RECOVERY]');
      if (!isRecoveryWake) {
        quantaRecoveryBus.resetRecoveryAttempts();
      }

      const displayContent = isRecoveryWake
        ? (() => {
            const errMatch = text.match(/• Lý do lỗi:\s*(.+)/);
            const reason = errMatch ? errMatch[1].trim() : 'Phát hiện sự cố khi thực thi.';
            return `🛠️ [Bán theo dõi] Quanta vừa phát hiện sự cố và tự động thức giấc xử lý: ${reason}`;
          })()
        : text || '(Đã gửi tệp đính kèm)';
      isLoadingRef.current = true;
      lastLocalMutationAtRef.current = Date.now();
      const userMsg: ChatMessage = {
        id: `usr-${Date.now()}`,
        role: 'user',
        content: displayContent,
        attachments: attachmentsToSend.length > 0 ? attachmentsToSend : undefined,
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      };

      setMessages((prev) => [...prev, userMsg]);
      if (!textToSend) {
        setInputMessage('');
        setPendingAttachments([]);
        if (textareaRef.current) textareaRef.current.style.height = 'auto';
      }
      setIsLoading(true);
      setStreamStatus('Đang kết nối Quanta...');

      const statusProgressTimer = setTimeout(() => {
        setStreamStatus((prev) => (prev === 'Đang kết nối Quanta...' ? 'Quanta đang phân tích ngữ cảnh...' : prev));
      }, 2500);

      const controller = new AbortController();
      abortControllerRef.current = controller;

      let isWatchdogTimeout = false;
      let watchdogTimer: ReturnType<typeof setTimeout> | null = null;
      const resetWatchdog = () => {
        if (watchdogTimer) clearTimeout(watchdogTimer);
        watchdogTimer = setTimeout(() => {
          if (isLoadingRef.current) {
            console.warn('[CopilotChat] Không nhận thêm tín hiệu SSE trong 90s, tự động hủy để tránh treo UI');
            isWatchdogTimeout = true;
            controller.abort('timeout');
          }
        }, 90000);
      };
      resetWatchdog();

      const botMsgId = `bot-${Date.now()}`;
      setStreamingBotMsgId(botMsgId);

      try {
        const requestBody = buildCopilotRequestBody({
          text,
          messages,
          attachments: attachmentsToSend,
          currentScreen,
          screenLabel,
          userName,
          currentUser,
          activeBook,
          uploadedBooks,
          effectiveActiveQuestion,
          questions,
        });

        let streamReceivedAnyEvent = false;
        let streamHttpStatus: number | undefined;
        let result: StreamReplyResult = {
          replyContent: '',
          suggestions: [] as string[],
          structuredActions: [] as QuantaAction[],
          ragSources: [] as any[],
          streamedSuccessfully: false,
          receivedAnyEvent: false,
          httpStatus: undefined,
        };

        try {
          result = await streamCopilotReply({
            requestBody,
            signal: controller.signal,
            botMsgId,
            setStreamStatus,
            setMessages,
            onActivity: resetWatchdog,
            onEventReceived: () => {
              streamReceivedAnyEvent = true;
            },
            onHttpStatus: (st) => {
              streamHttpStatus = st;
            },
          });
        } catch (streamErr: any) {
          if (streamErr?.name === 'AbortError') throw streamErr;
        }

        const anyEvent = result.receivedAnyEvent || streamReceivedAnyEvent;
        const effectiveStatus = result.httpStatus ?? streamHttpStatus;

        if (result.quotaExceededDetail) {
          const q = result.quotaExceededDetail;
          result.replyContent = formatQuotaExceededReply(q);
          result.suggestions = ['💎 Nâng cấp gói PRO ngay', '📞 Liên hệ Admin cấp thêm Token'];
          setMessages((prev) => [
            ...prev.filter((m) => m.id !== botMsgId),
            {
              id: botMsgId,
              role: 'assistant',
              content: result.replyContent,
              actions: [],
              ragSources: [],
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              suggestedActions: result.suggestions,
            },
          ]);
        } else if (!result.streamedSuccessfully) {
          clearTimeout(statusProgressTimer);
          const canFallbackToSyncChat =
            !anyEvent &&
            (!effectiveStatus || effectiveStatus === 404 || effectiveStatus === 405);

          if (canFallbackToSyncChat) {
            setStreamStatus('Đang kết nối qua kênh phản hồi trực tiếp...');
            const res = await apiClient.fetch(`${API_BASE}/ai/chat`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: requestBody,
              signal: controller.signal,
            });

            if (res.ok) {
              const data = await res.json();
              result.replyContent = data.reply || 'Đã ghi nhận yêu cầu của Thầy/Cô.';
              result.suggestions = data.suggestedActions || [];
              result.structuredActions = Array.isArray(data.actions) ? data.actions : [];
              result.ragSources = Array.isArray(data.ragSources) ? data.ragSources : [];
              if (typeof data.traceId === 'string' && data.traceId) {
                result.traceId = data.traceId;
              }
            } else if (res.status === 429) {
              const errData = await res.json().catch(() => ({}));
              const q = errData?.detail && typeof errData.detail === 'object' ? errData.detail : null;
              if (q?.code === 'TOKEN_QUOTA_EXCEEDED') {
                result.replyContent = formatQuotaExceededReply(q);
                result.suggestions = ['💎 Nâng cấp gói PRO ngay', '📞 Liên hệ Admin cấp thêm Token'];
              } else {
                result.replyContent =
                  (typeof errData?.detail === 'string' ? errData.detail : '') ||
                  'Hệ thống AI đang quá tải tạm thời. Thầy/Cô vui lòng thử lại sau giây lát.';
              }
            } else {
              result.replyContent =
                'Hệ thống AI đang xử lý lưu lượng cao. Thầy/Cô vui lòng gửi lại câu hỏi hoặc thử lại sau giây lát.';
            }
          } else if (effectiveStatus === 403) {
            result.replyContent = '⚠️ *Phân hệ Quanta AI Copilot hiện đang tạm đóng hoặc bảo trì bởi Quản trị viên.*';
          } else if (effectiveStatus === 429) {
            result.replyContent =
              '⚠️ *Hệ thống AI đang chạm giới hạn tốc độ tạm thời. Thầy/Cô vui lòng chờ 15–30 giây rồi thử lại nhé ạ.*';
          } else if (anyEvent) {
            const partial = (result.replyContent || '').trim();
            result.replyContent = partial
              ? `${partial}\n\n⚠️ *Kết nối luồng phản hồi bị gián đoạn giữa chừng. Thầy/Cô vui lòng gửi lại nếu cần hoàn tất.*`
              : '⚠️ *Kết nối luồng phản hồi tới Quanta bị ngắt giữa chừng. Thầy/Cô vui lòng thử gửi lại câu hỏi nhé ạ.*';
          } else {
            result.replyContent =
              '⚠️ *Máy chủ AI đang bận hoặc tạm gián đoạn kết nối. Thầy/Cô vui lòng thử lại sau giây lát ạ.*';
          }

          if (
            /thanh toán|nạp tiền|lỗi|support|hỗ trợ|liên hệ|hotline|zalo|gói|tiền/i.test(text) &&
            result.suggestions.length === 0
          ) {
            result.suggestions = ['📞 Zalo Hotline: 0364591363', '📧 quizgen.ai.team@gmail.com', '💳 Hướng dẫn đối soát'];
          }

          lastLocalMutationAtRef.current = Date.now();
          setMessages((prev) => [
            ...prev.filter((m) => m.id !== botMsgId),
            {
              id: botMsgId,
              role: 'assistant',
              content: result.replyContent,
              actions: result.structuredActions,
              ragSources: result.ragSources,
              traceId: result.traceId,
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              suggestedActions: result.suggestions,
            },
          ]);
        }

        lastLocalMutationAtRef.current = Date.now();
        onAfterReply(text, result.replyContent, result.structuredActions, botMsgId);
      } catch (err: any) {
        lastLocalMutationAtRef.current = Date.now();
        if (err?.name === 'AbortError' || controller.signal.aborted) {
          const isTimeout = isWatchdogTimeout || controller.signal.reason === 'timeout';
          const cancelMsgContent = isTimeout
            ? '⚠️ *Phản hồi từ máy chủ bị gián đoạn hoặc quá thời gian xử lý. Thầy/Cô vui lòng gửi lại câu hỏi hoặc thử lại sau giây lát.*'
            : '⏹️ *Đã dừng phản hồi theo yêu cầu của Thầy/Cô.*';
          setMessages((prev) =>
            prev.some((m) => m.id === botMsgId)
              ? prev.map((m) => {
                  if (m.id !== botMsgId) return m;
                  const existing = (m.content || '').trim();
                  if (existing.includes(cancelMsgContent)) return m;
                  return {
                    ...m,
                    content: existing ? `${existing}\n\n${cancelMsgContent}` : cancelMsgContent,
                  };
                })
              : [
                  ...prev,
                  {
                    id: botMsgId,
                    role: 'assistant',
                    content: cancelMsgContent,
                    timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
                  },
                ]
          );
          return;
        }
        setMessages((prev) => [...prev, buildCopilotErrorMessage(text)]);
      } finally {
        clearTimeout(statusProgressTimer);
        if (watchdogTimer) clearTimeout(watchdogTimer);
        abortControllerRef.current = null;
        isLoadingRef.current = false;
        setIsLoading(false);
        setStreamStatus('');
        setStreamingBotMsgId(null);
      }
    },
    [
      inputMessage,
      pendingAttachments,
      isLoading,
      messages,
      currentScreen,
      screenLabel,
      userName,
      currentUser,
      activeBook,
      uploadedBooks,
      effectiveActiveQuestion,
      questions,
    ]
  );

  const handleClearHistory = useCallback(async () => {
    const now = Date.now();
    if (now - pendingClearHistoryAtRef.current > 4000) {
      pendingClearHistoryAtRef.current = now;
      onShowToast?.(
        'warning',
        'Xác nhận xóa lịch sử trò chuyện',
        'Bấm nút Làm mới đoạn chat thêm 1 lần nữa trong 4 giây để xóa toàn bộ.'
      );
      return;
    }
    pendingClearHistoryAtRef.current = 0;
    lastLocalMutationAtRef.current = Date.now();
    hasHydratedRef.current = true;
    const welcome = DEFAULT_WELCOME_MESSAGE(userHonorific, screenLabel, activeBook?.name);
    setMessages([welcome]);
    try {
      if (userChatKey) {
        localStorage.removeItem(userChatKey);
        sessionStorage.removeItem(userChatKey);
      }
      localStorage.removeItem('quizgen_copilot_chat');
      sessionStorage.removeItem('quizgen_copilot_chat');
    } catch {}
    try {
      await apiClient.fetch(`${API_BASE}/ai/chat/history`, { method: 'DELETE' });
    } catch {}
  }, [userHonorific, screenLabel, activeBook?.name, userChatKey, onShowToast]);

  return {
    messages,
    setMessages,
    inputMessage,
    setInputMessage,
    isLoading,
    streamStatus,
    streamingBotMsgId,
    pendingAttachments,
    setPendingAttachments,
    academicMemory,
    hasMoreHistory,
    isLoadingOlder,
    textareaRef,
    loadAcademicMemory,
    handleLoadOlderHistory,
    handleResetAcademicMemory,
    handleAddChatFiles,
    handleStopStreaming,
    handleSendMessage,
    handleClearHistory,
  };
}
