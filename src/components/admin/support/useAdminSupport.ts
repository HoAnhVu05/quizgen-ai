import { useEffect, useRef, useState } from 'react';
import { UserProfile } from '../../../types';
import { apiClient, API_BASE } from '../../../services/apiClient';

export const SUPPORT_PRIORITY_BADGES: Record<string, { label: string; bg: string }> = {
  CRITICAL: { label: 'Khẩn cấp', bg: 'bg-rose-100 text-rose-700' },
  HIGH: { label: 'Ưu tiên cao', bg: 'bg-amber-100 text-amber-800' },
  MEDIUM: { label: 'Trung bình', bg: 'bg-blue-100 text-blue-800' },
  LOW: { label: 'Thấp', bg: 'bg-slate-100 text-slate-700' },
};

export const SUPPORT_PRIORITY_DOTS: Record<string, string> = {
  CRITICAL: 'bg-rose-500',
  HIGH: 'bg-amber-500',
  MEDIUM: 'bg-sky-500',
  LOW: 'bg-slate-400',
};

export const SUPPORT_STATUS_DOTS: Record<string, { label: string; dot: string; text: string }> = {
  OPEN: { label: 'Mới mở', dot: 'bg-rose-500', text: 'text-rose-600' },
  IN_PROGRESS: { label: 'Đang xử lý', dot: 'bg-amber-500', text: 'text-amber-700' },
  WAITING_USER: { label: 'Chờ user', dot: 'bg-violet-500', text: 'text-violet-700' },
  RESOLVED: { label: 'Đã xong', dot: 'bg-emerald-500', text: 'text-emerald-700' },
  CLOSED: { label: 'Đã đóng', dot: 'bg-slate-400', text: 'text-slate-500' },
};

export const SUPPORT_CANNED_RESPONSES = [
  'Kính chào Thầy/Cô, đội ngũ kỹ thuật QuizGen AI đã tiếp nhận sự cố và đang tiến hành xử lý.',
  'Sự cố đã được kiểm tra và khắc phục hoàn tất. Kính mời Thầy/Cô tải lại trang (F5) để kiểm tra lại kết quả.',
  'Để hỗ trợ chính xác hơn, kính nhờ Thầy/Cô cung cấp thêm ảnh chụp màn hình F12 Console hoặc thông tin chi tiết.',
];

export function formatSupportVnDateTime(dtStr?: string): string {
  if (!dtStr) return '';
  const iso = dtStr.includes('Z') || dtStr.includes('+') ? dtStr : `${dtStr}Z`;
  try {
    const d = new Date(iso);
    const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const date = d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
    return `${time} • ${date}`;
  } catch {
    return dtStr;
  }
}

function extractSupportErrorMessage(err: any): string {
  if (typeof err?.detail === 'string') return err.detail;
  if (Array.isArray(err?.detail)) {
    return err.detail.map((i: any) => i?.msg || String(i)).join('; ');
  }
  return 'Lỗi server';
}

interface UseAdminSupportParams {
  currentUser: UserProfile | null;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
}

export function useAdminSupport({ currentUser, onShowToast }: UseAdminSupportParams) {
  const [tickets, setTickets] = useState<any[]>([]);
  const [metrics, setMetrics] = useState<any | null>(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [priorityFilter, setPriorityFilter] = useState<string>('all');
  const [selectedTicket, setSelectedTicket] = useState<any | null>(null);
  const selectedTicketIdRef = useRef<string | null>(null);
  const isFetchingDetailRef = useRef<boolean>(false);
  const isFetchingListRef = useRef<boolean>(false);
  const [replyText, setReplyText] = useState('');
  const [isSendingReply, setIsSendingReply] = useState(false);
  const [statusUpdate, setStatusUpdate] = useState<string>('');
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [isLoadingSupport, setIsLoadingSupport] = useState(false);
  const [lightboxImage, setLightboxImage] = useState<string | null>(null);
  const [showAnalytics, setShowAnalytics] = useState(true);

  const buildHeaders = (): Record<string, string> => ({
    'x-user-role': 'ADMIN',
    'x-user-email': currentUser?.email || 'quizgen.ai.team@gmail.com',
    'x-user-id': currentUser?.id || 'usr-adm-quizgen',
  });

  const fetchSupportData = async (silent = false) => {
    if (isFetchingListRef.current) return;
    isFetchingListRef.current = true;
    if (!silent) setIsLoadingSupport(true);
    try {
      const headers = buildHeaders();
      const [ticketsRes, metricsRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/support/tickets`, { headers }),
        apiClient.fetch(`${API_BASE}/support/admin/metrics`, { headers }),
      ]);
      if (ticketsRes.ok) {
        const data = await ticketsRes.json();
        setTickets(Array.isArray(data) ? data : []);
      }
      if (metricsRes.ok) {
        setMetrics(await metricsRes.json());
      }
    } catch (err) {
      console.warn('[ADMIN SUPPORT] Lỗi tải dữ liệu hỗ trợ:', err);
    } finally {
      if (!silent) setIsLoadingSupport(false);
      isFetchingListRef.current = false;
    }
  };

  const fetchTicketDetail = async (ticketId: string) => {
    if (selectedTicketIdRef.current !== ticketId || isFetchingDetailRef.current) return;
    isFetchingDetailRef.current = true;
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${ticketId}`, {
        headers: buildHeaders(),
      });
      if (res.ok && selectedTicketIdRef.current === ticketId) {
        const detail = await res.json();
        setSelectedTicket(detail);
        setStatusUpdate(detail.status);
      }
    } catch (err) {
      console.error('[ADMIN SUPPORT] Lỗi tải chi tiết ticket:', err);
    } finally {
      isFetchingDetailRef.current = false;
    }
  };

  const handleSelectTicket = (ticket: any) => {
    selectedTicketIdRef.current = ticket.id;
    setSelectedTicket(ticket);
    setStatusUpdate(ticket.status);
    void fetchTicketDetail(ticket.id);
  };

  const handleDeselectTicket = () => {
    selectedTicketIdRef.current = null;
    setSelectedTicket(null);
  };

  const handleSendReply = async () => {
    if (!selectedTicket || !replyText.trim()) return;
    setIsSendingReply(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${selectedTicket.id}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...buildHeaders() },
        body: JSON.stringify({
          sender_role: 'ADMIN',
          sender_name: currentUser?.fullName || 'Chuyên viên Hỗ trợ Kỹ thuật QuizGen AI',
          content: replyText.trim(),
          message_body: replyText.trim(),
        }),
      });
      if (res.ok) {
        setReplyText('');
        onShowToast('success', 'Đã Gửi Phản Hồi', 'Giảng viên sẽ nhận được thông báo phản hồi ngay.');
        await fetchTicketDetail(selectedTicket.id);
        await fetchSupportData(true);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Không thể gửi phản hồi', extractSupportErrorMessage(err));
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err?.message || 'Không thể gửi phản hồi');
    } finally {
      setIsSendingReply(false);
    }
  };

  const handleUpdateStatus = async (newStatus: string) => {
    if (!selectedTicket || !newStatus) return;
    setIsUpdatingStatus(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${selectedTicket.id}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', ...buildHeaders() },
        body: JSON.stringify({
          status: newStatus,
          note: `Trạng thái cập nhật bởi Admin ${currentUser?.fullName || 'QuizGen AI Team'}`,
        }),
      });
      if (res.ok) {
        onShowToast('success', 'Đã Cập Nhật Trạng Thái', `Ticket chuyển sang ${newStatus}`);
        setStatusUpdate(newStatus);
        setSelectedTicket((prev: any) => (prev ? { ...prev, status: newStatus } : null));
        setTickets((prev) =>
          prev.map((t) => (t.id === selectedTicket.id ? { ...t, status: newStatus } : t))
        );
        await fetchTicketDetail(selectedTicket.id);
        await fetchSupportData(true);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Cập nhật thất bại', extractSupportErrorMessage(err));
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err?.message || 'Không thể cập nhật trạng thái');
    } finally {
      setIsUpdatingStatus(false);
    }
  };

  useEffect(() => {
    if (!selectedTicket) {
      void fetchSupportData(false);
      const interval = setInterval(() => void fetchSupportData(true), 5000);
      return () => clearInterval(interval);
    }
  }, [!selectedTicket]);

  useEffect(() => {
    if (!selectedTicket?.id) {
      selectedTicketIdRef.current = null;
      return;
    }
    const ticketId = selectedTicket.id;
    selectedTicketIdRef.current = ticketId;
    const interval = setInterval(() => {
      if (selectedTicketIdRef.current === ticketId) {
        void fetchTicketDetail(ticketId);
      }
    }, 4000);
    return () => clearInterval(interval);
  }, [selectedTicket?.id]);

  useEffect(() => {
    const onReload = () => {
      void fetchSupportData(true);
      if (selectedTicketIdRef.current) void fetchTicketDetail(selectedTicketIdRef.current);
    };
    window.addEventListener('admin:reload-charts', onReload);
    return () => window.removeEventListener('admin:reload-charts', onReload);
  }, []);

  const filteredTickets = tickets.filter((t) => {
    const q = search.toLowerCase();
    const matchSearch =
      !search.trim() ||
      (t.subject || t.title || '').toLowerCase().includes(q) ||
      String(t.user_email || '').toLowerCase().includes(q) ||
      String(t.id || '').toLowerCase().includes(q);
    const matchStatus = statusFilter === 'all' || t.status === statusFilter;
    const matchPriority = priorityFilter === 'all' || t.priority === priorityFilter;
    return matchSearch && matchStatus && matchPriority;
  });

  const statusCounts = { OPEN: 0, IN_PROGRESS: 0, WAITING_USER: 0, RESOLVED: 0, CLOSED: 0 };
  const categoryCounts: Record<string, number> = {};
  for (const t of tickets) {
    const st = String(t.status || 'OPEN').toUpperCase();
    if (st in statusCounts) (statusCounts as Record<string, number>)[st] += 1;
    else statusCounts.OPEN += 1;
    const cat = t.category || 'Khác';
    categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;
  }

  const activeOpenCount = statusCounts.OPEN + statusCounts.IN_PROGRESS + statusCounts.WAITING_USER;
  const hasMetrics = Boolean(metrics);
  const slaPct = hasMetrics
    ? Number(metrics?.sla_compliance_rate_percent ?? metrics?.sla_compliance_rate ?? 0)
    : 0;
  const csatVal =
    metrics?.average_csat_stars != null
      ? `${Number(metrics.average_csat_stars).toFixed(1)} / 5.0`
      : 'Chưa có';
  const catPalette = ['#008689', '#6366f1', '#f59e0b', '#ec4899', '#10b981'];
  const catLollipops = Object.entries(categoryCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
    .map(([label, value], idx) => ({ label, value, color: catPalette[idx % catPalette.length] }));

  return {
    tickets,
    metrics,
    search,
    setSearch,
    statusFilter,
    setStatusFilter,
    priorityFilter,
    setPriorityFilter,
    selectedTicket,
    replyText,
    setReplyText,
    isSendingReply,
    statusUpdate,
    setStatusUpdate,
    isUpdatingStatus,
    isLoadingSupport,
    lightboxImage,
    setLightboxImage,
    showAnalytics,
    setShowAnalytics,
    filteredTickets,
    statusCounts,
    activeOpenCount,
    hasMetrics,
    slaPct,
    csatVal,
    catLollipops,
    fetchSupportData,
    handleSelectTicket,
    handleDeselectTicket,
    handleSendReply,
    handleUpdateStatus,
  };
}
