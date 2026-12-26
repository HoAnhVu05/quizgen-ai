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

  const loadVersions = useCallback(async (opts?: { silent?: boolean }) => {
    if (!book?.id) return;
    if (!opts?.silent) setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${book.id}/versions`);
      if (res.ok) {
        const data = await res.json();
        const nextList: BookVersionNode[] = Array.isArray(data?.versions) ? data.versions : [];
        const prevActive = prevActiveIdsRef.current;
        const becameReady = nextList.some((v) => prevActive.has(v.id) && v.status === 'ready');
        prevActiveIdsRef.current = new Set(
          nextList.filter((v) => ACTIVE_POLL_STATUSES.has(String(v.status || '').toLowerCase())).map((v) => v.id)
        );
        setVersions(nextList);
        setCanSetDefault(Boolean(data?.canSetDefault));
        if (becameReady) {
          void onRefreshDocuments();
        }
      }
    } catch {
      if (!opts?.silent) {
        onShowToast('error', 'Không thể tải Đời sách', 'Vui lòng thử lại sau ít giây.');
      }
    } finally {
      if (!opts?.silent) setLoading(false);
    }
  }, [book?.id, onRefreshDocuments, onShowToast]);

  useEffect(() => {
    if (book?.id) {
      void loadVersions();
    } else {
      prevActiveIdsRef.current = new Set();
    }
  }, [book?.id, refreshTick, loadVersions]);

  const hasActiveProcessing = versions.some((v) =>
    ACTIVE_POLL_STATUSES.has(String(v.status || '').toLowerCase())
  );

  useEffect(() => {
    if (!book?.id || !hasActiveProcessing) return;
    const timer = window.setInterval(() => {
      void loadVersions({ silent: true });
    }, 2500);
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
    errorMessage: ver.errorMessage || undefined,
    ocrMeta: ver.ocrMeta || undefined,
    similarMeta: ver.similarMeta || undefined,
  });

  const handleSetDefault = async (ver: BookVersionNode) => {
    setBusyId(ver.id);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'set_default_version',
        documentId: ver.id,
        documentName: ver.name,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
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
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${ver.id}/share`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          is_shared: nextShared,
          sharing_scope: nextShared ? 'department' : 'private',
          apply_scope: 'version',
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        onShowToast('error', 'Không thể đổi chia sẻ', data?.detail || 'Vui lòng thử lại.');
        return;
      }
      onShowToast(
        'success',
        nextShared ? `Đã chia sẻ v${ver.versionNumber}` : `Đã đặt riêng tư v${ver.versionNumber}`,
        data?.message || (nextShared ? 'Phiên bản này đã hiển thị trên Thư viện dùng chung.' : 'Chỉ riêng bạn xem được phiên bản này.')
      );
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
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${ver.id}/cancel`, { method: 'POST' });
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
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${ver.id}/retry`, { method: 'POST' });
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

  const sortedLiveSiblings = [...versions].sort(
    (a, b) => Number(a.versionNumber || 0) - Number(b.versionNumber || 0)
  );
  const maxVersionNumber = versions.reduce(
    (max, item) => Math.max(max, Number(item.versionNumber || 0)),
    Number(book.versionNumber || 0)
  );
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
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-5xl w-full max-h-[88vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
              <GitBranch className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-extrabold text-slate-900">Đời Sách &amp; Các Phiên Bản Độc Lập</h3>
              <p className="text-[11px] text-slate-500 truncate">{book.name}</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="textbook-lineage-close-btn"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-4 flex-1">
          <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-xs text-slate-600 leading-relaxed">
            Mỗi phiên bản (<strong>v1, v2, v3...</strong>) được lưu thành một học liệu độc lập. Bạn có thể bật/tắt chia sẻ Thư viện riêng từng đời hoặc dùng bất kỳ bản nào để sinh đề.
            {!canSetDefault && (
              <span className="block mt-1 text-slate-500">
                Lưu ý: Chỉ chủ sở hữu tệp gốc mới có quyền đổi chia sẻ hoặc đặt bản mặc định.
              </span>
            )}
          </div>

          {loading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
              <span>Đang tải danh sách các phiên bản...</span>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[11px]">
                    <th className="py-2.5 px-4">Tài liệu</th>
                    <th className="py-2.5 px-3">Quy mô</th>
                    <th className="py-2.5 px-3">Quyền riêng tư</th>
                    <th className="py-2.5 px-3">Trạng thái</th>
                    <th className="py-2.5 px-4 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {versions.map((ver) => (
                    <BookLineageVersionCard
                      key={ver.id}
                      ver={ver}
                      canSetDefault={canSetDefault}
                      busyId={busyId}
                      onPreview={(v) => onViewOriginalDocument(toTextbookPayload(v))}
                      onInspectChunks={onInspectChunks ? (v) => onInspectChunks(toTextbookPayload(v)) : undefined}
                      onDownload={(v) => {
                        void downloadFileSafely(v.name, `${API_BASE}/documents/documents/${v.id}/download`, onShowToast);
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
                </tbody>
              </table>
            </div>
          )}

          {canSetDefault && (
            <div className="p-4 rounded-2xl bg-teal-50/40 border border-teal-200/80 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold text-slate-800">Nạp phiên bản cải tiến tiếp theo</span>
                <span className="text-[10px] font-semibold text-[#008689]">Không tốn slot hạn mức</span>
              </div>
              <input
                type="text"
                data-testid="textbook-lineage-note-input"
                value={versionNote}
                onChange={(e) => setVersionNote(e.target.value)}
                placeholder="Ghi chú thay đổi (VD: Cập nhật chương 5 và sửa lỗi chính tả)..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs focus:outline-none focus:ring-2 focus:ring-[#008689]"
              />
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.docx,.pptx,.txt"
                data-testid="textbook-lineage-upload-input"
                onChange={(e) => void handleSelectVersionFile(e)}
                className="hidden"
              />
              <button
                type="button"
                data-testid="textbook-lineage-upload-btn"
                disabled={uploadingNew}
                onClick={() => fileRef.current?.click()}
                className="w-full py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                {uploadingNew ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                <span>Chọn tệp để nạp phiên bản mới v{nextVersionNumber}</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
