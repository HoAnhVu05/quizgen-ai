import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useTheme } from '../context/ThemeContext';
import { SUPPORT_CONFIG } from '../config/supportConfig';
import { AIChatCopilotProps, SCREEN_LABELS, getUserHonorific } from './copilot/types';
import { useDraggableFab } from './copilot/useDraggableFab';
import { useCopilotDocuments } from './copilot/useCopilotDocuments';
import { useCopilotChat } from './copilot/useCopilotChat';
import { useCopilotActions } from './copilot/useCopilotActions';
import { CopilotFab } from './copilot/CopilotFab';
import { CopilotHeader } from './copilot/CopilotHeader';
import { CopilotMessageList } from './copilot/CopilotMessageList';
import { CopilotInputBar } from './copilot/CopilotInputBar';
import { buildRecoveryWakePrompt, QuantaIncidentReport } from '../services/quantaRecoveryBus';
import { QuantaTreeRunner } from '../services/quantaTreeRunner';
import { ModuleMaintenanceNotice } from './common/ModuleMaintenanceNotice';

export type { ChatAttachment } from './copilot/types';

const DOCKED_STORAGE_KEY = 'quizgen_copilot_docked';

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
  const [isWide, setIsWide] = useState(false);
  const [isDocked, setIsDocked] = useState<boolean>(() => {
    try {
      return typeof window !== 'undefined' && localStorage.getItem(DOCKED_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });
  const [dodgeSide, setDodgeSide] = useState<'left' | 'right' | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const [showMemoryPanel, setShowMemoryPanel] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [dismissedQuestionId, setDismissedQuestionId] = useState<string | null>(null);
  const [pendingRecoveryPrompt, setPendingRecoveryPrompt] = useState<string | null>(null);

  const panelRef = useRef<HTMLDivElement>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isUserScrolledUpRef = useRef(false);

  const effectiveActiveQuestion =
    activeQuestion && activeQuestion.id !== dismissedQuestionId ? activeQuestion : null;
  const screenLabel = SCREEN_LABELS[currentScreen] || 'Không gian làm việc';
  const cleanTitle = currentUser?.academicTitle ? currentUser.academicTitle.trim().replace(/\.+$/, '') : '';
  const userName = cleanTitle && currentUser?.fullName
    ? `${cleanTitle}. ${currentUser.fullName}`
    : currentUser?.fullName || 'Thầy/Cô';
  const userHonorific = getUserHonorific(currentUser);

  const { fabElementRef, snapSide, isCurrentlyDragging, fabStyle, handlePointerDown } =
    useDraggableFab({ currentScreen, onOpenChat: () => setIsOpen(true) });

  const snapSideRef = useRef<'left' | 'right'>(snapSide);
  useEffect(() => { snapSideRef.current = snapSide; }, [snapSide]);

  useEffect(() => {
    if (panelRef.current) {
      (panelRef.current as HTMLDivElement & { inert: boolean }).inert = !isOpen;
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) {
        setIsOpen(false);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [isOpen]);

  const handleToggleDocked = useCallback(() => {
    setIsDocked((prev) => {
      const next = !prev;
      try { localStorage.setItem(DOCKED_STORAGE_KEY, String(next)); } catch {}
      return next;
    });
  }, []);

  useEffect(() => {
    const onDodgePanel = () => {
      setDodgeSide((prev) => ((prev ?? snapSideRef.current) === 'right' ? 'left' : 'right'));
    };
    const onWorkflowUpdate = (ev: Event) => {
      const st = String((ev as CustomEvent<any>)?.detail?.status || '');
      if (st === 'completed' || st === 'failed' || st === 'aborted') setDodgeSide(null);
    };
    const onAbortWorkflow = () => setDodgeSide(null);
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
  const chat = useCopilotChat({
    isOpen, currentScreen, screenLabel, currentUser, userHonorific, userName,
    activeBook, uploadedBooks, effectiveActiveQuestion, questions, onShowToast,
  });
  const actions = useCopilotActions({
    currentScreen, screenLabel, currentUser, userHonorific, activeBook, activeQuestion,
    messages: chat.messages, setMessages: chat.setMessages, handleSendMessage: chat.handleSendMessage,
    onNavigate, onGenerateSuccess, onUpdateQuestion, onShowToast,
  });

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
    if (!isOpen) return;
    void QuantaTreeRunner.preloadMap();
    isUserScrolledUpRef.current = false;
    const instantScroll = () => {
      if (chatContainerRef.current) chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
      messagesEndRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
    };
    instantScroll();
    const raf = requestAnimationFrame(instantScroll);
    const t1 = setTimeout(instantScroll, 40);
    const t2 = setTimeout(instantScroll, 120);
    const t3 = setTimeout(instantScroll, 320);
    return () => { cancelAnimationFrame(raf); clearTimeout(t1); clearTimeout(t2); clearTimeout(t3); };
  }, [isOpen]);

  useEffect(() => {
    const onRecoveryWake = (ev: Event) => {
      const detail = (ev as CustomEvent<{ incident: QuantaIncidentReport; attempt: number; autoOpenCopilot?: boolean }>).detail;
      if (!detail?.incident) return;
      if (detail.autoOpenCopilot) setIsOpen(true);
      setPendingRecoveryPrompt(buildRecoveryWakePrompt(detail.incident, detail.attempt || 1));
    };
    window.addEventListener('quanta:recovery-wake', onRecoveryWake);
    return () => window.removeEventListener('quanta:recovery-wake', onRecoveryWake);
  }, []);

  useEffect(() => {
    if (!pendingRecoveryPrompt || chat.isLoading) return;
    const prompt = pendingRecoveryPrompt;
    setPendingRecoveryPrompt(null);
    void chat.handleSendMessage(actions.processStructuredOrFallbackActions, prompt);
  }, [pendingRecoveryPrompt, chat.isLoading, chat.handleSendMessage, actions.processStructuredOrFallbackActions]);

  useEffect(() => {
    if (!isOpen) return;
    const lastMsg = chat.messages[chat.messages.length - 1];
    if (lastMsg?.role === 'user') {
      isUserScrolledUpRef.current = false;
      const raf = requestAnimationFrame(() => scrollToBottom('auto'));
      return () => cancelAnimationFrame(raf);
    }
    if (!isUserScrolledUpRef.current) {
      const timer = setTimeout(() => scrollToBottom('smooth'), 40);
      return () => clearTimeout(timer);
    }
  }, [chat.messages, chat.isLoading, isOpen, scrollToBottom]);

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

  const panelPositionClasses = isDocked
    ? effectiveSide === 'left'
      ? 'sm:w-[420px] sm:top-0 sm:bottom-0 sm:left-0 sm:right-auto sm:h-screen sm:max-h-screen sm:rounded-none sm:border-r sm:border-l-0 origin-left'
      : 'sm:w-[420px] sm:top-0 sm:bottom-0 sm:right-0 sm:left-auto sm:h-screen sm:max-h-screen sm:rounded-none sm:border-l sm:border-r-0 origin-right'
    : `sm:bottom-6 h-[540px] max-h-[82vh] sm:max-h-[85vh] ${isWide ? 'sm:w-[540px]' : 'sm:w-96'} ${
        effectiveSide === 'left' ? 'sm:left-6 sm:right-auto origin-bottom-left' : 'sm:right-6 sm:left-auto origin-bottom-right'
      }`;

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
          onPointerDown={handlePointerDown}
        />
      )}

      <div
        ref={panelRef}
        aria-hidden={!isOpen}
        data-quanta-copilot-panel="true"
        onDragOver={(e) => { e.preventDefault(); if (!isDraggingFile) setIsDraggingFile(true); }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setIsDraggingFile(false); }}
        onDrop={(e) => {
          e.preventDefault();
          setIsDraggingFile(false);
          if (e.dataTransfer.files?.length) void chat.handleAddChatFiles(e.dataTransfer.files);
        }}
        onTransitionEnd={(e) => {
          if (e.target !== e.currentTarget || !isOpen) return;
          if (chatContainerRef.current) chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
          messagesEndRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
        }}
        className={`fixed z-[260] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] inset-x-3 bottom-3 sm:inset-x-auto ${panelPositionClasses} ${
          isOpen
            ? 'scale-100 opacity-100 pointer-events-auto translate-y-0'
            : isDocked
              ? 'opacity-0 pointer-events-none sm:translate-x-full translate-y-4 sm:translate-y-0'
              : 'scale-0 opacity-0 pointer-events-none translate-y-4'
        }`}
      >
        <CopilotHeader
          screenLabel={screenLabel}
          isWide={isWide}
          isDocked={isDocked}
          showMemoryPanel={showMemoryPanel}
          academicMemory={chat.academicMemory}
          isDraggingFile={isDraggingFile}
          effectiveActiveQuestion={effectiveActiveQuestion}
          onToggleMemoryPanel={() => {
            const next = !showMemoryPanel;
            setShowMemoryPanel(next);
            if (next) void chat.loadAcademicMemory();
          }}
          onResetMemory={() => void chat.handleResetAcademicMemory()}
          onToggleWide={() => {
            if (isDocked) {
              handleToggleDocked();
              setIsWide(true);
            } else {
              setIsWide((prev) => !prev);
            }
          }}
          onToggleDocked={handleToggleDocked}
          onClearHistory={() => void chat.handleClearHistory()}
          onClose={() => setIsOpen(false)}
          onDismissQuestion={(id) => setDismissedQuestionId(id)}
        />

        {isMaintenanceMode ? (
          <div className="flex-1 flex items-center justify-center bg-slate-50/50 overflow-y-auto">
            <ModuleMaintenanceNotice
              moduleName="Quanta AI Copilot"
              compact
              actionSlot={
                <button
                  type="button"
                  data-testid="maintenance-copilot-close-btn"
                  onClick={() => setIsOpen(false)}
                  className="h-9 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition-colors cursor-pointer"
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
              messages={chat.messages}
              isLoading={chat.isLoading}
              streamStatus={chat.streamStatus}
              streamingBotMsgId={chat.streamingBotMsgId}
              copiedId={copiedId}
              hasMoreHistory={chat.hasMoreHistory}
              isLoadingOlder={chat.isLoadingOlder}
              onLoadOlderHistory={() => void chat.handleLoadOlderHistory()}
              onScroll={handleChatScroll}
              onMediaLoad={() => { if (!isUserScrolledUpRef.current) scrollToBottom('auto'); }}
              onCopy={handleCopy}
              onRetryMessage={(msg) => {
                if (chat.isLoading || !msg?.content?.trim()) return;
                isUserScrolledUpRef.current = false;
                void chat.handleSendMessage(actions.processStructuredOrFallbackActions, msg.content, msg.attachments);
              }}
              onSelectSuggestion={(action) => {
                if (/(?:zalo|hotline|\b0364591363\b)/i.test(action) || action.includes(SUPPORT_CONFIG.zaloPhone)) {
                  void navigator.clipboard?.writeText(SUPPORT_CONFIG.zaloPhone);
                  if (typeof window !== 'undefined') window.open(SUPPORT_CONFIG.zaloUrl, '_blank', 'noopener,noreferrer');
                  onShowToast?.('info', 'Zalo hỗ trợ kỹ thuật', `Đã mở Zalo ${SUPPORT_CONFIG.zaloPhone} và sao chép số hotline.`);
                  return;
                }
                const emailMatch = action.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i);
                if (emailMatch) {
                  const email = emailMatch[0];
                  void navigator.clipboard?.writeText(email);
                  if (typeof window !== 'undefined') window.location.href = `mailto:${email}`;
                  onShowToast?.('info', 'Email hỗ trợ', `Đã sao chép ${email} và mở ứng dụng gửi thư.`);
                  return;
                }
                isUserScrolledUpRef.current = false;
                void chat.handleSendMessage(actions.processStructuredOrFallbackActions, action);
              }}
              onNavigate={onNavigate}
              onSubmitTicket={actions.handleSubmitSupportTicket}
              onAutoGenerateExam={actions.handleAutoGenerateExam}
              onPatchQuestion={actions.handlePatchQuestion}
              onImportExam={actions.handleImportExam}
              onSelectDisambiguation={actions.handleSelectDisambiguation}
            />

            <CopilotInputBar
              inputMessage={chat.inputMessage}
              setInputMessage={chat.setInputMessage}
              pendingAttachments={chat.pendingAttachments}
              onRemoveAttachment={(id) => chat.setPendingAttachments((prev) => prev.filter((p) => p.id !== id))}
              onAddFiles={(files) => void chat.handleAddChatFiles(files)}
              isLoading={chat.isLoading}
              textareaRef={chat.textareaRef}
              onSend={() => {
                isUserScrolledUpRef.current = false;
                void chat.handleSendMessage(actions.processStructuredOrFallbackActions);
              }}
              onStopStreaming={() => {
                setPendingRecoveryPrompt(null);
                chat.handleStopStreaming();
              }}
            />
          </>
        )}
      </div>
    </>
  );
};
