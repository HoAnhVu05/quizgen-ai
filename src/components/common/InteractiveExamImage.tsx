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
 * Interactive exam diagram/image renderer with:
 * - A static, non-moving light toolbar anchored at the top of the image frame
 * - A 3-bar horizontal position track (Left / Center / Right) with a draggable circle handle (0%–100%)
 * - Smooth width slider (20%–100%) plus direct drag-to-resize edge handles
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
    // Magnetic soft-snap around exact center (48..52 -> 50)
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

  // Horizontal marginLeft smoothly positions the image anywhere from 0% (left) to 100% (right)
  const marginLeftPct = ((100 - activeWidth) * activeOffset) / 100;
  const isCustomLayout = activeWidth !== 60 || activeOffset !== 50;

  return (
    <div ref={containerRef} className={`w-full space-y-1.5 ${className}`}>
      {/* Static Pale Control Bar — stays fixed in ONE place (no chasing hover popup!) */}
      {canEdit && (
        <div
          className="no-print print:hidden w-full flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50/90 border border-slate-200/80 text-slate-600"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Left: Horizontal Position Track with 3 horizontal guide lines + draggable circle */}
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-semibold text-slate-500 whitespace-nowrap">Vị trí:</span>
            <div className="relative w-32 sm:w-36 h-5 flex items-center select-none" title={`Vị trí ngang: ${activeOffset}%`}>
              {/* Rail + 3 horizontal guide lines (Trái — Giữa — Phải) */}
              <div className="w-full h-1 bg-slate-200 rounded-full relative flex items-center justify-between">
                <span
                  className={`h-1 rounded-full transition-colors ${
                    activeOffset <= 20 ? 'w-4 bg-[#008689]/70' : 'w-3 bg-slate-400/60'
                  }`}
                />
                <span
                  className={`h-1 rounded-full transition-colors ${
                    activeOffset > 20 && activeOffset < 80 ? 'w-5 bg-[#008689]/70' : 'w-4 bg-slate-400/60'
                  }`}
                />
                <span
                  className={`h-1 rounded-full transition-colors ${
                    activeOffset >= 80 ? 'w-4 bg-[#008689]/70' : 'w-3 bg-slate-400/60'
                  }`}
                />
              </div>
              {/* Visible draggable circle/pill handle */}
              <div
                style={{ left: `calc(${activeOffset}% - ${activeOffset * 0.14}px)` }}
                className="pointer-events-none absolute w-3.5 h-3.5 rounded-full bg-white border-2 border-[#008689] shadow-xs"
              />
              {/* Accessible continuous drag range (0..100) */}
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
            <span className="text-[10px] font-medium text-slate-400 tabular-nums w-10">
              {activeOffset === 0
                ? 'Trái'
                : activeOffset === 50
                ? 'Giữa'
                : activeOffset === 100
                ? 'Phải'
                : `${activeOffset}%`}
            </span>
          </div>

          {/* Right: Continuous Size Slider (20–100%) + Reset + Zoom */}
          <div className="flex items-center gap-2 ml-auto">
            <span className="text-[10px] font-semibold text-slate-500">Cỡ:</span>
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
              className="w-20 sm:w-24 h-1 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-[#008689] focus:outline-none"
            />
            <span className="text-[10px] font-bold tabular-nums w-8 text-right text-[#008689]">
              {activeWidth}%
            </span>
            {isCustomLayout && (
              <button
                data-testid={`${testIdPrefix}-size-reset-btn`}
                type="button"
                onClick={() =>
                  onChangeLayout?.({ imageWidthPct: 60, imageAlign: 'center', imageOffsetPct: 50 })
                }
                title="Đặt lại mặc định (60%, chính giữa)"
                className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer focus:outline-none"
              >
                <RotateCcw className="w-3 h-3" />
              </button>
            )}
            {onZoom && (
              <button
                data-testid={`${testIdPrefix}-zoom-btn`}
                type="button"
                onClick={onZoom}
                title="Phóng to xem chi tiết"
                className="p-1 rounded text-slate-400 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer focus:outline-none"
              >
                <Maximize2 className="w-3.5 h-3.5" />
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
          className={`group/examimg relative rounded-lg transition-[box-shadow] duration-150 ${
            canEdit
              ? isDraggingWidth
                ? 'ring-2 ring-[#008689]/60 shadow-sm'
                : 'hover:ring-1 hover:ring-[#008689]/35'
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
