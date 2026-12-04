import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Loader2,
  Maximize2,
  Minimize2,
  MousePointerClick,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { UserProfile } from '../../../types';
import {
  isAdminVisualMode,
  setAdminVisualMode,
} from '../../../services/quantaAdminCursor';
import { quantaUIDispatcher } from '../../../services/quantaUIDispatcher';
import { useAdminQuantaChat } from './useAdminQuantaChat';

export interface AdminQuantaCopilotProps {
  currentUser: UserProfile | null;
  activeTab: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const TAB_LABELS: Record<string, string> = {
  overview: 'Tổng quan',
  pipeline_monitor: 'Tiến trình nền NOC',
  users: 'Người dùng & Phân quyền',
  tokens: 'Quản lý Token AI',
  library: 'Thư viện Giáo trình',
  services: 'Trạng thái Dịch vụ',
  audit: 'Nhật ký Kiểm toán',
  exams: 'Đề thi & Giáo trình',
  rbac: 'Ma trận RBAC',
  payments: 'Gói cước & Doanh thu',
  themes: 'Giao diện Lễ hội',
  support: 'Hỗ trợ Kỹ thuật',
};

function renderMarkdown(text: string): React.ReactNode {
  return text.split('\n').map((line, idx) => {
    const trimmed = line.trim();
    if (!trimmed) return <div key={idx} className="h-1" />;
    const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('* ');
    const content = isBullet ? trimmed.slice(2) : line;
    const parts = content.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((seg, sIdx) => {
      if (seg.startsWith('**') && seg.endsWith('**')) {
        return (
          <strong key={sIdx} className="font-bold text-slate-900">
            {seg.slice(2, -2)}
          </strong>
        );
      }
      if (seg.startsWith('`') && seg.endsWith('`')) {
        return (
          <code key={sIdx} className="px-1 py-0.5 rounded bg-slate-100 text-[#008689] font-mono text-[11px]">
            {seg.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={sIdx}>{seg}</React.Fragment>;
    });
    if (isBullet) {
      return (
        <div key={idx} className="flex items-start gap-1.5 pl-0.5">
          <span className="text-[#008689] font-bold">•</span>
          <span className="flex-1">{parts}</span>
        </div>
      );
    }
    return <p key={idx}>{parts}</p>;
  });
}

export const AdminQuantaCopilot: React.FC<AdminQuantaCopilotProps> = ({
  currentUser,
  activeTab,
  onShowToast,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [isWide, setIsWide] = useState(false);
  const [visualMode, setVisualMode] = useState<boolean>(() => isAdminVisualMode());
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const {
    messages,
    input,
    setInput,
    isSending,
    sendMessage,
    clearHistory,
    runActionsWithLiveCard,
  } = useAdminQuantaChat(currentUser, activeTab, isOpen, onShowToast);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isSending, isOpen]);

  const handleToggleVisual = () => {
    const next = !visualMode;
    setVisualMode(next);
    setAdminVisualMode(next);
    onShowToast?.(
      'info',
      next ? 'Bàn tay ảo Admin: BẬT' : 'Bàn tay ảo Admin: TẮT',
      next
        ? 'Quanta sẽ trượt con trỏ, khoanh sáng và thực thi từng bước trực quan.'
        : 'Quanta sẽ thực thi nhanh các lệnh Admin ngay lập tức.'
    );
  };

  if (!isOpen) {
    return (
      <button
        type="button"
        data-testid="admin-quanta-fab-btn"
        onClick={() => setIsOpen(true)}
        className="fixed bottom-5 right-5 z-40 group flex items-center gap-2.5 pl-3 pr-4 py-2.5 rounded-full bg-gradient-to-r from-slate-900 via-[#0f3d42] to-[#008689] text-white shadow-2xl border border-teal-400/50 hover:scale-105 active:scale-95 transition-all cursor-pointer"
        title="Mở Quanta Admin AI — Toàn quyền trỏ & xử lý nghiệp vụ Admin"
      >
        <div className="relative w-8 h-8 rounded-full bg-teal-400/20 border border-teal-300/60 flex items-center justify-center">
          <ShieldCheck className="w-4 h-4 text-teal-300" />
          <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-400 ring-2 ring-slate-900 animate-pulse" />
        </div>
        <div className="text-left leading-tight">
          <span className="text-xs font-extrabold block">Quanta Admin</span>
          <span className="text-[10px] text-teal-200/90 font-medium block">Toàn quyền điều hành</span>
        </div>
      </button>
    );
  }

  return (
    <div
      data-testid="admin-quanta-drawer"
      className={`fixed bottom-4 right-4 z-40 bg-white rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden transition-all duration-200 ${
        isWide ? 'w-[min(640px,calc(100vw-2rem))] h-[min(640px,calc(100vh-2rem))]' : 'w-[min(420px,calc(100vw-2rem))] h-[min(560px,calc(100vh-2rem))]'
      }`}
    >
      {/* Header riêng Admin */}
      <div className="px-4 py-3 bg-gradient-to-r from-slate-900 via-[#0f3b40] to-[#008689] text-white flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-white/15 border border-teal-300/40 flex items-center justify-center shrink-0">
            <ShieldCheck className="w-4 h-4 text-teal-300" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <h3 className="text-xs font-extrabold truncate">Quanta Admin AI</h3>
              <span className="px-1.5 py-0.5 rounded bg-emerald-400/20 text-emerald-200 text-[9px] font-bold border border-emerald-400/30">
                ADMIN ROOT
              </span>
            </div>
            <p className="text-[10px] text-teal-100/80 truncate">
              Đang ở: {TAB_LABELS[activeTab] || activeTab}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            data-testid="admin-quanta-visual-toggle-btn"
            onClick={handleToggleVisual}
            className={`px-2 py-1 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer flex items-center gap-1 ${
              visualMode
                ? 'bg-teal-400/25 border-teal-300/60 text-teal-100'
                : 'bg-white/10 border-white/20 text-slate-300'
            }`}
            title="Bật/Tắt con trỏ bay Spotlight trực quan"
          >
            <MousePointerClick className="w-3 h-3" />
            <span>{visualMode ? 'Tự trỏ: BẬT' : 'Nhanh'}</span>
          </button>
          <button
            type="button"
            data-testid="admin-quanta-clear-btn"
            onClick={() => void clearHistory()}
            className="p-1.5 rounded-lg hover:bg-white/15 text-slate-200 cursor-pointer"
            title="Xóa lịch sử chat Admin"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            data-testid="admin-quanta-resize-btn"
            onClick={() => setIsWide((w) => !w)}
            className="p-1.5 rounded-lg hover:bg-white/15 text-slate-200 cursor-pointer"
            title={isWide ? 'Thu nhỏ khung' : 'Mở rộng khung'}
          >
            {isWide ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>
          <button
            type="button"
            data-testid="admin-quanta-close-btn"
            onClick={() => setIsOpen(false)}
            className="p-1.5 rounded-lg hover:bg-white/15 text-slate-200 cursor-pointer"
            title="Đóng Quanta Admin"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-slate-50/70">
        {messages.map((m) => (
          <div key={m.id} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
            <div
              className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed space-y-1.5 ${
                m.role === 'user'
                  ? 'bg-[#008689] text-white font-medium rounded-br-xs shadow-xs'
                  : 'bg-white border border-slate-200 text-slate-700 rounded-bl-xs shadow-2xs'
              }`}
            >
              {m.role === 'assistant' && (
                <div className="flex items-center gap-1.5 text-[10px] font-bold text-[#008689] mb-0.5">
                  <Bot className="w-3.5 h-3.5" />
                  <span>Quanta Admin</span>
                  {m.model && (
                    <span className="text-slate-400 font-normal">
                      • {m.model} {m.latencyMs ? `(${(m.latencyMs / 1000).toFixed(1)}s)` : ''}
                    </span>
                  )}
                </div>
              )}

              <div>{m.role === 'user' ? m.content : renderMarkdown(m.content)}</div>

              {/* Live Workflow Step Card */}
              {m.workflowSteps && m.workflowSteps.length > 0 && (
                <div className="mt-2 p-2.5 rounded-xl bg-slate-900 text-white space-y-1.5 border border-teal-500/40">
                  <div className="flex items-center justify-between text-[10px] font-bold text-teal-300">
                    <span className="flex items-center gap-1">
                      <Sparkles className="w-3 h-3" />
                      <span>Quanta Bàn tay ảo đang thực thi</span>
                    </span>
                    <span>
                      {m.workflowSteps.filter((s) => s.status === 'done').length}/{m.workflowSteps.length}
                    </span>
                  </div>
                  <div className="space-y-1">
                    {m.workflowSteps.map((st) => (
                      <div key={st.index} className="flex items-center gap-1.5 text-[11px]">
                        {st.status === 'done' ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                        ) : st.status === 'failed' ? (
                          <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                        ) : st.status === 'running' ? (
                          <Loader2 className="w-3.5 h-3.5 text-teal-300 animate-spin shrink-0" />
                        ) : (
                          <span className="w-3.5 h-3.5 rounded-full border border-slate-500 shrink-0" />
                        )}
                        <span className={st.status === 'done' ? 'text-slate-300' : 'text-white font-medium'}>
                          {st.label}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Action Chips (Chạy lại hoặc kích hoạt thủ công) */}
              {m.role === 'assistant' && m.actions && m.actions.length > 0 && (
                <div className="pt-1 flex flex-wrap gap-1">
                  {m.actions.map((act, aIdx) => (
                    <button
                      key={aIdx}
                      type="button"
                      onClick={() => void runActionsWithLiveCard(m.id, [act])}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 border border-teal-200 text-[#008689] font-bold text-[10px] cursor-pointer"
                    >
                      <MousePointerClick className="w-3 h-3" />
                      <span>{act.label || act.type}</span>
                    </button>
                  ))}
                </div>
              )}

              {/* Recommended Tab quick jump */}
              {m.role === 'assistant' && m.recommendedTab && (!m.actions || m.actions.length === 0) && (
                <div className="pt-1">
                  <button
                    type="button"
                    onClick={() =>
                      void quantaUIDispatcher.dispatch({
                        type: 'ADMIN_SET_TAB',
                        payload: { tab: m.recommendedTab },
                      })
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-teal-50 text-[#008689] font-bold text-[10px] cursor-pointer"
                  >
                    <span>Mở {TAB_LABELS[m.recommendedTab] || m.recommendedTab}</span>
                    <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
              )}

              {/* Follow-ups */}
              {m.role === 'assistant' && m.followUps && m.followUps.length > 0 && (
                <div className="pt-1.5 flex flex-wrap gap-1.5">
                  {m.followUps.map((f, fIdx) => (
                    <button
                      key={fIdx}
                      type="button"
                      onClick={() => void sendMessage(f)}
                      className="px-2 py-1 rounded-lg bg-slate-50 hover:bg-teal-50 border border-slate-200 text-[10px] font-semibold text-slate-600 hover:text-[#008689] cursor-pointer text-left"
                    >
                      {f}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <span className="text-[10px] text-slate-400 mt-0.5 px-1">{m.timestamp}</span>
          </div>
        ))}

        {isSending && (
          <div className="flex items-center gap-2 text-xs text-slate-500 px-2">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-[#008689]" />
            <span>Quanta Admin đang xử lý &amp; lập kế hoạch thao tác...</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendMessage();
        }}
        className="p-2.5 border-t border-slate-200 bg-white flex items-end gap-2 shrink-0"
      >
        <textarea
          rows={1}
          data-testid="admin-quanta-chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void sendMessage();
            }
          }}
          placeholder="Ra lệnh cho Quanta Admin (khóa, duyệt VietQR, trỏ tới, bật giờ cao điểm...)"
          className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 focus:outline-none focus:border-[#008689] resize-none max-h-24"
        />
        <button
          type="submit"
          data-testid="admin-quanta-chat-send-btn"
          disabled={isSending || !input.trim()}
          className="p-2.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white disabled:opacity-40 cursor-pointer shrink-0"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
};
