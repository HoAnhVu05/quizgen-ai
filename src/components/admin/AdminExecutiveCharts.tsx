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
  ChevronLeft,
  ChevronRight,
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
    timezone?: string;
    days: string[];
    matrix: number[][];
    totalCount?: number;
    peakDay: string;
    peakHour: number;
    peakActivityCount: number;
    monthly?: {
      year: number;
      month: number;
      daysInMonth: number;
      firstWeekday: number;
      days: Array<{
        day: number;
        date: string;
        label: string;
        weekday: number;
        weekdayLabel: string;
        count: number;
      }>;
      totalCount: number;
      peakDateLabel: string;
      peakCount: number;
    };
    yearly?: {
      year: number;
      availableYears: number[];
      months: Array<{
        month: number;
        label: string;
        daysInMonth: number;
        total: number;
        days: number[];
      }>;
      totalCount: number;
      peakDateLabel: string;
      peakCount: number;
    };
  };
  topUsers: Array<{
    userId: string;
    email: string;
    fullName: string;
    department: string;
    role?: string;
    planTier: string;
    avatarUrl?: string | null;
    documents: number;
    questions: number;
    exams: number;
    aiJobs?: number;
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
    questionsCount?: number;
    aiJobsCount?: number;
    retrievalsCount?: number;
    avgConfidence?: number | null;
    status: string;
  }>;
  departmentBreakdown?: Array<{
    department: string;
    users: number;
    documents: number;
    questions?: number;
    exams: number;
    plans?: Record<string, number>;
  }>;
  planBreakdown?: Record<string, number>;
  planConcentrations?: Array<{
    tier: string;
    total: number;
    percent: number;
    topDepartment: string;
    topDepartmentCount: number;
    byDepartment: Array<{ department: string; count: number }>;
  }>;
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
  onChangeHeatPeriod?: (year: number, month: number) => void;
}

const PLAN_LABELS: Record<string, string> = {
  FREE: 'FREE',
  PRO_MONTH: 'PRO Tháng',
  PRO_YEAR: 'PRO Năm',
  ENTERPRISE: 'Enterprise',
};

const PLAN_COLORS: Record<string, string> = {
  FREE: '#94a3b8',
  PRO_MONTH: '#008689',
  PRO_YEAR: '#f59e0b',
  ENTERPRISE: '#6366f1',
};

const RANGE_LABELS: Record<string, string> = {
  '7d': '7 ngày gần đây',
  '30d': '30 ngày gần đây',
  '12m': '12 tháng gần đây',
  all: 'toàn thời gian',
};

function getHeatColorClass(val: number, maxVal: number): string {
  if (val <= 0 || maxVal <= 0) return 'bg-slate-100';
  const intensity = Math.ceil((val / maxVal) * 4);
  if (intensity <= 1) return 'bg-teal-100';
  if (intensity === 2) return 'bg-teal-300';
  if (intensity === 3) return 'bg-[#008689]';
  return 'bg-teal-900';
}

export const AdminExecutiveCharts: React.FC<AdminExecutiveChartsProps> = ({
  chartsData,
  onInspectUserEmailOrId,
  onNavigateTab,
  onChangeHeatPeriod,
}) => {
  const [trendMetric, setTrendMetric] = useState<'totalActions' | 'questions' | 'aiJobs' | 'revenueVnd'>('totalActions');
  const [trendHoverIdx, setTrendHoverIdx] = useState<number | null>(null);
  const [bloomHoverIdx, setBloomHoverIdx] = useState<number | null>(null);
  const [heatMode, setHeatMode] = useState<'week' | 'month' | 'year'>('week');
  const [bookSortBy, setBookSortBy] = useState<'usage' | 'questions' | 'pages'>('usage');
  const [userSortBy, setUserSortBy] = useState<'score' | 'exams' | 'documents' | 'sessions'>('score');
  const [hoveredHeatText, setHoveredHeatText] = useState<string | null>(null);
  const [hoveredCellKey, setHoveredCellKey] = useState<string | null>(null);

  if (!chartsData) return null;

  const s = chartsData.interactionSummary || {};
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

  const funnelMax = Math.max(1, ...(chartsData.funnel || []).map((f) => f.count));
  const heatMatrix = chartsData.heatmap?.matrix || [];
  const heatMax = Math.max(1, ...heatMatrix.flat());
  const weeklyTotal = chartsData.heatmap?.totalCount ?? heatMatrix.flat().reduce((a, b) => a + b, 0);
  const monthlyHeat = chartsData.heatmap?.monthly;
  const monthlyMax = Math.max(1, ...(monthlyHeat?.days || []).map((d) => d.count));
  const yearlyHeat = chartsData.heatmap?.yearly;
  const yearlyMax = Math.max(1, ...(yearlyHeat?.months || []).flatMap((m) => m.days));
  const rangeLabel = RANGE_LABELS[chartsData.range] || chartsData.range;

  const bloomEntries = Object.entries(chartsData.bloomCounts || {});
  const bloomTotal = bloomEntries.reduce((acc, [, v]) => acc + v, 0);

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

  const currentHeatYear = monthlyHeat?.year || yearlyHeat?.year || new Date().getFullYear();
  const currentHeatMonth = monthlyHeat?.month || new Date().getMonth() + 1;

  const handleShiftPeriod = (delta: number) => {
    if (!onChangeHeatPeriod) return;
    if (heatMode === 'year') {
      onChangeHeatPeriod(currentHeatYear + delta, currentHeatMonth);
      return;
    }
    let nextMonth = currentHeatMonth + delta;
    let nextYear = currentHeatYear;
    if (nextMonth < 1) {
      nextMonth = 12;
      nextYear -= 1;
    } else if (nextMonth > 12) {
      nextMonth = 1;
      nextYear += 1;
    }
    onChangeHeatPeriod(nextYear, nextMonth);
  };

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

      {/* Row 1: Expandable Heatmap (2/3) + 5-Step Conversion Funnel (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
        <div className="lg:col-span-2 bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between gap-3.5 overflow-hidden">
          <div className="flex flex-wrap items-start justify-between gap-2 shrink-0">
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
                <Flame className="w-4 h-4 text-amber-500 shrink-0" />
                <span className="truncate">
                  {heatMode === 'week'
                    ? 'Heatmap Tần suất Hoạt động (7 ngày × 24 giờ)'
                    : heatMode === 'month'
                    ? `Heatmap Hoạt động Tháng ${currentHeatMonth}/${currentHeatYear}`
                    : `Heatmap Hoạt động Cả Năm ${currentHeatYear} (12 tháng × 31 ngày)`}
                </span>
              </h3>
              <p className="text-[11px] text-slate-500 mt-0.5 h-4 leading-4 truncate">
                {hoveredHeatText ||
                  `Giờ Việt Nam (UTC+7) • ${
                    heatMode === 'week'
                      ? `Số hoạt động thật theo khung giờ (${rangeLabel})`
                      : 'Di chuột hoặc chạm vào từng ngày để xem số hoạt động thật'
                  }`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 shrink-0">
              <div className="inline-flex items-center bg-slate-100 p-0.5 rounded-xl">
                {(
                  [
                    { id: 'week' as const, label: 'Tuần', testId: 'admin-heatmap-mode-week-btn' },
                    { id: 'month' as const, label: 'Tháng', testId: 'admin-heatmap-mode-month-btn' },
                    { id: 'year' as const, label: 'Năm', testId: 'admin-heatmap-mode-year-btn' },
                  ]
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    data-testid={m.testId}
                    onClick={() => {
                      setHeatMode(m.id);
                      setHoveredHeatText(null);
                      setHoveredCellKey(null);
                    }}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                      heatMode === m.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>

              {heatMode !== 'week' && onChangeHeatPeriod && (
                <div className="inline-flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-xl px-1 py-0.5">
                  <button
                    type="button"
                    data-testid="admin-heatmap-prev-btn"
                    onClick={() => handleShiftPeriod(-1)}
                    title={heatMode === 'month' ? 'Tháng trước' : 'Năm trước'}
                    className="p-1 rounded-lg hover:bg-white text-slate-600 cursor-pointer"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                  </button>
                  <span className="text-[11px] font-mono font-bold text-[#142B45] px-1">
                    {heatMode === 'month' ? `T${currentHeatMonth}/${currentHeatYear}` : String(currentHeatYear)}
                  </span>
                  <button
                    type="button"
                    data-testid="admin-heatmap-next-btn"
                    onClick={() => handleShiftPeriod(1)}
                    title={heatMode === 'month' ? 'Tháng sau' : 'Năm sau'}
                    className="p-1 rounded-lg hover:bg-white text-slate-600 cursor-pointer"
                  >
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}

              <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-bold shrink-0">
                {heatMode === 'week'
                  ? chartsData.heatmap.peakActivityCount > 0
                    ? `Cao điểm: ${chartsData.heatmap.peakDay} • ${String(chartsData.heatmap.peakHour).padStart(2, '0')}:00 (${chartsData.heatmap.peakActivityCount} hoạt động)`
                    : 'Chưa có hoạt động trong khoảng này'
                  : heatMode === 'month'
                  ? (monthlyHeat?.peakCount || 0) > 0
                    ? `Cao điểm: ${monthlyHeat?.peakDateLabel} (${monthlyHeat?.peakCount} hoạt động)`
                    : `Chưa có hoạt động T${currentHeatMonth}/${currentHeatYear}`
                  : (yearlyHeat?.peakCount || 0) > 0
                  ? `Cao điểm: ${yearlyHeat?.peakDateLabel} (${yearlyHeat?.peakCount} hoạt động)`
                  : `Chưa có hoạt động Năm ${currentHeatYear}`}
              </span>
            </div>
          </div>

          {heatMode === 'week' && (
            <div className="flex-1 flex flex-col overflow-x-auto overflow-y-hidden py-0.5">
              <div className="w-full min-w-[520px] flex-1 flex flex-col gap-1.5">
                <div className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 text-[10px] font-mono text-slate-400 text-center items-center shrink-0">
                  <span />
                  {Array.from({ length: 24 }, (_, hIdx) => (
                    <span key={hIdx}>{hIdx % 3 === 0 ? `${hIdx}h` : ''}</span>
                  ))}
                </div>
                <div className="flex-1 grid grid-rows-7 gap-1.5">
                  {(chartsData.heatmap.days || []).map((dayLabel, dIdx) => (
                    <div key={dayLabel} className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 items-stretch">
                      <span className="text-[11px] font-semibold text-slate-600 flex items-center">{dayLabel}</span>
                      {(heatMatrix[dIdx] || []).map((val, hIdx) => {
                        const cellKey = `w-${dIdx}-${hIdx}`;
                        const cellColor = getHeatColorClass(val, heatMax);
                        const isHovered = hoveredCellKey === cellKey;
                        const labelText = `${dayLabel} lúc ${String(hIdx).padStart(2, '0')}:00 (UTC+7) — ${val.toLocaleString('vi-VN')} hoạt động`;
                        return (
                          <div
                            key={hIdx}
                            onMouseEnter={() => {
                              setHoveredCellKey(cellKey);
                              setHoveredHeatText(labelText);
                            }}
                            onMouseLeave={() => {
                              setHoveredCellKey(null);
                              setHoveredHeatText(null);
                            }}
                            onClick={() => {
                              setHoveredCellKey(cellKey);
                              setHoveredHeatText(labelText);
                            }}
                            title={labelText}
                            className={`w-full h-full min-h-[24px] rounded-[5px] ${cellColor} transition-colors duration-100 cursor-pointer ${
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
          )}

          {heatMode === 'month' && (
            <div className="flex-1 flex flex-col gap-2">
              <div className="grid grid-cols-7 gap-1.5 text-[10px] font-bold text-slate-500 text-center">
                {['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'CN'].map((wd) => (
                  <span key={wd} className="py-1 bg-slate-50 rounded-lg">{wd}</span>
                ))}
              </div>
              <div className="flex-1 grid grid-cols-7 auto-rows-fr gap-1.5">
                {Array.from({ length: monthlyHeat?.firstWeekday ?? 0 }, (_, idx) => (
                  <div key={`pad-${idx}`} className="min-h-[44px] h-full rounded-xl bg-slate-50/40 border border-dashed border-slate-100" />
                ))}
                {(monthlyHeat?.days || []).map((d) => {
                  const cellKey = `m-${d.date}`;
                  const cellColor = getHeatColorClass(d.count, monthlyMax);
                  const isDark = d.count > 0 && Math.ceil((d.count / monthlyMax) * 4) >= 3;
                  const isHovered = hoveredCellKey === cellKey;
                  const labelText = `${d.weekdayLabel}, ${d.label}/${currentHeatYear} — ${d.count.toLocaleString('vi-VN')} hoạt động`;
                  return (
                    <div
                      key={d.date}
                      onMouseEnter={() => {
                        setHoveredCellKey(cellKey);
                        setHoveredHeatText(labelText);
                      }}
                      onMouseLeave={() => {
                        setHoveredCellKey(null);
                        setHoveredHeatText(null);
                      }}
                      onClick={() => {
                        setHoveredCellKey(cellKey);
                        setHoveredHeatText(labelText);
                      }}
                      title={labelText}
                      className={`min-h-[44px] h-full rounded-xl px-1.5 py-1 flex flex-col justify-between transition-all cursor-pointer border ${
                        d.count > 0 ? 'border-teal-200/70' : 'border-slate-100'
                      } ${cellColor} ${isHovered ? 'ring-2 ring-[#142B45]/50' : 'hover:brightness-95'}`}
                    >
                      <span className={`text-[10px] font-mono font-bold leading-none ${isDark ? 'text-white/90' : 'text-slate-600'}`}>
                        {String(d.day).padStart(2, '0')}
                      </span>
                      <span className={`text-[10px] font-bold text-right leading-none ${isDark ? 'text-white' : d.count > 0 ? 'text-[#00696f]' : 'text-slate-400'}`}>
                        {d.count > 0 ? d.count.toLocaleString('vi-VN') : '0'}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {heatMode === 'year' && (
            <div className="flex-1 flex flex-col overflow-x-auto overflow-y-hidden py-1">
              <div className="w-full min-w-[580px] flex-1 flex flex-col gap-1.5">
                <div className="grid grid-cols-[54px_repeat(31,minmax(0,1fr))] gap-1 text-[9px] font-mono text-slate-400 text-center items-center shrink-0">
                  <span />
                  {Array.from({ length: 31 }, (_, dIdx) => (
                    <span key={dIdx}>{dIdx === 0 || (dIdx + 1) % 5 === 0 || dIdx === 30 ? dIdx + 1 : ''}</span>
                  ))}
                </div>
                <div className="flex-1 grid grid-rows-12 gap-1">
                  {(yearlyHeat?.months || []).map((m) => (
                    <div key={m.month} className="grid grid-cols-[54px_repeat(31,minmax(0,1fr))] gap-1 items-stretch">
                      <span className="text-[10px] font-semibold text-slate-600 flex items-center justify-between pr-1">
                        <span>{m.label}</span>
                        <span className="font-mono text-[9px] text-slate-400">{m.total}</span>
                      </span>
                      {Array.from({ length: 31 }, (_, dIdx) => {
                        if (dIdx >= m.daysInMonth) {
                          return <div key={dIdx} className="w-full h-full min-h-[16px] rounded-[3px] bg-transparent" />;
                        }
                        const val = m.days[dIdx] || 0;
                        const cellKey = `y-${m.month}-${dIdx + 1}`;
                        const cellColor = getHeatColorClass(val, yearlyMax);
                        const isHovered = hoveredCellKey === cellKey;
                        const labelText = `Ngày ${String(dIdx + 1).padStart(2, '0')}/${String(m.month).padStart(2, '0')}/${currentHeatYear} — ${val.toLocaleString('vi-VN')} hoạt động`;
                        return (
                          <div
                            key={dIdx}
                            onMouseEnter={() => {
                              setHoveredCellKey(cellKey);
                              setHoveredHeatText(labelText);
                            }}
                            onMouseLeave={() => {
                              setHoveredCellKey(null);
                              setHoveredHeatText(null);
                            }}
                            onClick={() => {
                              setHoveredCellKey(cellKey);
                              setHoveredHeatText(labelText);
                            }}
                            title={labelText}
                            className={`w-full h-full min-h-[16px] rounded-[3px] ${cellColor} cursor-pointer transition-colors ${
                              isHovered ? 'ring-2 ring-inset ring-[#142B45]/50' : 'hover:brightness-95'
                            }`}
                          />
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 shrink-0">
            <span>
              Tổng cộng{' '}
              <strong className="text-slate-800">
                {(heatMode === 'week'
                  ? weeklyTotal
                  : heatMode === 'month'
                  ? monthlyHeat?.totalCount ?? 0
                  : yearlyHeat?.totalCount ?? 0
                ).toLocaleString('vi-VN')}
              </strong>{' '}
              hoạt động ghi nhận{' '}
              {heatMode === 'week'
                ? `(${rangeLabel})`
                : heatMode === 'month'
                ? `trong Tháng ${currentHeatMonth}/${currentHeatYear}`
                : `trong Năm ${currentHeatYear}`}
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

        {/* 5-Stage Conversion Funnel */}
        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between space-y-3.5">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <Filter className="w-4 h-4 text-sky-600" />
              <span>Phễu Chuyển Đổi 5 Bước</span>
            </h3>
            <p className="text-[11px] text-slate-500">Hành trình từ Giáo trình → Mã đề xuất bản</p>
          </div>
          <div className="space-y-3 my-auto">
            {(chartsData.funnel || []).map((f, idx) => {
              const pct = Math.max(10, Math.round((f.count / funnelMax) * 100));
              const colors = ['#0ea5e9', '#14b8a6', '#008689', '#6366f1', '#10b981'];
              const barColor = colors[idx % colors.length];
              return (
                <div key={f.stage} className="space-y-1.5 group px-2 py-1 -mx-2 rounded-xl hover:bg-slate-50 transition-all duration-200">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-700 group-hover:text-slate-950 truncate">{f.stage}</span>
                    <span className="font-mono font-extrabold text-slate-900">
                      {f.count.toLocaleString('vi-VN')} <span className="text-slate-400 font-normal">{f.unit}</span>
                    </span>
                  </div>
                  <div className="h-3.5 w-full bg-slate-100 rounded-lg overflow-hidden">
                    <div
                      className="h-full rounded-lg transition-all duration-500 group-hover:brightness-105"
                      style={{
                        width: `${pct}%`,
                        backgroundImage: `repeating-linear-gradient(-45deg, rgba(255,255,255,0.22) 0px, rgba(255,255,255,0.22) 4px, transparent 4px, transparent 8px), linear-gradient(90deg, ${barColor}aa 0%, ${barColor} 100%)`,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Row 2: System Trend Chart (2/3) + Separated Dept & Plan Concentration Card (1/3) */}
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
                    trendMetric === m.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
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

      {/* Row 3: Top Textbooks (1/3) + Top Lecturers (1/3) + Bloom & Question Types (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
                <FileText className="w-4 h-4 text-[#008689]" />
                <span>Top Giáo trình Đã nạp</span>
              </h3>
              <p className="text-[11px] text-slate-500">
                {bookSortBy === 'usage'
                  ? 'Xếp hạng theo lượt dùng sinh AI & truy vấn RAG'
                  : bookSortBy === 'questions'
                  ? 'Xếp hạng theo số câu hỏi đã sinh từ giáo trình'
                  : 'Xếp hạng theo tổng số trang tài liệu'}
              </p>
            </div>
            <div className="flex items-center gap-0.5 bg-slate-100 p-0.5 rounded-xl shrink-0">
              {(
                [
                  { id: 'usage' as const, label: 'Dùng nhiều', testId: 'admin-top-books-sort-usage-btn' },
                  { id: 'questions' as const, label: 'Nhiều câu', testId: 'admin-top-books-sort-questions-btn' },
                  { id: 'pages' as const, label: 'Nhiều trang', testId: 'admin-top-books-sort-pages-btn' },
                ]
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  data-testid={opt.testId}
                  onClick={() => setBookSortBy(opt.id)}
                  className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all cursor-pointer ${
                    bookSortBy === opt.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
          <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
            {(chartsData.topTextbooks || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">Chưa có giáo trình.</p>
            ) : (
              [...(chartsData.topTextbooks || [])]
                .sort((a, b) => {
                  if (bookSortBy === 'questions') {
                    return (b.questionsCount ?? 0) - (a.questionsCount ?? 0) || b.usage - a.usage || b.pages - a.pages;
                  }
                  if (bookSortBy === 'pages') {
                    return b.pages - a.pages || b.usage - a.usage;
                  }
                  return b.usage - a.usage || (b.questionsCount ?? 0) - (a.questionsCount ?? 0) || b.pages - a.pages;
                })
                .slice(0, 8)
                .map((tb, idx) => (
                  <div key={tb.id} className="py-2 flex items-center justify-between gap-2 text-xs">
                    <div className="min-w-0">
                      <p className="font-bold text-slate-800 truncate">{idx + 1}. {tb.name}</p>
                      <p className="text-[10px] text-slate-500">
                        <strong className="text-[#008689]">{tb.usage.toLocaleString('vi-VN')} lượt dùng</strong>
                        {' • '}
                        <span>{(tb.questionsCount ?? 0).toLocaleString('vi-VN')} câu sinh</span>
                        {' • '}
                        <span>{tb.pages.toLocaleString('vi-VN')} trang ({tb.chapters} ch.)</span>
                      </p>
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
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
                <Trophy className="w-4 h-4 text-amber-500" />
                <span>Top Giảng viên Hoạt động</span>
              </h3>
              <p className="text-[11px] text-slate-500">
                {userSortBy === 'score'
                  ? 'Điểm tổng hợp = 5×TL + 4×Đề + 1×Câu + 1×Phiên (không đo giờ online)'
                  : userSortBy === 'exams'
                  ? 'Xếp hạng theo số đề thi & câu hỏi đã tạo nhiều nhất'
                  : userSortBy === 'documents'
                  ? 'Xếp hạng theo số giáo trình đã nạp nhiều nhất'
                  : 'Xếp hạng theo số phiên đăng nhập (hệ thống không đo giờ online)'}
              </p>
            </div>
            <div className="flex items-center gap-0.5 bg-slate-100 p-0.5 rounded-xl shrink-0">
              {(
                [
                  { id: 'score' as const, label: 'Tổng hợp', testId: 'admin-top-users-sort-score-btn' },
                  { id: 'exams' as const, label: 'Sinh đề', testId: 'admin-top-users-sort-exams-btn' },
                  { id: 'documents' as const, label: 'Nạp TL', testId: 'admin-top-users-sort-docs-btn' },
                  { id: 'sessions' as const, label: 'Phiên ĐN', testId: 'admin-top-users-sort-sessions-btn' },
                ]
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  data-testid={opt.testId}
                  onClick={() => setUserSortBy(opt.id)}
                  className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all cursor-pointer ${
                    userSortBy === opt.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
          <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
            {(chartsData.topUsers || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">Chưa có dữ liệu giảng viên.</p>
            ) : (
              [...(chartsData.topUsers || [])]
                .sort((a, b) => {
                  if (userSortBy === 'exams') {
                    return b.exams - a.exams || b.questions - a.questions || b.score - a.score;
                  }
                  if (userSortBy === 'documents') {
                    return b.documents - a.documents || b.exams - a.exams || b.score - a.score;
                  }
                  if (userSortBy === 'sessions') {
                    return (b.sessions ?? 0) - (a.sessions ?? 0) || b.score - a.score;
                  }
                  return b.score - a.score || b.exams - a.exams || b.documents - a.documents || b.questions - a.questions;
                })
                .slice(0, 10)
                .map((u, idx) => (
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
                        <p className="text-[10px] text-slate-500 truncate">
                          <strong className="text-[#008689]">{u.score}đ</strong>
                          {' • '}
                          <span>{u.documents} TL</span>
                          {' • '}
                          <span>{u.exams} đề</span>
                          {' • '}
                          <span>{u.questions} câu</span>
                          {' • '}
                          <span>{u.sessions ?? 0} phiên</span>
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
                ))
            )}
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
            {bloomEntries.map(([label, cnt], bIdx) => {
              const pct = bloomTotal > 0 ? Math.round((cnt / bloomTotal) * 100) : 0;
              const bloomColors = ['#008689', '#10b981', '#f59e0b', '#da1c2d', '#6366f1'];
              const barColor = bloomColors[bIdx % bloomColors.length];
              const isHovered = bloomHoverIdx === bIdx;
              const isDimmed = bloomHoverIdx !== null && !isHovered;
              return (
                <div
                  key={label}
                  onMouseEnter={() => setBloomHoverIdx(bIdx)}
                  onMouseLeave={() => setBloomHoverIdx(null)}
                  style={{ opacity: isDimmed ? 0.48 : 1 }}
                  className={`space-y-1 px-2 py-1 -mx-2 rounded-xl transition-all duration-200 ${
                    isHovered ? 'bg-slate-50 translate-x-1 shadow-2xs ring-1 ring-slate-200/70' : ''
                  }`}
                >
                  <div className="flex justify-between text-[11px]">
                    <span className="font-semibold text-slate-700 flex items-center gap-1.5">
                      <span
                        className={`w-2 h-2 rounded-full transition-transform ${isHovered ? 'scale-125' : ''}`}
                        style={{ backgroundColor: barColor }}
                      />
                      {label}
                    </span>
                    <span className="font-mono font-bold tabular-nums" style={{ color: isHovered ? barColor : '#475569' }}>
                      {cnt} ({pct}%)
                    </span>
                  </div>
                  <div className="relative h-2 bg-slate-100 rounded-full flex items-center">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{
                        width: cnt > 0 ? `${Math.max(4, pct)}%` : '0%',
                        background: `linear-gradient(90deg, ${barColor}99 0%, ${barColor} 100%)`,
                        boxShadow: isHovered ? `0 0 8px ${barColor}66` : 'none',
                      }}
                    />
                    {cnt > 0 && (
                      <span
                        className={`absolute w-3 h-3 rounded-full border-2 border-white shadow-2xs transition-transform duration-200 ${
                          isHovered ? 'scale-125' : ''
                        }`}
                        style={{
                          left: `calc(${Math.max(4, pct)}% - 6px)`,
                          backgroundColor: barColor,
                        }}
                      />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <div className="flex items-center justify-between text-[10px] text-slate-500">
              <span className="font-semibold">7 dạng câu hỏi chuẩn QuizGen AI</span>
              <span className="font-mono">{Object.values(chartsData.questionTypes || {}).reduce((a, b) => a + b, 0)} câu</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(chartsData.questionTypes || {}).map(([tName, tCnt]) => (
                <span
                  key={tName}
                  className={`px-2 py-1 rounded-lg border text-[10px] font-semibold ${
                    tCnt > 0
                      ? 'bg-teal-50/70 border-teal-200 text-slate-800'
                      : 'bg-slate-50 border-slate-200 text-slate-400'
                  }`}
                >
                  {tName}: <strong className={tCnt > 0 ? 'text-[#008689]' : 'text-slate-400'}>{tCnt}</strong>
                </span>
              ))}
            </div>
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
