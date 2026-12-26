import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  GitBranch,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { SimilarMatchMeta, TextbookFile } from '../../types';
import { AccessibleModal } from '../common/AccessibleModal';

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
  onResolveSimilar?: (
    docId: string,
    action: SimilarChoice,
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
  const [selectedChoice, setSelectedChoice] = useState<SimilarChoice>('attach_lineage');

  const sim = duplicateInfo?.similarMeta || null;
  useEffect(() => {
    setVersionNote('');
    setSelectedChoice(sim?.isSameOwner ? 'attach_lineage' : 'keep_independent');
  }, [isOpen, duplicateInfo?.pendingDocumentId, duplicateInfo?.existingDocument?.id, sim?.isSameOwner]);

  if (!isOpen || !duplicateInfo) return null;

  const doc = duplicateInfo.existingDocument;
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
      ? 'Phát hiện giáo trình trùng nội dung hoàn toàn'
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

  const handleConfirmChoice = () => {
    if (isSimilarContent && sim && onResolveSimilar) {
      void onResolveSimilar(
        targetPendingId,
        selectedChoice,
        selectedChoice === 'discard_use_existing' ? undefined : versionNote.trim() || undefined
      );
    } else {
      onSelectExisting(doc);
      onClose();
    }
  };

  return (
    <AccessibleModal
      isOpen={Boolean(isOpen && duplicateInfo)}
      onClose={onClose}
      disableDismiss={isResolving}
      title={dedupTitle}
      zIndexClass="z-[65]"
      dataTestId="textbook-dedup-modal"
      panelClassName="w-full max-w-xl bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col"
    >
      <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 flex items-start justify-between gap-3" data-doc-id={targetPendingId || doc.id}>
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-800 border border-amber-200 flex items-center justify-center shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-sm sm:text-base font-bold text-slate-900">{dedupTitle}</h3>
            <p className="text-xs text-slate-600 mt-0.5">{dedupSubtitle}</p>
          </div>
        </div>
        <button
          data-testid="textbook-dedup-close-btn"
          type="button"
          disabled={isResolving}
          onClick={onClose}
          className="h-9 w-9 rounded-xl inline-flex items-center justify-center text-slate-500 hover:text-slate-800 hover:bg-slate-200/70 transition-colors cursor-pointer disabled:opacity-50 shrink-0"
          aria-label="Đóng hộp thoại"
        >
          <X className="w-4 h-4" />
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
                <span className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-xs font-bold text-[#008689]">
                  <GitBranch className="w-3 h-3" />v{sim.matchedVersionNumber}
                </span>
              )}
            </div>
            <span
              className={`text-xs font-semibold px-2.5 py-0.5 rounded-full shrink-0 ${
                isSimilarContent
                  ? 'bg-amber-100 text-amber-800 border border-amber-200'
                  : 'bg-teal-50 text-[#008689] border border-teal-200'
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
        </div>

        {isSimilarContent && sim ? (
          <div className="space-y-2.5" role="radiogroup" aria-label="Chọn cách xử lý tệp giáo trình mới">
            {sim.isSameOwner && (
              <button
                type="button"
                role="radio"
                aria-checked={selectedChoice === 'attach_lineage'}
                data-testid="textbook-dedup-attach-lineage-btn"
                disabled={isResolving}
                onClick={() => setSelectedChoice('attach_lineage')}
                className={`w-full text-left p-3.5 rounded-xl border-2 transition-colors cursor-pointer flex items-start gap-3 ${
                  selectedChoice === 'attach_lineage'
                    ? 'border-[#008689] bg-teal-50/50'
                    : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <span className={`mt-0.5 w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 ${selectedChoice === 'attach_lineage' ? 'border-[#008689]' : 'border-slate-400'}`}>
                  {selectedChoice === 'attach_lineage' && <span className="w-2 h-2 rounded-full bg-[#008689]" />}
                </span>
                <div className="space-y-0.5">
                  <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                    <GitBranch className="w-3.5 h-3.5 text-[#008689]" />
                    <span>Thêm làm phiên bản v{sim.nextVersionNumber} vào Đời sách</span>
                  </div>
                  <p className="text-xs text-slate-600">Gom chung với bản v{sim.matchedVersionNumber}, giữ nguyên lịch sử và không tốn thêm slot hạn mức.</p>
                </div>
              </button>
            )}

            <button
              type="button"
              role="radio"
              aria-checked={selectedChoice === 'keep_independent'}
              data-testid="textbook-dedup-keep-new-btn"
              disabled={isResolving}
              onClick={() => setSelectedChoice('keep_independent')}
              className={`w-full text-left p-3.5 rounded-xl border-2 transition-colors cursor-pointer flex items-start gap-3 ${
                selectedChoice === 'keep_independent'
                  ? 'border-[#008689] bg-teal-50/50'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <span className={`mt-0.5 w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 ${selectedChoice === 'keep_independent' ? 'border-[#008689]' : 'border-slate-400'}`}>
                {selectedChoice === 'keep_independent' && <span className="w-2 h-2 rounded-full bg-[#008689]" />}
              </span>
              <div className="space-y-0.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <Plus className="w-3.5 h-3.5 text-[#008689]" />
                  <span>Lưu thành giáo trình mới độc lập</span>
                </div>
                <p className="text-xs text-slate-600">Tách riêng thành một đầu sách mới hoàn toàn trong kho giáo trình cá nhân.</p>
              </div>
            </button>

            <button
              type="button"
              role="radio"
              aria-checked={selectedChoice === 'discard_use_existing'}
              data-testid="textbook-dedup-use-existing-btn"
              disabled={isResolving}
              onClick={() => setSelectedChoice('discard_use_existing')}
              className={`w-full text-left p-3.5 rounded-xl border-2 transition-colors cursor-pointer flex items-start gap-3 ${
                selectedChoice === 'discard_use_existing'
                  ? 'border-[#008689] bg-teal-50/50'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <span className={`mt-0.5 w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 ${selectedChoice === 'discard_use_existing' ? 'border-[#008689]' : 'border-slate-400'}`}>
                {selectedChoice === 'discard_use_existing' && <span className="w-2 h-2 rounded-full bg-[#008689]" />}
              </span>
              <div className="space-y-0.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <Trash2 className="w-3.5 h-3.5 text-rose-600" />
                  <span>Hủy tải lên &amp; Dùng giáo trình đã có</span>
                </div>
                <p className="text-xs text-slate-600">Bỏ tệp mới đang chờ và chuyển ngay sang sinh đề với bản v{sim.matchedVersionNumber}.</p>
              </div>
            </button>

            {selectedChoice !== 'discard_use_existing' && (
              <div className="space-y-1.5 pt-1">
                <label className="text-xs font-bold text-slate-700 block">Ghi chú phiên bản mới (tùy chọn)</label>
                <input
                  type="text"
                  data-testid="textbook-dedup-version-note-input"
                  value={versionNote}
                  onChange={(e) => setVersionNote(e.target.value)}
                  disabled={isResolving}
                  placeholder="VD: Bổ sung thêm bài tập chương 2..."
                  className="w-full h-9 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#008689]/40"
                />
              </div>
            )}
          </div>
        ) : (
          <div className="p-3.5 rounded-xl bg-teal-50 border border-teal-200 text-[#006d70] text-xs flex items-center gap-2.5">
            <Sparkles className="w-4 h-4 text-[#008689] shrink-0" />
            <span>Tài liệu đã được phân tích mục lục và sẵn sàng để AI sinh đề ngay, Thầy/Cô không cần chờ xử lý lại!</span>
          </div>
        )}
      </div>

      <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
        <button
          data-testid="textbook-dedup-cancel-btn"
          type="button"
          disabled={isResolving}
          onClick={onClose}
          className="h-9 px-4 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
        >
          {isSimilarContent ? 'Hủy / Để sau' : 'Đóng'}
        </button>

        <button
          data-testid="textbook-dedup-confirm-btn"
          type="button"
          disabled={isResolving}
          onClick={handleConfirmChoice}
          className="h-9 px-5 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006d70] transition-colors shadow-sm cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
        >
          {isResolving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          <span>{isSimilarContent ? 'Xác nhận' : 'Dùng ngay giáo trình này'}</span>
          {!isSimilarContent && <ArrowRight className="w-4 h-4" />}
        </button>
      </div>
    </AccessibleModal>
  );
};
