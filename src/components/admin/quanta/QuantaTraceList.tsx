import React, { useEffect, useRef, useState } from 'react';
import {
  Download,
  Eye,
  Search,
  SlidersHorizontal,
  ThumbsDown,
  ThumbsUp,
  X,
} from 'lucide-react';
import { QuantaTraceItem } from './types';
import { QuantaTraceDetailDrawer } from './QuantaTraceDetailDrawer';
import {
  ACTIVE_DOMAIN_OPTIONS,
  FAIL_CATEGORY_OPTIONS,
  formatCompactTokens,
  formatDomainLabel,
  formatLatencySec,
  formatRouterMode,
  getResolutionBadgeClass,
  getVerdictBadgeClass,
  RESOLUTION_STATUS_VI,
  VERDICT_LABELS_VI,
} from './quantaLabels';

interface QuantaTraceListProps {
  traces: QuantaTraceItem[];
  total: number;
  offset?: number;
  pageSize?: number;
  defaultFixedVersion: string;
  onPageChange?: (nextOffset: number) => void;
  verdictFilter: string;
  domainFilter: string;
  statusFilter: string;
  feedbackFilter: string;
  failCategoryFilter: string;
  incidentOnly: boolean;
  searchQuery: string;
  onVerdictChange: (v: string) => void;
  onDomainChange: (v: string) => void;
  onStatusChange: (v: string) => void;
  onFeedbackChange: (v: string) => void;
  onFailCategoryChange: (v: string) => void;
  onIncidentOnlyChange: (v: boolean) => void;
  onSearchChange: (v: string) => void;
  onExportTraces: () => Promise<void>;
  onFreezeTrace: (traceId: string) => Promise<void>;
  onResolveTrace: (traceId: string, status: string, fixedVersion: string) => Promise<void>;
}

export const QuantaTraceList: React.FC<QuantaTraceListProps> = ({
  traces,
  total,
  offset = 0,
  pageSize = 50,
  defaultFixedVersion,
  onPageChange,
  verdictFilter,
  domainFilter,
  statusFilter,
  feedbackFilter,
  failCategoryFilter,
  incidentOnly,
  searchQuery,
  onVerdictChange,
  onDomainChange,
  onStatusChange,
  onFeedbackChange,
  onFailCategoryChange,
  onIncidentOnlyChange,
  onSearchChange,
  onExportTraces,
  onFreezeTrace,
  onResolveTrace,
}) => {
  const [selectedTrace, setSelectedTrace] = useState<QuantaTraceItem | null>(null);
  const [showFiltersPopover, setShowFiltersPopover] = useState(false);
  const [exporting, setExporting] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!showFiltersPopover) return;
    const onOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setShowFiltersPopover(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [showFiltersPopover]);

  const secondaryFilterCount =
    (statusFilter ? 1 : 0) + (feedbackFilter ? 1 : 0) + (failCategoryFilter ? 1 : 0) + (incidentOnly ? 1 : 0);

  const handleExport = async () => {
    setExporting(true);
    try {
      await onExportTraces();
    } finally {
      setExporting(false);
    }
  };

  const handleFreeze = async (tid: string) => {
    await onFreezeTrace(tid);
    setSelectedTrace((prev) =>
      prev && prev.id === tid
        ? { ...prev, frozenInGate: true, resolutionStatus: prev.resolutionStatus === 'OPEN' ? 'FROZEN_GATE' : prev.resolutionStatus }
        : prev
    );
  };

  const handleResolve = async (tid: string, status: string, fixedVersion: string) => {
    await onResolveTrace(tid, status, fixedVersion);
    setSelectedTrace((prev) =>
      prev && prev.id === tid ? { ...prev, resolutionStatus: status, fixedVersion } : prev
    );
  };

  const activeFailCatLabel = FAIL_CATEGORY_OPTIONS.find((x) => x.value === failCategoryFilter)?.label;

  return (
    <div className="space-y-3">
      {/* Single-row filter toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            data-testid="admin-obs-trace-search-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Tìm câu hỏi, email hoặc nguyên nhân..."
            className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
          />
        </div>

        <select
          data-testid="admin-obs-trace-verdict-select"
          value={verdictFilter}
          onChange={(e) => onVerdictChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="ISSUES">Lỗi & Nghi ngờ</option>
          <option value="">Tất cả kết quả</option>
          <option value="FAIL">Lỗi</option>
          <option value="SUSPECT">Nghi ngờ</option>
          <option value="PASS">Đạt</option>
        </select>

        <select
          data-testid="admin-obs-trace-domain-select"
          value={domainFilter}
          onChange={(e) => onDomainChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả 7 Miền</option>
          {ACTIVE_DOMAIN_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>{opt.label}</option>
          ))}
        </select>

        {/* Secondary filter popover */}
        <div className="relative" ref={popoverRef}>
          <button
            type="button"
            data-testid="admin-obs-trace-more-filters-btn"
            onClick={() => setShowFiltersPopover((prev) => !prev)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-bold cursor-pointer transition-colors ${
              secondaryFilterCount > 0 || showFiltersPopover
                ? 'border-[#008689] bg-teal-50 text-[#008689]'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            <span>Bộ lọc</span>
            {secondaryFilterCount > 0 && (
              <span className="px-1.5 py-0 rounded-full bg-[#008689] text-white text-[10px] font-extrabold">
                {secondaryFilterCount}
              </span>
            )}
          </button>

          {showFiltersPopover && (
            <div className="absolute right-0 mt-2 w-72 bg-white rounded-2xl border border-slate-200 shadow-xl p-4 z-30 space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-800">Bộ lọc nâng cao</span>
                {secondaryFilterCount > 0 && (
                  <button
                    type="button"
                    data-testid="admin-obs-trace-clear-filters-btn"
                    onClick={() => {
                      onFailCategoryChange('');
                      onFeedbackChange('');
                      onStatusChange('');
                      onIncidentOnlyChange(false);
                    }}
                    className="text-[11px] font-semibold text-rose-600 hover:underline cursor-pointer"
                  >
                    Xóa lọc phụ
                  </button>
                )}
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-500">Loại lỗi</label>
                <select
                  data-testid="admin-obs-trace-failcat-select"
                  value={failCategoryFilter}
                  onChange={(e) => onFailCategoryChange(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-200 rounded-xl bg-white text-slate-700 font-medium"
                >
                  <option value="">Tất cả loại lỗi</option>
                  {FAIL_CATEGORY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-500">Đánh giá người dùng</label>
                <select
                  data-testid="admin-obs-trace-feedback-select"
                  value={feedbackFilter}
                  onChange={(e) => onFeedbackChange(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-200 rounded-xl bg-white text-slate-700 font-medium"
                >
                  <option value="">Tất cả phản hồi</option>
                  <option value="down">Báo lỗi (👎)</option>
                  <option value="up">Hài lòng (👍)</option>
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-500">Tình trạng xử lý</label>
                <select
                  data-testid="admin-obs-trace-status-select"
                  value={statusFilter}
                  onChange={(e) => onStatusChange(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-200 rounded-xl bg-white text-slate-700 font-medium"
                >
                  <option value="">Mọi tình trạng</option>
                  <option value="OPEN">Chờ xử lý</option>
                  <option value="FROZEN_GATE">Đã đưa vào bộ kiểm thử</option>
                  <option value="FIXED">Đã khắc phục</option>
                  <option value="IGNORED">Bỏ qua</option>
                </select>
              </div>

              <label className="flex items-center gap-2 text-slate-700 font-medium cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="admin-obs-trace-incident-toggle"
                  checked={incidentOnly}
                  onChange={(e) => onIncidentOnlyChange(e.target.checked)}
                  className="rounded border-slate-300 text-[#008689]"
                />
                Chỉ hiển thị ca sự cố giao diện
              </label>

              <button
                type="button"
                disabled={exporting}
                data-testid="admin-obs-trace-export-btn"
                onClick={() => void handleExport()}
                className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white font-bold cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                {exporting ? 'Đang xuất...' : 'Xuất JSONL'}
              </button>
            </div>
          )}
        </div>

        <span className="text-[11px] font-semibold text-slate-500 ml-auto tabular-nums">
          {total.toLocaleString('vi-VN')} lượt
        </span>
      </div>

      {/* Active secondary filter chips */}
      {activeFailCatLabel && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-700 font-semibold">
            Lỗi: {activeFailCatLabel}
            <button
              type="button"
              data-testid="admin-obs-trace-remove-failcat-btn"
              onClick={() => onFailCategoryChange('')}
              className="hover:text-rose-950 cursor-pointer"
            >
              <X className="w-3 h-3" />
            </button>
          </span>
        </div>
      )}

      {/* Trace table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
        {traces.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-400">
            Không có lượt hội thoại nào khớp bộ lọc hiện tại.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50/80 border-b border-slate-200/80 text-slate-500 font-bold">
                <tr>
                  <th className="px-4 py-2.5">Kết quả</th>
                  <th className="px-4 py-2.5">Câu hỏi & Chẩn đoán</th>
                  <th className="px-4 py-2.5">Miền & Định tuyến</th>
                  <th className="px-4 py-2.5 text-right">Thời gian</th>
                  <th className="px-4 py-2.5">Tình trạng</th>
                  <th className="px-4 py-2.5 text-right">Chi tiết</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {traces.map((item) => (
                  <tr
                    key={item.id}
                    onClick={() => setSelectedTrace(item)}
                    className="hover:bg-slate-50/80 transition-colors cursor-pointer"
                  >
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <span className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-extrabold ${getVerdictBadgeClass(item.verdict)}`}>
                        {VERDICT_LABELS_VI[item.verdict] || item.verdict} · {item.autoScore}
                      </span>
                      <div className="mt-1 flex items-center gap-1.5 text-[10px] text-slate-400">
                        {item.userFeedback === 'up' && <ThumbsUp className="w-3 h-3 text-[#008689]" />}
                        {item.userFeedback === 'down' && <ThumbsDown className="w-3 h-3 text-rose-600" />}
                        {item.incidentTriggered && <span className="text-amber-600 font-semibold">Sự cố</span>}
                      </div>
                    </td>
                    <td className="px-4 py-3 align-top max-w-md">
                      <p className="font-semibold text-slate-900 line-clamp-1">{item.userQuery}</p>
                      <p className="text-[11px] text-slate-500 mt-0.5 line-clamp-1">
                        {item.failCategoryLabel ? `[${item.failCategoryLabel}] ` : ''}
                        {item.diagnosisNote || '—'}
                      </p>
                      <p className="text-[10px] text-slate-400 mt-0.5">{item.userEmail || item.userId}</p>
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <div className="flex flex-wrap gap-1">
                        {(item.domains || []).slice(0, 2).map((d) => (
                          <span key={d} className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] text-[10px] font-semibold">
                            {formatDomainLabel(d)}
                          </span>
                        ))}
                      </div>
                      <p className="text-[10px] text-slate-400 mt-1">
                        {formatRouterMode(item.routeMode)} · {(item.calledTools || []).length} công cụ
                      </p>
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap text-right text-[11px] text-slate-600 tabular-nums">
                      <div>{formatLatencySec(item.latencyMs)}</div>
                      <div className="text-[10px] text-slate-400">{formatCompactTokens(item.promptTokens + item.completionTokens)} tok</div>
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${getResolutionBadgeClass(item.resolutionStatus)}`}>
                        {RESOLUTION_STATUS_VI[item.resolutionStatus] || item.resolutionStatus}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top text-right">
                      <button
                        type="button"
                        data-testid={`admin-obs-trace-inspect-btn-${item.id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedTrace(item);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-[#008689] hover:text-white text-slate-700 font-semibold transition-colors cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Xem
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {onPageChange && total > pageSize && (
          <div className="px-4 py-2.5 border-t border-slate-200/80 bg-slate-50/70 flex items-center justify-between text-xs text-slate-600">
            <span className="tabular-nums">
              {Math.min(total, offset + 1)}–{Math.min(total, offset + traces.length)} / {total} lượt
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                data-testid="admin-obs-trace-prev-btn"
                disabled={offset <= 0}
                onClick={() => onPageChange(Math.max(0, offset - pageSize))}
                className="px-3 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 font-bold disabled:opacity-40 cursor-pointer"
              >
                Trước
              </button>
              <button
                type="button"
                data-testid="admin-obs-trace-next-btn"
                disabled={offset + pageSize >= total}
                onClick={() => onPageChange(offset + pageSize)}
                className="px-3 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 font-bold disabled:opacity-40 cursor-pointer"
              >
                Sau
              </button>
            </div>
          </div>
        )}
      </div>

      <QuantaTraceDetailDrawer
        trace={selectedTrace}
        defaultFixedVersion={defaultFixedVersion}
        onClose={() => setSelectedTrace(null)}
        onFreeze={handleFreeze}
        onResolve={handleResolve}
      />
    </div>
  );
};
