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

/**
 * Biểu đồ Đồng hồ Bán Nguyệt (Semi-Circle Arc Gauge) — lý tưởng cho SLA, Tỷ lệ chuyển đổi, Sức khỏe tài khoản.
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
  const r = 46;
  const halfCirc = Math.PI * r;
  const dashOffset = halfCirc * (1 - clamped / 100);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="mb-2">
        <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>

      <div className="relative flex flex-col items-center justify-center my-1">
        <svg viewBox="0 0 120 68" className="w-40 h-24 overflow-visible">
          <path
            d="M 14 60 A 46 46 0 0 1 106 60"
            fill="none"
            stroke="#f1f5f9"
            strokeWidth="12"
            strokeLinecap="round"
          />
          <path
            d="M 14 60 A 46 46 0 0 1 106 60"
            fill="none"
            stroke={color}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={halfCirc}
            strokeDashoffset={dashOffset}
            className="transition-all duration-500"
          />
        </svg>
        <div className="absolute bottom-1 text-center">
          <div className="text-lg font-black text-slate-900 leading-none tabular-nums">{displayValue}</div>
          {displaySub && <div className="text-[10px] font-semibold text-slate-500 mt-1">{displaySub}</div>}
        </div>
      </div>

      {footerStats.length > 0 && (
        <div className="grid grid-cols-2 gap-2 pt-2.5 mt-2 border-t border-slate-100">
          {footerStats.map((st) => (
            <div key={st.label} className="text-center px-2 py-1 rounded-lg bg-slate-50">
              <div className={`text-xs font-extrabold tabular-nums ${st.tone || 'text-slate-800'}`}>{st.value}</div>
              <div className="text-[10px] text-slate-500 truncate">{st.label}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

/**
 * Biểu đồ Thanh Phân Tầng Tỷ Lệ (Proportional Stacked Segmented Bar) kèm thẻ thống kê nhỏ.
 */
export const StackedSegmentBarCard: React.FC<{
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
  const total = data.reduce((sum, d) => sum + Math.max(0, d.value), 0);

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="flex items-start justify-between gap-2 mb-3">
        <div>
          <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
          {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
        </div>
        <span className="px-2 py-0.5 rounded-full bg-slate-100 text-[11px] font-extrabold text-slate-700 tabular-nums shrink-0">
          {valueFormatter(total)}
        </span>
      </div>

      {total === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">{emptyText}</div>
      ) : (
        <div className="space-y-3">
          <div className="w-full h-4 rounded-full bg-slate-100 overflow-hidden flex gap-0.5 p-0.5">
            {data
              .filter((d) => d.value > 0)
              .map((item) => {
                const pct = (item.value / total) * 100;
                return (
                  <div
                    key={item.label}
                    className="h-full first:rounded-l-full last:rounded-r-full transition-all duration-300"
                    style={{ width: `${Math.max(4, pct)}%`, backgroundColor: item.color }}
                    title={`${item.label}: ${valueFormatter(item.value)} (${Math.round(pct)}%)`}
                  />
                );
              })}
          </div>

          <div className="grid grid-cols-2 gap-2">
            {data.map((item) => {
              const pct = total > 0 ? Math.round((Math.max(0, item.value) / total) * 100) : 0;
              return (
                <div
                  key={item.label}
                  className="flex items-center justify-between gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-50/80 border border-slate-100 text-[11px]"
                >
                  <span className="flex items-center gap-1.5 min-w-0">
                    <span className="w-2.5 h-2.5 rounded-sm shrink-0" style={{ backgroundColor: item.color }} />
                    <span className="font-semibold text-slate-700 truncate">{item.label}</span>
                  </span>
                  <span className="font-extrabold text-slate-800 shrink-0 tabular-nums">
                    {valueFormatter(item.value)} <span className="text-[9px] text-slate-400">({pct}%)</span>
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
 * Biểu đồ Mạng Nhện / Radar 4 Trục (Bloom Taxonomy L1–L4).
 */
export const RadarBloomCard: React.FC<{
  title: string;
  subtitle?: string;
  remember: number;
  understand: number;
  apply: number;
  analyze: number;
}> = ({ title, subtitle, remember, understand, apply, analyze }) => {
  const cx = 70;
  const cy = 62;
  const maxR = 44;
  const vals = [remember, understand, apply, analyze];
  const peak = Math.max(...vals, 25);

  const pt = (val: number, angleDeg: number) => {
    const rad = (angleDeg * Math.PI) / 180;
    const dist = (Math.max(0, val) / peak) * maxR;
    return `${(cx + dist * Math.cos(rad)).toFixed(1)},${(cy + dist * Math.sin(rad)).toFixed(1)}`;
  };

  const polyPoints = [pt(remember, -90), pt(understand, 0), pt(apply, 90), pt(analyze, 180)].join(' ');

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-2xs flex flex-col justify-between">
      <div className="mb-2">
        <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">{title}</h4>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>

      <div className="flex items-center gap-3">
        <svg viewBox="0 0 140 124" className="w-32 h-28 shrink-0">
          {[0.33, 0.66, 1].map((scale) => {
            const r = maxR * scale;
            return (
              <polygon
                key={scale}
                points={`${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`}
                fill="none"
                stroke="#e2e8f0"
                strokeWidth="1"
              />
            );
          })}
          <line x1={cx} y1={cy - maxR} x2={cx} y2={cy + maxR} stroke="#e2e8f0" strokeWidth="1" />
          <line x1={cx - maxR} y1={cy} x2={cx + maxR} y2={cy} stroke="#e2e8f0" strokeWidth="1" />
          <polygon points={polyPoints} fill="#008689" fillOpacity="0.22" stroke="#008689" strokeWidth="2.2" />
          {[
            { v: remember, a: -90, c: '#008689' },
            { v: understand, a: 0, c: '#10b981' },
            { v: apply, a: 90, c: '#f59e0b' },
            { v: analyze, a: 180, c: '#da1c2d' },
          ].map((node, idx) => {
            const [x, y] = pt(node.v, node.a).split(',');
            return <circle key={idx} cx={x} cy={y} r="3.5" fill={node.c} stroke="#fff" strokeWidth="1.5" />;
          })}
          <text x={cx} y="11" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#008689">L1</text>
          <text x="126" y={cy + 3} textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#10b981">L2</text>
          <text x={cx} y="120" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#f59e0b">L3</text>
          <text x="14" y={cy + 3} textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#da1c2d">L4</text>
        </svg>

        <div className="flex-1 space-y-1.5 text-[11px]">
          {[
            { label: 'L1 Nhận biết', value: remember, color: '#008689' },
            { label: 'L2 Thông hiểu', value: understand, color: '#10b981' },
            { label: 'L3 Vận dụng', value: apply, color: '#f59e0b' },
            { label: 'L4 Phân tích', value: analyze, color: '#da1c2d' },
          ].map((row) => (
            <div key={row.label} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-slate-600 font-medium">
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: row.color }} />
                {row.label}
              </span>
              <span className="font-extrabold text-slate-800 tabular-nums">{row.value}%</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

/**
 * Biểu đồ Kẹo Mút (Lollipop Stem-and-Dot Chart) — phong cách hiện đại, sắc nét cho xếp hạng danh mục/môn học.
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
            const pct = Math.max(8, Math.min(100, Math.round((item.value / maxVal) * 100)));
            return (
              <div key={item.id || item.label} className="flex items-center gap-2.5 text-[11px]">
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
                <span className="w-16 text-right font-extrabold text-slate-800 shrink-0 tabular-nums">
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
