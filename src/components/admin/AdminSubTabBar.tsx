import React from 'react';
import { LucideIcon } from 'lucide-react';

export interface AdminSubTabItem {
  id: string;
  label: string;
  testId: string;
  icon?: LucideIcon;
  badge?: string | number;
  active: boolean;
  onClick: () => void;
}

interface AdminSubTabBarProps {
  sectionLabel?: string;
  items: AdminSubTabItem[];
}

/**
 * Thanh chuyển phân hệ con thống nhất trên đầu mỗi module Admin Portal
 * giúp gom các màn hình liên quan vào đúng 1 không gian mà không trùng lặp ở Sidebar.
 */
export const AdminSubTabBar: React.FC<AdminSubTabBarProps> = ({ sectionLabel, items }) => {
  const hasLabel = Boolean(sectionLabel && sectionLabel.trim());
  return (
    <div
      className={
        hasLabel
          ? 'bg-white/90 border border-slate-200/90 rounded-2xl px-3.5 py-2 flex flex-wrap items-center justify-between gap-2.5 shadow-2xs'
          : 'flex flex-wrap items-center justify-end gap-2'
      }
    >
      {hasLabel && (
        <span className="text-[11px] font-extrabold uppercase tracking-wider text-slate-500 pl-1">
          {sectionLabel}
        </span>
      )}
      <div className="flex flex-wrap items-center gap-1.5 bg-slate-100/90 p-1 rounded-xl border border-slate-200/70">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              data-testid={item.testId}
              onClick={item.onClick}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                item.active
                  ? 'bg-white text-[#008689] shadow-2xs ring-1 ring-slate-200/80'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
              }`}
            >
              {Icon && <Icon className="w-3.5 h-3.5 shrink-0" />}
              <span>{item.label}</span>
              {item.badge !== undefined && item.badge !== null && Number(item.badge) > 0 && (
                <span className="px-1.5 py-0.2 rounded-full text-[10px] font-extrabold bg-teal-50 text-[#008689] border border-teal-200">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
};
