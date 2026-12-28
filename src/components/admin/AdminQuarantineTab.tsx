import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  FileWarning,
  Loader2,
  RefreshCw,
  Search,
  ShieldCheck,
  ShieldOff,
  UserX,
  X,
} from 'lucide-react';
import apiClient from '../../services/apiClient';
import { AdminDocumentReportsPanel } from './AdminDocumentReportsPanel';
import { AdminQuarantineRowCard, QuarantineItem } from './AdminQuarantineRowCard';
import { ModerationViolationModal } from '../common/ModerationViolationModal';

export type { QuarantineItem };

export interface QuarantineSummary {
  total: number;
  appealingCount: number;
  quarantinedCount: number;
  rejectedCount?: number;
  nsfwCount: number;
  lockedUsersCount: number;
}

export interface AdminQuarantineTabProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onPendingCountChange?: (count: number) => void;
  onApprovedReingest?: () => void;
}

export const AdminQuarantineTab: React.FC<AdminQuarantineTabProps> = ({
  onShowToast,
  onPendingCountChange,
  onApprovedReingest,
}) => {
  const [filterStatus, setFilterStatus] = useState<'all' | 'appealing' | 'quarantined' | 'rejected_final' | 'nsfw' | 'reports'>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [openReportCount, setOpenReportCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<QuarantineItem[]>([]);
  const [summary, setSummary] = useState<QuarantineSummary>({
    total: 0,
    appealingCount: 0,
    quarantinedCount: 0,
    nsfwCount: 0,
    lockedUsersCount: 0,
  });
  const [busyId, setBusyId] = useState<string | null>(null);
  const [reviewModal, setReviewModal] = useState<{ item: QuarantineItem; decision: 'reject_purge' | 'reject_and_lock' } | null>(null);
  const [reviewNote, setReviewNote] = useState('');
  const [inspectTarget, setInspectTarget] = useState<{ id: string; name: string; page?: number | null } | null>(null);

  const loadQueue = useCallback(async () => {
    const queryFilter = filterStatus === 'reports' ? 'all' : filterStatus;
    setLoading(true);
    try {
      const [data, repRes] = await Promise.all([
        apiClient.get<{ summary?: QuarantineSummary; items?: QuarantineItem[] }>(
          `/documents/admin/quarantine?filter_status=${queryFilter}`
        ),
        apiClient.get<{ openCount?: number }>('/documents/reports?status_filter=open').catch(() => ({ openCount: 0 })),
      ]);
      const nextSummary = data?.summary || {
        total: 0,
        appealingCount: 0,
        quarantinedCount: 0,
        nsfwCount: 0,
        lockedUsersCount: 0,
      };
      setSummary(nextSummary);
      setItems(Array.isArray(data?.items) ? data.items : []);
      if (typeof repRes?.openCount === 'number') setOpenReportCount(repRes.openCount);
      onPendingCountChange?.(nextSummary.appealingCount || 0);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tải Khu cách ly', err?.message || 'Không thể tải danh sách kiểm duyệt.');
    } finally {
      setLoading(false);
    }
  }, [filterStatus, onPendingCountChange, onShowToast]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  const visibleItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter((it) =>
      `${it.name} ${it.userEmail} ${it.userName} ${it.id}`.toLowerCase().includes(q)
    );
  }, [items, searchQuery]);

  const runReviewAction = async (
    item: QuarantineItem,
    decision: 'approve_reingest' | 'reject_purge' | 'reject_and_lock' | 'unlock_user',
    noteText = ''
  ) => {
    setBusyId(item.id);
    try {
      const res = await apiClient.post<{ message?: string }>(`/documents/admin/quarantine/${item.id}/review`, {
        decision,
        note: noteText,
      });
      onShowToast?.('success', 'Đã xử lý hồ sơ cách ly', res?.message || 'Cập nhật thành công.');
      if (decision === 'approve_reingest') onApprovedReingest?.();
      await loadQueue();
    } catch (err: any) {
      onShowToast?.('error', 'Thao tác thất bại', err?.message || 'Không thể xử lý hồ sơ này.');
    } finally {
      setBusyId(null);
    }
  };

  const handleClearUserCooldown = async (item: QuarantineItem) => {
    if (!item.userId) return;
    setBusyId(item.id);
    try {
      const res = await apiClient.post<{ message?: string }>(
        `/documents/admin/quarantine/users/${item.userId}/clear-cooldown`,
        { unlockAccount: true }
      );
      onShowToast?.('success', 'Đã gỡ Cooldown & Strike', res?.message || 'Đã xóa điểm vi phạm.');
      await loadQueue();
    } catch (err: any) {
      onShowToast?.('error', 'Thao tác thất bại', err?.message || 'Không thể gỡ Cooldown người dùng.');
    } finally {
      setBusyId(null);
    }
  };

  const kpiCards = [
    {
      id: 'appealing' as const,
      testId: 'admin-quarantine-kpi-appealing-btn',
      label: 'Khiếu nại chờ duyệt',
      value: summary.appealingCount,
      sub: 'Ưu tiên kiểm tra & nạp lại',
      icon: FileWarning,
      dot: 'bg-violet-500',
    },
    {
      id: 'quarantined' as const,
      testId: 'admin-quarantine-kpi-quarantined-btn',
      label: 'Đang trong Khu cách ly',
      value: summary.quarantinedCount,
      sub: 'Chưa vào RAG • Dọn sau 30 ngày',
      icon: ShieldOff,
      dot: 'bg-amber-400',
    },
    {
      id: 'nsfw' as const,
      testId: 'admin-quarantine-kpi-nsfw-btn',
      label: 'Cảnh báo 18+ / Spam',
      value: summary.nsfwCount,
      sub: 'Vi phạm mức độ cao',
      icon: AlertTriangle,
      dot: 'bg-rose-500',
    },
    {
      id: 'all' as const,
      testId: 'admin-quarantine-kpi-locked-btn',
      label: 'TK đang bị khóa',
      value: summary.lockedUsersCount,
      sub: 'Vượt ngưỡng Strike 24h',
      icon: UserX,
      dot: 'bg-slate-400',
    },
  ];

  const tabs = [
    { id: 'all', label: `Tất cả (${summary.total})`, testId: 'admin-quarantine-filter-all-btn' },
    { id: 'appealing', label: `Khiếu nại (${summary.appealingCount})`, testId: 'admin-quarantine-filter-appealing-btn' },
    { id: 'nsfw', label: `18+ / Spam (${summary.nsfwCount})`, testId: 'admin-quarantine-filter-nsfw-btn' },
    { id: 'quarantined', label: `Mới chặn (${summary.quarantinedCount})`, testId: 'admin-quarantine-filter-quarantined-btn' },
    { id: 'rejected_final', label: `Đã từ chối (${summary.rejectedCount ?? 0})`, testId: 'admin-quarantine-filter-rejected-btn' },
    { id: 'reports', label: `Báo cáo (${openReportCount})`, testId: 'admin-quarantine-filter-reports-btn' },
  ] as const;

  return (
    <div className="space-y-4">
      {/* KPI Cards — Academic Modern neutral cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {kpiCards.map((kpi) => {
          const Icon = kpi.icon;
          const active = filterStatus === kpi.id && kpi.id !== 'all';
          return (
            <button
              key={kpi.testId}
              type="button"
              data-testid={kpi.testId}
              onClick={() => setFilterStatus(kpi.id)}
              className={`text-left bg-white rounded-2xl p-4 border transition-colors cursor-pointer ${
                active ? 'border-[#008689] ring-1 ring-[#008689]/20' : 'border-[#E5EDF5] hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-600">
                  <span className={`w-1.5 h-1.5 rounded-full ${kpi.dot}`} />
                  <span>{kpi.label}</span>
                </span>
                <Icon className="w-4 h-4 text-slate-400 shrink-0" />
              </div>
              <p className="text-2xl font-black text-[#142B45] mt-1.5 tabular-nums">{kpi.value}</p>
              <p className="text-[10.5px] text-slate-400 mt-0.5">{kpi.sub}</p>
            </button>
          );
        })}
      </div>

      {/* Segmented Filter Bar + Search */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1 bg-slate-100/80 p-1 rounded-xl w-fit max-w-full">
          {tabs.map((f) => (
            <button
              key={f.id}
              type="button"
              data-testid={f.testId}
              onClick={() => setFilterStatus(f.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer whitespace-nowrap ${
                filterStatus === f.id
                  ? 'bg-white text-[#008689] shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {filterStatus !== 'reports' && (
            <div className="relative flex-1 sm:flex-none">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                data-testid="admin-quarantine-search-input"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm tên file, email..."
                className="h-8 pl-8 pr-3 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689] w-full sm:w-56"
              />
            </div>
          )}
          <button
            type="button"
            data-testid="admin-quarantine-refresh-btn"
            onClick={() => void loadQueue()}
            disabled={loading}
            className="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer shrink-0"
            title="Làm mới danh sách"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-[#008689]' : 'text-slate-500'}`} />
            <span className="hidden sm:inline">Làm mới</span>
          </button>
        </div>
      </div>

      {/* Content */}
      {filterStatus === 'reports' ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <AdminDocumentReportsPanel
            onShowToast={onShowToast}
            onReportCountChange={setOpenReportCount}
            onDocumentsMutated={() => {
              onApprovedReingest?.();
              void loadQueue();
            }}
          />
        </div>
      ) : loading ? (
        <div className="bg-white border border-slate-200 rounded-2xl py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải hàng đợi Khu cách ly...</span>
        </div>
      ) : visibleItems.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-2xl py-12 text-center space-y-2 text-slate-400">
          <ShieldCheck className="w-8 h-8 mx-auto text-emerald-500/70" />
          <p className="text-xs font-semibold">Không có tài liệu nào đang nằm trong danh sách này.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {visibleItems.map((item) => (
            <AdminQuarantineRowCard
              key={item.id}
              item={item}
              busy={busyId === item.id}
              onInspectEvidence={(target, page) =>
                setInspectTarget({ id: target.id, name: target.name, page: page ?? null })
              }
              onApproveReingest={(target) => void runReviewAction(target, 'approve_reingest')}
              onRequestReject={(target) => {
                setReviewNote('');
                setReviewModal({ item: target, decision: 'reject_purge' });
              }}
              onToggleLock={(target, isLocked) => {
                if (isLocked) {
                  void runReviewAction(target, 'unlock_user');
                } else {
                  setReviewNote('');
                  setReviewModal({ item: target, decision: 'reject_and_lock' });
                }
              }}
              onClearCooldown={(target) => void handleClearUserCooldown(target)}
            />
          ))}
        </div>
      )}

      {/* Shared Inline Violation Modal (replaces auto-downloading .docx guard) */}
      <ModerationViolationModal
        documentId={inspectTarget?.id || null}
        documentName={inspectTarget?.name}
        initialFocusPage={inspectTarget?.page ?? null}
        onClose={() => setInspectTarget(null)}
        onShowToast={onShowToast}
      />

      {/* Reject / Lock Modal */}
      {reviewModal && (
        <div
          data-testid="admin-quarantine-review-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4"
        >
          <div className="bg-white max-w-md w-full rounded-2xl border border-slate-200 shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 bg-rose-50/70">
              <div className="flex items-center gap-2 text-rose-800">
                <FileWarning className="w-4 h-4" />
                <h4 className="text-xs font-extrabold uppercase tracking-wide">
                  {reviewModal.decision === 'reject_and_lock'
                    ? 'Từ chối tệp & Khóa tài khoản vi phạm'
                    : 'Xác nhận từ chối vĩnh viễn & Xóa rác'}
                </h4>
              </div>
              <button
                type="button"
                data-testid="admin-quarantine-review-modal-close-btn"
                onClick={() => setReviewModal(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3">
              <p className="text-xs text-slate-600">
                Tài liệu: <strong>{reviewModal.item.name}</strong> ({reviewModal.item.userEmail})
              </p>
              <textarea
                data-testid="admin-quarantine-review-modal-note-input"
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
                rows={3}
                placeholder="Nhập lý do/ghi chú phản hồi cho người dùng (không bắt buộc)..."
                className="w-full px-3 py-2 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-rose-400"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  data-testid="admin-quarantine-review-modal-cancel-btn"
                  onClick={() => setReviewModal(null)}
                  className="h-8 px-3.5 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="button"
                  data-testid="admin-quarantine-review-modal-confirm-btn"
                  onClick={() => {
                    const target = reviewModal;
                    const note = reviewNote;
                    setReviewModal(null);
                    void runReviewAction(target.item, target.decision, note);
                  }}
                  className="h-8 px-4 rounded-lg text-xs font-semibold bg-rose-600 hover:bg-rose-700 text-white cursor-pointer"
                >
                  {reviewModal.decision === 'reject_and_lock' ? 'Xác nhận Xóa & Khóa TK' : 'Xác nhận Từ chối & Xóa'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default AdminQuarantineTab;
