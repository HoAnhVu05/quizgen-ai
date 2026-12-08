import React, { useState, useEffect } from 'react';
import { X, AlertTriangle, Ban, Loader2 } from 'lucide-react';
import { OrderItem } from './adminTypes';

export interface AdminRejectOrderModalProps {
  isOpen: boolean;
  order: OrderItem | null;
  onClose: () => void;
  onConfirm: (orderId: string, reason: string) => Promise<void> | void;
  isSubmitting?: boolean;
}

const DEFAULT_REASONS = [
  'Không nhận được tiền chuyển khoản ngân hàng',
  'Sai cú pháp / nội dung chuyển khoản',
  'Số tiền chuyển khoản không khớp đơn hàng',
  'Khách hàng chủ động yêu cầu hủy đơn',
];

export const AdminRejectOrderModal: React.FC<AdminRejectOrderModalProps> = ({
  isOpen,
  order,
  onClose,
  onConfirm,
  isSubmitting = false,
}) => {
  const [reason, setReason] = useState(DEFAULT_REASONS[0]);

  useEffect(() => {
    if (isOpen) {
      setReason(DEFAULT_REASONS[0]);
    }
  }, [isOpen]);

  if (!isOpen || !order) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!reason.trim()) return;
    void onConfirm(order.id, reason.trim());
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-200">
      <div className="relative w-full max-w-lg bg-white rounded-3xl shadow-2xl border border-slate-100 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-gradient-to-r from-rose-50 to-orange-50 border-b border-rose-100">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-rose-500/10 text-rose-600 flex items-center justify-center font-bold">
              <Ban className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Từ Chối / Hủy Đơn Hàng
              </h3>
              <p className="text-xs text-rose-600 font-semibold">
                Mã đơn: #{order.order_code}
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-reject-order-close-btn"
            onClick={onClose}
            disabled={isSubmitting}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-white/80 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Order Details Preview */}
          <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200/80 space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">Khách hàng:</span>
              <span className="font-bold text-slate-800">{order.user_name} ({order.user_email})</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Gói cước:</span>
              <span className="font-bold text-[#008689]">{order.plan_name}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Số tiền thanh toán:</span>
              <span className="font-bold text-slate-900">{order.amount_vnd.toLocaleString('vi-VN')} VNĐ</span>
            </div>
          </div>

          {/* Quick Reasons */}
          <div className="space-y-2">
            <label className="text-xs font-bold text-slate-700 block">
              Chọn lý do hủy nhanh:
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {DEFAULT_REASONS.map((r, idx) => (
                <button
                  type="button"
                  key={r}
                  data-testid={`admin-reject-order-quick-reason-${idx}-btn`}
                  onClick={() => setReason(r)}
                  className={`p-2.5 rounded-xl text-left text-xs transition-all border ${
                    reason === r
                      ? 'bg-rose-50 border-rose-300 text-rose-700 font-semibold shadow-2xs'
                      : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          {/* Custom Reason Textarea */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-700 block">
              Lý do chi tiết (sẽ lưu vào lịch sử đơn và thông báo cho người dùng):
            </label>
            <textarea
              data-testid="admin-reject-order-reason-input"
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Nhập lý do hủy hoặc ghi chú đối soát..."
              className="w-full px-3 py-2.5 text-xs rounded-xl border border-slate-200 focus:outline-hidden focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500 resize-none"
              required
            />
          </div>

          <div className="flex items-start gap-2 p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-800">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <span>
              Hành động này sẽ chuyển trạng thái đơn hàng sang <strong>ĐÃ HỦY (CANCELLED)</strong> và thu hồi liên kết thanh toán VietQR.
            </span>
          </div>

          {/* Footer Actions */}
          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              data-testid="admin-reject-order-cancel-btn"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-100 transition-colors"
            >
              Đóng
            </button>
            <button
              type="submit"
              data-testid="admin-reject-order-submit-btn"
              disabled={isSubmitting || !reason.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition-all shadow-xs disabled:opacity-50"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Đang xử lý...</span>
                </>
              ) : (
                <>
                  <Ban className="w-3.5 h-3.5" />
                  <span>Xác nhận Hủy Đơn</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
