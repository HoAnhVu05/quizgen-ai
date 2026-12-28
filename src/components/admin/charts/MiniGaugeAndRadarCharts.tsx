import React, { useState } from 'react';
import { ChartCardHeader, ChartSlice, fmtCompact } from './miniChartTypes';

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
      className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]"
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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
                    className={`absolute w-3.5 h-3.5 rounded-full border-2 border-white shadow-sm transition-all duration-300 ${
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
