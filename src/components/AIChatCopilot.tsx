import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useTheme } from '../context/ThemeContext';
import { AIChatCopilotProps, SCREEN_LABELS, getUserHonorific } from './copilot/types';
import { useDraggableFab } from './copilot/useDraggableFab';
import { useCopilotDocuments } from './copilot/useCopilotDocuments';
import { useCopilotChat } from './copilot/useCopilotChat';
import { useCopilotActions } from './copilot/useCopilotActions';
import { CopilotFab } from './copilot/CopilotFab';
import { CopilotHeader } from './copilot/CopilotHeader';
import { CopilotMessageList } from './copilot/CopilotMessageList';
import { CopilotInputBar } from './copilot/CopilotInputBar';
import { buildRecoveryWakePrompt, ProactiveHelpNudge, QuantaIncidentReport } from '../services/quantaRecoveryBus';
import { QuantaTreeRunner } from '../services/quantaTreeRunner';
import { ModuleMaintenanceNotice } from './common/ModuleMaintenanceNotice';

export type { ChatAttachment } from './copilot/types';

export const AIChatCopilot: React.FC<AIChatCopilotProps> = ({
  currentScreen,
  currentUser,
  activeQuestion,
  questions = [],
  isMaintenanceMode = false,
  onNavigate,
  onGenerateSuccess,
  onUpdateQuestion,
  onShowToast,
}) => {
  const { activeThemeId } = useTheme();
  const [isOpen, setIsOpen] = useState(false);
  const [sebExamActive, setSebExamActive] = useState(
    () => typeof document !== 'undefined' && document.body.dataset.sebExamActive === 'true'
  );
  const [isMinimized, setIsMinimized] = useState(false);
  const [isWide, setIsWide] = useState(false);
  const [dodgeSide, setDodgeSide] = useState<'left' | 'right' | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const [showMemoryPanel, setShowMemoryPanel] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [dismissedQuestionId, setDismissedQuestionId] = useState<string | null>(null);
  const [pendingRecoveryPrompt, setPendingRecoveryPrompt] = useState<string | null>(null);
  const [proactiveNudge, setProactiveNudge] = useState<ProactiveHelpNudge | null>(null);

  const effectiveActiveQuestion =
    activeQuestion && activeQuestion.id !== dismissedQuestionId ? activeQuestion : null;

  const screenLabel = SCREEN_LABELS[currentScreen] || 'Không gian làm việc';
  const cleanTitle = currentUser?.academicTitle ? currentUser.academicTitle.trim().replace(/\.+$/, '') : '';
  const userName = cleanTitle && currentUser?.fullName
    ? `${cleanTitle}. ${currentUser.fullName}`
    : currentUser?.fullName || 'Thầy/Cô';
  const userHonorific = getUserHonorific(currentUser);

  const { fabElementRef, snapSide, isCurrentlyDragging, fabStyle, handlePointerDown } =
    useDraggableFab({
      currentScreen,
      onOpenChat: () => {
        setIsOpen(true);
        setIsMinimized(false);
      },
    });

  const snapSideRef = useRef<'left' | 'right'>(snapSide);
  useEffect(() => {
    snapSideRef.current = snapSide;
  }, [snapSide]);

  useEffect(() => {
    const onDodgePanel = () => {
      setDodgeSide((prev) => ((prev ?? snapSideRef.current) === 'right' ? 'left' : 'right'));
    };
    const onWorkflowUpdate = (ev: Event) => {
      const st = String((ev as CustomEvent<any>)?.detail?.status || '');
      if (st === 'completed' || st === 'failed' || st === 'aborted') {
        setDodgeSide(null);
      }
    };
    const onAbortWorkflow = () => {
      setDodgeSide(null);
    };
    window.addEventListener('quanta:dodge-panel', onDodgePanel);
    window.addEventListener('quanta:workflow-update', onWorkflowUpdate);
    window.addEventListener('quanta:abort-workflow', onAbortWorkflow);
    return () => {
      window.removeEventListener('quanta:dodge-panel', onDodgePanel);
      window.removeEventListener('quanta:workflow-update', onWorkflowUpdate);
      window.removeEventListener('quanta:abort-workflow', onAbortWorkflow);
    };
  }, []);

  const effectiveSide = dodgeSide ?? snapSide;

  const { uploadedBooks, activeBook } = useCopilotDocuments(isOpen, currentScreen);

  const {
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
  } = useCopilotChat({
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
    questions,
    onShowToast,
  });

  const {
    handleSubmitSupportTicket,
    handlePatchQuestion,
    handleImportExam,
    handleAutoGenerateExam,
    handleSelectDisambiguation,
    processStructuredOrFallbackActions,
  } = useCopilotActions({
    currentScreen,
    screenLabel,
    currentUser,
    userHonorific,
    activeBook,
    activeQuestion,
    messages,
    setMessages,
    handleSendMessage,
    onNavigate,
    onGenerateSuccess,
    onUpdateQuestion,
    onShowToast,
  });

  const chatContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isUserScrolledUpRef = useRef(false);

  const handleChatScroll = useCallback(() => {
    const el = chatContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    isUserScrolledUpRef.current = distanceFromBottom > 120;
  }, []);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'smooth') => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTo({
        top: chatContainerRef.current.scrollHeight,
        behavior,
      });
    }
    messagesEndRef.current?.scrollIntoView({ behavior, block: 'end' });
  }, []);

  useEffect(() => {
    if (isOpen) {
      void QuantaTreeRunner.preloadMap();
    }
  }, [isOpen]);

  useEffect(() => {
    if (isOpen && !isMinimized) {
      isUserScrolledUpRef.current = false;
      const instantScroll = () => {
        if (chatContainerRef.current) {
          chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
        }
        messagesEndRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
      };

      instantScroll();
      const raf = requestAnimationFrame(instantScroll);
      const t1 = setTimeout(instantScroll, 40);
      const t2 = setTimeout(instantScroll, 120);
      const t3 = setTimeout(instantScroll, 320);

      return () => {
        cancelAnimationFrame(raf);
        clearTimeout(t1);
        clearTimeout(t2);
        clearTimeout(t3);
      };
    }
  }, [isOpen, isMinimized]);

  useEffect(() => {
    const onRecoveryWake = (ev: Event) => {
      const detail = (ev as CustomEvent<{ incident: QuantaIncidentReport; attempt: number; autoOpenCopilot?: boolean }>).detail;
      if (!detail?.incident) return;
      const wakePrompt = buildRecoveryWakePrompt(detail.incident, detail.attempt || 1);
      if (detail.autoOpenCopilot) {
        setIsOpen(true);
        setIsMinimized(false);
      }
      setPendingRecoveryPrompt(wakePrompt);
    };
    window.addEventListener('quanta:recovery-wake', onRecoveryWake);
    return () => window.removeEventListener('quanta:recovery-wake', onRecoveryWake);
  }, []);

  useEffect(() => {
    let hideTimer: ReturnType<typeof setTimeout> | null = null;
    const onProactiveNudge = (ev: Event) => {
      const detail = (ev as CustomEvent<ProactiveHelpNudge>).detail;
      if (!detail || isOpen) return;
      setProactiveNudge(detail);
      if (hideTimer) clearTimeout(hideTimer);
      hideTimer = setTimeout(() => setProactiveNudge(null), 18000);
    };
    window.addEventListener('quanta:proactive-help-nudge', onProactiveNudge);
    return () => {
      window.removeEventListener('quanta:proactive-help-nudge', onProactiveNudge);
      if (hideTimer) clearTimeout(hideTimer);
    };
  }, [isOpen]);

  useEffect(() => {
    if (!pendingRecoveryPrompt || isLoading) return;
    const prompt = pendingRecoveryPrompt;
    setPendingRecoveryPrompt(null);
    void handleSendMessage(processStructuredOrFallbackActions, prompt);
  }, [pendingRecoveryPrompt, isLoading, handleSendMessage, processStructuredOrFallbackActions]);

  useEffect(() => {
    if (!isOpen || isMinimized) return;
    const lastMsg = messages[messages.length - 1];
    if (lastMsg?.role === 'user') {
      isUserScrolledUpRef.current = false;
      const raf = requestAnimationFrame(() => scrollToBottom('auto'));
      return () => cancelAnimationFrame(raf);
    }
    if (!isUserScrolledUpRef.current) {
      const timer = setTimeout(() => scrollToBottom('smooth'), 40);
      return () => clearTimeout(timer);
    }
  }, [messages, isLoading, isOpen, isMinimized, scrollToBottom]);

  const handleCopy = (id: string, text: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  useEffect(() => {
    const onSebState = (ev: Event) => {
      const active = Boolean((ev as CustomEvent)?.detail?.active);
      setSebExamActive(active);
      if (active) setIsOpen(false);
    };
    window.addEventListener('quizgen:seb-exam-state', onSebState);
    return () => window.removeEventListener('quizgen:seb-exam-state', onSebState);
  }, []);

  return (
    <>
      {!sebExamActive && (
      <CopilotFab
        fabElementRef={fabElementRef}
        fabStyle={fabStyle}
        snapSide={snapSide}
        isCurrentlyDragging={isCurrentlyDragging}
        isOpen={isOpen}
        activeThemeId={activeThemeId}
        isMaintenanceMode={isMaintenanceMode}
        proactiveNudge={proactiveNudge}
        onAcceptNudge={(nudge) => {
          setProactiveNudge(null);
          setIsOpen(true);
          setIsMinimized(false);
          const prompt =
            `Mình vừa gặp sự cố trên màn hình ${SCREEN_LABELS[currentScreen] || currentScreen}: ` +
            `"${nudge.title}"${nudge.detail ? ` (${nudge.detail})` : ''}` +
            `${nudge.endpoint ? ` tại API ${nudge.endpoint}` : ''}. Quanta kiểm tra giúp mình nguyên nhân và cách xử lý nhé.`;
          setPendingRecoveryPrompt(prompt);
        }}
        onDismissNudge={() => setProactiveNudge(null)}
        onPointerDown={handlePointerDown}
      />
      )}

      <div
        data-quanta-copilot-panel="true"
        onDragOver={(e) => {
          e.preventDefault();
          if (!isDraggingFile) setIsDraggingFile(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node)) return;
          setIsDraggingFile(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setIsDraggingFile(false);
          if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            void handleAddChatFiles(e.dataTransfer.files);
          }
        }}
        onTransitionEnd={(e) => {
          if (e.target !== e.currentTarget) return;
          if (isOpen && !isMinimized) {
            if (chatContainerRef.current) {
              chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
            }
            messagesEndRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
          }
        }}
        className={`fixed z-[260] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] inset-x-3 bottom-3 sm:inset-x-auto sm:bottom-6 ${
          isWide ? 'sm:w-[540px]' : 'sm:w-96'
        } ${
          effectiveSide === 'left'
            ? 'sm:left-6 sm:right-auto origin-bottom-left'
            : 'sm:right-6 sm:left-auto origin-bottom-right'
        } ${
          isMinimized ? 'h-14 sm:h-16' : 'h-[540px] max-h-[82vh] sm:max-h-[85vh]'
        } ${
          isOpen ? 'scale-100 opacity-100 pointer-events-auto translate-y-0' : 'scale-0 opacity-0 pointer-events-none translate-y-4'
        }`}
      >
        <CopilotHeader
          screenLabel={screenLabel}
          isMinimized={isMinimized}
          isWide={isWide}
          showMemoryPanel={showMemoryPanel}
          academicMemory={academicMemory}
          isDraggingFile={isDraggingFile}
          effectiveActiveQuestion={effectiveActiveQuestion}
          onToggleMemoryPanel={() => {
            const next = !showMemoryPanel;
            setShowMemoryPanel(next);
            if (next) void loadAcademicMemory();
          }}
          onResetMemory={() => void handleResetAcademicMemory()}
          onToggleWide={() => setIsWide((prev) => !prev)}
          onClearHistory={() => void handleClearHistory()}
          onToggleMinimize={() => setIsMinimized((prev) => !prev)}
          onClose={() => setIsOpen(false)}
          onDismissQuestion={(id) => setDismissedQuestionId(id)}
        />

        {!isMinimized && (
          isMaintenanceMode ? (
            <div className="flex-1 flex items-center justify-center bg-slate-50/50 overflow-y-auto">
              <ModuleMaintenanceNotice
                moduleName="Quanta AI Copilot"
                compact
                actionSlot={
                  <button
                    type="button"
                    data-testid="maintenance-copilot-close-btn"
                    onClick={() => setIsOpen(false)}
                    className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition-colors cursor-pointer"
                  >
                    Đóng trợ lý
                  </button>
                }
              />
            </div>
          ) : (
            <>
              <CopilotMessageList
                chatContainerRef={chatContainerRef}
                messagesEndRef={messagesEndRef}
                messages={messages}
                isLoading={isLoading}
                streamStatus={streamStatus}
                streamingBotMsgId={streamingBotMsgId}
                copiedId={copiedId}
                hasMoreHistory={hasMoreHistory}
                isLoadingOlder={isLoadingOlder}
                onLoadOlderHistory={() => void handleLoadOlderHistory()}
                onScroll={handleChatScroll}
                onMediaLoad={() => {
                  if (!isUserScrolledUpRef.current) scrollToBottom('auto');
                }}
                onCopy={handleCopy}
                onRetryMessage={(msg) => {
                  if (isLoading || !msg?.content?.trim()) return;
                  isUserScrolledUpRef.current = false;
                  void handleSendMessage(
                    processStructuredOrFallbackActions,
                    msg.content,
                    msg.attachments
                  );
                }}
                onSelectSuggestion={(action) => {
                  if (/(?:zalo|hotline|\b0364591363\b)/i.test(action)) {
                    void navigator.clipboard?.writeText('0364591363');
                    if (typeof window !== 'undefined') {
                      window.open('https://zalo.me/0364591363', '_blank', 'noopener,noreferrer');
                    }
                    onShowToast?.('info', 'Zalo hỗ trợ kỹ thuật', 'Đã mở Zalo 0364591363 và sao chép số hotline.');
                    return;
                  }
                  const emailMatch = action.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i);
                  if (emailMatch) {
                    const email = emailMatch[0];
                    void navigator.clipboard?.writeText(email);
                    if (typeof window !== 'undefined') {
                      window.location.href = `mailto:${email}`;
                    }
                    onShowToast?.('info', 'Email hỗ trợ', `Đã sao chép ${email} và mở ứng dụng gửi thư.`);
                    return;
                  }
                  isUserScrolledUpRef.current = false;
                  void handleSendMessage(processStructuredOrFallbackActions, action);
                }}
                onNavigate={onNavigate}
                onSubmitTicket={handleSubmitSupportTicket}
                onAutoGenerateExam={handleAutoGenerateExam}
                onPatchQuestion={handlePatchQuestion}
                onImportExam={handleImportExam}
                onSelectDisambiguation={handleSelectDisambiguation}
              />

              <CopilotInputBar
                inputMessage={inputMessage}
                setInputMessage={setInputMessage}
                pendingAttachments={pendingAttachments}
                onRemoveAttachment={(id) => setPendingAttachments((prev) => prev.filter((p) => p.id !== id))}
                onAddFiles={(files) => void handleAddChatFiles(files)}
                isLoading={isLoading}
                textareaRef={textareaRef}
                onSend={() => {
                  isUserScrolledUpRef.current = false;
                  void handleSendMessage(processStructuredOrFallbackActions);
                }}
                onStopStreaming={() => {
                  setPendingRecoveryPrompt(null);
                  handleStopStreaming();
                }}
              />
            </>
          )
        )}
      </div>
    </>
  );
};
