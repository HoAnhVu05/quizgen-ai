import React from 'react';
import {
  CopyCheck, ExternalLink, Eye, FileText, Image as ImageIcon, Info, MapPin,
} from 'lucide-react';
import { EvidenceItem, renderHighlighted } from './moderationViolationHelpers';

export interface ModerationEvidenceListProps {
  evidenceItems: EvidenceItem[];
  inlinePages: Array<{ page: number; text: string; imageBase64?: string }>;
  summaryText: string;
  targetPdfPage: number | null;
  hasPhysicalFile: boolean;
  isPdf: boolean;
  isDocx?: boolean;
  isSensitive: boolean;
  revealSensitive: boolean;
  blurCls: string;
  onRevealSensitive: () => void;
  onJumpToPage: (page: number | null, mediaPath?: string | null) => void;
}

export const ModerationEvidenceList: React.FC<ModerationEvidenceListProps> = ({
  evidenceItems,
  inlinePages,
  summaryText,
  targetPdfPage,
  hasPhysicalFile,
  isPdf,
  isDocx = false,
  isSensitive,
  revealSensitive,
  blurCls,
  onRevealSensitive,
  onJumpToPage,
}) => {
  const hasEvidenceContent = evidenceItems.length > 0 || inlinePages.length > 0;

  return (
    <div className="space-y-2.5">
      <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
        Bằng chứng thực tế{evidenceItems.length > 0 ? ` (${evidenceItems.length})` : ''}
      </h4>

      {!hasEvidenceContent ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-4 text-xs text-slate-600 flex items-start gap-2.5">
          <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
          <span className="leading-relaxed">
            {hasPhysicalFile ? (
              <>
                Chưa có tọa độ trang tự động cho tệp kiểm duyệt cũ — bấm{' '}
                <strong className="text-slate-800">
                  {isPdf ? 'Mở xem tệp PDF gốc' : isDocx ? 'Mở xem tệp DOCX gốc' : 'Tải tệp gốc'}
                </strong>{' '}
                bên dưới để đối chiếu trực tiếp.
              </>
            ) : (
              'Chưa có tọa độ trang tự động và tệp gốc đã được dọn khỏi máy chủ — chỉ còn lưu bản tóm tắt kết quả kiểm duyệt phía trên.'
            )}
          </span>
        </div>
      ) : (
        <>
          {evidenceItems.map((item, idx) => {
            const isDup = item.type === 'duplicate_hash' || item.type === 'repeat_similar';
            const isVisual = item.type === 'visual_image';
            const cleanSnippet = (item.snippet || '').trim();
            const showSnippet =
              Boolean(cleanSnippet) &&
              !(isVisual && item.thumbnailBase64) &&
              cleanSnippet !== summaryText;
            const locBadge = [
              item.page ? `Trang ${item.page}` : '',
              item.tileIndex ? `Ô #${item.tileIndex}` : '',
            ].filter(Boolean).join(' · ');
            const hasPage = typeof item.page === 'number' && Number.isFinite(item.page) && item.page > 0;
            const canOpenDocxLoc = isDocx && hasPhysicalFile && (hasPage || Boolean(item.mediaPath) || isVisual);
            const showJumpBtn = hasPage || canOpenDocxLoc;
            const jumpLabel = isPdf && hasPhysicalFile && hasPage
              ? `Mở Trang ${item.page}`
              : canOpenDocxLoc
                ? (hasPage ? `Mở Trang ${item.page} (DOCX)` : 'Mở vị trí trong DOCX')
                : `Tới Trang ${item.page}`;

            return (
              <div
                key={`${item.type}-${idx}`}
                data-violation-item-page={hasPage ? item.page : undefined}
                className={`rounded-xl border p-3 space-y-2 ${
                  targetPdfPage && item.page === targetPdfPage ? 'border-[#008689] bg-teal-50/25' : 'border-slate-200 bg-white'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="font-bold text-slate-800 inline-flex items-center gap-1.5">
                    {isVisual ? (
                      <ImageIcon className="w-3.5 h-3.5 text-rose-500" />
                    ) : isDup ? (
                      <CopyCheck className="w-3.5 h-3.5 text-amber-600" />
                    ) : (
                      <FileText className="w-3.5 h-3.5 text-[#008689]" />
                    )}
                    <span>{item.note || (locBadge ? `${locBadge} — vị trí vi phạm` : 'Bằng chứng ghi nhận')}</span>
                  </span>
                  <div className="flex items-center gap-1.5">
                    {locBadge && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold text-[10px]">
                        {locBadge}
                      </span>
                    )}
                    {item.score != null && item.score > 0 && (
                      <span className="font-mono text-[10.5px] text-slate-500">{item.score}%</span>
                    )}
                    {showJumpBtn && (
                      <button
                        type="button"
                        data-testid={`moderation-violation-jump-page-btn-${idx}`}
                        onClick={() => onJumpToPage(hasPage ? item.page! : null, item.mediaPath || null)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 font-bold text-[10px] cursor-pointer"
                      >
                        {(isPdf || isDocx) && hasPhysicalFile ? (
                          <ExternalLink className="w-2.5 h-2.5" />
                        ) : (
                          <MapPin className="w-2.5 h-2.5" />
                        )}
                        <span>{jumpLabel}</span>
                      </button>
                    )}
                  </div>
                </div>

                {isDup && (
                  <p className="text-xs text-slate-700 bg-amber-50/70 border border-amber-200/80 rounded-lg px-3 py-2">
                    Tệp cấm đối chiếu: <strong className="text-slate-900">{item.matchedTerm || 'Không rõ tên'}</strong>
                    {item.score != null && item.score > 0 ? ` · Tương đồng ${item.score}%` : ''}
                  </p>
                )}

                {showSnippet && !isDup && (
                  <p className={`text-xs text-slate-700 leading-relaxed whitespace-pre-wrap break-words bg-slate-50 rounded-lg p-2.5 border border-slate-100 transition-all ${blurCls}`}>
                    {renderHighlighted(cleanSnippet, item.matchedTerm)}
                  </p>
                )}

                {item.thumbnailBase64 && (
                  <div className="relative flex justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-50/60 p-1">
                    <img
                      src={`data:image/jpeg;base64,${item.thumbnailBase64}`}
                      alt={item.note || 'Ảnh vi phạm'}
                      className={`max-h-72 w-auto object-contain rounded-xl border border-slate-200 mx-auto transition-all ${
                        isSensitive && !revealSensitive ? 'blur-md scale-[1.02]' : ''
                      }`}
                    />
                    {isSensitive && !revealSensitive && (
                      <button
                        type="button"
                        data-testid={`moderation-violation-reveal-img-btn-${idx}`}
                        onClick={onRevealSensitive}
                        className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-slate-900/25 text-white text-xs font-bold cursor-pointer hover:bg-slate-900/35 transition-colors"
                      >
                        <Eye className="w-5 h-5" />
                        <span>Nội dung nhạy cảm — Bấm để xem đối chiếu</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {inlinePages.map((pg) => (
            <div
              key={`pg-${pg.page}`}
              data-violation-preview-page={pg.page}
              className={`rounded-xl border p-3 space-y-2 ${
                targetPdfPage === pg.page ? 'border-[#008689] bg-teal-50/20' : 'border-slate-200/90 bg-slate-50/70'
              }`}
            >
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-bold text-[#142B45]">Trang {pg.page} (Đối chiếu trực tiếp)</span>
              </div>
              {pg.imageBase64 && (
                <div className="relative flex justify-center overflow-hidden rounded-xl border border-slate-200 bg-white p-1">
                  <img
                    src={`data:image/jpeg;base64,${pg.imageBase64}`}
                    alt={`Ảnh trang ${pg.page}`}
                    className={`max-h-72 w-auto object-contain rounded-xl border border-slate-200 mx-auto transition-all ${
                      isSensitive && !revealSensitive ? 'blur-md scale-[1.02]' : ''
                    }`}
                  />
                  {isSensitive && !revealSensitive && (
                    <button
                      type="button"
                      data-testid={`moderation-violation-reveal-img-btn-pg-${pg.page}`}
                      onClick={onRevealSensitive}
                      className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-slate-900/25 text-white text-xs font-bold cursor-pointer hover:bg-slate-900/35 transition-colors"
                    >
                      <Eye className="w-5 h-5" />
                      <span>Nội dung nhạy cảm — Bấm để xem đối chiếu</span>
                    </button>
                  )}
                </div>
              )}
              {(pg.text || !pg.imageBase64) && (
                <p className={`text-xs text-slate-700 leading-relaxed whitespace-pre-wrap break-words ${blurCls}`}>
                  {pg.text || '(Trang không có văn bản)'}
                </p>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
};
