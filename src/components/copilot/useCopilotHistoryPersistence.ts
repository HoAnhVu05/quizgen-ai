import { useState, useEffect, useRef, useCallback } from 'react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { ChatMessage, DEFAULT_WELCOME_MESSAGE } from './types';

export function isTerminalWorkflowStatus(status: unknown): boolean {
  const s = String(status || '').trim().toLowerCase();
  return s === 'completed' || s === 'failed' || s === 'aborted';
}

export function sanitizeStaleWorkflowMessages(msgs: ChatMessage[]): ChatMessage[] {
  const cleaned: ChatMessage[] = [];
  for (const m of msgs) {
    if (!m || !Array.isArray(m.actions) || m.actions.length === 0) {
      cleaned.push(m);
      continue;
    }
    const nextActions = m.actions.filter(
      (a) => a?.type !== 'workflow_live' || isTerminalWorkflowStatus(a?.data?.status)
    );
    if (m.id?.startsWith('workflow-') && nextActions.length === 0 && !(m.content || '').trim()) {
      continue;
    }
    cleaned.push(nextActions.length !== m.actions.length ? { ...m, actions: nextActions } : m);
  }
  return cleaned;
}

interface UseCopilotHistoryPersistenceParams {
  isOpen: boolean;
  currentUser: UserProfile | null;
  userHonorific: string;
  screenLabel: string;
  activeBookName?: string;
  isLoadingRef: React.MutableRefObject<boolean>;
  lastLocalMutationAtRef: React.MutableRefObject<number>;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useCopilotHistoryPersistence({
  isOpen,
  currentUser,
  userHonorific,
  screenLabel,
  activeBookName,
  isLoadingRef,
  lastLocalMutationAtRef,
  onShowToast,
}: UseCopilotHistoryPersistenceParams) {
  const [academicMemory, setAcademicMemory] = useState<any>(null);
  const [hasMoreHistory, setHasMoreHistory] = useState(false);
  const [isLoadingOlder, setIsLoadingOlder] = useState(false);
  const hasHydratedRef = useRef(false);
  const hasLiveWorkflowInSessionRef = useRef(false);
  const pendingResetMemoryAtRef = useRef<number>(0);
  const pendingClearHistoryAtRef = useRef<number>(0);
  const welcomeContextRef = useRef({ userHonorific, screenLabel, activeBookName });

  useEffect(() => {
    welcomeContextRef.current = { userHonorific, screenLabel, activeBookName };
  }, [userHonorific, screenLabel, activeBookName]);

  const userChatKey = currentUser?.email
    ? `quizgen_copilot_chat_${currentUser.email.toLowerCase().trim()}`
    : 'quizgen_copilot_chat';

  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    try {
      const email = currentUser?.email?.toLowerCase().trim();
      const specificKey = email ? `quizgen_copilot_chat_${email}` : null;
      const saved = specificKey
        ? localStorage.getItem(specificKey) || sessionStorage.getItem(specificKey)
        : localStorage.getItem('quizgen_copilot_chat') || sessionStorage.getItem('quizgen_copilot_chat');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          const sanitized = sanitizeStaleWorkflowMessages(parsed);
          if (sanitized.length > 0) return sanitized;
        }
      }
    } catch {}
    return [DEFAULT_WELCOME_MESSAGE(userHonorific, screenLabel, activeBookName)];
  });

  const fetchServerHistory = useCallback(async (isCancelled?: () => boolean) => {
    if (isLoadingRef.current) return;
    const fetchStartedAt = Date.now();
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/history?limit=100`, { method: 'GET' });
      if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt || (isCancelled && isCancelled())) return;
      if (!res.ok) return;
      const data = await res.json();
      if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt || (isCancelled && isCancelled())) return;
      hasHydratedRef.current = true;
      setHasMoreHistory(Boolean(data?.hasMore));
      const serverMsgs: ChatMessage[] = Array.isArray(data?.messages) ? data.messages : [];
      if (serverMsgs.length === 0) return;

      const badgePattern = /\n\n>\s*\*\*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*/;
      const stripConfirmBadge = (s: string) => (s || '').replace(new RegExp(badgePattern.source, 'g'), '').trim();

      setMessages((prev) => {
        if (isLoadingRef.current || lastLocalMutationAtRef.current > fetchStartedAt) return prev;
        const matchedLocalIds = new Set<string>();
        const mergedServerMsgs = serverMsgs.map((sMsg) => {
          const sClean = stripConfirmBadge(sMsg.content || '');
          const localMatch = prev.find(
            (p) => p.id === sMsg.id || (p.role === sMsg.role && stripConfirmBadge(p.content || '') === sClean && sClean !== '')
          );
          if (!localMatch) return sMsg;
          matchedLocalIds.add(localMatch.id);
          let nextMsg: ChatMessage = { ...sMsg, traceId: sMsg.traceId || localMatch.traceId, userFeedback: sMsg.userFeedback || localMatch.userFeedback };
          const badgeMatch = (localMatch.content || '').match(badgePattern);
          if (badgeMatch && !(sMsg.content || '').includes(badgeMatch[0].trim())) {
            nextMsg = { ...nextMsg, content: `${sMsg.content}${badgeMatch[0]}` };
          }
          if (hasLiveWorkflowInSessionRef.current && localMatch.actions?.some((a) => a.type === 'workflow_live')) {
            const activeLive = localMatch.actions.filter((a) => a.type === 'workflow_live' && !isTerminalWorkflowStatus(a.data?.status));
            return { ...nextMsg, actions: [...(nextMsg.actions || []).filter((a) => a.type !== 'workflow_live'), ...activeLive] };
          }
          return nextMsg;
        });

        const localWorkflowMsgs = hasLiveWorkflowInSessionRef.current
          ? prev.filter((p) => {
              if (p.id.startsWith('welcome') || matchedLocalIds.has(p.id) || mergedServerMsgs.some((m) => m.id === p.id)) return false;
              const isWorkflow = p.id.startsWith('workflow-') || p.actions?.some((a) => a.type === 'workflow_live');
              const liveAction = p.actions?.find((a) => a.type === 'workflow_live');
              return Boolean(isWorkflow && liveAction && !isTerminalWorkflowStatus(liveAction.data?.status));
            })
          : [];

        const prevNonWelcome = prev.filter((m) => !m.id.startsWith('welcome'));
        const newNonWelcome = [...mergedServerMsgs, ...localWorkflowMsgs];
        if (
          prevNonWelcome.length === newNonWelcome.length &&
          prevNonWelcome.every((pm, idx) => {
            const nm = newNonWelcome[idx];
            return pm.id === nm.id && pm.content === nm.content && pm.traceId === nm.traceId && pm.userFeedback === nm.userFeedback && JSON.stringify(pm.actions || []) === JSON.stringify(nm.actions || []);
          })
        ) {
          return prev;
        }
        const { userHonorific: h, screenLabel: s, activeBookName: b } = welcomeContextRef.current;
        const welcome = DEFAULT_WELCOME_MESSAGE(h, s, b);
        if (newNonWelcome.length > 0) welcome.timestamp = '';
        return [welcome, ...newNonWelcome];
      });
    } catch {}
  }, [isLoadingRef, lastLocalMutationAtRef]);

  const handleLoadOlderHistory = useCallback(async () => {
    if (isLoadingOlder || isLoadingRef.current) return;
    const oldestDated = messages.find((m) => !m.id.startsWith('welcome') && m.createdAt);
    if (!oldestDated?.createdAt) {
      setHasMoreHistory(false);
      return;
    }
    setIsLoadingOlder(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/history?limit=100&before=${encodeURIComponent(oldestDated.createdAt)}`, { method: 'GET' });
      if (!res.ok) return;
      const data = await res.json();
      setHasMoreHistory(Boolean(data?.hasMore));
      const olderMsgs: ChatMessage[] = Array.isArray(data?.messages) ? data.messages : [];
      if (olderMsgs.length === 0) return;
      setMessages((prev) => {
        const existingIds = new Set(prev.map((p) => p.id));
        const uniqueOlder = olderMsgs.filter((o) => !existingIds.has(o.id));
        if (uniqueOlder.length === 0) return prev;
        const welcomeIdx = prev.findIndex((m) => m.id.startsWith('welcome'));
        if (welcomeIdx >= 0) {
          return [{ ...prev[welcomeIdx], timestamp: '' }, ...uniqueOlder, ...prev.filter((_, idx) => idx !== welcomeIdx)];
        }
        return [...uniqueOlder, ...prev];
      });
    } catch {} finally {
      setIsLoadingOlder(false);
    }
  }, [isLoadingOlder, isLoadingRef, messages]);

  useEffect(() => {
    let cancelled = false;
    hasHydratedRef.current = false;
    if (currentUser?.email) {
      try {
        const saved = localStorage.getItem(`quizgen_copilot_chat_${currentUser.email.toLowerCase().trim()}`);
        if (saved) {
          const parsed = JSON.parse(saved);
          if (Array.isArray(parsed) && parsed.length > 1 && !cancelled) setMessages(sanitizeStaleWorkflowMessages(parsed));
        }
      } catch {}
    }
    void fetchServerHistory(() => cancelled);
    return () => { cancelled = true; };
  }, [currentUser?.email, fetchServerHistory]);

  useEffect(() => {
    if (!isOpen || hasHydratedRef.current) return;
    let cancelled = false;
    void fetchServerHistory(() => cancelled);
    return () => { cancelled = true; };
  }, [isOpen, fetchServerHistory]);

  useEffect(() => {
    if (!messages?.length) return;
    try {
      const compactMsgs = sanitizeStaleWorkflowMessages(messages.slice(-100)).map((m) =>
        !m.attachments?.length
          ? m
          : { ...m, attachments: m.attachments.map((att) => (att.data && att.data.length > 65536 ? { ...att, data: att.url ? undefined : att.data.slice(0, 65536) } : att)) }
      );
      const payload = JSON.stringify(compactMsgs);
      if (userChatKey) {
        localStorage.setItem(userChatKey, payload);
        sessionStorage.setItem(userChatKey, payload);
      }
    } catch {}
  }, [messages, userChatKey]);

  useEffect(() => {
    const handleWorkflowUpdate = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (!detail) return;
      hasLiveWorkflowInSessionRef.current = !isTerminalWorkflowStatus(detail?.status);
      lastLocalMutationAtRef.current = Date.now();
      setMessages((prev) => {
        if (prev.length === 0) return prev;
        let lastUserIdx = -1;
        for (let i = prev.length - 1; i >= 0; i--) {
          if (prev[i].role === 'user') { lastUserIdx = i; break; }
        }
        let targetIdx = -1;
        for (let i = prev.length - 1; i > lastUserIdx; i--) {
          if (prev[i].actions?.some((a) => a.type === 'workflow_live') || prev[i].id.startsWith('workflow-')) {
            targetIdx = i; break;
          }
        }
        if (targetIdx === -1) {
          const lastIdx = prev.length - 1;
          if (lastIdx > lastUserIdx && prev[lastIdx]?.role === 'assistant') targetIdx = lastIdx;
          else {
            return [...prev, { id: `workflow-${Date.now()}`, role: 'assistant', content: '', timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }), actions: [{ type: 'workflow_live', data: detail }] }];
          }
        }
        const updated = prev.map((msg, idx) => {
          if (idx === targetIdx) return { ...msg, actions: [...(msg.actions || []).filter((a) => a.type !== 'workflow_live'), { type: 'workflow_live', data: detail }] };
          if (idx > lastUserIdx && msg.actions?.some((a) => a.type === 'workflow_live')) return { ...msg, actions: msg.actions.filter((a) => a.type !== 'workflow_live') };
          return msg;
        });
        return updated.filter((msg, idx) => !(idx > lastUserIdx && idx !== targetIdx && msg.id.startsWith('workflow-') && !msg.actions?.length && !msg.content?.trim()));
      });
    };
    window.addEventListener('quanta:workflow-update', handleWorkflowUpdate);
    return () => window.removeEventListener('quanta:workflow-update', handleWorkflowUpdate);
  }, [lastLocalMutationAtRef]);

  const loadAcademicMemory = useCallback(async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/memory`, { method: 'GET' });
      if (res.ok) setAcademicMemory((await res.json())?.memory || null);
    } catch {}
  }, []);

  const handleResetAcademicMemory = useCallback(async () => {
    const now = Date.now();
    if (now - pendingResetMemoryAtRef.current > 4000) {
      pendingResetMemoryAtRef.current = now;
      onShowToast?.('warning', 'Xác nhận đặt lại trí nhớ', 'Bấm nút Đặt lại trí nhớ thêm 1 lần nữa trong 4 giây để xác nhận.');
      return;
    }
    pendingResetMemoryAtRef.current = 0;
    try {
      const res = await apiClient.fetch(`${API_BASE}/ai/chat/memory`, { method: 'DELETE' });
      if (res.ok) {
        setAcademicMemory(null);
        onShowToast?.('info', 'Đã đặt lại trí nhớ Quanta', 'Hồ sơ học thuật động đã được làm mới.');
      }
    } catch {}
  }, [onShowToast]);

  const handleClearHistory = useCallback(async () => {
    const now = Date.now();
    if (now - pendingClearHistoryAtRef.current > 4000) {
      pendingClearHistoryAtRef.current = now;
      onShowToast?.('warning', 'Xác nhận xóa lịch sử trò chuyện', 'Bấm nút Làm mới đoạn chat thêm 1 lần nữa trong 4 giây để xóa toàn bộ.');
      return;
    }
    pendingClearHistoryAtRef.current = 0;
    lastLocalMutationAtRef.current = Date.now();
    hasHydratedRef.current = true;
    setMessages([DEFAULT_WELCOME_MESSAGE(userHonorific, screenLabel, activeBookName)]);
    try {
      if (userChatKey) { localStorage.removeItem(userChatKey); sessionStorage.removeItem(userChatKey); }
      localStorage.removeItem('quizgen_copilot_chat');
      sessionStorage.removeItem('quizgen_copilot_chat');
    } catch {}
    try {
      await apiClient.fetch(`${API_BASE}/ai/chat/history`, { method: 'DELETE' });
    } catch {}
  }, [userHonorific, screenLabel, activeBookName, userChatKey, lastLocalMutationAtRef, onShowToast]);

  return {
    messages, setMessages, academicMemory, hasMoreHistory, isLoadingOlder,
    loadAcademicMemory, handleLoadOlderHistory, handleResetAcademicMemory, handleClearHistory,
  };
}
