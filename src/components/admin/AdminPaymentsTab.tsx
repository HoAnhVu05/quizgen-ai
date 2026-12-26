import React, { useMemo, useState } from 'react';
import {
  Activity,
  Check,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Edit3,
  Plus,
  RefreshCw,
  Search,
  Sliders,
  Trash2,
  X,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { PaymentOverviewData, PlanItem, OrderItem, RevenueBreakdownData } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminRejectOrderModal } from './AdminRejectOrderModal';
import { AdminRevenueBreakdown } from './AdminRevenueBreakdown';
import { AdminFinancePowerPanel } from './AdminFinancePowerPanel';
import { AreaTrendChartCard, DonutChartCard, SemiGaugeCard } from './AdminMiniCharts';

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
  const [ordersPage, setOrdersPage] = useState(1);
  const [ordersPageSize, setOrdersPageSize] = useState<number>(8);
  const [rejectModalOrder, setRejectModalOrder] = useState<OrderItem | null>(null);
  const [isSubmittingReject, setIsSubmittingReject] = useState(false);

  const filteredOrders = useMemo(() => {
    const q = paymentSearch.trim().toLowerCase();
    return (paymentData?.orders || []).filter((ord) => {
      const matchSearch =
        !q ||
        ord.order_code.toLowerCase().includes(q) ||
        ord.user_email.toLowerCase().includes(q) ||
        (ord.user_name || '').toLowerCase().includes(q) ||
        (ord.bank_reference || '').toLowerCase().includes(q);
      const matchStatus = paymentStatusFilter === 'all' || ord.status === paymentStatusFilter;
      return matchSearch && matchStatus;
    });
  }, [paymentData?.orders, paymentSearch, paymentStatusFilter]);

  const totalOrderPages = Math.max(1, Math.ceil(filteredOrders.length / ordersPageSize));
  const safeOrdersPage = Math.min(ordersPage, totalOrderPages);
  const paginatedOrders = useMemo(() => {
    const start = (safeOrdersPage - 1) * ordersPageSize;
    return filteredOrders.slice(start, start + ordersPageSize);
  }, [filteredOrders, safeOrdersPage, ordersPageSize]);

  // Create & Delete Plan state
  const [isCreatePlanOpen, setIsCreatePlanOpen] = useState(false);
  const [isCreatingPlan, setIsCreatingPlan] = useState(false);
  const [newPlanDraft, setNewPlanDraft] = useState<{
    code: string;
    name: string;
    price_vnd: number;
    duration_days: number;
    max_documents: number;
    max_questions_month: number;
    max_exams_month: number;
    max_upload_mb: number | string;
    upload_burst_2m: number | string;
    upload_hourly: number | string;
    token_limit: number;
    featuresText: string;
    is_popular: boolean;
    is_active: boolean;
  }>({
    code: '',
    name: '',
    price_vnd: 99000,
    duration_days: 30,
    max_documents: 30,
    max_questions_month: 500,
    max_exams_month: 50,
    max_upload_mb: 50,
    upload_burst_2m: 5,
    upload_hourly: 25,
    token_limit: 500000,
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
          max_upload_mb: Math.min(100, Math.max(1, Number(newPlanDraft.max_upload_mb) || 50)),
          upload_burst_2m: Math.min(50, Math.max(1, Number(newPlanDraft.upload_burst_2m) || 5)),
          upload_hourly: Math.min(500, Math.max(1, Number(newPlanDraft.upload_hourly) || 25)),
          token_limit: Math.max(0, Number(newPlanDraft.token_limit) || 200000),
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
        max_upload_mb: 50,
        upload_burst_2m: 5,
        upload_hourly: 25,
        token_limit: 500000,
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
        <div className="space-y-5">
          {/* Minimalist Header Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-600 flex items-center justify-center shrink-0">
                <CreditCard className="w-[18px] h-[18px]" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                    Gói cước &amp; Doanh thu
                  </h3>
                  <span className="text-xs font-semibold text-slate-400">
                    • {paymentData?.plans?.length || 0} gói
                  </span>
                </div>
                <p className="text-[11px] text-slate-500">
                  Quản lý danh mục gói dịch vụ, đơn giá VietQR và lịch sử giao dịch hệ thống
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
              <button
                type="button"
                data-testid="admin-payments-refresh-btn"
                onClick={loadAllRealData}
                disabled={isLoading}
                title="Làm mới số liệu"
                className="w-9 h-9 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-500 hover:text-[#008689] inline-flex items-center justify-center transition-colors shadow-sm cursor-pointer"
              >
                <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin text-[#008689]' : ''}`} />
              </button>
              <button
                type="button"
                data-testid="admin-payments-create-plan-btn"
                onClick={() => setIsCreatePlanOpen(true)}
                title="Thêm gói cước mới"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#008689] hover:bg-[#007073] text-white font-bold text-xs rounded-xl transition-all shadow-sm cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Thêm gói</span>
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
                  subtitle="Phân bổ tỷ trọng doanh thu thực tế (payment.db)"
                  centerLabel="Doanh thu"
                  data={revSlices}
                  valueFormatter={(v) => `${v.toLocaleString('vi-VN')}đ`}
                />
              </div>
            );
          })()}

          {/* Compact Settlement Bank Strip */}
          <div className="px-4 py-2.5 bg-white border border-slate-200/80 rounded-2xl flex flex-wrap items-center justify-between gap-3 text-xs shadow-sm">
            <div className="flex items-center gap-2.5 flex-wrap">
              <span className="w-7 h-7 rounded-lg bg-teal-600 text-white font-black text-[11px] flex items-center justify-center shrink-0">
                {(paymentData?.settlement_bank?.bank_code || 'QR').slice(0, 2).toUpperCase()}
              </span>
              {paymentData?.settlement_bank?.account_number ? (
                <>
                  <span className="font-bold text-slate-900">{paymentData.settlement_bank.bank_name || 'Ngân hàng nhận'}</span>
                  <span className="text-slate-300">•</span>
                  <span className="font-mono font-bold text-slate-800">{paymentData.settlement_bank.account_number}</span>
                  {paymentData.settlement_bank.account_name && (
                    <>
                      <span className="text-slate-300">•</span>
                      <span className="font-semibold text-slate-700">{paymentData.settlement_bank.account_name}</span>
                    </>
                  )}
                </>
              ) : (
                <span className="font-semibold text-slate-700">
                  Cổng thanh toán PayOS VietQR (cấu hình qua biến môi trường hệ thống)
                </span>
              )}
            </div>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              PayOS VietQR Auto-Detect 24/7
            </span>
          </div>

          {/* Revenue Breakdown & Financial Trends */}
          <AdminRevenueBreakdown
            data={revenueBreakdown || null}
            orders={paymentData?.orders || []}
            isLoading={isLoading}
          />

          {/* Section 1: Minimalist Subscription Plans Table */}
          <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-sm">
            <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Sliders className="w-4 h-4 text-[#008689]" />
                <h4 className="font-bold text-slate-900 text-sm">Danh mục gói cước niêm yết</h4>
                <span className="text-[11px] font-semibold text-slate-400">
                  ({paymentData?.plans?.length || 0})
                </span>
              </div>
              <button
                type="button"
                data-testid="admin-payments-table-add-plan-btn"
                onClick={() => setIsCreatePlanOpen(true)}
                title="Thêm gói cước mới"
                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4" />
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-700">
                <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
                  <tr>
                    <th className="py-3 px-4">Gói cước</th>
                    <th className="py-3 px-4">Đơn giá</th>
                    <th className="py-3 px-4">Chu kỳ</th>
                    <th className="py-3 px-4">Hạn mức tài nguyên</th>
                    <th className="py-3 px-4">Thuê bao</th>
                    <th className="py-3 px-4">Trạng thái</th>
                    <th className="py-3 pl-4 pr-5 text-right w-24">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100/90">
                  {(paymentData?.plans || []).map((p) => (
                    <tr key={p.id} data-plan-code={p.code} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-900">{p.name}</span>
                          {p.is_popular ? (
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-100/80 text-amber-800">
                              Phổ biến
                            </span>
                          ) : null}
                        </div>
                        <div className="text-[10px] font-mono text-slate-400 mt-0.5">{p.code}</div>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-bold text-slate-900 tabular-nums">
                          {p.price_vnd.toLocaleString('vi-VN')}đ
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        {p.duration_days === 0 ? 'Vĩnh viễn' : `${p.duration_days} ngày`}
                      </td>
                      <td className="py-3 px-4">
                        <div className="font-medium text-slate-700">
                          {p.max_documents >= 999999 ? 'Không giới hạn giáo trình' : `${p.max_documents} giáo trình`}
                          {' '}• ≤ {p.max_upload_mb ?? (p.code === 'FREE' ? 15 : p.code === 'ENTERPRISE' ? 80 : 50)}MB/tệp
                        </div>
                        <div className="text-[11px] text-slate-400">
                          {p.max_questions_month >= 999999 ? 'Không giới hạn câu hỏi' : `${p.max_questions_month.toLocaleString('vi-VN')} câu/tháng`}
                        </div>
                        <div className="text-[11px] font-bold text-[#008689] mt-0.5 tabular-nums">
                          {Number(p.token_limit ?? 200000) >= 999_999_999
                            ? 'Vô hạn tokens AI'
                            : `${Number(p.token_limit ?? 200000).toLocaleString('vi-VN')} tokens AI`}
                        </div>
                      </td>
                      <td className="py-3 px-4 font-semibold text-slate-700 tabular-nums">
                        {p.subscriber_count ?? 0} TK
                      </td>
                      <td className="py-3 px-4">
                        <span
                          className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${
                            p.is_active ? 'text-emerald-700' : 'text-slate-400'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${p.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                          {p.is_active ? 'Đang mở bán' : 'Tạm dừng'}
                        </span>
                      </td>
                      <td className="py-3 pl-4 pr-5 text-right">
                        <div className="inline-flex items-center justify-end gap-0.5">
                          <button
                            type="button"
                            data-testid={`admin-payments-plan-edit-${p.code}-btn`}
                            onClick={() => setEditingPlan(p)}
                            title="Chỉnh sửa gói & đơn giá"
                            className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          {(p.code || '').toUpperCase() !== 'FREE' && (
                            <button
                              type="button"
                              data-testid={`admin-payments-plan-delete-${p.code}-btn`}
                              onClick={() => setDeletingPlan(p)}
                              title="Xóa gói cước"
                              className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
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

          {/* Section 2: Minimalist Orders & Transactions Table */}
          <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-sm">
            <div className="px-5 py-3.5 border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#008689]" />
                <h4 className="font-bold text-slate-900 text-sm">Lịch sử giao dịch &amp; Đơn hàng</h4>
                <span className="text-[11px] font-semibold text-slate-400">
                  ({filteredOrders.length})
                </span>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
                <div className="relative w-full sm:w-64">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    data-testid="admin-payments-search-input"
                    placeholder="Tìm mã đơn, email, mã GD..."
                    value={paymentSearch}
                    onChange={(e) => {
                      setPaymentSearch(e.target.value);
                      setOrdersPage(1);
                    }}
                    className="w-full pl-9 pr-7 py-1.5 bg-slate-50/80 border border-slate-200/80 rounded-xl text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689]"
                  />
                  {paymentSearch && (
                    <button
                      type="button"
                      data-testid="admin-payments-search-clear-btn"
                      onClick={() => {
                        setPaymentSearch('');
                        setOrdersPage(1);
                      }}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  )}
                </div>

                {/* Subtle Segmented Status Filter */}
                <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl overflow-x-auto">
                  {[
                    { id: 'all', label: 'Tất cả' },
                    { id: 'COMPLETED', label: 'Hoàn tất' },
                    { id: 'PENDING', label: 'Chờ QR' },
                    { id: 'EXPIRED', label: 'Hết hạn' },
                    { id: 'CANCELLED', label: 'Đã hủy' },
                  ].map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      data-testid={`admin-payments-status-${st.id.toLowerCase()}-btn`}
                      onClick={() => {
                        setPaymentStatusFilter(st.id as any);
                        setOrdersPage(1);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap ${
                        paymentStatusFilter === st.id
                          ? 'bg-white text-slate-900 shadow-sm'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      {st.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-700">
                <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
                  <tr>
                    <th className="py-3 px-4">Mã đơn</th>
                    <th className="py-3 px-4">Khách hàng</th>
                    <th className="py-3 px-4">Gói đăng ký</th>
                    <th className="py-3 px-4">Số tiền</th>
                    <th className="py-3 px-4">Thời gian</th>
                    <th className="py-3 px-4">Trạng thái</th>
                    <th className="py-3 px-4">Tham chiếu</th>
                    <th className="py-3 pl-4 pr-5 text-right w-24">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100/90">
                  {paginatedOrders.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-10 px-4 text-center text-xs text-slate-400">
                        Không có đơn hàng hoặc giao dịch nào phù hợp bộ lọc.
                      </td>
                    </tr>
                  ) : (
                    paginatedOrders.map((ord) => (
                      <tr key={ord.id} data-order-code={ord.order_code} data-order-id={ord.id} className="hover:bg-slate-50/70 transition-colors">
                        <td className="py-3 px-4 font-mono font-semibold text-slate-900">
                          #{ord.order_code}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-semibold text-slate-900">{ord.user_name || 'Giảng viên'}</div>
                          <div className="text-[11px] text-slate-400">{ord.user_email}</div>
                        </td>
                        <td className="py-3 px-4 font-medium text-slate-700">
                          {ord.plan_name}
                        </td>
                        <td className="py-3 px-4 font-bold text-slate-900 tabular-nums">
                          {ord.amount_vnd.toLocaleString('vi-VN')}đ
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-slate-500 space-y-0.5">
                          <div>{formatVietnameseDateTime(ord.created_at)}</div>
                          {ord.paid_at && (
                            <div className="text-emerald-600 font-medium">
                              ✓ {formatVietnameseDateTime(ord.paid_at)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${
                              ord.status === 'COMPLETED'
                                ? 'text-emerald-700'
                                : ord.status === 'PENDING'
                                ? 'text-amber-600'
                                : ord.status === 'CANCELLED'
                                ? 'text-rose-600'
                                : 'text-slate-400'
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
                              ? 'Hoàn tất'
                              : ord.status === 'PENDING'
                              ? 'Chờ QR'
                              : ord.status === 'CANCELLED'
                              ? 'Đã hủy'
                              : 'Hết hạn'}
                          </span>
                          {ord.cancel_reason && ord.status === 'CANCELLED' && (
                            <div className="text-[10px] text-rose-500 mt-0.5 max-w-[140px] truncate" title={ord.cancel_reason}>
                              {ord.cancel_reason}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-slate-400">
                          <div>{ord.bank_reference || '—'}</div>
                          {String(ord.bank_reference || '').toUpperCase().startsWith('ADMIN_') && (
                            <span className="inline-block mt-0.5 px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 font-sans text-[10px] font-semibold">
                              Admin duyệt (0đ doanh thu)
                            </span>
                          )}
                        </td>
                        <td className="py-3 pl-4 pr-5 text-right">
                          {ord.status === 'PENDING' ? (
                            <div className="inline-flex items-center justify-end gap-0.5">
                              <button
                                type="button"
                                data-testid="admin-order-approve-btn"
                                onClick={() => handleApproveOrder(ord)}
                                disabled={approvingOrderId === ord.id || rejectingOrderId === ord.id}
                                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-emerald-600 hover:bg-emerald-50 transition-colors disabled:opacity-40 cursor-pointer"
                                title="Duyệt đơn thủ công và kích hoạt gói"
                              >
                                {approvingOrderId === ord.id ? (
                                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                                ) : (
                                  <Check className="w-4 h-4" />
                                )}
                              </button>
                              <button
                                type="button"
                                data-testid="admin-order-reject-btn"
                                onClick={() => setRejectModalOrder(ord)}
                                disabled={approvingOrderId === ord.id || rejectingOrderId === ord.id}
                                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40 cursor-pointer"
                                title="Từ chối đơn hàng"
                              >
                                <X className="w-4 h-4" />
                              </button>
                            </div>
                          ) : (
                            <span className="text-[11px] text-slate-300">—</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            {filteredOrders.length > 0 && (
              <div className="px-5 py-3 border-t border-slate-100 bg-slate-50/50 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div className="flex flex-wrap items-center gap-2.5 text-slate-500">
                  <span>
                    Hiển thị{' '}
                    <strong className="text-slate-800">
                      {(safeOrdersPage - 1) * ordersPageSize + 1}–{Math.min(safeOrdersPage * ordersPageSize, filteredOrders.length)}
                    </strong>{' '}
                    / <strong className="text-slate-800">{filteredOrders.length}</strong> đơn hàng
                  </span>
                  <select
                    data-testid="admin-orders-page-size-select"
                    value={ordersPageSize}
                    onChange={(e) => {
                      setOrdersPageSize(Number(e.target.value));
                      setOrdersPage(1);
                    }}
                    className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689] cursor-pointer"
                  >
                    <option value={8}>8 dòng / trang</option>
                    <option value={15}>15 dòng / trang</option>
                    <option value={30}>30 dòng / trang</option>
                    <option value={50}>50 dòng / trang</option>
                  </select>
                </div>

                <div className="flex items-center gap-1 self-end sm:self-auto">
                  <button
                    type="button"
                    data-testid="admin-orders-prev-page-btn"
                    onClick={() => setOrdersPage((p) => Math.max(1, p - 1))}
                    disabled={safeOrdersPage <= 1}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Trước</span>
                  </button>

                  {Array.from({ length: totalOrderPages }, (_, i) => i + 1)
                    .filter((p) => p === 1 || p === totalOrderPages || Math.abs(p - safeOrdersPage) <= 1)
                    .reduce<Array<number | 'ellipsis'>>((acc, p, idx, arr) => {
                      if (idx > 0 && p - arr[idx - 1] > 1) {
                        acc.push('ellipsis');
                      }
                      acc.push(p);
                      return acc;
                    }, [])
                    .map((item, idx) =>
                      item === 'ellipsis' ? (
                        <span key={`e-${idx}`} className="px-1.5 text-slate-400 select-none">
                          …
                        </span>
                      ) : (
                        <button
                          key={item}
                          type="button"
                          data-testid={`admin-orders-page-${item}-btn`}
                          onClick={() => setOrdersPage(item)}
                          className={`min-w-[28px] h-7 px-2 rounded-lg text-[11px] font-bold transition-colors cursor-pointer ${
                            safeOrdersPage === item
                              ? 'bg-[#008689] text-white shadow-sm'
                              : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          {item}
                        </button>
                      )
                    )}

                  <button
                    type="button"
                    data-testid="admin-orders-next-page-btn"
                    onClick={() => setOrdersPage((p) => Math.min(totalOrderPages, p + 1))}
                    disabled={safeOrdersPage >= totalOrderPages}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                  >
                    <span>Sau</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 12-Month VAT Report & Academic Vouchers */}
          <AdminFinancePowerPanel actorEmail={actorEmail} onShowToast={onShowToast} />

          {/* Reject Order Modal */}
          <AdminRejectOrderModal
            isOpen={!!rejectModalOrder}
            order={rejectModalOrder}
            onClose={() => setRejectModalOrder(null)}
            onConfirm={async (_orderId, reason) => {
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
            <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
                <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Plus className="w-5 h-5 text-teal-400" />
                    <div>
                      <h3 className="font-bold text-sm">Thêm Gói Cước Mới</h3>
                      <p className="text-[11px] text-slate-300">Tạo gói mới đồng bộ trực tiếp vào payment.db</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-plan-create-close-btn"
                    onClick={() => setIsCreatePlanOpen(false)}
                    disabled={isCreatingPlan}
                    className="p-1.5 rounded-lg hover:bg-white/10 text-slate-300 hover:text-white transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <form onSubmit={(e) => void handleCreatePlan(e)} className="flex-1 min-h-0 flex flex-col text-xs">
                  <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-4 space-y-3.5">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Mã gói (Code) (*)</label>
                      <input
                        type="text"
                        data-testid="admin-plan-create-code-input"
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
                        data-testid="admin-plan-create-name-input"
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
                        data-testid="admin-plan-create-price-input"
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
                        data-testid="admin-plan-create-duration-input"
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
                        data-testid="admin-plan-create-max-docs-input"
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
                        data-testid="admin-plan-create-max-questions-input"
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
                        data-testid="admin-plan-create-max-exams-input"
                        min="1"
                        value={newPlanDraft.max_exams_month}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_exams_month: parseInt(e.target.value) || 1 })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                      />
                    </div>
                  </div>

                  <div className="space-y-1">
                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label htmlFor="admin-plan-create-max-upload-mb-input" className="block font-bold text-slate-700 mb-1">Tối đa MB/tệp</label>
                        <input
                          id="admin-plan-create-max-upload-mb-input"
                          type="number"
                          data-testid="admin-plan-create-max-upload-mb-input"
                          min="1"
                          max="100"
                          value={newPlanDraft.max_upload_mb}
                          onChange={(e) => {
                            const raw = e.target.value;
                            if (raw === '' || /^\d+$/.test(raw)) {
                              setNewPlanDraft({
                                ...newPlanDraft,
                                max_upload_mb: raw === '' ? '' : parseInt(raw, 10),
                              });
                            }
                          }}
                          onBlur={() =>
                            setNewPlanDraft((prev) => ({
                              ...prev,
                              max_upload_mb: Math.min(100, Math.max(1, Number(prev.max_upload_mb) || 50)),
                            }))
                          }
                          className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                        />
                      </div>
                      <div>
                        <label htmlFor="admin-plan-create-burst-2m-input" className="block font-bold text-slate-700 mb-1">Tối đa / 2 phút</label>
                        <input
                          id="admin-plan-create-burst-2m-input"
                          type="number"
                          data-testid="admin-plan-create-burst-2m-input"
                          min="1"
                          max="50"
                          value={newPlanDraft.upload_burst_2m}
                          onChange={(e) => {
                            const raw = e.target.value;
                            if (raw === '' || /^\d+$/.test(raw)) {
                              setNewPlanDraft({
                                ...newPlanDraft,
                                upload_burst_2m: raw === '' ? '' : parseInt(raw, 10),
                              });
                            }
                          }}
                          onBlur={() =>
                            setNewPlanDraft((prev) => ({
                              ...prev,
                              upload_burst_2m: Math.min(50, Math.max(1, Number(prev.upload_burst_2m) || 5)),
                            }))
                          }
                          className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                        />
                      </div>
                      <div>
                        <label htmlFor="admin-plan-create-hourly-input" className="block font-bold text-slate-700 mb-1">Tối đa / 1 giờ</label>
                        <input
                          id="admin-plan-create-hourly-input"
                          type="number"
                          data-testid="admin-plan-create-hourly-input"
                          min="1"
                          max="500"
                          value={newPlanDraft.upload_hourly}
                          onChange={(e) => {
                            const raw = e.target.value;
                            if (raw === '' || /^\d+$/.test(raw)) {
                              setNewPlanDraft({
                                ...newPlanDraft,
                                upload_hourly: raw === '' ? '' : parseInt(raw, 10),
                              });
                            }
                          }}
                          onBlur={() =>
                            setNewPlanDraft((prev) => ({
                              ...prev,
                              upload_hourly: Math.min(500, Math.max(1, Number(prev.upload_hourly) || 25)),
                            }))
                          }
                          className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                        />
                      </div>
                    </div>
                    <p className="text-[10.5px] text-amber-700 font-medium">
                      Tối đa an toàn cho server 2GB RAM: 100 MB/tệp; khuyến nghị Enterprise 80 MB (Burst ≤ 50/2p, ≤ 500/1h).
                    </p>
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="block font-bold text-slate-700">Hạn mức Token AI / chu kỳ</label>
                      <span className="text-[11px] font-bold text-[#008689] tabular-nums">
                        {Number(newPlanDraft.token_limit || 0) >= 999_999_999
                          ? 'Vô hạn tokens'
                          : `${Number(newPlanDraft.token_limit || 0).toLocaleString('vi-VN')} tokens`}
                      </span>
                    </div>
                    <input
                      type="number"
                      min="0"
                      step="50000"
                      data-testid="admin-plan-create-token-limit-input"
                      value={newPlanDraft.token_limit}
                      onChange={(e) => setNewPlanDraft({ ...newPlanDraft, token_limit: Math.max(0, parseInt(e.target.value, 10) || 0) })}
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-[#008689]"
                    />
                    <div className="flex flex-wrap gap-1.5 mt-1.5">
                      {[200_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 15_000_000, 999_999_999].map((val) => (
                        <button
                          key={val}
                          type="button"
                          data-testid={`admin-plan-create-token-preset-${val}-btn`}
                          onClick={() => setNewPlanDraft({ ...newPlanDraft, token_limit: val })}
                          className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                            newPlanDraft.token_limit === val
                              ? 'bg-[#008689] text-white border-[#008689]'
                              : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-teal-50'
                          }`}
                        >
                          {val >= 999_999_999 ? 'Vô hạn' : val >= 1_000_000 ? `${val / 1_000_000}M` : `${val / 1000}K`}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Quyền lợi nổi bật (mỗi dòng 1 mục)</label>
                    <textarea
                      data-testid="admin-plan-create-features-textarea"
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
                        data-testid="admin-plan-create-popular-checkbox"
                        checked={newPlanDraft.is_popular}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_popular: e.target.checked })}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                      />
                      <span>Gắn nhãn Phổ biến</span>
                    </label>
                    <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        data-testid="admin-plan-create-active-checkbox"
                        checked={newPlanDraft.is_active}
                        onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_active: e.target.checked })}
                        className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                      />
                      <span>Mở bán ngay</span>
                    </label>
                  </div>
                  </div>

                  <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-slate-50/80 border-t border-slate-100 flex items-center justify-end gap-2">
                    <button
                      type="button"
                      data-testid="admin-plan-create-cancel-btn"
                      onClick={() => setIsCreatePlanOpen(false)}
                      disabled={isCreatingPlan}
                      className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-white border border-slate-200 hover:bg-slate-100 cursor-pointer"
                    >
                      Hủy
                    </button>
                    <button
                      type="submit"
                      data-testid="admin-plan-create-submit-btn"
                      disabled={isCreatingPlan}
                      className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007073] text-white shadow-sm transition-all disabled:opacity-50 cursor-pointer"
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
            <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden animate-in fade-in zoom-in-95 duration-150">
                <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                    <Trash2 className="w-4 h-4 text-rose-600" />
                    <span>Xác nhận xóa gói cước</span>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-plan-delete-close-btn"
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
                    data-testid="admin-plan-delete-cancel-btn"
                    onClick={() => setDeletingPlan(null)}
                    disabled={isDeletingPlan}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    data-testid="admin-plan-delete-submit-btn"
                    onClick={() => void handleConfirmDeletePlan()}
                    disabled={isDeletingPlan}
                    className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 cursor-pointer"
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
