import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Sparkles,
  Columns2,
  RotateCcw,
  Maximize2,
  Minimize2,
  X,
  Send,
  Square,
} from 'lucide-react';
import { useTheme } from '../../../context/ThemeContext';
import { UserProfile } from '../../../types';
import { QuantaDOMOperator } from '../../../services/quantaDOMOperator';
import { quantaUIDispatcher } from '../../../services/quantaUIDispatcher';
import { useDraggableFab } from '../../copilot/useDraggableFab';
import { CopilotFab } from '../../copilot/CopilotFab';
import { CopilotMessageList } from '../../copilot/CopilotMessageList';
import { useAdminQuantaChat } from './useAdminQuantaChat';

export interface AdminQuantaCopilotProps {
  currentUser: UserProfile | null;
  activeTab: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const TAB_LABELS: Record<string, string> = {
  overview: 'Tổng quan Hệ thống',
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

const RobotArmIcon: React.FC<{ className?: string }> = ({ className = 'w-3.5 h-3.5' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <path d="M4 20h10" />
    <path d="M6.5 20v-2.5a2.5 2.5 0 0 1 5 0V20" />
    <path d="M9 15L5.5 9.5l5.5-5" />
    <circle cx="5.5" cy="9.5" r="1.5" />
    <circle cx="12.5" cy="4.5" r="1.5" />
    <path d="M14 4.5h3" />
    <path d="M17 4.5l2.5-2" />
    <path d="M17 4.5l2.5 2" />
  </svg>
);

export const AdminQuantaCopilot: React.FC<AdminQuantaCopilotProps> = ({
  currentUser,
  activeTab,
  onShowToast,
}) => {
  const { activeThemeId } = useTheme();
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [isWide, setIsWide] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [isVisualMode, setIsVisualMode] = useState<boolean>(() => QuantaDOMOperator.isVisualMode());

  // Bật mặc định chế độ quan sát Bàn tay ảo cho Admin nếu chưa từng lưu tùy chọn
  useEffect(() => {
    if (localStorage.getItem('quanta_visual_mode') === null) {
      QuantaDOMOperator.setVisualMode(true);
      setIsVisualMode(true);
    }
    const handleSync = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (detail && typeof detail.visualMode === 'boolean') setIsVisualMode(detail.visualMode);
      else if (detail && typeof detail.turboMode === 'boolean') setIsVisualMode(!detail.turboMode);
    };
    window.addEventListener('quanta:visual-mode-changed', handleSync);
    window.addEventListener('quanta:turbo-mode-changed', handleSync);
    return () => {
      window.removeEventListener('quanta:visual-mode-changed', handleSync);
      window.removeEventListener('quanta:turbo-mode-changed', handleSync);
    };
  }, []);

  const { fabElementRef, snapSide, isCurrentlyDragging, fabStyle, handlePointerDown } =
    useDraggableFab({
      onOpenChat: () => {
        setIsOpen(true);
        setIsMinimized(false);
      },
    });

  const {
    messages,
    inputMessage,
    setInputMessage,
    isLoading,
    streamStatus,
    textareaRef,
    handleSendMessage,
    handleStopStreaming,
    handleClearHistory,
  } = useAdminQuantaChat(currentUser, activeTab, isOpen, onShowToast);

  const chatContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isUserScrolledUpRef = useRef(false);

  const handleChatScroll = useCallback(() => {
    const el = chatContainerRef.current;
    if (!el) return;
    isUserScrolledUpRef.current = el.scrollHeight - el.scrollTop - el.clientHeight > 120;
  }, []);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'smooth') => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTo({ top: chatContainerRef.current.scrollHeight, behavior });
    }
    messagesEndRef.current?.scrollIntoView({ behavior, block: 'end' });
  }, []);

  useEffect(() => {
    if (isOpen && !isMinimized) {
      isUserScrolledUpRef.current = false;
      const t = setTimeout(() => scrollToBottom('auto'), 60);
      return () => clearTimeout(t);
    }
  }, [isOpen, isMinimized, scrollToBottom]);

  useEffect(() => {
    if (!isOpen || isMinimized) return;
    const last = messages[messages.length - 1];
    if (last?.role === 'user') {
      isUserScrolledUpRef.current = false;
      scrollToBottom('auto');
    } else if (!isUserScrolledUpRef.current) {
      scrollToBottom('smooth');
    }
  }, [messages, isLoading, isOpen, isMinimized, scrollToBottom]);

  const handleCopy = (id: string, text: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const screenLabel = TAB_LABELS[activeTab] || 'Cổng Quản trị Admin';

  return (
    <>
      <CopilotFab
        fabElementRef={fabElementRef}
        fabStyle={fabStyle}
        snapSide={snapSide}
        isCurrentlyDragging={isCurrentlyDragging}
        isOpen={isOpen}
        activeThemeId={activeThemeId}
        isMaintenanceMode={false}
        onPointerDown={handlePointerDown}
      />

      <div
        data-testid="admin-quanta-drawer"
        data-quanta-copilot-panel="true"
        className={`fixed z-50 bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] inset-x-3 bottom-3 sm:inset-x-auto sm:bottom-6 ${
          isWide ? 'sm:w-[540px]' : 'sm:w-96'
        } ${
          snapSide === 'left'
            ? 'sm:left-6 sm:right-auto origin-bottom-left'
            : 'sm:right-6 sm:left-auto origin-bottom-right'
        } ${
          isMinimized ? 'h-14 sm:h-16' : 'h-[540px] max-h-[82vh] sm:max-h-[85vh]'
        } ${
          isOpen ? 'scale-100 opacity-100 pointer-events-auto translate-y-0' : 'scale-0 opacity-0 pointer-events-none translate-y-4'
        }`}
      >
        {/* Header thiết kế y hệt Quanta Giảng viên */}
        <div className="bg-gradient-to-r from-[#008689] via-[#007678] to-[#006062] px-4 py-3 text-white flex items-center justify-between shadow-sm select-none">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-white/15 backdrop-blur-sm flex items-center justify-center border border-white/20 shrink-0">
              <Sparkles className="w-4 h-4 text-emerald-300" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <h3 className="text-xs font-extrabold tracking-tight truncate">Quanta</h3>
                <span className="inline-flex items-center px-1.5 py-0.2 text-[9px] font-bold rounded-full bg-emerald-400/20 text-emerald-200 border border-emerald-400/30">
                  Admin AI
                </span>
              </div>
              <p className="text-[10px] text-white/80 truncate">
                Đang xem: <strong className="text-white font-medium">{screenLabel}</strong>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              data-testid="admin-quanta-visual-toggle-btn"
              onClick={() => {
                const next = !isVisualMode;
                setIsVisualMode(next);
                QuantaDOMOperator.setVisualMode(next);
              }}
              title={
                isVisualMode
                  ? 'Bàn tay ảo: Đang hiển thị trực quan trên màn hình (Bấm để chuyển sang chạy ngầm tốc hành)'
                  : 'Bàn tay ảo: Đang chạy ngầm tốc hành (Bấm để bật chế độ quan sát trực tiếp trên màn hình)'
              }
              className={`p-1.5 rounded-lg transition-all cursor-pointer ${
                isVisualMode
                  ? 'bg-emerald-400/25 text-emerald-200 ring-1 ring-emerald-300/50 shadow-[0_0_8px_rgba(52,211,153,0.4)]'
                  : 'text-white/40 hover:text-white/80 hover:bg-white/10'
              }`}
            >
              <RobotArmIcon
                className={`w-3.5 h-3.5 transition-all ${
                  isVisualMode ? 'text-emerald-200 drop-shadow-[0_0_6px_rgba(110,231,183,0.8)]' : 'text-white/40'
                }`}
              />
            </button>
            {!isMinimized && (
              <button
                type="button"
                data-testid="admin-quanta-resize-btn"
                onClick={() => setIsWide((prev) => !prev)}
                title={isWide ? 'Thu gọn chiều ngang' : 'Mở rộng chiều ngang'}
                className="hidden sm:inline-flex p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors cursor-pointer"
              >
                <Columns2 className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              data-testid="admin-quanta-clear-btn"
              onClick={() => void handleClearHistory()}
              title="Xóa lịch sử chat Admin (Bắt đầu phiên mới)"
              className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              data-testid="admin-quanta-minimize-btn"
              onClick={() => setIsMinimized((prev) => !prev)}
              title={isMinimized ? 'Mở rộng' : 'Thu nhỏ'}
              className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors cursor-pointer"
            >
              {isMinimized ? <Maximize2 className="w-3.5 h-3.5" /> : <Minimize2 className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              data-testid="admin-quanta-close-btn"
              onClick={() => setIsOpen(false)}
              title="Đóng cửa sổ"
              className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Message List dùng chung CopilotMessageList + QuantaMarkdownRenderer (hiển thị WorkflowLiveCard chuẩn Giảng viên) */}
        {!isMinimized && (
          <>
            <CopilotMessageList
              chatContainerRef={chatContainerRef}
              messagesEndRef={messagesEndRef}
              messages={messages}
              isLoading={isLoading}
              streamStatus={streamStatus}
              copiedId={copiedId}
              onScroll={handleChatScroll}
              onCopy={handleCopy}
              onSelectSuggestion={(text) => void handleSendMessage(text)}
              onNavigate={(screen) =>
                void quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: screen } })
              }
              onSubmitTicket={async () => false}
              onAutoGenerateExam={async () => {}}
              onPatchQuestion={async () => false}
              onImportExam={async () => false}
            />

            {/* Input Bar thiết kế y hệt CopilotInputBar */}
            <div className="p-2.5 bg-white border-t border-slate-200 space-y-2">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleSendMessage();
                }}
                className="flex items-end gap-1.5"
              >
                <textarea
                  data-testid="admin-quanta-chat-input"
                  ref={textareaRef}
                  rows={1}
                  value={inputMessage}
                  onChange={(e) => {
                    setInputMessage(e.target.value);
                    e.target.style.height = 'auto';
                    e.target.style.height = `${Math.min(e.target.scrollHeight, 110)}px`;
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      void handleSendMessage();
                    }
                  }}
                  placeholder="Ra lệnh quản trị: cấp gói, khóa tài khoản, duyệt VietQR, trỏ tới mục..."
                  disabled={isLoading}
                  className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689] focus:ring-1 focus:ring-[#008689]/20 transition-all disabled:opacity-50 resize-none max-h-[110px] leading-relaxed"
                />

                {isLoading ? (
                  <button
                    type="button"
                    data-testid="admin-quanta-stop-btn"
                    onClick={handleStopStreaming}
                    title="Dừng phản hồi"
                    className="w-8 h-8 rounded-xl bg-rose-500 hover:bg-rose-600 text-white flex items-center justify-center shrink-0 transition-colors shadow-sm cursor-pointer"
                  >
                    <Square className="w-3 h-3 fill-current" />
                  </button>
                ) : (
                  <button
                    type="submit"
                    data-testid="admin-quanta-chat-send-btn"
                    disabled={!inputMessage.trim()}
                    className="w-8 h-8 rounded-xl bg-[#008689] hover:bg-[#007072] disabled:bg-slate-200 text-white disabled:text-slate-400 flex items-center justify-center shrink-0 transition-colors shadow-sm cursor-pointer"
                  >
                    <Send className="w-3.5 h-3.5" />
                  </button>
                )}
              </form>
              <div className="flex items-center justify-between text-[10px] text-slate-400 px-1">
                <span>Enter gửi · Shift+Enter xuống dòng · Quanta Admin toàn quyền</span>
              </div>
            </div>
          </>
        )}
      </div>
    </>
  );
};
