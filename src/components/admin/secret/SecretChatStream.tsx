import React from 'react';
import {
  Copy,
  Check,
  ChevronRight,
  ThumbsUp,
  ThumbsDown,
} from 'lucide-react';
import { ChatMessage, LiveFeedEvent, renderMarkdownContent } from './secretMarkdown';

interface SecretChatStreamProps {
  chatMessages: ChatMessage[];
  liveActions: LiveFeedEvent[];
  copiedId: string | null;
  isThinkingExpanded: boolean;
  setIsThinkingExpanded: (v: boolean) => void;
  isAgentWorking: boolean;
  onCopyText: (id: string, text?: string) => void;
  onScroll: (e: React.UIEvent<HTMLDivElement>) => void;
  chatContainerRef: React.RefObject<HTMLDivElement>;
  chatEndRef: React.RefObject<HTMLDivElement>;
}

export const SecretChatStream: React.FC<SecretChatStreamProps> = ({
  chatMessages,
  liveActions,
  copiedId,
  isThinkingExpanded,
  setIsThinkingExpanded,
  isAgentWorking,
  onCopyText,
  onScroll,
  chatContainerRef,
  chatEndRef,
}) => (
  <div
    ref={chatContainerRef}
    onScroll={onScroll}
    className="relative flex-1 overflow-y-auto overflow-x-hidden px-3.5 py-4 space-y-5 select-text bg-[#09090b]"
  >
    {chatMessages.map((msg, idx) => {
      const isUser = msg.sender === 'user';
      const isLastAgentMsg = !isUser && idx === chatMessages.length - 1;

      if (isUser) {
        return (
          <div key={msg.id} className="flex flex-col items-end space-y-1.5 max-w-[85%] ml-auto min-w-0">
            <div className="bg-[#18181b] border border-zinc-800 text-zinc-100 rounded-2xl px-4 py-3 text-[13px] leading-relaxed font-sans shadow-sm break-words [overflow-wrap:anywhere] max-w-full whitespace-pre-wrap select-text">
              {msg.text}

              {msg.imageUrl && (
                <div className="mt-2.5">
                  <img
                    src={msg.imageUrl}
                    alt="Ảnh gửi kèm"
                    className="max-h-56 rounded-xl object-cover border border-zinc-700 shadow-md"
                  />
                </div>
              )}
            </div>

            <div className="flex items-center gap-2 text-[10px] font-mono text-zinc-500 pr-1">
              <span>{msg.timestamp || 'Vừa xong'}</span>
              <button
                type="button"
                data-testid={`admin-secret-user-copy-${msg.id}-btn`}
                onClick={() => onCopyText(msg.id, msg.text)}
                className="text-zinc-600 hover:text-zinc-300 transition-colors p-0.5 cursor-pointer"
                title="Sao chép"
              >
                {copiedId === msg.id ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
              </button>
            </div>
          </div>
        );
      }

      return (
        <div key={msg.id} className="flex flex-col items-start space-y-2 w-full max-w-full min-w-0 pr-1 overflow-hidden">
          {isLastAgentMsg && liveActions.length > 0 && (
            <div className="py-0.5 w-full">
              <button
                type="button"
                data-testid={`admin-secret-thinking-toggle-${msg.id}-btn`}
                onClick={() => setIsThinkingExpanded(!isThinkingExpanded)}
                className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200 font-mono py-1 cursor-pointer select-none group"
              >
                <span className="text-zinc-400 font-medium">Worked for 18s</span>
                <ChevronRight
                  className={`w-3.5 h-3.5 text-zinc-500 group-hover:text-zinc-300 transition-transform duration-200 ${
                    isThinkingExpanded ? 'rotate-90 text-emerald-400' : ''
                  }`}
                />
              </button>

              {isThinkingExpanded && (
                <div className="mt-2 ml-1 pl-3 border-l-2 border-zinc-800 space-y-1.5 py-1 font-mono text-[11px] leading-relaxed select-text">
                  {liveActions.slice(-12).map((act) => (
                    <div key={act.id} className="flex items-start gap-2 py-0.5">
                      <span
                        className={`px-1 py-0.5 rounded text-[9px] font-bold shrink-0 ${
                          act.category === 'code'
                            ? 'bg-amber-950/80 text-amber-300 border border-amber-900/60'
                            : act.category === 'terminal'
                            ? 'bg-sky-950/80 text-sky-300 border border-sky-900/60'
                            : 'bg-zinc-800 text-zinc-400'
                        }`}
                      >
                        {act.category === 'code' ? 'CODE' : act.category === 'terminal' ? 'TERM' : 'SYS'}
                      </span>
                      <div className="min-w-0 flex-1 truncate">
                        <span className="text-zinc-300 font-medium">{act.title}</span>
                        {act.command && <span className="ml-1 text-zinc-500 font-mono text-[10px]">({act.command})</span>}
                      </div>
                      <span className="text-zinc-600 text-[10px] shrink-0 font-mono">{act.timestamp}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="text-[13px] text-zinc-200 leading-[1.65] font-sans break-words w-full space-y-2 select-text">
            {renderMarkdownContent(msg.text)}
          </div>

          <div className="flex items-center gap-3 text-[11px] font-mono text-zinc-500 pt-1">
            <span>{msg.timestamp || 'Vừa xong'}</span>
            <button
              type="button"
              data-testid={`admin-secret-agent-copy-${msg.id}-btn`}
              onClick={() => onCopyText(msg.id, msg.text)}
              className="text-zinc-600 hover:text-zinc-300 transition-colors p-0.5 cursor-pointer"
              title="Sao chép nội dung"
            >
              {copiedId === msg.id ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              data-testid={`admin-secret-agent-like-${msg.id}-btn`}
              className="text-zinc-600 hover:text-zinc-300 transition-colors p-0.5 cursor-pointer"
              title="Hài lòng"
            >
              <ThumbsUp className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              data-testid={`admin-secret-agent-dislike-${msg.id}-btn`}
              className="text-zinc-600 hover:text-zinc-300 transition-colors p-0.5 cursor-pointer"
              title="Chưa hài lòng"
            >
              <ThumbsDown className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      );
    })}

    {isAgentWorking && (
      <div className="flex flex-col items-start space-y-1.5 w-full max-w-full min-w-0 pr-1 overflow-hidden py-1">
        <button
          type="button"
          data-testid="admin-secret-live-thinking-toggle-btn"
          onClick={() => setIsThinkingExpanded(!isThinkingExpanded)}
          className="flex items-center gap-2 text-xs text-zinc-300 hover:text-white font-mono py-1 cursor-pointer select-none group"
        >
          <span className="font-semibold text-zinc-200">Thinking</span>
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
          <ChevronRight
            className={`w-3.5 h-3.5 text-zinc-500 group-hover:text-zinc-300 transition-transform duration-200 ${
              isThinkingExpanded ? 'rotate-90 text-emerald-400' : ''
            }`}
          />
        </button>

        {isThinkingExpanded && (
          <div className="mt-1 ml-1 pl-3 border-l-2 border-emerald-500/50 space-y-1.5 py-1 font-mono text-[11px] leading-relaxed select-text w-full">
            {liveActions.length === 0 ? (
              <div className="text-zinc-500 italic text-[11px]">Đang phân tích và xử lý lệnh trên laptop...</div>
            ) : (
              liveActions.slice(-15).map((act) => (
                <div key={act.id} className="flex items-start gap-2 py-0.5">
                  <span
                    className={`px-1 py-0.5 rounded text-[9px] font-bold shrink-0 ${
                      act.category === 'code'
                        ? 'bg-amber-950/80 text-amber-300 border border-amber-900/60'
                        : act.category === 'terminal'
                        ? 'bg-sky-950/80 text-sky-300 border border-sky-900/60'
                        : 'bg-zinc-800 text-zinc-400'
                    }`}
                  >
                    {act.category === 'code' ? 'CODE' : act.category === 'terminal' ? 'TERM' : 'SYS'}
                  </span>
                  <div className="min-w-0 flex-1 truncate">
                    <span className="text-zinc-200 font-medium">{act.title}</span>
                    {act.command && <span className="ml-1 text-emerald-400/80 font-mono text-[10px]">({act.command})</span>}
                  </div>
                  <span className="text-zinc-600 text-[10px] shrink-0 font-mono">{act.timestamp}</span>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    )}

    <div ref={chatEndRef} />
  </div>
);
