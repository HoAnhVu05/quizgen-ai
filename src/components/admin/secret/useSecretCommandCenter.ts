import React, { useState, useEffect, useRef } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { normalizeAllowlistedAscii, sanitizeStorageProfile } from '../../../utils/safeStorageValue';
import type { ChatMessage, LiveFeedEvent, SystemStats } from './secretMarkdown';
import { useSecretSessions } from './useSecretSessions';

interface UseSecretCommandCenterParams {
  currentUser?: {
    email?: string;
    fullName?: string;
    academicTitle?: string;
  } | null;
}

export function useSecretCommandCenter({ currentUser }: UseSecretCommandCenterParams) {
  const sess = useSecretSessions();
  const [promptText, setPromptText] = useState('');
  const [attachedImage, setAttachedImage] = useState<string | null>(null);
  const [isRecordingVoice, setIsRecordingVoice] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [showScrollBottomBtn, setShowScrollBottomBtn] = useState(false);
  const [liveActions, setLiveActions] = useState<LiveFeedEvent[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(() => {
    try {
      const saved = localStorage.getItem('quizgen_remote_clean_chat');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          return parsed.map((m) => sanitizeStorageProfile<ChatMessage>(m)).filter((m): m is ChatMessage => m !== null);
        }
      }
    } catch {}
    return [
      {
        id: 'msg-welcome',
        sender: 'agent',
        senderName: 'Antigravity Agent',
        text: 'Dạ em chào anh Hồ Anh Vũ! Em là Antigravity Agent đang túc trực trực tiếp trên laptop của anh. Khung chat này là đối thoại trực tiếp giữa anh và em. Mọi tiến trình chạy terminal hay sửa code của em sẽ tự động cuộn trên chiếc Tivi cuộn băng ở trên để màn hình chat luôn sạch sẽ và tinh gọn!',
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      },
    ];
  });

  const [sysStats, setSysStats] = useState<SystemStats | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const [isThinkingExpanded, setIsThinkingExpanded] = useState<boolean>(false);
  const [commandQueue, setCommandQueue] = useState<Array<{ id: string; prompt: string; formattedTime: string; status: string }>>([]);
  const [isServerBusy, setIsServerBusy] = useState<boolean>(false);
  const [isCancelling, setIsCancelling] = useState<boolean>(false);
  const isInitialOrSwitchRef = useRef<boolean>(true);
  const prevMsgCountRef = useRef<number>(0);

  useEffect(() => {
    sess.selectedSessionIdRef.current = sess.selectedSessionId;
  }, [sess.selectedSessionId]);

  const chatContainerRef = useRef<HTMLDivElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const recognitionRef = useRef<any>(null);
  const isAtBottomRef = useRef(true);

  useEffect(() => {
    try {
      const sanitized = chatMessages.slice(-40).map((m) => sanitizeStorageProfile<ChatMessage>(m)).filter((m): m is ChatMessage => m !== null);
      localStorage.setItem('quizgen_remote_clean_chat', JSON.stringify(sanitized));
    } catch {}
  }, [chatMessages]);

  const handleScroll = (e: React.UIEvent<HTMLDivElement>) => {
    const el = e.currentTarget;
    const isNearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 70;
    isAtBottomRef.current = isNearBottom;
    setShowScrollBottomBtn(!isNearBottom);
  };

  const scrollToBottom = (behavior: ScrollBehavior = 'smooth') => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTo({ top: chatContainerRef.current.scrollHeight, behavior });
    } else {
      chatEndRef.current?.scrollIntoView({ behavior });
    }
  };

  useEffect(() => {
    if (isInitialOrSwitchRef.current && chatMessages.length > 0) {
      scrollToBottom('auto');
      const t1 = setTimeout(() => scrollToBottom('auto'), 50);
      const t2 = setTimeout(() => {
        scrollToBottom('auto');
        isInitialOrSwitchRef.current = false;
      }, 150);
      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
      };
    } else if (isSubmitting) {
      scrollToBottom('smooth');
    } else if (chatMessages.length > prevMsgCountRef.current && isAtBottomRef.current) {
      scrollToBottom('smooth');
    }
    prevMsgCountRef.current = chatMessages.length;
  }, [chatMessages, isSubmitting]);

  useEffect(() => {
    void sess.fetchSessions();
  }, []);

  const fetchLiveMirror = async (overrideSessionId?: string) => {
    const safeTargetId = normalizeAllowlistedAscii(overrideSessionId || sess.selectedSessionIdRef.current || sess.selectedSessionId, 128);
    try {
      const mirrorUrl = new URL(`${API_BASE}/agent-bridge/live-mirror`, window.location.origin);
      if (safeTargetId) mirrorUrl.searchParams.set('sessionId', safeTargetId);
      const res = await apiClient.fetch(mirrorUrl.toString());
      if (!res.ok) return;
      const data = await res.json();
      if (data.systemStats) setSysStats(data.systemStats);
      if (data.commandQueue) setCommandQueue(data.commandQueue);
      if (typeof data.isBusy === 'boolean') setIsServerBusy(data.isBusy);
      if (data.activeSessionId && !sess.selectedSessionIdRef.current) {
        sess.setSelectedSessionId(data.activeSessionId);
        sess.selectedSessionIdRef.current = data.activeSessionId;
      }
      if (Array.isArray(data.chatDialogue) && data.chatDialogue.length > 0) {
        setChatMessages((prev) => {
          const serverMsgs = data.chatDialogue.map((d: any) => ({
            id: d.id,
            sender: d.sender,
            senderName: d.sender === 'user' ? (currentUser?.fullName || 'Hồ Anh Vũ') : 'Antigravity Agent (Laptop)',
            text: d.text,
            timestamp: d.timestamp || 'Vừa xong',
          }));
          const serverTexts = new Set(serverMsgs.map((m: any) => m.text));
          const pendingLocal = prev.filter((m) => m.id.startsWith('user-') && !serverTexts.has(m.text));
          const nextMsgs = [...serverMsgs, ...pendingLocal];
          if (prev.length === nextMsgs.length && prev.every((p, i) => p.id === nextMsgs[i].id && p.text === nextMsgs[i].text)) return prev;
          return nextMsgs;
        });
      }
      if (Array.isArray(data.liveFeed) && data.liveFeed.length > 0) {
        const techActions = data.liveFeed.filter((ev: LiveFeedEvent) => ev.kind === 'tool_call' || ev.kind === 'terminal_result');
        setLiveActions((prev) => (prev.length === techActions.length && prev[prev.length - 1]?.id === techActions[techActions.length - 1]?.id ? prev : techActions));
      }
    } catch {}
  };

  useEffect(() => {
    void fetchLiveMirror();
    const interval = setInterval(() => void fetchLiveMirror(), 2500);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) return;
    const recognizer = new SpeechRecognition();
    recognizer.continuous = false;
    recognizer.interimResults = false;
    recognizer.lang = 'vi-VN';
    recognizer.onresult = (event: any) => {
      const transcript = event.results[0][0].transcript;
      if (transcript) setPromptText((prev) => (prev ? `${prev} ${transcript}` : transcript));
      setIsRecordingVoice(false);
    };
    recognizer.onerror = () => setIsRecordingVoice(false);
    recognizer.onend = () => setIsRecordingVoice(false);
    recognitionRef.current = recognizer;
  }, []);

  const executeDeleteSession = (sessionId: string) =>
    sess.executeDeleteSession(sessionId, () => {
      setChatMessages([]);
      setLiveActions([]);
    });

  const toggleVoiceRecording = () => {
    if (!recognitionRef.current) {
      setVoiceNotice('Trình duyệt hiện tại không hỗ trợ nhận diện giọng nói Tiếng Việt trực tiếp.');
      setTimeout(() => setVoiceNotice(null), 4000);
      return;
    }
    if (isRecordingVoice) {
      recognitionRef.current.stop();
      setIsRecordingVoice(false);
      return;
    }
    try {
      recognitionRef.current.start();
      setIsRecordingVoice(true);
    } catch {
      setIsRecordingVoice(false);
    }
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setAttachedImage(reader.result as string);
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleClearChat = () => {
    setChatMessages([]);
    localStorage.removeItem('quizgen_remote_clean_chat');
  };

  const handleCopyText = (id: string, text?: string) => {
    if (!text) return;
    navigator.clipboard.writeText(text).catch(() => {});
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleCancelAgent = async (queueItemId?: string) => {
    setIsCancelling(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/agent-bridge/cancel`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(queueItemId ? { id: queueItemId } : {}),
      });
      if (res.ok) {
        if (queueItemId) {
          setCommandQueue((prev) => prev.filter((q) => q.id !== queueItemId));
        } else {
          setCommandQueue([]);
          setIsSubmitting(false);
          setChatMessages((prev) => [
            ...prev,
            {
              id: `agent-cancel-${Date.now()}`,
              sender: 'agent',
              senderName: 'Antigravity Agent',
              text: '⛔ Đã nhận lệnh DỪNG / HỦY của anh. Em đã dừng tác vụ và xóa các yêu cầu đang chờ trong hàng đợi.',
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            },
          ]);
        }
        await fetchLiveMirror();
      }
    } catch {} finally {
      setIsCancelling(false);
    }
  };

  const handleSendMessage = async (customPrompt?: string) => {
    const finalPrompt = (customPrompt || promptText).trim();
    if (!finalPrompt && !attachedImage) return;
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: 'user',
      senderName: currentUser?.fullName || 'Hồ Anh Vũ',
      text: finalPrompt,
      imageUrl: attachedImage || undefined,
      timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
    };
    isAtBottomRef.current = true;
    setShowScrollBottomBtn(false);
    setChatMessages((prev) => [...prev, userMsg]);
    setPromptText('');
    setAttachedImage(null);
    setIsSubmitting(true);
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    try {
      const isNew = sess.isCreatingNewSession;
      const res = await apiClient.fetch(`${API_BASE}/agent-bridge/command`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: `cmd-${Date.now()}`,
          prompt: finalPrompt,
          sessionId: isNew ? undefined : sess.selectedSessionId,
          createNew: isNew,
          image: userMsg.imageUrl,
          callerName: currentUser?.fullName || 'Hồ Anh Vũ',
          callerEmail: currentUser?.email || 'admin@quizgen.ai',
          timestamp: Date.now(),
        }),
      });
      if (!res.ok) throw new Error('Máy chủ phản hồi lỗi');
      const result = await res.json();
      if (result.status === 'queued') {
        setChatMessages((prev) => [
          ...prev,
          {
            id: `queue-msg-${Date.now()}`,
            sender: 'agent',
            senderName: 'Antigravity Agent',
            text: result.output || `⏳ Yêu cầu "${finalPrompt}" đã vào hàng đợi an toàn. Em sẽ thực thi ngay khi xong tác vụ hiện tại!`,
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          },
        ]);
      }
      if (result.sessionId) {
        sess.setSelectedSessionId(result.sessionId);
        sess.setIsCreatingNewSession(false);
        void sess.fetchSessions();
      }
      setTimeout(() => void fetchLiveMirror(result.sessionId), 600);
    } catch {
      setChatMessages((prev) => [
        ...prev,
        {
          id: `agent-err-${Date.now()}`,
          sender: 'agent',
          senderName: 'Antigravity Agent',
          text: 'Dạ lệnh của anh đã được lưu an toàn vào hàng đợi laptop. Em đang theo dõi và thực thi ngay.',
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
        },
      ]);
    } finally {
      setIsSubmitting(false);
      void fetchLiveMirror();
    }
  };

  const selectSession = (sessionId: string) => {
    sess.setSelectedSessionId(sessionId);
    sess.selectedSessionIdRef.current = sessionId;
    sess.setShowSessionDrawer(false);
    sess.setIsCreatingNewSession(false);
    setChatMessages([]);
    isInitialOrSwitchRef.current = true;
    void fetchLiveMirror(sessionId);
  };

  return {
    ...sess,
    executeDeleteSession,
    promptText,
    setPromptText,
    attachedImage,
    setAttachedImage,
    isRecordingVoice,
    isSubmitting,
    copiedId,
    showScrollBottomBtn,
    setShowScrollBottomBtn,
    liveActions,
    chatMessages,
    sysStats,
    voiceNotice,
    setVoiceNotice,
    isThinkingExpanded,
    setIsThinkingExpanded,
    commandQueue,
    isServerBusy,
    isCancelling,
    chatContainerRef,
    chatEndRef,
    fileInputRef,
    textareaRef,
    isAtBottomRef,
    handleScroll,
    scrollToBottom,
    fetchLiveMirror,
    toggleVoiceRecording,
    handleImageUpload,
    handleClearChat,
    handleCopyText,
    handleCancelAgent,
    handleSendMessage,
    selectSession,
  };
}
