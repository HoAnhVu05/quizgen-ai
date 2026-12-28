import React, { useState } from 'react';
import { CreditCard, Plus, RefreshCw } from 'lucide-react';
import { PaymentOverviewData, PlanItem, OrderItem, RevenueBreakdownData } from './adminTypes';
import { AdminRejectOrderModal } from './AdminRejectOrderModal';
import { AdminRevenueBreakdown } from './AdminRevenueBreakdown';
import { AdminFinancePowerPanel } from './AdminFinancePowerPanel';
import { useAdminPaymentsPlans } from './payments/useAdminPaymentsPlans';
import { AdminPaymentsAnalyticsRow } from './payments/AdminPaymentsAnalyticsRow';
import { AdminPaymentsPlansTable } from './payments/AdminPaymentsPlansTable';
import { AdminPaymentsOrdersTable } from './payments/AdminPaymentsOrdersTable';
import { AdminPaymentsCreatePlanModal } from './payments/AdminPaymentsCreatePlanModal';
import { AdminPaymentsDeletePlanModal } from './payments/AdminPaymentsDeletePlanModal';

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

      {/* Diverse Real-Data Payment & Subscription Analytics Charts */}
      <AdminPaymentsAnalyticsRow paymentData={paymentData} />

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
      <AdminPaymentsPlansTable
        plans={paymentData?.plans || []}
        onOpenCreatePlan={() => setIsCreatePlanOpen(true)}
        setEditingPlan={setEditingPlan}
        onRequestDeletePlan={(plan) => setDeletingPlan(plan)}
      />

      {/* Section 2: Minimalist Orders & Transactions Table */}
      <AdminPaymentsOrdersTable
        orders={paymentData?.orders || []}
        handleApproveOrder={handleApproveOrder}
        approvingOrderId={approvingOrderId}
        rejectingOrderId={rejectingOrderId}
        onRequestRejectOrder={(order) => setRejectModalOrder(order)}
      />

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
      <AdminPaymentsCreatePlanModal
        isOpen={isCreatePlanOpen}
        isCreatingPlan={isCreatingPlan}
        newPlanDraft={newPlanDraft}
        setNewPlanDraft={setNewPlanDraft}
        onClose={() => setIsCreatePlanOpen(false)}
        onSubmit={handleCreatePlan}
      />

      {/* Delete Plan Confirmation Modal */}
      <AdminPaymentsDeletePlanModal
        deletingPlan={deletingPlan}
        isDeletingPlan={isDeletingPlan}
        onClose={() => setDeletingPlan(null)}
        onConfirm={handleConfirmDeletePlan}
      />
    </div>
  );
};
