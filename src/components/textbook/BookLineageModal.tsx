import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Download,
  FileText,
  GitBranch,
  Loader2,
  Star,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { TextbookFile } from '../../types';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';

export interface BookVersionNode {
  id: string;
  userId?: string;
  name: string;
  size: string;
  totalPages: number;
  chaptersCount: number;
  status: TextbookFile['status'];
  progress: number;
  lineageId: string;
  versionNumber: number;
  isActiveVersion: boolean;
  versionNote?: string;
  authorName?: string;
  isOwner?: boolean;
  uploadedAt: string;
}

export interface BookLineageModalProps {
  book: TextbookFile | null;
  onClose: () => void;
  onUseBook: (book: TextbookFile) => void;
  onViewOriginalDocument: (book: TextbookFile) => void;
  onUploadNewVersion: (files: File[], opts: { parentDocumentId: string; versionNote: string }) => Promise<void>;
  onRefreshDocuments: () => Promise<void>;
  onRequestDeleteVersion?: (book: TextbookFile) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const BookLineageModal: React.FC<BookLineageModalProps> = ({
  book,
  onClose,
  onUseBook,
  onViewOriginalDocument,
  onUploadNewVersion,
  onRefreshDocuments,
  onRequestDeleteVersion,
  onShowToast,
}) => {
  const [versions, setVersions] = useState<BookVersionNode[]>([]);
  const [canSetDefault, setCanSetDefault] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [versionNote, setVersionNote] = useState('');
  const [uploadingNew, setUploadingNew] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const loadVersions = useCallback(async () => {
    if (!book?.id) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/${book.id}/versions`);
      if (res.ok) {
        const data = await res.json();
        setVersions(Array.isArray(data?.versions) ? data.versions : []);
        setCanSetDefault(Boolean(data?.canSetDefault));
      }
    } catch {
      onShowToast('error', 'Không thể tải Đời sách', 'Vui lòng thử lại sau ít giây.');
    } finally {
      setLoading(false);
    }
  }, [book?.id, onShowToast]);

  useEffect(() => {
    if (book?.id) {
      void loadVersions();
    }
  }, [book?.id, loadVersions]);

  if (!book) return null;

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
      const data = cmdRes.data || {};
      onShowToast('success', 'Đã cập nhật bản mặc định', data?.message || `Phiên bản v${ver.versionNumber} đã trở thành bản mặc định.`);
      await loadVersions();
      await onRefreshDocuments();
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể đặt bản mặc định lúc này.');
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
      await loadVersions();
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
        className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[85vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center">
              <GitBranch className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">Đời Sách &amp; Các Phiên Bản Độc Lập</h3>
              <p className="text-[11px] text-slate-500 line-clamp-1">{book.name}</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="textbook-lineage-close-btn"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-4 flex-1">
          <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-xs text-slate-600 leading-relaxed">
            Mỗi phiên bản (<strong>v1, v2, v3...</strong>) được lưu thành một học liệu độc lập. Bạn có thể chọn bất kỳ phiên bản nào để xem hoặc sinh đề trực tiếp.
            {!canSetDefault && (
              <span className="block mt-1 text-slate-500">
                Lưu ý: Chỉ chủ sở hữu tệp gốc mới có quyền đặt phiên bản mặc định cho Đời sách này.
              </span>
            )}
          </div>

          {loading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
              <span>Đang tải dòng thời gian các phiên bản...</span>
            </div>
          ) : (
            <div className="relative pl-6 space-y-4 before:content-[''] before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-teal-100">
              {versions.map((ver) => (
                <div
                  key={ver.id}
                  data-testid={`textbook-lineage-node-${ver.id}`}
                  className={`relative rounded-2xl border p-4 transition-all ${
                    ver.isActiveVersion
                      ? 'bg-teal-50/40 border-[#008689]/40 shadow-2xs'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <span
                    className={`absolute -left-[19px] top-5 w-3.5 h-3.5 rounded-full border-2 border-white shadow-2xs ${
                      ver.isActiveVersion ? 'bg-[#008689]' : 'bg-slate-300'
                    }`}
                  />

                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-extrabold bg-slate-900 text-white font-mono">
                          v{ver.versionNumber}
                        </span>
                        {ver.isActiveVersion && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
                            <Star className="w-3 h-3 fill-emerald-600 text-emerald-600" />
                            <span>Bản mặc định</span>
                          </span>
                        )}
                        <span className="text-xs font-bold text-slate-900">{ver.name}</span>
                      </div>
                      <p className="text-[11px] text-slate-500 font-mono">
                        {ver.totalPages} trang · {ver.chaptersCount} chương · {ver.size} · {ver.uploadedAt}
                      </p>
                      {ver.versionNote && (
                        <p className="text-xs text-slate-700 bg-white/80 px-2.5 py-1 rounded-lg border border-slate-100">
                          Ghi chú: {ver.versionNote}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        data-testid={`textbook-lineage-preview-btn-${ver.id}`}
                        onClick={() => onViewOriginalDocument({ ...book, id: ver.id, name: ver.name, size: ver.size })}
                        className="px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                      >
                        <FileText className="w-3.5 h-3.5" />
                        <span>Xem file</span>
                      </button>

                      <button
                        type="button"
                        data-testid={`textbook-lineage-download-btn-${ver.id}`}
                        onClick={() => {
                          void downloadFileSafely(
                            ver.name,
                            `${API_BASE}/documents/documents/${ver.id}/download`,
                            onShowToast
                          );
                        }}
                        className="px-2.5 py-1.5 rounded-xl bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                        title="Tải xuống phiên bản này"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Tải xuống</span>
                      </button>

                      {canSetDefault && onRequestDeleteVersion && (
                        <button
                          type="button"
                          data-testid={`textbook-lineage-delete-btn-${ver.id}`}
                          onClick={() =>
                            onRequestDeleteVersion({
                              ...book,
                              id: ver.id,
                              name: ver.name,
                              size: ver.size,
                              totalPages: ver.totalPages,
                              chaptersCount: ver.chaptersCount,
                              status: ver.status,
                              lineageId: ver.lineageId,
                              versionNumber: ver.versionNumber,
                              versionCount: versions.length,
                              isActiveVersion: ver.isActiveVersion,
                            })
                          }
                          className="px-2.5 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                          title="Xóa phiên bản này"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Xóa bản này</span>
                        </button>
                      )}

                      {ver.status === 'ready' && (
                        <button
                          type="button"
                          data-testid={`textbook-lineage-use-btn-${ver.id}`}
                          onClick={() => {
                            onUseBook({
                              ...book,
                              id: ver.id,
                              name: ver.name,
                              size: ver.size,
                              totalPages: ver.totalPages,
                              chaptersCount: ver.chaptersCount,
                              status: ver.status,
                              lineageId: ver.lineageId,
                              versionNumber: ver.versionNumber,
                              isActiveVersion: ver.isActiveVersion,
                            });
                            onClose();
                          }}
                          className="px-2.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                        >
                          <span>Dùng bản này</span>
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      )}

                      {canSetDefault && !ver.isActiveVersion && ver.status === 'ready' && (
                        <button
                          type="button"
                          data-testid={`textbook-lineage-set-default-btn-${ver.id}`}
                          disabled={busyId === ver.id}
                          onClick={() => void handleSetDefault(ver)}
                          className="px-2.5 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                        >
                          {busyId === ver.id ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <CheckCircle2 className="w-3.5 h-3.5" />
                          )}
                          <span>Đặt làm bản mặc định</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {canSetDefault && (
            <div className="p-4 rounded-2xl bg-teal-50/50 border border-teal-200 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold text-slate-800">Nạp phiên bản cải tiến tiếp theo</span>
                <span className="text-[10px] font-semibold text-[#008689]">Chỉ chủ sở hữu</span>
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
