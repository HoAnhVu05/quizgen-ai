import React, { useEffect, useState } from 'react';
import { AlertTriangle, ArrowRight, BookOpen, GitBranch, Loader2, Plus, Sparkles, X } from 'lucide-react';
import { SimilarMatchMeta, TextbookFile } from '../../types';

type SimilarChoice = 'attach_lineage' | 'keep_independent' | 'discard_use_existing';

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
  onResolveSimilar?: (docId: string, action: SimilarChoice, versionNote?: string) => Promise<void> | void;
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
  const sim = duplicateInfo.similarMeta || null;
  const isExact = duplicateInfo.type === 'exact';
  const isSimilarContent =
    duplicateInfo.type === 'similar_content' && Boolean(sim && duplicateInfo.pendingDocumentId && onResolveSimilar);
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
      : 'Phát hiện giáo trình trùng tên / phiên bản mới';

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
      ? 'Hệ thống nhận diện tệp tải lên giống hệt 100% với tài liệu đã có trong kho.'
      : 'Tài liệu cùng tên đã có trong kho dữ liệu của Thầy/Cô.';

  return (
    <div
      data-testid="textbook-dedup-modal"
      data-doc-id={targetPendingId || doc.id}
      className="fixed inset-0 z-[65] flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-200"
    >
      <div className="w-full max-w-xl bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col">
        <div className="px-6 py-5 bg-gradient-to-r from-amber-50 to-orange-50 border-b border-amber-200 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500 text-white shadow-md flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-bold text-slate-900">{dedupTitle}</h3>
              <p className="text-xs text-amber-800 mt-0.5">{dedupSubtitle}</p>
            </div>
          </div>
          <button
            data-testid="textbook-dedup-close-btn"
            type="button"
            disabled={isResolving}
            onClick={onClose}
            className="p-1 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-amber-100/70 transition-colors cursor-pointer disabled:opacity-50 shrink-0"
            aria-label="Đóng hộp thoại"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4 overflow-y-auto max-h-[70vh]">
          <p className="text-xs text-slate-700 leading-relaxed">{duplicateInfo.message}</p>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <BookOpen className="w-4 h-4 text-[#008689] shrink-0" />
                <span className="text-xs font-bold text-slate-900 truncate">{sim?.matchedDocName || doc.name}</span>
                {sim && (
                  <span className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-[10px] font-bold text-[#008689]">
                    <GitBranch className="w-3 h-3" />v{sim.matchedVersionNumber}
                  </span>
                )}
              </div>
              <span
                className={`text-[10px] font-semibold px-2.5 py-0.5 rounded-full shrink-0 ${
                  isSimilarContent
                    ? 'bg-amber-100 text-amber-800 border border-amber-200'
                    : 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                }`}
              >
                {dedupBadge}
              </span>
            </div>

            {isSimilarContent && sim ? (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 border-t border-slate-200/80 text-xs text-slate-600">
                <div>
                  <span className="text-slate-500 block">Bản cũ (v{sim.matchedVersionNumber}):</span>
                  <span className="font-semibold text-slate-800">{sim.matchedPageCount} trang</span>
                </div>
                <div>
                  <span className="text-slate-500 block">Bản mới:</span>
                  <span className="font-semibold text-slate-800">{sim.newPageCount} trang{pageDiffLabel}</span>
                </div>
                <div>
                  <span className="text-slate-500 block">Mức khớp nội dung:</span>
                  <span className="font-semibold text-amber-800">Chứa {roundedContain}% bản cũ · Tổng thể {roundedJaccard}%</span>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-200/80 text-xs text-slate-600">
                <div>
                  <span className="text-slate-500 block">Dung lượng:</span>
                  <span className="font-semibold text-slate-800">{doc.size}</span>
                </div>
                <div>
                  <span className="text-slate-500 block">Số trang:</span>
                  <span className="font-semibold text-slate-800">{doc.totalPages} trang</span>
                </div>
                <div>
                  <span className="text-slate-500 block">Chương mục:</span>
                  <span className="font-semibold text-slate-800">{doc.chaptersCount} chương</span>
                </div>
              </div>
            )}

            {doc.uploadedAt && (
              <div className="pt-2 border-t border-slate-200/60 text-[11px] text-slate-500">
                Thời điểm nạp: <span className="font-medium text-slate-700">{doc.uploadedAt}</span>
              </div>
            )}
          </div>

          {isSimilarContent && sim ? (
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-slate-700 block">Ghi chú phiên bản mới (tùy chọn)</label>
              <input
                type="text"
                data-testid="textbook-dedup-version-note-input"
                value={versionNote}
                onChange={(e) => setVersionNote(e.target.value)}
                disabled={isResolving}
                placeholder="VD: Bổ sung thêm bài tập chương 2..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#008689]/40"
              />
            </div>
          ) : (
            <div className="p-3.5 rounded-xl bg-teal-50 border border-teal-200 text-[#006d70] text-xs flex items-center gap-2.5">
              <Sparkles className="w-4 h-4 text-[#008689] shrink-0" />
              <span>Tài liệu đã được phân tích RAG và sẵn sàng để AI sinh đề ngay, Thầy/Cô không cần chờ xử lý lại!</span>
            </div>
          )}
        </div>

        <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 space-y-2.5">
          {isSimilarContent && sim && onResolveSimilar && (
            <div className="space-y-2">
              {sim.isSameOwner && (
                <button
                  type="button"
                  data-testid="textbook-dedup-attach-lineage-btn"
                  disabled={isResolving}
                  onClick={() => void onResolveSimilar(targetPendingId, 'attach_lineage', versionNote.trim() || undefined)}
                  className="w-full py-2.5 px-4 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold flex items-center justify-center gap-2 shadow-sm cursor-pointer disabled:opacity-60"
                >
                  {isResolving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <GitBranch className="w-3.5 h-3.5" />}
                  <span>Gắn làm phiên bản v{sim.nextVersionNumber} vào Đời sách (không tốn slot)</span>
                </button>
              )}
              <button
                type="button"
                data-testid="textbook-dedup-keep-new-btn"
                disabled={isResolving}
                onClick={() => void onResolveSimilar(targetPendingId, 'keep_independent', versionNote.trim() || undefined)}
                className="w-full py-2 px-4 rounded-xl bg-white hover:bg-teal-50 border border-teal-200 text-[#006d70] text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Vẫn lưu thành giáo trình mới độc lập</span>
              </button>
            </div>
          )}

          <div className="flex items-center justify-end gap-2.5">
            <button
              data-testid="textbook-dedup-cancel-btn"
              type="button"
              disabled={isResolving}
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
            >
              {isSimilarContent ? 'Để sau' : 'Đóng'}
            </button>

            <button
              data-testid="textbook-dedup-use-existing-btn"
              type="button"
              disabled={isResolving}
              onClick={() => {
                if (isSimilarContent && onResolveSimilar) {
                  void onResolveSimilar(targetPendingId, 'discard_use_existing');
                } else {
                  onSelectExisting(doc);
                  onClose();
                }
              }}
              className={`px-4 py-2 rounded-xl text-xs font-bold text-white transition-colors shadow-sm cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60 ${
                isSimilarContent ? 'bg-rose-600 hover:bg-rose-700' : 'bg-[#008689] hover:bg-[#006d70]'
              }`}
            >
              {isResolving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>{isSimilarContent ? 'Hủy bản mới & Dùng bản cũ' : 'Dùng ngay giáo trình này'}</span>
              {!isSimilarContent && <ArrowRight className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
