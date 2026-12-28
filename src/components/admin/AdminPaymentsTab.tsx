import React, { useState } from 'react';
import { CreditCard, Download, Plus, Receipt, RefreshCw, Ticket } from 'lucide-react';
import { PaymentOverviewData, PlanItem, OrderItem, RevenueBreakdownData } from './adminTypes';
import { exportPaymentsToExcel } from '../../utils/paymentExcelHelper';
import { AdminRejectOrderModal } from './AdminRejectOrderModal';
import { useAdminPaymentsPlans } from './payments/useAdminPaymentsPlans';
import { AdminPaymentsOverviewSection } from './payments/AdminPaymentsOverviewSection';
import { AdminPaymentsPlansTable } from './payments/AdminPaymentsPlansTable';
import { AdminPaymentsOrdersTable } from './payments/AdminPaymentsOrdersTable';
import { AdminPaymentsCreatePlanModal } from './payments/AdminPaymentsCreatePlanModal';
import { AdminPaymentsDeletePlanModal } from './payments/AdminPaymentsDeletePlanModal';
import { AdminVouchersPanel } from './payments/AdminVouchersPanel';
import { AdminVatReportPanel } from './payments/AdminVatReportPanel';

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

type PaymentsSubView = 'orders' | 'plans' | 'vat';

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
  const [activeView, setActiveView] = useState<PaymentsSubView>('orders');
  const [rejectModalOrder, setRejectModalOrder] = useState<OrderItem | null>(null);
  const [isSubmittingReject, setIsSubmittingReject] = useState(false);

  const {
    isCreatePlanOpen,
    setIsCreatePlanOpen,
    isCreatingPlan,
    newPlanDraft,
    setNewPlanDraft,
    deletingPlan,
    setDeletingPlan,
    isDeletingPlan,
    handleCreatePlan,
    handleConfirmDeletePlan,
  } = useAdminPaymentsPlans({ loadAllRealData, onShowToast });

  const orders = paymentData?.orders || [];
  const plans = paymentData?.plans || [];

  return (
    <div className="space-y-5">
      {/* Header Bar */}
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
                • {plans.length} gói • {orders.length} đơn
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Quản lý doanh thu VietQR, gói dịch vụ, mã ưu đãi Voucher và báo cáo VAT 12 tháng
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
          <button
            type="button"
            data-testid="admin-revenue-export-excel-btn"
            onClick={() => exportPaymentsToExcel(orders)}
            disabled={orders.length === 0}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors shadow-sm disabled:opacity-50 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Xuất Excel</span>
          </button>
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

      {/* 3 Internal Sub-Views */}
      <div className="inline-flex flex-wrap items-center gap-1 bg-slate-100/90 p-1 rounded-2xl border border-slate-200/70">
        {[
          {
            id: 'orders' as const,
            label: 'Đơn hàng & Doanh thu',
            testId: 'admin-payments-view-orders-btn',
            Icon: CreditCard,
          },
          {
            id: 'plans' as const,
            label: 'Gói cước & Voucher',
            testId: 'admin-payments-view-plans-btn',
            Icon: Ticket,
          },
          {
            id: 'vat' as const,
            label: 'Báo cáo VAT 12 tháng',
            testId: 'admin-payments-view-vat-btn',
            Icon: Receipt,
          },
        ].map(({ id, label, testId, Icon }) => {
          const isActive = activeView === id;
          return (
            <button
              key={id}
              type="button"
              data-testid={testId}
              onClick={() => setActiveView(id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                isActive
                  ? 'bg-white text-[#008689] shadow-sm border border-slate-200/70'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {/* View 1: Đơn hàng & Doanh thu (Zero Chart Duplication) */}
      {activeView === 'orders' && (
        <div className="space-y-4">
          <AdminPaymentsOverviewSection
            paymentData={paymentData}
            revenueBreakdown={revenueBreakdown || null}
            orders={orders}
          />

          <div className="px-4 py-2.5 bg-white border border-slate-200/80 rounded-2xl flex flex-wrap items-center justify-between gap-3 text-xs shadow-sm">
            <div className="flex items-center gap-2.5 flex-wrap">
              <span className="w-7 h-7 rounded-lg bg-teal-600 text-white font-black text-[11px] flex items-center justify-center shrink-0">
                {(paymentData?.settlement_bank?.bank_code || 'QR').slice(0, 2).toUpperCase()}
              </span>
              {paymentData?.settlement_bank?.account_number ? (
                <>
                  <span className="font-bold text-slate-900">
                    {paymentData.settlement_bank.bank_name || 'Ngân hàng nhận'}
                  </span>
                  <span className="text-slate-300">•</span>
                  <span className="font-mono font-bold text-slate-800">
                    {paymentData.settlement_bank.account_number}
                  </span>
                  {paymentData.settlement_bank.account_name && (
                    <>
                      <span className="text-slate-300">•</span>
                      <span className="font-semibold text-slate-700">
                        {paymentData.settlement_bank.account_name}
                      </span>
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

          <AdminPaymentsOrdersTable
            orders={orders}
            handleApproveOrder={handleApproveOrder}
            approvingOrderId={approvingOrderId}
            rejectingOrderId={rejectingOrderId}
            onRequestRejectOrder={(order) => setRejectModalOrder(order)}
          />
        </div>
      )}

      {/* View 2: Gói cước & Voucher */}
      {activeView === 'plans' && (
        <div className="space-y-4">
          <AdminPaymentsPlansTable
            plans={plans}
            onOpenCreatePlan={() => setIsCreatePlanOpen(true)}
            setEditingPlan={setEditingPlan}
            onRequestDeletePlan={(plan) => setDeletingPlan(plan)}
          />
          <AdminVouchersPanel actorEmail={actorEmail} onShowToast={onShowToast} />
        </div>
      )}

      {/* View 3: Báo cáo VAT 12 tháng */}
      {activeView === 'vat' && <AdminVatReportPanel onShowToast={onShowToast} />}

      {/* Modals */}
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

      <AdminPaymentsCreatePlanModal
        isOpen={isCreatePlanOpen}
        isCreatingPlan={isCreatingPlan}
        newPlanDraft={newPlanDraft}
        setNewPlanDraft={setNewPlanDraft}
        onClose={() => setIsCreatePlanOpen(false)}
        onSubmit={handleCreatePlan}
      />

      <AdminPaymentsDeletePlanModal
        deletingPlan={deletingPlan}
        isDeletingPlan={isDeletingPlan}
        onClose={() => setDeletingPlan(null)}
        onConfirm={handleConfirmDeletePlan}
      />
    </div>
  );
};
