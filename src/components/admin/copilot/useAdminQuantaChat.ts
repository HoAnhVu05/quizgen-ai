import { useCallback, useEffect, useRef, useState } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { UserProfile } from '../../../types';
import {
  AdminQuantaAction,
  AdminWorkflowStep,
  executeAdminQuantaActions,
} from '../../../services/quantaAdminExecutor';

export interface AdminChatMsg {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  actions?: AdminQuantaAction[];
  followUps?: string[];
  recommendedTab?: string | null;
  workflowSteps?: AdminWorkflowStep[];
  workflowStatus?: 'running' | 'completed' | 'failed';
  model?: string;
  latencyMs?: number;
}

function buildWelcomeMessage(fullName?: string): AdminChatMsg {
  const who = fullName ? `Admin ${fullName}` : 'Admin';
  return {
    id: 'admin-quanta-welcome',
    role: 'assistant',
    content:
      `Chào **${who}**! Em là **Quanta Admin AI** — trợ lý toàn quyền cho **Cổng Quản Trị** (tách biệt hoàn toàn khỏi trợ lý giảng viên).\n\n` +
      `Em có thể **tự trỏ con trỏ tới từng mục** và **thực thi trực tiếp** mọi nghiệp vụ Admin: quản lý tài khoản (khóa/mở/xóa/RBAC), duyệt đơn VietQR, tạo/xóa gói & voucher, xử lý Ticket, kiểm duyệt Diễn đàn/Q-Group/Tài liệu, dọn Cache, điều chỉnh Token và giám sát 9 dịch vụ.`,
    timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
    followUps: [
      'Kiểm tra sức khỏe 9 microservices',
      'Trỏ tới cài đặt giờ cao điểm',
      'Tóm tắt đơn VietQR chờ duyệt và ticket đang mở',
      'Mở danh sách Người dùng & Phân quyền',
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

  const [messages, setMessages] = useState<AdminChatMsg[]>(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {}
    return [buildWelcomeMessage(currentUser?.fullName)];
  });

  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const isSendingRef = useRef(false);

  const persistLocal = useCallback(
    (next: AdminChatMsg[]) => {
      try {
        localStorage.setItem(storageKey, JSON.stringify(next.slice(-80)));
      } catch {}
    },
    [storageKey]
  );

  const loadHistory = useCallback(async () => {
    if (isSendingRef.current) return;
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/quanta/history?admin_email=${encodeURIComponent(adminEmail)}&limit=80`
      );
      if (!res.ok) return;
      const data = await res.json();
      const serverMsgs: AdminChatMsg[] = Array.isArray(data?.messages) ? data.messages : [];
      if (serverMsgs.length > 0) {
        const next = [buildWelcomeMessage(currentUser?.fullName), ...serverMsgs];
        setMessages(next);
        persistLocal(next);
      }
    } catch {}
  }, [adminEmail, currentUser?.fullName, persistLocal]);

  useEffect(() => {
    if (isOpen) {
      void loadHistory();
    }
  }, [isOpen, loadHistory]);

  const runActionsWithLiveCard = useCallback(
    async (msgId: string, actions: AdminQuantaAction[]) => {
      if (!actions || actions.length === 0) return;
      await executeAdminQuantaActions(actions, {
        onShowToast,
        onStepUpdate: (steps, status) => {
          setMessages((prev) => {
            const next = prev.map((m) =>
              m.id === msgId ? { ...m, workflowSteps: steps, workflowStatus: status } : m
            );
            persistLocal(next);
            return next;
          });
        },
      });
    },
    [onShowToast, persistLocal]
  );

  const sendMessage = useCallback(
    async (overrideText?: string) => {
      const text = (overrideText ?? input).trim();
      if (!text || isSendingRef.current) return;

      isSendingRef.current = true;
      setIsSending(true);
      if (!overrideText) setInput('');

      const userMsg: AdminChatMsg = {
        id: `aq-u-${Date.now()}`,
        role: 'user',
        content: text,
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      };

      setMessages((prev) => {
        const next = [...prev, userMsg];
        persistLocal(next);
        return next;
      });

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
        });

        if (res.status === 404) {
          const notice: AdminChatMsg = {
            id: botMsgId,
            role: 'assistant',
            content:
              'Backend `admin-service` chưa nạp route `/admin/quanta/chat`. Vui lòng khởi động lại `start_backend.py` để kích hoạt Quanta Admin AI.',
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          };
          setMessages((prev) => {
            const next = [...prev, notice];
            persistLocal(next);
            return next;
          });
          return;
        }

        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const actions: AdminQuantaAction[] = Array.isArray(data?.actions) ? data.actions : [];
        const botMsg: AdminChatMsg = {
          id: data?.id || botMsgId,
          role: 'assistant',
          content: String(data?.answer || 'Đã xử lý yêu cầu Admin.'),
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          actions,
          followUps: Array.isArray(data?.followUps) ? data.followUps : [],
          recommendedTab: data?.recommendedTab || null,
          model: data?.model,
          latencyMs: data?.latencyMs,
        };

        setMessages((prev) => {
          const next = [...prev, botMsg];
          persistLocal(next);
          return next;
        });

        const autoActions = actions.filter((a) => a?.autoExecute !== false);
        if (autoActions.length > 0) {
          await runActionsWithLiveCard(botMsg.id, autoActions);
        }
      } catch (err: any) {
        const errMsg: AdminChatMsg = {
          id: botMsgId,
          role: 'assistant',
          content: `Không thể kết nối Quanta Admin AI (${err?.message || 'lỗi mạng'}).`,
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
        };
        setMessages((prev) => {
          const next = [...prev, errMsg];
          persistLocal(next);
          return next;
        });
      } finally {
        isSendingRef.current = false;
        setIsSending(false);
      }
    },
    [input, adminEmail, activeTab, persistLocal, runActionsWithLiveCard]
  );

  const clearHistory = useCallback(async () => {
    try {
      await apiClient.fetch(
        `${API_BASE}/admin/quanta/history?admin_email=${encodeURIComponent(adminEmail)}`,
        { method: 'DELETE' }
      );
    } catch {}
    const fresh = [buildWelcomeMessage(currentUser?.fullName)];
    setMessages(fresh);
    persistLocal(fresh);
  }, [adminEmail, currentUser?.fullName, persistLocal]);

  return {
    messages,
    input,
    setInput,
    isSending,
    sendMessage,
    clearHistory,
    runActionsWithLiveCard,
  };
}
