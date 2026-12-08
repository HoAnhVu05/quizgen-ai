import React from 'react';
import { BarChart3, TrendingUp, PieChart, Calendar, Download, DollarSign, Ban } from 'lucide-react';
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

      {/* Grid: Revenue By Plan + Daily Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Revenue by Plan */}
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <h5 className="text-xs font-bold text-slate-800 flex items-center gap-2">
            <PieChart className="w-4 h-4 text-[#008689]" />
            <span>Doanh Thu Theo Từng Gói Cước</span>
          </h5>
          <div className="space-y-3 pt-1">
            {data.byPlan && data.byPlan.length > 0 ? (
              data.byPlan.map((p) => {
                const pct = totalRevenue > 0 ? Math.round((p.subtotalVnd / totalRevenue) * 100) : 0;
                return (
                  <div key={p.planCode} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-bold text-slate-800">{p.planName} ({p.orderCount} đơn)</span>
                      <span className="font-extrabold text-[#008689]">
                        {p.subtotalVnd.toLocaleString('vi-VN')} VNĐ ({pct}%)
                      </span>
                    </div>
                    <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                      <div
                        className="bg-gradient-to-r from-[#008689] to-teal-400 h-full rounded-full transition-all duration-500"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="text-xs text-slate-400 italic py-2">Chưa có dữ liệu giao dịch theo gói.</p>
            )}
          </div>
        </div>

        {/* 7-Day Revenue Trends */}
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <h5 className="text-xs font-bold text-slate-800 flex items-center gap-2">
            <Calendar className="w-4 h-4 text-emerald-600" />
            <span>Xu Hướng Doanh Thu 7 Ngày Gần Nhất</span>
          </h5>
          <div className="space-y-2 pt-1">
            {data.dailyTrends && data.dailyTrends.length > 0 ? (
              data.dailyTrends.map((t) => (
                <div key={t.date} className="flex items-center justify-between text-xs p-2 rounded-xl bg-slate-50 border border-slate-100">
                  <span className="font-mono font-semibold text-slate-700">{t.date}</span>
                  <div className="flex items-center gap-3">
                    <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-sky-50 text-sky-700 border border-sky-200">
                      {t.orders} đơn
                    </span>
                    <span className="font-bold text-emerald-600 min-w-[90px] text-right">
                      {t.revenueVnd.toLocaleString('vi-VN')} đ
                    </span>
                  </div>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-400 italic py-2">Chưa có giao dịch hoàn tất trong 7 ngày qua.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
