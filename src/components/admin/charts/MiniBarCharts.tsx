import React, { useId, useState } from 'react';
import { ChartCardHeader, ChartSlice, fmtCompact } from './miniChartTypes';

/**
 * Biểu đồ Cột Kẻ Sọc Chéo & Nhãn Pill Nổi (Salesly-style Hatched Gradient Columns + Floating Badges).
 */
export const VerticalBarChartCard: React.FC<{
  title: string;
  subtitle?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
  summaryMode?: 'sum' | 'latest' | 'none';
  summaryText?: string;
}> = ({
  title,
  subtitle,
  data,
  emptyText = 'Chưa có dữ liệu thực tế',
  valueFormatter = fmtCompact,
  summaryMode = 'sum',
  summaryText,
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

  const latestBadgeText =
    summaryMode === 'none'
      ? null
      : summaryMode === 'latest'
      ? summaryText ?? (data.length > 0 ? valueFormatter(data[data.length - 1].value) : null)
      : total > 0
      ? valueFormatter(total)
      : null;

  const hoverSubtitle = hovered
    ? summaryMode === 'sum'
      ? `${hovered.label}: ${hovered.value.toLocaleString('vi-VN')} (${total > 0 ? Math.round((hovered.value / total) * 100) : 0}%)`
      : `${hovered.label}: ${valueFormatter(hovered.value)}${hovered.sublabel ? ` — ${hovered.sublabel}` : ''}`
    : subtitle;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
      <ChartCardHeader
        title={title}
        subtitle={hoverSubtitle}
        rightSlot={
          latestBadgeText ? (
            <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-[10px] font-extrabold text-slate-700 tabular-nums">
              {latestBadgeText}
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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
                } ${isHovered ? 'bg-slate-50 translate-x-1 shadow-sm ring-1 ring-slate-200/80' : ''}`}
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
 * Biểu đồ Phân Bổ Gọn (Grid Progress Cards — dùng Hatched Gradient Columns + Floating Badges).
 */
export const StackedSegmentBarCard: React.FC<{
  title: string;
  subtitle?: string;
  data: ChartSlice[];
  emptyText?: string;
  valueFormatter?: (v: number) => string;
  summaryMode?: 'sum' | 'latest' | 'none';
  summaryText?: string;
}> = (props) => {
  return <VerticalBarChartCard {...props} />;
};
