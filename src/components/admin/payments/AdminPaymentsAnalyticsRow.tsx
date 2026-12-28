import React from 'react';
import { PaymentOverviewData } from '../adminTypes';
import { AreaTrendChartCard, DonutChartCard, SemiGaugeCard } from '../AdminMiniCharts';

interface AdminPaymentsAnalyticsRowProps {
  paymentData: PaymentOverviewData | null;
}

export const AdminPaymentsAnalyticsRow: React.FC<AdminPaymentsAnalyticsRowProps> = ({
  paymentData,
}) => {
  const orders = paymentData?.orders || [];
  const revByPlan: Record<string, number> = {};
  const byDay: Record<string, { total: number; paid: number }> = {};
  let paidCnt = 0;

  for (const o of orders) {
    const code = o.plan_code || 'OTHER';
    const d = String(o.created_at || '').slice(0, 10);
    if (d) {
      if (!byDay[d]) byDay[d] = { total: 0, paid: 0 };
      byDay[d].total += 1;
    }
    if (o.status === 'COMPLETED') {
      const isAdminManual = String(o.bank_reference || '').toUpperCase().startsWith('ADMIN_');
      if (!isAdminManual) {
        paidCnt += 1;
        revByPlan[code] = (revByPlan[code] || 0) + (o.amount_vnd || 0);
        if (d) byDay[d].paid += 1;
      }
    }
  }

  const totalOrders = paymentData?.kpis?.totalOrders || orders.length;
  const convPct = totalOrders > 0 ? Math.round((paidCnt / totalOrders) * 100) : 0;
  const planColors: Record<string, string> = {
    PRO_MONTH: '#008689',
    PRO_YEAR: '#f59e0b',
    ENTERPRISE: '#6366f1',
    FREE: '#94a3b8',
  };
  const revSlices = Object.entries(revByPlan).map(([k, v]) => ({
    label: k,
    value: v,
    color: planColors[k] || '#0ea5e9',
  }));
  const orderTrend = Object.keys(byDay)
    .sort((a, b) => a.localeCompare(b))
    .slice(-10)
    .map((d) => ({
      label: d.slice(5),
      value: byDay[d].total,
      secondaryValue: byDay[d].paid,
    }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
      <SemiGaugeCard
        title="Hiệu Suất Thanh Toán VietQR"
        subtitle="Tỷ lệ hoàn thành đơn & tổng doanh thu thực tế"
        percent={convPct}
        displayValue={`${(paymentData?.kpis?.totalRevenueVnd || 0).toLocaleString('vi-VN')}đ`}
        displaySub={`Hoàn tất ${paidCnt}/${totalOrders} đơn`}
        color="#10b981"
        footerStats={[
          { label: 'Thuê bao PRO', value: `${paymentData?.kpis?.activeSubscribers || 0} TK`, tone: 'text-amber-600' },
          { label: 'Chờ duyệt QR', value: `${paymentData?.kpis?.pendingOrders || 0} đơn`, tone: 'text-purple-600' },
        ]}
      />
      <AreaTrendChartCard
        title="Xu Hướng Giao Dịch Theo Ngày"
        subtitle="Tổng đơn phát sinh vs đơn thanh toán thành công"
        primaryLabel="Tổng đơn"
        secondaryLabel="Đã thanh toán"
        color="#008689"
        secondaryColor="#10b981"
        points={orderTrend}
      />
      <DonutChartCard
        title="Cơ Cấu Doanh Thu Theo Gói"
        subtitle="Phân bổ tỷ trọng doanh thu thực tế (PostgreSQL)"
        centerLabel="Doanh thu"
        data={revSlices}
        valueFormatter={(v) => `${v.toLocaleString('vi-VN')}đ`}
      />
    </div>
  );
};
