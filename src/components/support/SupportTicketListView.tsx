import React from 'react';
import { ChevronRight, Inbox, PlusCircle, RefreshCw } from 'lucide-react';
import { SupportTicket } from './supportTypes';

export interface SupportTicketListViewProps {
  tickets: SupportTicket[];
  isRefreshingTickets: boolean;
  onRefresh: () => void;
  onCreateNew: () => void;
  onSelectTicket: (t: SupportTicket) => void;
}

export const SupportTicketListView: React.FC<SupportTicketListViewProps> = ({
  tickets,
  isRefreshingTickets,
  onRefresh,
  onCreateNew,
  onSelectTicket,
}) => (
  <div className="space-y-4">
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-bold text-slate-900">Danh sách phiếu hỗ trợ của bạn</h3>
        <button
          type="button"
          data-testid="support-tickets-refresh-btn"
          onClick={onRefresh}
          disabled={isRefreshingTickets}
          className="p-1 text-slate-400 hover:text-[#008689] transition-colors rounded-lg hover:bg-slate-100 cursor-pointer"
          title="Làm mới danh sách"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isRefreshingTickets ? 'animate-spin text-[#008689]' : ''}`} />
        </button>
      </div>
      <button
        type="button"
        data-testid="support-tickets-new-btn"
        onClick={onCreateNew}
        className="flex items-center gap-1.5 text-xs text-[#008689] hover:underline font-bold cursor-pointer"
      >
        <PlusCircle className="w-4 h-4" />
        <span>Tạo phiếu mới</span>
      </button>
    </div>

    {tickets.length === 0 ? (
      <div className="bg-white border border-dashed border-slate-300 rounded-2xl p-12 text-center space-y-3 shadow-sm">
        <div className="w-14 h-14 rounded-2xl bg-teal-50 border border-teal-100 text-[#008689] flex items-center justify-center mx-auto shadow-sm">
          <Inbox className="w-7 h-7" />
        </div>
        <div className="space-y-1">
          <h4 className="text-sm font-extrabold text-slate-800">Chưa có phiếu hỗ trợ nào</h4>
          <p className="text-xs text-slate-500 max-w-md mx-auto leading-relaxed">
            Mọi thắc mắc kỹ thuật về bóc tách giáo trình, công thức toán LaTeX, in ấn phiếu OMR hoặc tài khoản sẽ được Đội ngũ Kỹ sư tiếp nhận và xử lý theo cam kết SLA tại đây.
          </p>
        </div>
        <button
          type="button"
          data-testid="support-empty-create-ticket-btn"
          onClick={onCreateNew}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs shadow-sm transition-all cursor-pointer"
        >
          <PlusCircle className="w-3.5 h-3.5" />
          <span>Tạo phiếu hỗ trợ ngay</span>
        </button>
      </div>
    ) : (
      <div className="space-y-2.5">
        {tickets.map((t) => (
          <div
            key={t.id}
            data-ticket-id={t.id}
            onClick={() => onSelectTicket(t)}
            className="bg-white hover:bg-slate-50 border border-slate-200/90 hover:border-[#008689]/60 rounded-xl p-4.5 cursor-pointer transition-all flex flex-col md:flex-row items-start md:items-center justify-between gap-4 group shadow-sm"
          >
            <div className="flex items-start gap-3.5">
              <div className="font-mono text-xs font-bold text-[#008689] bg-teal-50 border border-teal-200 px-2 py-0.5 rounded-md mt-0.5">
                {t.ticket_code}
              </div>
              <div>
                <h4 className="text-xs sm:text-sm font-bold text-slate-900 group-hover:text-[#008689] transition-colors">
                  {t.subject}
                </h4>
                <p className="text-xs text-slate-500 line-clamp-1 mt-0.5">{t.description}</p>
              </div>
            </div>

            <div className="flex items-center gap-3.5 shrink-0">
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                  t.status === 'RESOLVED'
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    : t.status === 'IN_PROGRESS'
                    ? 'bg-amber-50 text-amber-700 border border-amber-200'
                    : 'bg-blue-50 text-blue-700 border border-blue-200'
                }`}
              >
                {t.status}
              </span>
              <span className="text-xs text-slate-400 font-mono">
                {new Date(t.created_at).toLocaleDateString('vi-VN')}
              </span>
              <ChevronRight className="w-4 h-4 text-slate-400 group-hover:translate-x-1 group-hover:text-[#008689] transition-all" />
            </div>
          </div>
        ))}
      </div>
    )}
  </div>
);
