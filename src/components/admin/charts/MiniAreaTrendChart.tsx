import React, { useId, useState } from 'react';
import { Y_AXIS_RATIOS, computeNiceYAxisMax, formatYAxisTick } from '../chartAxisUtils';
import { ChartCardHeader, TrendPoint, fmtCompact } from './miniChartTypes';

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
    <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between h-full min-h-[224px]">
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
