import React, { useState } from 'react';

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

/**
 * Biểu đồ Donut SVG chuyên nghiệp (100% dữ liệu thật) kèm hover tương tác và chú thích tỷ lệ.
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
      const strokeDasharray = `${pct * circumference} ${circumference}`;
      const strokeDashoffset = -cumulativePct * circumference;
      cumulativePct += pct;
      return { ...d, idx, pct, strokeDasharray, strokeDashoffset };
    });

  const activeSeg = hoverIdx !== null ? segments.find((s) => s.idx === hoverIdx) : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="mb-3">
        <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>

      {total === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex items-center gap-4">
          <div className="relative w-28 h-28 shrink-0">
            <svg viewBox="0 0 112 112" className="w-full h-full -rotate-90">
              <circle cx="56" cy="56" r={radius} fill="none" stroke="#f1f5f9" strokeWidth="14" />
              {segments.map((seg) => (
                <circle
                  key={seg.label}
                  cx="56"
                  cy="56"
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth={hoverIdx === seg.idx ? '17' : '14'}
                  strokeDasharray={seg.strokeDasharray}
                  strokeDashoffset={seg.strokeDashoffset}
                  className="transition-all duration-200 cursor-pointer"
                  onMouseEnter={() => setHoverIdx(seg.idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                />
              ))}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
              <span className="text-sm font-black text-slate-800 leading-none">
                {activeSeg ? valueFormatter(activeSeg.value) : centerValue || valueFormatter(total)}
              </span>
              <span className="text-[9px] font-semibold text-slate-500 mt-1 truncate max-w-[74px]">
                {activeSeg ? `${Math.round(activeSeg.pct * 100)}%` : centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 min-w-0 space-y-1.5">
            {data.map((item, i) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              return (
                <div
                  key={item.label}
                  className={`flex items-center justify-between gap-2 text-[11px] px-1.5 py-0.5 rounded-md transition-colors ${
                    hoverIdx === i ? 'bg-slate-50' : ''
                  }`}
                  onMouseEnter={() => setHoverIdx(i)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} />
                    <span className="text-slate-700 font-medium truncate">{item.label}</span>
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
 * Biểu đồ Cột đứng SVG với lưới trục tung & nhãn số liệu trực tiếp.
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

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="mb-3">
        <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>

      {data.length === 0 || maxVal === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="flex items-end gap-2.5 h-32 pt-5 pb-1 border-b border-slate-100">
          {data.map((item) => {
            const heightPct = maxVal > 0 ? Math.max(6, Math.round((item.value / maxVal) * 100)) : 0;
            return (
              <div key={item.label} className="flex-1 min-w-0 h-full flex flex-col items-center justify-end group">
                <span className="text-[10px] font-bold text-slate-700 mb-1 tabular-nums">
                  {valueFormatter(item.value)}
                </span>
                <div className="w-full max-w-[34px] flex-1 flex items-end">
                  <div
                    className="w-full rounded-t-lg transition-all duration-300 group-hover:opacity-85"
                    style={{
                      height: `${heightPct}%`,
                      backgroundColor: item.color,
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
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="mb-3">
        <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>

      {data.length === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="space-y-2.5">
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
 * Biểu đồ Đường & Miền xu hướng theo thời gian (Area / Line Trend SVG).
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
  const w = 280;
  const h = 110;
  const padX = 14;
  const padY = 14;
  const allVals = points.flatMap((p) => [p.value, p.secondaryValue ?? 0]);
  const maxVal = Math.max(...allVals, 1);

  const buildPath = (vals: number[]) => {
    if (vals.length === 0) return { line: '', area: '', coords: [] as { x: number; y: number; v: number }[] };
    const stepX = vals.length > 1 ? (w - padX * 2) / (vals.length - 1) : 0;
    const coords = vals.map((v, i) => ({
      x: vals.length > 1 ? padX + i * stepX : w / 2,
      y: h - padY - (v / maxVal) * (h - padY * 2),
      v,
    }));
    const line = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
    const area =
      coords.length > 1
        ? `${line} L${coords[coords.length - 1].x.toFixed(1)},${(h - padY).toFixed(1)} L${coords[0].x.toFixed(1)},${(h - padY).toFixed(1)} Z`
        : '';
    return { line, area, coords };
  };

  const primary = buildPath(points.map((p) => p.value));
  const hasSecondary = Boolean(secondaryLabel) && points.some((p) => p.secondaryValue !== undefined);
  const secondary = hasSecondary ? buildPath(points.map((p) => p.secondaryValue ?? 0)) : null;
  const gradId = `areaGrad_${title.replace(/[^a-zA-Z0-9]/g, '')}`;

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="flex items-start justify-between gap-2 mb-2">
        <div>
          <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
          {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-2 text-[10px] font-semibold shrink-0">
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
      </div>

      {points.length === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div>
          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-28 overflow-visible">
            <defs>
              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity="0.28" />
                <stop offset="100%" stopColor={color} stopOpacity="0.02" />
              </linearGradient>
            </defs>
            {[0.25, 0.5, 0.75, 1].map((r) => (
              <line
                key={r}
                x1={padX}
                y1={h - padY - r * (h - padY * 2)}
                x2={w - padX}
                y2={h - padY - r * (h - padY * 2)}
                stroke="#f1f5f9"
                strokeWidth="1"
              />
            ))}
            {primary.area && <path d={primary.area} fill={`url(#${gradId})`} />}
            {primary.line && <path d={primary.line} fill="none" stroke={color} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />}
            {secondary?.line && (
              <path d={secondary.line} fill="none" stroke={secondaryColor} strokeWidth="2" strokeDasharray="4 3" strokeLinecap="round" />
            )}
            {primary.coords.map((c, idx) => (
              <circle key={idx} cx={c.x} cy={c.y} r="3.2" fill="#ffffff" stroke={color} strokeWidth="2">
                <title>{`${points[idx].label}: ${c.v.toLocaleString('vi-VN')}`}</title>
              </circle>
            ))}
          </svg>
          <div className="flex items-center justify-between text-[10px] text-slate-400 px-1 mt-0.5">
            <span>{points[0]?.label}</span>
            {points.length > 2 && <span>{points[Math.floor(points.length / 2)]?.label}</span>}
            {points.length > 1 && <span>{points[points.length - 1]?.label}</span>}
          </div>
        </div>
      )}
    </div>
  );
};
