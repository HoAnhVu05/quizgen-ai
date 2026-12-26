import React from 'react';
import { Bot, User, Copy, Check, BookOpen, FileText, ThumbsUp, ThumbsDown, RotateCcw } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { ScreenId } from '../../types';
import {
  QuantaMarkdownRenderer,
  SupportTicketActionData,
  ExamBlueprintActionData,
  PatchQuestionActionData,
  ImportExamActionData,
} from '../QuantaMarkdownRenderer';
import { ChatMessage } from './types';
import { apiClient, API_BASE } from '../../services/apiClient';

const resolveAttachmentSrc = (url?: string, data?: string): string | undefined => {
  if (url) {
    if (url.startsWith('http') || url.startsWith('data:')) return url;
    if (url.startsWith('/api/v1')) return `${API_BASE.replace(/\/api\/v1$/, '')}${url}`;
    return `${API_BASE}${url}`;
  }
  return data;
};

interface CopilotMessageListProps {
  chatContainerRef: React.RefObject<HTMLDivElement>;
  messagesEndRef: React.RefObject<HTMLDivElement>;
  messages: ChatMessage[];
  isLoading: boolean;
  streamStatus: string;
  streamingBotMsgId?: string | null;
  copiedId: string | null;
  hasMoreHistory?: boolean;
  isLoadingOlder?: boolean;
  onLoadOlderHistory?: () => void;
  onScroll?: () => void;
  onMediaLoad?: () => void;
  onCopy: (id: string, text: string) => void;
  onRetryMessage?: (msg: ChatMessage) => void;
  onSelectSuggestion: (action: string) => void;
  onNavigate?: (screen: ScreenId) => void;
  onSubmitTicket: (data: SupportTicketActionData) => Promise<boolean> | void;
  onAutoGenerateExam: (data: ExamBlueprintActionData) => Promise<void> | void;
  onPatchQuestion: (data: PatchQuestionActionData) => Promise<boolean> | void;
  onImportExam: (data: ImportExamActionData, targetScreen?: ScreenId) => Promise<boolean> | void;
  onSelectDisambiguation?: (sessionId: string, choiceId: string, label: string) => void;
}

export const formatMessageTimestamp = (m: ChatMessage): string => {
  if (m.createdAt) {
    const parsed = new Date(m.createdAt);
    if (!Number.isNaN(parsed.getTime())) {
      const dd = String(parsed.getDate()).padStart(2, '0');
      const mm = String(parsed.getMonth() + 1).padStart(2, '0');
      const dateStr = `${dd}/${mm}`;
      const timeStr = m.timestamp || parsed.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
      return `${dateStr} · ${timeStr}`;
    }
  }
  return m.timestamp || '';
};

export const CopilotMessageList: React.FC<CopilotMessageListProps> = ({
  chatContainerRef,
  messagesEndRef,
  messages,
  isLoading,
  streamStatus,
  streamingBotMsgId = null,
  copiedId,
  hasMoreHistory = false,
  isLoadingOlder = false,
  onLoadOlderHistory,
  onScroll,
  onMediaLoad,
  onCopy,
  onRetryMessage,
  onSelectSuggestion,
  onNavigate,
  onSubmitTicket,
  onAutoGenerateExam,
  onPatchQuestion,
  onImportExam,
  onSelectDisambiguation,
}) => {
  const { quantaLogoUrl } = useTheme();
  const [feedbackVotes, setFeedbackVotes] = React.useState<Record<string, 'up' | 'down'>>({});

  const submitMessageFeedback = (msg: ChatMessage, vote: 'up' | 'down') => {
    if (!msg.traceId) return;
    setFeedbackVotes((prev) => ({ ...prev, [msg.id]: vote }));
    void apiClient
      .fetch(`${API_BASE}/ai/chat/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ traceId: msg.traceId, vote }),
      })
      .catch(() => {});
  };

  let lastAssistantIdx = -1;
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === 'assistant') {
      lastAssistantIdx = i;
      break;
    }
  }
  const streamingBubbleHasContent = Boolean(
    streamingBotMsgId &&
      messages.some((m) => m.id === streamingBotMsgId && (m.content || '').trim().length > 0)
  );

  return (
    <div
      ref={chatContainerRef}
      onScroll={onScroll}
      className="flex-1 p-3.5 overflow-y-auto space-y-3 bg-[#f8fafc] text-xs"
    >
      {hasMoreHistory && onLoadOlderHistory && (
        <div className="flex justify-center pb-1">
          <button
            type="button"
            data-testid="copilot-load-older-btn"
            disabled={isLoadingOlder || isLoading}
            onClick={onLoadOlderHistory}
            className="px-3 py-1 rounded-full bg-white hover:bg-slate-100 text-slate-600 border border-slate-200 text-[11px] font-medium shadow-2xs transition-colors disabled:opacity-50 cursor-pointer"
          >
            {isLoadingOlder ? 'Đang tải tin cũ hơn...' : 'Tải tin nhắn cũ hơn'}
          </button>
        </div>
      )}
      {messages.map((m, mIdx) => {
        const isUser = m.role === 'user';
        const activeVote = feedbackVotes[m.id] || m.userFeedback;
        return (
          <div key={m.id} className={`group/msg flex gap-2 items-start ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
            <div
              className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-white text-[10px] overflow-hidden ${
                isUser ? 'bg-slate-700' : quantaLogoUrl ? 'bg-transparent' : 'bg-[#008689]'
              }`}
            >
              {isUser ? (
                <User className="w-3.5 h-3.5" />
              ) : quantaLogoUrl ? (
                <img src={quantaLogoUrl} alt="Quanta" className="w-full h-full object-contain" />
              ) : (
                <Bot className="w-3.5 h-3.5" />
              )}
            </div>

            <div className={`max-w-[85%] flex flex-col space-y-1.5 ${isUser ? 'items-end' : 'items-start'}`}>
              {isUser && m.attachments && m.attachments.length > 0 && (() => {
                const imgAtts = m.attachments.filter((att) => att.mimeType?.startsWith('image/') && (att.url || att.data));
                const docAtts = m.attachments.filter((att) => !(att.mimeType?.startsWith('image/') && (att.url || att.data)));
                return (
                  <>
                    {imgAtts.length > 0 && (
                      <div className="flex flex-wrap justify-end gap-1.5">
                        {imgAtts.map((att, aIdx) => (
                          <img
                            key={att.id || aIdx}
                            src={resolveAttachmentSrc(att.url, att.data)}
                            alt={att.name}
                            onLoad={onMediaLoad}
                            className="max-h-48 min-h-[48px] rounded-xl border border-slate-200/80 object-cover shadow-2xs"
                          />
                        ))}
                      </div>
                    )}
                    {docAtts.length > 0 && (
                      <div className="flex flex-wrap justify-end gap-1.5">
                        {docAtts.map((att, aIdx) => (
                          <span
                            key={att.id || aIdx}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 text-[11px] font-medium shadow-2xs"
                          >
                            <FileText className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                            <span className="truncate max-w-[180px]">{att.name}</span>
                          </span>
                        ))}
                      </div>
                    )}
                  </>
                );
              })()}

              {(!isUser || Boolean((m.content || '').trim())) && (
              <div
                className={`p-3 rounded-2xl leading-relaxed shadow-sm relative group ${
                  isUser
                    ? 'bg-[#008689] text-white rounded-tr-none whitespace-pre-wrap break-words pr-8'
                    : 'bg-white text-slate-800 border border-slate-200/80 rounded-tl-none'
                }`}
              >
                {isUser ? (
                  m.content
                ) : (
                  <QuantaMarkdownRenderer
                    content={m.content}
                    actions={m.actions}
                    onNavigate={onNavigate}
                    onSubmitTicket={onSubmitTicket}
                    onAutoGenerateExam={onAutoGenerateExam}
                    onPatchQuestion={onPatchQuestion}
                    onImportExam={onImportExam}
                    onSelectDisambiguation={onSelectDisambiguation}
                  />
                )}

                {Boolean((m.content || '').trim()) && (
                  <button
                    type="button"
                    data-testid={`copilot-msg-copy-btn-${m.id}`}
                    onClick={(e) => {
                      e.currentTarget.blur();
                      onCopy(m.id, m.content);
                    }}
                    title={isUser ? 'Sao chép tin nhắn' : 'Sao chép câu trả lời'}
                    className={`absolute top-2 right-2 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 p-1 rounded transition-opacity cursor-pointer ${
                      isUser
                        ? 'bg-white/15 hover:bg-white/25 text-white'
                        : 'bg-slate-100 hover:bg-slate-200 text-slate-600'
                    }`}
                  >
                    {copiedId === m.id ? (
                      <Check className={`w-3 h-3 ${isUser ? 'text-emerald-200' : 'text-emerald-600'}`} />
                    ) : (
                      <Copy className="w-3 h-3" />
                    )}
                  </button>
                )}
              </div>
              )}

              {!isUser && m.ragSources && m.ragSources.length > 0 && (
                <div className="flex flex-wrap gap-1 px-0.5">
                  {m.ragSources.slice(0, 4).map((src, sIdx) => (
                    <span
                      key={sIdx}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200/70 text-[10px] font-medium"
                      title={src.chapter || src.documentName}
                    >
                      <BookOpen className="w-2.5 h-2.5 shrink-0" />
                      <span className="truncate max-w-[140px]">{src.documentName}</span>
                      <span className="text-teal-600 font-bold">· Tr.{src.pageNumber}</span>
                    </span>
                  ))}
                </div>
              )}

              {(Boolean(formatMessageTimestamp(m)) ||
                (!isUser && Boolean(m.traceId)) ||
                (isUser && Boolean(onRetryMessage) && Boolean((m.content || '').trim()))) && (
                <div className={`flex items-center gap-2 text-[10px] text-slate-400 px-1 ${isUser ? 'justify-end' : 'justify-between'}`}>
                  {isUser &&
                    onRetryMessage &&
                    Boolean((m.content || '').trim()) &&
                    !m.content.startsWith('🛠️ [Bán theo dõi]') && (
                      <button
                        type="button"
                        data-testid={`copilot-msg-retry-btn-${m.id}`}
                        disabled={isLoading}
                        onClick={() => onRetryMessage(m)}
                        title="Hỏi lại câu này"
                        className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md border border-slate-200/80 bg-white/90 text-slate-500 hover:text-[#008689] hover:border-[#008689]/40 hover:bg-[#e0f7fa]/60 transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                          mIdx === messages.length - 1 && !isLoading
                            ? 'opacity-90 pointer-events-auto'
                            : 'opacity-0 pointer-events-none group-hover/msg:opacity-100 group-hover/msg:pointer-events-auto focus-visible:opacity-100 focus-visible:pointer-events-auto'
                        }`}
                      >
                        <RotateCcw className="w-2.5 h-2.5" />
                        <span>Hỏi lại</span>
                      </button>
                    )}
                  {Boolean(formatMessageTimestamp(m)) && <span>{formatMessageTimestamp(m)}</span>}
                  {!isUser && m.traceId && m.id !== streamingBotMsgId && (
                    <span
                      className="inline-flex items-center gap-1 transition-opacity duration-150 opacity-0 pointer-events-none group-hover/msg:opacity-100 group-hover/msg:pointer-events-auto"
                    >
                      <button
                        type="button"
                        data-testid={`copilot-msg-thumbs-up-btn-${m.id}`}
                        onClick={(e) => {
                          e.currentTarget.blur();
                          submitMessageFeedback(m, 'up');
                        }}
                        title="Câu trả lời chính xác, hữu ích"
                        className={`bg-transparent border-0 p-1 rounded hover:bg-slate-100/70 transition-colors cursor-pointer focus-visible:opacity-100 focus-visible:pointer-events-auto ${
                          activeVote === 'up'
                            ? 'text-emerald-600'
                            : 'text-slate-400 hover:text-slate-600'
                        }`}
                      >
                        <ThumbsUp className={`w-3.5 h-3.5 ${activeVote === 'up' ? 'fill-current' : ''}`} />
                      </button>
                      <button
                        type="button"
                        data-testid={`copilot-msg-thumbs-down-btn-${m.id}`}
                        onClick={(e) => {
                          e.currentTarget.blur();
                          submitMessageFeedback(m, 'down');
                        }}
                        title="Báo cáo câu trả lời chưa đạt để cải thiện Quanta"
                        className={`bg-transparent border-0 p-1 rounded hover:bg-slate-100/70 transition-colors cursor-pointer focus-visible:opacity-100 focus-visible:pointer-events-auto ${
                          activeVote === 'down'
                            ? 'text-rose-600'
                            : 'text-slate-400 hover:text-slate-600'
                        }`}
                      >
                        <ThumbsDown className={`w-3.5 h-3.5 ${activeVote === 'down' ? 'fill-current' : ''}`} />
                      </button>
                    </span>
                  )}
                </div>
              )}

              {!isUser && mIdx === lastAssistantIdx && m.suggestedActions && m.suggestedActions.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {m.suggestedActions.map((action, idx) => (
                    <button
                      key={idx}
                      type="button"
                      data-testid={`copilot-suggestion-btn-${m.id}-${idx}`}
                      disabled={isLoading}
                      onClick={() => onSelectSuggestion(action)}
                      className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-white hover:bg-[#e0f7fa] text-slate-700 hover:text-[#008689] border border-slate-200 hover:border-[#008689]/40 shadow-2xs transition-all active:scale-95 text-left"
                    >
                      {action}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        );
      })}

      {isLoading && !streamingBubbleHasContent && (
        <div className="flex gap-2 items-start">
          <div
            className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-white overflow-hidden ${
              quantaLogoUrl ? 'bg-transparent' : 'bg-[#008689]'
            }`}
          >
            {quantaLogoUrl ? (
              <img src={quantaLogoUrl} alt="Quanta" className="w-full h-full object-contain" />
            ) : (
              <Bot className="w-3.5 h-3.5" />
            )}
          </div>
          <div className="px-3.5 py-2.5 rounded-2xl rounded-tl-none bg-white border border-slate-200 shadow-sm flex items-center gap-1.5 text-slate-500 text-xs">
            <span>{streamStatus || 'Quanta đang tra cứu tài liệu & suy nghĩ'}</span>
            <span className="flex gap-1 items-center">
              <span className="w-1.5 h-1.5 rounded-full bg-[#008689] animate-bounce" />
              <span className="w-1.5 h-1.5 rounded-full bg-[#008689] animate-bounce [animation-delay:0.2s]" />
              <span className="w-1.5 h-1.5 rounded-full bg-[#008689] animate-bounce [animation-delay:0.4s]" />
            </span>
          </div>
        </div>
      )}

      <div ref={messagesEndRef} />
    </div>
  );
};
