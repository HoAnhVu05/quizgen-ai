import React, { useId, useState } from 'react';
import { ChartCardHeader, ChartSlice, fmtCompact } from './miniChartTypes';

/**
 * Biểu đồ Donut SVG chuẩn Executive — hiệu ứng gradient, nổi khối & glow khi rê chuột.
 */
export const DonutChartCard: React.FC<{
  title: string;
  subtitle?: string;
  centerLabel: string;
  centerValue?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}> = ({
  title,
  subtitle,
  centerLabel,
  centerValue,
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
}) => {
  const uid = useId().replace(/:/g, '');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const total = data.reduce((acc, item) => acc + Math.max(0, item.value), 0);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;

  let cumulativePct = 0;
  const segments = data
    .filter((d) => d.value > 0)
    .map((d, idx) => {
      const pct = total > 0 ? d.value / total : 0;
      const strokeDasharray = `${Math.max(0, pct * circumference - 3)} ${circumference}`;
      const strokeDashoffset = -cumulativePct * circumference;
      cumulativePct += pct;
      return { ...d, idx, pct, strokeDasharray, strokeDashoffset };
    });

  const activeSeg = hoverIdx !== null ? segments.find((s) => s.idx === hoverIdx) : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <style>{`
        @keyframes adminChartFadeUp { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }
        @keyframes adminStripeMove { from { background-position: 0 0; } to { background-position: 24px 0; } }
      `}</style>
      <ChartCardHeader
        title={title}
        subtitle={activeSeg ? `${activeSeg.label}: ${activeSeg.value.toLocaleString('vi-VN')}` : subtitle}
        rightSlot={
          total > 0 ? (
            <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[10px] font-extrabold text-[#008689] border border-teal-200/70 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {total === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex items-center gap-4">
          <div className="relative w-28 h-28 shrink-0">
            <svg viewBox="0 0 116 116" className="w-full h-full -rotate-90 overflow-visible">
              <defs>
                {segments.map((seg) => (
                  <linearGradient key={seg.idx} id={`donutGrad_${uid}_${seg.idx}`} x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stopColor={seg.color} stopOpacity="1" />
                    <stop offset="100%" stopColor={seg.color} stopOpacity="0.65" />
                  </linearGradient>
                ))}
              </defs>
              <circle cx="58" cy="58" r={radius} fill="none" stroke="#f1f5f9" strokeWidth="14" />
              {segments.map((seg) => {
                const isHovered = hoverIdx === seg.idx;
                const isDimmed = hoverIdx !== null && !isHovered;
                return (
                  <circle
                    key={seg.label}
                    cx="58"
                    cy="58"
                    r={radius}
                    fill="none"
                    stroke={`url(#donutGrad_${uid}_${seg.idx})`}
                    strokeWidth={isHovered ? '18.5' : '14'}
                    strokeLinecap="round"
                    strokeDasharray={seg.strokeDasharray}
                    strokeDashoffset={seg.strokeDashoffset}
                    style={{
                      opacity: isDimmed ? 0.36 : 1,
                      filter: isHovered ? `drop-shadow(0 0 8px ${seg.color}88)` : 'none',
                      transformOrigin: '58px 58px',
                      transform: isHovered ? 'scale(1.04)' : 'scale(1)',
                    }}
                    className="transition-all duration-300 ease-out"
                    onMouseEnter={() => setHoverIdx(seg.idx)}
                    onMouseLeave={() => setHoverIdx(null)}
                  />
                );
              })}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
              <span
                className="text-base font-black leading-none tabular-nums transition-all duration-200"
                style={{ color: activeSeg ? activeSeg.color : '#0f172a' }}
              >
                {activeSeg ? valueFormatter(activeSeg.value) : centerValue || valueFormatter(total)}
              </span>
              <span className="text-[10px] font-bold text-slate-400 mt-1 truncate max-w-[78px]">
                {activeSeg ? `${Math.round(activeSeg.pct * 100)}%` : centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 min-w-0 space-y-1.5">
            {data.map((item, i) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              const isHovered = hoverIdx === i;
              const isDimmed = hoverIdx !== null && !isHovered;
              return (
                <div
                  key={item.label}
                  className={`flex items-center justify-between gap-2 text-[11px] px-2.5 py-1.5 rounded-xl transition-all duration-200 cursor-default ${
                    isHovered ? 'bg-slate-50 translate-x-1 shadow-sm ring-1 ring-slate-200/80' : ''
                  }`}
                  style={{ opacity: isDimmed ? 0.48 : 1 }}
                  onMouseEnter={() => setHoverIdx(i)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className={`w-2.5 h-2.5 rounded-full shrink-0 transition-transform duration-200 ${
                        isHovered ? 'scale-125' : ''
                      }`}
                      style={{ backgroundColor: item.color }}
                    />
                    <span className="text-slate-600 font-semibold truncate">{item.label}</span>
                  </div>
                  <span className="font-extrabold text-slate-800 shrink-0 tabular-nums">
                    {valueFormatter(item.value)}{' '}
                    <span className="text-[10px] font-semibold text-slate-400">({pct}%)</span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Vòng Đồng Tâm (Concentric Activity Rings SVG) — tương tác nổi vòng & mờ vòng phụ khi hover.
 */
export const RadialRingsCard: React.FC<{
  title: string;
  subtitle?: string;
  centerLabel?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}> = ({
  title,
  subtitle,
  centerLabel = 'Tổng',
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
}) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const total = data.reduce((sum, d) => sum + Math.max(0, d.value), 0);
  const visible = data.slice(0, 4);
  const radii = [46, 36, 26, 16];
  const hoveredItem = hoverIdx !== null ? visible[hoverIdx] : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={hoveredItem ? `${hoveredItem.label}: ${hoveredItem.value.toLocaleString('vi-VN')}` : subtitle}
        rightSlot={
          total > 0 ? (
            <span className="px-2 py-0.5 rounded-full bg-slate-100 text-[10px] font-extrabold text-slate-700 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {total === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex items-center gap-4">
          <div className="relative w-28 h-28 shrink-0">
            <svg viewBox="0 0 116 116" className="w-full h-full -rotate-90 overflow-visible">
              {visible.map((item, idx) => {
                const r = radii[idx] ?? 16;
                const circ = 2 * Math.PI * r;
                const pct = total > 0 ? Math.max(item.value > 0 ? 0.06 : 0, item.value / total) : 0;
                const offset = circ * (1 - Math.min(1, pct));
                const isHovered = hoverIdx === idx;
                const isDimmed = hoverIdx !== null && !isHovered;
                return (
                  <g
                    key={item.label}
                    onMouseEnter={() => setHoverIdx(idx)}
                    onMouseLeave={() => setHoverIdx(null)}
                    style={{ opacity: isDimmed ? 0.36 : 1 }}
                    className="transition-opacity duration-200"
                  >
                    <circle cx="58" cy="58" r={r} fill="none" stroke="#f1f5f9" strokeWidth="6.8" />
                    <circle
                      cx="58"
                      cy="58"
                      r={r}
                      fill="none"
                      stroke={item.color}
                      strokeWidth={isHovered ? '9' : '6.8'}
                      strokeLinecap="round"
                      strokeDasharray={circ}
                      strokeDashoffset={offset}
                      style={{
                        filter: isHovered ? `drop-shadow(0 0 6px ${item.color}88)` : 'none',
                      }}
                      className="transition-all duration-300 ease-out"
                    />
                  </g>
                );
              })}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center">
              <span
                className="text-sm font-black leading-none tabular-nums transition-colors duration-200"
                style={{ color: hoveredItem ? hoveredItem.color : '#1e293b' }}
              >
                {hoveredItem ? valueFormatter(hoveredItem.value) : valueFormatter(total)}
              </span>
              <span className="text-[9px] font-bold text-slate-400 mt-0.5">
                {hoveredItem ? `${Math.round((hoveredItem.value / total) * 100)}%` : centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 min-w-0 space-y-1.5">
            {visible.map((item, idx) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              const isHovered = hoverIdx === idx;
              const isDimmed = hoverIdx !== null && !isHovered;
              return (
                <div
                  key={item.label}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  style={{ opacity: isDimmed ? 0.48 : 1 }}
                  className={`flex items-center justify-between gap-2 text-[11px] px-2.5 py-1.5 rounded-xl transition-all duration-200 ${
                    isHovered ? 'bg-slate-50 translate-x-1 shadow-sm ring-1 ring-slate-200/80' : ''
                  }`}
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <span
                      className={`w-2.5 h-2.5 rounded-full shrink-0 transition-transform duration-200 ${
                        isHovered ? 'scale-125' : ''
                      }`}
                      style={{ backgroundColor: item.color }}
                    />
                    <span className="font-semibold text-slate-600 truncate">{item.label}</span>
                  </span>
                  <span className="font-extrabold text-slate-800 shrink-0 tabular-nums">
                    {valueFormatter(item.value)}{' '}
                    <span className="text-[10px] font-semibold text-slate-400">({pct}%)</span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
