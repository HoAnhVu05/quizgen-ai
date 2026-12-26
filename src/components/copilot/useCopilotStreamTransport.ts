import { useCallback, useRef, useState } from 'react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { SUPPORT_CONFIG } from '../../config/supportConfig';
import { Question, ScreenId, UserProfile } from '../../types';
import { QuantaAction } from '../QuantaMarkdownRenderer';
import { ChatAttachment, ChatMessage } from './types';
import {
  buildCopilotErrorMessage,
  buildCopilotRequestBody,
  streamCopilotReply,
  StreamReplyResult,
} from './copilotChatHelpers';

const DEFAULT_QUOTA_TIP =
  'Thầy/Cô hãy nâng cấp lên Gói PRO Giảng Viên / Khoa & Bộ Môn để tăng hạn mức Token AI, hoặc liên hệ Quản trị viên để được cấp thêm Token.';

function formatQuotaExceededReply(q: { planName?: string; message?: string; tip?: string }): string {
  const cleanTip = String(q.tip || DEFAULT_QUOTA_TIP).replace(/^Mẹo mở khóa ngay:\s*/i, '').trim();
  return (
    `### ⚠️ Đã hết hạn mức Token AI (${q.planName || 'Gói hiện tại'})\n` +
    `${q.message || 'Tài khoản đã sử dụng hết số Token AI cho phép trong chu kỳ này.'}\n\n` +
    `> 💡 **Mẹo mở khóa ngay:** ${cleanTip}`
  );
}

interface UseCopilotStreamTransportParams {
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  inputMessage: string;
  setInputMessage: (val: string) => void;
  pendingAttachments: ChatAttachment[];
  setPendingAttachments: React.Dispatch<React.SetStateAction<ChatAttachment[]>>;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  isLoadingRef: React.MutableRefObject<boolean>;
  lastLocalMutationAtRef: React.MutableRefObject<number>;
  currentScreen: ScreenId;
  screenLabel: string;
  userName: string;
  currentUser: UserProfile | null;
  activeBook: any;
  uploadedBooks: any[];
  effectiveActiveQuestion: Question | null;
  questions: Question[];
}

export function useCopilotStreamTransport(p: UseCopilotStreamTransportParams) {
  const [isLoading, setIsLoading] = useState(false);
  const [streamStatus, setStreamStatus] = useState('');
  const [streamingBotMsgId, setStreamingBotMsgId] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const handleStopStreaming = useCallback(() => {
    p.lastLocalMutationAtRef.current = Date.now();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    quantaRecoveryBus.requestAbort();
    p.isLoadingRef.current = false;
    setIsLoading(false);
    setStreamStatus('');
    setStreamingBotMsgId(null);
  }, [p.isLoadingRef, p.lastLocalMutationAtRef]);

  const handleSendMessage = useCallback(
    async (
      onAfterReply: (
        userText: string,
        replyContent: string,
        structuredActions?: QuantaAction[],
        botMsgId?: string
      ) => void,
      textToSend?: string,
      attachmentsOverride?: ChatAttachment[],
      extraContext?: Record<string, any>
    ) => {
      const text = (textToSend || p.inputMessage).trim();
      const attachmentsToSend = attachmentsOverride ? [...attachmentsOverride] : textToSend ? [] : [...p.pendingAttachments];
      if ((!text && attachmentsToSend.length === 0) || p.isLoadingRef.current || isLoading) return;

      if (text === '💎 Nâng cấp gói PRO ngay') {
        window.dispatchEvent(new CustomEvent('quizgen:open-pricing-modal'));
        return;
      }

      const isRecoveryWake = text.startsWith('[QUANTA_INCIDENT_RECOVERY]');
      if (!isRecoveryWake) quantaRecoveryBus.resetRecoveryAttempts();

      p.isLoadingRef.current = true;
      p.lastLocalMutationAtRef.current = Date.now();
      if (!isRecoveryWake) {
        p.setMessages((prev) => [
          ...prev,
          {
            id: `usr-${Date.now()}`,
            role: 'user',
            content: text || '(Đã gửi tệp đính kèm)',
            attachments: attachmentsToSend.length > 0 ? attachmentsToSend : undefined,
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          },
        ]);
      }
      if (!textToSend) {
        p.setInputMessage('');
        p.setPendingAttachments([]);
        if (p.textareaRef.current) p.textareaRef.current.style.height = 'auto';
      }
      setIsLoading(true);
      setStreamStatus(isRecoveryWake ? 'Đang kiểm tra trạng thái trên màn hình...' : 'Đang kết nối Quanta...');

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
          if (p.isLoadingRef.current) {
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
          messages: p.messages,
          attachments: attachmentsToSend,
          currentScreen: p.currentScreen,
          screenLabel: p.screenLabel,
          userName: p.userName,
          currentUser: p.currentUser,
          activeBook: p.activeBook,
          uploadedBooks: p.uploadedBooks,
          effectiveActiveQuestion: p.effectiveActiveQuestion,
          questions: p.questions,
          extraContext,
        });

        let streamReceivedAnyEvent = false;
        let streamHttpStatus: number | undefined;
        let result: StreamReplyResult = {
          replyContent: '', suggestions: [], structuredActions: [], ragSources: [],
          streamedSuccessfully: false, receivedAnyEvent: false, httpStatus: undefined,
        };

        try {
          result = await streamCopilotReply({
            requestBody, signal: controller.signal, botMsgId, setStreamStatus, setMessages: p.setMessages,
            onActivity: resetWatchdog,
            onEventReceived: () => { streamReceivedAnyEvent = true; },
            onHttpStatus: (st) => { streamHttpStatus = st; },
          });
        } catch (streamErr: any) {
          if (streamErr?.name === 'AbortError') throw streamErr;
        }

        const anyEvent = result.receivedAnyEvent || streamReceivedAnyEvent;
        const effectiveStatus = result.httpStatus ?? streamHttpStatus;

        if (result.quotaExceededDetail) {
          result.replyContent = formatQuotaExceededReply(result.quotaExceededDetail);
          result.suggestions = ['💎 Nâng cấp gói PRO ngay', '📞 Liên hệ Admin cấp thêm Token'];
          p.setMessages((prev) => [
            ...prev.filter((m) => m.id !== botMsgId),
            {
              id: botMsgId, role: 'assistant', content: result.replyContent, actions: [], ragSources: [],
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              suggestedActions: result.suggestions,
            },
          ]);
        } else if (!result.streamedSuccessfully) {
          clearTimeout(statusProgressTimer);
          const canFallbackToSyncChat = !anyEvent && (!effectiveStatus || effectiveStatus === 404 || effectiveStatus === 405);
          if (canFallbackToSyncChat) {
            setStreamStatus('Đang kết nối qua kênh phản hồi trực tiếp...');
            const res = await apiClient.fetch(`${API_BASE}/ai/chat`, {
              method: 'POST', headers: { 'Content-Type': 'application/json' }, body: requestBody, signal: controller.signal,
            });
            if (res.ok) {
              const data = await res.json();
              result.replyContent = data.reply || 'Đã ghi nhận yêu cầu của Thầy/Cô.';
              result.suggestions = data.suggestedActions || [];
              result.structuredActions = Array.isArray(data.actions) ? data.actions : [];
              result.ragSources = Array.isArray(data.ragSources) ? data.ragSources : [];
              if (typeof data.traceId === 'string' && data.traceId) result.traceId = data.traceId;
            } else if (res.status === 429) {
              const errData = await res.json().catch(() => ({}));
              const q = errData?.detail && typeof errData.detail === 'object' ? errData.detail : null;
              if (q?.code === 'TOKEN_QUOTA_EXCEEDED') {
                result.replyContent = formatQuotaExceededReply(q);
                result.suggestions = ['💎 Nâng cấp gói PRO ngay', '📞 Liên hệ Admin cấp thêm Token'];
              } else {
                result.replyContent = (typeof errData?.detail === 'string' ? errData.detail : '') || 'Hệ thống AI đang quá tải tạm thời.';
              }
            } else {
              result.replyContent = 'Hệ thống AI đang xử lý lưu lượng cao. Thầy/Cô vui lòng thử lại sau giây lát.';
            }
          } else if (effectiveStatus === 403) {
            result.replyContent = '⚠️ *Phân hệ Quanta AI Copilot hiện đang tạm đóng hoặc bảo trì.*';
          } else if (effectiveStatus === 429) {
            result.replyContent = '⚠️ *Hệ thống AI đang chạm giới hạn tốc độ tạm thời. Vui lòng chờ 15–30 giây rồi thử lại.*';
          } else if (anyEvent) {
            const partial = (result.replyContent || '').trim();
            result.replyContent = partial
              ? `${partial}\n\n⚠️ *Kết nối luồng phản hồi bị gián đoạn giữa chừng.*`
              : '⚠️ *Kết nối luồng phản hồi tới Quanta bị ngắt giữa chừng. Thầy/Cô vui lòng thử lại.*';
          } else {
            result.replyContent = '⚠️ *Máy chủ AI đang bận hoặc tạm gián đoạn kết nối. Vui lòng thử lại sau giây lát.*';
          }

          if (/thanh toán|nạp tiền|lỗi|support|hỗ trợ|liên hệ|hotline|zalo|gói|tiền/i.test(text) && result.suggestions.length === 0) {
            result.suggestions = [`📞 Zalo Hotline: ${SUPPORT_CONFIG.zaloPhone}`, `📧 ${SUPPORT_CONFIG.supportEmail}`, '💳 Hướng dẫn đối soát'];
          }

          p.lastLocalMutationAtRef.current = Date.now();
          p.setMessages((prev) => [
            ...prev.filter((m) => m.id !== botMsgId),
            {
              id: botMsgId, role: 'assistant', content: result.replyContent,
              actions: result.structuredActions, ragSources: result.ragSources, traceId: result.traceId,
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              suggestedActions: result.suggestions,
            },
          ]);
        }

        p.lastLocalMutationAtRef.current = Date.now();
        onAfterReply(text, result.replyContent, result.structuredActions, botMsgId);
      } catch (err: any) {
        p.lastLocalMutationAtRef.current = Date.now();
        if (err?.name === 'AbortError' || controller.signal.aborted) {
          const isTimeout = isWatchdogTimeout || controller.signal.reason === 'timeout';
          const cancelMsgContent = isTimeout
            ? '⚠️ *Phản hồi từ máy chủ bị gián đoạn hoặc quá thời gian xử lý.*'
            : '⏹️ *Đã dừng phản hồi theo yêu cầu của Thầy/Cô.*';
          p.setMessages((prev) =>
            prev.some((m) => m.id === botMsgId)
              ? prev.map((m) =>
                  m.id !== botMsgId || (m.content || '').includes(cancelMsgContent)
                    ? m
                    : { ...m, content: (m.content || '').trim() ? `${(m.content || '').trim()}\n\n${cancelMsgContent}` : cancelMsgContent }
                )
              : [...prev, { id: botMsgId, role: 'assistant', content: cancelMsgContent, timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) }]
          );
          return;
        }
        p.setMessages((prev) => [...prev, buildCopilotErrorMessage(text)]);
      } finally {
        clearTimeout(statusProgressTimer);
        if (watchdogTimer) clearTimeout(watchdogTimer);
        abortControllerRef.current = null;
        p.isLoadingRef.current = false;
        setIsLoading(false);
        setStreamStatus('');
        setStreamingBotMsgId(null);
      }
    },
    [p.inputMessage, p.pendingAttachments, isLoading, p.messages, p.currentScreen, p.screenLabel, p.userName, p.currentUser, p.activeBook, p.uploadedBooks, p.effectiveActiveQuestion, p.questions]
  );

  return {
    isLoading,
    streamStatus,
    streamingBotMsgId,
    handleStopStreaming,
    handleSendMessage,
  };
}
