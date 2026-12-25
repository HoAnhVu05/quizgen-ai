import React, { useCallback, useRef } from 'react';
import { ScreenId, UserProfile, Question } from '../../types';
import {
  QuantaAction,
  SupportTicketActionData,
  ExamBlueprintActionData,
  PatchQuestionActionData,
  ImportExamActionData,
} from '../QuantaMarkdownRenderer';
import { ChatAttachment, ChatMessage } from './types';
import {
  handleSubmitSupportTicket as runSubmitSupportTicket,
  handlePatchQuestion as runPatchQuestion,
  handleImportExam as runImportExam,
  handleAutoGenerateExam as runAutoGenerateExam,
} from './copilotCardHandlers';
import { executeVirtualHandActions } from './copilotUIDriver';
import { quantaUIDispatcher } from '../../services/quantaUIDispatcher';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { QuantaVisualPlayer } from '../../services/quantaVisualPlayer';
import { QuantaDangerLevel, requestQuantaConfirmation } from '../../utils/quantaConfirmBus';

interface UseCopilotActionsParams {
  currentScreen: ScreenId;
  screenLabel: string;
  currentUser: UserProfile | null;
  userHonorific: string;
  activeBook: any;
  activeQuestion?: Question | null;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  handleSendMessage?: (
    onAfterReply: (
      userText: string,
      replyContent: string,
      structuredActions?: QuantaAction[],
      botMsgId?: string
    ) => void,
    textToSend?: string,
    attachmentsOverride?: ChatAttachment[],
    extraContext?: Record<string, any>
  ) => Promise<void>;
  onNavigate?: (screen: ScreenId) => void;
  onGenerateSuccess?: (newQuestions: Question[], targetScreen?: ScreenId) => void;
  onUpdateQuestion?: (updated: Question) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useCopilotActions({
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
}: UseCopilotActionsParams) {
  const isExecutingWorkflowRef = useRef(false);
  const workflowRunIdRef = useRef(0);
  const workflowPromiseRef = useRef<Promise<void> | null>(null);
  const processActionsRef = useRef<
    ((userText: string, replyContent: string, structuredActions?: QuantaAction[], targetBotMsgId?: string) => void) | null
  >(null);

  const handleSubmitSupportTicket = useCallback(
    (ticketData: SupportTicketActionData) =>
      runSubmitSupportTicket(ticketData, {
        currentScreen,
        screenLabel,
        currentUser,
        userHonorific,
        onShowToast,
      }),
    [currentScreen, screenLabel, currentUser, userHonorific, onShowToast]
  );

  const handlePatchQuestion = useCallback(
    (patchData: PatchQuestionActionData) =>
      runPatchQuestion(patchData, {
        currentUser,
        activeQuestion,
        onUpdateQuestion,
        onShowToast,
        setMessages,
      }),
    [activeQuestion, currentUser, onUpdateQuestion, onShowToast, setMessages]
  );

  const handleImportExam = useCallback(
    (importData: ImportExamActionData, targetScreen: ScreenId = 'bank') =>
      runImportExam(
        importData,
        {
          activeBook,
          currentUser,
          onGenerateSuccess,
          onNavigate,
          onShowToast,
          setMessages,
        },
        targetScreen
      ),
    [activeBook, currentUser, onGenerateSuccess, onNavigate, onShowToast, setMessages]
  );

  const handleAutoGenerateExam = useCallback(
    (blueprint: ExamBlueprintActionData) =>
      runAutoGenerateExam(blueprint, {
        activeBook,
        currentUser,
        onGenerateSuccess,
        onNavigate,
        onShowToast,
        setMessages,
      }),
    [activeBook, currentUser, onGenerateSuccess, onNavigate, onShowToast, setMessages]
  );
  const handledConfirmSessionsRef = useRef<Set<string>>(new Set());

  const processStructuredOrFallbackActions = useCallback(
    (userText: string, replyContent: string, structuredActions?: QuantaAction[], targetBotMsgId?: string) => {
      const actionsList = Array.isArray(structuredActions) ? structuredActions : [];

      const confirmData: any = actionsList.find((a) => a.type === 'confirmation_required')?.data || null;
      if (confirmData) {
        const sessionId = String(confirmData.sessionId || confirmData.session_id || '').trim();
        const rawDanger = String(confirmData.dangerLevel || confirmData.danger_level || 'danger').toLowerCase();
        const dangerLevel: QuantaDangerLevel = rawDanger === 'payment' ? 'payment' : 'danger';
        const title = String(confirmData.title || 'Xác nhận thực hiện thao tác').trim();
        const summary = String(
          confirmData.summary ||
            confirmData.description ||
            'Thao tác này có tác động quan trọng. Thầy/Cô có chắc chắn muốn tiếp tục không?'
        ).trim();
        const targetLabel = confirmData.targetLabel || confirmData.target_label || undefined;
        const confirmLabel = confirmData.confirmLabel || confirmData.confirm_label || undefined;
        const cancelLabel = confirmData.cancelLabel || confirmData.cancel_label || undefined;

        void requestQuantaConfirmation({
          sessionId,
          title,
          summary,
          targetLabel,
          dangerLevel,
          confirmLabel,
          cancelLabel,
        }).then((confirmed) => {
          if (!handleSendMessage || !processActionsRef.current) return;
          if (sessionId) {
            if (handledConfirmSessionsRef.current.has(sessionId)) return;
            handledConfirmSessionsRef.current.add(sessionId);
            if (handledConfirmSessionsRef.current.size > 50) {
              const oldest = handledConfirmSessionsRef.current.values().next().value;
              if (oldest) handledConfirmSessionsRef.current.delete(oldest);
            }
          }
          if (confirmed) {
            const proceedText = String(confirmData.originalMessage || `Xác nhận: ${title}`).trim();
            void handleSendMessage(processActionsRef.current, proceedText, undefined, {
              confirmedSessionId: sessionId,
              disambiguationChoiceId: '__confirm__',
            });
          } else if (sessionId) {
            void handleSendMessage(processActionsRef.current, `Hủy thao tác: ${title}`, undefined, {
              confirmedSessionId: sessionId,
              disambiguationChoiceId: '__cancel__',
            });
          } else {
            onShowToast?.('info', 'Đã hủy thao tác', 'Quanta đã hủy thao tác theo yêu cầu của Thầy/Cô.');
          }
        });
        return;
      }

      // 0. Bàn tay ảo Quanta: Thu thập toàn bộ chuỗi hành động virtual_hands từ backend để chạy tuần tự đa bước (Abort-Before-Replace)
      const virtualHandsActs = actionsList.filter((a) => a.type === 'virtual_hands');
      const isLightweightImmediate =
        virtualHandsActs.length > 0 &&
        virtualHandsActs.every((a) => {
          const actType = (a?.data as any)?.actionType;
          return actType === 'navigate' || actType === 'toggle_particles';
        });
      if (virtualHandsActs.length > 0) {
        let myRunPromise: Promise<void> | null = null;
        myRunPromise = (async () => {
          let runId = 0;
          if (!isLightweightImmediate) {
            runId = ++workflowRunIdRef.current;
            const prevPromise = workflowPromiseRef.current;
            if (isExecutingWorkflowRef.current || prevPromise) {
              quantaRecoveryBus.requestAbort();
              quantaUIDispatcher.abort();
              QuantaVisualPlayer.abort();
              if (prevPromise) {
                await Promise.race([prevPromise, new Promise((r) => setTimeout(r, 1500))]);
              }
            }
            if (workflowRunIdRef.current !== runId) return;
            quantaRecoveryBus.clearAbort();
            isExecutingWorkflowRef.current = true;
          }
          try {
            const execOk = await executeVirtualHandActions({
              userText,
              replyContent,
              currentScreen,
              structuredActions: virtualHandsActs,
              chatHistory: messages,
              onNavigate,
            });
            if (!isLightweightImmediate && workflowRunIdRef.current !== runId) return;
            if (execOk) {
              const hasExamStartOnly =
                virtualHandsActs.some((a) => (a?.data as any)?.actionType === 'exam_generation') &&
                !virtualHandsActs.some((a) => (a?.data as any)?.actionType === 'wait_for');
              const confirmBadge = hasExamStartOnly
                ? `\n\n> **✓ Đã thực thi cấu hình & bấm kích hoạt Sinh đề trên giao diện Bước 2.**`
                : `\n\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (${virtualHandsActs.length}/${virtualHandsActs.length} bước).`;
              setMessages((prev) => {
                let realIdx = targetBotMsgId
                  ? prev.findIndex((m) => m.id === targetBotMsgId && m.role === 'assistant')
                  : -1;
                if (realIdx < 0) {
                  const revIdx = [...prev].reverse().findIndex((m) => m.role === 'assistant');
                  if (revIdx < 0) return prev;
                  realIdx = prev.length - 1 - revIdx;
                }
                const target = prev[realIdx];
                if (
                  !target ||
                  target.content.includes('Đã xác nhận hoàn tất trên giao diện thực tế') ||
                  target.content.includes('Đã thực thi cấu hình & bấm kích hoạt')
                ) {
                  return prev;
                }
                const next = [...prev];
                next[realIdx] = { ...target, content: `${target.content}${confirmBadge}` };
                return next;
              });
            } else if (!quantaRecoveryBus.isAborted()) {
              const warnBadge =
                '\n\n> **⚠️ Thao tác trên giao diện chưa hoàn tất hoàn toàn.** Vui lòng kiểm tra trạng thái thực tế trên màn hình hoặc thử lại giúp em ạ.';
              setMessages((prev) => {
                let realIdx = targetBotMsgId
                  ? prev.findIndex((m) => m.id === targetBotMsgId && m.role === 'assistant')
                  : -1;
                if (realIdx < 0) {
                  const revIdx = [...prev].reverse().findIndex((m) => m.role === 'assistant');
                  if (revIdx < 0) return prev;
                  realIdx = prev.length - 1 - revIdx;
                }
                const target = prev[realIdx];
                if (!target || target.content.includes('Thao tác trên giao diện chưa hoàn tất')) {
                  return prev;
                }
                const next = [...prev];
                next[realIdx] = { ...target, content: `${target.content}${warnBadge}` };
                return next;
              });
            }
          } finally {
            if (!isLightweightImmediate && workflowRunIdRef.current === runId) {
              isExecutingWorkflowRef.current = false;
              if (workflowPromiseRef.current === myRunPromise) {
                workflowPromiseRef.current = null;
              }
            }
          }
        })();
        if (!isLightweightImmediate) {
          workflowPromiseRef.current = myRunPromise;
        }
        void myRunPromise;
      } else {
        const navAct = actionsList.find((a) => a.type === 'navigate' && a.data?.targetScreen);
        if (navAct?.data?.targetScreen) {
          const targetScr = navAct.data.targetScreen;
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen: targetScr } }));
          }
          void quantaUIDispatcher
            .dispatch({
              type: 'NAVIGATE_SCREEN',
              payload: { screen: targetScr },
            })
            .then((navOk) => {
              if (!navOk) onNavigate?.(targetScr);
            });
        }
      }

      const hasSupportV3 = virtualHandsActs.some((a) => {
        const d = a?.data as any;
        return d?.commandId === 'support.ticket' || d?.v3Command?.commandId === 'support.ticket' || d?.v3Command?.command === 'support.ticket';
      });
      const ticketAct = actionsList.find((a) => a.type === 'support_ticket');
      if (!hasSupportV3 && ticketAct?.data) {
        const ticketPayload = ticketAct.data as SupportTicketActionData;
        if (ticketPayload.autoSubmit === true) {
          setTimeout(() => void handleSubmitSupportTicket(ticketPayload), 250);
        }
      }

      const patchAct = actionsList.find((a) => a.type === 'patch_question');
      if (patchAct?.data) {
        const patchPayload = patchAct.data as PatchQuestionActionData;
        if (patchPayload.autoExecute === true) {
          setTimeout(() => void handlePatchQuestion(patchPayload), 250);
        }
      }

      const importAct = actionsList.find((a) => a.type === 'import_exam');
      if (importAct?.data) {
        const importPayload = importAct.data as ImportExamActionData;
        if (importPayload.autoExecute === true) {
          const targetScreen = /bước 3|duyệt|thẩm định/i.test(userText) ? 'review' : importPayload.targetScreen || 'bank';
          setTimeout(() => void handleImportExam(importPayload, targetScreen), 400);
        }
      }
    },
    [
      handleSubmitSupportTicket,
      handlePatchQuestion,
      handleImportExam,
      handleSendMessage,
      messages,
      currentScreen,
      onNavigate,
      onShowToast,
      setMessages,
    ]
  );

  processActionsRef.current = processStructuredOrFallbackActions;

  const handleSelectDisambiguation = useCallback(
    (sessionId: string, choiceId: string, label: string) => {
      if (!handleSendMessage || !processActionsRef.current) return;
      void handleSendMessage(processActionsRef.current, label, undefined, {
        confirmedSessionId: sessionId,
        disambiguationChoiceId: choiceId,
      });
    },
    [handleSendMessage]
  );

  return {
    handleSubmitSupportTicket,
    handlePatchQuestion,
    handleImportExam,
    handleAutoGenerateExam,
    handleSelectDisambiguation,
    processStructuredOrFallbackActions,
  };
}
