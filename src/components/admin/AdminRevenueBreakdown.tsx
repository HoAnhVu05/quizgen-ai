import React from 'react';
import { BarChart3, TrendingUp, Download, DollarSign, Ban } from 'lucide-react';
import { AreaTrendChartCard, DonutChartCard } from './AdminMiniCharts';
import { RevenueBreakdownData, OrderItem } from './adminTypes';
import { exportPaymentsToExcel } from '../../utils/paymentExcelHelper';

export interface AdminRevenueBreakdownProps {
  data: RevenueBreakdownData | null;
  orders: OrderItem[];
  isLoading?: boolean;
}

export const AdminRevenueBreakdown: React.FC<AdminRevenueBreakdownProps> = ({
  data,
  orders,
  isLoading = false,
}) => {
  if (!data) return null;

  const totalRevenue = data.totalRevenueVnd || 0;
  const completedOrders = data.totalCompletedOrders || 0;
  const expiredOrders = data.totalExpiredOrders || 0;
  const pendingOrders = data.totalPendingOrders || 0;
  const cancelledOrders = data.totalCancelledOrders || 0;
  const totalAll = completedOrders + expiredOrders + pendingOrders + cancelledOrders;
  const successRate = totalAll > 0 ? Math.round((completedOrders / totalAll) * 100) : 0;
  const cancelReasons = Array.from(
    new Set(
      orders
        .filter((o) => o.status === 'CANCELLED' && o.cancel_reason)
        .map((o) => String(o.cancel_reason).trim())
        .filter(Boolean)
    )
  );
  const cancelSummaryText =
    cancelledOrders <= 0
      ? 'Không có đơn bị từ chối'
      : cancelReasons.length > 0
      ? `Đã hủy ${cancelledOrders} đơn (${cancelReasons[0]})`
      : `Đã hủy ${cancelledOrders} đơn hàng`;
  const cancelSummaryTooltip =
    cancelledOrders <= 0
      ? 'Không có đơn bị từ chối'
      : cancelReasons.length > 0
      ? `Lý do: ${cancelReasons.slice(0, 3).join('; ')}`
      : `Đã hủy ${cancelledOrders} đơn hàng`;

  return (
    <div className="space-y-4">
      {/* Action Bar for Revenue Section */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-[#008689]/10 text-[#008689] flex items-center justify-center font-bold">
            <BarChart3 className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-bold text-slate-900">
              Phân Tích Cơ Cấu Doanh Thu &amp; Xu Hướng Tài Chính (PayOS VietQR)
            </h4>
            <p className="text-xs text-slate-500">
              Thống kê trực quan dòng tiền thực tế, tỷ lệ duyệt đơn và xu hướng thanh toán theo gói
            </p>
          </div>
        </div>
        <button
          type="button"
          data-testid="admin-revenue-export-excel-btn"
          onClick={() => exportPaymentsToExcel(orders)}
          disabled={orders.length === 0}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors shadow-2xs disabled:opacity-50 shrink-0"
        >
          <Download className="w-3.5 h-3.5" />
          <span>Xuất Báo Cáo Excel (.xlsx)</span>
        </button>
      </div>

      {/* 3 Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* AOV Card */}
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Giá Trị Đơn Trung Bình (AOV)</span>
            <DollarSign className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-xl font-black text-slate-900">
            {(data.averageOrderValueVnd || 0).toLocaleString('vi-VN')}{' '}
            <span className="text-xs font-bold text-slate-400">VNĐ/đơn</span>
          </div>
          <p className="text-[11px] text-slate-400">
            Tính trên {completedOrders} đơn hàng đã hoàn tất
          </p>
        </div>

        {/* Success Rate Card */}
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Tỷ Lệ Thanh Toán Thành Công</span>
            <TrendingUp className="w-4 h-4 text-sky-600" />
          </div>
          <div className="text-xl font-black text-sky-600">
            {successRate}%{' '}
            <span className="text-xs font-semibold text-slate-400">
              ({completedOrders}/{totalAll} đơn)
            </span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
            <div
              className="bg-sky-500 h-full rounded-full transition-all duration-500"
              style={{ width: `${successRate}%` }}
            />
          </div>
        </div>

        {/* Cancelled & Expired Orders Card */}
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Đơn Hủy / Hết Hạn Quét QR</span>
            <Ban className="w-4 h-4 text-rose-500" />
          </div>
          <div className="text-xl font-black text-slate-900 flex items-center gap-2">
            <span className="text-rose-600">{cancelledOrders}</span>
            <span className="text-xs font-normal text-slate-400">hủy</span>
            <span className="text-slate-300">•</span>
            <span className="text-amber-600">{expiredOrders}</span>
            <span className="text-xs font-normal text-slate-400">hết hạn</span>
          </div>
          <p className="text-[11px] text-slate-400 truncate" title={cancelSummaryTooltip}>
            {cancelSummaryText}
          </p>
        </div>
      </div>

      {/* Grid: Revenue By Plan (Donut) + Daily Trends (Smooth Area Chart) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <DonutChartCard
          title="Doanh Thu Theo Từng Gói Cước"
          subtitle="Tỷ trọng doanh thu thực tế theo từng gói"
          centerLabel="Tổng thu"
          valueFormatter={(v) => `${v.toLocaleString('vi-VN')}đ`}
          emptyText="Chưa có dữ liệu giao dịch theo gói."
          data={(data.byPlan || []).map((p, idx) => {
            const palette = ['#008689', '#0ea5e9', '#10b981', '#f59e0b', '#6366f1'];
            return {
              label: `${p.planName} (${p.orderCount} đơn)`,
              value: Number(p.subtotalVnd || 0),
              color: palette[idx % palette.length],
            };
          })}
        />

        <AreaTrendChartCard
          title="Xu Hướng Doanh Thu 7 Ngày Gần Nhất"
          subtitle="Đưa chuột vào từng ngày để xem chi tiết doanh thu & số đơn"
          color="#10b981"
          secondaryColor="#0ea5e9"
          primaryLabel="Doanh thu (đ)"
          secondaryLabel="Số đơn"
          emptyText="Chưa có giao dịch hoàn tất trong 7 ngày qua."
          points={(data.dailyTrends || []).map((t) => ({
            label: String(t.date || '').slice(5) || t.date,
            value: Number(t.revenueVnd || 0),
            secondaryValue: Number(t.orders || 0),
          }))}
        />
      </div>
    </div>
  );
};
