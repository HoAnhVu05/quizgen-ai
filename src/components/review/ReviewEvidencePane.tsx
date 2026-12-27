import React from 'react';
import { BookOpen, Columns2, ExternalLink, FileText, Maximize2, Minimize2 } from 'lucide-react';
import { Question } from '../../types';
import { API_BASE } from '../../services/apiClient';
import { cleanExtractedChunkPreview, normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import MathRenderer from '../MathRenderer';
import { InlineSourceDocReader } from './InlineSourceDocReader';

interface EvidenceItem {
  text: string;
  pageNumber?: number | string;
  documentId?: string;
  chapter?: string;
}

interface ReviewEvidencePaneProps {
  activeQuestion: Question;
  evidenceCache: Record<string, EvidenceItem>;
  evidenceLoading: boolean;
  resolvedDocIdsByName: Record<string, string>;
  isDocSplitExpanded: boolean;
  isFullscreenSplit: boolean;
  onToggleDocSplit: () => void;
  onToggleFullscreen: () => void;
  onOpenSourceDocument: () => void;
}

export const ReviewEvidencePane: React.FC<ReviewEvidencePaneProps> = ({
  activeQuestion,
  evidenceCache,
  evidenceLoading,
  resolvedDocIdsByName,
  isDocSplitExpanded,
  isFullscreenSplit,
  onToggleDocSplit,
  onToggleFullscreen,
  onOpenSourceDocument,
}) => {
  const cached = evidenceCache[activeQuestion.sourceChunkId];
  const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
  const resolvedId = cached?.documentId || activeQuestion.documentId || resolvedDocIdsByName[tName] || '';
  const targetPage = Number(cached?.pageNumber || activeQuestion.pageNumber || 1) || 1;
  const rawEv = activeQuestion.sourceEvidence || cached?.text || '';
  const cleanEv = rawEv ? cleanExtractedChunkPreview(rawEv) : '';

  return (
    <div
      className={`${
        isFullscreenSplit
          ? 'lg:col-span-6 h-full max-h-full flex flex-col overflow-hidden p-3.5 gap-2.5'
          : isDocSplitExpanded
          ? 'lg:col-span-7 lg:sticky lg:top-4 lg:max-h-[calc(100vh-115px)] lg:overflow-y-auto p-5 space-y-4'
          : 'lg:col-span-4 p-5 space-y-4'
      } bg-white rounded-xl border border-slate-200 shadow-sm`}
    >
      <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-100 flex-wrap shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <BookOpen className="w-4 h-4 text-[#008689] shrink-0" />
          <h3 className="text-sm font-bold text-slate-800 truncate">
            {isFullscreenSplit
              ? 'Đối chiếu Giáo trình Toàn màn hình (50/50)'
              : isDocSplitExpanded
              ? 'Đọc Giáo trình Song song (40/60)'
              : 'Đối chiếu Giáo trình Gốc'}
          </h3>
          <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200 shrink-0">
            Khớp {activeQuestion.confidenceScore}%
          </span>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            data-testid="review-evidence-fullscreen-split-btn"
            type="button"
            onClick={onToggleFullscreen}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold shadow-sm transition-colors cursor-pointer ${
              isFullscreenSplit
                ? 'bg-rose-600 hover:bg-rose-700 text-white'
                : 'bg-teal-50 hover:bg-teal-100 text-[#006d70] border border-teal-200'
            }`}
            title={isFullscreenSplit ? 'Thu nhỏ thoát chế độ toàn màn hình (Esc)' : 'Chia 2 nửa toàn màn hình'}
          >
            {isFullscreenSplit ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            <span>{isFullscreenSplit ? 'Thoát (Esc)' : 'Toàn màn 50/50'}</span>
          </button>

          {!isFullscreenSplit && (
            <button
              data-testid="review-evidence-split-toggle-btn"
              type="button"
              onClick={onToggleDocSplit}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold shadow-sm transition-colors cursor-pointer ${
                isDocSplitExpanded
                  ? 'bg-slate-800 hover:bg-slate-900 text-white'
                  : 'bg-gradient-to-r from-[#008689] to-teal-600 hover:from-[#007073] hover:to-teal-700 text-white'
              }`}
              title={isDocSplitExpanded ? 'Thu gọn về bố cục 3 cột mặc định' : 'Mở rộng đọc giáo trình gốc song song'}
            >
              {isDocSplitExpanded ? <Minimize2 className="w-3.5 h-3.5" /> : <Columns2 className="w-3.5 h-3.5" />}
              <span>{isDocSplitExpanded ? 'Thu gọn 3 cột' : 'Mở đọc song song'}</span>
            </button>
          )}
        </div>
      </div>

      {(isDocSplitExpanded || isFullscreenSplit) && (
        resolvedId ? (
          <InlineSourceDocReader
            docId={resolvedId}
            docName={activeQuestion.textbookName || 'Giaotrinh.pdf'}
            initialPage={targetPage}
            apiBase={API_BASE}
            onOpenFullModal={onOpenSourceDocument}
            isFullscreen={isFullscreenSplit}
            onToggleFullscreen={onToggleFullscreen}
          />
        ) : (
          <div className="p-4 rounded-xl bg-slate-50 border border-dashed border-slate-300 text-xs text-slate-600 text-center">
            Không tìm thấy mã tệp gốc của giáo trình này trong kho để hiển thị song song.
          </div>
        )
      )}

      {!isFullscreenSplit && (
        <>
          <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
              <FileText className="w-3.5 h-3.5 text-[#008689] shrink-0" />
              <span className="truncate">{normalizeVietnameseLegacyFont(activeQuestion.textbookName)}</span>
            </div>
            <p className="text-xs text-slate-600">
              Chương mục:{' '}
              <strong className="text-slate-800">{normalizeVietnameseLegacyFont(activeQuestion.chapter)}</strong>
            </p>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
              <span>
                Vị trí trích xuất:{' '}
                <strong className="text-slate-800">
                  {activeQuestion.sourceChunkId &&
                  activeQuestion.sourceChunkId.toLowerCase() !== 'none' &&
                  activeQuestion.sourceChunkId.toLowerCase() !== 'null'
                    ? activeQuestion.sourceChunkId
                    : 'Theo ngữ cảnh giáo trình'}
                </strong>
              </span>
              {(activeQuestion.pageNumber || cached?.pageNumber) && (
                <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-xs font-bold text-[#006d70]">
                  Trang {activeQuestion.pageNumber || cached?.pageNumber}
                </span>
              )}
            </div>
            {!isDocSplitExpanded && (
              <button
                data-testid="review-evidence-open-doc-btn"
                type="button"
                onClick={onOpenSourceDocument}
                className="mt-1.5 w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-teal-50 text-[#006d70] border border-teal-200 text-[11px] font-semibold transition-colors cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                <span>
                  Mở giáo trình gốc
                  {(activeQuestion.pageNumber || cached?.pageNumber)
                    ? ` (Trang ${activeQuestion.pageNumber || cached?.pageNumber})`
                    : ''}
                </span>
              </button>
            )}
          </div>

          <div>
            <span className="block text-[11px] font-bold text-slate-500 uppercase mb-2">
              Minh chứng nguyên văn trong sách
            </span>
            {evidenceLoading && !cleanEv ? (
              <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600 italic">
                Đang truy xuất trích đoạn gốc từ giáo trình...
              </div>
            ) : !cleanEv ? (
              <div className="p-4 rounded-lg bg-slate-50 border border-dashed border-slate-300 text-xs text-slate-600 leading-relaxed">
                Đoạn trích nguyên văn chưa được đính kèm trong bản lưu cũ. Thầy/Cô có thể bấm nút{' '}
                <strong>&ldquo;Mở đọc song song&rdquo;</strong> ở trên để đối chiếu trực tiếp tại trang sách tương ứng.
              </div>
            ) : (
              <blockquote className="p-4 rounded-lg bg-[#e6f4f4]/60 border-l-4 border-[#008689] text-xs text-slate-800 leading-relaxed max-h-80 overflow-y-auto">
                <MathRenderer content={cleanEv} />
              </blockquote>
            )}
          </div>
        </>
      )}
    </div>
  );
};
