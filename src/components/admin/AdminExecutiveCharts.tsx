import React from 'react';
import {
  Activity,
  BookOpen,
  Cpu,
  Filter,
  History,
  KeyRound,
  Layers,
  MessageSquare,
  Sparkles,
} from 'lucide-react';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import {
  AdminExecutiveChartsProps,
  DashboardChartsData,
} from './charts/executiveChartTypes';
import { ExecutiveHeatmapCard } from './charts/ExecutiveHeatmapCard';
import { ExecutiveTrendAndDeptRow } from './charts/ExecutiveTrendAndDeptRow';
import { ExecutiveTopListsAndBloomRow } from './charts/ExecutiveTopListsAndBloomRow';

export type { DashboardChartsData, AdminExecutiveChartsProps };

export const AdminExecutiveCharts: React.FC<AdminExecutiveChartsProps> = ({
  chartsData,
  onInspectUserEmailOrId,
  onNavigateTab,
  onChangeHeatPeriod,
}) => {
  if (!chartsData) return null;

  const s = chartsData.interactionSummary || {};
  const funnelMax = Math.max(1, ...(chartsData.funnel || []).map((f) => f.count));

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
                className="w-full text-left p-3.5 rounded-2xl bg-slate-50/80 border border-slate-200/80 hover:bg-white hover:border-[#008689]/50 hover:shadow-sm transition-all space-y-1.5 cursor-pointer disabled:cursor-default group"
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
        <ExecutiveHeatmapCard chartsData={chartsData} onChangeHeatPeriod={onChangeHeatPeriod} />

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
      <ExecutiveTrendAndDeptRow chartsData={chartsData} />

      {/* Row 3: Top Textbooks (1/3) + Top Lecturers (1/3) + Bloom & Question Types (1/3) */}
      <ExecutiveTopListsAndBloomRow
        chartsData={chartsData}
        onInspectUserEmailOrId={onInspectUserEmailOrId}
      />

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
