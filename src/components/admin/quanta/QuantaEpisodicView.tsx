import React, { useState } from 'react';
import {
  Brain,
  Download,
  RotateCcw,
  Search,
  ShieldBan,
} from 'lucide-react';
import { QuantaEpisodicItem } from './types';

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
  auto_verified: 'Tự học (PASS)',
  admin_fixed: 'Admin sửa lỗi',
  manual: 'Thủ công',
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
      if (ep.status === 'ACTIVE') {
        await onRevoke(ep.id);
      } else {
        await onRestore(ep.id);
      }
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
    <div data-testid="admin-obs-episodic-panel" className="space-y-4">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-slate-500">Tổng mẫu khớp bộ lọc</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1 tabular-nums">{total}</div>
        </div>
        <div className="bg-emerald-50/70 rounded-2xl border border-emerald-200/80 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-emerald-700">Đang kích hoạt (ACTIVE)</div>
          <div className="text-2xl font-extrabold text-emerald-800 mt-1 tabular-nums">{activeCount}</div>
        </div>
        <div className="bg-rose-50/70 rounded-2xl border border-rose-200/80 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-rose-700">Đã thu hồi chống nhiễu (REVOKED)</div>
          <div className="text-2xl font-extrabold text-rose-800 mt-1 tabular-nums">{revokedCount}</div>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3.5 shadow-2xs flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            data-testid="admin-obs-episodic-search-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Tìm câu hỏi mẫu, chuỗi tool hoặc ghi chú sửa..."
            className="w-full pl-9 pr-3 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
          />
        </div>

        <select
          data-testid="admin-obs-episodic-status-select"
          value={statusFilter}
          onChange={(e) => onStatusChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả trạng thái</option>
          <option value="ACTIVE">Đang hoạt động (ACTIVE)</option>
          <option value="REVOKED">Đã thu hồi (REVOKED)</option>
        </select>

        <select
          data-testid="admin-obs-episodic-domain-select"
          value={domainFilter}
          onChange={(e) => onDomainChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả 7 Miền v3.4</option>
          <option value="docs_generate">Giáo trình & Sinh đề</option>
          <option value="review_bank_export">Review & Ngân hàng đề</option>
          <option value="qgroup">Hội nhóm Q-Group</option>
          <option value="forum">Diễn đàn Học thuật</option>
          <option value="study_groups">Lớp học tập SV</option>
          <option value="billing_support">Gói cước & Hỗ trợ</option>
          <option value="general">Chung & Điều hướng</option>
        </select>

        <button
          type="button"
          disabled={exporting}
          data-testid="admin-obs-episodic-export-btn"
          onClick={() => void handleExport()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer ml-auto"
        >
          <Download className="w-3.5 h-3.5" />
          {exporting ? 'Đang xuất...' : 'Xuất tập JSONL huấn luyện'}
        </button>
      </div>

      {/* Episodes Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-2xs overflow-hidden">
        {episodes.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500 flex flex-col items-center gap-2">
            <Brain className="w-6 h-6 text-slate-300" />
            <span>Chưa có ca mẫu Episodic nào khớp bộ lọc hiện tại.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-bold">
                <tr>
                  <th className="px-4 py-3">Trạng thái</th>
                  <th className="px-4 py-3">Câu hỏi mẫu & Chuỗi Tool</th>
                  <th className="px-4 py-3">Miền v3.4</th>
                  <th className="px-4 py-3">Nguồn / Điểm</th>
                  <th className="px-4 py-3 text-right">Hành động</th>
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
                          className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-extrabold ${
                            isActive
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-rose-50 text-rose-700 border-rose-200'
                          }`}
                        >
                          {ep.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 align-top max-w-xl">
                        <p className="font-semibold text-slate-900 line-clamp-2">{ep.userQuery}</p>
                        {tools.length > 0 && (
                          <div className="flex flex-wrap gap-1 mt-1">
                            {tools.slice(0, 6).map((nm, i) => (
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
                      <td className="px-4 py-3 align-top">
                        <div className="flex flex-wrap gap-1">
                          {(ep.domains || []).map((d) => (
                            <span
                              key={d}
                              className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] text-[10px] font-bold"
                            >
                              {d}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3 align-top whitespace-nowrap text-[11px] text-slate-600">
                        <div className="font-semibold">{SOURCE_LABELS[ep.source] || ep.source}</div>
                        <div className="text-slate-400 tabular-nums">
                          Điểm {ep.qualityScore} • Dùng {ep.usageCount}x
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
                              : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-200'
                          }`}
                        >
                          {isActive ? (
                            <>
                              <ShieldBan className="w-3.5 h-3.5" /> Thu hồi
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
          <div className="px-4 py-3 border-t border-slate-200 bg-slate-50/70 flex items-center justify-between text-xs text-slate-600">
            <span>
              Hiển thị <strong>{Math.min(total, offset + 1)}–{Math.min(total, offset + episodes.length)}</strong> / {total} ca mẫu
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
