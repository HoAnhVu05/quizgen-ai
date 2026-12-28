import React from 'react';

export interface ChartSlice {
  label: string;
  value: number;
  color: string;
  sublabel?: string;
}

export interface TrendPoint {
  label: string;
  value: number;
  secondaryValue?: number;
}

export const fmtCompact = (n: number): string => {
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (Math.abs(n) >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString('vi-VN');
};

export const ChartCardHeader: React.FC<{
  title: string;
  subtitle?: string;
  rightSlot?: React.ReactNode;
}> = ({ title, subtitle, rightSlot }) => (
  <div className="flex items-start justify-between gap-2 mb-3.5 shrink-0">
    <div className="min-w-0">
      <h4 className="text-[13px] font-extrabold text-slate-900 tracking-tight truncate">{title}</h4>
      {subtitle && <p className="text-[11px] text-slate-400 mt-0.5 truncate">{subtitle}</p>}
    </div>
    {rightSlot && <div className="shrink-0">{rightSlot}</div>}
  </div>
);
