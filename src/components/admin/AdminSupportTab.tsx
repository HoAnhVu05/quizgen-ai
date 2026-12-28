import React from 'react';
import { BarChart3, LifeBuoy, RefreshCw } from 'lucide-react';
import { UserProfile } from '../../types';
import { ImageLightboxModal } from '../ImageLightboxModal';
import { AdminSupportAnalyticsRow } from './support/AdminSupportAnalyticsRow';
import { AdminSupportConversationPane } from './support/AdminSupportConversationPane';
import { AdminSupportQueuePane } from './support/AdminSupportQueuePane';
import { useAdminSupport } from './support/useAdminSupport';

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
  const s = useAdminSupport({ currentUser, onShowToast });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <LifeBuoy className="w-[18px] h-[18px]" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Hỗ trợ kỹ thuật
              </h3>
              <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                Trực tuyến
              </span>
              {s.activeOpenCount > 0 && (
                <span className="text-[11px] font-semibold text-amber-600">
                  • {s.activeOpenCount} đang chờ
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500">
              Tiếp nhận phản ánh, chẩn đoán F12 tự động và trao đổi trực tiếp với giảng viên
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
          <button
            type="button"
            data-testid="admin-support-toggle-analytics-btn"
            onClick={() => s.setShowAnalytics((prev) => !prev)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-600 hover:text-[#008689] text-xs font-bold transition-colors shadow-sm cursor-pointer"
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>{s.showAnalytics ? 'Ẩn biểu đồ' : 'Hiện biểu đồ'}</span>
          </button>
          <button
            type="button"
            data-testid="admin-support-refresh-btn"
            onClick={() => void s.fetchSupportData(false)}
            disabled={s.isLoadingSupport}
            title="Làm mới danh sách phiếu hỗ trợ"
            className="w-9 h-9 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-500 hover:text-[#008689] inline-flex items-center justify-center transition-colors shadow-sm cursor-pointer"
          >
            <RefreshCw
              className={`w-4 h-4 ${s.isLoadingSupport ? 'animate-spin text-[#008689]' : ''}`}
            />
          </button>
        </div>
      </div>

      <AdminSupportAnalyticsRow
        visible={s.showAnalytics}
        hasMetrics={s.hasMetrics}
        slaPct={s.slaPct}
        csatVal={s.csatVal}
        totalFeedbacks={s.metrics?.total_feedbacks ?? 0}
        totalTickets={s.metrics?.total_tickets ?? s.tickets.length}
        activeOpenCount={s.activeOpenCount}
        statusCounts={s.statusCounts}
        catLollipops={s.catLollipops}
      />

      <div
        className={`bg-white border border-slate-200/80 rounded-2xl shadow-sm overflow-hidden grid grid-cols-1 lg:grid-cols-12 ${
          s.showAnalytics ? 'lg:h-[680px]' : 'lg:h-[780px]'
        }`}
      >
        <AdminSupportQueuePane
          totalTickets={s.tickets.length}
          filteredTickets={s.filteredTickets}
          statusCounts={s.statusCounts}
          search={s.search}
          setSearch={s.setSearch}
          statusFilter={s.statusFilter}
          setStatusFilter={s.setStatusFilter}
          priorityFilter={s.priorityFilter}
          setPriorityFilter={s.setPriorityFilter}
          selectedTicketId={s.selectedTicket?.id}
          onSelectTicket={s.handleSelectTicket}
        />

        <AdminSupportConversationPane
          selectedTicket={s.selectedTicket}
          statusUpdate={s.statusUpdate}
          setStatusUpdate={s.setStatusUpdate}
          isUpdatingStatus={s.isUpdatingStatus}
          onUpdateStatus={s.handleUpdateStatus}
          onDeselectTicket={s.handleDeselectTicket}
          replyText={s.replyText}
          setReplyText={s.setReplyText}
          isSendingReply={s.isSendingReply}
          onSendReply={s.handleSendReply}
          onOpenLightbox={s.setLightboxImage}
        />
      </div>

      <ImageLightboxModal
        isOpen={Boolean(s.lightboxImage)}
        imageUrl={s.lightboxImage || ''}
        onClose={() => s.setLightboxImage(null)}
        title="Ảnh chụp sự cố đính kèm (Helpdesk Diagnostic)"
      />
    </div>
  );
};
