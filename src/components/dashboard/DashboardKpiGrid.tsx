import React from 'react';
import { ArrowRight } from 'lucide-react';
import { ScreenId } from '../../types';
import { useTheme } from '../../context/ThemeContext';
import { ThemeKpiFlowerCorner } from '../ThemeFestiveComponents';

export interface DashboardKpiItem {
  label: string;
  value: string;
  valueColor?: string;
  sub: string;
  icon: React.ComponentType<{ className?: string }>;
  color: string;
  bg: string;
  targetScreen?: ScreenId;
  badge?: { text: string; className: string } | null;
}

interface DashboardKpiGridProps {
  items: DashboardKpiItem[];
  onNavigate: (screen: ScreenId) => void;
}

export const DashboardKpiGrid: React.FC<DashboardKpiGridProps> = ({ items, onNavigate }) => {
  const { activeThemeId } = useTheme();

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
      {items.map((stat, idx) => {
        const Icon = stat.icon;
        return (
          <button
            key={idx}
            type="button"
            data-testid={`dashboard-kpi-card-${stat.targetScreen || idx}-btn`}
            onClick={() => stat.targetScreen && onNavigate(stat.targetScreen)}
            className="group text-left bg-white rounded-2xl p-4 sm:p-5 border border-slate-200 hover:border-[#008689]/50 shadow-sm hover:shadow-md transition-all flex flex-col justify-between relative overflow-hidden cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#008689]/40"
          >
            <ThemeKpiFlowerCorner themeId={activeThemeId} />
            <div className="flex items-center gap-2.5">
              <div className={`w-9 h-9 rounded-xl ${stat.bg} flex items-center justify-center shrink-0`}>
                <Icon className={`w-4 h-4 ${stat.color}`} />
              </div>
              <span className="text-xs font-semibold text-slate-600 truncate">{stat.label}</span>
            </div>

            <div className="mt-4 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`text-2xl font-extrabold tracking-tight ${stat.valueColor || 'text-slate-900'}`}>
                  {stat.value}
                </span>
                {stat.badge && (
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${stat.badge.className}`}>
                    {stat.badge.text}
                  </span>
                )}
              </div>
              <span className="w-7 h-7 rounded-full bg-slate-100 group-hover:bg-teal-50 text-slate-500 group-hover:text-[#008689] flex items-center justify-center shrink-0 transition-colors">
                <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </div>

            <p className="text-xs text-slate-500 mt-2">{stat.sub}</p>
          </button>
        );
      })}
    </div>
  );
};
