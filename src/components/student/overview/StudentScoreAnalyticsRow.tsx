import React from 'react';
import { TrendingUp } from 'lucide-react';
import { SemiGaugeCard } from '../../admin/AdminMiniCharts';
import {
  SCORE_CHART_GEOMETRY,
  type ScorePointItem,
  type WeeklyBarItem,
} from './studentOverviewMetrics';

interface StudentScoreAnalyticsRowProps {
  uid: string;
  scoreHoverIdx: number | null;
  setScoreHoverIdx: (idx: number | null) => void;
  scorePoints: ScorePointItem[];
  splinePath: string;
  areaPath: string;
  plotW: number;
  plotH: number;
  baseY: number;
  passRatePct: number;
  passCount: number;
  scoredAttemptsCount: number;
  avgScore: string;
  highestScore: string;
  weeklyBars: WeeklyBarItem[];
  weekTotal: number;
  accuracyPct: number;
  totalCorrect: number;
  totalQs: number;
  practiceCount: number;
  mockCount: number;
}

export const StudentScoreAnalyticsRow: React.FC<StudentScoreAnalyticsRowProps> = ({
  uid,
  scoreHoverIdx,
  setScoreHoverIdx,
  scorePoints,
  splinePath,
  areaPath,
  plotW,
  plotH,
  baseY,
  passRatePct,
  passCount,
  scoredAttemptsCount,
  avgScore,
  highestScore,
  weeklyBars,
  weekTotal,
  accuracyPct,
  totalCorrect,
  totalQs,
  practiceCount,
  mockCount,
}) => {
  const { chartW, chartH, padL, padR, padT } = SCORE_CHART_GEOMETRY;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
      {/* Left (6/12): Full-card 10-Point Hatched Column + Spline Score Chart */}
      <div className="lg:col-span-6 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between min-h-[280px]">
        <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
          <div>
            <h4 className="text-[13px] font-extrabold text-slate-900 flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-[#008689]" />
              <span>Biểu Đồ Điểm Số &amp; Phong Độ Gần Đây (Thang 10)</span>
            </h4>
            <p className="text-[11px] text-slate-400 mt-0.5">
              {scoreHoverIdx !== null && scorePoints[scoreHoverIdx]
                ? `${scorePoints[scoreHoverIdx].title}: ${scorePoints[scoreHoverIdx].score} đ (${scorePoints[scoreHoverIdx].correctCount}/${scorePoints[scoreHoverIdx].totalQuestions} câu đúng)`
                : 'Đưa chuột vào từng cột bài làm để xem điểm số và số câu đúng chi tiết'}
            </p>
          </div>
          <div className="flex items-center gap-3 text-[10px] font-bold">
            <span className="inline-flex items-center gap-1 text-[#008689]">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#008689]" />
              Điểm bài làm
            </span>
            <span className="inline-flex items-center gap-1 text-amber-600">
              <span className="w-3 h-0 border-t-2 border-dashed border-amber-500" />
              Ngưỡng đạt 5.0đ
            </span>
          </div>
        </div>

        {scorePoints.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center rounded-xl bg-slate-50/70 border border-dashed border-slate-200 py-10 text-center px-4">
            <TrendingUp className="w-7 h-7 text-slate-300 mb-2" />
            <div className="text-xs font-bold text-slate-600">Chưa có dữ liệu điểm để vẽ biểu đồ</div>
            <div className="text-[11px] text-slate-400 mt-0.5">
              Hãy hoàn thành bài ôn tập hoặc thi thử đầu tiên bên dưới để theo dõi phong độ học tập.
            </div>
          </div>
        ) : (
          <div className="flex-1 w-full flex items-stretch">
            <svg viewBox={`0 0 ${chartW} ${chartH}`} className="w-full h-56 overflow-visible">
              <defs>
                <pattern id={`stuHatch_${uid}`} width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                  <line x1="0" y1="0" x2="0" y2="6" stroke="#ffffff" strokeWidth="2.2" strokeOpacity="0.28" />
                </pattern>
                <linearGradient id={`stuArea_${uid}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#008689" stopOpacity="0.22" />
                  <stop offset="100%" stopColor="#008689" stopOpacity="0.01" />
                </linearGradient>
                <linearGradient id={`stuBarPass_${uid}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#008689" stopOpacity="1" />
                  <stop offset="100%" stopColor="#14b8a6" stopOpacity="0.45" />
                </linearGradient>
                <linearGradient id={`stuBarWarn_${uid}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#f59e0b" stopOpacity="1" />
                  <stop offset="100%" stopColor="#fbbf24" stopOpacity="0.45" />
                </linearGradient>
              </defs>

              {[0, 2.5, 5, 7.5, 10].map((val) => {
                const gy = baseY - (val / 10) * plotH;
                const isPassLine = val === 5;
                return (
                  <g key={val}>
                    <line
                      x1={padL}
                      y1={gy}
                      x2={chartW - padR}
                      y2={gy}
                      stroke={isPassLine ? '#f59e0b' : val === 0 ? '#cbd5e1' : '#f1f5f9'}
                      strokeDasharray={isPassLine ? '5 4' : val === 0 ? undefined : '3 3'}
                      strokeWidth={isPassLine ? '1.3' : '1'}
                      strokeOpacity={isPassLine ? 0.65 : 1}
                    />
                    <text
                      x={padL - 8}
                      y={gy}
                      textAnchor="end"
                      dominantBaseline="middle"
                      fontSize="10"
                      fontWeight="700"
                      fill={isPassLine ? '#d97706' : '#64748b'}
                    >
                      {val}
                    </text>
                  </g>
                );
              })}

              {areaPath && <path d={areaPath} fill={`url(#stuArea_${uid})`} />}

              {scorePoints.map((pt) => {
                const isHovered = scoreHoverIdx === pt.idx;
                const isDimmed = scoreHoverIdx !== null && !isHovered;
                const slotW = plotW / Math.max(scorePoints.length, 1);
                const barW = Math.min(44, Math.max(20, slotW * 0.45));
                const barH = Math.max(6, baseY - pt.y);
                const isPass = pt.score >= 5;
                const badgeColor = isPass ? '#008689' : '#d97706';

                return (
                  <g
                    key={pt.idx}
                    onMouseEnter={() => setScoreHoverIdx(pt.idx)}
                    onMouseLeave={() => setScoreHoverIdx(null)}
                    style={{ opacity: isDimmed ? 0.45 : 1 }}
                    className="transition-opacity duration-200"
                  >
                    {isHovered && (
                      <line x1={pt.x} y1={padT} x2={pt.x} y2={baseY} stroke={badgeColor} strokeOpacity="0.35" strokeWidth="1.2" strokeDasharray="3 3" />
                    )}
                    <rect
                      x={pt.x - barW / 2}
                      y={pt.y}
                      width={barW}
                      height={barH}
                      rx="8"
                      fill={`url(#${isPass ? `stuBarPass_${uid}` : `stuBarWarn_${uid}`})`}
                      style={{
                        transformOrigin: `${pt.x}px ${baseY}px`,
                        transform: isHovered ? 'scaleY(1.03) scaleX(1.06)' : 'scale(1)',
                        filter: isHovered ? `drop-shadow(0 6px 12px ${badgeColor}44)` : 'none',
                      }}
                      className="transition-all duration-200"
                    />
                    <rect x={pt.x - barW / 2} y={pt.y} width={barW} height={barH} rx="8" fill={`url(#stuHatch_${uid})`} className="pointer-events-none" />

                    <g transform={`translate(${pt.x - 20}, ${Math.max(2, pt.y - 23)})`} className="pointer-events-none">
                      <rect width="40" height="17" rx="8.5" fill={isHovered ? badgeColor : '#f8fafc'} stroke={isHovered ? badgeColor : '#e2e8f0'} strokeWidth="1" />
                      <text x="20" y="11.5" textAnchor="middle" fontSize="9" fontWeight="800" fill={isHovered ? '#ffffff' : '#0f172a'}>
                        {pt.score.toFixed(1)}đ
                      </text>
                    </g>

                    <text x={pt.x} y={chartH - 8} textAnchor="middle" fontSize="10" fontWeight={isHovered ? '800' : '600'} fill={isHovered ? '#0f172a' : '#64748b'}>
                      {pt.shortLabel}
                    </text>

                    <rect x={pt.x - slotW / 2} y={padT} width={slotW} height={plotH} fill="transparent" />
                  </g>
                );
              })}

              {splinePath && (
                <path d={splinePath} fill="none" stroke="#0f172a" strokeOpacity="0.25" strokeWidth="2" strokeLinecap="round" className="pointer-events-none" />
              )}
              {scorePoints.map((pt) => {
                const isHovered = scoreHoverIdx === pt.idx;
                const dotColor = pt.score >= 5 ? '#008689' : '#f59e0b';
                return (
                  <circle
                    key={`dot-${pt.idx}`}
                    cx={pt.x}
                    cy={pt.y}
                    r={isHovered ? 5 : 3}
                    fill="#ffffff"
                    stroke={dotColor}
                    strokeWidth={isHovered ? 2.6 : 2}
                    className="pointer-events-none transition-all duration-150"
                  />
                );
              })}
            </svg>
          </div>
        )}
      </div>

      {/* Middle (3/12): Segmented Radial Gauge */}
      <div className="lg:col-span-3 h-full">
        <SemiGaugeCard
          title="Tỷ Lệ Đạt Chuẩn (≥ 5.0 đ)"
          subtitle="Tính trên các bài đã mở điểm"
          percent={passRatePct}
          displayValue={`${passRatePct}%`}
          displaySub={`${passCount}/${scoredAttemptsCount} bài đạt`}
          color="#10b981"
          footerStats={[
            { label: 'Điểm TB', value: avgScore, tone: 'text-[#008689]' },
            { label: 'Cao nhất', value: highestScore, tone: 'text-emerald-600' },
          ]}
        />
      </div>

      {/* Right (3/12): 7-Day Activity Pulse + Accuracy & Mode Breakdown */}
      <div className="lg:col-span-3 bg-white border border-slate-200/80 rounded-2xl p-4 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between min-h-[280px]">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h4 className="text-[13px] font-extrabold text-slate-900 tracking-tight">Nhịp Độ 7 Ngày Qua</h4>
            <p className="text-[11px] text-slate-400 mt-0.5">Số lượt nộp bài theo ngày</p>
          </div>
          <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[10px] font-extrabold text-[#008689] border border-teal-200/70 tabular-nums">
            {weekTotal} lượt
          </span>
        </div>

        <div className="flex items-end justify-between gap-1.5 h-24 px-1 pt-3">
          {weeklyBars.map((d) => {
            const maxDay = Math.max(...weeklyBars.map((x) => x.count), 1);
            const hPct = d.count > 0 ? Math.max(22, Math.round((d.count / maxDay) * 100)) : 10;
            return (
              <div key={d.key} className="flex-1 flex flex-col items-center gap-1 group h-full justify-end">
                <span className="text-[9px] font-extrabold text-slate-600 opacity-0 group-hover:opacity-100 transition-opacity tabular-nums">
                  {d.count}
                </span>
                <div className="w-full flex-1 flex items-end justify-center">
                  <div
                    className="w-full max-w-[20px] rounded-t-md transition-all duration-300 group-hover:brightness-110"
                    style={{
                      height: `${hPct}%`,
                      backgroundImage:
                        d.count > 0
                          ? 'repeating-linear-gradient(-45deg, rgba(255,255,255,0.25) 0px, rgba(255,255,255,0.25) 3px, transparent 3px, transparent 6px), linear-gradient(180deg, #008689 0%, #14b8a6 100%)'
                          : 'linear-gradient(180deg, #e2e8f0 0%, #f1f5f9 100%)',
                    }}
                    title={`${d.label}: ${d.count} bài`}
                  />
                </div>
                <span className="text-[9px] font-semibold text-slate-400">{d.label}</span>
              </div>
            );
          })}
        </div>

        <div className="space-y-2.5 pt-3 border-t border-slate-100">
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-bold text-slate-700">Độ chính xác câu hỏi</span>
              <span className="font-extrabold text-[#008689] tabular-nums">
                {accuracyPct}% ({totalCorrect}/{totalQs})
              </span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{
                  width: `${Math.max(accuracyPct, totalQs > 0 ? 6 : 0)}%`,
                  backgroundImage:
                    'repeating-linear-gradient(-45deg, rgba(255,255,255,0.24) 0px, rgba(255,255,255,0.24) 4px, transparent 4px, transparent 8px), linear-gradient(90deg, #0ea5e9 0%, #008689 100%)',
                }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 text-[10.5px]">
            <div className="px-2.5 py-1.5 rounded-xl bg-teal-50/70 border border-teal-100 flex items-center justify-between">
              <span className="text-slate-600 font-semibold">Ôn tập</span>
              <strong className="text-[#008689] font-extrabold tabular-nums">{practiceCount}</strong>
            </div>
            <div className="px-2.5 py-1.5 rounded-xl bg-rose-50/70 border border-rose-100 flex items-center justify-between">
              <span className="text-slate-600 font-semibold">Thi thử</span>
              <strong className="text-rose-700 font-extrabold tabular-nums">{mockCount}</strong>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
