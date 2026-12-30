import React, { useCallback, useEffect, useRef, useState } from 'react';
import { GitBranch, Loader2, Upload, X } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { TextbookFile } from '../../types';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import { BookLineageVersionCard, BookVersionNode } from './BookLineageVersionCard';

export type { BookVersionNode };

const ACTIVE_POLL_STATUSES = new Set(['uploading', 'screening', 'extracting', 'embedding']);

export interface BookLineageModalProps {
  book: TextbookFile | null;
  refreshTick?: number;
  onClose: () => void;
  onUseBook: (book: TextbookFile) => void;
  onViewOriginalDocument: (book: TextbookFile) => void;
  onInspectChunks?: (book: TextbookFile) => void;
  onUploadNewVersion: (files: File[], opts: { parentDocumentId: string; versionNote: string }) => Promise<void>;
  onRefreshDocuments: () => Promise<void>;
  onRequestDeleteVersion?: (book: TextbookFile) => void;
  onShareVersion?: (book: TextbookFile) => void;
  onConfirmOcrVersion?: (book: TextbookFile) => void;
  onResolveSimilarVersion?: (book: TextbookFile) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const BookLineageModal: React.FC<BookLineageModalProps> = ({
  book,
  refreshTick = 0,
  onClose,
  onUseBook,
  onViewOriginalDocument,
  onInspectChunks,
  onUploadNewVersion,
  onRefreshDocuments,
  onRequestDeleteVersion,
  onShareVersion,
  onConfirmOcrVersion,
  onResolveSimilarVersion,
  onShowToast,
}) => {
  const [versions, setVersions] = useState<BookVersionNode[]>([]);
  const [canSetDefault, setCanSetDefault] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [versionNote, setVersionNote] = useState('');
  const [uploadingNew, setUploadingNew] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const prevActiveIdsRef = useRef<Set<string>>(new Set());
  const loadedBookIdRef = useRef<string | null>(null);
  const isFetchingVersionsRef = useRef(false);
  const loadSeqRef = useRef(0);
  const onRefreshRef = useRef(onRefreshDocuments);
  const onShowToastRef = useRef(onShowToast);
  onRefreshRef.current = onRefreshDocuments;
  onShowToastRef.current = onShowToast;

  const loadVersions = useCallback(async (opts?: { silent?: boolean }) => {
    if (!book?.id) return;
    if (opts?.silent && isFetchingVersionsRef.current) return;
    const targetBookId = book.id;
    const reqSeq = ++loadSeqRef.current;
    isFetchingVersionsRef.current = true;
    const isSilent = Boolean(opts?.silent) || loadedBookIdRef.current === targetBookId;
    if (!isSilent) setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(targetBookId)}/versions`);
      if (reqSeq !== loadSeqRef.current) return;
      if (res.ok) {
        const data = await res.json();
        if (reqSeq !== loadSeqRef.current) return;
        const nextList: BookVersionNode[] = Array.isArray(data?.versions) ? data.versions : [];
        const prevActive = prevActiveIdsRef.current;
        const becameReady = nextList.some((v) => prevActive.has(v.id) && v.status === 'ready');
        prevActiveIdsRef.current = new Set(
          nextList.filter((v) => ACTIVE_POLL_STATUSES.has(String(v.status || '').toLowerCase())).map((v) => v.id)
        );
        loadedBookIdRef.current = targetBookId;
        setVersions(nextList);
        setCanSetDefault(Boolean(data?.canSetDefault));
        if (becameReady) void onRefreshRef.current();
      }
    } catch {
      if (reqSeq === loadSeqRef.current && !isSilent) {
        onShowToastRef.current('error', 'Không thể tải Đời sách', 'Vui lòng thử lại sau ít giây.');
      }
    } finally {
      if (reqSeq === loadSeqRef.current) {
        isFetchingVersionsRef.current = false;
        if (!isSilent) setLoading(false);
      }
    }
  }, [book?.id]);

  useEffect(() => {
    if (book?.id) {
      void loadVersions({ silent: loadedBookIdRef.current === book.id });
    } else {
      loadSeqRef.current += 1;
      isFetchingVersionsRef.current = false;
      loadedBookIdRef.current = null;
      prevActiveIdsRef.current = new Set();
    }
  }, [book?.id, loadVersions]);

  useEffect(() => {
    if (!book?.id) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !uploadingNew && !busyId) {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [book?.id, uploadingNew, busyId, onClose]);

  useEffect(() => {
    if (refreshTick > 0 && book?.id) void loadVersions({ silent: true });
  }, [refreshTick, book?.id, loadVersions]);

  const hasActiveProcessing = versions.some((v) => ACTIVE_POLL_STATUSES.has(String(v.status || '').toLowerCase()));

  useEffect(() => {
    if (!book?.id || !hasActiveProcessing) return;
    const timer = window.setInterval(() => void loadVersions({ silent: true }), 2500);
    return () => window.clearInterval(timer);
  }, [book?.id, hasActiveProcessing, loadVersions]);

  if (!book) return null;

  const toTextbookPayload = (ver: BookVersionNode): TextbookFile => ({
    ...book,
    id: ver.id,
    name: ver.name,
    size: ver.size,
    totalPages: ver.totalPages,
    chaptersCount: ver.chaptersCount,
    status: ver.status,
    progress: ver.progress,
    lineageId: ver.lineageId,
    versionNumber: ver.versionNumber,
    versionCount: versions.length,
    isActiveVersion: ver.isActiveVersion,
    versionNote: ver.versionNote,
    isShared: ver.isShared,
    sharingScope: (ver.sharingScope as TextbookFile['sharingScope']) || 'private',
    isOwner: ver.isOwner ?? book.isOwner,
    userId: ver.userId ?? book.userId,
    errorMessage: ver.errorMessage || undefined,
    ocrMeta: ver.ocrMeta || undefined,
    similarMeta: ver.similarMeta || undefined,
  });

  const handleSetDefault = async (ver: BookVersionNode) => {
    setBusyId(ver.id);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'set_default_version', documentId: ver.id, documentName: ver.name,
        skipVisual: true, skipNavigate: true, silentSync: true,
      });
      if (!cmdRes.ok) {
        onShowToast('error', 'Không thể đổi bản mặc định', cmdRes.data?.detail || cmdRes.error || 'Chỉ chủ sở hữu tệp mới có quyền này.');
        return;
      }
      onShowToast('success', 'Đã cập nhật bản mặc định', cmdRes.data?.message || `Phiên bản v${ver.versionNumber} đã trở thành bản mặc định.`);
      await loadVersions({ silent: true });
      await onRefreshDocuments();
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể đặt bản mặc định lúc này.');
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleShareVersion = async (ver: BookVersionNode) => {
    const currentlyPublic = Boolean(ver.isShared) && String(ver.sharingScope || 'private').toLowerCase() !== 'private';
    const nextShared = !currentlyPublic;
    setBusyId(ver.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(ver.id)}/share`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_shared: nextShared, sharing_scope: nextShared ? 'department' : 'private', apply_scope: 'version' }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        onShowToast('error', 'Không thể đổi chia sẻ', data?.detail || 'Vui lòng thử lại.');
        return;
      }
      onShowToast('success', nextShared ? `Đã chia sẻ v${ver.versionNumber}` : `Đã đặt riêng tư v${ver.versionNumber}`, data?.message || (nextShared ? 'Phiên bản này đã hiển thị trên Thư viện dùng chung.' : 'Chỉ riêng bạn xem được phiên bản này.'));
      await loadVersions({ silent: true });
      await onRefreshDocuments();
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể cập nhật trạng thái chia sẻ phiên bản.');
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelVersion = async (ver: BookVersionNode) => {
    setBusyId(ver.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(ver.id)}/cancel`, { method: 'POST' });
      if (!res.ok) {
        onShowToast('error', 'Không thể dừng quét', 'Vui lòng thử lại sau giây lát.');
        return;
      }
      onShowToast('info', 'Đã dừng xử lý', `Đã dừng quét phiên bản v${ver.versionNumber}.`);
      await loadVersions({ silent: true });
      await onRefreshDocuments();
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể gửi lệnh dừng quét.');
    } finally {
      setBusyId(null);
    }
  };

  const handleRetryVersion = async (ver: BookVersionNode) => {
    setBusyId(ver.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(ver.id)}/retry`, { method: 'POST' });
      if (!res.ok) {
        onShowToast('error', 'Không thể quét lại', 'Vui lòng thử lại sau giây lát.');
        return;
      }
      onShowToast('info', 'Đang quét lại', `Đã đưa phiên bản v${ver.versionNumber} vào hàng đợi xử lý.`);
      await loadVersions({ silent: true });
      await onRefreshDocuments();
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể gửi lệnh quét lại.');
    } finally {
      setBusyId(null);
    }
  };

  const sortedLiveSiblings = [...versions].sort((a, b) => Number(a.versionNumber || 0) - Number(b.versionNumber || 0));
  const maxVersionNumber = versions.reduce((max, item) => Math.max(max, Number(item.versionNumber || 0)), Number(book.versionNumber || 0));
  const nextVersionNumber = Math.max(1, maxVersionNumber) + 1;
  const resolvedParentDocumentId = sortedLiveSiblings[0]?.id || book.id || book.lineageId || '';

  const handleSelectVersionFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setUploadingNew(true);
    try {
      await onUploadNewVersion([file], {
        parentDocumentId: resolvedParentDocumentId,
        versionNote: versionNote.trim() || `Cập nhật phiên bản mới (${file.name})`,
      });
      setVersionNote('');
      await loadVersions({ silent: true });
    } finally {
      setUploadingNew(false);
    }
  };

  return (
    <div
      data-testid="textbook-lineage-modal"
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[86vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
      <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
            <GitBranch className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-extrabold text-slate-900">Đời Sách &amp; Các Phiên Bản Độc Lập</h3>
            <p className="text-xs text-slate-500 truncate">{book.name}</p>
          </div>
        </div>
        <button
          type="button"
          data-testid="textbook-lineage-close-btn"
          onClick={onClose}
          className="h-9 w-9 rounded-xl inline-flex items-center justify-center text-slate-500 hover:text-slate-800 hover:bg-slate-100 cursor-pointer shrink-0"
          aria-label="Đóng hộp thoại Đời sách"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="px-5 py-3.5 overflow-y-auto space-y-3 flex-1">
        <p className="text-xs text-slate-600 leading-snug">
          Mỗi phiên bản (<strong>v1, v2...</strong>) là một học liệu độc lập — có thể bật/tắt chia sẻ Thư viện hoặc dùng riêng từng bản để sinh đề.
          {!canSetDefault && (
            <span className="ml-1 text-slate-500">(Chỉ chủ sở hữu tệp gốc mới đổi được chia sẻ hoặc bản mặc định.)</span>
          )}
        </p>

        {loading ? (
          <div className="py-8 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
            <span>Đang tải danh sách các phiên bản...</span>
          </div>
        ) : (
          <div className="relative pl-6 space-y-3 before:content-[''] before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-teal-100">
            {versions.map((ver) => (
              <BookLineageVersionCard
                key={ver.id}
                ver={ver}
                canSetDefault={canSetDefault}
                busyId={busyId}
                onPreview={(v) => onViewOriginalDocument(toTextbookPayload(v))}
                onInspectChunks={onInspectChunks ? (v) => onInspectChunks(toTextbookPayload(v)) : undefined}
                onDownload={(v) => {
                  void downloadFileSafely(v.name, `${API_BASE}/documents/documents/${encodeURIComponent(v.id)}/download`, onShowToast);
                }}
                onUse={(v) => {
                  onUseBook(toTextbookPayload(v));
                  onClose();
                }}
                onSetDefault={(v) => void handleSetDefault(v)}
                onToggleShareVersion={(v) => void handleToggleShareVersion(v)}
                onOpenShareModal={onShareVersion ? (v) => onShareVersion(toTextbookPayload(v)) : undefined}
                onRequestDelete={onRequestDeleteVersion ? (v) => onRequestDeleteVersion(toTextbookPayload(v)) : undefined}
                onCancelProcessing={(v) => void handleCancelVersion(v)}
                onRetryProcessing={(v) => void handleRetryVersion(v)}
                onConfirmOcr={onConfirmOcrVersion ? (v) => onConfirmOcrVersion(toTextbookPayload(v)) : undefined}
                onResolveSimilar={onResolveSimilarVersion ? (v) => onResolveSimilarVersion(toTextbookPayload(v)) : undefined}
              />
            ))}
          </div>
        )}

        {canSetDefault && (
          <div className="p-3.5 rounded-2xl bg-teal-50/40 border border-teal-200/80 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-extrabold text-slate-800">Nạp phiên bản cải tiến tiếp theo</span>
              <span className="text-xs font-semibold text-[#008689]">Không tốn slot hạn mức</span>
            </div>
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
              <input
                type="text"
                data-testid="textbook-lineage-note-input"
                value={versionNote}
                onChange={(e) => setVersionNote(e.target.value)}
                placeholder="Ghi chú thay đổi (VD: Cập nhật chương 5 và sửa lỗi chính tả)..."
                className="flex-1 min-w-0 h-8 px-3 rounded-xl border border-slate-200 bg-white text-[11px] focus:outline-none focus:ring-2 focus:ring-[#008689]/40"
              />
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.docx,.txt"
                data-testid="textbook-lineage-upload-input"
                onChange={(e) => void handleSelectVersionFile(e)}
                className="hidden"
              />
              <button
                type="button"
                data-testid="textbook-lineage-upload-btn"
                disabled={uploadingNew}
                onClick={() => fileRef.current?.click()}
                className="shrink-0 h-8 px-3.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-bold inline-flex items-center justify-center gap-1.5 whitespace-nowrap cursor-pointer disabled:opacity-60"
              >
                {uploadingNew ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                <span>Nạp bản mới v{nextVersionNumber}</span>
              </button>
            </div>
          </div>
        )}
      </div>
      </div>
    </div>
  );
};
