import React, { useId, useState } from 'react';
import { Y_AXIS_RATIOS, computeNiceYAxisMax, formatYAxisTick } from './chartAxisUtils';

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

const fmtCompact = (n: number): string => {
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (Math.abs(n) >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString('vi-VN');
};

const ChartCardHeader: React.FC<{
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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
                    isHovered ? 'bg-slate-50 translate-x-1 shadow-2xs ring-1 ring-slate-200/80' : ''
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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
                    isHovered ? 'bg-slate-50 translate-x-1 shadow-2xs ring-1 ring-slate-200/80' : ''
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

/**
 * Biểu đồ Cột Kẻ Sọc Chéo & Nhãn Pill Nổi (Salesly-style Hatched Gradient Columns + Floating Badges).
 */
export const VerticalBarChartCard: React.FC<{
  title: string;
  subtitle?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}> = ({
  title,
  subtitle,
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
}) => {
  const uid = useId().replace(/:/g, '');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const maxVal = Math.max(...data.map((d) => d.value), 0);
  const total = data.reduce((s, d) => s + Math.max(0, d.value), 0);
  const peakIdx = data.reduce((best, d, i) => (d.value > (data[best]?.value ?? -1) ? i : best), 0);
  const activeIdx = hoverIdx !== null ? hoverIdx : peakIdx;
  const hovered = hoverIdx !== null ? data[hoverIdx] : null;

  const w = 340;
  const h = 152;
  const padX = 28;
  const padTop = 30;
  const padBottom = 24;
  const plotW = w - padX * 2;
  const plotH = h - padTop - padBottom;
  const baselineY = h - padBottom;
  const stepX = data.length > 1 ? plotW / (data.length - 1) : 0;

  const points = data.map((d, idx) => {
    const x = data.length > 1 ? padX + idx * stepX : w / 2;
    const ratio = maxVal > 0 ? Math.max(0, d.value) / maxVal : 0;
    const y = baselineY - ratio * plotH;
    return { ...d, idx, x, y, ratio };
  });

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={
          hovered
            ? `${hovered.label}: ${hovered.value.toLocaleString('vi-VN')} (${total > 0 ? Math.round((hovered.value / total) * 100) : 0}%)`
            : subtitle
        }
        rightSlot={
          total > 0 ? (
            <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-[10px] font-extrabold text-slate-700 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {data.length === 0 || maxVal === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-end pt-1 relative">
          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-40 overflow-visible">
            <defs>
              <pattern id={`hatch_${uid}`} width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                <line x1="0" y1="0" x2="0" y2="6" stroke="#ffffff" strokeWidth="2.2" strokeOpacity="0.28" />
              </pattern>
              {points.map((p) => (
                <linearGradient key={p.idx} id={`colGrad_${uid}_${p.idx}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={p.color} stopOpacity="1" />
                  <stop offset="100%" stopColor={p.color} stopOpacity="0.55" />
                </linearGradient>
              ))}
            </defs>

            {[0, 0.5, 1].map((r) => {
              const gy = baselineY - r * plotH;
              return (
                <line
                  key={r}
                  x1={10}
                  y1={gy}
                  x2={w - 10}
                  y2={gy}
                  stroke={r === 0 ? '#e2e8f0' : '#f1f5f9'}
                  strokeDasharray={r === 0 ? undefined : '3 3'}
                  strokeWidth="1"
                />
              );
            })}

            {points.map((p) => {
              const isFocus = activeIdx === p.idx;
              const isHovered = hoverIdx === p.idx;
              const isDimmed = hoverIdx !== null && !isHovered;
              const barW = Math.min(34, Math.max(16, Math.floor(plotW / Math.max(data.length * 1.85, 3))));
              const barH = Math.max(10, baselineY - p.y);
              const barY = baselineY - barH;
              const badgeText = valueFormatter(p.value);
              const badgeW = Math.max(30, badgeText.length * 6.4 + 12);

              return (
                <g
                  key={p.label}
                  onMouseEnter={() => setHoverIdx(p.idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  style={{ opacity: isDimmed ? 0.42 : 1 }}
                  className="transition-opacity duration-200"
                >
                  {/* Base gradient column */}
                  <rect
                    x={p.x - barW / 2}
                    y={barY}
                    width={barW}
                    height={barH}
                    rx="7"
                    fill={`url(#colGrad_${uid}_${p.idx})`}
                    fillOpacity={isFocus ? 1 : 0.35}
                    style={{
                      transformOrigin: `${p.x}px ${baselineY}px`,
                      transform: isHovered ? 'scaleY(1.05) scaleX(1.08)' : 'scale(1)',
                      filter: isFocus ? `drop-shadow(0 6px 12px ${p.color}44)` : 'none',
                    }}
                    className="transition-all duration-300 ease-out"
                  />
                  {/* Diagonal hatched stripe overlay */}
                  <rect
                    x={p.x - barW / 2}
                    y={barY}
                    width={barW}
                    height={barH}
                    rx="7"
                    fill={`url(#hatch_${uid})`}
                    className="pointer-events-none"
                  />

                  {/* Floating pill badge above column */}
                  <g
                    transform={`translate(${p.x - badgeW / 2}, ${Math.max(2, barY - 24)})`}
                    className="transition-transform duration-300 pointer-events-none"
                  >
                    <rect
                      width={badgeW}
                      height="18"
                      rx="9"
                      fill={isFocus ? p.color : '#f1f5f9'}
                      stroke={isFocus ? p.color : '#e2e8f0'}
                      strokeWidth="1"
                    />
                    <text
                      x={badgeW / 2}
                      y="12.5"
                      textAnchor="middle"
                      fontSize="9"
                      fontWeight="800"
                      fill={isFocus ? '#ffffff' : '#334155'}
                    >
                      {badgeText}
                    </text>
                  </g>

                  {/* X-axis label */}
                  <text
                    x={p.x}
                    y={h - 6}
                    textAnchor="middle"
                    fontSize="9.5"
                    fontWeight={isFocus ? '800' : '600'}
                    fill={isFocus ? '#0f172a' : '#64748b'}
                  >
                    {p.label.length > 10 ? `${p.label.slice(0, 9)}…` : p.label}
                  </text>
                  <rect x={p.x - 24} y={0} width={48} height={h} fill="transparent" />
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Thanh Kẻ Sọc Chéo Dày & Badge % (Salesly-style Hatched Gradient Progress Bars).
 */
export const HorizontalBarChartCard: React.FC<{
  title: string;
  subtitle?: string;
  data: (ChartSlice & { id?: string })[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
  onItemClick?: (item: ChartSlice & { id?: string }) => void;
}> = ({
  title,
  subtitle,
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
  onItemClick,
}) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const maxVal = Math.max(...data.map((d) => d.value), 1);
  const total = data.reduce((s, d) => s + Math.max(0, d.value), 0);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={
          hoverIdx !== null && data[hoverIdx]
            ? `${data[hoverIdx].label}: ${data[hoverIdx].value.toLocaleString('vi-VN')} (${
                total > 0 ? Math.round((data[hoverIdx].value / total) * 100) : 0
              }%)`
            : subtitle
        }
        rightSlot={
          total > 0 ? (
            <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-[10px] font-extrabold text-slate-700 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {data.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-center space-y-2.5">
          {data.map((item, idx) => {
            const pct = Math.max(8, Math.min(100, Math.round((item.value / maxVal) * 100)));
            const sharePct = total > 0 ? Math.round((item.value / total) * 100) : 0;
            const interactive = Boolean(onItemClick);
            const isHovered = hoverIdx === idx;
            const isDimmed = hoverIdx !== null && !isHovered;
            return (
              <div
                key={item.id || item.label}
                onClick={interactive ? () => onItemClick?.(item) : undefined}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                style={{ opacity: isDimmed ? 0.45 : 1 }}
                className={`px-2.5 py-1.5 -mx-2.5 rounded-xl transition-all duration-200 ${
                  interactive ? 'cursor-pointer' : ''
                } ${isHovered ? 'bg-slate-50 translate-x-1 shadow-2xs ring-1 ring-slate-200/80' : ''}`}
              >
                <div className="flex items-center justify-between text-[11px] mb-1.5 gap-2">
                  <span
                    className={`font-bold truncate transition-colors ${
                      isHovered ? 'text-slate-950' : 'text-slate-700'
                    }`}
                    title={item.label}
                  >
                    {item.label}
                    {item.sublabel && <span className="text-[10px] font-normal text-slate-400 ml-1.5">{item.sublabel}</span>}
                  </span>
                  <span className="font-extrabold shrink-0 tabular-nums flex items-center gap-1.5" style={{ color: isHovered ? item.color : '#0f172a' }}>
                    {valueFormatter(item.value)}
                    <span
                      className="text-[9.5px] font-bold px-1.5 py-0.5 rounded-full"
                      style={{
                        backgroundColor: `${item.color}18`,
                        color: item.color,
                      }}
                    >
                      {sharePct}%
                    </span>
                  </span>
                </div>
                <div className="relative w-full h-3.5 rounded-lg bg-slate-100 overflow-hidden">
                  <div
                    className="h-full rounded-lg transition-all duration-300 ease-out relative"
                    style={{
                      width: `${pct}%`,
                      backgroundImage: `repeating-linear-gradient(-45deg, rgba(255,255,255,0.24) 0px, rgba(255,255,255,0.24) 4px, transparent 4px, transparent 8px), linear-gradient(90deg, ${item.color}aa 0%, ${item.color} 100%)`,
                      backgroundSize: '24px 24px, 100% 100%',
                      animation: isHovered ? 'adminStripeMove 0.9s linear infinite' : 'none',
                      boxShadow: isHovered ? `0 2px 10px ${item.color}55` : 'none',
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Đường cong Bezier & Miền xu hướng theo thời gian (Smooth Area Trend SVG) với Crosshair & Tooltip nổi.
 */
export const AreaTrendChartCard: React.FC<{
  title: string;
  subtitle?: string;
  points: TrendPoint[];
  color?: string;
  secondaryColor?: string;
  primaryLabel?: string;
  secondaryLabel?: string;
  emptyText?: string;
}> = ({
  title,
  subtitle,
  points,
  color = '#008689',
  secondaryColor = '#6366f1',
  primaryLabel = 'Chính',
  secondaryLabel,
  emptyText = 'Chưa có chuỗi thời gian thực tế',
}) => {
  const uid = useId().replace(/:/g, '');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const w = 320;
  const h = 148;
  const padLeft = 40;
  const padRight = 10;
  const padTop = 16;
  const padBottom = 14;
  const plotW = w - padLeft - padRight;
  const plotH = h - padTop - padBottom;
  const baselineY = h - padBottom;
  const allVals = points.flatMap((p) => [p.value, p.secondaryValue ?? 0]);
  const maxVal = computeNiceYAxisMax(Math.max(0, ...allVals));

  const buildSmoothPath = (vals: number[]) => {
    if (vals.length === 0) return { line: '', area: '', coords: [] as { x: number; y: number; v: number }[] };
    const stepX = vals.length > 1 ? plotW / (vals.length - 1) : 0;
    const coords = vals.map((v, i) => ({
      x: vals.length > 1 ? padLeft + i * stepX : padLeft + plotW / 2,
      y: baselineY - (v / maxVal) * plotH,
      v,
    }));

    if (coords.length === 1) {
      return { line: '', area: '', coords };
    }

    let d = `M${coords[0].x.toFixed(1)},${coords[0].y.toFixed(1)}`;
    for (let i = 0; i < coords.length - 1; i++) {
      const p0 = coords[i];
      const p1 = coords[i + 1];
      const cpX = ((p0.x + p1.x) / 2).toFixed(1);
      d += ` C${cpX},${p0.y.toFixed(1)} ${cpX},${p1.y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
    }

    const baseLine = baselineY.toFixed(1);
    const area = `${d} L${coords[coords.length - 1].x.toFixed(1)},${baseLine} L${coords[0].x.toFixed(1)},${baseLine} Z`;
    return { line: d, area, coords };
  };

  const primary = buildSmoothPath(points.map((p) => p.value));
  const hasSecondary = Boolean(secondaryLabel) && points.some((p) => p.secondaryValue !== undefined);
  const secondary = hasSecondary ? buildSmoothPath(points.map((p) => p.secondaryValue ?? 0)) : null;
  const gradId = `areaGrad_${uid}`;

  const activePoint = hoverIdx !== null ? points[hoverIdx] : null;
  const activeCoord = hoverIdx !== null ? primary.coords[hoverIdx] : null;
  const activeSecCoord = hoverIdx !== null && secondary ? secondary.coords[hoverIdx] : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={
          activePoint
            ? `${activePoint.label}: ${activePoint.value.toLocaleString('vi-VN')} ${primaryLabel.toLowerCase()}${
                activePoint.secondaryValue !== undefined && secondaryLabel
                  ? ` • ${activePoint.secondaryValue.toLocaleString('vi-VN')} ${secondaryLabel.toLowerCase()}`
                  : ''
              }`
            : subtitle
        }
        rightSlot={
          <div className="flex items-center gap-2.5 text-[10px] font-bold">
            <span className="flex items-center gap-1 text-slate-600">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />
              {primaryLabel}
            </span>
            {hasSecondary && secondaryLabel && (
              <span className="flex items-center gap-1 text-slate-600">
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: secondaryColor }} />
                {secondaryLabel}
              </span>
            )}
          </div>
        }
      />

      {points.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-end relative">
          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-36 overflow-visible">
            <defs>
              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity="0.32" />
                <stop offset="100%" stopColor={color} stopOpacity="0.02" />
              </linearGradient>
            </defs>
            {Y_AXIS_RATIOS.map((r) => {
              const gy = baselineY - r * plotH;
              const tickVal = Math.round(r * maxVal);
              return (
                <g key={r}>
                  <line
                    x1={padLeft}
                    y1={gy}
                    x2={w - padRight}
                    y2={gy}
                    stroke={r === 0 ? '#e2e8f0' : '#f1f5f9'}
                    strokeDasharray={r === 0 ? undefined : '3 3'}
                    strokeWidth="1"
                  />
                  <line x1={padLeft - 3} y1={gy} x2={padLeft} y2={gy} stroke="#cbd5e1" strokeWidth="1" />
                  <text
                    x={padLeft - 6}
                    y={gy}
                    textAnchor="end"
                    dominantBaseline="middle"
                    fill="#64748b"
                    fontSize="9"
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                    fontWeight="600"
                  >
                    {formatYAxisTick(tickVal)}
                  </text>
                </g>
              );
            })}
            <line x1={padLeft} y1={padTop} x2={padLeft} y2={baselineY} stroke="#e2e8f0" strokeWidth="1.2" />

            {activeCoord && (
              <line
                x1={activeCoord.x}
                y1={padTop}
                x2={activeCoord.x}
                y2={baselineY}
                stroke={color}
                strokeOpacity="0.4"
                strokeWidth="1.3"
                strokeDasharray="3 3"
              />
            )}

            {primary.area && <path d={primary.area} fill={`url(#${gradId})`} />}
            {primary.line && (
              <path
                d={primary.line}
                fill="none"
                stroke={color}
                strokeWidth="2.6"
                strokeLinecap="round"
                style={{ filter: hoverIdx !== null ? `drop-shadow(0 2px 8px ${color}44)` : 'none' }}
              />
            )}
            {secondary?.line && (
              <path
                d={secondary.line}
                fill="none"
                stroke={secondaryColor}
                strokeWidth="2"
                strokeDasharray="4 3"
                strokeLinecap="round"
              />
            )}

            {primary.coords.map((c, idx) => {
              const isHovered = hoverIdx === idx;
              return (
                <g
                  key={idx}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  {isHovered && (
                    <circle
                      cx={c.x}
                      cy={c.y}
                      r="9.5"
                      fill={color}
                      fillOpacity="0.2"
                      className="transition-all duration-150"
                    />
                  )}
                  <circle
                    cx={c.x}
                    cy={c.y}
                    r={isHovered ? '5.2' : '3.2'}
                    fill="#ffffff"
                    stroke={color}
                    strokeWidth={isHovered ? '2.6' : '2'}
                    className="transition-all duration-150"
                  />
                  {activeSecCoord && isHovered && (
                    <circle
                      cx={activeSecCoord.x}
                      cy={activeSecCoord.y}
                      r="4.2"
                      fill="#ffffff"
                      stroke={secondaryColor}
                      strokeWidth="2.2"
                    />
                  )}
                  <rect x={c.x - 14} y={padTop} width="28" height={plotH} fill="transparent" />
                </g>
              );
            })}

            {activePoint && activeCoord && (
              <g
                transform={`translate(${Math.min(w - 98, Math.max(padLeft + 4, activeCoord.x - 44))}, ${Math.max(
                  2,
                  activeCoord.y - 30
                )})`}
                className="pointer-events-none"
              >
                <rect width="92" height="22" rx="7" fill="#0f172a" fillOpacity="0.93" />
                <text x="46" y="14" textAnchor="middle" fill="#ffffff" fontSize="9" fontWeight="700">
                  {`${activePoint.label}: ${fmtCompact(activePoint.value)}`}
                </text>
              </g>
            )}
          </svg>
          <div className="flex items-center justify-between text-[10px] font-medium text-slate-400 pl-[12.5%] pr-[3%] mt-1">
            <span>{points[0]?.label}</span>
            {points.length > 2 && <span>{points[Math.floor(points.length / 2)]?.label}</span>}
            {points.length > 1 && <span>{points[points.length - 1]?.label}</span>}
          </div>
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Đồng hồ Vạch Khối Chia Tách 28 Thanh (Salesly-style Segmented Radial Arc Gauge) — tương tác từng vạch khi rê chuột.
 */
export const SemiGaugeCard: React.FC<{
  title: string;
  subtitle?: string;
  percent: number;
  displayValue: string;
  displaySub?: string;
  color?: string;
  footerStats?: { label: string; value: string; tone?: string }[];
}> = ({
  title,
  subtitle,
  percent,
  displayValue,
  displaySub,
  color = '#008689',
  footerStats = [],
}) => {
  const [hovered, setHovered] = useState(false);
  const [hoverTick, setHoverTick] = useState<number | null>(null);
  const clamped = Math.max(0, Math.min(100, percent));
  const totalTicks = 28;
  const activeTicks = Math.round((clamped / 100) * totalTicks);
  const cx = 100;
  const cy = 94;
  const rInner = 56;
  const rOuter = 78;

  const tickPalette = ['#0284c7', '#008689', '#0d9488', '#10b981', '#34d399'];

  return (
    <div
      className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => {
        setHovered(false);
        setHoverTick(null);
      }}
    >
      <ChartCardHeader
        title={title}
        subtitle={subtitle}
        rightSlot={
          <span
            className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold tabular-nums transition-colors duration-200"
            style={{
              backgroundColor: hovered ? `${color}20` : '#f1f5f9',
              color: hovered ? color : '#334155',
            }}
          >
            {hoverTick !== null ? `${Math.round(((hoverTick + 1) / totalTicks) * 100)}%` : `${clamped}%`}
          </span>
        }
      />

      <div className="flex-1 flex flex-col items-center justify-center pt-1">
        <div className="relative w-44 h-24 flex items-end justify-center">
          <svg viewBox="0 0 200 104" className="w-44 h-24 overflow-visible">
            {Array.from({ length: totalTicks }).map((_, idx) => {
              const angle = Math.PI - (idx / (totalTicks - 1)) * Math.PI;
              const isActive = idx < activeTicks;
              const isTickHovered = hoverTick === idx;
              const extraOut = isTickHovered ? 6 : hovered && isActive ? 2 : 0;
              const x1 = cx + rInner * Math.cos(angle);
              const y1 = cy - rInner * Math.sin(angle);
              const x2 = cx + (rOuter + extraOut) * Math.cos(angle);
              const y2 = cy - (rOuter + extraOut) * Math.sin(angle);
              const segColor = isActive
                ? tickPalette[Math.min(tickPalette.length - 1, Math.floor((idx / totalTicks) * tickPalette.length))]
                : '#e2e8f0';

              return (
                <line
                  key={idx}
                  x1={x1.toFixed(1)}
                  y1={y1.toFixed(1)}
                  x2={x2.toFixed(1)}
                  y2={y2.toFixed(1)}
                  stroke={isTickHovered ? color : segColor}
                  strokeWidth={isTickHovered ? '5.6' : '4.4'}
                  strokeLinecap="round"
                  style={{
                    opacity: isActive ? 1 : 0.65,
                    filter: isTickHovered || (hovered && isActive && idx === activeTicks - 1) ? `drop-shadow(0 0 5px ${color}88)` : 'none',
                  }}
                  className="transition-all duration-200"
                  onMouseEnter={() => setHoverTick(idx)}
                />
              );
            })}
          </svg>
          <div className="absolute bottom-1.5 text-center pointer-events-none">
            <div className="text-xl font-black text-slate-900 leading-none tabular-nums tracking-tight">
              {displayValue}
            </div>
          </div>
        </div>
        {displaySub && <div className="text-[10.5px] font-semibold text-slate-400 mt-1.5 text-center">{displaySub}</div>}
      </div>

      {footerStats.length > 0 && (
        <div className="grid grid-cols-2 gap-2.5 pt-3 mt-2 border-t border-slate-100 shrink-0">
          {footerStats.map((st) => (
            <div key={st.label} className="flex items-center justify-between px-3 py-1.5 rounded-xl bg-slate-50/90 border border-slate-100">
              <span className="text-[10px] font-medium text-slate-500 truncate">{st.label}</span>
              <span className={`text-xs font-extrabold tabular-nums ${st.tone || 'text-slate-800'}`}>{st.value}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Phân Bổ Gọn (Grid Progress Cards — dùng Hatched Gradient Columns + Floating Badges).
 */
export const StackedSegmentBarCard: React.FC<{
  title: string;
  subtitle?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}> = (props) => {
  return <VerticalBarChartCard {...props} />;
};

/**
 * Biểu đồ Mạng Nhện / Radar 4 Trục (Bloom Taxonomy L1–L4) — có tương tác từng đỉnh & chú giải.
 */
export const RadarBloomCard: React.FC<{
  title: string;
  subtitle?: string;
  remember: number;
  understand: number;
  apply: number;
  analyze: number;
}> = ({ title, subtitle, remember, understand, apply, analyze }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const cx = 74;
  const cy = 66;
  const maxR = 46;
  const vals = [remember, understand, apply, analyze];
  const peak = Math.max(...vals, 25);

  const pt = (val: number, angleDeg: number) => {
    const rad = (angleDeg * Math.PI) / 180;
    const dist = (Math.max(0, val) / peak) * maxR;
    return `${(cx + dist * Math.cos(rad)).toFixed(1)},${(cy + dist * Math.sin(rad)).toFixed(1)}`;
  };

  const polyPoints = [pt(remember, -90), pt(understand, 0), pt(apply, 90), pt(analyze, 180)].join(' ');
  const rows = [
    { label: 'Nhận biết', tag: 'L1', value: remember, color: '#008689', angle: -90 },
    { label: 'Thông hiểu', tag: 'L2', value: understand, color: '#10b981', angle: 0 },
    { label: 'Vận dụng', tag: 'L3', value: apply, color: '#f59e0b', angle: 90 },
    { label: 'Phân tích', tag: 'L4', value: analyze, color: '#da1c2d', angle: 180 },
  ];

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={hoverIdx !== null ? `${rows[hoverIdx].tag} · ${rows[hoverIdx].label}: ${rows[hoverIdx].value}%` : subtitle}
      />

      <div className="flex-1 flex items-center gap-4">
        <svg viewBox="0 0 148 132" className="w-36 h-32 shrink-0 overflow-visible">
          {[0.33, 0.66, 1].map((scale) => {
            const r = maxR * scale;
            return (
              <polygon
                key={scale}
                points={`${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`}
                fill="none"
                stroke="#e2e8f0"
                strokeDasharray={scale < 1 ? '2 2' : undefined}
                strokeWidth="1"
              />
            );
          })}
          <line x1={cx} y1={cy - maxR} x2={cx} y2={cy + maxR} stroke="#e2e8f0" strokeWidth="1" />
          <line x1={cx - maxR} y1={cy} x2={cx + maxR} y2={cy} stroke="#e2e8f0" strokeWidth="1" />
          <polygon
            points={polyPoints}
            fill="#008689"
            fillOpacity={hoverIdx !== null ? '0.28' : '0.18'}
            stroke="#008689"
            strokeWidth="2.4"
            className="transition-all duration-300"
          />
          {rows.map((node, idx) => {
            const [x, y] = pt(node.value, node.angle).split(',');
            const isHovered = hoverIdx === idx;
            return (
              <g
                key={node.tag}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
              >
                {isHovered && <circle cx={x} cy={y} r="9.5" fill={node.color} fillOpacity="0.24" />}
                <circle
                  cx={x}
                  cy={y}
                  r={isHovered ? '5.4' : '3.8'}
                  fill={node.color}
                  stroke="#fff"
                  strokeWidth="1.6"
                  className="transition-all duration-200"
                />
                <circle cx={x} cy={y} r="12" fill="transparent" />
              </g>
            );
          })}
          <text x={cx} y="12" textAnchor="middle" fontSize="9" fontWeight="700" fill="#008689">L1</text>
          <text x="134" y={cy + 3} textAnchor="middle" fontSize="9" fontWeight="700" fill="#10b981">L2</text>
          <text x={cx} y="126" textAnchor="middle" fontSize="9" fontWeight="700" fill="#f59e0b">L3</text>
          <text x="14" y={cy + 3} textAnchor="middle" fontSize="9" fontWeight="700" fill="#da1c2d">L4</text>
        </svg>

        <div className="flex-1 space-y-1.5 text-[11px]">
          {rows.map((row, idx) => {
            const isHovered = hoverIdx === idx;
            const isDimmed = hoverIdx !== null && !isHovered;
            return (
              <div
                key={row.tag}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                style={{ opacity: isDimmed ? 0.48 : 1 }}
                className={`flex items-center justify-between gap-2 px-2 py-1 rounded-lg transition-all duration-200 ${
                  isHovered ? 'bg-slate-50 translate-x-1 ring-1 ring-slate-200/80' : ''
                }`}
              >
                <span className="flex items-center gap-1.5 text-slate-600 font-semibold truncate">
                  <span
                    className={`w-2 h-2 rounded-full shrink-0 transition-transform ${isHovered ? 'scale-125' : ''}`}
                    style={{ backgroundColor: row.color }}
                  />
                  {row.label}
                </span>
                <span className="font-extrabold text-slate-800 tabular-nums shrink-0">{row.value}%</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

/**
 * Biểu đồ Kẹo Mút (Lollipop Stem-and-Dot Chart) — có spotlight động khi rê chuột.
 */
export const LollipopChartCard: React.FC<{
  title: string;
  subtitle?: string;
  data: (ChartSlice & { id?: string })[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}> = ({
  title,
  subtitle,
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
}) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const maxVal = Math.max(...data.map((d) => d.value), 1);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={hoverIdx !== null && data[hoverIdx] ? `${data[hoverIdx].label}: ${data[hoverIdx].value.toLocaleString('vi-VN')}` : subtitle}
      />

      {data.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-center space-y-2.5">
          {data.map((item, idx) => {
            const pct = Math.max(8, Math.min(100, Math.round((item.value / maxVal) * 100)));
            const isHovered = hoverIdx === idx;
            const isDimmed = hoverIdx !== null && !isHovered;
            return (
              <div
                key={item.id || item.label}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                style={{ opacity: isDimmed ? 0.48 : 1 }}
                className={`flex items-center gap-3 text-[11px] px-2 py-1 -mx-2 rounded-xl transition-all duration-200 ${
                  isHovered ? 'bg-slate-50 translate-x-1' : ''
                }`}
              >
                <span className="w-28 shrink-0 font-semibold text-slate-700 truncate" title={item.label}>
                  {item.label}
                </span>
                <div className="flex-1 flex items-center relative h-3">
                  <div className="w-full h-[2px] bg-slate-100 rounded-full" />
                  <div
                    className="absolute left-0 rounded-full transition-all duration-300"
                    style={{
                      width: `${pct}%`,
                      height: isHovered ? '4.5px' : '3px',
                      backgroundColor: item.color,
                      boxShadow: isHovered ? `0 0 8px ${item.color}66` : 'none',
                    }}
                  />
                  <span
                    className={`absolute w-3.5 h-3.5 rounded-full border-2 border-white shadow-xs transition-all duration-300 ${
                      isHovered ? 'scale-125' : ''
                    }`}
                    style={{
                      left: `calc(${pct}% - 7px)`,
                      backgroundColor: item.color,
                    }}
                  />
                </div>
                <span className="w-16 text-right font-extrabold shrink-0 tabular-nums" style={{ color: isHovered ? item.color : '#1e293b' }}>
                  {valueFormatter(item.value)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
