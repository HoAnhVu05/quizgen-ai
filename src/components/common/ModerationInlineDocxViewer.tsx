import React, { useEffect, useRef } from 'react';
import { Eye, FileText, MapPin, X } from 'lucide-react';
import type { DocxRichBlock } from '../docpreview/docxRichMediaParser';

export interface ModerationInlineDocxViewerProps {
  blocks: DocxRichBlock[];
  fileName: string;
  focusPage: number | null;
  focusMediaPath: string | null;
  isSensitive: boolean;
  revealSensitive: boolean;
  onRevealSensitive: () => void;
  onClose: () => void;
}

export const ModerationInlineDocxViewer: React.FC<ModerationInlineDocxViewerProps> = ({
  blocks,
  fileName,
  focusPage,
  focusMediaPath,
  isSensitive,
  revealSensitive,
  onRevealSensitive,
  onClose,
}) => {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const normFocusMedia = (focusMediaPath || '').trim().replace(/\\/g, '/').toLowerCase();

  useEffect(() => {
    const root = scrollRef.current;
    if (!root) return;
    let target: HTMLElement | null = null;
    if (normFocusMedia) {
      const imgs = root.querySelectorAll<HTMLElement>('[data-docx-media-path]');
      for (let i = 0; i < imgs.length; i++) {
        if ((imgs[i].getAttribute('data-docx-media-path') || '').toLowerCase() === normFocusMedia) {
          target = imgs[i];
          break;
        }
      }
    }
    if (!target && focusPage && focusPage > 0) {
      target = root.querySelector(`[data-docx-page="${focusPage}"]`) as HTMLElement | null;
    }
    target?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
  }, [blocks, focusPage, normFocusMedia]);

  let lastRenderedPage = 0;

  return (
    <div
      data-testid="moderation-violation-inline-docx-viewer"
      className="rounded-xl border border-[#008689]/40 bg-slate-100 overflow-hidden"
    >
      <div className="px-3 py-2 bg-teal-50 border-b border-teal-200 flex items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-[#006f72] inline-flex items-center gap-1.5 min-w-0 truncate">
          <FileText className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">
            Xem trực tiếp Word gốc: {fileName}
            {focusPage ? ` — Trang ${focusPage}` : ''}
          </span>
        </span>
        <button
          type="button"
          data-testid="moderation-violation-inline-docx-close-btn"
          onClick={onClose}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-teal-200 text-slate-700 hover:bg-slate-100 font-semibold cursor-pointer shrink-0"
        >
          <X className="w-3 h-3" />
          <span>Đóng khung DOCX</span>
        </button>
      </div>

      <div ref={scrollRef} className="max-h-[420px] overflow-y-auto bg-white p-4 space-y-2.5 text-xs text-slate-700">
        {blocks.length === 0 ? (
          <p className="text-slate-500 italic text-center py-6">
            Không trích xuất được nội dung trực tiếp từ tệp Word — vui lòng bấm Tải tệp gốc bên dưới.
          </p>
        ) : (
          blocks.map((blk, idx) => {
            const showPageDivider = blk.page !== lastRenderedPage;
            lastRenderedPage = blk.page;
            const isMatchedImage =
              blk.kind === 'image' &&
              Boolean(normFocusMedia) &&
              blk.mediaPath.replace(/\\/g, '/').toLowerCase() === normFocusMedia;
            const isMatchedPage = !normFocusMedia && focusPage != null && blk.page === focusPage;

            return (
              <React.Fragment key={`docx-blk-${idx}`}>
                {showPageDivider && (
                  <div
                    data-docx-page={blk.page}
                    className={`flex items-center gap-2 pt-1 text-[10px] font-bold uppercase tracking-wide ${
                      focusPage === blk.page ? 'text-rose-600' : 'text-slate-400'
                    }`}
                  >
                    <MapPin className="w-3 h-3" />
                    <span>Trang {blk.page}</span>
                    <div className="flex-1 h-px bg-slate-200" />
                  </div>
                )}

                {blk.kind === 'heading' ? (
                  <h4
                    className={`font-extrabold text-slate-900 ${blk.level <= 1 ? 'text-sm' : 'text-xs'} ${
                      isMatchedPage ? 'bg-amber-50/70 px-2 py-1 rounded' : ''
                    }`}
                  >
                    {blk.text}
                  </h4>
                ) : blk.kind === 'paragraph' ? (
                  <p
                    className={`leading-relaxed whitespace-pre-wrap break-words ${
                      isMatchedPage ? 'bg-amber-50/60 px-2 py-1 rounded border-l-2 border-amber-400' : ''
                    }`}
                  >
                    {blk.text}
                  </p>
                ) : blk.kind === 'table' ? (
                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-[11px] border-collapse">
                      <tbody>
                        {blk.rows.map((row, rIdx) => (
                          <tr key={rIdx} className="border-b border-slate-200 last:border-b-0">
                            {row.map((cell, cIdx) => (
                              <td key={cIdx} className="px-2 py-1.5 border-r border-slate-200 last:border-r-0 align-top">
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div
                    data-docx-media-path={blk.mediaPath}
                    data-docx-page={blk.page}
                    className={`relative rounded-xl border p-2 flex flex-col items-center gap-1.5 ${
                      isMatchedImage
                        ? 'border-rose-500 ring-2 ring-rose-400/70 bg-rose-50/40'
                        : 'border-slate-200 bg-slate-50/60'
                    }`}
                  >
                    {isMatchedImage && (
                      <span className="self-start inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                        <MapPin className="w-2.5 h-2.5" />
                        <span>Vị trí ảnh vi phạm (Trang {blk.page})</span>
                      </span>
                    )}
                    <div className="relative flex justify-center overflow-hidden rounded-lg">
                      <img
                        src={blk.dataUrl}
                        alt={blk.alt}
                        className={`max-h-72 w-auto object-contain rounded-lg transition-all ${
                          isSensitive && !revealSensitive ? 'blur-md scale-[1.02]' : ''
                        }`}
                      />
                      {isSensitive && !revealSensitive && (
                        <button
                          type="button"
                          data-testid={`moderation-violation-reveal-img-btn-docx-${idx}`}
                          onClick={onRevealSensitive}
                          className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-slate-900/30 text-white text-xs font-bold cursor-pointer hover:bg-slate-900/40 transition-colors"
                        >
                          <Eye className="w-5 h-5" />
                          <span>Nội dung nhạy cảm — Bấm để xem đối chiếu</span>
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </React.Fragment>
            );
          })
        )}
      </div>
    </div>
  );
};
