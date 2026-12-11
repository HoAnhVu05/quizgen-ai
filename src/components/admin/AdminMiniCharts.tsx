import React, { useState } from 'react';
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
      <h4 className="text-xs font-bold text-slate-800 tracking-tight truncate">{title}</h4>
      {subtitle && <p className="text-[11px] text-slate-400 mt-0.5 truncate">{subtitle}</p>}
    </div>
    {rightSlot && <div className="shrink-0">{rightSlot}</div>}
  </div>
);

/**
 * Biểu đồ Donut SVG chuẩn Executive (100% dữ liệu thật) kèm hover tương tác và căn giữa cân đối.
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
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const total = data.reduce((acc, item) => acc + Math.max(0, item.value), 0);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;

  let cumulativePct = 0;
  const segments = data
    .filter((d) => d.value > 0)
    .map((d, idx) => {
      const pct = total > 0 ? d.value / total : 0;
      const strokeDasharray = `${Math.max(0, pct * circumference - 2)} ${circumference}`;
      const strokeDashoffset = -cumulativePct * circumference;
      cumulativePct += pct;
      return { ...d, idx, pct, strokeDasharray, strokeDashoffset };
    });

  const activeSeg = hoverIdx !== null ? segments.find((s) => s.idx === hoverIdx) : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader
        title={title}
        subtitle={subtitle}
        rightSlot={
          total > 0 ? (
            <span className="px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold text-slate-600 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {total === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex items-center gap-5">
          <div className="relative w-32 h-32 shrink-0">
            <svg viewBox="0 0 116 116" className="w-full h-full -rotate-90">
              <circle cx="58" cy="58" r={radius} fill="none" stroke="#f1f5f9" strokeWidth="13" />
              {segments.map((seg) => (
                <circle
                  key={seg.label}
                  cx="58"
                  cy="58"
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth={hoverIdx === seg.idx ? '16' : '13'}
                  strokeLinecap="round"
                  strokeDasharray={seg.strokeDasharray}
                  strokeDashoffset={seg.strokeDashoffset}
                  className="transition-all duration-200 cursor-pointer"
                  onMouseEnter={() => setHoverIdx(seg.idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                />
              ))}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
              <span className="text-sm font-black text-slate-900 leading-none tabular-nums">
                {activeSeg ? valueFormatter(activeSeg.value) : centerValue || valueFormatter(total)}
              </span>
              <span className="text-[10px] font-semibold text-slate-400 mt-1 truncate max-w-[78px]">
                {activeSeg ? `${Math.round(activeSeg.pct * 100)}%` : centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 min-w-0 space-y-2">
            {data.map((item, i) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              return (
                <div
                  key={item.label}
                  className={`flex items-center justify-between gap-2 text-[11px] px-2 py-1 rounded-lg transition-colors cursor-default ${
                    hoverIdx === i ? 'bg-slate-50' : ''
                  }`}
                  onMouseEnter={() => setHoverIdx(i)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} />
                    <span className="text-slate-600 font-medium truncate">{item.label}</span>
                  </div>
                  <span className="font-bold text-slate-800 shrink-0 tabular-nums">
                    {valueFormatter(item.value)}{' '}
                    <span className="text-[10px] font-medium text-slate-400">({pct}%)</span>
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
 * Biểu đồ Vòng Đồng Tâm (Concentric Activity Rings SVG) — thay thế thanh ngang đơn điệu, cực kỳ cân đối.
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

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader
        title={title}
        subtitle={subtitle}
        rightSlot={
          total > 0 ? (
            <span className="px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold text-slate-600 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {total === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex items-center gap-5">
          <div className="relative w-32 h-32 shrink-0">
            <svg viewBox="0 0 116 116" className="w-full h-full -rotate-90">
              {visible.map((item, idx) => {
                const r = radii[idx] ?? 16;
                const circ = 2 * Math.PI * r;
                const pct = total > 0 ? Math.max(item.value > 0 ? 0.06 : 0, item.value / total) : 0;
                const offset = circ * (1 - Math.min(1, pct));
                return (
                  <g
                    key={item.label}
                    className="cursor-pointer"
                    onMouseEnter={() => setHoverIdx(idx)}
                    onMouseLeave={() => setHoverIdx(null)}
                  >
                    <circle cx="58" cy="58" r={r} fill="none" stroke="#f1f5f9" strokeWidth="6.5" />
                    <circle
                      cx="58"
                      cy="58"
                      r={r}
                      fill="none"
                      stroke={item.color}
                      strokeWidth={hoverIdx === idx ? '8' : '6.5'}
                      strokeLinecap="round"
                      strokeDasharray={circ}
                      strokeDashoffset={offset}
                      className="transition-all duration-300"
                    />
                  </g>
                );
              })}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center">
              <span className="text-xs font-black text-slate-800 leading-none tabular-nums">
                {hoverIdx !== null && visible[hoverIdx]
                  ? valueFormatter(visible[hoverIdx].value)
                  : valueFormatter(total)}
              </span>
              <span className="text-[9px] font-semibold text-slate-400 mt-0.5">
                {hoverIdx !== null && visible[hoverIdx]
                  ? `${Math.round((visible[hoverIdx].value / total) * 100)}%`
                  : centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 min-w-0 space-y-2">
            {visible.map((item, idx) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              return (
                <div
                  key={item.label}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  className={`flex items-center justify-between gap-2 text-[11px] px-2 py-1 rounded-lg transition-colors ${
                    hoverIdx === idx ? 'bg-slate-50' : ''
                  }`}
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} />
                    <span className="font-medium text-slate-600 truncate">{item.label}</span>
                  </span>
                  <span className="font-bold text-slate-800 shrink-0 tabular-nums">
                    {valueFormatter(item.value)}{' '}
                    <span className="text-[10px] font-medium text-slate-400">({pct}%)</span>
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
 * Biểu đồ Cột đứng SVG với lưới đường kẻ nét đứt & cột bo tròn cân đối.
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
  const maxVal = Math.max(...data.map((d) => d.value), 0);
  const total = data.reduce((s, d) => s + Math.max(0, d.value), 0);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader
        title={title}
        subtitle={subtitle}
        rightSlot={
          total > 0 ? (
            <span className="px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold text-slate-600 tabular-nums">
              {valueFormatter(total)}
            </span>
          ) : null
        }
      />

      {data.length === 0 || maxVal === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-end pt-2">
          <div className="relative flex items-end gap-3 h-36 px-1">
            {/* Subtle dashed horizontal guide lines */}
            <div className="absolute inset-x-0 top-5 bottom-6 flex flex-col justify-between pointer-events-none">
              <div className="border-b border-dashed border-slate-100" />
              <div className="border-b border-dashed border-slate-100" />
              <div className="border-b border-slate-100" />
            </div>

            {data.map((item) => {
              const heightPct = maxVal > 0 ? Math.max(8, Math.round((item.value / maxVal) * 100)) : 0;
              return (
                <div key={item.label} className="relative z-10 flex-1 min-w-0 h-full flex flex-col items-center justify-end group">
                  <span className="text-[11px] font-bold text-slate-800 mb-1.5 tabular-nums">
                    {valueFormatter(item.value)}
                  </span>
                  <div className="w-full max-w-[36px] flex-1 flex items-end pb-0.5">
                    <div
                      className="w-full rounded-t-xl transition-all duration-300 group-hover:brightness-105 shadow-2xs"
                      style={{
                        height: `${heightPct}%`,
                        background: `linear-gradient(180deg, ${item.color} 0%, ${item.color}cc 100%)`,
                      }}
                      title={`${item.label}: ${item.value.toLocaleString('vi-VN')}`}
                    />
                  </div>
                  <span
                    className="text-[10px] font-semibold text-slate-500 mt-1.5 truncate w-full text-center"
                    title={item.label}
                  >
                    {item.label}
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
 * Biểu đồ Thanh ngang xếp hạng (Ranking Horizontal Bar).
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
  const maxVal = Math.max(...data.map((d) => d.value), 1);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader title={title} subtitle={subtitle} />

      {data.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-center space-y-3">
          {data.map((item) => {
            const pct = Math.max(4, Math.min(100, Math.round((item.value / maxVal) * 100)));
            const interactive = Boolean(onItemClick);
            return (
              <div
                key={item.id || item.label}
                onClick={interactive ? () => onItemClick?.(item) : undefined}
                className={interactive ? 'cursor-pointer group' : ''}
              >
                <div className="flex items-center justify-between text-[11px] mb-1 gap-2">
                  <span
                    className={`font-semibold text-slate-700 truncate ${
                      interactive ? 'group-hover:text-[#008689] transition-colors' : ''
                    }`}
                    title={item.label}
                  >
                    {item.label}
                    {item.sublabel && <span className="text-[10px] font-normal text-slate-400 ml-1.5">{item.sublabel}</span>}
                  </span>
                  <span className="font-bold text-slate-800 shrink-0 tabular-nums">{valueFormatter(item.value)}</span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{ width: `${pct}%`, backgroundColor: item.color }}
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
 * Biểu đồ Đường cong Bezier & Miền xu hướng theo thời gian (Smooth Area Trend SVG).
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
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const w = 320;
  const h = 144;
  const padLeft = 40;
  const padRight = 10;
  const padTop = 14;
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
  const gradId = `areaGrad_${title.replace(/[^a-zA-Z0-9]/g, '')}`;

  const activePoint = hoverIdx !== null ? points[hoverIdx] : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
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
          <div className="flex items-center gap-2.5 text-[10px] font-semibold">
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
        <div className="flex-1 flex flex-col justify-end">
          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-36 overflow-visible">
            <defs>
              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity="0.24" />
                <stop offset="100%" stopColor={color} stopOpacity="0.01" />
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
            {primary.area && <path d={primary.area} fill={`url(#${gradId})`} />}
            {primary.line && (
              <path d={primary.line} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" />
            )}
            {primary.coords.length === 1 && (
              <g>
                <line
                  x1={padLeft}
                  y1={primary.coords[0].y}
                  x2={w - padRight}
                  y2={primary.coords[0].y}
                  stroke={color}
                  strokeWidth="1.5"
                  strokeDasharray="4 4"
                  strokeOpacity="0.45"
                />
                <rect
                  x={primary.coords[0].x + 10}
                  y={Math.max(padTop, primary.coords[0].y - 11)}
                  width={Math.max(46, `${primary.coords[0].v.toLocaleString('vi-VN')} lượt`.length * 6.2)}
                  height="18"
                  rx="6"
                  fill="#0f172a"
                  fillOpacity="0.88"
                />
                <text
                  x={primary.coords[0].x + 16}
                  y={Math.max(padTop, primary.coords[0].y - 11) + 12}
                  fill="#ffffff"
                  fontSize="9"
                  fontWeight="700"
                >
                  {primary.coords[0].v.toLocaleString('vi-VN')} lượt
                </text>
              </g>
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
            {primary.coords.map((c, idx) => (
              <g
                key={idx}
                className="cursor-pointer"
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
              >
                <circle
                  cx={c.x}
                  cy={c.y}
                  r={hoverIdx === idx ? '5' : '3.2'}
                  fill="#ffffff"
                  stroke={color}
                  strokeWidth="2"
                  className="transition-all duration-150"
                />
                <circle cx={c.x} cy={c.y} r="10" fill="transparent" />
              </g>
            ))}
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
 * Biểu đồ Đồng hồ Bán Nguyệt (Semi-Circle Arc Gauge) — cân đối chiều cao và vạch chia tinh tế.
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
  const clamped = Math.max(0, Math.min(100, percent));
  const r = 48;
  const halfCirc = Math.PI * r;
  const dashOffset = halfCirc * (1 - clamped / 100);
  const gId = `gauge_${title.replace(/[^a-zA-Z0-9]/g, '')}`;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader
        title={title}
        subtitle={subtitle}
        rightSlot={
          <span className="px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold text-slate-600 tabular-nums">
            {clamped}%
          </span>
        }
      />

      <div className="relative flex-1 flex flex-col items-center justify-center">
        <svg viewBox="0 0 128 74" className="w-44 h-28 overflow-visible">
          <defs>
            <linearGradient id={gId} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor={color} stopOpacity="0.75" />
              <stop offset="100%" stopColor={color} stopOpacity="1" />
            </linearGradient>
          </defs>
          <path
            d="M 16 64 A 48 48 0 0 1 112 64"
            fill="none"
            stroke="#f1f5f9"
            strokeWidth="12"
            strokeLinecap="round"
          />
          <path
            d="M 16 64 A 48 48 0 0 1 112 64"
            fill="none"
            stroke={`url(#${gId})`}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={halfCirc}
            strokeDashoffset={dashOffset}
            className="transition-all duration-500"
          />
        </svg>
        <div className="absolute bottom-2 text-center">
          <div className="text-lg font-black text-slate-900 leading-none tabular-nums">{displayValue}</div>
          {displaySub && <div className="text-[10px] font-medium text-slate-400 mt-1">{displaySub}</div>}
        </div>
      </div>

      {footerStats.length > 0 && (
        <div className="grid grid-cols-2 gap-2.5 pt-3 mt-2 border-t border-slate-100 shrink-0">
          {footerStats.map((st) => (
            <div key={st.label} className="flex items-center justify-between px-2.5 py-1.5 rounded-xl bg-slate-50/80">
              <span className="text-[10px] text-slate-500 truncate">{st.label}</span>
              <span className={`text-xs font-extrabold tabular-nums ${st.tone || 'text-slate-800'}`}>{st.value}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Phân Bổ Gọn (Grid Progress Cards — giữ tương thích ngược nhưng thay thanh ngang 1 dòng bằng các cột dọc nhỏ gọn).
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
 * Biểu đồ Mạng Nhện / Radar 4 Trục (Bloom Taxonomy L1–L4) — cân đối & có tương tác.
 */
export const RadarBloomCard: React.FC<{
  title: string;
  subtitle?: string;
  remember: number;
  understand: number;
  apply: number;
  analyze: number;
}> = ({ title, subtitle, remember, understand, apply, analyze }) => {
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

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader title={title} subtitle={subtitle} />

      <div className="flex-1 flex items-center gap-4">
        <svg viewBox="0 0 148 132" className="w-36 h-32 shrink-0">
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
          <polygon points={polyPoints} fill="#008689" fillOpacity="0.18" stroke="#008689" strokeWidth="2.2" />
          {[
            { v: remember, a: -90, c: '#008689' },
            { v: understand, a: 0, c: '#10b981' },
            { v: apply, a: 90, c: '#f59e0b' },
            { v: analyze, a: 180, c: '#da1c2d' },
          ].map((node, idx) => {
            const [x, y] = pt(node.v, node.a).split(',');
            return <circle key={idx} cx={x} cy={y} r="3.6" fill={node.c} stroke="#fff" strokeWidth="1.5" />;
          })}
          <text x={cx} y="12" textAnchor="middle" fontSize="9" fontWeight="700" fill="#008689">L1</text>
          <text x="134" y={cy + 3} textAnchor="middle" fontSize="9" fontWeight="700" fill="#10b981">L2</text>
          <text x={cx} y="126" textAnchor="middle" fontSize="9" fontWeight="700" fill="#f59e0b">L3</text>
          <text x="14" y={cy + 3} textAnchor="middle" fontSize="9" fontWeight="700" fill="#da1c2d">L4</text>
        </svg>

        <div className="flex-1 space-y-2 text-[11px]">
          {[
            { label: 'Nhận biết', tag: 'L1', value: remember, color: '#008689' },
            { label: 'Thông hiểu', tag: 'L2', value: understand, color: '#10b981' },
            { label: 'Vận dụng', tag: 'L3', value: apply, color: '#f59e0b' },
            { label: 'Phân tích', tag: 'L4', value: analyze, color: '#da1c2d' },
          ].map((row) => (
            <div key={row.tag} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-slate-600 font-medium truncate">
                <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: row.color }} />
                {row.label}
              </span>
              <span className="font-bold text-slate-800 tabular-nums shrink-0">{row.value}%</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

/**
 * Biểu đồ Kẹo Mút (Lollipop Stem-and-Dot Chart) — căn đều chiều cao theo không gian thẻ.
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
  const maxVal = Math.max(...data.map((d) => d.value), 1);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs flex flex-col justify-between h-full min-h-[244px]">
      <ChartCardHeader title={title} subtitle={subtitle} />

      {data.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex-1 flex flex-col justify-center space-y-3">
          {data.map((item) => {
            const pct = Math.max(8, Math.min(100, Math.round((item.value / maxVal) * 100)));
            return (
              <div key={item.id || item.label} className="flex items-center gap-3 text-[11px]">
                <span className="w-28 shrink-0 font-semibold text-slate-700 truncate" title={item.label}>
                  {item.label}
                </span>
                <div className="flex-1 flex items-center relative h-3">
                  <div className="w-full h-[2px] bg-slate-100 rounded-full" />
                  <div
                    className="absolute left-0 h-[3px] rounded-full transition-all duration-300"
                    style={{ width: `${pct}%`, backgroundColor: item.color }}
                  />
                  <span
                    className="absolute w-3 h-3 rounded-full border-2 border-white shadow-xs transition-all duration-300"
                    style={{
                      left: `calc(${pct}% - 6px)`,
                      backgroundColor: item.color,
                    }}
                  />
                </div>
                <span className="w-16 text-right font-bold text-slate-800 shrink-0 tabular-nums">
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
