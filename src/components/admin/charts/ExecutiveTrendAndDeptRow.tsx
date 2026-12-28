import React, { useState } from 'react';
import { Building2, TrendingUp } from 'lucide-react';
import { Y_AXIS_RATIOS, computeNiceYAxisMax, formatYAxisTick } from '../chartAxisUtils';
import { DashboardChartsData, PLAN_COLORS, PLAN_LABELS } from './executiveChartTypes';

interface ExecutiveTrendAndDeptRowProps {
  chartsData: DashboardChartsData;
}

export const ExecutiveTrendAndDeptRow: React.FC<ExecutiveTrendAndDeptRowProps> = ({
  chartsData,
}) => {
  const [trendMetric, setTrendMetric] = useState<'totalActions' | 'questions' | 'aiJobs' | 'revenueVnd'>('totalActions');
  const [trendHoverIdx, setTrendHoverIdx] = useState<number | null>(null);

  const series = chartsData.dailySeries || [];
  const values = series.map((d) => Number(d[trendMetric] || 0));
  const rawMaxVal = Math.max(0, ...values);
  const maxVal = computeNiceYAxisMax(rawMaxVal);

  const w = 760;
  const h = 380;
  const padLeft = 28;
  const padRight = 10;
  const padTop = 8;
  const padBottom = 20;
  const plotW = w - padLeft - padRight;
  const plotH = h - padTop - padBottom;
  const baselineY = h - padBottom;
  const stepX = series.length > 1 ? plotW / (series.length - 1) : 0;
  const points = series.map((d, i) => {
    const x = series.length > 1 ? padLeft + i * stepX : padLeft + plotW / 2;
    const v = Number(d[trendMetric] || 0);
    const y = baselineY - (v / maxVal) * plotH;
    return { x, y, v, label: d.label };
  });
  const linePath = points.map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const areaPath =
    points.length > 0
      ? `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${baselineY} L ${points[0].x.toFixed(1)} ${baselineY} Z`
      : '';

  const deptList = chartsData.departmentBreakdown || [];
  const maxDeptUsers = Math.max(1, ...deptList.map((d) => d.users));
  const maxDeptDocs = Math.max(1, ...deptList.map((d) => d.documents));
  const maxDeptExams = Math.max(1, ...deptList.map((d) => d.exams));
  const planEntries = Object.entries(chartsData.planBreakdown || {});
  const totalPlanUsers = Math.max(1, planEntries.reduce((acc, [, v]) => acc + v, 0));
  const planConcentrations =
    chartsData.planConcentrations && chartsData.planConcentrations.length > 0
      ? chartsData.planConcentrations
      : planEntries.map(([tier, total]) => ({
          tier,
          total,
          percent: Math.round((total / totalPlanUsers) * 1000) / 10,
          topDepartment: 'Toàn hệ thống',
          topDepartmentCount: total,
          byDepartment: [],
        }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
      <div className="lg:col-span-2 bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-[#008689]" />
              <span>Biểu đồ Xu hướng Hoạt động Hệ thống ({chartsData.range})</span>
            </h3>
            <p className="text-[11px] text-slate-500">Tổng lượt tương tác, sinh câu hỏi, tác vụ AI và doanh thu</p>
          </div>
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl">
            {[
              { id: 'totalActions' as const, label: 'Tổng hoạt động', testId: 'admin-charts-metric-actions-btn' },
              { id: 'questions' as const, label: 'Câu hỏi', testId: 'admin-charts-metric-questions-btn' },
              { id: 'aiJobs' as const, label: 'Tác vụ AI', testId: 'admin-charts-metric-tokens-btn' },
              { id: 'revenueVnd' as const, label: 'Doanh thu', testId: 'admin-charts-metric-revenue-btn' },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                data-testid={m.testId}
                onClick={() => setTrendMetric(m.id)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  trendMetric === m.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <div className="w-full flex-1 flex items-stretch">
          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto overflow-visible" aria-label={`Biểu đồ xu hướng ${chartsData.range}`}>
            <defs>
              <linearGradient id="adminTrendGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#008689" stopOpacity="0.28" />
                <stop offset="100%" stopColor="#008689" stopOpacity="0.02" />
              </linearGradient>
            </defs>
            {Y_AXIS_RATIOS.map((ratio) => {
              const gy = baselineY - ratio * plotH;
              const tickVal = Math.round(ratio * maxVal);
              return (
                <g key={ratio}>
                  <line
                    x1={padLeft}
                    y1={gy}
                    x2={w - padRight}
                    y2={gy}
                    stroke={ratio === 0 ? '#cbd5e1' : '#e2e8f0'}
                    strokeDasharray={ratio === 0 ? undefined : '3 3'}
                    strokeWidth="1"
                  />
                  <line x1={padLeft - 4} y1={gy} x2={padLeft} y2={gy} stroke="#94a3b8" strokeWidth="1" />
                  <text
                    x={padLeft - 8}
                    y={gy}
                    textAnchor="end"
                    dominantBaseline="middle"
                    fill="#64748b"
                    fontSize="11"
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                    fontWeight="600"
                  >
                    {formatYAxisTick(tickVal)}
                  </text>
                </g>
              );
            })}
            <line x1={padLeft} y1={padTop} x2={padLeft} y2={baselineY} stroke="#cbd5e1" strokeWidth="1.2" />
            {trendHoverIdx !== null && points[trendHoverIdx] && (
              <line
                x1={points[trendHoverIdx].x}
                y1={padTop}
                x2={points[trendHoverIdx].x}
                y2={baselineY}
                stroke="#008689"
                strokeOpacity="0.4"
                strokeWidth="1.3"
                strokeDasharray="3 3"
              />
            )}
            {areaPath && <path d={areaPath} fill="url(#adminTrendGrad)" />}
            {linePath && (
              <path
                d={linePath}
                fill="none"
                stroke="#008689"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{ filter: trendHoverIdx !== null ? 'drop-shadow(0 2px 6px rgba(0,134,137,0.32))' : 'none' }}
              />
            )}
            {points.map((p, i) => {
              const isHovered = trendHoverIdx === i;
              return (
                <g
                  key={i}
                  onMouseEnter={() => setTrendHoverIdx(i)}
                  onMouseLeave={() => setTrendHoverIdx(null)}
                >
                  {isHovered && (
                    <circle cx={p.x} cy={p.y} r="10" fill="#008689" fillOpacity="0.18" className="transition-all duration-150" />
                  )}
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={isHovered ? '5.5' : '3.5'}
                    fill="#ffffff"
                    stroke="#008689"
                    strokeWidth={isHovered ? '2.6' : '2'}
                    className="transition-all duration-150"
                  />
                  <rect x={p.x - 14} y={padTop} width="28" height={plotH} fill="transparent" />
                </g>
              );
            })}
            {trendHoverIdx !== null && points[trendHoverIdx] && (() => {
              const hp = points[trendHoverIdx];
              const tx = Math.min(w - 118, Math.max(padLeft + 4, hp.x - 56));
              const ty = Math.max(4, hp.y - 34);
              return (
                <g transform={`translate(${tx}, ${ty})`} className="pointer-events-none">
                  <rect width="112" height="24" rx="7" fill="#0f172a" fillOpacity="0.93" />
                  <text x="56" y="15.5" textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="700">
                    {`${hp.label}: ${hp.v.toLocaleString('vi-VN')}`}
                  </text>
                </g>
              );
            })()}
            {points.map((p, idx) => {
              const showTick =
                points.length <= 12 ||
                idx % Math.ceil(points.length / 7) === 0 ||
                idx === points.length - 1;
              if (!showTick) return null;
              return (
                <text
                  key={`${p.label}-${idx}`}
                  x={p.x}
                  y={h - 6}
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="10.5"
                  fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                >
                  {p.label}
                </text>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Separated Department Metrics + Plan Concentration by Department */}
      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between gap-3.5">
        <div>
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <Building2 className="w-4 h-4 text-sky-600" />
            <span>Phân bổ Khoa / Đơn vị &amp; Gói cước</span>
          </h3>
          <p className="text-[11px] text-slate-500">Tách riêng từng chỉ số và mức độ tập trung gói theo khoa</p>
          <div className="flex flex-wrap items-center gap-2.5 mt-2 text-[10px] font-semibold text-slate-600">
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-sky-500" />
              Nhân sự (TK)
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-emerald-500" />
              Giáo trình (TL)
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-amber-500" />
              Đề thi (Đề)
            </span>
          </div>
        </div>

        <div className="space-y-2.5 max-h-52 overflow-y-auto pr-1">
          {deptList.map((d) => {
            const userPct = d.users > 0 ? Math.max(8, Math.round((d.users / maxDeptUsers) * 100)) : 0;
            const docPct = d.documents > 0 ? Math.max(8, Math.round((d.documents / maxDeptDocs) * 100)) : 0;
            const examPct = d.exams > 0 ? Math.max(8, Math.round((d.exams / maxDeptExams) * 100)) : 0;
            const deptPlans = Object.entries(d.plans || {}).sort((a, b) => b[1] - a[1]);
            return (
              <div key={d.department} className="p-2.5 rounded-xl bg-slate-50/70 border border-slate-100 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[11px] font-bold text-slate-800 leading-snug">{d.department}</span>
                  <div className="flex flex-wrap justify-end gap-1 shrink-0">
                    {deptPlans.map(([tier, cnt]) => (
                      <span
                        key={tier}
                        className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[9px] font-bold text-slate-700"
                        title={`${PLAN_LABELS[tier] || tier}: ${cnt} tài khoản`}
                      >
                        {PLAN_LABELS[tier] || tier}: {cnt}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="grid grid-cols-[54px_1fr_34px] items-center gap-1.5 text-[10px]">
                    <span className="text-slate-500">Nhân sự</span>
                    <div className="h-1.5 bg-slate-200/70 rounded-full overflow-hidden">
                      <div className="h-full bg-sky-500 rounded-full" style={{ width: `${userPct}%` }} />
                    </div>
                    <span className="font-mono font-bold text-slate-700 text-right">{d.users}</span>
                  </div>
                  <div className="grid grid-cols-[54px_1fr_34px] items-center gap-1.5 text-[10px]">
                    <span className="text-slate-500">Giáo trình</span>
                    <div className="h-1.5 bg-slate-200/70 rounded-full overflow-hidden">
                      <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${docPct}%` }} />
                    </div>
                    <span className="font-mono font-bold text-slate-700 text-right">{d.documents}</span>
                  </div>
                  <div className="grid grid-cols-[54px_1fr_34px] items-center gap-1.5 text-[10px]">
                    <span className="text-slate-500">Đề thi</span>
                    <div className="h-1.5 bg-slate-200/70 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-500 rounded-full" style={{ width: `${examPct}%` }} />
                    </div>
                    <span className="font-mono font-bold text-slate-700 text-right">{d.exams}</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="pt-2.5 border-t border-slate-100 space-y-2">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Gói dịch vụ tập trung theo Khoa / Đơn vị
          </span>
          <div className="space-y-1.5 max-h-36 overflow-y-auto pr-1">
            {planConcentrations.map((pc) => {
              const barColor = PLAN_COLORS[pc.tier] || '#008689';
              const deptSummary = pc.byDepartment
                .slice(0, 3)
                .map((bd) => `${bd.department} (${bd.count})`)
                .join(' • ');
              return (
                <div key={pc.tier} className="p-2 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1">
                  <div className="flex items-center justify-between text-[11px] gap-2">
                    <span className="font-bold text-slate-800 flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: barColor }} />
                      <span>{PLAN_LABELS[pc.tier] || pc.tier}</span>
                    </span>
                    <span className="font-mono font-bold text-[#008689] shrink-0">
                      {pc.total} TK ({pc.percent}%)
                    </span>
                  </div>
                  <div className="h-1.5 bg-slate-200/70 rounded-full overflow-hidden">
                    <div className="h-full rounded-full" style={{ width: `${Math.max(4, Math.round(pc.percent))}%`, backgroundColor: barColor }} />
                  </div>
                  <p className="text-[10px] text-slate-500 leading-snug">
                    {pc.byDepartment.length > 0 ? `Tập trung: ${deptSummary}` : `Đơn vị: ${pc.topDepartment}`}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
