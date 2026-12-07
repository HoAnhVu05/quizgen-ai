import React, { useState } from 'react';
import {
  TrendingUp,
  Filter,
  Flame,
  Trophy,
  History,
  BarChart3,
  Eye,
  BookOpen,
  Building2,
  Activity,
  FileText,
  Layers,
  Cpu,
  Sparkles,
  MessageSquare,
  KeyRound,
} from 'lucide-react';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { UserAvatar } from '../common/UserAvatar';
import { Y_AXIS_RATIOS, computeNiceYAxisMax, formatYAxisTick } from './chartAxisUtils';

export interface DashboardChartsData {
  range: string;
  department: string;
  departmentsList: string[];
  dailySeries: Array<{
    date: string;
    label: string;
    totalActions: number;
    aiTokens: number;
    aiJobs: number;
    questions: number;
    exams: number;
    documents: number;
    revenueVnd: number;
  }>;
  funnel: Array<{ stage: string; count: number; unit: string }>;
  heatmap: {
    days: string[];
    matrix: number[][];
    peakDay: string;
    peakHour: number;
    peakActivityCount: number;
  };
  topUsers: Array<{
    userId: string;
    email: string;
    fullName: string;
    department: string;
    planTier: string;
    avatarUrl?: string | null;
    documents: number;
    questions: number;
    exams: number;
    aiTokens: number;
    sessions?: number;
    score: number;
  }>;
  topTextbooks?: Array<{
    id: string;
    name: string;
    pages: number;
    chapters: number;
    usage: number;
    status: string;
  }>;
  departmentBreakdown?: Array<{
    department: string;
    users: number;
    documents: number;
    exams: number;
  }>;
  planBreakdown?: Record<string, number>;
  bloomCounts: Record<string, number>;
  questionTypes: Record<string, number>;
  interactionSummary: Record<string, number>;
  recentAuditChanges: Array<{
    id: string;
    timestamp: string;
    actor: string;
    action: string;
    detail: string;
    severity: string;
  }>;
}

export interface AdminExecutiveChartsProps {
  chartsData: DashboardChartsData | null;
  onInspectUserEmailOrId?: (userIdOrEmail: string) => void;
  onNavigateTab?: (tab: string) => void;
}

export const AdminExecutiveCharts: React.FC<AdminExecutiveChartsProps> = ({
  chartsData,
  onInspectUserEmailOrId,
  onNavigateTab,
}) => {
  const [trendMetric, setTrendMetric] = useState<'totalActions' | 'questions' | 'aiJobs' | 'revenueVnd'>('totalActions');
  const [hoveredHeat, setHoveredHeat] = useState<{ day: string; hour: number; count: number } | null>(null);

  if (!chartsData) return null;

  const s = chartsData.interactionSummary || {};
  const series = chartsData.dailySeries || [];
  const values = series.map((d) => Number(d[trendMetric] || 0));
  const rawMaxVal = Math.max(0, ...values);
  const maxVal = computeNiceYAxisMax(rawMaxVal);

  const w = 560;
  const h = 186;
  const padLeft = 52;
  const padRight = 14;
  const padTop = 14;
  const padBottom = 16;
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

  const funnelMax = Math.max(1, ...(chartsData.funnel || []).map((f) => f.count));
  const heatMatrix = chartsData.heatmap?.matrix || [];
  const heatMax = Math.max(1, ...heatMatrix.flat());
  const bloomEntries = Object.entries(chartsData.bloomCounts || {});
  const bloomTotal = Math.max(1, bloomEntries.reduce((acc, [, v]) => acc + v, 0));

  const deptList = chartsData.departmentBreakdown || [];
  const maxDeptScore = Math.max(1, ...deptList.map((d) => d.users + d.documents + d.exams));
  const planEntries = Object.entries(chartsData.planBreakdown || {});
  const totalPlanUsers = Math.max(1, planEntries.reduce((acc, [, v]) => acc + v, 0));

  const telemetryTiles = [
    {
      label: 'Giáo trình PDF/DOCX',
      val: s.totalDocuments ?? 0,
      sub: `${(s.totalPages ?? 0).toLocaleString('vi-VN')} trang`,
      icon: BookOpen,
      color: 'text-sky-600 bg-sky-50',
      targetTab: 'library',
      testId: 'admin-telemetry-tile-docs-btn',
      hint: 'Mở Thư viện Giáo trình',
    },
    {
      label: 'Chunks & Vectors RAG',
      val: s.totalChunks ?? 0,
      sub: `${(s.totalVectors ?? 0).toLocaleString('vi-VN')} vectors`,
      icon: Layers,
      color: 'text-teal-700 bg-teal-50',
      targetTab: 'library',
      testId: 'admin-telemetry-tile-rag-btn',
      hint: 'Mở Thư viện Giáo trình & Kho Vector RAG',
    },
    {
      label: 'Tác vụ Sinh AI',
      val: s.totalAiJobs ?? 0,
      sub: `${s.totalCopilotMsgs ?? 0} chat Copilot`,
      icon: Cpu,
      color: 'text-indigo-600 bg-indigo-50',
      targetTab: 'tokens',
      testId: 'admin-telemetry-tile-ai-btn',
      hint: 'Mở Quản lý Token & Hoạt động AI',
    },
    {
      label: 'Câu hỏi & Bộ đề',
      val: s.totalQuestions ?? 0,
      sub: `${s.totalExams ?? 0} đề • ${s.totalVariants ?? 0} mã đề`,
      icon: Sparkles,
      color: 'text-amber-600 bg-amber-50',
      targetTab: 'exams',
      testId: 'admin-telemetry-tile-exams-btn',
      hint: 'Mở Quản lý Đề thi & Kiểm duyệt',
    },
    {
      label: 'Diễn đàn & Q-Group',
      val: s.forumPostsCount ?? 0,
      sub: `${s.qgroupsCount ?? 0} nhóm • ${s.qgroupMessagesCount ?? 0} tin`,
      icon: MessageSquare,
      color: 'text-purple-600 bg-purple-50',
      targetTab: 'community',
      testId: 'admin-telemetry-tile-community-btn',
      hint: 'Mở Quản lý Diễn đàn & Q-Group',
    },
    {
      label: 'Phiên & Hỗ trợ CSAT',
      val: s.activeSessions ?? 0,
      sub: `${s.totalTickets ?? 0} ticket (${(s.feedbacksCount ?? 0) > 0 ? `${s.avgCsatStars}★` : 'chưa đánh giá'})`,
      icon: KeyRound,
      color: 'text-emerald-700 bg-emerald-50',
      targetTab: 'support',
      testId: 'admin-telemetry-tile-support-btn',
      hint: 'Mở Hỗ trợ kỹ thuật & CSAT',
    },
  ];

  return (
    <div className="space-y-5">
      {/* Detailed Telemetry Grid (Dense Grid like DOMATION) */}
      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#008689]" />
            <span>Hành vi Tương tác &amp; Chỉ số Vận hành Chi tiết</span>
          </h3>
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <button
              type="button"
              data-testid="admin-telemetry-badge-latency-btn"
              onClick={() => onNavigateTab?.('pipeline_monitor')}
              disabled={!onNavigateTab}
              title="Mở Tiến trình nền & Hiệu năng AI/RAG"
              className="px-2.5 py-0.5 rounded-full bg-teal-50 text-[#008689] font-bold border border-teal-200 hover:bg-teal-100 hover:border-teal-300 transition-colors cursor-pointer disabled:cursor-default"
            >
              RAG Latency TB: {s.avgRagLatencyMs ?? 0} ms
            </button>
            <button
              type="button"
              data-testid="admin-telemetry-badge-revenue-btn"
              onClick={() => onNavigateTab?.('payments')}
              disabled={!onNavigateTab}
              title="Mở Gói cước & Doanh thu VietQR"
              className="px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 font-bold border border-amber-200 hover:bg-amber-100 hover:border-amber-300 transition-colors cursor-pointer disabled:cursor-default"
            >
              Doanh thu VietQR: {(s.totalRevenueVnd ?? 0).toLocaleString('vi-VN')}đ ({s.completedOrders ?? 0} đơn)
            </button>
          </div>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
          {telemetryTiles.map((tile) => {
            const Icon = tile.icon;
            return (
              <button
                key={tile.label}
                type="button"
                data-testid={tile.testId}
                onClick={() => onNavigateTab?.(tile.targetTab)}
                disabled={!onNavigateTab}
                title={tile.hint}
                className="w-full text-left p-3.5 rounded-2xl bg-slate-50/80 border border-slate-200/80 hover:bg-white hover:border-[#008689]/50 hover:shadow-xs transition-all space-y-1.5 cursor-pointer disabled:cursor-default group"
              >
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-[11px] font-semibold text-slate-600 group-hover:text-[#008689] truncate transition-colors">
                    {tile.label}
                  </span>
                  <span className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 ${tile.color}`}>
                    <Icon className="w-3.5 h-3.5" />
                  </span>
                </div>
                <div className="text-xl font-extrabold text-slate-900 leading-none">
                  {Number(tile.val).toLocaleString('vi-VN')}
                </div>
                <div className="text-[10px] text-slate-500 font-medium truncate">{tile.sub}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Row 1: Trend Chart (2/3) + 5-Step Conversion Funnel (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between space-y-4">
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
                    trendMetric === m.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div className="w-full">
            <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto max-h-48 overflow-visible" aria-label={`Biểu đồ xu hướng ${chartsData.range}`}>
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
              {areaPath && <path d={areaPath} fill="url(#adminTrendGrad)" />}
              {linePath && <path d={linePath} fill="none" stroke="#008689" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />}
              {points.map((p, i) => (
                <circle key={i} cx={p.x} cy={p.y} r="3.5" fill="#ffffff" stroke="#008689" strokeWidth="2">
                  <title>{`${p.label}: ${p.v.toLocaleString('vi-VN')}`}</title>
                </circle>
              ))}
            </svg>
            <div className="flex items-center justify-between text-[10px] font-mono text-slate-400 pl-[9.3%] pr-[2.5%] mt-1">
              {series.filter((_, idx) => series.length <= 12 || idx % Math.ceil(series.length / 7) === 0 || idx === series.length - 1).map((d) => (
                <span key={d.date}>{d.label}</span>
              ))}
            </div>
          </div>
        </div>

        {/* 5-Stage Conversion Funnel */}
        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3.5">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <Filter className="w-4 h-4 text-sky-600" />
              <span>Phễu Chuyển Đổi 5 Bước</span>
            </h3>
            <p className="text-[11px] text-slate-500">Hành trình từ Giáo trình → Mã đề xuất bản</p>
          </div>
          <div className="space-y-2.5">
            {(chartsData.funnel || []).map((f, idx) => {
              const pct = Math.max(10, Math.round((f.count / funnelMax) * 100));
              const colors = ['bg-sky-500', 'bg-teal-500', 'bg-[#008689]', 'bg-indigo-500', 'bg-emerald-500'];
              return (
                <div key={f.stage} className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-slate-700 truncate">{f.stage}</span>
                    <span className="font-mono font-bold text-slate-900">
                      {f.count.toLocaleString('vi-VN')} <span className="text-slate-400 font-normal">{f.unit}</span>
                    </span>
                  </div>
                  <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
                    <div className={`h-full rounded-full transition-all duration-500 ${colors[idx % colors.length]}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Row 2: Heatmap 7x24 (2/3) + Department & Plan Breakdown (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
        <div className="lg:col-span-2 bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between gap-3.5 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
                <Flame className="w-4 h-4 text-amber-500 shrink-0" />
                <span className="truncate">Heatmap Tần suất Hoạt động (7 ngày × 24 giờ)</span>
              </h3>
              <p className="text-[11px] text-slate-500 mt-0.5 h-4 leading-4 truncate">
                {hoveredHeat
                  ? `${hoveredHeat.day} lúc ${String(hoveredHeat.hour).padStart(2, '0')}:00 — ${hoveredHeat.count} tác vụ`
                  : 'Di chuột vào từng ô để xem mật độ đăng nhập, sinh AI & xuất đề theo giờ'}
              </p>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-bold shrink-0">
              Cao điểm: {chartsData.heatmap.peakDay} • {String(chartsData.heatmap.peakHour).padStart(2, '0')}:00 ({chartsData.heatmap.peakActivityCount} tác vụ)
            </span>
          </div>

          <div className="flex-1 flex flex-col overflow-x-auto overflow-y-hidden p-1 -m-1">
            <div className="min-w-[540px] flex-1 flex flex-col gap-1.5">
              <div className="grid grid-cols-[42px_repeat(24,minmax(0,1fr))] gap-1.5 text-[10px] font-mono text-slate-400 text-center shrink-0">
                <span />
                {Array.from({ length: 24 }, (_, hIdx) => (
                  <span key={hIdx}>{hIdx % 3 === 0 ? `${hIdx}h` : ''}</span>
                ))}
              </div>
              <div className="flex-1 grid grid-rows-7 gap-1.5 min-h-[210px]">
                {(chartsData.heatmap.days || []).map((dayLabel, dIdx) => (
                  <div key={dayLabel} className="grid grid-cols-[42px_repeat(24,minmax(0,1fr))] gap-1.5 items-stretch">
                    <span className="text-[11px] font-semibold text-slate-600 flex items-center">{dayLabel}</span>
                    {(heatMatrix[dIdx] || []).map((val, hIdx) => {
                      const intensity = val === 0 ? 0 : Math.ceil((val / heatMax) * 4);
                      const cellColor =
                        intensity === 0 ? 'bg-slate-100' : intensity === 1 ? 'bg-teal-100' : intensity === 2 ? 'bg-teal-300' : intensity === 3 ? 'bg-[#008689]' : 'bg-teal-900';
                      const isHovered = hoveredHeat?.day === dayLabel && hoveredHeat?.hour === hIdx;
                      return (
                        <div
                          key={hIdx}
                          onMouseEnter={() => setHoveredHeat({ day: dayLabel, hour: hIdx, count: val })}
                          onMouseLeave={() => setHoveredHeat(null)}
                          title={`${dayLabel} ${String(hIdx).padStart(2, '0')}:00 — ${val} hoạt động`}
                          className={`h-full min-h-[24px] rounded-[5px] ${cellColor} transition-colors duration-100 cursor-pointer ${
                            isHovered ? 'ring-2 ring-inset ring-[#142B45]/45 brightness-95' : 'hover:brightness-95'
                          }`}
                        />
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 shrink-0">
            <span>
              Tổng cộng <strong className="text-slate-800">{heatMatrix.flat().reduce((a, b) => a + b, 0).toLocaleString('vi-VN')}</strong> hoạt động ghi nhận trong tuần
            </span>
            <div className="flex items-center gap-1.5">
              <span className="text-[10px] text-slate-400">Ít</span>
              <span className="w-3.5 h-3.5 rounded-[3px] bg-slate-100 border border-slate-200/60" />
              <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-100" />
              <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-300" />
              <span className="w-3.5 h-3.5 rounded-[3px] bg-[#008689]" />
              <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-900" />
              <span className="text-[10px] text-slate-400">Nhiều</span>
            </div>
          </div>
        </div>

        {/* Department & Plan Breakdown */}
        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-4">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <Building2 className="w-4 h-4 text-sky-600" />
              <span>Phân bổ Khoa / Đơn vị &amp; Gói cước</span>
            </h3>
            <p className="text-[11px] text-slate-500">Mật độ người dùng, giáo trình và tỷ lệ nâng cấp</p>
          </div>

          <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
            {deptList.map((d) => {
              const pct = Math.max(12, Math.round(((d.users + d.documents + d.exams) / maxDeptScore) * 100));
              return (
                <div key={d.department} className="space-y-1">
                  <div className="flex justify-between text-[11px] gap-2">
                    <span className="font-semibold text-slate-700 truncate">{d.department}</span>
                    <span className="font-mono text-slate-500 shrink-0">
                      {d.users} GV • {d.documents} TL • {d.exams} Đề
                    </span>
                  </div>
                  <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div className="h-full bg-sky-500 rounded-full" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Phân bổ Gói dịch vụ</span>
            <div className="flex flex-wrap gap-1.5">
              {planEntries.map(([tier, cnt]) => (
                <span key={tier} className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200 text-[11px] font-semibold text-slate-700">
                  {tier}: <strong className="text-[#008689]">{cnt}</strong> ({Math.round((cnt / totalPlanUsers) * 100)}%)
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Row 3: Top Textbooks (1/3) + Top Lecturers (1/3) + Bloom & Question Types (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <FileText className="w-4 h-4 text-[#008689]" />
            <span>Top Giáo trình Đã nạp</span>
          </h3>
          <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
            {(chartsData.topTextbooks || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">Chưa có giáo trình.</p>
            ) : (
              (chartsData.topTextbooks || []).map((tb, idx) => (
                <div key={tb.id} className="py-2 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-bold text-slate-800 truncate">{idx + 1}. {tb.name}</p>
                    <p className="text-[10px] text-slate-500">{tb.pages} trang • {tb.chapters} chương</p>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold shrink-0">
                    {tb.status}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <Trophy className="w-4 h-4 text-amber-500" />
              <span>Top Giảng viên Hoạt động</span>
            </h3>
            <span className="text-[10px] text-slate-400">360°</span>
          </div>
          <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
            {(chartsData.topUsers || []).map((u, idx) => (
              <div key={u.userId} className="py-2 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className={`w-5 h-5 rounded-full text-[10px] font-extrabold flex items-center justify-center shrink-0 ${
                    idx === 0 ? 'bg-amber-100 text-amber-800' : idx === 1 ? 'bg-slate-200 text-slate-700' : 'bg-slate-100 text-slate-500'
                  }`}>
                    {idx + 1}
                  </span>
                  <UserAvatar avatarUrl={u.avatarUrl} name={u.fullName} email={u.email} size="xs" />
                  <div className="min-w-0">
                    <p className="text-xs font-bold text-slate-800 truncate">{u.fullName}</p>
                    <p className="text-[10px] text-slate-400 truncate">
                      {u.documents} TL • {u.questions} câu • {u.exams} đề • {u.sessions ?? 0} phiên
                    </p>
                  </div>
                </div>
                {onInspectUserEmailOrId && (
                  <button
                    type="button"
                    data-testid={`admin-top-user-inspect-${idx}-btn`}
                    onClick={() => onInspectUserEmailOrId(u.userId || u.email)}
                    className="shrink-0 inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[10px] font-bold cursor-pointer"
                  >
                    <Eye className="w-3 h-3" />
                    <span>Chi tiết</span>
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-indigo-600" />
              <span>Phân bổ Bloom &amp; Dạng câu hỏi</span>
            </h3>
            <p className="text-[11px] text-slate-500">Chuẩn mực ngân hàng đề thi toàn trường</p>
          </div>
          <div className="space-y-2">
            {bloomEntries.map(([label, cnt]) => {
              const pct = Math.round((cnt / bloomTotal) * 100);
              return (
                <div key={label} className="space-y-1">
                  <div className="flex justify-between text-[11px]">
                    <span className="font-semibold text-slate-700">{label}</span>
                    <span className="font-mono text-slate-500">{cnt} ({pct}%)</span>
                  </div>
                  <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div className="h-full bg-indigo-500 rounded-full" style={{ width: `${Math.max(6, pct)}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="pt-2 border-t border-slate-100 flex flex-wrap gap-1.5">
            {Object.entries(chartsData.questionTypes || {}).map(([tName, tCnt]) => (
              <span key={tName} className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200 text-[10px] font-semibold text-slate-700">
                {tName}: <strong className="text-[#008689]">{tCnt}</strong>
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Row 4: Recent Audit & Optimization Log */}
      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <History className="w-4 h-4 text-[#008689]" />
            <span>Nhật ký Chỉnh sửa &amp; Điều hành gần nhất (Change Log)</span>
          </h3>
          <span className="text-[11px] text-slate-400">admin.db • {(chartsData.recentAuditChanges || []).length} sự kiện</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-56 overflow-y-auto pr-1">
          {(chartsData.recentAuditChanges || []).map((lg) => (
            <div key={lg.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2 text-xs">
              <div className="min-w-0">
                <span className={`inline-block text-[9px] font-mono font-bold px-1.5 py-0.5 rounded mr-1.5 ${
                  lg.severity === 'critical'
                    ? 'bg-rose-50 text-rose-700 border border-rose-200'
                    : lg.severity === 'warning'
                    ? 'bg-amber-50 text-amber-800 border border-amber-200'
                    : 'bg-teal-50 text-[#008689] border border-teal-200'
                }`}>
                  {lg.action}
                </span>
                <p className="text-slate-700 text-[11px] mt-1 line-clamp-2">{lg.detail}</p>
              </div>
              <span className="text-[10px] font-mono text-slate-400 shrink-0">
                {formatVietnameseDateTime(lg.timestamp)}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
