import React from 'react';
import { Check, Crown, RefreshCw, ShoppingBag, UserCog, X } from 'lucide-react';
import { AccessibleModal } from '../common/AccessibleModal';
import { UserAvatar } from '../common/UserAvatar';
import { ResponsiveTable } from '../common/ResponsiveTable';
import { UserProfile, UserSubscriptionInfo } from '../../types';

interface SidebarBillingModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser?: UserProfile | null;
  displayName: string;
  userSub: any;
  subscriptionInfo?: UserSubscriptionInfo | null;
  userOrders: any[];
  orderFilterTab: 'all' | 'completed' | 'expired';
  onFilterTabChange: (tab: 'all' | 'completed' | 'expired') => void;
  loadingBilling: boolean;
  onOpenProfileModal?: () => void;
  onOpenPricingModal?: () => void;
}

export const SidebarBillingModal: React.FC<SidebarBillingModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  displayName,
  userSub,
  subscriptionInfo,
  userOrders,
  orderFilterTab,
  onFilterTabChange,
  loadingBilling,
  onOpenProfileModal,
  onOpenPricingModal,
}) => {
  const activeSub = userSub || subscriptionInfo;
  const activeQuotas = activeSub?.quotas;
  const tq = subscriptionInfo?.token_quota;

  const filteredOrders = userOrders.filter((ord) => {
    if (orderFilterTab === 'completed') return ord.status === 'COMPLETED';
    if (orderFilterTab === 'expired') return ord.status !== 'COMPLETED';
    return true;
  });

  return (
    <AccessibleModal
      isOpen={isOpen}
      onClose={onClose}
      title="Gói Cước & Lịch Sử Thanh Toán"
      zIndexClass="z-[270]"
      panelClassName="w-full max-w-3xl rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]"
    >
      <div data-testid="sidebar-account-modal" className="flex flex-col max-h-[92vh]">
        <div className="flex items-center justify-between px-4 sm:px-6 py-4 border-b border-slate-100 bg-slate-50/70 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <UserAvatar
              avatarUrl={currentUser?.avatarUrl}
              name={displayName}
              email={currentUser?.email}
              size="md"
              rounded="rounded-xl"
              className="shrink-0"
            />
            <div className="min-w-0">
              <h3 className="text-sm sm:text-base font-bold text-slate-900 truncate flex items-center gap-1.5">
                <Crown className="w-4 h-4 text-amber-500 shrink-0" />
                <span>Gói Cước &amp; Lịch Sử Thanh Toán</span>
              </h3>
              <p className="text-xs text-slate-500 font-mono truncate">{currentUser?.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {onOpenProfileModal && (
              <button
                type="button"
                data-testid="billing-open-profile-btn"
                onClick={() => {
                  onClose();
                  onOpenProfileModal();
                }}
                className="h-9 px-3 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
              >
                <UserCog className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Hồ sơ giảng viên</span>
              </button>
            )}
            <button
              type="button"
              data-testid="sidebar-account-close-btn"
              onClick={onClose}
              className="w-9 h-9 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center transition-colors shrink-0 cursor-pointer"
              title="Đóng cửa sổ"
              aria-label="Đóng cửa sổ"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="p-5 overflow-y-auto flex-1 space-y-4">
          <div className="p-4 rounded-2xl bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-white border border-amber-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-500 to-amber-600 text-white flex items-center justify-center shrink-0">
                <Crown className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h4 className="font-bold text-slate-900 text-sm">
                    {activeSub?.plan_name || (loadingBilling ? 'Đang kiểm tra gói cước...' : 'Gói Trải Nghiệm Miễn Phí')}
                  </h4>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                    {activeSub?.status === 'active' ? 'Đang hiệu lực' : loadingBilling ? 'Đang tải' : 'Miễn phí'}
                  </span>
                </div>
                <p className="text-xs text-slate-600 mt-0.5">
                  {activeSub?.expires_at
                    ? `Hạn dùng đến: ${activeSub.expires_at.slice(0, 10)}`
                    : loadingBilling
                    ? 'Đang đồng bộ hạn mức...'
                    : 'Mặc định 3 giáo trình lưu trữ'}
                </p>
              </div>
            </div>

            {onOpenPricingModal && (
              <button
                type="button"
                data-testid="billing-open-pricing-btn"
                onClick={() => {
                  onClose();
                  onOpenPricingModal();
                }}
                className="h-9 px-3.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white font-semibold text-xs shadow-sm transition-all shrink-0 cursor-pointer"
              >
                Nâng cấp / Gia hạn gói
              </button>
            )}
          </div>

          {activeQuotas && (
            <div className="grid grid-cols-2 gap-3">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                <span className="text-xs font-semibold text-slate-600 block">Giáo trình đã nạp</span>
                <div className="text-base font-black text-slate-900">
                  {activeQuotas.documents_used} / {activeQuotas.max_documents >= 999999 ? '∞' : activeQuotas.max_documents} file
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                <span className="text-xs font-semibold text-slate-600 block">Câu hỏi AI tháng này</span>
                <div className="text-base font-black text-slate-900">
                  {activeQuotas.questions_used_month} / {activeQuotas.max_questions_month >= 999999 ? '∞' : activeQuotas.max_questions_month} câu
                </div>
              </div>
            </div>
          )}

          {tq && (() => {
            const used = Math.max(0, tq.effectiveUsed || 0);
            const limit = Math.max(0, tq.effectiveLimit || 0);
            const isUnlimited = limit >= 999_999_999;
            const remaining = Math.max(0, tq.remainingTokens ?? limit - used);
            const pct = isUnlimited ? 0 : limit > 0 ? Math.min(100, Math.round((used / limit) * 1000) / 10) : 0;
            const barWidth = isUnlimited ? 0 : used > 0 ? Math.max(3, pct) : 0;
            return (
              <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-bold text-slate-800">Lượt Token AI Cá Nhân</span>
                  <span className="font-semibold text-amber-700 tabular-nums">
                    {isUnlimited ? 'Vô hạn token' : `Còn lại: ${remaining.toLocaleString('vi-VN')} token`}
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                  <div className="h-full rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-rose-600 transition-all duration-500" style={{ width: `${barWidth}%` }} />
                </div>
                <div className="flex items-center justify-between text-xs text-slate-500 tabular-nums">
                  <span>Đã dùng <strong className="text-slate-800">{used.toLocaleString('vi-VN')}</strong> / {isUnlimited ? 'Vô hạn' : `${limit.toLocaleString('vi-VN')} token`}</span>
                  <span className="font-bold text-slate-700">{pct}%</span>
                </div>
              </div>
            );
          })()}

          <div className="space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div>
                <h4 className="font-bold text-slate-900 text-xs">Lịch Sử Giao Dịch Gói Cước</h4>
                <p className="text-xs text-slate-500">Chỉ hiển thị đơn hàng của tài khoản này</p>
              </div>
              <span className="text-xs text-slate-500 font-mono">
                {loadingBilling ? 'Đang tải...' : `${userOrders.length} giao dịch`}
              </span>
            </div>

            <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl w-fit text-xs">
              <button
                type="button"
                data-testid="billing-filter-all-btn"
                onClick={() => onFilterTabChange('all')}
                className={`px-3 py-1 rounded-lg font-semibold transition-colors cursor-pointer ${orderFilterTab === 'all' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
              >
                Tất cả ({userOrders.length})
              </button>
              <button
                type="button"
                data-testid="billing-filter-completed-btn"
                onClick={() => onFilterTabChange('completed')}
                className={`px-3 py-1 rounded-lg font-semibold transition-colors flex items-center gap-1 cursor-pointer ${orderFilterTab === 'completed' ? 'bg-emerald-600 text-white shadow-sm' : 'text-emerald-700 hover:bg-emerald-50'}`}
              >
                <Check className="w-3 h-3" />
                <span>Thành công ({userOrders.filter((o) => o.status === 'COMPLETED').length})</span>
              </button>
              <button
                type="button"
                data-testid="billing-filter-expired-btn"
                onClick={() => onFilterTabChange('expired')}
                className={`px-3 py-1 rounded-lg font-semibold transition-colors cursor-pointer ${orderFilterTab === 'expired' ? 'bg-amber-600 text-white shadow-sm' : 'text-amber-800 hover:bg-amber-50'}`}
              >
                Hết hạn / Đang chờ ({userOrders.filter((o) => o.status !== 'COMPLETED').length})
              </button>
            </div>

            {loadingBilling ? (
              <div className="py-8 text-center text-slate-500 text-xs flex items-center justify-center gap-2">
                <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#008689]" />
                <span>Đang tải lịch sử thanh toán...</span>
              </div>
            ) : userOrders.length === 0 ? (
              <div className="py-8 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200 p-4 space-y-2">
                <ShoppingBag className="w-6 h-6 text-slate-400 mx-auto" />
                <p className="text-xs text-slate-600">Chưa phát sinh giao dịch thanh toán nào.</p>
                {onOpenPricingModal && (
                  <button
                    type="button"
                    data-testid="billing-empty-open-pricing-btn"
                    onClick={() => {
                      onClose();
                      onOpenPricingModal();
                    }}
                    className="text-xs font-semibold text-[#008689] hover:underline cursor-pointer"
                  >
                    Xem các gói cước PRO ưu đãi chỉ từ 2.000đ →
                  </button>
                )}
              </div>
            ) : (
              <ResponsiveTable>
                <table className="w-full text-left text-xs min-w-[500px]">
                  <thead className="bg-slate-50 text-slate-600 font-semibold border-b border-slate-200">
                    <tr>
                      <th className="py-2.5 px-3">Mã Đơn</th>
                      <th className="py-2.5 px-3">Gói Cước</th>
                      <th className="py-2.5 px-3">Số Tiền</th>
                      <th className="py-2.5 px-3">Ngày Mua</th>
                      <th className="py-2.5 px-3">Trạng Thái</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredOrders.map((ord) => (
                      <tr key={ord.id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-3 font-mono font-semibold text-slate-800">#{ord.order_code}</td>
                        <td className="py-2.5 px-3 font-medium text-slate-900">{ord.plan_name}</td>
                        <td className="py-2.5 px-3 font-mono font-semibold text-amber-600">{ord.amount_vnd?.toLocaleString('vi-VN')}đ</td>
                        <td className="py-2.5 px-3 font-mono text-xs text-slate-500">{ord.created_at?.slice(0, 16)}</td>
                        <td className="py-2.5 px-3">
                          <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${ord.status === 'COMPLETED' ? 'bg-emerald-50 text-emerald-700' : ord.status === 'PENDING' ? 'bg-amber-50 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>
                            {ord.status === 'COMPLETED' ? 'Thành công' : ord.status === 'PENDING' ? 'Chờ thanh toán' : ord.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ResponsiveTable>
            )}
          </div>
        </div>

        <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50 flex items-center justify-between shrink-0">
          <span className="text-xs text-slate-500">QuizGen AI • Bản quyền học thuật UTH</span>
          <button
            type="button"
            data-testid="sidebar-account-footer-close-btn"
            onClick={onClose}
            className="h-9 px-4 rounded-xl bg-slate-200 hover:bg-slate-300 text-slate-800 font-semibold text-xs cursor-pointer transition-colors"
          >
            Đóng
          </button>
        </div>
      </div>
    </AccessibleModal>
  );
};
