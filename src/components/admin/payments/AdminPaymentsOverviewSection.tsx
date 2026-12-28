import React from 'react';
import { Clock, DollarSign, TrendingUp, Wallet } from 'lucide-react';
import { OrderItem, PaymentOverviewData, RevenueBreakdownData } from '../adminTypes';
import { AreaTrendChartCard, DonutChartCard } from '../AdminMiniCharts';

export interface AdminPaymentsOverviewSectionProps {
  paymentData?: PaymentOverviewData | null;
  revenueBreakdown?: RevenueBreakdownData | null;
  orders: OrderItem[];
}

const PLAN_COLORS = ['#008689', '#0ea5e9', '#10b981', '#f59e0b', '#6366f1'];

export const AdminPaymentsOverviewSection: React.FC<AdminPaymentsOverviewSectionProps> = ({
  paymentData,
  revenueBreakdown,
  orders,
}) => {
  const paidNonAdminOrders = orders.filter(
    (o) =>
      o.status === 'COMPLETED' &&
      !String(o.bank_reference || '').toUpperCase().startsWith('ADMIN_')
  );

  const computedRevenue = paidNonAdminOrders.reduce(
    (sum, o) => sum + Number(o.amount_vnd || 0),
    0
  );
  const totalRevenue =
    revenueBreakdown?.totalRevenueVnd ??
    paymentData?.kpis?.totalRevenueVnd ??
    computedRevenue;

  const completedOrders =
    revenueBreakdown?.totalCompletedOrders ?? paidNonAdminOrders.length;
  const expiredOrders =
    revenueBreakdown?.totalExpiredOrders ??
    orders.filter((o) => o.status === 'EXPIRED').length;
  const cancelledOrders =
    revenueBreakdown?.totalCancelledOrders ??
    orders.filter((o) => o.status === 'CANCELLED').length;
  const pendingOrders =
    revenueBreakdown?.totalPendingOrders ??
    paymentData?.kpis?.pendingOrders ??
    orders.filter((o) => o.status === 'PENDING').length;

  const totalAll = completedOrders + expiredOrders + pendingOrders + cancelledOrders;
  const successRate = totalAll > 0 ? Math.round((completedOrders / totalAll) * 100) : 0;

  const aov =
    revenueBreakdown?.averageOrderValueVnd ??
    (completedOrders > 0 ? Math.round(totalRevenue / completedOrders) : 0);

  const activeSubscribers = paymentData?.kpis?.activeSubscribers ?? 0;

  const cancelReasons = Array.from(
    new Set(
      orders
        .filter((o) => o.status === 'CANCELLED' && o.cancel_reason)
        .map((o) => String(o.cancel_reason).trim())
        .filter(Boolean)
    )
  );
  const cancelTooltip =
    cancelledOrders <= 0
      ? `Hết hạn: ${expiredOrders} đơn`
      : cancelReasons.length > 0
      ? `Hủy ${cancelledOrders} đơn (${cancelReasons.slice(0, 2).join('; ')}) • Hết hạn ${expiredOrders}`
      : `Hủy ${cancelledOrders} đơn • Hết hạn ${expiredOrders}`;

  const donutData =
    revenueBreakdown?.byPlan && revenueBreakdown.byPlan.length > 0
      ? revenueBreakdown.byPlan.map((p, idx) => ({
          label: `${p.planName} (${p.orderCount} đơn)`,
          value: Number(p.subtotalVnd || 0),
          color: PLAN_COLORS[idx % PLAN_COLORS.length],
        }))
      : (() => {
          const byPlan: Record<string, { revenue: number; count: number }> = {};
          for (const o of paidNonAdminOrders) {
            const code = o.plan_code || 'OTHER';
            if (!byPlan[code]) byPlan[code] = { revenue: 0, count: 0 };
            byPlan[code].revenue += Number(o.amount_vnd || 0);
            byPlan[code].count += 1;
          }
          return Object.entries(byPlan).map(([code, agg], idx) => ({
            label: `${code} (${agg.count} đơn)`,
            value: agg.revenue,
            color: PLAN_COLORS[idx % PLAN_COLORS.length],
          }));
        })();

  const trendPoints =
    revenueBreakdown?.dailyTrends && revenueBreakdown.dailyTrends.length > 0
      ? revenueBreakdown.dailyTrends.map((t) => ({
          label: String(t.date || '').slice(5) || t.date,
          value: Number(t.revenueVnd || 0),
          secondaryValue: Number(t.orders || 0),
        }))
      : (() => {
          const byDay: Record<string, { revenue: number; orders: number }> = {};
          for (const o of orders) {
            const day = String(o.created_at || '').slice(0, 10);
            if (!day) continue;
            if (!byDay[day]) byDay[day] = { revenue: 0, orders: 0 };
            byDay[day].orders += 1;
            if (
              o.status === 'COMPLETED' &&
              !String(o.bank_reference || '').toUpperCase().startsWith('ADMIN_')
            ) {
              byDay[day].revenue += Number(o.amount_vnd || 0);
            }
          }
          return Object.keys(byDay)
            .sort((a, b) => a.localeCompare(b))
            .slice(-10)
            .map((d) => ({
              label: d.slice(5),
              value: byDay[d].revenue,
              secondaryValue: byDay[d].orders,
            }));
        })();

  return (
    <div className="space-y-4">
      {/* Single 4-KPI Row (Zero Duplication) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Tổng doanh thu</span>
            <Wallet className="w-4 h-4 text-[#008689]" />
          </div>
          <div className="text-xl font-black text-slate-900 tabular-nums">
            {totalRevenue.toLocaleString('vi-VN')}
            <span className="text-xs font-bold text-slate-400 ml-1">đ</span>
          </div>
          <p className="text-[11px] text-slate-400">
            Thực thu từ {completedOrders} đơn hoàn tất
          </p>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Giá trị TB đơn (AOV)</span>
            <DollarSign className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-xl font-black text-slate-900 tabular-nums">
            {aov.toLocaleString('vi-VN')}
            <span className="text-xs font-bold text-slate-400 ml-1">đ/đơn</span>
          </div>
          <p className="text-[11px] text-slate-400">
            Tính trên đơn VietQR đã thanh toán
          </p>
        </div>

        <div
          className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm space-y-1.5"
          title={cancelTooltip}
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Tỷ lệ hoàn tất (%)</span>
            <TrendingUp className="w-4 h-4 text-sky-600" />
          </div>
          <div className="text-xl font-black text-sky-600 tabular-nums">
            {successRate}%
            <span className="text-xs font-semibold text-slate-400 ml-1.5">
              ({completedOrders}/{totalAll})
            </span>
          </div>
          <p className="text-[11px] text-slate-400 truncate">
            {cancelledOrders} hủy • {expiredOrders} hết hạn QR
          </p>
        </div>

        <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span className="font-semibold">Thuê bao PRO / Chờ duyệt</span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-xl font-black text-slate-900 tabular-nums flex items-baseline gap-2">
            <span className="text-[#008689]">{activeSubscribers}</span>
            <span className="text-xs font-semibold text-slate-400">PRO</span>
            <span className="text-slate-300">/</span>
            <span className={pendingOrders > 0 ? 'text-amber-600' : 'text-slate-500'}>
              {pendingOrders}
            </span>
            <span className="text-xs font-semibold text-slate-400">chờ</span>
          </div>
          <p className="text-[11px] text-slate-400">
            Theo dõi kích hoạt gói &amp; duyệt QR
          </p>
        </div>
      </div>

      {/* Single 2-Chart Row (Zero Duplication) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-stretch">
        <DonutChartCard
          title="Cơ Cấu Doanh Thu Theo Gói"
          subtitle="Tỷ trọng doanh thu thực tế từ PostgreSQL"
          centerLabel="Tổng thu"
          valueFormatter={(v) => `${v.toLocaleString('vi-VN')}đ`}
          emptyText="Chưa có dữ liệu giao dịch theo gói."
          data={donutData}
        />
        <AreaTrendChartCard
          title="Xu Hướng Doanh Thu & Số Đơn Theo Ngày"
          subtitle="Diễn biến doanh thu thực thu và số lượng đơn hàng theo ngày"
          color="#10b981"
          secondaryColor="#0ea5e9"
          primaryLabel="Doanh thu (đ)"
          secondaryLabel="Số đơn"
          emptyText="Chưa có giao dịch phát sinh gần đây."
          points={trendPoints}
        />
      </div>
    </div>
  );
};
