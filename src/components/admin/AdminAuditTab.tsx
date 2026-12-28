import React, { useEffect, useMemo, useState } from 'react';
import { Download, RefreshCw, Search, Terminal } from 'lucide-react';
import { SecurityAuditLog } from '../../types';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminPaginationBar } from './AdminPaginationBar';
import {
  buildAuditLogsCsv,
  extractAuditActions,
  filterAuditLogs,
} from './audit/adminAuditUtils';

export interface AdminAuditTabProps {
  auditLogs: SecurityAuditLog[];
  isLoading: boolean;
  loadAllRealData: () => void;
}

export const AdminAuditTab: React.FC<AdminAuditTabProps> = ({
  auditLogs,
  isLoading,
  loadAllRealData,
}) => {
  const [auditSeverityFilter, setAuditSeverityFilter] = useState<'all' | 'critical' | 'warning' | 'info'>('all');
  const [actionFilter, setActionFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => {
    setCurrentPage(1);
  }, [auditSeverityFilter, actionFilter, searchQuery]);

  const availableActions = useMemo(() => extractAuditActions(auditLogs), [auditLogs]);
  const filteredAuditLogs = useMemo(
    () =>
      filterAuditLogs(auditLogs, {
        severity: auditSeverityFilter,
        action: actionFilter,
        search: searchQuery,
      }),
    [auditLogs, auditSeverityFilter, actionFilter, searchQuery]
  );

  const totalAuditPages = Math.max(1, Math.ceil(filteredAuditLogs.length / pageSize));
  const safeAuditPage = Math.min(currentPage, totalAuditPages);
  const paginatedAuditLogs = filteredAuditLogs.slice(
    (safeAuditPage - 1) * pageSize,
    safeAuditPage * pageSize
  );

  const handleExportCsv = () => {
    if (filteredAuditLogs.length === 0) return;
    const csvContent = buildAuditLogsCsv(filteredAuditLogs);
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `QuizGen_Audit_Logs_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="space-y-1">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Terminal className="w-5 h-5 text-[#da1c2d]" />
            <span>Nhật Ký An Ninh &amp; Kiểm Toán Hệ Thống (PostgreSQL)</span>
          </h3>
          <p className="text-xs text-slate-500 max-w-3xl leading-relaxed">
            Ghi nhận chi tiết mọi hành vi quản trị, thay đổi phân quyền, đăng nhập, khóa tài khoản và thao tác xuất đề thi để phục vụ thanh tra an toàn thông tin.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            data-testid="admin-audit-export-csv-btn"
            onClick={handleExportCsv}
            disabled={filteredAuditLogs.length === 0}
            className="flex items-center gap-1.5 px-3 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-bold text-xs rounded-xl border border-emerald-200 transition-colors cursor-pointer disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Xuất CSV</span>
          </button>
          <button
            type="button"
            data-testid="admin-audit-reload-btn"
            onClick={loadAllRealData}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs rounded-xl border border-slate-200 transition-colors cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-[#008689] ${isLoading ? 'animate-spin' : ''}`} />
            <span>Tải lại log</span>
          </button>
        </div>
      </div>

      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-sm space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center gap-2.5">
          <div className="relative flex-1 lg:max-w-sm">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              data-testid="admin-audit-search-input"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm email, hành vi, chi tiết..."
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:bg-white focus:border-[#008689]"
            />
          </div>
          <select
            data-testid="admin-audit-action-select"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
          >
            <option value="all">Tất cả hành vi ({availableActions.length})</option>
            {availableActions.map((act) => (
              <option key={act} value={act}>
                {act}
              </option>
            ))}
          </select>
          <div className="text-xs text-slate-500 lg:ml-auto">
            Tổng số: <strong className="text-slate-800">{filteredAuditLogs.length}</strong> sự kiện an ninh từ hệ thống (PostgreSQL)
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-500 font-semibold">Lọc theo mức độ:</span>
          {(['all', 'critical', 'warning', 'info'] as const).map((sev) => (
            <button
              key={sev}
              type="button"
              data-testid={`admin-audit-severity-${sev}-btn`}
              onClick={() => setAuditSeverityFilter(sev)}
              className={`px-3 py-1 rounded-lg text-xs font-bold uppercase transition-all cursor-pointer ${
                auditSeverityFilter === sev
                  ? sev === 'critical'
                    ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                    : sev === 'warning'
                    ? 'bg-amber-50 text-amber-800 border border-amber-200'
                    : 'bg-[#008689] text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-700">
            <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Thời Gian</th>
                <th className="py-3 px-4">Mức Độ</th>
                <th className="py-3 px-4">Hành Vi (Action)</th>
                <th className="py-3 px-4">Đối Tượng (Actor)</th>
                <th className="py-3 px-4">Chi Tiết Sự Kiện</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-normal">
              {filteredAuditLogs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    Không có nhật ký kiểm toán nào.
                  </td>
                </tr>
              ) : (
                paginatedAuditLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {formatVietnameseDateTime(log.timestamp)}
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          log.severity === 'critical'
                            ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                            : log.severity === 'warning'
                            ? 'bg-amber-50 text-amber-800 border border-amber-200'
                            : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        }`}
                      >
                        {log.severity}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono font-bold text-slate-800">{log.action}</td>
                    <td className="py-3 px-4 text-slate-600">{log.actorEmail}</td>
                    <td className="py-3 px-4 text-slate-500 max-w-md">{log.detail}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <AdminPaginationBar
          totalItems={filteredAuditLogs.length}
          currentPage={safeAuditPage}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
          itemLabel="nhật ký"
          testIdPrefix="admin-audit"
        />
      </div>
    </div>
  );
};
