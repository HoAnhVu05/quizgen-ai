import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Loader2, ShieldAlert, Trash2 } from 'lucide-react';
import apiClient from '../../services/apiClient';

export interface DocumentReportItem {
  id: string;
  documentId: string;
  documentName: string;
  reporterEmail?: string | null;
  reporterName?: string | null;
  category: string;
  reason: string;
  pageHint?: string | null;
  status: string;
  adminNote?: string | null;
  createdAt?: string | null;
  docIsShared?: boolean;
  docHasFile?: boolean;
}

export interface AdminDocumentReportsPanelProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onReportCountChange?: (openCount: number) => void;
  onDocumentsMutated?: () => void;
}

const REPORT_CATEGORY_BADGES: Record<string, string> = {
  font_or_math_error: 'Lỗi font / Công thức',
  inappropriate_18plus: 'Nghi 18+ / Phản cảm',
  junk_non_academic: 'Tài liệu rác / Manga',
  wrong_metadata_duplicate: 'Sai môn / Trùng lặp',
  other: 'Vấn đề khác',
};

export const AdminDocumentReportsPanel: React.FC<AdminDocumentReportsPanelProps> = ({
  onShowToast,
  onReportCountChange,
  onDocumentsMutated,
}) => {
  const [reports, setReports] = useState<DocumentReportItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<{ reports: DocumentReportItem[]; openCount: number }>('/documents/reports');
      setReports(Array.isArray(res?.reports) ? res.reports : []);
      onReportCountChange?.(Number(res?.openCount || 0));
    } catch (err: any) {
      onShowToast?.('error', 'Không tải được báo cáo', err?.message || 'Lỗi kết nối dịch vụ.');
    } finally {
      setLoading(false);
    }
  }, [onReportCountChange, onShowToast]);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const handleResolve = async (
    rep: DocumentReportItem,
    action: 'quarantine_revoke' | 'dismiss'
  ) => {
    setBusyId(rep.id);
    try {
      const res = await apiClient.post<{ message?: string }>(`/documents/reports/${rep.id}/resolve`, {
        action,
      });
      onShowToast?.('success', 'Đã xử lý báo cáo', res?.message || 'Cập nhật thành công.');
      if (action === 'quarantine_revoke') {
        onDocumentsMutated?.();
      }
      await loadReports();
    } catch (err: any) {
      onShowToast?.('error', 'Thao tác thất bại', err?.message || 'Không thể xử lý báo cáo.');
    } finally {
      setBusyId(null);
    }
  };

  if (loading) {
    return (
      <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
        <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
        <span>Đang tải danh sách báo cáo giáo trình từ Thư viện...</span>
      </div>
    );
  }

  if (reports.length === 0) {
    return (
      <div className="py-10 text-center space-y-2 text-slate-400">
        <CheckCircle2 className="w-8 h-8 mx-auto text-emerald-500/70" />
        <p className="text-xs font-semibold">Chưa có báo cáo vi phạm hoặc lỗi font nào từ Thư viện.</p>
      </div>
    );
  }

  return (
    <div className="divide-y divide-slate-100">
      {reports.map((rep) => {
        const isOpen = rep.status === 'open';
        const busy = busyId === rep.id;
        return (
          <div
            key={rep.id}
            data-doc-id={rep.documentId}
            className="py-3.5 flex flex-col md:flex-row md:items-center justify-between gap-3"
          >
            <div className="space-y-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                  {REPORT_CATEGORY_BADGES[rep.category] || rep.category}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-md text-[10px] font-bold ${
                    isOpen ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {isOpen ? 'Chờ xử lý' : rep.status}
                </span>
                {rep.pageHint && (
                  <span className="text-[10.5px] font-mono text-slate-500">Vị trí: {rep.pageHint}</span>
                )}
              </div>
              <p className="text-xs font-bold text-slate-900 truncate">{rep.documentName}</p>
              <p className="text-[11.5px] text-slate-700">{rep.reason}</p>
              <p className="text-[10.5px] text-slate-400">
                Người báo cáo: {rep.reporterName || rep.reporterEmail || 'Giảng viên'}
              </p>
            </div>

            {isOpen && (
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  data-testid={`admin-report-revoke-btn-${rep.id}`}
                  disabled={busy}
                  onClick={() => void handleResolve(rep, 'quarantine_revoke')}
                  className="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  <span>Thu hồi &amp; Cách ly</span>
                </button>
                <button
                  type="button"
                  data-testid={`admin-report-dismiss-btn-${rep.id}`}
                  disabled={busy}
                  onClick={() => void handleResolve(rep, 'dismiss')}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Bỏ qua</span>
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};

export default AdminDocumentReportsPanel;
