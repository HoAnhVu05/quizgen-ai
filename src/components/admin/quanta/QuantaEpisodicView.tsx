import React, { useState } from 'react';
import { Brain, Download, RotateCcw, Search, ShieldBan } from 'lucide-react';
import { QuantaEpisodicItem } from './types';
import { ACTIVE_DOMAIN_OPTIONS, formatDomainLabel } from './quantaLabels';

interface QuantaEpisodicViewProps {
  episodes: QuantaEpisodicItem[];
  total: number;
  offset?: number;
  pageSize?: number;
  onPageChange?: (nextOffset: number) => void;
  activeCount: number;
  revokedCount: number;
  statusFilter: string;
  domainFilter: string;
  searchQuery: string;
  onStatusChange: (v: string) => void;
  onDomainChange: (v: string) => void;
  onSearchChange: (v: string) => void;
  onRevoke: (episodeId: string) => Promise<void>;
  onRestore: (episodeId: string) => Promise<void>;
  onExportJsonl: () => Promise<void>;
}

const SOURCE_LABELS: Record<string, string> = {
  auto_verified: 'Tự học đạt chuẩn',
  admin_fixed: 'Quản trị viên sửa lỗi',
  manual: 'Nhập thủ công',
};

const TOOL_NAME = (t: { name?: string; ok?: boolean } | string): string =>
  typeof t === 'string' ? t : String(t?.name || '');

export const QuantaEpisodicView: React.FC<QuantaEpisodicViewProps> = ({
  episodes,
  total,
  offset = 0,
  pageSize = 50,
  onPageChange,
  activeCount,
  revokedCount,
  statusFilter,
  domainFilter,
  searchQuery,
  onStatusChange,
  onDomainChange,
  onSearchChange,
  onRevoke,
  onRestore,
  onExportJsonl,
}) => {
  const [busyId, setBusyId] = useState<string>('');
  const [exporting, setExporting] = useState(false);

  const handleToggleStatus = async (ep: QuantaEpisodicItem) => {
    setBusyId(ep.id);
    try {
      if (ep.status === 'ACTIVE') await onRevoke(ep.id);
      else await onRestore(ep.id);
    } finally {
      setBusyId('');
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      await onExportJsonl();
    } finally {
      setExporting(false);
    }
  };

  return (
    <div data-testid="admin-obs-episodic-panel" className="space-y-3">
      {/* Compact filter toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            data-testid="admin-obs-episodic-search-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Tìm câu hỏi mẫu hoặc ghi chú..."
            className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
          />
        </div>

        <select
          data-testid="admin-obs-episodic-status-select"
          value={statusFilter}
          onChange={(e) => onStatusChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả ({activeCount + revokedCount})</option>
          <option value="ACTIVE">Đang dùng ({activeCount})</option>
          <option value="REVOKED">Đã tạm tắt ({revokedCount})</option>
        </select>

        <select
          data-testid="admin-obs-episodic-domain-select"
          value={domainFilter}
          onChange={(e) => onDomainChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả 7 Miền</option>
          {ACTIVE_DOMAIN_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>{opt.label}</option>
          ))}
        </select>

        <button
          type="button"
          disabled={exporting}
          data-testid="admin-obs-episodic-export-btn"
          onClick={() => void handleExport()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer ml-auto"
        >
          <Download className="w-3.5 h-3.5" />
          {exporting ? 'Đang xuất...' : 'Xuất JSONL'}
        </button>
      </div>

      {/* Episodes table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
        {episodes.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-400 flex flex-col items-center gap-2">
            <Brain className="w-5 h-5 text-slate-300" />
            <span>Chưa có mẫu học nào khớp bộ lọc hiện tại.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50/80 border-b border-slate-200/80 text-slate-500 font-bold">
                <tr>
                  <th className="px-4 py-2.5">Trạng thái</th>
                  <th className="px-4 py-2.5">Câu hỏi mẫu & Chuỗi công cụ</th>
                  <th className="px-4 py-2.5">Miền</th>
                  <th className="px-4 py-2.5">Nguồn & Tái sử dụng</th>
                  <th className="px-4 py-2.5 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {episodes.map((ep) => {
                  const isActive = ep.status === 'ACTIVE';
                  const tools = (ep.calledTools || []).map(TOOL_NAME).filter(Boolean);
                  return (
                    <tr
                      key={ep.id}
                      data-episode-id={ep.id}
                      className={`hover:bg-slate-50/80 transition-colors ${isActive ? '' : 'opacity-65'}`}
                    >
                      <td className="px-4 py-3 align-top whitespace-nowrap">
                        <span
                          className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-bold ${
                            isActive
                              ? 'bg-teal-50 text-[#008689] border-teal-200'
                              : 'bg-slate-100 text-slate-500 border-slate-200'
                          }`}
                        >
                          {isActive ? 'Đang dùng' : 'Đã tạm tắt'}
                        </span>
                      </td>
                      <td className="px-4 py-3 align-top max-w-xl">
                        <p className="font-semibold text-slate-900 line-clamp-2">{ep.userQuery}</p>
                        {tools.length > 0 && (
                          <div className="flex flex-wrap gap-1 mt-1">
                            {tools.slice(0, 5).map((nm, i) => (
                              <span
                                key={`${ep.id}-t-${i}`}
                                className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[10px] text-slate-700"
                              >
                                {nm}
                              </span>
                            ))}
                          </div>
                        )}
                        {ep.correctionNote && (
                          <p className="text-[11px] text-amber-700 mt-1 line-clamp-1">
                            Ghi chú: {ep.correctionNote}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 align-top whitespace-nowrap">
                        <div className="flex flex-wrap gap-1">
                          {(ep.domains || []).slice(0, 2).map((d) => (
                            <span
                              key={d}
                              className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] text-[10px] font-semibold"
                            >
                              {formatDomainLabel(d)}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3 align-top whitespace-nowrap text-[11px] text-slate-600">
                        <div className="font-semibold">{SOURCE_LABELS[ep.source] || ep.source}</div>
                        <div className="text-slate-400 tabular-nums">
                          Điểm {ep.qualityScore} · <strong className="text-slate-600">{ep.usageCount}</strong> lượt dùng
                        </div>
                      </td>
                      <td className="px-4 py-3 align-top text-right whitespace-nowrap">
                        <button
                          type="button"
                          disabled={busyId === ep.id}
                          data-testid={`admin-obs-episodic-toggle-btn-${ep.id}`}
                          onClick={() => void handleToggleStatus(ep)}
                          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer disabled:opacity-50 ${
                            isActive
                              ? 'bg-rose-50 text-rose-700 hover:bg-rose-100 border border-rose-200'
                              : 'bg-teal-50 text-[#008689] hover:bg-teal-100 border border-teal-200'
                          }`}
                        >
                          {isActive ? (
                            <>
                              <ShieldBan className="w-3.5 h-3.5" /> Tạm tắt
                            </>
                          ) : (
                            <>
                              <RotateCcw className="w-3.5 h-3.5" /> Khôi phục
                            </>
                          )}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {onPageChange && total > pageSize && (
          <div className="px-4 py-2.5 border-t border-slate-200/80 bg-slate-50/70 flex items-center justify-between text-xs text-slate-600">
            <span className="tabular-nums">
              {Math.min(total, offset + 1)}–{Math.min(total, offset + episodes.length)} / {total} mẫu
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                data-testid="admin-obs-episodic-prev-btn"
                disabled={offset <= 0}
                onClick={() => onPageChange(Math.max(0, offset - pageSize))}
                className="px-3 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 font-bold disabled:opacity-40 cursor-pointer"
              >
                Trước
              </button>
              <button
                type="button"
                data-testid="admin-obs-episodic-next-btn"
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
    </div>
  );
};
