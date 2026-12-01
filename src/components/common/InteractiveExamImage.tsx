import React, { useEffect, useRef, useState } from 'react';
import { Maximize2, RotateCcw } from 'lucide-react';

export type ExamImageAlign = 'left' | 'center' | 'right';

interface InteractiveExamImageProps {
  src: string;
  fallbackSrc?: string;
  alt: string;
  caption?: string;
  widthPct?: number;
  align?: ExamImageAlign;
  offsetPct?: number;
  editable?: boolean;
  testIdPrefix: string;
  imgTestId: string;
  onChangeLayout?: (layout: {
    imageWidthPct?: number;
    imageAlign?: ExamImageAlign;
    imageOffsetPct?: number;
  }) => void;
  onZoom?: () => void;
  onImageError?: () => void;
  className?: string;
}

const clampWidth = (v: number) => Math.max(20, Math.min(100, Math.round(v)));
const clampOffset = (v: number) => Math.max(0, Math.min(100, Math.round(v)));

const offsetToAlign = (offset: number): ExamImageAlign => {
  if (offset <= 20) return 'left';
  if (offset >= 80) return 'right';
  return 'center';
};

const alignToDefaultOffset = (align: ExamImageAlign): number => {
  if (align === 'left') return 0;
  if (align === 'right') return 100;
  return 50;
};

/**
 * Interactive exam diagram/image renderer:
 * - Clean resting paper look; compact light frosted-glass pill appears on hover
 * - Pill merges: (1) compact 3-horizontal-line position slider (0..100%) + (2) size slider (20..100%)
 * - Direct drag-to-resize edge handles right on the image
 */
export const InteractiveExamImage: React.FC<InteractiveExamImageProps> = ({
  src,
  fallbackSrc,
  alt,
  caption,
  widthPct = 60,
  align = 'center',
  offsetPct,
  editable = true,
  testIdPrefix,
  imgTestId,
  onChangeLayout,
  onZoom,
  onImageError,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const committedWidth = clampWidth(widthPct || 60);
  const committedOffset = clampOffset(
    offsetPct !== undefined && !Number.isNaN(Number(offsetPct))
      ? Number(offsetPct)
      : alignToDefaultOffset(align)
  );

  const [draftWidth, setDraftWidth] = useState<number>(committedWidth);
  const [draftOffset, setDraftOffset] = useState<number>(committedOffset);
  const [isDraggingWidth, setIsDraggingWidth] = useState(false);

  useEffect(() => {
    if (!isDraggingWidth) {
      setDraftWidth(committedWidth);
    }
  }, [committedWidth, isDraggingWidth]);

  useEffect(() => {
    setDraftOffset(committedOffset);
  }, [committedOffset]);

  const activeWidth = isDraggingWidth ? draftWidth : committedWidth;
  const activeOffset = draftOffset;
  const canEdit = Boolean(editable && onChangeLayout);

  const handleOffsetChange = (rawVal: number) => {
    const snapped = Math.abs(rawVal - 50) <= 3 ? 50 : clampOffset(rawVal);
    setDraftOffset(snapped);
    onChangeLayout?.({
      imageOffsetPct: snapped,
      imageAlign: offsetToAlign(snapped),
    });
  };

  const startResizeDrag = (edge: 'left' | 'right') => (e: React.PointerEvent<HTMLDivElement>) => {
    if (!canEdit || !containerRef.current) return;
    e.preventDefault();
    e.stopPropagation();

    const containerWidth = containerRef.current.getBoundingClientRect().width;
    if (!containerWidth || containerWidth <= 20) return;

    const startX = e.clientX;
    const startPct = activeWidth;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {}

    setIsDraggingWidth(true);
    let latestPct = startPct;

    const handleMove = (ev: PointerEvent) => {
      const dx = ev.clientX - startX;
      const multiplier = activeOffset > 35 && activeOffset < 65 ? 2 : 1;
      const signedDx = edge === 'right' ? dx : -dx;
      const deltaPct = (signedDx * multiplier / containerWidth) * 100;
      latestPct = clampWidth(startPct + deltaPct);
      setDraftWidth(latestPct);
    };

    const handleEnd = () => {
      window.removeEventListener('pointermove', handleMove);
      window.removeEventListener('pointerup', handleEnd);
      window.removeEventListener('pointercancel', handleEnd);
      setIsDraggingWidth(false);
      if (latestPct !== committedWidth) {
        onChangeLayout?.({ imageWidthPct: latestPct });
      }
    };

    window.addEventListener('pointermove', handleMove);
    window.addEventListener('pointerup', handleEnd);
    window.addEventListener('pointercancel', handleEnd);
  };

  const marginLeftPct = ((100 - activeWidth) * activeOffset) / 100;
  const isCustomLayout = activeWidth !== 60 || activeOffset !== 50;

  return (
    <div ref={containerRef} className={`group/examimg relative w-full ${className}`}>
      {/* Hover-Only Compact Pale Floating Pill (stays centered & fixed on the outer image frame) */}
      {canEdit && (
        <div
          className={`no-print print:hidden absolute -top-9 left-1/2 -translate-x-1/2 z-20 pb-2 transition-all duration-150 ${
            isDraggingWidth
              ? 'opacity-100 scale-100 pointer-events-auto'
              : 'opacity-0 scale-95 pointer-events-none group-hover/examimg:opacity-100 group-hover/examimg:scale-100 group-hover/examimg:pointer-events-auto group-focus-within/examimg:opacity-100 group-focus-within/examimg:scale-100 group-focus-within/examimg:pointer-events-auto'
          }`}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center gap-2 px-2.5 py-1 rounded-full bg-white/95 text-slate-700 shadow-md backdrop-blur-sm border border-slate-200/90">
            {/* Compact 3-Horizontal-Line Position Slider (shorter than size slider) */}
            <div
              className="relative w-12 h-5 flex items-center pr-2 border-r border-slate-200 select-none box-content"
              title={`Vị trí ngang: ${activeOffset === 0 ? 'Trái' : activeOffset === 50 ? 'Giữa' : activeOffset === 100 ? 'Phải' : `${activeOffset}%`}`}
            >
              <div className="relative w-12 h-4 flex flex-col justify-center gap-[3px]">
                <span className="w-full h-[1.5px] rounded-full bg-slate-300" />
                <span className="w-full h-[1.5px] rounded-full bg-slate-300" />
                <span className="w-full h-[1.5px] rounded-full bg-slate-300" />
                {/* Circle thumb sliding over the 3 horizontal lines */}
                <div
                  style={{ left: `calc(${activeOffset}% - ${activeOffset * 0.12}px)` }}
                  className="pointer-events-none absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full bg-[#008689] border-2 border-white shadow-xs"
                />
                <input
                  data-testid={`${testIdPrefix}-pos-range-input`}
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={activeOffset}
                  onChange={(e) => handleOffsetChange(Number(e.target.value))}
                  aria-label="Vị trí ngang ảnh (0-100%)"
                  className="absolute inset-0 w-full h-full opacity-0 cursor-ew-resize focus:outline-none"
                />
              </div>
            </div>

            {/* Smooth Size Slider (20–100%) + % */}
            <div className="flex items-center gap-1.5">
              <input
                data-testid={`${testIdPrefix}-size-range-input`}
                type="range"
                min={20}
                max={100}
                step={1}
                value={activeWidth}
                onChange={(e) => {
                  const val = clampWidth(Number(e.target.value));
                  setDraftWidth(val);
                  onChangeLayout?.({ imageWidthPct: val });
                }}
                aria-label="Kích thước ảnh (%)"
                className="w-20 h-1 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-[#008689] focus:outline-none"
              />
              <span className="text-[10px] font-bold tabular-nums w-7 text-center text-[#008689]">
                {activeWidth}%
              </span>
              {isCustomLayout && (
                <button
                  data-testid={`${testIdPrefix}-size-reset-btn`}
                  type="button"
                  onClick={() =>
                    onChangeLayout?.({ imageWidthPct: 60, imageAlign: 'center', imageOffsetPct: 50 })
                  }
                  title="Đặt lại mặc định (60%, giữa)"
                  className="p-0.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer focus:outline-none"
                >
                  <RotateCcw className="w-3 h-3" />
                </button>
              )}
            </div>

            {onZoom && (
              <button
                data-testid={`${testIdPrefix}-zoom-btn`}
                type="button"
                onClick={onZoom}
                title="Phóng to xem chi tiết"
                className="pl-1.5 border-l border-slate-200 p-0.5 rounded-full text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer focus:outline-none"
              >
                <Maximize2 className="w-3 h-3" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Positioned & Resizable Image Wrapper */}
      <div className="w-full">
        <div
          style={{
            width: `${activeWidth}%`,
            marginLeft: `${marginLeftPct}%`,
            maxWidth: '100%',
          }}
          className={`relative rounded-lg transition-[box-shadow] duration-150 ${
            canEdit
              ? isDraggingWidth
                ? 'ring-2 ring-[#008689]/60 shadow-sm'
                : 'group-hover/examimg:ring-1 group-hover/examimg:ring-[#008689]/35'
              : ''
          }`}
        >
          <img
            data-testid={imgTestId}
            src={src}
            alt={alt}
            className="w-full h-auto max-h-[520px] rounded-md object-contain bg-white border border-slate-200/80 shadow-2xs cursor-pointer print:border-none print:shadow-none select-none"
            loading="eager"
            draggable={false}
            onError={(e) => {
              if (fallbackSrc && e.currentTarget.src !== fallbackSrc && !e.currentTarget.dataset.retried) {
                e.currentTarget.dataset.retried = 'true';
                e.currentTarget.src = fallbackSrc;
              } else {
                onImageError?.();
              }
            }}
            onClick={onZoom}
          />

          {isDraggingWidth && (
            <div className="no-print print:hidden absolute bottom-2 right-2 px-2 py-0.5 rounded-md bg-white/95 text-[#008689] border border-teal-200 text-[11px] font-bold tabular-nums shadow-sm pointer-events-none">
              {activeWidth}%
            </div>
          )}

          {canEdit && activeOffset > 15 && (
            <div
              role="slider"
              aria-label="Kéo cạnh trái để chỉnh cỡ ảnh"
              aria-valuemin={20}
              aria-valuemax={100}
              aria-valuenow={activeWidth}
              onPointerDown={startResizeDrag('left')}
              title="Kéo cạnh trái để chỉnh cỡ ảnh"
              className="no-print print:hidden absolute inset-y-2 -left-1.5 w-3 flex items-center justify-center cursor-ew-resize opacity-0 group-hover/examimg:opacity-100 transition-opacity z-10"
            >
              <div className="w-1 h-7 rounded-full bg-[#008689]/75 shadow-xs ring-1 ring-white" />
            </div>
          )}

          {canEdit && activeOffset < 85 && (
            <div
              role="slider"
              aria-label="Kéo cạnh phải để chỉnh cỡ ảnh"
              aria-valuemin={20}
              aria-valuemax={100}
              aria-valuenow={activeWidth}
              onPointerDown={startResizeDrag('right')}
              title="Kéo cạnh phải để chỉnh cỡ ảnh"
              className="no-print print:hidden absolute inset-y-2 -right-1.5 w-3 flex items-center justify-center cursor-ew-resize opacity-0 group-hover/examimg:opacity-100 transition-opacity z-10"
            >
              <div className="w-1 h-7 rounded-full bg-[#008689]/75 shadow-xs ring-1 ring-white" />
            </div>
          )}
        </div>

        {caption && (
          <div
            style={{
              width: `${activeWidth}%`,
              marginLeft: `${marginLeftPct}%`,
              maxWidth: '100%',
            }}
            className="text-center text-[11px] text-slate-500 italic mt-1 font-medium print:text-[10px] print:text-slate-600"
          >
            {caption}
          </div>
        )}
      </div>
    </div>
  );
};
