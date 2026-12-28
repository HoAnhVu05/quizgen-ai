import React from 'react';
import {
  ArrowRight,
  Filter,
  History,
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

  const funnelMax = Math.max(1, ...(chartsData.funnel || []).map((f) => f.count));

  return (
    <div className="space-y-4">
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

      {/* Row 4: Nhật ký điều hành gần nhất (1 mục duy nhất kèm nút Xem toàn bộ) */}
      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <History className="w-4 h-4 text-[#008689]" />
            <span>Nhật ký điều hành gần nhất</span>
            <span className="text-[11px] font-normal text-slate-400">
              ({(chartsData.recentAuditChanges || []).length} sự kiện)
            </span>
          </h3>
          {onNavigateTab && (
            <button
              type="button"
              data-testid="admin-overview-open-audit-btn"
              onClick={() => onNavigateTab('audit')}
              className="inline-flex items-center gap-1.5 text-xs font-bold text-[#008689] hover:text-[#006f72] hover:underline cursor-pointer"
            >
              <span>Xem toàn bộ</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-52 overflow-y-auto pr-1">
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
