import { useCallback, useEffect, useRef, useState } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { UserProfile } from '../../../types';
import { ChatAttachment, ChatMessage } from '../../copilot/types';
import { readChatFiles } from '../../copilot/copilotChatHelpers';
import { executeAdminVirtualHandsActions } from '../../../services/quantaAdminExecutor';
import { quantaUIDispatcher } from '../../../services/quantaUIDispatcher';
import { normalizeAllowlistedAscii } from '../../../utils/safeStorageValue';

const TAB_LABELS: Record<string, string> = {
  overview: 'Tổng quan Hệ thống',
  pipeline_monitor: 'Tiến trình nền NOC',
  users: 'Người dùng & Phân quyền',
  tokens: 'Quản lý Token AI',
  library: 'Thư viện Giáo trình',
  services: 'Trạng thái Dịch vụ',
  audit: 'Nhật ký Kiểm toán',
  exams: 'Đề thi & Giáo trình',
  community: 'Diễn đàn & Q-Group',
  forum: 'Quản lý Diễn đàn',
  qgroup: 'Quản lý Q-Group',
  rbac: 'Ma trận RBAC',
  payments: 'Gói cước & Doanh thu',
  themes: 'Giao diện Lễ hội',
  support: 'Hỗ trợ Kỹ thuật',
};

function buildAdminWelcomeMessage(fullName?: string, activeTab = 'overview'): ChatMessage {
  const who = fullName ? `Admin ${fullName}` : 'Admin';
  const tabName = TAB_LABELS[activeTab] || activeTab;
  return {
    id: 'admin-quanta-welcome',
    role: 'assistant',
    content:
      `Chào **${who}**! Em là **Quanta Admin AI**, trợ lý toàn quyền tại **${tabName}**.\n\n` +
      `Em có thể dùng **Cánh tay robot (Bàn tay ảo)** tự mở tab, trỏ nút, mở hộp thoại và thao tác trực tiếp mọi công việc Admin (cấp gói, khóa/mở/xóa tài khoản, duyệt đơn VietQR, xử lý ticket, kiểm duyệt nội dung, bật/tắt cấu hình & dọn cache).`,
    createdAt: new Date().toISOString(),
    timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
    suggestedActions: [
      'Cấp gói PRO 1 tháng cho tannv2615',
      'Kiểm tra sức khỏe 9 dịch vụ',
      'Trỏ tới cài đặt giờ cao điểm',
      'Tóm tắt đơn VietQR chờ duyệt và ticket đang mở',
    ],
  };
}

export function useAdminQuantaChat(
  currentUser: UserProfile | null,
  activeTab: string,
  isOpen: boolean,
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void
) {
  const adminEmail = (currentUser?.email || 'quizgen.ai.team@gmail.com').trim().toLowerCase();
  const storageKey = `quizgen_admin_quanta_chat_${adminEmail}`;

  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {}
    return [buildAdminWelcomeMessage(currentUser?.fullName, activeTab)];
  });

  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [streamStatus, setStreamStatus] = useState('');
  const [pendingAttachments, setPendingAttachments] = useState<ChatAttachment[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const isSendingRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  const handleAddChatFiles = useCallback(
    async (files: FileList | File[]) => {
      const added = await readChatFiles(files, pendingAttachments.length, onShowToast);
      if (added.length > 0) {
        setPendingAttachments((prev) => [...prev, ...added].slice(0, 5));
      }
    },
    [pendingAttachments.length, onShowToast]
  );

  const persistLocal = useCallback(
    (next: ChatMessage[]) => {
      try {
        localStorage.setItem(storageKey, JSON.stringify(next.slice(-80)));
      } catch {}
    },
    [storageKey]
  );

  // Lắng nghe quanta:admin-workflow-update để cập nhật Thẻ Song Hành workflow_live giống hệt bên Giảng viên
  useEffect(() => {
    const handleAdminWorkflowUpdate = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (!detail) return;
      setMessages((prev) => {
        if (prev.length === 0) return prev;
        let lastUserIdx = -1;
        for (let i = prev.length - 1; i >= 0; i--) {
          if (prev[i].role === 'user') {
            lastUserIdx = i;
            break;
          }
        }
        let targetIdx = -1;
        for (let i = prev.length - 1; i > lastUserIdx; i--) {
          const msg = prev[i];
          if (msg.actions?.some((a) => a.type === 'workflow_live') || msg.id.startsWith('workflow-')) {
            targetIdx = i;
            break;
          }
        }
        if (targetIdx === -1) {
          const lastIdx = prev.length - 1;
          const lastMsg = prev[lastIdx];
          if (lastIdx > lastUserIdx && lastMsg && lastMsg.role === 'assistant') {
            targetIdx = lastIdx;
          } else {
            const wfMsg: ChatMessage = {
              id: `workflow-${Date.now()}`,
              role: 'assistant',
              content: '',
              createdAt: new Date().toISOString(),
              timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
              actions: [{ type: 'workflow_live', data: detail }],
            };
            const next = [...prev, wfMsg];
            persistLocal(next);
            return next;
          }
        }
        const next = prev.map((msg, idx) => {
          if (idx === targetIdx) {
            const filtered = (msg.actions || []).filter((a) => a.type !== 'workflow_live');
            return { ...msg, actions: [...filtered, { type: 'workflow_live', data: detail }] };
          }
          if (idx > lastUserIdx && msg.actions?.some((a) => a.type === 'workflow_live')) {
            return { ...msg, actions: msg.actions.filter((a) => a.type !== 'workflow_live') };
          }
          return msg;
        });
        persistLocal(next);
        return next;
      });
    };

    window.addEventListener('quanta:admin-workflow-update', handleAdminWorkflowUpdate);
    return () => window.removeEventListener('quanta:admin-workflow-update', handleAdminWorkflowUpdate);
  }, [persistLocal]);

  const loadHistory = useCallback(async () => {
    if (isSendingRef.current) return;
    const cleanAdminEmail = normalizeAllowlistedAscii(adminEmail, 160);
    if (!cleanAdminEmail) return;
    try {
      const historyUrl = new URL(`${API_BASE}/admin/quanta/history`, window.location.origin);
      historyUrl.searchParams.set('admin_email', cleanAdminEmail);
      historyUrl.searchParams.set('limit', '80');
      const res = await apiClient.fetch(historyUrl.toString());
      if (!res.ok) return;
      const data = await res.json();
      const serverMsgs: ChatMessage[] = Array.isArray(data?.messages) ? data.messages : [];
      if (serverMsgs.length > 0) {
        const next = [buildAdminWelcomeMessage(currentUser?.fullName, activeTab), ...serverMsgs];
        setMessages(next);
        persistLocal(next);
      }
    } catch {}
  }, [adminEmail, currentUser?.fullName, activeTab, persistLocal]);

  useEffect(() => {
    if (isOpen) void loadHistory();
  }, [isOpen, loadHistory]);

  const handleStopStreaming = useCallback(() => {
    abortControllerRef.current?.abort('manual_stop');
    abortControllerRef.current = null;
    isSendingRef.current = false;
    setIsLoading(false);
    setStreamStatus('');
  }, []);

  const handleSendMessage = useCallback(
    async (textToSend?: string) => {
      const rawText = (textToSend ?? inputMessage).trim();
      const attachmentsToSend = textToSend ? [] : pendingAttachments;
      if ((!rawText && attachmentsToSend.length === 0) || isSendingRef.current) return;

      const attachmentSummary =
        attachmentsToSend.length > 0
          ? `\n\n[Đính kèm ${attachmentsToSend.length} tệp: ${attachmentsToSend.map((a) => a.name).join(', ')}]`
          : '';
      const text = (rawText || `Đã đính kèm ${attachmentsToSend.length} tệp cho Quanta Admin.`) + (rawText ? attachmentSummary : '');

      isSendingRef.current = true;
      setIsLoading(true);
      setStreamStatus('Quanta Admin đang tra cứu dữ liệu & suy nghĩ');
      if (!textToSend) {
        setInputMessage('');
        setPendingAttachments([]);
        if (textareaRef.current) textareaRef.current.style.height = 'auto';
      }

      const userMsg: ChatMessage = {
        id: `aq-u-${Date.now()}`,
        role: 'user',
        content: rawText || `Đính kèm ${attachmentsToSend.length} tệp`,
        attachments: attachmentsToSend.length > 0 ? attachmentsToSend : undefined,
        createdAt: new Date().toISOString(),
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      };

      setMessages((prev) => {
        const next = [...prev, userMsg];
        persistLocal(next);
        return next;
      });

      const controller = new AbortController();
      abortControllerRef.current = controller;
      const botMsgId = `aq-b-${Date.now()}`;

      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/quanta/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: text,
            admin_email: adminEmail,
            active_tab: activeTab,
          }),
          signal: controller.signal,
        });

        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const actions = Array.isArray(data?.actions) ? data.actions : [];
        const botMsg: ChatMessage = {
          id: data?.id || botMsgId,
          role: 'assistant',
          content: String(data?.reply || data?.answer || 'Đã tiếp nhận yêu cầu Admin.'),
          createdAt: data?.createdAt || new Date().toISOString(),
          timestamp: data?.timestamp || new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          actions,
          suggestedActions: Array.isArray(data?.suggestedActions) ? data.suggestedActions : [],
        };

        setMessages((prev) => {
          const next = [...prev, botMsg];
          persistLocal(next);
          return next;
        });

        if (actions.length > 0) {
          const allExecutedOnServer = actions.every((a: any) => Boolean(a?.data?.payload?.alreadyExecuted));
          const execOk = await executeAdminVirtualHandsActions(actions, { onShowToast });
          if (!execOk && allExecutedOnServer) {
            const lastAct = actions[actions.length - 1]?.data || {};
            const targetScreen = String(lastAct.targetScreen || '');
            if (targetScreen) {
              await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: targetScreen } });
            }
            await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
            const label = String(lastAct.intentSummary || 'Đã thực thi & đồng bộ thành công trên hệ thống');
            window.dispatchEvent(
              new CustomEvent('quanta:admin-workflow-update', {
                detail: {
                  workflowName: `Bàn tay ảo Admin: ${label}`,
                  currentStepIndex: 1,
                  totalSteps: 1,
                  stepDescription: 'Đã hoàn tất trên máy chủ & đồng bộ giao diện!',
                  status: 'completed',
                  steps: [{ index: 1, label, status: 'done' }],
                },
              })
            );
            onShowToast?.('success', 'Quanta Admin hoàn tất', label);
          } else if (!execOk) {
            onShowToast?.(
              'warning',
              'Tác vụ Bàn tay ảo chưa hoàn tất',
              'Vui lòng kiểm tra thông báo chi tiết hoặc bấm Ctrl+Shift+R tải lại trang.'
            );
            setMessages((prev) => {
              const next = [
                ...prev,
                {
                  id: `aq-warn-${Date.now()}`,
                  role: 'assistant' as const,
                  content: '⚠️ **Lưu ý thực thi:** Tác vụ Bàn tay ảo vừa rồi chưa hoàn tất đầy đủ trên máy chủ/giao diện. Admin vui lòng kiểm tra lại kết quả hoặc thử ra lệnh lại giúp em ạ.',
                  createdAt: new Date().toISOString(),
                  timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
                },
              ];
              persistLocal(next);
              return next;
            });
          }
        }
      } catch (err: any) {
        if (err?.name !== 'AbortError') {
          const errMsg: ChatMessage = {
            id: botMsgId,
            role: 'assistant',
            content: `Không thể kết nối Quanta Admin (${err?.message || 'lỗi mạng'}).`,
            createdAt: new Date().toISOString(),
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          };
          setMessages((prev) => {
            const next = [...prev, errMsg];
            persistLocal(next);
            return next;
          });
        }
      } finally {
        abortControllerRef.current = null;
        isSendingRef.current = false;
        setIsLoading(false);
        setStreamStatus('');
      }
    },
    [inputMessage, pendingAttachments, adminEmail, activeTab, persistLocal, onShowToast]
  );

  const handleClearHistory = useCallback(async () => {
    try {
      await apiClient.fetch(
        `${API_BASE}/admin/quanta/history?admin_email=${encodeURIComponent(adminEmail)}`,
        { method: 'DELETE' }
      );
    } catch {}
    const fresh = [buildAdminWelcomeMessage(currentUser?.fullName, activeTab)];
    setMessages(fresh);
    persistLocal(fresh);
    onShowToast?.('info', 'Đã xóa lịch sử Quanta Admin', 'Bắt đầu phiên làm việc Admin mới.');
  }, [adminEmail, currentUser?.fullName, activeTab, persistLocal, onShowToast]);

  return {
    messages,
    inputMessage,
    setInputMessage,
    isLoading,
    streamStatus,
    pendingAttachments,
    setPendingAttachments,
    handleAddChatFiles,
    textareaRef,
    handleSendMessage,
    handleStopStreaming,
    handleClearHistory,
  };
}
