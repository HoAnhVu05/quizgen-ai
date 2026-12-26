import React, { useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  Lock,
  Pin,
  Search,
  ThumbsDown,
  ThumbsUp,
  Wrench,
  X,
} from 'lucide-react';
import { QuantaTraceItem } from './types';

interface QuantaTraceListProps {
  traces: QuantaTraceItem[];
  total: number;
  offset?: number;
  pageSize?: number;
  onPageChange?: (nextOffset: number) => void;
  verdictFilter: string;
  domainFilter: string;
  statusFilter: string;
  feedbackFilter: string;
  incidentOnly: boolean;
  searchQuery: string;
  onVerdictChange: (v: string) => void;
  onDomainChange: (v: string) => void;
  onStatusChange: (v: string) => void;
  onFeedbackChange: (v: string) => void;
  onIncidentOnlyChange: (v: boolean) => void;
  onSearchChange: (v: string) => void;
  onExportTraces: () => Promise<void>;
  onFreezeTrace: (traceId: string) => Promise<void>;
  onResolveTrace: (traceId: string, status: string, fixedVersion: string) => Promise<void>;
}

const verdictBadge = (verdict: string) => {
  if (verdict === 'PASS') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  if (verdict === 'SUSPECT') return 'bg-amber-50 text-amber-700 border-amber-200';
  return 'bg-rose-50 text-rose-700 border-rose-200';
};

export const QuantaTraceList: React.FC<QuantaTraceListProps> = ({
  traces,
  total,
  offset = 0,
  pageSize = 50,
  onPageChange,
  verdictFilter,
  domainFilter,
  statusFilter,
  feedbackFilter,
  incidentOnly,
  searchQuery,
  onVerdictChange,
  onDomainChange,
  onStatusChange,
  onFeedbackChange,
  onIncidentOnlyChange,
  onSearchChange,
  onExportTraces,
  onFreezeTrace,
  onResolveTrace,
}) => {
  const [selectedTrace, setSelectedTrace] = useState<QuantaTraceItem | null>(null);
  const [fixedVerInput, setFixedVerInput] = useState('v3.4');
  const [busyAction, setBusyAction] = useState(false);
  const [exporting, setExporting] = useState(false);

  const handleExport = async () => {
    setExporting(true);
    try {
      await onExportTraces();
    } finally {
      setExporting(false);
    }
  };

  const handleFreeze = async (tid: string) => {
    setBusyAction(true);
    try {
      await onFreezeTrace(tid);
      setSelectedTrace((prev) => (prev && prev.id === tid ? { ...prev, frozenInGate: true, resolutionStatus: prev.resolutionStatus === 'OPEN' ? 'FROZEN_GATE' : prev.resolutionStatus } : prev));
    } finally {
      setBusyAction(false);
    }
  };

  const handleResolve = async (tid: string) => {
    setBusyAction(true);
    try {
      await onResolveTrace(tid, 'FIXED', fixedVerInput.trim() || 'v3.4');
      setSelectedTrace((prev) => (prev && prev.id === tid ? { ...prev, resolutionStatus: 'FIXED', fixedVersion: fixedVerInput.trim() || 'v3.4' } : prev));
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Filter Toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3.5 shadow-2xs flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            data-testid="admin-obs-trace-search-input"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Tìm câu hỏi, email giảng viên hoặc lý do gãy..."
            className="w-full pl-9 pr-3 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
          />
        </div>

        <select
          data-testid="admin-obs-trace-verdict-select"
          value={verdictFilter}
          onChange={(e) => onVerdictChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="ISSUES">Chỉ xem Gãy & Nghi ngờ</option>
          <option value="">Tất cả trạng thái chấm</option>
          <option value="FAIL">Gãy (FAIL)</option>
          <option value="SUSPECT">Nghi ngờ (SUSPECT)</option>
          <option value="PASS">Đạt chuẩn (PASS)</option>
        </select>

        <select
          data-testid="admin-obs-trace-domain-select"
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

        <select
          data-testid="admin-obs-trace-status-select"
          value={statusFilter}
          onChange={(e) => onStatusChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Mọi tiến độ xử lý</option>
          <option value="OPEN">Chờ sửa (OPEN)</option>
          <option value="FROZEN_GATE">Đã ghim Gate</option>
          <option value="FIXED">Đã vá (FIXED)</option>
        </select>

        <select
          data-testid="admin-obs-trace-feedback-select"
          value={feedbackFilter}
          onChange={(e) => onFeedbackChange(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white text-slate-700 font-semibold"
        >
          <option value="">Tất cả phản hồi</option>
          <option value="down">👎 Báo lỗi</option>
          <option value="up">👍 Hài lòng</option>
        </select>

        <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold text-slate-700 border border-slate-200 rounded-xl bg-slate-50 cursor-pointer">
          <input
            type="checkbox"
            data-testid="admin-obs-trace-incident-toggle"
            checked={incidentOnly}
            onChange={(e) => onIncidentOnlyChange(e.target.checked)}
            className="rounded border-slate-300 text-[#008689]"
          />
          Chỉ ca Incident
        </label>

        <span className="text-[11px] font-bold text-slate-500 ml-auto">
          {total} lượt khớp
        </span>

        <button
          type="button"
          disabled={exporting}
          data-testid="admin-obs-trace-export-btn"
          onClick={() => void handleExport()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
        >
          <Download className="w-3.5 h-3.5" />
          {exporting ? 'Đang xuất...' : 'Xuất Log Chẩn đoán (JSONL)'}
        </button>
      </div>

      {/* Trace Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-2xs overflow-hidden">
        {traces.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500">
            Chưa có lượt chat nào khớp bộ lọc hiện tại.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-bold">
                <tr>
                  <th className="px-4 py-3">Kết quả</th>
                  <th className="px-4 py-3">Câu hỏi & Chẩn đoán</th>
                  <th className="px-4 py-3">Router & Tools</th>
                  <th className="px-4 py-3">Độ trễ / Token</th>
                  <th className="px-4 py-3">Tiến độ</th>
                  <th className="px-4 py-3 text-right">Soi Waterfall</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {traces.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-extrabold ${verdictBadge(item.verdict)}`}>
                        {item.verdict} ({item.autoScore})
                      </span>
                      <div className="mt-1 flex items-center gap-1.5 text-[10px] text-slate-500">
                        {item.userFeedback === 'up' && <ThumbsUp className="w-3 h-3 text-emerald-600" />}
                        {item.userFeedback === 'down' && <ThumbsDown className="w-3 h-3 text-rose-600" />}
                        {item.incidentTriggered && <span className="text-amber-600 font-bold">Incident</span>}
                      </div>
                    </td>
                    <td className="px-4 py-3 align-top max-w-md">
                      <p className="font-semibold text-slate-900 line-clamp-2">{item.userQuery}</p>
                      <p className="text-[11px] text-slate-500 mt-0.5 line-clamp-2">
                        {item.failCategoryLabel ? `[${item.failCategoryLabel}] ` : ''}
                        {item.diagnosisNote}
                      </p>
                      <p className="text-[10px] text-slate-400 mt-0.5">{item.userEmail || item.userId} • màn {item.screen}</p>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex flex-wrap gap-1">
                        {(item.domains || []).map((d) => (
                          <span key={d} className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] text-[10px] font-bold">
                            {d}
                          </span>
                        ))}
                      </div>
                      <p className="text-[10px] text-slate-500 mt-1">
                        {item.routeMode} • {(item.calledTools || []).length} tools gọi ({item.toolCount} nạp)
                      </p>
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap text-[11px] text-slate-600 tabular-nums">
                      <div>{(item.latencyMs / 1000).toFixed(2)}s</div>
                      <div className="text-slate-400">{item.promptTokens.toLocaleString('vi-VN')} tok</div>
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold ${
                        item.resolutionStatus === 'FIXED'
                          ? 'bg-emerald-50 text-emerald-700'
                          : item.resolutionStatus === 'FROZEN_GATE'
                          ? 'bg-indigo-50 text-indigo-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}>
                        {item.resolutionStatus}{item.fixedVersion ? ` (${item.fixedVersion})` : ''}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top text-right">
                      <button
                        type="button"
                        data-testid={`admin-obs-trace-inspect-btn-${item.id}`}
                        onClick={() => setSelectedTrace(item)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-[#008689] hover:text-white text-slate-700 font-semibold transition-colors cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Chi tiết
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {onPageChange && total > pageSize && (
          <div className="px-4 py-3 border-t border-slate-200 bg-slate-50/70 flex items-center justify-between text-xs text-slate-600">
            <span>
              Hiển thị <strong>{Math.min(total, offset + 1)}–{Math.min(total, offset + traces.length)}</strong> / {total} ca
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

      {/* Trace Waterfall Modal */}
      {selectedTrace && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div
            data-testid="admin-obs-trace-modal"
            className="bg-white rounded-2xl border border-slate-200 max-w-3xl w-full max-h-[88vh] flex flex-col shadow-2xl overflow-hidden"
          >
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2 min-w-0">
                <AlertCircle className="w-4 h-4 text-[#008689] shrink-0" />
                <h3 className="text-sm font-bold text-slate-900 truncate">
                  Hộp đen Quanta Trace: {selectedTrace.id}
                </h3>
                <span className={`px-2 py-0.5 rounded-full border text-[10px] font-extrabold ${verdictBadge(selectedTrace.verdict)}`}>
                  {selectedTrace.verdict} ({selectedTrace.autoScore}/100)
                </span>
              </div>
              <button
                type="button"
                data-testid="admin-obs-trace-modal-close-btn"
                onClick={() => setSelectedTrace(null)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200/70 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-4 text-xs">
              <div className="bg-slate-50 rounded-xl p-3.5 border border-slate-200">
                <div className="font-bold text-slate-700 mb-1">1. Yêu cầu của Người dùng ({selectedTrace.userEmail || selectedTrace.userId} @ màn `{selectedTrace.screen}`)</div>
                <p className="text-slate-900 whitespace-pre-wrap">{selectedTrace.userQuery}</p>
              </div>

              <div className="bg-teal-50/50 rounded-xl p-3.5 border border-teal-200/70 space-y-1.5">
                <div className="font-bold text-[#008689]">
                  2. Balanced Intent Router ({selectedTrace.routeMode} • nạp {selectedTrace.toolCount}/23 tools)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(selectedTrace.domains || []).map((d) => (
                    <span key={d} className="px-2 py-0.5 rounded bg-white border border-teal-200 text-teal-800 font-bold">
                      {d}
                    </span>
                  ))}
                </div>
                <div className="flex flex-wrap gap-3 text-[11px] text-slate-600 pt-1">
                  <span>Model: <strong className="font-mono">{selectedTrace.modelName || 'N/A'}</strong></span>
                  <span className="tabular-nums">
                    Token: <strong>{selectedTrace.promptTokens.toLocaleString('vi-VN')}</strong> prompt +{' '}
                    <strong>{selectedTrace.completionTokens.toLocaleString('vi-VN')}</strong> completion
                  </span>
                </div>
                {((selectedTrace.actionTypes || []).length > 0 || (selectedTrace.verifierFlags || []).length > 0) && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {(selectedTrace.actionTypes || []).map((act, idx) => (
                      <span key={`act-${idx}`} className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-mono">
                        action:{act}
                      </span>
                    ))}
                    {(selectedTrace.verifierFlags || []).map((flg, idx) => (
                      <span key={`flg-${idx}`} className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 text-[10px] font-mono">
                        verifier:{flg}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white rounded-xl p-3.5 border border-slate-200">
                <div className="font-bold text-slate-700 mb-2">3. Chuỗi gọi Công cụ (ReAct Tools & Lỗi thực thi)</div>
                {(selectedTrace.calledTools || []).length === 0 ? (
                  <p className="text-slate-400">Không có tool nào được gọi trong lượt này.</p>
                ) : (
                  <div className="space-y-1.5">
                    {selectedTrace.calledTools.map((ct, i) => (
                      <div key={i} className="px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-100 space-y-1">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-bold text-slate-800">#{i + 1} {ct.name}</span>
                            {!ct.ok && ct.errorCode && (
                              <span className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-bold">
                                {ct.errorCode}
                              </span>
                            )}
                          </div>
                          <span className="text-slate-500 tabular-nums">{ct.latencyMs || 0} ms</span>
                        </div>
                        {ct.argsSig && (
                          <pre className="text-[10px] font-mono bg-white border border-slate-200 rounded px-2 py-1 text-slate-600 overflow-x-auto max-h-24 whitespace-pre-wrap break-all">
                            {ct.argsSig}
                          </pre>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white rounded-xl p-3.5 border border-slate-200">
                <div className="font-bold text-slate-700 mb-1">4. Phản hồi Quanta & Chẩn đoán tự động</div>
                <p className="text-slate-700 whitespace-pre-wrap mb-2">{selectedTrace.assistantReply}</p>
                <div className="text-[11px] px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">
                  <strong>Chẩn đoán:</strong> {selectedTrace.diagnosisNote}
                </div>
              </div>
            </div>

            <div className="px-5 py-3.5 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2.5">
              <button
                type="button"
                disabled={busyAction || selectedTrace.frozenInGate}
                data-testid="admin-obs-trace-freeze-btn"
                onClick={() => void handleFreeze(selectedTrace.id)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
              >
                {selectedTrace.frozenInGate ? <Lock className="w-3.5 h-3.5" /> : <Pin className="w-3.5 h-3.5" />}
                {selectedTrace.frozenInGate ? 'Đã ghim vào Gate' : 'Ghim vào Bài Test Kiểm Duyệt'}
              </button>

              <div className="flex items-center gap-2">
                <input
                  type="text"
                  data-testid="admin-obs-trace-fixed-version-input"
                  value={fixedVerInput}
                  onChange={(e) => setFixedVerInput(e.target.value)}
                  placeholder="vd: v3.4"
                  className="w-24 px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white"
                />
                <button
                  type="button"
                  disabled={busyAction}
                  data-testid="admin-obs-trace-resolve-btn"
                  onClick={() => void handleResolve(selectedTrace.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
                >
                  {selectedTrace.resolutionStatus === 'FIXED' ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Wrench className="w-3.5 h-3.5" />}
                  Đánh dấu Đã Fix
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
