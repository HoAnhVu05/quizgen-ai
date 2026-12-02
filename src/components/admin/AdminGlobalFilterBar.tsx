import React from 'react';
import {
  Calendar,
  Building2,
  Sparkles,
  Download,
  RefreshCw,
} from 'lucide-react';

export type AdminTimeRange = '7d' | '30d' | '12m' | 'all';

export interface AdminGlobalFilterBarProps {
  timeRange: AdminTimeRange;
  onChangeTimeRange: (range: AdminTimeRange) => void;
  department: string;
  departmentsList: string[];
  onChangeDepartment: (dept: string) => void;
  onOpenAiAnalyst: () => void;
  onExportReport: () => void;
  onRefresh: () => void;
  isLoading?: boolean;
}

export const AdminGlobalFilterBar: React.FC<AdminGlobalFilterBarProps> = ({
  timeRange,
  onChangeTimeRange,
  department,
  departmentsList,
  onChangeDepartment,
  onOpenAiAnalyst,
  onExportReport,
  onRefresh,
  isLoading = false,
}) => {
  return (
    <div className="bg-white border border-[#E5EDF5] rounded-2xl px-4 py-3 shadow-[0_2px_12px_rgba(25,70,100,0.03)] flex flex-wrap items-center justify-between gap-3">
      {/* Left: Time Range & Department Scope */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex items-center gap-1 bg-slate-100/80 p-1 rounded-xl border border-slate-200/80">
          <Calendar className="w-3.5 h-3.5 text-[#008689] ml-2 mr-1 shrink-0" />
          {[
            { id: '7d' as AdminTimeRange, label: '7 ngày qua', testId: 'admin-filter-range-7d-btn' },
            { id: '30d' as AdminTimeRange, label: '30 ngày', testId: 'admin-filter-range-30d-btn' },
            { id: '12m' as AdminTimeRange, label: '12 tháng', testId: 'admin-filter-range-12m-btn' },
            { id: 'all' as AdminTimeRange, label: 'Tất cả', testId: 'admin-filter-range-all-btn' },
          ].map((opt) => (
            <button
              key={opt.id}
              type="button"
              data-testid={opt.testId}
              onClick={() => onChangeTimeRange(opt.id)}
              className={`px-3 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                timeRange === opt.id
                  ? 'bg-white text-[#008689] shadow-2xs border border-teal-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5 bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-1.5">
          <Building2 className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          <select
            data-testid="admin-filter-dept-select"
            value={department}
            onChange={(e) => onChangeDepartment(e.target.value)}
            className="bg-transparent text-xs font-semibold text-slate-700 outline-none cursor-pointer max-w-[200px]"
          >
            <option value="all">Tất cả Khoa / Bộ môn</option>
            {departmentsList.map((dept) => (
              <option key={dept} value={dept}>
                {dept}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Right: AI Analysis, Export & Sync */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          data-testid="admin-filter-ai-analyze-btn"
          onClick={onOpenAiAnalyst}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-gradient-to-r from-[#008689] to-teal-700 hover:from-[#007375] hover:to-teal-800 text-white text-xs font-bold shadow-xs transition-all cursor-pointer"
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>AI Phân tích</span>
        </button>

        <button
          type="button"
          data-testid="admin-filter-export-excel-btn"
          onClick={onExportReport}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-bold transition-all cursor-pointer"
        >
          <Download className="w-3.5 h-3.5" />
          <span>Xuất Excel</span>
        </button>

        <button
          type="button"
          data-testid="admin-filter-refresh-btn"
          onClick={onRefresh}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-700 border border-slate-200 text-xs font-bold transition-all cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-[#008689] ${isLoading ? 'animate-spin' : ''}`} />
          <span>Làm mới</span>
        </button>
      </div>
    </div>
  );
};
