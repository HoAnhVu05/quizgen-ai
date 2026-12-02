import React, { useMemo, useState } from 'react';
import {
  Activity,
  Ban,
  Check,
  CheckCircle2,
  Clock,
  CreditCard,
  Crown,
  Edit3,
  Plus,
  RefreshCw,
  Search,
  Sliders,
  Trash2,
  TrendingUp,
  X,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { PaymentOverviewData, PlanItem, OrderItem, RevenueBreakdownData } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminRejectOrderModal } from './AdminRejectOrderModal';
import { AdminRevenueBreakdown } from './AdminRevenueBreakdown';
import { AdminFinancePowerPanel } from './AdminFinancePowerPanel';
import { AreaTrendChartCard, SemiGaugeCard, StackedSegmentBarCard } from './AdminMiniCharts';

export interface AdminPaymentsTabProps {
  paymentData: PaymentOverviewData | null;
  isLoading: boolean;
  loadAllRealData: () => void;
  setEditingPlan: (plan: PlanItem) => void;
  handleApproveOrder: (order: OrderItem) => void;
  approvingOrderId: string | null;
  handleRejectOrder?: (order: OrderItem, reason: string) => Promise<void> | void;
  rejectingOrderId?: string | null;
  revenueBreakdown?: RevenueBreakdownData | null;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminPaymentsTab: React.FC<AdminPaymentsTabProps> = ({
  paymentData,
  isLoading,
  loadAllRealData,
  setEditingPlan,
  handleApproveOrder,
  approvingOrderId,
  handleRejectOrder,
  rejectingOrderId,
  revenueBreakdown,
  actorEmail,
  onShowToast,
}) => {
  const [paymentSearch, setPaymentSearch] = useState('');
  const [paymentStatusFilter, setPaymentStatusFilter] = useState<'all' | 'COMPLETED' | 'PENDING' | 'EXPIRED' | 'CANCELLED'>('all');
  const [rejectModalOrder, setRejectModalOrder] = useState<OrderItem | null>(null);
  const [isSubmittingReject, setIsSubmittingReject] = useState(false);

  // Create & Delete Plan state
  const [isCreatePlanOpen, setIsCreatePlanOpen] = useState(false);
  const [isCreatingPlan, setIsCreatingPlan] = useState(false);
  const [newPlanDraft, setNewPlanDraft] = useState({
    code: '',
    name: '',
    price_vnd: 99000,
    duration_days: 30,
    max_documents: 30,
    max_questions_month: 500,
    max_exams_month: 50,
    featuresText: 'Sinh đề AI ưu tiên\nXuất DOCX & PDF OMR\nHỗ trợ kỹ thuật ưu tiên',
    is_popular: false,
    is_active: true,
  });
  const [deletingPlan, setDeletingPlan] = useState<PlanItem | null>(null);
  const [isDeletingPlan, setIsDeletingPlan] = useState(false);

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPlanDraft.code.trim() || !newPlanDraft.name.trim()) return;
    setIsCreatingPlan(true);
    try {
      const features = newPlanDraft.featuresText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiClient.fetch(`${API_BASE}/payment/plans`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: newPlanDraft.code.trim().toUpperCase(),
          name: newPlanDraft.name.trim(),
          price_vnd: Number(newPlanDraft.price_vnd) || 0,
          duration_days: Number(newPlanDraft.duration_days) || 0,
          max_documents: Number(newPlanDraft.max_documents) || 10,
          max_questions_month: Number(newPlanDraft.max_questions_month) || 500,
          max_exams_month: Number(newPlanDraft.max_exams_month) || 50,
          allow_qti_export: true,
          allow_full_bloom: true,
          features,
          is_popular: newPlanDraft.is_popular,
          is_active: newPlanDraft.is_active,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || 'Không thể tạo gói cước mới.');
      onShowToast?.('success', 'Đã thêm gói cước mới', data?.message || `Đã tạo gói ${newPlanDraft.name}.`);
      setIsCreatePlanOpen(false);
      setNewPlanDraft({
        code: '',
        name: '',
        price_vnd: 99000,
        duration_days: 30,
        max_documents: 30,
        max_questions_month: 500,
        max_exams_month: 50,
        featuresText: 'Sinh đề AI ưu tiên\nXuất DOCX & PDF OMR\nHỗ trợ kỹ thuật ưu tiên',
        is_popular: false,
        is_active: true,
      });
      loadAllRealData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tạo gói cước', err?.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setIsCreatingPlan(false);
    }
  };

  const handleConfirmDeletePlan = async () => {
    if (!deletingPlan) return;
    setIsDeletingPlan(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(deletingPlan.id)}`, {
        method: 'DELETE',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || 'Không thể xóa gói cước.');
      onShowToast?.('success', 'Đã xóa gói cước', data?.message || `Đã xóa gói ${deletingPlan.name}.`);
      setDeletingPlan(null);
      loadAllRealData();
    } catch (err: any) {
      onShowToast?.('error', 'Không thể xóa gói cước', err?.message || 'Vui lòng thử lại.');
    } finally {
      setIsDeletingPlan(false);
    }
  };

  return (
        <div className="space-y-6">
          {/* Header Banner */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <CreditCard className="w-5 h-5 text-amber-500" />
                <span>Quản lý Gói cước &amp; Doanh thu</span>
              </h3>
              <p className="text-xs text-slate-500 max-w-3xl leading-relaxed">
                Theo dõi doanh thu thanh toán VietQR, điều chỉnh đơn giá niêm yết các gói dịch vụ và xét duyệt đơn hàng.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={loadAllRealData}
                disabled={isLoading}
                className="flex items-center gap-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs rounded-xl border border-slate-200 transition-colors cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 text-[#008689] ${isLoading ? 'animate-spin' : ''}`} />
                <span>Làm mới số liệu</span>
              </button>
            </div>
          </div>

          {/* Diverse Real-Data Payment & Subscription Analytics Charts (Gauge + Area Trend + Stacked Segment) */}
          {(() => {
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
                paidCnt += 1;
                revByPlan[code] = (revByPlan[code] || 0) + (o.amount_vnd || 0);
                if (d) byDay[d].paid += 1;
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
              .sort()
              .slice(-10)
              .map((d) => ({
                label: d.slice(5),
                value: byDay[d].total,
                secondaryValue: byDay[d].paid,
              }));
            return (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <SemiGaugeCard
                  title="Hiệu Suất Thanh Toán VietQR"
                  subtitle="Tỷ lệ hoàn thành đơn & tổng doanh thu thực tế"
                  percent={convPct}
                  displayValue={`${(paymentData?.kpis?.totalRevenueVnd || 0).toLocaleString('vi-VN')}đ`}
                  displaySub={`Hoàn tất ${paidCnt}/${totalOrders} đơn (${convPct}%)`}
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
                <StackedSegmentBarCard
                  title="Cơ Cấu Doanh Thu Theo Gói"
                  subtitle="Phân bổ tỷ trọng doanh thu thực tế (payment.db)"
                  data={revSlices}
                  valueFormatter={(v) => `${v.toLocaleString('vi-VN')}đ`}
                />
              </div>
            );
          })()}

          {/* MB Bank Real Account Config Banner (PayOS VietQR PRO) */}
          <div className="p-4 bg-gradient-to-r from-emerald-500/10 via-teal-500/5 to-white border border-emerald-200 rounded-2xl flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className="w-11 h-11 rounded-2xl bg-blue-600 text-white flex items-center justify-center font-black text-base shadow-xs shrink-0">
                MB
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-extrabold text-slate-900 text-sm">MB Bank (Ngân hàng Quân Đội)</span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
                    Tài khoản nhận tiền thực tế PayOS
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 mt-1">
                  <span>Số tài khoản: <strong className="font-mono text-slate-900 text-sm">06020501360812</strong></span>
                  <span>•</span>
                  <span>Chủ tài khoản: <strong className="font-bold text-slate-900">HO ANH VU</strong></span>
                  <span>•</span>
                  <span className="text-emerald-700 font-semibold">Cổng VietQR PRO NAPAS 24/7 &amp; PayOS Auto-Detect</span>
                </div>
              </div>
            </div>
          </div>

          {/* Revenue Breakdown & Financial Trends */}
          <AdminRevenueBreakdown
            data={revenueBreakdown || null}
            orders={paymentData?.orders || []}
            isLoading={isLoading}
          />

          {/* Section 1: Subscription Plans Management Table */}
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs space-y-0">
            <div className="p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                  <Sliders className="w-4 h-4 text-[#008689]" />
                  <span>Quản Lý Danh Mục Gói Cước &amp; Thiết Lập Đơn Giá (payment.db)</span>
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  Admin có quyền trực tiếp thay đổi đơn giá VNĐ, chu kỳ hạn dùng, hạn mức giáo trình và trạng thái mở bán.
                </p>
              </div>
              <div className="flex items-center gap-2 self-start sm:self-auto">
                <span className="text-xs font-semibold text-slate-500 px-2.5 py-1.5 bg-slate-50 rounded-xl border border-slate-200">
                  {paymentData?.plans?.length || 0} gói
                </span>
                <button
                  type="button"
                  onClick={() => setIsCreatePlanOpen(true)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-xs transition-all cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Thêm gói cước</span>
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/80 text-slate-500 font-bold border-b border-slate-200">
                  <tr>
                    <th className="py-3.5 px-4">Mã Gói</th>
                    <th className="py-3.5 px-4">Tên Gói Cước</th>
                    <th className="py-3.5 px-4">Đơn Giá Niêm Yết</th>
                    <th className="py-3.5 px-4">Chu Kỳ</th>
                    <th className="py-3.5 px-4">Giới Hạn Tài Nguyên</th>
                    <th className="py-3.5 px-4">Thuê Bao Mua</th>
                    <th className="py-3.5 px-4">Trạng Thái</th>
                    <th className="py-3.5 px-4 text-right">Thao Tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(paymentData?.plans || []).map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4 font-mono font-bold text-slate-700">
                        <span className="px-2 py-0.5 rounded-lg bg-slate-100 text-slate-800 text-[11px]">
                          {p.code}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900">{p.name}</span>
                          {p.is_popular ? (
                            <span className="px-1.5 py-0.2 rounded-full text-[9px] font-extrabold bg-amber-100 text-amber-800 border border-amber-300">
                              Phổ Biến
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-black text-amber-600 text-sm">
                          {p.price_vnd.toLocaleString('vi-VN')} VNĐ
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">
                        {p.duration_days === 0 ? 'Vĩnh viễn' : `${p.duration_days} ngày`}
                      </td>
                      <td className="py-3.5 px-4 text-slate-600 space-y-0.5">
                        <div>
                          Giáo trình:{' '}
                          <strong className="text-slate-800">
                            {p.max_documents >= 999999 ? 'Không giới hạn' : `${p.max_documents} files`}
                          </strong>
                        </div>
                        <div className="text-[11px] text-slate-400">
                          {p.max_questions_month >= 999999 ? 'Không giới hạn câu hỏi' : `${p.max_questions_month.toLocaleString('vi-VN')} câu hỏi/tháng`}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-bold text-slate-800">
                          {p.subscriber_count ?? 0} người dùng
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                            p.is_active
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-slate-100 text-slate-500 border-slate-200'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${p.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                          {p.is_active ? 'Đang mở bán' : 'Tạm dừng'}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="inline-flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => setEditingPlan(p)}
                            title="Chỉnh sửa gói & đơn giá"
                            className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                          >
                            <Edit3 className="w-4 h-4" />
                          </button>
                          {(p.code || '').toUpperCase() !== 'FREE' && (
                            <button
                              type="button"
                              onClick={() => setDeletingPlan(p)}
                              title="Xóa gói cước"
                              className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Section 2: Orders & Transactions Table */}
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs space-y-4 p-5">
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
              <div>
                <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                  <Activity className="w-4 h-4 text-[#008689]" />
                  <span>Nhật ký đơn hàng &amp; Lịch sử giao dịch</span>
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  Danh sách giao dịch thanh toán VietQR và trạng thái phê duyệt đơn hàng.
                </p>
              </div>

              {/* Status Filter Pills */}
              <div className="flex items-center gap-1.5 overflow-x-auto">
                {[
                  { id: 'all', label: 'Tất cả' },
                  { id: 'COMPLETED', label: 'Đã hoàn tất' },
                  { id: 'PENDING', label: 'Chờ thanh toán' },
                  { id: 'EXPIRED', label: 'Đã hết hạn' },
                  { id: 'CANCELLED', label: 'Đã hủy / Từ chối' },
                ].map((st) => (
                  <button
                    key={st.id}
                    onClick={() => setPaymentStatusFilter(st.id as any)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-colors ${
                      paymentStatusFilter === st.id
                        ? 'bg-[#008689] text-white border-[#008689]'
                        : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {st.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Search Bar */}
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Tìm kiếm theo mã đơn #QZ..., email giảng viên, tên hoặc mã tham chiếu..."
                value={paymentSearch}
                onChange={(e) => setPaymentSearch(e.target.value)}
                className="w-full pl-10 pr-4 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-900 outline-none focus:bg-white focus:border-[#008689]"
              />
            </div>

            {/* Orders Table */}
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/80 text-slate-500 font-bold border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4">Mã Đơn Hàng</th>
                    <th className="py-3 px-4">Khách Hàng</th>
                    <th className="py-3 px-4">Gói Cước Đăng Ký</th>
                    <th className="py-3 px-4">Số Tiền</th>
                    <th className="py-3 px-4">Thời Gian Tạo / Thanh Toán</th>
                    <th className="py-3 px-4">Trạng Thái</th>
                    <th className="py-3 px-4">Mã Tham Chiếu</th>
                    <th className="py-3 px-4 text-right">Thao Tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(paymentData?.orders || [])
                    .filter((ord) => {
                      const matchSearch =
                        ord.order_code.toLowerCase().includes(paymentSearch.toLowerCase()) ||
                        ord.user_email.toLowerCase().includes(paymentSearch.toLowerCase()) ||
                        (ord.user_name || '').toLowerCase().includes(paymentSearch.toLowerCase()) ||
                        (ord.bank_reference || '').toLowerCase().includes(paymentSearch.toLowerCase());
                      const matchStatus = paymentStatusFilter === 'all' || ord.status === paymentStatusFilter;
                      return matchSearch && matchStatus;
                    })
                    .map((ord) => (
                      <tr key={ord.id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-3 px-4 font-mono font-bold text-slate-900">
                          #{ord.order_code}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-semibold text-slate-900">{ord.user_name || 'Giảng viên'}</div>
                          <div className="text-[11px] font-mono text-slate-500">{ord.user_email}</div>
                        </td>
                        <td className="py-3 px-4">
                          <span className="font-semibold text-slate-800">{ord.plan_name}</span>
                        </td>
                        <td className="py-3 px-4">
                          <span className="font-bold text-amber-600 font-mono text-xs">
                            {ord.amount_vnd.toLocaleString('vi-VN')} VNĐ
                          </span>
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-slate-500 space-y-0.5">
                          <div>Tạo: {formatVietnameseDateTime(ord.created_at)}</div>
                          {ord.paid_at && (
                            <div className="text-emerald-700 font-semibold">
                              Trả: {formatVietnameseDateTime(ord.paid_at)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${
                              ord.status === 'COMPLETED'
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : ord.status === 'PENDING'
                                ? 'bg-amber-50 text-amber-700 border-amber-200'
                                : ord.status === 'CANCELLED'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : 'bg-slate-100 text-slate-500 border-slate-200'
                            }`}
                          >
                            <span
                              className={`w-1.5 h-1.5 rounded-full ${
                                ord.status === 'COMPLETED'
                                  ? 'bg-emerald-500'
                                  : ord.status === 'PENDING'
                                  ? 'bg-amber-500 animate-pulse'
                                  : ord.status === 'CANCELLED'
                                  ? 'bg-rose-500'
                                  : 'bg-slate-400'
                              }`}
                            />
                            {ord.status === 'COMPLETED'
                              ? 'Đã thanh toán'
                              : ord.status === 'PENDING'
                              ? 'Chờ chuyển khoản'
                              : ord.status === 'CANCELLED'
                              ? 'Đã hủy / Từ chối'
                              : 'Hết hạn'}
                          </span>
                          {ord.cancel_reason && ord.status === 'CANCELLED' && (
                            <div className="text-[10px] text-rose-500 italic mt-0.5 max-w-[150px] truncate" title={ord.cancel_reason}>
                              Lý do: {ord.cancel_reason}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-slate-500">
                          {ord.bank_reference || '—'}
                        </td>
                        <td className="py-3 px-4 text-right">
                          {ord.status === 'PENDING' ? (
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => handleApproveOrder(ord)}
                                disabled={approvingOrderId === ord.id || rejectingOrderId === ord.id}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors shadow-2xs disabled:opacity-50"
                                title="Duyệt đơn thủ công và kích hoạt gói ngay"
                              >
                                {approvingOrderId === ord.id ? (
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                ) : (
                                  <Check className="w-3 h-3" />
                                )}
                                <span>Duyệt</span>
                              </button>
                              <button
                                onClick={() => setRejectModalOrder(ord)}
                                disabled={approvingOrderId === ord.id || rejectingOrderId === ord.id}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-bold text-xs transition-colors shadow-2xs disabled:opacity-50"
                                title="Từ chối đơn hàng và nhập lý do"
                              >
                                <X className="w-3 h-3 text-rose-600" />
                                <span>Từ chối</span>
                              </button>
                            </div>
                          ) : ord.status === 'CANCELLED' ? (
                            <span className="text-[11px] text-rose-500 font-medium">Đã hủy</span>
                          ) : (
                            <span className="text-[11px] text-slate-400 font-mono">Đã xử lý</span>
                          )}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* 12-Month VAT Report & Academic Vouchers */}
          <AdminFinancePowerPanel actorEmail={actorEmail} onShowToast={onShowToast} />

          {/* Reject Order Modal */}
          <AdminRejectOrderModal
            isOpen={!!rejectModalOrder}
            order={rejectModalOrder}
            onClose={() => setRejectModalOrder(null)}
            onConfirm={async (orderId, reason) => {
              if (handleRejectOrder && rejectModalOrder) {
                setIsSubmittingReject(true);
                try {
                  await handleRejectOrder(rejectModalOrder, reason);
                  setRejectModalOrder(null);
                } finally {
                  setIsSubmittingReject(false);
                }
              }
            }}
            isSubmitting={isSubmittingReject}
          />

          {/* Create Plan Modal */}
          {isCreatePlanOpen && (
            <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full overflow-hidden animate-in fade-in zoom-in-95 duration-150">
                <div className="px-6 py-4 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Plus className="w-5 h-5 text-teal-400" />
                    <div>
                      <h3 className="font-bold text-sm">Thêm Gói Cước Mới</h3>
                      <p className="text-[11px] text-slate-300">Tạo gói mới đồng bộ trực tiếp vào payment.db</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setIsCreatePlanOpen(false)}
                    disabled={isCreatingPlan}
                    className="p-1 rounded-lg hover:bg-white/10 text-slate-300 transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <form onSubmit={handleCreatePlan} className="p-6 space-y-3.5 text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Mã gói (Code) (*)</label>
                      <input
                        type="text"
                        value={newPlanDraft.code}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, code: e.target.value.toUpperCase() })}
                        placeholder="VD: PRO_SEMESTER"
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-mono font-bold text-slate-900"
                        required
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Tên hiển thị (*)</label>
                      <input
                        type="text"
                        value={newPlanDraft.name}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, name: e.target.value })}
                        placeholder="VD: Gói PRO Học Kỳ"
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-slate-900"
                        required
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Đơn giá (VNĐ)</label>
                      <input
                        type="number"
                        min="0"
                        step="1000"
                        value={newPlanDraft.price_vnd}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, price_vnd: parseInt(e.target.value) || 0 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-black text-amber-600"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Chu kỳ (ngày, 0 = vĩnh viễn)</label>
                      <input
                        type="number"
                        min="0"
                        value={newPlanDraft.duration_days}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, duration_days: parseInt(e.target.value) || 0 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-800"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2.5">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Max giáo trình</label>
                      <input
                        type="number"
                        min="1"
                        value={newPlanDraft.max_documents}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_documents: parseInt(e.target.value) || 1 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Câu hỏi/tháng</label>
                      <input
                        type="number"
                        min="1"
                        value={newPlanDraft.max_questions_month}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_questions_month: parseInt(e.target.value) || 1 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Đề thi/tháng</label>
                      <input
                        type="number"
                        min="1"
                        value={newPlanDraft.max_exams_month}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_exams_month: parseInt(e.target.value) || 1 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Quyền lợi nổi bật (mỗi dòng 1 mục)</label>
                    <textarea
                      rows={3}
                      value={newPlanDraft.featuresText}
                      onChange={(e) => setNewPlanDraft({ ...newPlanDraft, featuresText: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none resize-none leading-relaxed"
                    />
                  </div>

                  <div className="flex items-center gap-5 pt-1">
                    <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        checked={newPlanDraft.is_popular}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_popular: e.target.checked })}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                      />
                      <span>Gắn nhãn Phổ biến</span>
                    </label>
                    <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        checked={newPlanDraft.is_active}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_active: e.target.checked })}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                      />
                      <span>Mở bán ngay</span>
                    </label>
                  </div>

                  <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setIsCreatePlanOpen(false)}
                      disabled={isCreatingPlan}
                      className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer"
                    >
                      Hủy
                    </button>
                    <button
                      type="submit"
                      disabled={isCreatingPlan}
                      className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007073] text-white shadow-xs transition-all disabled:opacity-50 cursor-pointer"
                    >
                      {isCreatingPlan ? 'Đang tạo...' : 'Tạo gói cước'}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* Delete Plan Confirmation Modal */}
          {deletingPlan && (
            <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden animate-in fade-in zoom-in-95 duration-150">
                <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                    <Trash2 className="w-4 h-4 text-rose-600" />
                    <span>Xác nhận xóa gói cước</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setDeletingPlan(null)}
                    disabled={isDeletingPlan}
                    className="p-1 rounded-lg text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="p-6 space-y-2 text-xs text-slate-600 leading-relaxed">
                  <p>
                    Bạn có chắc chắn muốn xóa gói cước{' '}
                    <strong className="text-slate-900">{deletingPlan.name}</strong>{' '}
                    (<span className="font-mono font-bold">{deletingPlan.code}</span>)?
                  </p>
                  <p className="text-rose-600">
                    Lưu ý: Hệ thống sẽ từ chối xóa nếu gói vẫn đang có thuê bao hoạt động để bảo vệ quyền lợi người dùng.
                  </p>
                </div>
                <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setDeletingPlan(null)}
                    disabled={isDeletingPlan}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmDeletePlan}
                    disabled={isDeletingPlan}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-xs transition-all disabled:opacity-50 cursor-pointer"
                  >
                    {isDeletingPlan ? 'Đang xóa...' : 'Xóa gói'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

  );
};
