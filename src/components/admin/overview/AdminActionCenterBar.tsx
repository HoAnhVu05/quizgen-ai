import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CreditCard,
  Headphones,
  Lock,
  ShieldAlert,
} from 'lucide-react';

export interface AdminActionCenterBarProps {
  quarantinePendingCount: number;
  pendingOrders: number;
  openTickets: number;
  lockedCount: number;
  onOpenQuarantine: () => void;
  onOpenPayments: () => void;
  onOpenSupport: () => void;
  onOpenUsers: () => void;
}

export const AdminActionCenterBar: React.FC<AdminActionCenterBarProps> = ({
  quarantinePendingCount,
  pendingOrders,
  openTickets,
  lockedCount,
  onOpenQuarantine,
  onOpenPayments,
  onOpenSupport,
  onOpenUsers,
}) => {
  const chips = [
    {
      key: 'quarantine',
      count: quarantinePendingCount,
      label: `${quarantinePendingCount} tài liệu cách ly chờ duyệt`,
      testId: 'admin-action-center-quarantine-btn',
      onClick: onOpenQuarantine,
      icon: ShieldAlert,
      cls: 'bg-rose-50 hover:bg-rose-100 border-rose-200 text-rose-800',
    },
    {
      key: 'orders',
      count: pendingOrders,
      label: `${pendingOrders} đơn VietQR chờ duyệt`,
      testId: 'admin-action-center-orders-btn',
      onClick: onOpenPayments,
      icon: CreditCard,
      cls: 'bg-amber-50 hover:bg-amber-100 border-amber-200 text-amber-900',
    },
    {
      key: 'tickets',
      count: openTickets,
      label: `${openTickets} phiếu hỗ trợ mở`,
      testId: 'admin-action-center-tickets-btn',
      onClick: onOpenSupport,
      icon: Headphones,
      cls: 'bg-sky-50 hover:bg-sky-100 border-sky-200 text-sky-900',
    },
    {
      key: 'locked',
      count: lockedCount,
      label: `${lockedCount} tài khoản bị khóa`,
      testId: 'admin-action-center-locked-btn',
      onClick: onOpenUsers,
      icon: Lock,
      cls: 'bg-purple-50 hover:bg-purple-100 border-purple-200 text-purple-900',
    },
  ].filter((c) => c.count > 0);

  if (chips.length === 0) {
    return (
      <div className="bg-emerald-50/80 border border-emerald-200/80 rounded-2xl px-4 py-2.5 flex items-center gap-2 text-xs font-semibold text-emerald-800">
        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
        <span>Không có tác vụ tồn đọng — Hệ thống đang vận hành ổn định.</span>
      </div>
    );
  }

  return (
    <div className="bg-white border border-[#E5EDF5] rounded-2xl px-4 py-3 flex flex-wrap items-center gap-2.5 shadow-sm">
      <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#142B45] mr-1">
        <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
        <span>Việc cần xử lý ngay:</span>
      </span>
      <div className="flex flex-wrap items-center gap-2">
        {chips.map((chip) => {
          const Icon = chip.icon;
          return (
            <button
              key={chip.key}
              type="button"
              data-testid={chip.testId}
              onClick={chip.onClick}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-bold border transition-colors cursor-pointer ${chip.cls}`}
            >
              <Icon className="w-3.5 h-3.5 shrink-0" />
              <span>{chip.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default AdminActionCenterBar;
