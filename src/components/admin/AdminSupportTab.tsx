import React, { useState, useEffect, useRef } from 'react';
import {
  LifeBuoy,
  RefreshCw,
  Search,
  MessageSquare,
  X,
  Activity,
  Paperclip,
  Maximize2,
  Star,
  Send,
  Clock,
} from 'lucide-react';
import { UserProfile } from '../../types';
import { apiClient, API_BASE } from '../../services/apiClient';
import { ImageLightboxModal } from '../ImageLightboxModal';
import { LollipopChartCard, SemiGaugeCard, StackedSegmentBarCard } from './AdminMiniCharts';

export interface AdminSupportTabProps {
  currentUser: UserProfile | null;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
}

export const AdminSupportTab: React.FC<AdminSupportTabProps> = ({
  currentUser,
  onShowToast,
}) => {
  // ─── Support & Helpdesk Command Center State (Port 8008) ────────────────────
  const [adminSupportTickets, setAdminSupportTickets] = useState<any[]>([]);
  const [adminSupportMetrics, setAdminSupportMetrics] = useState<any | null>(null);
  const [adminSupportSearch, setAdminSupportSearch] = useState('');
  const [adminSupportStatusFilter, setAdminSupportStatusFilter] = useState<string>('all');
  const [adminSupportPriorityFilter, setAdminSupportPriorityFilter] = useState<string>('all');
  const [adminSelectedTicket, setAdminSelectedTicket] = useState<any | null>(null);
  const adminSelectedTicketIdRef = useRef<string | null>(null);
  const isFetchingAdminDetailRef = useRef<boolean>(false);
  const isFetchingAdminSupportRef = useRef<boolean>(false);
  const [adminReplyText, setAdminReplyText] = useState('');
  const [adminIsSendingReply, setAdminIsSendingReply] = useState(false);
  const [adminStatusUpdate, setAdminStatusUpdate] = useState<string>('');
  const [adminIsUpdatingStatus, setAdminIsUpdatingStatus] = useState(false);
  const [isLoadingSupport, setIsLoadingSupport] = useState(false);
  const [adminLightboxImage, setAdminLightboxImage] = useState<string | null>(null);

  const formatVnDateTime = (dtStr?: string) => {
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
  };

  const fetchAdminSupportData = async (silent = false) => {
    if (isFetchingAdminSupportRef.current) return;
    isFetchingAdminSupportRef.current = true;
    if (!silent) setIsLoadingSupport(true);
    try {
      const headers: Record<string, string> = {
        'x-user-role': 'ADMIN',
        'x-user-email': currentUser?.email || 'quizgen.ai.team@gmail.com',
        'x-user-id': currentUser?.id || 'usr-adm-quizgen',
      };
      const [ticketsRes, metricsRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/support/tickets`, { headers }),
        apiClient.fetch(`${API_BASE}/support/admin/metrics`, { headers }),
      ]);
      if (ticketsRes.ok) {
        const data = await ticketsRes.json();
        const list = Array.isArray(data) ? data : [];
        setAdminSupportTickets(list);
      }
      if (metricsRes.ok) {
        const metrics = await metricsRes.json();
        setAdminSupportMetrics(metrics);
      }
    } catch (err) {
      console.warn('[ADMIN SUPPORT] Lỗi tải dữ liệu hỗ trợ:', err);
    } finally {
      if (!silent) setIsLoadingSupport(false);
      isFetchingAdminSupportRef.current = false;
    }
  };

  const fetchAdminTicketDetail = async (ticketId: string) => {
    if (adminSelectedTicketIdRef.current !== ticketId) return;
    if (isFetchingAdminDetailRef.current) return;
    isFetchingAdminDetailRef.current = true;
    try {
      const headers: Record<string, string> = {
        'x-user-role': 'ADMIN',
        'x-user-email': currentUser?.email || 'quizgen.ai.team@gmail.com',
        'x-user-id': currentUser?.id || 'usr-adm-quizgen',
      };
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${ticketId}`, { headers });
      if (res.ok) {
        if (adminSelectedTicketIdRef.current !== ticketId) return; // Loại bỏ phản hồi trễ của phiếu khác
        const detail = await res.json();
        setAdminSelectedTicket(detail);
        setAdminStatusUpdate(detail.status);
      }
    } catch (err) {
      console.error('[ADMIN SUPPORT] Lỗi tải chi tiết ticket:', err);
    } finally {
      isFetchingAdminDetailRef.current = false;
    }
  };

  const handleAdminSelectTicket = (t: any) => {
    adminSelectedTicketIdRef.current = t.id;
    setAdminSelectedTicket(t); // Chọn tức thì (Optimistic UI), không bị lag
    setAdminStatusUpdate(t.status);
    void fetchAdminTicketDetail(t.id);
  };

  const handleAdminDeselectTicket = () => {
    adminSelectedTicketIdRef.current = null;
    setAdminSelectedTicket(null);
  };

  const handleAdminSendReply = async () => {
    if (!adminSelectedTicket || !adminReplyText.trim()) return;
    setAdminIsSendingReply(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${adminSelectedTicket.id}/messages`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'x-user-role': 'ADMIN',
          'x-user-email': currentUser?.email || 'quizgen.ai.team@gmail.com',
          'x-user-id': currentUser?.id || 'usr-adm-quizgen',
        },
        body: JSON.stringify({
          sender_role: 'ADMIN',
          sender_name: currentUser?.fullName || 'Chuyên viên Hỗ trợ Kỹ thuật QuizGen AI',
          content: adminReplyText.trim(),
          message_body: adminReplyText.trim(),
        }),
      });
      if (res.ok) {
        setAdminReplyText('');
        onShowToast('success', 'Đã Gửi Phản Hồi', 'Giảng viên sẽ nhận được thông báo phản hồi ngay.');
        await fetchAdminTicketDetail(adminSelectedTicket.id);
        await fetchAdminSupportData(true);
      } else {
        const err = await res.json().catch(() => ({}));
        const errMsg = typeof err?.detail === 'string'
          ? err.detail
          : Array.isArray(err?.detail)
          ? err.detail.map((i: any) => i?.msg || String(i)).join('; ')
          : 'Lỗi server';
        onShowToast('error', 'Không thể gửi phản hồi', errMsg);
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message);
    } finally {
      setAdminIsSendingReply(false);
    }
  };

  const handleAdminUpdateStatus = async (newStatus: string) => {
    if (!adminSelectedTicket || !newStatus) return;
    setAdminIsUpdatingStatus(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${adminSelectedTicket.id}/status`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'x-user-role': 'ADMIN',
          'x-user-email': currentUser?.email || 'quizgen.ai.team@gmail.com',
          'x-user-id': currentUser?.id || 'usr-adm-quizgen',
        },
        body: JSON.stringify({
          status: newStatus,
          note: `Trạng thái cập nhật bởi Admin ${currentUser?.fullName || 'QuizGen AI Team'}`,
        }),
      });
      if (res.ok) {
        onShowToast('success', 'Đã Cập Nhật Trạng Thái', `Ticket chuyển sang ${newStatus}`);
        setAdminStatusUpdate(newStatus);
        setAdminSelectedTicket((prev: any) => (prev ? { ...prev, status: newStatus } : null));
        setAdminSupportTickets((prev) =>
          prev.map((t) => (t.id === adminSelectedTicket.id ? { ...t, status: newStatus } : t))
        );
        await fetchAdminTicketDetail(adminSelectedTicket.id);
        await fetchAdminSupportData(true);
      } else {
        const err = await res.json().catch(() => ({}));
        const errMsg = typeof err?.detail === 'string'
          ? err.detail
          : Array.isArray(err?.detail)
          ? err.detail.map((i: any) => i?.msg || String(i)).join('; ')
          : 'Lỗi server';
        onShowToast('error', 'Cập nhật thất bại', errMsg);
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message);
    } finally {
      setAdminIsUpdatingStatus(false);
    }
  };

  // Smart Polling: Khi ở tab "support" và KHÔNG mở phiếu, cập nhật hàng đợi mỗi 5s
  useEffect(() => {
    if (!adminSelectedTicket) {
      void fetchAdminSupportData(false);
      const interval = setInterval(() => {
        void fetchAdminSupportData(true);
      }, 5000);
      return () => clearInterval(interval);
    }
  }, [!adminSelectedTicket]);

  // Smart Polling: Khi đang mở một ticket, tự động cập nhật chi tiết & tin nhắn phiếu đó mỗi 4s
  useEffect(() => {
    if (!adminSelectedTicket?.id) {
      adminSelectedTicketIdRef.current = null;
      return;
    }
    const ticketId = adminSelectedTicket.id;
    adminSelectedTicketIdRef.current = ticketId;

    const interval = setInterval(() => {
      if (adminSelectedTicketIdRef.current === ticketId) {
        void fetchAdminTicketDetail(ticketId);
      }
    }, 4000);

    return () => clearInterval(interval);
  }, [adminSelectedTicket?.id]);

  const filteredTickets = adminSupportTickets.filter((t) => {
    const matchSearch =
      !adminSupportSearch.trim() ||
      (t.subject || t.title || '').toLowerCase().includes(adminSupportSearch.toLowerCase()) ||
      t.user_email?.toLowerCase().includes(adminSupportSearch.toLowerCase()) ||
      t.id?.toLowerCase().includes(adminSupportSearch.toLowerCase());
    const matchStatus = adminSupportStatusFilter === 'all' || t.status === adminSupportStatusFilter;
    const matchPriority = adminSupportPriorityFilter === 'all' || t.priority === adminSupportPriorityFilter;
    return matchSearch && matchStatus && matchPriority;
  });

  const statusBadges: Record<string, { label: string; bg: string; text: string; border: string }> = {
    OPEN: { label: 'Chờ xử lý', bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200' },
    IN_PROGRESS: { label: 'Đang giải quyết', bg: 'bg-sky-50', text: 'text-sky-700', border: 'border-sky-200' },
    RESOLVED: { label: 'Đã giải quyết', bg: 'bg-emerald-50', text: 'text-emerald-700', border: 'border-emerald-200' },
    CLOSED: { label: 'Đã đóng', bg: 'bg-slate-100', text: 'text-slate-600', border: 'border-slate-200' },
  };

  const priorityBadges: Record<string, { label: string; bg: string }> = {
    CRITICAL: { label: 'Khẩn cấp', bg: 'bg-rose-100 text-rose-700' },
    HIGH: { label: 'Ưu tiên cao', bg: 'bg-amber-100 text-amber-800' },
    MEDIUM: { label: 'Trung bình', bg: 'bg-blue-100 text-blue-800' },
    LOW: { label: 'Thấp', bg: 'bg-slate-100 text-slate-700' },
  };

  const cannedResponses = [
    'Kính chào Thầy/Cô, đội ngũ kỹ thuật QuizGen AI đã tiếp nhận sự cố và đang tiến hành xử lý.',
    'Sự cố đã được kiểm tra và khắc phục hoàn tất. Kính mời Thầy/Cô tải lại trang (F5) để kiểm tra lại kết quả.',
    'Để hỗ trợ chính xác hơn, kính nhờ Thầy/Cô cung cấp thêm ảnh chụp màn hình F12 Console hoặc thông tin chi tiết.',
  ];

  const statusCounts = { OPEN: 0, IN_PROGRESS: 0, RESOLVED: 0, CLOSED: 0 };
  const categoryCounts: Record<string, number> = {};
  for (const t of adminSupportTickets) {
    const st = String(t.status || 'OPEN').toUpperCase();
    if (st in statusCounts) (statusCounts as any)[st] += 1;
    else statusCounts.OPEN += 1;

    const cat = t.category || 'Khác';
    categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;
  }
  const activeOpenCount = statusCounts.OPEN + statusCounts.IN_PROGRESS;
  const slaPct = Number(
    adminSupportMetrics?.sla_compliance_rate_percent ??
      adminSupportMetrics?.sla_compliance_rate ??
      100
  );
  const csatVal =
    adminSupportMetrics?.average_csat_stars != null
      ? `${Number(adminSupportMetrics.average_csat_stars).toFixed(1)} / 5.0`
      : 'Chưa có';
  const catPalette = ['#008689', '#6366f1', '#f59e0b', '#ec4899', '#10b981'];
  const catLollipops = Object.entries(categoryCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
    .map(([label, value], idx) => ({
      label,
      value,
      color: catPalette[idx % catPalette.length],
    }));

  const priorityDots: Record<string, string> = {
    CRITICAL: 'bg-rose-500',
    HIGH: 'bg-amber-500',
    MEDIUM: 'bg-sky-500',
    LOW: 'bg-slate-400',
  };

  return (
    <div className="space-y-5">
      {/* Modern Clean Helpdesk Header */}
      <div className="bg-white border border-slate-200/90 rounded-2xl px-6 py-5 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-[#008689] to-teal-600 text-white flex items-center justify-center shadow-sm shrink-0">
            <LifeBuoy className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h3 className="text-lg font-extrabold text-slate-900 tracking-tight">
                Hỗ trợ kỹ thuật
              </h3>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200/80">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                Trực tuyến
              </span>
              {activeOpenCount > 0 && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-700 border border-amber-200/80">
                  {activeOpenCount} phiếu cần xử lý
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Tiếp nhận phản ánh, chẩn đoán lỗi F12 tự động và phản hồi trực tiếp với giảng viên.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={() => fetchAdminSupportData(false)}
            disabled={isLoadingSupport}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition-all cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-slate-500 ${isLoadingSupport ? 'animate-spin' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>
      </div>

      {/* Diverse Real-Data Support Analytics (Semi-Gauge + Stacked Bar + Lollipop) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <SemiGaugeCard
          title="Hiệu Quả SLA & Hài Lòng CSAT"
          subtitle="Cam kết phản hồi < 30 phút (support.db)"
          percent={slaPct}
          displayValue={`${slaPct}%`}
          displaySub={`CSAT: ${csatVal} (${adminSupportMetrics?.total_feedbacks ?? 0} đánh giá)`}
          color={slaPct >= 85 ? '#008689' : slaPct >= 65 ? '#f59e0b' : '#ef4444'}
          footerStats={[
            { label: 'Tổng phiếu', value: `${adminSupportMetrics?.total_tickets ?? adminSupportTickets.length}`, tone: 'text-slate-900' },
            { label: 'Đang mở', value: `${activeOpenCount}`, tone: activeOpenCount > 0 ? 'text-amber-600' : 'text-emerald-600' },
          ]}
        />
        <StackedSegmentBarCard
          title="Tiến Độ Xử Lý Phiếu Hỗ Trợ"
          subtitle="Phân tầng trạng thái phiếu thực tế"
          data={[
            { label: 'Mới mở', value: statusCounts.OPEN, color: '#ef4444' },
            { label: 'Đang xử lý', value: statusCounts.IN_PROGRESS, color: '#f59e0b' },
            { label: 'Đã giải quyết', value: statusCounts.RESOLVED, color: '#10b981' },
            { label: 'Đã đóng', value: statusCounts.CLOSED, color: '#64748b' },
          ]}
        />
        <LollipopChartCard
          title="Danh Mục Sự Cố Nổi Bật"
          subtitle="Phân loại yêu cầu thực tế từ giảng viên"
          data={catLollipops}
          valueFormatter={(v) => `${v} phiếu`}
        />
      </div>

      {/* Unified Split-Pane Helpdesk Inbox Shell */}
      <div className="bg-white border border-slate-200/90 rounded-2xl shadow-xs overflow-hidden grid grid-cols-1 lg:grid-cols-12 lg:h-[760px]">
        {/* Left Pane: Inbox Queue & Filters */}
        <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-slate-200/80 bg-slate-50/40 flex flex-col min-h-[420px] lg:min-h-0">
          {/* Sticky Search & Filter Header */}
          <div className="p-3.5 border-b border-slate-200/80 bg-white space-y-2.5 shrink-0">
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={adminSupportSearch}
                  onChange={(e) => setAdminSupportSearch(e.target.value)}
                  placeholder="Tìm mã phiếu, tiêu đề, email..."
                  className="w-full pl-8.5 pr-7 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:bg-white focus:border-[#008689] transition-all"
                />
                {adminSupportSearch && (
                  <button
                    type="button"
                    onClick={() => setAdminSupportSearch('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
              <select
                value={adminSupportPriorityFilter}
                onChange={(e) => setAdminSupportPriorityFilter(e.target.value)}
                className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-700 font-semibold focus:outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
              >
                <option value="all">Ưu tiên</option>
                <option value="CRITICAL">Khẩn cấp</option>
                <option value="HIGH">Cao</option>
                <option value="MEDIUM">Trung bình</option>
                <option value="LOW">Thấp</option>
              </select>
            </div>

            {/* Compact Status Filter Pills */}
            <div className="flex items-center gap-1 overflow-x-auto pb-0.5">
              {[
                { id: 'all', label: 'Tất cả', count: adminSupportTickets.length },
                { id: 'OPEN', label: 'Mới mở', count: statusCounts.OPEN },
                { id: 'IN_PROGRESS', label: 'Đang xử lý', count: statusCounts.IN_PROGRESS },
                { id: 'RESOLVED', label: 'Đã xong', count: statusCounts.RESOLVED },
                { id: 'CLOSED', label: 'Đã đóng', count: statusCounts.CLOSED },
              ].map((pill) => {
                const active = adminSupportStatusFilter === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setAdminSupportStatusFilter(pill.id)}
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap shrink-0 ${
                      active
                        ? 'bg-slate-900 text-white'
                        : 'bg-slate-100/90 text-slate-600 hover:bg-slate-200/70'
                    }`}
                  >
                    <span>{pill.label}</span>
                    <span className={`text-[10px] font-bold ${active ? 'text-teal-300' : 'text-slate-400'}`}>
                      {pill.count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Queue Count Strip */}
          <div className="px-4 py-2 border-b border-slate-200/70 bg-slate-50/70 flex items-center justify-between text-[11px] font-semibold text-slate-500 shrink-0">
            <span>Hàng đợi ({filteredTickets.length})</span>
            {isLoadingSupport && <span className="text-[#008689] animate-pulse">Đang đồng bộ...</span>}
          </div>

          {/* Scrollable Inbox List */}
          <div className="flex-1 overflow-y-auto divide-y divide-slate-200/70">
            {filteredTickets.length === 0 ? (
              <div className="p-10 text-center space-y-2.5">
                <div className="w-11 h-11 rounded-2xl bg-white border border-slate-200 text-slate-400 mx-auto flex items-center justify-center">
                  <LifeBuoy className="w-5 h-5" />
                </div>
                <p className="font-bold text-slate-700 text-xs">Không có phiếu hỗ trợ nào</p>
                <p className="text-[11px] text-slate-400">
                  Thử đổi bộ lọc trạng thái hoặc từ khóa tìm kiếm.
                </p>
              </div>
            ) : (
              filteredTickets.map((t) => {
                const isSelected = adminSelectedTicket?.id === t.id;
                const sBadge = statusBadges[t.status] || statusBadges.OPEN;
                const pBadge = priorityBadges[t.priority] || priorityBadges.MEDIUM;
                const pDot = priorityDots[t.priority] || priorityDots.MEDIUM;

                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => handleAdminSelectTicket(t)}
                    className={`w-full text-left px-4 py-3.5 transition-all cursor-pointer border-l-[3px] ${
                      isSelected
                        ? 'bg-teal-50/60 border-l-[#008689]'
                        : 'bg-transparent border-l-transparent hover:bg-white'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className={`w-2 h-2 rounded-full shrink-0 ${pDot}`} title={pBadge.label} />
                        <span className="font-mono text-[10px] font-bold text-slate-400">
                          #{t.id.slice(0, 8)}
                        </span>
                      </div>
                      <span className="inline-flex items-center gap-1 text-[10px] text-slate-400 shrink-0">
                        <Clock className="w-2.5 h-2.5" />
                        {new Date(t.created_at || Date.now()).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>

                    <div className={`font-bold text-xs line-clamp-1 mb-1 ${isSelected ? 'text-[#006e70]' : 'text-slate-900'}`}>
                      {t.subject || t.title}
                    </div>
                    <div className="text-[11px] text-slate-500 line-clamp-1 mb-2">
                      {t.description}
                    </div>

                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[10px] text-slate-500 font-medium">
                        {t.user_email}
                      </span>
                      <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold border shrink-0 ${sBadge.bg} ${sBadge.text} ${sBadge.border}`}>
                        {sBadge.label}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right Pane: Ticket Conversation & Diagnostics Workspace */}
        <div className="lg:col-span-8 flex flex-col bg-white min-h-[520px] lg:min-h-0">
          {!adminSelectedTicket ? (
            <div className="flex-1 flex flex-col items-center justify-center p-10 text-center bg-slate-50/25">
              <div className="w-14 h-14 rounded-2xl bg-teal-50 border border-teal-100 text-[#008689] flex items-center justify-center mb-3.5 shadow-2xs">
                <MessageSquare className="w-6 h-6" />
              </div>
              <h4 className="font-bold text-slate-800 text-sm">Chọn một phiếu hỗ trợ để xử lý</h4>
              <p className="text-xs text-slate-400 mt-1.5 max-w-sm leading-relaxed">
                Nhấp vào bất kỳ yêu cầu nào ở danh sách bên trái để xem thông số chẩn đoán F12, ảnh chụp lỗi và nhắn tin trực tiếp với giảng viên.
              </p>
            </div>
          ) : (
            <>
              {/* Sticky Ticket Detail Top Bar */}
              <div className="px-5 py-3.5 border-b border-slate-200/80 bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-3 shrink-0">
                <div className="flex items-start gap-3 min-w-0">
                  <div className="w-9 h-9 rounded-xl bg-slate-900 text-white font-bold text-xs flex items-center justify-center shrink-0 uppercase">
                    {(adminSelectedTicket.user_email || 'GV').slice(0, 2)}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h4 className="text-sm font-extrabold text-slate-900 truncate">
                        {adminSelectedTicket.subject || adminSelectedTicket.title}
                      </h4>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 ${priorityBadges[adminSelectedTicket.priority]?.bg || 'bg-slate-100 text-slate-700'}`}>
                        {priorityBadges[adminSelectedTicket.priority]?.label || adminSelectedTicket.priority}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-[11px] text-slate-500 mt-0.5 flex-wrap">
                      <span className="font-mono text-slate-400">#{adminSelectedTicket.id.slice(0, 8)}</span>
                      <span>•</span>
                      <span className="font-semibold text-slate-700 truncate">{adminSelectedTicket.user_email}</span>
                      <span className="px-1.5 py-0.2 rounded bg-teal-50 text-[#008689] font-bold text-[10px] border border-teal-200/70 uppercase">
                        {adminSelectedTicket.user_tier || adminSelectedTicket.user_plan_tier || 'FREE'}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Status Action Controls */}
                <div className="flex items-center gap-1.5 shrink-0">
                  <select
                    value={adminStatusUpdate}
                    onChange={(e) => setAdminStatusUpdate(e.target.value)}
                    className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689] cursor-pointer"
                  >
                    <option value="OPEN">Chờ xử lý</option>
                    <option value="IN_PROGRESS">Đang xử lý</option>
                    <option value="RESOLVED">Đã giải quyết</option>
                    <option value="CLOSED">Đã đóng</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => handleAdminUpdateStatus(adminStatusUpdate)}
                    disabled={adminIsUpdatingStatus || adminStatusUpdate === adminSelectedTicket.status}
                    className="px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white text-xs font-bold transition-all cursor-pointer"
                  >
                    {adminIsUpdatingStatus ? 'Đang lưu...' : 'Cập nhật'}
                  </button>
                  <button
                    type="button"
                    onClick={handleAdminDeselectTicket}
                    className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
                    title="Đóng chi tiết phiếu"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {/* Scrollable Ticket Context + Conversation Body */}
              <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4 bg-slate-50/40">
                {/* Original Request + Diagnostics + Attachments Unified Card */}
                <div className="bg-white border border-slate-200/80 rounded-2xl p-4 space-y-3.5 shadow-2xs">
                  <div className="flex items-center justify-between text-[11px] font-bold text-slate-400 uppercase tracking-wider">
                    <span>Nội dung phản ánh ban đầu</span>
                    {adminSelectedTicket.category && (
                      <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 normal-case font-semibold">
                        {adminSelectedTicket.category}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-800 leading-relaxed whitespace-pre-line">
                    {adminSelectedTicket.description}
                  </p>

                  {/* Compact F12 Environment Pills */}
                  {adminSelectedTicket.error_context_json && (() => {
                    try {
                      const errCtx = typeof adminSelectedTicket.error_context_json === 'string'
                        ? JSON.parse(adminSelectedTicket.error_context_json)
                        : adminSelectedTicket.error_context_json;
                      return (
                        <div className="pt-3 border-t border-slate-100 space-y-2">
                          <div className="flex items-center gap-1.5 text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                            <Activity className="w-3 h-3 text-[#008689]" />
                            <span>Thông số môi trường F12 tự động</span>
                          </div>
                          <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                            <span className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200/80 text-slate-700">
                              OS: <strong>{errCtx.os || 'Windows'}</strong>
                            </span>
                            <span className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200/80 text-slate-700">
                              Browser: <strong>{errCtx.browser || 'Chrome/Edge'}</strong>
                            </span>
                            <span className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200/80 text-slate-700">
                              {errCtx.resolution || '1920x1080'}
                            </span>
                            {errCtx.last_http_status && (
                              <span className="px-2 py-1 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 font-bold">
                                HTTP {errCtx.last_http_status}
                              </span>
                            )}
                            {errCtx.url && (
                              <span className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200/80 text-slate-600 truncate max-w-full">
                                {errCtx.url}
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    } catch {
                      return null;
                    }
                  })()}

                  {/* Attached Screenshots Strip */}
                  {adminSelectedTicket.attachments && adminSelectedTicket.attachments.length > 0 && (
                    <div className="pt-3 border-t border-slate-100 space-y-2">
                      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
                        <Paperclip className="w-3 h-3 text-slate-400" />
                        <span>Đính kèm ({adminSelectedTicket.attachments.length})</span>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {adminSelectedTicket.attachments.map((att: any, idx: number) => {
                          const isImg = att.file_name?.match(/\.(png|jpg|jpeg|webp|gif)$/i) || att.file_url?.match(/\.(png|jpg|jpeg|webp|gif)$/i) || att.file_url?.startsWith('data:image');
                          return (
                            <div
                              key={att.id || idx}
                              onClick={() => isImg && setAdminLightboxImage(att.file_url)}
                              className="group relative w-28 h-20 rounded-xl overflow-hidden border border-slate-200 bg-slate-100 flex items-center justify-center cursor-pointer hover:border-[#008689] transition-all"
                            >
                              {isImg ? (
                                <img
                                  src={att.file_url}
                                  alt={att.file_name || 'Screenshot'}
                                  className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                                />
                              ) : (
                                <div className="text-center p-1.5">
                                  <Paperclip className="w-4 h-4 text-slate-400 mx-auto mb-0.5" />
                                  <span className="text-[9px] font-mono text-slate-600 truncate block max-w-[90px]">{att.file_name}</span>
                                </div>
                              )}
                              <div className="absolute inset-0 bg-slate-950/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white text-[10px] font-bold gap-1">
                                <Maximize2 className="w-3 h-3" />
                                <span>Xem</span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>

                {/* CSAT Feedback Banner */}
                {adminSelectedTicket.feedback ? (
                  <div className="p-3.5 bg-amber-50/70 border border-amber-200/80 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                    <div className="space-y-1">
                      <div className="flex items-center gap-1.5">
                        {[1, 2, 3, 4, 5].map((star) => (
                          <Star
                            key={star}
                            className={`w-3.5 h-3.5 ${
                              star <= adminSelectedTicket.feedback.rating_stars
                                ? 'text-amber-500 fill-amber-400'
                                : 'text-slate-300'
                            }`}
                          />
                        ))}
                        <span className="text-xs font-bold text-amber-900 ml-1">
                          Đánh giá CSAT: {adminSelectedTicket.feedback.rating_stars}/5
                        </span>
                      </div>
                      {adminSelectedTicket.feedback.feedback_text && (
                        <p className="text-xs text-slate-700 italic">
                          "{adminSelectedTicket.feedback.feedback_text}"
                        </p>
                      )}
                    </div>
                    {adminSelectedTicket.feedback.created_at && (
                      <span className="text-[10px] text-amber-700/80 font-mono shrink-0">
                        {formatVnDateTime(adminSelectedTicket.feedback.created_at)}
                      </span>
                    )}
                  </div>
                ) : (
                  (adminSelectedTicket.status === 'RESOLVED' || adminSelectedTicket.status === 'CLOSED') && (
                    <div className="px-3.5 py-2 bg-slate-100/80 border border-slate-200/80 rounded-xl flex items-center justify-between text-[11px] text-slate-500">
                      <span className="flex items-center gap-1.5">
                        <Star className="w-3.5 h-3.5 text-slate-400" />
                        Giảng viên chưa gửi đánh giá CSAT cho phiếu này.
                      </span>
                    </div>
                  )
                )}

                {/* Conversation Thread */}
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <span className="h-px flex-1 bg-slate-200/80" />
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                      Lịch sử trao đổi ({adminSelectedTicket.messages?.length || 0})
                    </span>
                    <span className="h-px flex-1 bg-slate-200/80" />
                  </div>

                  {(adminSelectedTicket.messages || []).length === 0 ? (
                    <p className="text-center text-xs text-slate-400 py-4">
                      Chưa có tin nhắn phản hồi nào. Hãy gửi tin nhắn đầu tiên bên dưới.
                    </p>
                  ) : (
                    (adminSelectedTicket.messages || []).map((msg: any) => {
                      const roleUpper = (msg.sender_role || '').toUpperCase();
                      const isAdminSender = ['ADMIN', 'SUPER_ADMIN', 'SUPPORT_STAFF', 'STAFF'].includes(roleUpper);
                      const text = msg.message_body || msg.content || '';

                      return (
                        <div
                          key={msg.id}
                          className={`flex flex-col ${isAdminSender ? 'items-end' : 'items-start'}`}
                        >
                          <div className="flex items-center gap-1.5 mb-1 px-1 text-[10px] text-slate-400">
                            {!isAdminSender ? (
                              <>
                                <span className="font-bold text-slate-700">{msg.sender_name || 'Giảng viên'}</span>
                                <span>• {formatVnDateTime(msg.created_at)}</span>
                              </>
                            ) : (
                              <>
                                <span>{formatVnDateTime(msg.created_at)} •</span>
                                <span className="font-bold text-[#008689]">Kỹ thuật viên</span>
                              </>
                            )}
                          </div>
                          <div
                            className={`px-4 py-2.5 rounded-2xl text-xs max-w-[82%] leading-relaxed shadow-2xs whitespace-pre-line ${
                              isAdminSender
                                ? 'bg-[#008689] text-white rounded-tr-xs'
                                : 'bg-white text-slate-800 rounded-tl-xs border border-slate-200/90'
                            }`}
                          >
                            {text}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>

              {/* Sticky Bottom Reply Composer */}
              <div className="p-4 border-t border-slate-200/80 bg-white space-y-2.5 shrink-0">
                {/* Quick Canned Chips */}
                <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
                  <span className="text-[10px] font-bold text-slate-400 uppercase shrink-0 mr-1">Mẫu nhanh:</span>
                  {cannedResponses.map((cr, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setAdminReplyText(cr)}
                      className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-teal-50 hover:text-[#008689] text-slate-600 text-[11px] font-medium transition-colors cursor-pointer whitespace-nowrap shrink-0 border border-transparent hover:border-teal-200/80"
                    >
                      {cr.slice(0, 42)}…
                    </button>
                  ))}
                </div>

                {/* Sleek Composer Box */}
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 focus-within:bg-white focus-within:border-[#008689] focus-within:ring-2 focus-within:ring-teal-500/10 transition-all overflow-hidden">
                  <textarea
                    value={adminReplyText}
                    onChange={(e) => setAdminReplyText(e.target.value)}
                    placeholder="Nhập nội dung phản hồi gửi trực tiếp đến giảng viên..."
                    rows={2}
                    className="w-full px-3.5 pt-3 pb-1.5 bg-transparent text-xs text-slate-800 placeholder-slate-400 focus:outline-none leading-relaxed resize-none"
                  />
                  <div className="px-3 pb-2.5 flex items-center justify-between gap-2">
                    <span className="text-[10px] text-slate-400">
                      Đồng bộ trực tiếp với giảng viên sau 3.5 giây
                    </span>
                    <button
                      type="button"
                      onClick={handleAdminSendReply}
                      disabled={adminIsSendingReply || !adminReplyText.trim()}
                      className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] disabled:opacity-40 text-white text-xs font-bold transition-all cursor-pointer shadow-2xs"
                    >
                      <Send className="w-3.5 h-3.5" />
                      <span>{adminIsSendingReply ? 'Đang gửi...' : 'Gửi phản hồi'}</span>
                    </button>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Lightbox Modal for Screenshots */}
      <ImageLightboxModal
        isOpen={Boolean(adminLightboxImage)}
        imageUrl={adminLightboxImage || ''}
        onClose={() => setAdminLightboxImage(null)}
        title="Ảnh chụp sự cố đính kèm (Helpdesk Diagnostic)"
      />
    </div>
  );
};
