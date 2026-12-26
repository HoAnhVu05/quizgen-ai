import React, { useEffect, useRef, useState } from 'react';
import { Bot, Loader2, Send, Sparkles, Trash2, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { useTheme } from '../../context/ThemeContext';
import { UserProfile } from '../../types';
import { QuantaMarkdownRenderer } from '../QuantaMarkdownRenderer';
import { useDraggableFab } from '../copilot/useDraggableFab';

interface StudentAiMsg {
  id: string | number;
  role: 'user' | 'assistant';
  content: string;
  visualAid?: {
    type?: string;
    questionId?: string;
    steps?: string[];
  } | null;
  timestamp?: string;
}

export const StudentCopilot: React.FC<{ currentUser: UserProfile; currentScreen?: string }> = ({
  currentUser,
  currentScreen,
}) => {
  const { quantaLogoUrl, quantaLogoSize, currentTheme } = useTheme();
  const [isOpen, setIsOpen] = useState(false);
  const [sebExamActive, setSebExamActive] = useState(
    () => typeof document !== 'undefined' && document.body.dataset.sebExamActive === 'true'
  );
  const [messages, setMessages] = useState<StudentAiMsg[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [contextInfo, setContextInfo] = useState<{ questionId?: string; questionContext?: string }>({});
  const scrollRef = useRef<HTMLDivElement>(null);

  const { fabElementRef, snapSide, isCurrentlyDragging, fabStyle, handlePointerDown } = useDraggableFab({
    onOpenChat: () => setIsOpen(true),
    currentScreen,
  });

  useEffect(() => {
    if (!currentUser?.email) return;
    void apiClient
      .fetch(`${API_BASE}/student/ai/history?student_email=${encodeURIComponent(currentUser.email)}`)
      .then(async (res) => {
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data?.messages)) setMessages(data.messages);
        }
      })
      .catch(() => {});
  }, [currentUser?.email]);

  useEffect(() => {
    const onSebState = (ev: Event) => {
      const active = Boolean((ev as CustomEvent)?.detail?.active);
      setSebExamActive(active);
      if (active) setIsOpen(false);
    };
    window.addEventListener('quizgen:seb-exam-state', onSebState);
    return () => window.removeEventListener('quizgen:seb-exam-state', onSebState);
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, isOpen]);

  const sendQuestion = async (text: string, qId?: string, qCtx?: string) => {
    const clean = text.trim();
    if (!clean || sending) return;
    setSending(true);
    setMessages((prev) => [
      ...prev,
      {
        id: `u-${Date.now()}`,
        role: 'user',
        content: clean,
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      },
    ]);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/ai/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_email: currentUser.email,
          message: clean,
          question_id: qId || contextInfo.questionId || null,
          question_context: qCtx || contextInfo.questionContext || null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setMessages((prev) => [
          ...prev,
          {
            id: data.id || `a-${Date.now()}`,
            role: 'assistant',
            content: String(data.reply || ''),
            visualAid: data.visualAid || null,
            timestamp: data.timestamp || '',
          },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            role: 'assistant',
            content: data?.detail || 'Quanta Student hiện đang bận, bạn thử hỏi lại sau nhé.',
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: 'assistant', content: 'Không thể kết nối máy chủ Quanta Student AI.' },
      ]);
    } finally {
      setSending(false);
    }
  };

  const sendingRef = useRef(sending);
  sendingRef.current = sending;
  const sendQuestionRef = useRef(sendQuestion);
  sendQuestionRef.current = sendQuestion;

  useEffect(() => {
    const onAskAi = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (!detail) return;
      setIsOpen(true);
      setContextInfo({
        questionId: detail.questionId,
        questionContext: detail.questionContext,
      });
      if (detail.prompt && !sendingRef.current) {
        void sendQuestionRef.current(String(detail.prompt), detail.questionId, detail.questionContext);
      }
    };
    window.addEventListener('quizgen:student-ask-ai', onAskAi);
    return () => window.removeEventListener('quizgen:student-ask-ai', onAskAi);
  }, []);

  const handleClear = async () => {
    await apiClient
      .fetch(`${API_BASE}/student/ai/history?student_email=${encodeURIComponent(currentUser.email)}`, {
        method: 'DELETE',
      })
      .catch(() => {});
    setMessages([]);
    setContextInfo({});
  };

  if (sebExamActive) return null;

  return (
    <>
      {!isOpen && (
        <div
          ref={fabElementRef}
          onPointerDown={handlePointerDown}
          style={{
            ...fabStyle,
            width: quantaLogoUrl ? `${quantaLogoSize}px` : '56px',
            height: quantaLogoUrl ? `${quantaLogoSize}px` : '56px',
          }}
          className="z-[250] group cursor-grab active:cursor-grabbing select-none"
        >
          <button
            type="button"
            data-testid="student-ai-open-btn"
            className={`w-full h-full rounded-full flex items-center justify-center transition-all relative ${
              isCurrentlyDragging ? 'ring-4 ring-teal-400/60 scale-105 shadow-2xl' : 'hover:scale-105'
            } ${
              quantaLogoUrl
                ? 'bg-transparent drop-shadow-[0_6px_14px_rgba(15,23,42,0.22)]'
                : 'bg-gradient-to-tr from-[#008689] to-[#00b4b8] text-white shadow-xl'
            }`}
            title="Hỏi đáp học tập miễn phí với Quanta Student AI (Kéo để di chuyển vị trí)"
          >
            {!isCurrentlyDragging && (
              <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                <div
                  className={`rounded-full opacity-25 animate-ping bg-[#008689] ${
                    quantaLogoUrl ? 'w-12 h-12 sm:w-14 sm:h-14' : 'w-full h-full'
                  }`}
                />
              </div>
            )}
            {quantaLogoUrl ? (
              <img src={quantaLogoUrl} alt="Quanta Student" className="w-full h-full object-contain relative z-10 pointer-events-none" />
            ) : (
              <Sparkles className="w-6 h-6 relative z-10 pointer-events-none" />
            )}
            <span className="absolute top-0 right-0 w-3 h-3 sm:w-3.5 sm:h-3.5 border-2 border-white rounded-full bg-emerald-400 z-20 pointer-events-none" />
          </button>
        </div>
      )}

      {isOpen && (
        <div
          data-testid="student-ai-drawer"
          className={`fixed bottom-4 z-[260] w-[calc(100vw-2rem)] sm:w-96 h-[520px] max-h-[82dvh] bg-white rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden ${
            snapSide === 'left' ? 'left-4' : 'right-4'
          }`}
        >
          <div
            style={{ background: `linear-gradient(135deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})` }}
            className="px-4 py-3 text-white flex items-center justify-between shrink-0"
          >
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-xl bg-white/15 flex items-center justify-center">
                {quantaLogoUrl ? (
                  <img src={quantaLogoUrl} alt="Quanta" className="w-5 h-5 object-contain" />
                ) : (
                  <Bot className="w-4 h-4" />
                )}
              </div>
              <div>
                <div className="text-xs font-extrabold">Quanta Student AI</div>
                <div className="text-[10px] text-white/85">Hỏi đáp học tập miễn phí · Chỉ đọc</div>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                data-testid="student-ai-clear-btn"
                onClick={() => void handleClear()}
                className="p-1.5 rounded-lg hover:bg-white/15 cursor-pointer"
                title="Xóa lịch sử hỏi đáp"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                data-testid="student-ai-close-btn"
                onClick={() => setIsOpen(false)}
                className="p-1.5 rounded-lg hover:bg-white/15 cursor-pointer"
                title="Đóng"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div ref={scrollRef} className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-slate-50">
            {messages.length === 0 && (
              <div className="p-3.5 rounded-xl bg-white border border-slate-200 text-xs text-slate-600 space-y-1.5">
                <p className="font-bold text-slate-900">Xin chào {currentUser.fullName}!</p>
                <p>
                  Mình là <strong>Quanta Student AI</strong> — trợ lý hỏi đáp miễn phí giúp bạn hiểu bài, phân tích câu làm sai và tóm tắt kiến thức từng bước.
                </p>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-[#008689] text-white whitespace-pre-wrap'
                      : 'bg-white border border-slate-200 text-slate-800 shadow-2xs'
                  }`}
                >
                  {m.role === 'user' ? m.content : <QuantaMarkdownRenderer content={m.content} />}
                  {m.visualAid?.steps && m.visualAid.steps.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-slate-100 space-y-1">
                      <span className="text-[10px] font-bold text-[#008689] uppercase block">
                        Ghi chú viết từng bước:
                      </span>
                      {m.visualAid.steps.map((st, i) => (
                        <div key={i} className="text-[11px] bg-teal-50/70 text-slate-700 px-2 py-1 rounded-lg">
                          <QuantaMarkdownRenderer content={`• ${st}`} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#008689]" />
                <span>Quanta đang viết giải thích...</span>
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              const txt = input;
              setInput('');
              void sendQuestion(txt);
            }}
            className="p-2.5 border-t border-slate-200 bg-white flex items-center gap-2 shrink-0"
          >
            <input
              data-testid="student-ai-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Hỏi kiến thức hoặc cách giải câu này..."
              className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
            />
            <button
              type="submit"
              data-testid="student-ai-send-btn"
              disabled={sending || !input.trim()}
              className="p-2 rounded-xl bg-[#008689] text-white disabled:opacity-40 cursor-pointer"
              title="Gửi câu hỏi"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
};
