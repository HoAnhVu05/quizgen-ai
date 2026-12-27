import React from 'react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { ScreenId, UserProfile, Question } from '../../types';
import { quantaUIDispatcher } from '../../services/quantaUIDispatcher';
import { QuantaAction, SupportTicketActionData } from '../QuantaMarkdownRenderer';
import { ChatAttachment, ChatMessage } from './types';
import { collectVisibleTestIds } from './copilotDomCollector';

export const buildCopilotRequestBody = (params: {
  text: string; messages: ChatMessage[]; attachments: ChatAttachment[];
  currentScreen: ScreenId; screenLabel: string; userName: string;
  currentUser: UserProfile | null; activeBook: any; uploadedBooks: any[];
  effectiveActiveQuestion: Question | null; questions?: Question[]; extraContext?: Record<string, any>;
}): string => {
  const { text, messages, attachments, currentScreen, screenLabel, userName, currentUser, activeBook, uploadedBooks, effectiveActiveQuestion, questions = [], extraContext } = params;

  const { visibleTestIds, disabledTestIds } = collectVisibleTestIds();
  return JSON.stringify({
    message: text,
    history: messages.slice(-12).map((m) => ({
      role: m.role,
      content: m.content,
      ...(Array.isArray(m.attachments) && m.attachments.length > 0
        ? {
            attachments: m.attachments.slice(0, 5).map((a) => ({
              id: a.id, name: a.name, mimeType: a.mimeType, size: a.size,
              ...(a.url ? { url: a.url } : {}),
            })),
          }
        : {}),
    })),
    context: {
      currentScreen,
      screenLabel,
      userName,
      userEmail: currentUser?.email || null,
      academicTitle: currentUser?.academicTitle || null,
      documentId: activeBook?.id || null,
      documentName: activeBook?.name || null,
      documentPages: activeBook?.totalPages || null,
      uiSnapshot: quantaUIDispatcher.getSnapshot(),
      visibleTestIds,
      disabledTestIds,
      allDocuments: uploadedBooks.map((b: any) => ({
        id: b.id,
        name: b.name,
        totalPages: b.totalPages,
        chaptersCount: b.chaptersCount,
      })),
      workspaceQuestions:
        questions && questions.length > 0
          ? questions.slice(0, 100).map((q) => ({
              id: q.id,
              question: q.question,
              options: q.options,
              correctAnswerId: q.correctAnswerId,
              explanation: q.explanation,
              bloomLevel: q.bloomLevel,
              chapter: q.chapter,
              status: q.status,
            }))
          : [],
      activeQuestion: effectiveActiveQuestion
        ? {
            id: effectiveActiveQuestion.id,
            question: effectiveActiveQuestion.question,
            bloomLevel: effectiveActiveQuestion.bloomLevel,
            correctAnswerId: effectiveActiveQuestion.correctAnswerId,
            explanation: effectiveActiveQuestion.explanation,
            options: effectiveActiveQuestion.options,
          }
        : null,
      ...(extraContext || {}),
    },
    attachments: attachments.map((a) => ({
      name: a.name,
      mimeType: a.mimeType,
      size: a.size,
      data: a.data,
      textContent: a.textContent,
    })),
  });
};

export const readChatFiles = async (
  fileList: FileList | File[],
  existingCount: number,
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void
): Promise<ChatAttachment[]> => {
  const filesArr = Array.from(fileList);
  const nextAttachments: ChatAttachment[] = [];

  for (const file of filesArr) {
    if (existingCount + nextAttachments.length >= 5) {
      onShowToast?.('warning', 'Giới hạn tệp đính kèm', 'Chỉ có thể đính kèm tối đa 5 tệp mỗi lượt gửi.');
      break;
    }

    const mime = file.type || '';
    const lowerName = file.name.toLowerCase();
    const isImage = mime.startsWith('image/') && !mime.includes('svg') && !lowerName.endsWith('.svg');
    const isPdf = mime === 'application/pdf' || lowerName.endsWith('.pdf');
    const isOfficeOrArchive = /\.(docx|doc|xlsx|xls|pptx|ppt|zip)$/i.test(lowerName);
    const isText =
      mime.startsWith('text/') ||
      /\.(txt|md|csv|json|py|ts|tsx|js|jsx|html|css|xml|yaml|yml)$/i.test(lowerName);

    if (!isImage && !isPdf && !isOfficeOrArchive && !isText) {
      onShowToast?.(
        'warning',
        'Định dạng chưa hỗ trợ',
        `Tệp "${file.name}" không thuộc nhóm Ảnh, PDF, Office (DOCX/XLSX/PPTX), ZIP hoặc Văn bản.`
      );
      continue;
    }
    const maxBytes = isPdf || isOfficeOrArchive ? 10 * 1024 * 1024 : 8 * 1024 * 1024;
    if (file.size > maxBytes) {
      onShowToast?.(
        'warning',
        'Tệp quá lớn',
        `Tệp "${file.name}" vượt quá giới hạn ${isPdf || isOfficeOrArchive ? '10MB' : '8MB'}.`
      );
      continue;
    }
    const readAsDataUrl = () =>
      new Promise<string>((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => resolve('');
        reader.readAsDataURL(file);
      });

    if (isText) {
      const [textContent, dataUrl] = await Promise.all([
        new Promise<string>((resolve) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ''));
          reader.onerror = () => resolve('');
          reader.readAsText(file);
        }),
        readAsDataUrl(),
      ]);
      nextAttachments.push({
        id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: file.name,
        mimeType: mime || 'text/plain',
        size: file.size,
        textContent,
        ...(dataUrl ? { data: dataUrl } : {}),
      });
    } else {
      const dataUrl = await readAsDataUrl();
      nextAttachments.push({
        id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: file.name,
        mimeType: isPdf ? 'application/pdf' : mime || 'application/octet-stream',
        size: file.size,
        data: dataUrl,
      });
    }
  }

  return nextAttachments;
};

interface StreamReplyParams {
  requestBody: string;
  signal: AbortSignal;
  botMsgId: string;
  setStreamStatus: (status: string) => void;
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  onActivity?: () => void;
  onEventReceived?: () => void;
  onHttpStatus?: (status: number) => void;
}

export interface StreamReplyResult {
  replyContent: string;
  suggestions: string[];
  structuredActions: QuantaAction[];
  ragSources: any[];
  traceId?: string;
  streamedSuccessfully: boolean;
  receivedAnyEvent: boolean;
  httpStatus?: number;
  quotaExceededDetail?: any;
}

export const streamCopilotReply = async ({
  requestBody,
  signal,
  botMsgId,
  setStreamStatus,
  setMessages,
  onActivity,
  onEventReceived,
  onHttpStatus,
}: StreamReplyParams): Promise<StreamReplyResult> => {
  let replyContent = '';
  let suggestions: string[] = [];
  let structuredActions: QuantaAction[] = [];
  let ragSources: any[] = [];
  let traceId: string | undefined;
  let streamedSuccessfully = false;
  let receivedAnyEvent = false;

  const streamRes = await apiClient.fetch(`${API_BASE}/ai/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: requestBody,
    signal,
  });

  const httpStatus = streamRes.status;
  onHttpStatus?.(httpStatus);

  if (streamRes.status === 429) {
    try {
      const errJson = await streamRes.json();
      const qDetail = errJson?.detail && typeof errJson.detail === 'object' ? errJson.detail : errJson;
      if (qDetail?.code === 'TOKEN_QUOTA_EXCEEDED') {
        return {
          replyContent,
          suggestions,
          structuredActions,
          ragSources,
          streamedSuccessfully: false,
          receivedAnyEvent,
          httpStatus,
          quotaExceededDetail: qDetail,
        };
      }
    } catch {}
  }
  if (!streamRes.ok || !streamRes.body) {
    return { replyContent, suggestions, structuredActions, ragSources, streamedSuccessfully, receivedAnyEvent, httpStatus };
  }
  onActivity?.();

  const reader = streamRes.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let botBubbleCreated = false;

  const processSseLine = (line: string): StreamReplyResult | null => {
    const trimmed = line.trim();
    if (!trimmed.startsWith('data:')) return null;
    const jsonStr = trimmed.slice(5).trim();
    if (!jsonStr) return null;

    try {
      const ev = JSON.parse(jsonStr);
      receivedAnyEvent = true;
      onEventReceived?.();
      if (ev.type === 'status') {
        setStreamStatus(ev.message || 'Quanta đang xử lý...');
      } else if (ev.type === 'error') {
        replyContent =
          ev.message || ev.reply || 'Hệ thống AI đang bận hoặc chạm giới hạn tạm thời. Vui lòng thử lại sau giây lát.';
        streamedSuccessfully = true;
        if (!botBubbleCreated) {
          botBubbleCreated = true;
          setMessages((prev) => [
            ...prev,
            {
              id: botMsgId,
              role: 'assistant',
              content: replyContent,
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            },
          ]);
        } else {
          setMessages((prev) =>
            prev.map((m) => (m.id === botMsgId ? { ...m, content: replyContent } : m))
          );
        }
        return {
          replyContent,
          suggestions,
          structuredActions,
          ragSources,
          streamedSuccessfully: true,
          receivedAnyEvent: true,
          httpStatus,
        };
      } else if (ev.type === 'chunk') {
        replyContent += ev.text || '';
        if (!botBubbleCreated) {
          botBubbleCreated = true;
          setMessages((prev) => [
            ...prev,
            {
              id: botMsgId,
              role: 'assistant',
              content: replyContent,
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            },
          ]);
        } else {
          setMessages((prev) =>
            prev.map((m) => (m.id === botMsgId ? { ...m, content: replyContent } : m))
          );
        }
      } else if (ev.type === 'done') {
        replyContent = ev.reply || replyContent;
        structuredActions = Array.isArray(ev.actions) ? ev.actions : [];
        suggestions = Array.isArray(ev.suggestedActions) ? ev.suggestedActions : [];
        ragSources = Array.isArray(ev.ragSources) ? ev.ragSources : [];
        traceId = typeof ev.traceId === 'string' && ev.traceId ? ev.traceId : traceId;
        streamedSuccessfully = true;

        if (!botBubbleCreated) {
          botBubbleCreated = true;
          setMessages((prev) => [
            ...prev,
            {
              id: botMsgId,
              role: 'assistant',
              content: replyContent,
              actions: structuredActions,
              suggestedActions: suggestions,
              ragSources,
              traceId,
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            },
          ]);
        } else {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === botMsgId
                ? { ...m, content: replyContent, actions: structuredActions, suggestedActions: suggestions, ragSources, traceId }
                : m
            )
          );
        }
        return {
          replyContent,
          suggestions,
          structuredActions,
          ragSources,
          traceId,
          streamedSuccessfully: true,
          receivedAnyEvent: true,
          httpStatus,
        };
      }
    } catch {}
    return null;
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    onActivity?.();
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    for (const line of lines) {
      const terminalResult = processSseLine(line);
      if (terminalResult) {
        // Khi sự kiện 'done'/'error' đã tới, ngắt kết nối ngay lập tức để tránh bị treo socket keep-alive
        try {
          await reader.cancel();
        } catch {}
        return terminalResult;
      }
    }
  }

  buffer += decoder.decode();
  if (buffer.trim()) {
    for (const line of buffer.split('\n')) {
      const terminalResult = processSseLine(line);
      if (terminalResult) {
        return terminalResult;
      }
    }
  }

  return { replyContent, suggestions, structuredActions, ragSources, streamedSuccessfully, receivedAnyEvent, httpStatus };
};

export const buildCopilotErrorMessage = (userText: string): ChatMessage => {
  const isSupportQuery = /thanh toán|nạp tiền|lỗi|support|hỗ trợ|liên hệ|hotline|zalo|gói|tiền/i.test(userText);
  const supportTicketData: SupportTicketActionData = {
    title: 'Yêu cầu hỗ trợ kỹ thuật & đối soát',
    category: 'payment',
    description: 'Người dùng gửi yêu cầu hỗ trợ sự cố từ khung chat Quanta Copilot.',
    autoSubmit: false,
  };
  const errorContent = isSupportQuery
    ? `Dạ Thầy/Cô đang gặp sự cố thanh toán hoặc cần hỗ trợ kỹ thuật? Quanta đã kích hoạt kênh tiếp nhận khẩn cấp:\n\n` +
      `• **Hotline / Zalo hỗ trợ kỹ thuật:** **0364591363**\n` +
      `• **Email đối soát:** quizgen.ai.team@gmail.com\n\n` +
      `*Thầy/Cô có thể bấm 'Gửi Ticket' ở thẻ bên dưới hoặc nhắn trực tiếp qua Zalo 0364591363 để được xử lý ngay trong 5-15 phút ạ!*`
    : 'Không thể kết nối tới máy chủ AI Copilot. Vui lòng kiểm tra lại dịch vụ hoặc thử các tùy chọn bên dưới.';

  return {
    id: `bot-${Date.now()}`,
    role: 'assistant',
    content: errorContent,
    actions: isSupportQuery ? [{ type: 'support_ticket', data: supportTicketData }] : [],
    timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
    suggestedActions: isSupportQuery
      ? ['📞 Zalo: 0364591363', '📧 quizgen.ai.team@gmail.com', '💳 Đối soát chuyển khoản']
      : ['💡 Thử lại', '📊 Tư vấn ma trận Bloom', '🖨️ Xuất đề thi'],
  };
};
