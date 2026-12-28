import React, { useState } from 'react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { PlanItem, OrderItem } from '../adminTypes';
import type { AdminConfirmAction } from './useAdminPortalData';

interface UseAdminBillingActionsParams {
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  loadAllRealData: () => Promise<void>;
  setConfirmAction: (action: AdminConfirmAction | null) => void;
}

export function useAdminBillingActions({
  onShowToast,
  loadAllRealData,
  setConfirmAction,
}: UseAdminBillingActionsParams) {
  const [editingPlan, setEditingPlan] = useState<PlanItem | null>(null);
  const [newFeatureText, setNewFeatureText] = useState('');
  const [isSavingPlan, setIsSavingPlan] = useState(false);
  const [approvingOrderId, setApprovingOrderId] = useState<string | null>(null);
  const [rejectingOrderId, setRejectingOrderId] = useState<string | null>(null);

  // ─── Lưu chỉnh sửa đơn giá & cấu hình gói cước (payment.db) ───────────────
  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingPlan) return;
    setIsSavingPlan(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${editingPlan.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: editingPlan.name,
          price_vnd: editingPlan.price_vnd,
          duration_days: editingPlan.duration_days,
          max_documents: editingPlan.max_documents,
          max_questions_month: editingPlan.max_questions_month,
          max_upload_mb:
            editingPlan.max_upload_mb != null
              ? Math.min(100, Math.max(1, Number(editingPlan.max_upload_mb)))
              : undefined,
          upload_burst_2m:
            editingPlan.upload_burst_2m != null
              ? Math.min(50, Math.max(1, Number(editingPlan.upload_burst_2m)))
              : undefined,
          upload_hourly:
            editingPlan.upload_hourly != null
              ? Math.min(500, Math.max(1, Number(editingPlan.upload_hourly)))
              : undefined,
          token_limit: Math.max(0, Number(editingPlan.token_limit ?? 200000)),
          features: editingPlan.features || [],
          is_popular: editingPlan.is_popular,
          is_active: editingPlan.is_active,
        }),
      });
      if (res.ok) {
        onShowToast(
          'success',
          'Cập nhật gói cước thành công',
          `Đã lưu đơn giá ${editingPlan.price_vnd.toLocaleString('vi-VN')}đ cho gói "${editingPlan.name}". Giá mới đã áp dụng tức thì trên trang thanh toán.`
        );
        setEditingPlan(null);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi cập nhật gói cước', err.detail || 'Không thể lưu gói cước.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setIsSavingPlan(false);
    }
  };

  // ─── Admin duyệt đơn hàng thủ công ──────────────────────────────────────────
  const executeApproveOrder = async (order: OrderItem) => {
    setApprovingOrderId(order.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/approve`, {
        method: 'POST',
      });
      if (res.ok) {
        const data = await res.json();
        onShowToast(
          'success',
          'Đã duyệt đơn hàng thành công',
          data.message || `Đơn hàng #${order.order_code} đã được kích hoạt thành công.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi duyệt đơn hàng', err.detail || 'Không thể duyệt đơn hàng.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setApprovingOrderId(null);
    }
  };

  const handleApproveOrder = async (order: OrderItem): Promise<void> => {
    setConfirmAction({
      title: 'Xác nhận duyệt thanh toán thủ công',
      message: `Xác nhận duyệt thanh toán thủ công cho đơn hàng #${order.order_code} (${order.plan_name} - ${order.amount_vnd.toLocaleString('vi-VN')}đ)?`,
      confirmLabel: 'Duyệt đơn hàng',
      tone: 'primary',
      onConfirm: () => executeApproveOrder(order),
    });
  };

  // ─── Admin từ chối / hủy đơn hàng thủ công (kèm lý do) ─────────────────────
  const handleRejectOrder = async (order: OrderItem, reason: string) => {
    setRejectingOrderId(order.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason }),
      });
      if (res.ok) {
        const data = await res.json();
        onShowToast(
          'success',
          'Đã từ chối đơn hàng',
          data.message || `Đơn hàng #${order.order_code} đã bị từ chối / hủy.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi từ chối đơn hàng', err.detail || 'Không thể hủy đơn hàng.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setRejectingOrderId(null);
    }
  };

  return {
    editingPlan,
    setEditingPlan,
    newFeatureText,
    setNewFeatureText,
    isSavingPlan,
    approvingOrderId,
    rejectingOrderId,
    handleSavePlan,
    handleApproveOrder,
    handleRejectOrder,
  };
}
