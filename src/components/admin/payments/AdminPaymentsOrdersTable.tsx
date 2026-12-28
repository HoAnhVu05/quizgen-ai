import React, { useMemo, useState } from 'react';
import {
  Activity,
  Check,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  X,
} from 'lucide-react';
import { formatVietnameseDateTime } from '../../../utils/dateUtils';
import { OrderItem } from '../adminTypes';

interface AdminPaymentsOrdersTableProps {
  orders: OrderItem[];
  handleApproveOrder: (order: OrderItem) => void;
  approvingOrderId: string | null;
  rejectingOrderId?: string | null;
  onRequestRejectOrder: (order: OrderItem) => void;
}

export const AdminPaymentsOrdersTable: React.FC<AdminPaymentsOrdersTableProps> = ({
  orders,
  handleApproveOrder,
  approvingOrderId,
  rejectingOrderId,
  onRequestRejectOrder,
}) => {
  const [paymentSearch, setPaymentSearch] = useState('');
  const [paymentStatusFilter, setPaymentStatusFilter] = useState<'all' | 'COMPLETED' | 'PENDING' | 'EXPIRED' | 'CANCELLED'>('all');
  const [ordersPage, setOrdersPage] = useState(1);
  const [ordersPageSize, setOrdersPageSize] = useState<number>(8);

  const filteredOrders = useMemo(() => {
    const q = paymentSearch.trim().toLowerCase();
    return orders.filter((ord) => {
      const matchSearch =
        !q ||
        ord.order_code.toLowerCase().includes(q) ||
        ord.user_email.toLowerCase().includes(q) ||
        (ord.user_name || '').toLowerCase().includes(q) ||
        (ord.bank_reference || '').toLowerCase().includes(q);
      const matchStatus = paymentStatusFilter === 'all' || ord.status === paymentStatusFilter;
      return matchSearch && matchStatus;
    });
  }, [orders, paymentSearch, paymentStatusFilter]);

  const totalOrderPages = Math.max(1, Math.ceil(filteredOrders.length / ordersPageSize));
  const safeOrdersPage = Math.min(ordersPage, totalOrderPages);
  const paginatedOrders = useMemo(() => {
    const start = (safeOrdersPage - 1) * ordersPageSize;
    return filteredOrders.slice(start, start + ordersPageSize);
  }, [filteredOrders, safeOrdersPage, ordersPageSize]);

  return (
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
                          onClick={() => onRequestRejectOrder(ord)}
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
  );
};
