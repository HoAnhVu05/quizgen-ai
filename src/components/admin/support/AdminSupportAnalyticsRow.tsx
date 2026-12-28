import React from 'react';
import { LollipopChartCard, RadialRingsCard, SemiGaugeCard } from '../AdminMiniCharts';

export interface AdminSupportAnalyticsRowProps {
  visible: boolean;
  hasMetrics: boolean;
  slaPct: number;
  csatVal: string;
  totalFeedbacks: number;
  totalTickets: number;
  activeOpenCount: number;
  statusCounts: {
    OPEN: number;
    IN_PROGRESS: number;
    WAITING_USER: number;
    RESOLVED: number;
    CLOSED: number;
  };
  catLollipops: Array<{ label: string; value: number; color: string }>;
}

export const AdminSupportAnalyticsRow: React.FC<AdminSupportAnalyticsRowProps> = ({
  visible,
  hasMetrics,
  slaPct,
  csatVal,
  totalFeedbacks,
  totalTickets,
  activeOpenCount,
  statusCounts,
  catLollipops,
}) => {
  if (!visible) return null;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
      <SemiGaugeCard
        title="Hiệu Quả SLA & Hài Lòng CSAT"
        subtitle="Cam kết phản hồi < 30 phút (PostgreSQL)"
        percent={slaPct}
        displayValue={hasMetrics ? `${slaPct}%` : '—'}
        displaySub={`CSAT: ${csatVal} (${totalFeedbacks} đánh giá)`}
        color={slaPct >= 85 ? '#008689' : slaPct >= 65 ? '#f59e0b' : '#ef4444'}
        footerStats={[
          { label: 'Tổng phiếu', value: `${totalTickets}`, tone: 'text-slate-900' },
          {
            label: 'Đang mở',
            value: `${activeOpenCount}`,
            tone: activeOpenCount > 0 ? 'text-amber-600' : 'text-emerald-600',
          },
        ]}
      />
      <RadialRingsCard
        title="Tiến Độ Xử Lý Phiếu Hỗ Trợ"
        subtitle="Phân tầng trạng thái phiếu thực tế"
        centerLabel="Phiếu"
        data={[
          { label: 'Mới mở', value: statusCounts.OPEN, color: '#ef4444' },
          { label: 'Đang xử lý', value: statusCounts.IN_PROGRESS, color: '#f59e0b' },
          { label: 'Chờ phản hồi', value: statusCounts.WAITING_USER, color: '#8b5cf6' },
          { label: 'Đã giải quyết', value: statusCounts.RESOLVED, color: '#10b981' },
          { label: 'Đã đóng', value: statusCounts.CLOSED, color: '#64748b' },
        ]}
        valueFormatter={(v) => `${v}`}
      />
      <LollipopChartCard
        title="Danh Mục Sự Cố Nổi Bật"
        subtitle="Phân loại yêu cầu thực tế từ giảng viên"
        data={catLollipops}
        valueFormatter={(v) => `${v} phiếu`}
      />
    </div>
  );
};
