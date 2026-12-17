import React, { useCallback, useEffect, useState } from 'react';
import {
  ShieldCheck,
  Eye,
  Trash2,
  Lock,
  Unlock,
  RefreshCw,
  Loader2,
  AlertTriangle,
  FileWarning,
  CheckCircle2,
  X,
} from 'lucide-react';
import apiClient, { resolveApiUrl } from '../../services/apiClient';
import { AdminDocumentReportsPanel } from './AdminDocumentReportsPanel';

export interface QuarantineItem {
  id: string;
  userId: string;
  userEmail: string;
  userName: string;
  userRole: string;
  userStatus: string;
  strikePoints24h: number;
  isCooldownActive?: boolean;
  cooldownRemainingSeconds?: number;
  cooldownUntil?: string | null;
  name: string;
  size: string;
  status: string;
  moderationStatus: string;
  moderationCategory: string;
  moderationReason: string;
  moderationConfidence?: number | null;
  appealStatus?: string | null;
  appealReason?: string | null;
  appealedAt?: string | null;
  reviewedBy?: string | null;
  adminReviewNote?: string | null;
  hasPhysicalFile: boolean;
  scanLanguage?: string;
  createdAt: string;
}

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

const CATEGORY_LABELS: Record<string, { label: string; cls: string }> = {
  nsfw_explicit: { label: 'Nội dung 18+ / Nhạy cảm', cls: 'bg-rose-100 text-rose-800 border-rose-200' },
  harmful_spam: { label: 'Spam / Độc hại', cls: 'bg-rose-100 text-rose-800 border-rose-200' },
  spam_ads_scam: { label: 'Quảng cáo / Cờ bạc / Lừa đảo', cls: 'bg-rose-100 text-rose-800 border-rose-200' },
  repeat_evasion_similar: { label: 'Tái tải đối phó tệp cấm', cls: 'bg-rose-100 text-rose-800 border-rose-200' },
  manga_comic: { label: 'Truyện tranh / Manga', cls: 'bg-amber-100 text-amber-800 border-amber-200' },
  fiction_novel: { label: 'Tiểu thuyết giải trí', cls: 'bg-amber-100 text-amber-800 border-amber-200' },
  personal_pii_junk: { label: 'Hồ sơ cá nhân / CCCD / CV', cls: 'bg-orange-100 text-orange-800 border-orange-200' },
  invoice_receipt_form: { label: 'Hóa đơn / Biểu mẫu hành chính', cls: 'bg-orange-100 text-orange-800 border-orange-200' },
  technical_junk: { label: 'Log máy chủ / Dữ liệu thô', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  lifestyle_junk: { label: 'Đời sống / Giải trí phi học thuật', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  news_media: { label: 'Tin tức báo chí đại chúng', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  reviews_lyrics_chatter: { label: 'Lời bài hát / Tán gẫu mạng', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  unrelated_junk: { label: 'Phi học thuật / Rác', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  empty_unreadable: { label: 'Rỗng / Không đọc được', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  academic_reference: { label: 'Cần Admin hậu kiểm', cls: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
};

export const AdminQuarantineTab: React.FC<AdminQuarantineTabProps> = ({
  onShowToast,
  onPendingCountChange,
  onApprovedReingest,
}) => {
  const [filterStatus, setFilterStatus] = useState<'all' | 'appealing' | 'quarantined' | 'rejected_final' | 'nsfw' | 'reports'>('all');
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

  // React modals (không dùng window.confirm / window.prompt)
  const [reviewModal, setReviewModal] = useState<{
    item: QuarantineItem;
    decision: 'reject_purge' | 'reject_and_lock';
  } | null>(null);
  const [reviewNote, setReviewNote] = useState('');
  const [nsfwPreviewGuard, setNsfwPreviewGuard] = useState<QuarantineItem | null>(null);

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
      if (typeof repRes?.openCount === 'number') {
        setOpenReportCount(repRes.openCount);
      }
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

  const openFilePreviewDirect = async (item: QuarantineItem) => {
    const lowerName = (item.name || '').toLowerCase();
    const isInlineViewable = lowerName.endsWith('.pdf') || lowerName.endsWith('.txt');
    const previewWin = isInlineViewable ? window.open('about:blank', '_blank') : null;
    try {
      const url = resolveApiUrl(`/api/v1/documents/admin/quarantine/${encodeURIComponent(item.id)}/preview`);
      const res = await apiClient.fetch(url);
      if (!res.ok) {
        let errMsg = `Không thể mở tệp cách ly (HTTP ${res.status}).`;
        try {
          const payload = await res.json();
          if (payload?.detail) errMsg = String(payload.detail);
        } catch {}
        throw new Error(errMsg);
      }
      const rawBlob = await res.blob();
      const mimeType = lowerName.endsWith('.pdf')
        ? 'application/pdf'
        : lowerName.endsWith('.txt')
        ? 'text/plain;charset=utf-8'
        : rawBlob.type || 'application/octet-stream';
      const typedBlob = new Blob([rawBlob], { type: mimeType });
      const blobUrl = URL.createObjectURL(typedBlob);

      if (isInlineViewable && previewWin && !previewWin.closed) {
        previewWin.location.href = blobUrl;
      } else {
        if (previewWin && !previewWin.closed) previewWin.close();
        const link = document.createElement('a');
        link.href = blobUrl;
        if (!isInlineViewable) {
          link.download = item.name || `${item.id}.docx`;
        } else {
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
        }
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
      }
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    } catch (err: any) {
      if (previewWin && !previewWin.closed) previewWin.close();
      onShowToast?.('error', 'Không thể mở tệp cách ly', err?.message || 'Tệp gốc không còn khả dụng.');
    }
  };

  const handleRequestPreview = (item: QuarantineItem) => {
    if (['nsfw_explicit', 'harmful_spam', 'spam_ads_scam'].includes(item.moderationCategory)) {
      setNsfwPreviewGuard(item);
      return;
    }
    void openFilePreviewDirect(item);
  };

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
      if (decision === 'approve_reingest') {
        onApprovedReingest?.();
      }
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
      onShowToast?.('success', 'Đã gỡ Cooldown & Strike', res?.message || 'Đã xóa điểm vi phạm và gỡ tạm khóa upload.');
      await loadQueue();
    } catch (err: any) {
      onShowToast?.('error', 'Thao tác thất bại', err?.message || 'Không thể gỡ Cooldown người dùng.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white border border-purple-200/80 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold text-purple-700 uppercase tracking-wide">Khiếu nại chờ duyệt</p>
          <p className="text-2xl font-black text-purple-900 mt-1 tabular-nums">{summary.appealingCount}</p>
          <p className="text-[10.5px] text-slate-500 mt-0.5">Ưu tiên kiểm tra &amp; nạp lại ngay</p>
        </div>
        <div className="bg-white border border-amber-200/80 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold text-amber-700 uppercase tracking-wide">Đang trong Khu cách ly</p>
          <p className="text-2xl font-black text-amber-900 mt-1 tabular-nums">{summary.quarantinedCount}</p>
          <p className="text-[10.5px] text-slate-500 mt-0.5">Chưa vào RAG • Tự dọn sau 30 ngày</p>
        </div>
        <div className="bg-white border border-rose-200/80 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold text-rose-700 uppercase tracking-wide">Cảnh báo 18+ / Spam</p>
          <p className="text-2xl font-black text-rose-900 mt-1 tabular-nums">{summary.nsfwCount}</p>
          <p className="text-[10.5px] text-slate-500 mt-0.5">Điểm Strike cao / Nguy cơ phá hoại</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold text-slate-600 uppercase tracking-wide">TK đang bị khóa bởi AI</p>
          <p className="text-2xl font-black text-slate-900 mt-1 tabular-nums">{summary.lockedUsersCount}</p>
          <p className="text-[10.5px] text-slate-500 mt-0.5">Tự khóa khi vượt ngưỡng Strike 24h</p>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { id: 'all', label: `Tất cả (${summary.total})`, testId: 'admin-quarantine-filter-all-btn' },
                { id: 'appealing', label: `Đang khiếu nại (${summary.appealingCount})`, testId: 'admin-quarantine-filter-appealing-btn' },
                { id: 'nsfw', label: `18+ / Spam nặng (${summary.nsfwCount})`, testId: 'admin-quarantine-filter-nsfw-btn' },
                { id: 'quarantined', label: `Mới bị chặn (${summary.quarantinedCount})`, testId: 'admin-quarantine-filter-quarantined-btn' },
                { id: 'rejected_final', label: `Đã từ chối (${summary.rejectedCount ?? 0})`, testId: 'admin-quarantine-filter-rejected-btn' },
                { id: 'reports', label: `Báo cáo Thư viện (${openReportCount})`, testId: 'admin-quarantine-filter-reports-btn' },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                type="button"
                data-testid={f.testId}
                onClick={() => setFilterStatus(f.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer border ${
                  filterStatus === f.id
                    ? 'bg-[#008689] text-white border-[#008689]'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            data-testid="admin-quarantine-refresh-btn"
            onClick={() => void loadQueue()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-[#008689]' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>

        {filterStatus === 'reports' ? (
          <AdminDocumentReportsPanel
            onShowToast={onShowToast}
            onReportCountChange={setOpenReportCount}
            onDocumentsMutated={() => {
              onApprovedReingest?.();
              void loadQueue();
            }}
          />
        ) : loading ? (
          <div className="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
            <span>Đang tải hàng đợi Khu cách ly...</span>
          </div>
        ) : items.length === 0 ? (
          <div className="py-12 text-center space-y-2 text-slate-400">
            <ShieldCheck className="w-8 h-8 mx-auto text-emerald-500/70" />
            <p className="text-xs font-semibold">Không có tài liệu nào đang nằm trong danh sách này.</p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {items.map((item) => {
              const cat = CATEGORY_LABELS[item.moderationCategory] || CATEGORY_LABELS.unrelated_junk;
              const isLocked = item.userStatus === 'locked';
              const isCooldown = Boolean(item.isCooldownActive && (item.cooldownRemainingSeconds || 0) > 0);
              const cdMinsLeft = Math.max(1, Math.ceil((item.cooldownRemainingSeconds || 0) / 60));
              const hasActivePenalty = isLocked || isCooldown || item.strikePoints24h > 0;
              return (
                <div
                  key={item.id}
                  data-doc-id={item.id}
                  data-testid={`admin-quarantine-row-${item.id}`}
                  className="py-4 flex flex-col xl:flex-row xl:items-center justify-between gap-4"
                >
                  <div className="space-y-1.5 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold border ${cat.cls}`}>
                        {cat.label}
                      </span>
                      {item.status === 'appealing' && (
                        <span className="px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-purple-100 text-purple-800 border border-purple-200">
                          Đang khiếu nại chờ duyệt
                        </span>
                      )}
                      {item.status === 'rejected_final' && (
                        <span className="px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-slate-200 text-slate-700">
                          Đã từ chối &amp; xóa rác
                        </span>
                      )}
                      {item.moderationConfidence != null && (
                        <span className="text-[10.5px] font-mono text-slate-500">
                          Độ tin cậy AI: {item.moderationConfidence}%
                        </span>
                      )}
                    </div>

                    <p className="text-sm font-extrabold text-slate-900 break-words">
                      <span className="break-all">{item.name}</span>{' '}
                      <span className="inline-block whitespace-nowrap text-[11px] font-mono font-normal text-slate-400">
                        ({item.id} • {item.size} • {item.createdAt})
                      </span>
                    </p>

                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
                      <span>
                        Người tải: <strong>{item.userName}</strong> ({item.userEmail})
                      </span>
                      <span>•</span>
                      <span
                        className={`font-bold ${
                          item.strikePoints24h >= 3 ? 'text-rose-600' : item.strikePoints24h > 0 ? 'text-amber-700' : 'text-slate-500'
                        }`}
                      >
                        Strike 24h: {item.strikePoints24h} điểm
                      </span>
                      {isLocked ? (
                        <span className="px-2 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                          TK đang bị KHÓA
                        </span>
                      ) : isCooldown ? (
                        <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 text-[10px] font-bold">
                          Cooldown tải lên: {cdMinsLeft} phút
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold">
                          TK Đang mở
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-rose-700 bg-rose-50/70 border border-rose-100 rounded-lg px-2.5 py-1.5">
                      <strong>Lý do chặn:</strong> {item.moderationReason}
                    </p>

                    {item.appealReason && (
                      <p className="text-xs text-purple-900 bg-purple-50 border border-purple-200 rounded-lg px-2.5 py-1.5">
                        <strong>Giải trình của người dùng ({item.appealedAt}):</strong> "{item.appealReason}"
                      </p>
                    )}

                    {item.adminReviewNote && (
                      <p className="text-[11px] text-slate-600 italic">
                        Ghi chú Admin ({item.reviewedBy}): {item.adminReviewNote}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2 shrink-0">
                    {/* Nhóm xử lý Tài liệu */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      {item.hasPhysicalFile && (
                        <>
                          <button
                            type="button"
                            data-testid={`admin-quarantine-preview-btn-${item.id}`}
                            data-doc-id={item.id}
                            onClick={() => handleRequestPreview(item)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold cursor-pointer whitespace-nowrap"
                          >
                            <Eye className="w-3.5 h-3.5" />
                            <span>Xem</span>
                          </button>

                          <button
                            type="button"
                            data-testid={`admin-quarantine-approve-btn-${item.id}`}
                            data-doc-id={item.id}
                            disabled={busyId === item.id}
                            onClick={() => void runReviewAction(item, 'approve_reingest')}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold cursor-pointer disabled:opacity-50 whitespace-nowrap"
                          >
                            {busyId === item.id ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <CheckCircle2 className="w-3.5 h-3.5" />
                            )}
                            <span>Duyệt &amp; Nạp</span>
                          </button>
                        </>
                      )}

                      {item.status !== 'rejected_final' && (
                        <button
                          type="button"
                          data-testid={`admin-quarantine-reject-btn-${item.id}`}
                          data-doc-id={item.id}
                          disabled={busyId === item.id}
                          onClick={() => {
                            setReviewNote('');
                            setReviewModal({ item, decision: 'reject_purge' });
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold cursor-pointer disabled:opacity-50 whitespace-nowrap"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Từ chối</span>
                        </button>
                      )}
                    </div>

                    <span className="hidden sm:inline-block h-5 w-px bg-slate-200" aria-hidden="true" />

                    {/* Nhóm xử lý Tài khoản & Strike */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        data-testid={`admin-quarantine-lock-btn-${item.id}`}
                        data-doc-id={item.id}
                        disabled={busyId === item.id}
                        onClick={() => {
                          if (isLocked) {
                            void runReviewAction(item, 'unlock_user');
                          } else {
                            setReviewNote('');
                            setReviewModal({ item, decision: 'reject_and_lock' });
                          }
                        }}
                        className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border text-xs font-bold cursor-pointer disabled:opacity-50 whitespace-nowrap ${
                          isLocked
                            ? 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200'
                            : 'bg-slate-800 hover:bg-slate-900 text-white border-slate-800'
                        }`}
                      >
                        {isLocked ? <Unlock className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
                        <span>{isLocked ? 'Mở khóa TK' : 'Khóa TK'}</span>
                      </button>

                      {item.userId && (
                        <button
                          type="button"
                          data-testid={`admin-quarantine-clear-cooldown-btn-${item.id}`}
                          data-doc-id={item.id}
                          disabled={busyId === item.id || !hasActivePenalty}
                          onClick={() => void handleClearUserCooldown(item)}
                          className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border text-xs font-bold whitespace-nowrap transition-colors ${
                            hasActivePenalty
                              ? 'bg-amber-50 hover:bg-amber-100 text-amber-800 border-amber-200 cursor-pointer'
                              : 'bg-slate-50 text-slate-400 border-slate-200 cursor-not-allowed'
                          } disabled:opacity-70`}
                          title={
                            hasActivePenalty
                              ? 'Gỡ Cooldown Upload & Xóa sạch điểm Strike 24h cho người dùng này'
                              : 'Tài khoản đang mở và không còn điểm Strike/Cooldown cần gỡ'
                          }
                        >
                          {hasActivePenalty ? (
                            <RefreshCw className="w-3.5 h-3.5" />
                          ) : (
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                          )}
                          <span>{hasActivePenalty ? 'Gỡ Cooldown / Strike' : 'Đã sạch Strike'}</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Modal Xác nhận cảnh báo trước khi mở tệp nhạy cảm 18+ */}
      {nsfwPreviewGuard && (
        <div
          data-testid="admin-quarantine-nsfw-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4"
        >
          <div className="bg-white max-w-md w-full rounded-2xl border border-rose-200 shadow-2xl p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-100 text-rose-700 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h4 className="text-sm font-extrabold text-slate-900">Cảnh báo nội dung nhạy cảm</h4>
                <p className="text-xs text-slate-600 leading-relaxed">
                  Tài liệu <strong>{nsfwPreviewGuard.name}</strong> đang được bộ lọc gắn cờ{' '}
                  <strong>{nsfwPreviewGuard.moderationCategory}</strong>. Bạn có chắc chắn muốn mở tệp gốc để đối chiếu?
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                data-testid="admin-quarantine-nsfw-cancel-btn"
                onClick={() => setNsfwPreviewGuard(null)}
                className="px-3.5 py-2 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-100 cursor-pointer"
              >
                Đóng
              </button>
              <button
                type="button"
                data-testid="admin-quarantine-nsfw-confirm-btn"
                onClick={() => {
                  const target = nsfwPreviewGuard;
                  setNsfwPreviewGuard(null);
                  void openFilePreviewDirect(target);
                }}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white cursor-pointer"
              >
                Vẫn mở xem đối chiếu
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Nhập ghi chú Từ chối / Khóa TK */}
      {reviewModal && (
        <div
          data-testid="admin-quarantine-review-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-xs p-4"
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
                  className="px-3.5 py-2 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-100 cursor-pointer"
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
                  className="px-4 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white cursor-pointer"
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
