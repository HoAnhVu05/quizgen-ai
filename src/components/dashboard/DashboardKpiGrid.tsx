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

const DEFAULT_TONES = [
  { card: 'bg-[#f0faf9] border-[#bdeae7]', arrow: 'bg-[#cbf0ee] text-[#008689] group-hover:bg-[#008689] group-hover:text-white' },
  { card: 'bg-[#eff6ff] border-blue-200/80', arrow: 'bg-blue-100 text-blue-600 group-hover:bg-blue-600 group-hover:text-white' },
  { card: 'bg-[#fffbeb] border-amber-200/80', arrow: 'bg-amber-100 text-amber-600 group-hover:bg-amber-500 group-hover:text-white' },
  { card: 'bg-[#faf5ff] border-purple-200/80', arrow: 'bg-purple-100 text-purple-600 group-hover:bg-purple-600 group-hover:text-white' },
];

const SEASON_CARD_OVERRIDE: Record<string, { bg: string; border: string }> = {
  spring: { bg: '#FFF8E9', border: 'rgba(200, 146, 32, 0.35)' },
  summer: { bg: '#EAFBFF', border: 'rgba(14, 165, 233, 0.3)' },
  autumn: { bg: '#FFF3DF', border: 'rgba(217, 119, 6, 0.3)' },
  winter: { bg: '#F3FAFF', border: 'rgba(56, 189, 248, 0.3)' },
  victory_30_4: { bg: '#FFF3D1', border: 'rgba(218, 28, 45, 0.25)' },
  national_day_2_9: { bg: '#FFF7E6', border: 'rgba(200, 30, 30, 0.25)' },
};

export const DashboardKpiGrid: React.FC<DashboardKpiGridProps> = ({ items, onNavigate }) => {
  const { activeThemeId } = useTheme();
  const season = SEASON_CARD_OVERRIDE[activeThemeId];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
      {items.map((stat, idx) => {
        const Icon = stat.icon;
        const tone = DEFAULT_TONES[idx % DEFAULT_TONES.length];
        return (
          <div
            key={idx}
            onClick={() => stat.targetScreen && onNavigate(stat.targetScreen)}
            style={season ? { backgroundColor: season.bg, borderColor: season.border } : undefined}
            className={`group text-left rounded-2xl p-4 sm:p-5 border shadow-sm hover:shadow-md hover:scale-[1.01] transition-all flex flex-col justify-between relative overflow-hidden cursor-pointer ${
              season ? '' : tone.card
            }`}
          >
            <ThemeKpiFlowerCorner themeId={activeThemeId} />
            <div className="flex items-center gap-2.5">
              <div className={`w-9 h-9 rounded-xl ${stat.bg} flex items-center justify-center shrink-0`}>
                <Icon className={`w-4 h-4 ${stat.color}`} />
              </div>
              <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider truncate">{stat.label}</span>
            </div>

            <div className="mt-4 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`text-2xl sm:text-3xl font-extrabold tracking-tight ${stat.valueColor || 'text-slate-900'}`}>
                  {stat.value}
                </span>
                {stat.badge && (
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${stat.badge.className}`}>
                    {stat.badge.text}
                  </span>
                )}
              </div>
              <span className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors ${tone.arrow}`}>
                <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </div>

            <p className="text-[11px] text-slate-400 mt-2">{stat.sub}</p>
          </div>
        );
      })}
    </div>
  );
};
