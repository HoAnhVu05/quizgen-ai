import React from 'react';
import { Clock, LifeBuoy, Search, X } from 'lucide-react';
import {
  SUPPORT_PRIORITY_BADGES,
  SUPPORT_PRIORITY_DOTS,
  SUPPORT_STATUS_DOTS,
} from './useAdminSupport';

export interface AdminSupportQueuePaneProps {
  totalTickets: number;
  filteredTickets: any[];
  statusCounts: {
    OPEN: number;
    IN_PROGRESS: number;
    WAITING_USER: number;
    RESOLVED: number;
    CLOSED: number;
  };
  search: string;
  setSearch: (v: string) => void;
  statusFilter: string;
  setStatusFilter: (v: string) => void;
  priorityFilter: string;
  setPriorityFilter: (v: string) => void;
  selectedTicketId?: string | null;
  onSelectTicket: (ticket: any) => void;
}

export const AdminSupportQueuePane: React.FC<AdminSupportQueuePaneProps> = ({
  totalTickets,
  filteredTickets,
  statusCounts,
  search,
  setSearch,
  statusFilter,
  setStatusFilter,
  priorityFilter,
  setPriorityFilter,
  selectedTicketId,
  onSelectTicket,
}) => {
  const statusPills = [
    { id: 'all', label: 'Tất cả', count: totalTickets },
    { id: 'OPEN', label: 'Mở', count: statusCounts.OPEN },
    { id: 'IN_PROGRESS', label: 'Xử lý', count: statusCounts.IN_PROGRESS },
    { id: 'WAITING_USER', label: 'Chờ user', count: statusCounts.WAITING_USER },
    { id: 'RESOLVED', label: 'Xong', count: statusCounts.RESOLVED },
    { id: 'CLOSED', label: 'Đóng', count: statusCounts.CLOSED },
  ];

  return (
    <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-slate-100 bg-slate-50/30 flex flex-col min-h-[400px] lg:min-h-0">
      <div className="p-3 border-b border-slate-100 bg-white space-y-2.5 shrink-0">
        <div className="flex items-center gap-1.5">
          <div className="relative flex-1">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              type="text"
              data-testid="admin-support-search-input"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Tìm mã phiếu, tiêu đề, email..."
              className="w-full pl-9 pr-7 py-1.5 rounded-xl bg-slate-50/80 border border-slate-200/80 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:bg-white focus:border-[#008689] transition-all"
            />
            {search && (
              <button
                type="button"
                data-testid="admin-support-search-clear-btn"
                onClick={() => setSearch('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
          <select
            data-testid="admin-support-priority-select"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            title="Lọc theo mức độ ưu tiên"
            className="px-2 py-1.5 rounded-xl bg-slate-50/80 border border-slate-200/80 text-[11px] text-slate-600 font-semibold focus:outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
          >
            <option value="all">Ưu tiên</option>
            <option value="CRITICAL">Khẩn cấp</option>
            <option value="HIGH">Cao</option>
            <option value="MEDIUM">Trung bình</option>
            <option value="LOW">Thấp</option>
          </select>
        </div>

        <div className="flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl overflow-x-auto">
          {statusPills.map((pill) => {
            const active = statusFilter === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                data-testid={`admin-support-filter-${pill.id.toLowerCase().replace(/_/g, '-')}-btn`}
                onClick={() => setStatusFilter(pill.id)}
                className={`flex-1 inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap ${
                  active
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <span>{pill.label}</span>
                {pill.count > 0 && (
                  <span className={`text-[10px] ${active ? 'text-[#008689] font-bold' : 'text-slate-400'}`}>
                    {pill.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
        {filteredTickets.length === 0 ? (
          <div className="p-10 text-center space-y-2">
            <div className="w-10 h-10 rounded-xl bg-white border border-slate-200/80 text-slate-400 mx-auto flex items-center justify-center">
              <LifeBuoy className="w-[18px] h-[18px]" />
            </div>
            <p className="font-bold text-slate-700 text-xs">Không có phiếu hỗ trợ nào</p>
            <p className="text-[11px] text-slate-400">Thử đổi bộ lọc hoặc từ khóa tìm kiếm.</p>
          </div>
        ) : (
          filteredTickets.map((t) => {
            const isSelected = selectedTicketId === t.id;
            const sInfo = SUPPORT_STATUS_DOTS[t.status] || SUPPORT_STATUS_DOTS.OPEN;
            const pBadge = SUPPORT_PRIORITY_BADGES[t.priority] || SUPPORT_PRIORITY_BADGES.MEDIUM;
            const pDot = SUPPORT_PRIORITY_DOTS[t.priority] || SUPPORT_PRIORITY_DOTS.MEDIUM;

            return (
              <button
                key={t.id}
                type="button"
                data-testid="admin-support-ticket-item-btn"
                data-ticket-id={t.id}
                data-ticket-code={t.ticket_code || t.id.slice(0, 8)}
                onClick={() => onSelectTicket(t)}
                className={`w-full text-left px-4 py-3 transition-colors cursor-pointer border-l-[3px] ${
                  isSelected
                    ? 'bg-teal-50/50 border-l-[#008689]'
                    : 'bg-transparent border-l-transparent hover:bg-white'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${pDot}`} title={pBadge.label} />
                    <span className="font-mono text-[10px] font-semibold text-slate-400">
                      #{t.id.slice(0, 8)}
                    </span>
                  </div>
                  <span className="inline-flex items-center gap-1 text-[10px] text-slate-400 shrink-0">
                    <Clock className="w-2.5 h-2.5" />
                    {new Date(t.created_at || Date.now()).toLocaleTimeString('vi-VN', {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>

                <div
                  className={`font-semibold text-xs line-clamp-1 mb-0.5 ${
                    isSelected ? 'text-[#006e70]' : 'text-slate-900'
                  }`}
                >
                  {t.subject || t.title}
                </div>
                <div className="text-[11px] text-slate-400 line-clamp-1 mb-2">
                  {t.description}
                </div>

                <div className="flex items-center justify-between gap-2 text-[10px]">
                  <span className="truncate text-slate-500">{t.user_email}</span>
                  <span className={`inline-flex items-center gap-1 font-semibold shrink-0 ${sInfo.text}`}>
                    <span className={`w-1.5 h-1.5 rounded-full ${sInfo.dot}`} />
                    {sInfo.label}
                  </span>
                </div>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
};
