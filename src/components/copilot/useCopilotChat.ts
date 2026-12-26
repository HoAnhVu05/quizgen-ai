import { useCallback, useEffect, useRef, useState } from 'react';
import { ScreenId, UserProfile, Question } from '../../types';
import { ChatAttachment } from './types';
import { readChatFiles } from './copilotChatHelpers';
import {
  sanitizeStaleWorkflowMessages,
  useCopilotHistoryPersistence,
} from './useCopilotHistoryPersistence';
import { useCopilotStreamTransport } from './useCopilotStreamTransport';

export { sanitizeStaleWorkflowMessages };

interface UseCopilotChatParams {
  isOpen: boolean;
  currentScreen: ScreenId;
  screenLabel: string;
  currentUser: UserProfile | null;
  userHonorific: string;
  userName: string;
  activeBook: any;
  uploadedBooks: any[];
  effectiveActiveQuestion: Question | null;
  questions?: Question[];
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useCopilotChat({
  isOpen,
  currentScreen,
  screenLabel,
  currentUser,
  userHonorific,
  userName,
  activeBook,
  uploadedBooks,
  effectiveActiveQuestion,
  questions = [],
  onShowToast,
}: UseCopilotChatParams) {
  const [inputMessage, setInputMessage] = useState('');
  const [pendingAttachments, setPendingAttachments] = useState<ChatAttachment[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const isLoadingRef = useRef(false);
  const lastLocalMutationAtRef = useRef<number>(0);

  const {
    messages,
    setMessages,
    academicMemory,
    hasMoreHistory,
    isLoadingOlder,
    loadAcademicMemory,
    handleLoadOlderHistory,
    handleResetAcademicMemory,
    handleClearHistory,
  } = useCopilotHistoryPersistence({
    isOpen,
    currentUser,
    userHonorific,
    screenLabel,
    activeBookName: activeBook?.name,
    isLoadingRef,
    lastLocalMutationAtRef,
    onShowToast,
  });

  const {
    isLoading,
    streamStatus,
    streamingBotMsgId,
    handleStopStreaming,
    handleSendMessage,
  } = useCopilotStreamTransport({
    messages,
    setMessages,
    inputMessage,
    setInputMessage,
    pendingAttachments,
    setPendingAttachments,
    textareaRef,
    isLoadingRef,
    lastLocalMutationAtRef,
    currentScreen,
    screenLabel,
    userName,
    currentUser,
    activeBook,
    uploadedBooks,
    effectiveActiveQuestion,
    questions,
  });

  useEffect(() => {
    isLoadingRef.current = isLoading;
  }, [isLoading]);

  const handleAddChatFiles = useCallback(
    async (fileList: FileList | File[]) => {
      const next = await readChatFiles(fileList, pendingAttachments.length, onShowToast);
      if (next.length > 0) setPendingAttachments((prev) => [...prev, ...next]);
    },
    [pendingAttachments.length, onShowToast]
  );

  return {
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
  };
}
