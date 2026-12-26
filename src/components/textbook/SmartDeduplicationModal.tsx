import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  ArrowRight,
  X,
  GitBranch,
  Loader2,
  Plus,
  Sparkles,
} from 'lucide-react';
import { SimilarMatchMeta, TextbookFile } from '../../types';

export interface SmartDeduplicationModalProps {
  isOpen: boolean;
  duplicateInfo: {
    type: 'exact' | 'similar_name' | 'similar_content';
    message: string;
    existingDocument: TextbookFile;
    newFileName?: string;
    pendingDocumentId?: string;
    similarMeta?: SimilarMatchMeta | null;
  } | null;
  isResolving?: boolean;
  onClose: () => void;
  onSelectExisting: (doc: TextbookFile) => void;
  onResolveSimilar?: (
    docId: string,
    action: 'attach_lineage' | 'keep_independent' | 'discard_use_existing',
    versionNote?: string
  ) => Promise<void> | void;
}

export const SmartDeduplicationModal: React.FC<SmartDeduplicationModalProps> = ({
  isOpen,
  duplicateInfo,
  isResolving = false,
  onClose,
  onSelectExisting,
  onResolveSimilar,
}) => {
  const [versionNote, setVersionNote] = useState('');

  useEffect(() => {
    setVersionNote('');
  }, [isOpen, duplicateInfo?.pendingDocumentId, duplicateInfo?.existingDocument?.id]);

  if (!isOpen || !duplicateInfo) return null;

  const doc = duplicateInfo.existingDocument;
  const isExact = duplicateInfo.type === 'exact';
  const sim = duplicateInfo.similarMeta || null;
  const isSimilarContent = duplicateInfo.type === 'similar_content' && Boolean(sim && duplicateInfo.pendingDocumentId && onResolveSimilar);
  const targetPendingId = duplicateInfo.pendingDocumentId || '';
  const isNearIdentical = Boolean(sim && sim.jaccardPct >= 95);
  const isNewEdition = Boolean(sim && sim.containmentPct >= 70 && sim.jaccardPct < 95);
  const pageDiff = sim ? Number(sim.newPageCount || 0) - Number(sim.matchedPageCount || 0) : 0;
  const pageDiffLabel = pageDiff > 0 ? ` (+${pageDiff} trang)` : pageDiff < 0 ? ` (${pageDiff} trang)` : '';
  const roundedContain = sim ? Math.round(sim.containmentPct) : 0;
  const roundedJaccard = sim ? Math.round(sim.jaccardPct) : 0;
  const roundedSim = sim ? Math.round(sim.similarityPct) : 0;
  const dedupTitle =
    isSimilarContent && sim
      ? isNearIdentical
        ? `Phát hiện giáo trình gần như giống hệt (~${roundedJaccard}%)`
        : isNewEdition
        ? 'Phát hiện phiên bản mới của giáo trình đã có'
        : `Phát hiện giáo trình tương đồng (~${roundedSim}%)`
      : isExact
      ? 'Phát hiện Giáo trình Trùng lặp (SHA-256)'
      : 'Phát hiện Giáo trình Trùng tên / Phiên bản mới';
  const dedupBadge =
    isSimilarContent && sim
      ? isNearIdentical
        ? `Giống ~${roundedJaccard}%`
        : `Chứa ${roundedContain}% bản cũ`
      : 'Sẵn sàng sử dụng';
  const dedupSubtitle =
    isSimilarContent && sim
      ? isNewEdition
        ? `Tệp mới chứa hầu hết nội dung của bản v${sim.matchedVersionNumber} kèm phần nội dung bổ sung/chỉnh sửa (độ giống tổng thể ~${roundedJaccard}%).`
        : `Tệp mới "${duplicateInfo.newFileName || 'Tải lên'}" có nội dung gần giống sách gốc v${sim.matchedVersionNumber}.`
      : isExact
      ? 'Hệ thống đã nhận diện nội dung tệp khớp 100% với tài liệu đã có.'
      : 'Tài liệu cùng tên đã có trong kho dữ liệu của Thầy/Cô.';

  return (
    <div
      data-testid="textbook-dedup-modal"
      data-doc-id={targetPendingId || doc.id}
      className="fixed inset-0 z-[65] flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-200"
    >
      <div className="relative w-full max-w-xl bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col">
        {/* Header */}
        <div className="px-6 py-5 bg-gradient-to-r from-amber-50 to-orange-50 border-b border-amber-200 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500 text-white flex items-center justify-center shrink-0 shadow-md">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-800">
                {dedupTitle}
              </h3>
              <p className="text-xs text-amber-800 mt-0.5">
                {dedupSubtitle}
              </p>
            </div>
          </div>
          <button
            data-testid="textbook-dedup-close-btn"
            type="button"
            disabled={isResolving}
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body Content */}
        <div className="p-6 space-y-4">
          <p className="text-xs text-slate-600 leading-relaxed">{duplicateInfo.message}</p>

          {/* Original Document Card */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <BookOpen className="w-5 h-5 text-[#008689] shrink-0" />
                <span className="text-xs font-bold text-slate-800 truncate">
                  {sim?.matchedDocName || doc.name}
                </span>
                {sim && (
                  <span className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-[10px] font-bold text-[#008689]">
                    <GitBranch className="w-2.5 h-2.5" />v{sim.matchedVersionNumber}
                  </span>
                )}
              </div>
              <span
                className={`text-[10px] font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                  isSimilarContent
                    ? 'bg-amber-100 text-amber-800 border border-amber-200'
                    : 'bg-emerald-100 text-emerald-800'
                }`}
              >
                {dedupBadge}
              </span>
            </div>

            {isSimilarContent && sim ? (
              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-200/80 text-[11px] text-slate-600">
                <div>
                  <span className="text-slate-400 block text-[10px]">Bản cũ (v{sim.matchedVersionNumber}):</span>
                  <span className="font-semibold text-slate-700">{sim.matchedPageCount} trang</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Bản mới:</span>
                  <span className="font-semibold text-slate-700">
                    {sim.newPageCount} trang{pageDiffLabel}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Mức khớp nội dung:</span>
                  <span className="font-semibold text-amber-700">
                    Chứa {roundedContain}% bản cũ · Tổng thể {roundedJaccard}%
                  </span>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-200/80 text-[11px] text-slate-600">
                <div>
                  <span className="text-slate-400 block text-[10px]">Dung lượng:</span>
                  <span className="font-semibold text-slate-700">{doc.size}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Số trang:</span>
                  <span className="font-semibold text-slate-700">{doc.totalPages} trang</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">Chương mục:</span>
                  <span className="font-semibold text-slate-700">{doc.chaptersCount} chương</span>
                </div>
              </div>
            )}

            {doc.uploadedAt && !isSimilarContent && (
              <p className="text-[10px] text-slate-400 pt-1">
                Thời điểm nạp: <strong className="text-slate-600">{doc.uploadedAt}</strong>
              </p>
            )}
          </div>

          {isSimilarContent && sim && (
            <div className="space-y-1.5">
              <label className="text-[11px] font-bold text-slate-700 block">
                Ghi chú phiên bản mới (tùy chọn)
              </label>
              <input
                type="text"
                data-testid="textbook-dedup-version-note-input"
                value={versionNote}
                onChange={(e) => setVersionNote(e.target.value)}
                disabled={isResolving}
                placeholder="VD: Bổ sung thêm 1 trang bài tập chương 2..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#008689]"
              />
            </div>
          )}

          {!isSimilarContent && (
            <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-teal-800 text-xs flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#008689] shrink-0" />
              <span>
                Tài liệu đã được bóc tách và nạp sẵn vào Vector Database RAG. Thầy/Cô có thể sử dụng ngay mà không mất thời gian chờ xử lý lại!
              </span>
            </div>
          )}
        </div>

        {/* Footer Actions — dùng chung 1 bộ nút cancel & use-existing (không trùng data-testid) */}
        <div className="px-6 py-4 bg-slate-50 border-t border-slate-100 flex flex-col gap-2">
          {isSimilarContent && sim && onResolveSimilar && sim.isSameOwner && (
            <button
              data-testid="textbook-dedup-attach-lineage-btn"
              type="button"
              disabled={isResolving}
              onClick={() => void onResolveSimilar(targetPendingId, 'attach_lineage', versionNote.trim() || undefined)}
              className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006d70] transition-colors shadow-sm cursor-pointer disabled:opacity-60"
            >
              {isResolving ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitBranch className="w-4 h-4" />}
              <span>Thêm làm phiên bản v{sim.nextVersionNumber} vào Đời sách</span>
            </button>
          )}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-end gap-2">
            {isSimilarContent && sim && onResolveSimilar && (
              <button
                data-testid="textbook-dedup-keep-new-btn"
                type="button"
                disabled={isResolving}
                onClick={() => void onResolveSimilar(targetPendingId, 'keep_independent', versionNote.trim() || undefined)}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-60"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Vẫn lưu thành giáo trình mới độc lập</span>
              </button>
            )}
            <button
              data-testid="textbook-dedup-cancel-btn"
              type="button"
              disabled={isResolving}
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 transition-colors cursor-pointer disabled:opacity-50"
            >
              {isSimilarContent ? 'Để sau' : 'Đóng'}
            </button>
            <button
              data-testid="textbook-dedup-use-existing-btn"
              type="button"
              disabled={isResolving}
              onClick={() => {
                if (isSimilarContent && sim && onResolveSimilar) {
                  void onResolveSimilar(targetPendingId, 'discard_use_existing');
                } else {
                  onSelectExisting(doc);
                  onClose();
                }
              }}
              className={`inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-colors shadow-sm cursor-pointer disabled:opacity-60 ${
                isSimilarContent
                  ? 'text-rose-700 bg-rose-50 border border-rose-200 hover:bg-rose-100'
                  : 'text-white bg-[#008689] hover:bg-[#006d70]'
              }`}
            >
              <span>{isSimilarContent ? 'Hủy tải lên & Dùng giáo trình đã có' : 'Dùng ngay giáo trình này'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
