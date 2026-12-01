import React, { useEffect, useRef, useState } from 'react';
import { AlignCenter, AlignLeft, AlignRight, Maximize2, RotateCcw } from 'lucide-react';

export type ExamImageAlign = 'left' | 'center' | 'right';

interface InteractiveExamImageProps {
  src: string;
  fallbackSrc?: string;
  alt: string;
  caption?: string;
  widthPct?: number;
  align?: ExamImageAlign;
  editable?: boolean;
  testIdPrefix: string;
  imgTestId: string;
  onChangeLayout?: (layout: { imageWidthPct?: number; imageAlign?: ExamImageAlign }) => void;
  onZoom?: () => void;
  onImageError?: () => void;
  className?: string;
}

const clampWidth = (v: number) => Math.max(20, Math.min(100, Math.round(v)));

/**
 * Interactive exam diagram/image renderer with Notion/Google-Docs style
 * drag-to-resize edge handles (20%–100%) and a minimal hover floating toolbar.
 */
export const InteractiveExamImage: React.FC<InteractiveExamImageProps> = ({
  src,
  fallbackSrc,
  alt,
  caption,
  widthPct = 60,
  align = 'center',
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
  const [draftWidth, setDraftWidth] = useState<number>(committedWidth);
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    if (!isDragging) {
      setDraftWidth(committedWidth);
    }
  }, [committedWidth, isDragging]);

  const activeWidth = isDragging ? draftWidth : committedWidth;

  const alignWrapClass =
    align === 'left'
      ? 'items-start text-left'
      : align === 'right'
      ? 'items-end text-right'
      : 'items-center text-center';

  const startResizeDrag = (edge: 'left' | 'right') => (e: React.PointerEvent<HTMLDivElement>) => {
    if (!editable || !onChangeLayout || !containerRef.current) return;
    e.preventDefault();
    e.stopPropagation();

    const containerWidth = containerRef.current.getBoundingClientRect().width;
    if (!containerWidth || containerWidth <= 20) return;

    const startX = e.clientX;
    const startPct = activeWidth;
    const targetEl = e.currentTarget;
    try {
      targetEl.setPointerCapture(e.pointerId);
    } catch {
      // Ignore if pointer capture is unavailable in synthetic tests
    }

    setIsDragging(true);
    let latestPct = startPct;

    const handleMove = (ev: PointerEvent) => {
      const dx = ev.clientX - startX;
      // Centered images expand/shrink symmetrically on both sides
      const multiplier = align === 'center' ? 2 : 1;
      const signedDx = edge === 'right' ? dx : -dx;
      const deltaPct = (signedDx * multiplier / containerWidth) * 100;
      latestPct = clampWidth(startPct + deltaPct);
      setDraftWidth(latestPct);
    };

    const handleEnd = () => {
      window.removeEventListener('pointermove', handleMove);
      window.removeEventListener('pointerup', handleEnd);
      window.removeEventListener('pointercancel', handleEnd);
      setIsDragging(false);
      if (latestPct !== committedWidth) {
        onChangeLayout({ imageWidthPct: latestPct });
      }
    };

    window.addEventListener('pointermove', handleMove);
    window.addEventListener('pointerup', handleEnd);
    window.addEventListener('pointercancel', handleEnd);
  };

  const canEdit = Boolean(editable && onChangeLayout);

  return (
    <div
      ref={containerRef}
      className={`group/examimg relative w-full flex flex-col ${alignWrapClass} ${className}`}
    >
      {/* Resizable Image Box */}
      <div
        style={{ width: `${activeWidth}%`, maxWidth: '100%' }}
        className={`relative rounded-lg transition-[box-shadow] duration-150 ${
          canEdit
            ? isDragging
              ? 'ring-2 ring-[#008689] shadow-md'
              : 'group-hover/examimg:ring-1 group-hover/examimg:ring-[#008689]/45'
            : ''
        }`}
      >
        {/* Hover / Active Floating Minimal Toolbar (no permanent clutter!) */}
        {canEdit && (
          <div
            className={`no-print print:hidden absolute -top-10 left-1/2 -translate-x-1/2 z-20 pb-2 transition-all duration-150 ${
              isDragging
                ? 'opacity-100 scale-100 pointer-events-auto'
                : 'opacity-0 scale-95 pointer-events-none group-hover/examimg:opacity-100 group-hover/examimg:scale-100 group-hover/examimg:pointer-events-auto group-focus-within/examimg:opacity-100 group-focus-within/examimg:scale-100 group-focus-within/examimg:pointer-events-auto'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-1 px-2 py-1 rounded-full bg-white/95 text-slate-700 shadow-md backdrop-blur-sm border border-slate-200/90">
            {/* Alignment Icon Buttons */}
            <div className="flex items-center gap-0.5 pr-1 border-r border-slate-200">
              {(
                [
                  { val: 'left' as const, label: 'Căn trái', Icon: AlignLeft },
                  { val: 'center' as const, label: 'Căn giữa', Icon: AlignCenter },
                  { val: 'right' as const, label: 'Căn phải', Icon: AlignRight },
                ] as const
              ).map(({ val, label, Icon }) => (
                <button
                  key={val}
                  data-testid={`${testIdPrefix}-align-${val}-btn`}
                  type="button"
                  onClick={() => onChangeLayout?.({ imageAlign: val })}
                  title={label}
                  className={`p-1 rounded-full transition-colors cursor-pointer ${
                    align === val
                      ? 'bg-teal-50 text-[#008689] ring-1 ring-teal-200'
                      : 'text-slate-500 hover:text-slate-800 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                </button>
              ))}
            </div>

            {/* Smooth Continuous Width Slider (20%–100%) */}
            <div className="flex items-center gap-1.5 px-1">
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
                className="w-20 h-1 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-[#008689]"
              />
              <span className="text-[10px] font-bold tabular-nums w-8 text-center text-[#008689]">
                {activeWidth}%
              </span>
              {activeWidth !== 60 && (
                <button
                  data-testid={`${testIdPrefix}-size-reset-btn`}
                  type="button"
                  onClick={() => onChangeLayout?.({ imageWidthPct: 60, imageAlign: 'center' })}
                  title="Đặt lại mặc định (60%, giữa)"
                  className="p-0.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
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
                className="pl-1 border-l border-slate-200 p-1 rounded-full text-slate-500 hover:text-[#008689] hover:bg-teal-50 cursor-pointer"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
            )}
            </div>
          </div>
        )}

        {/* Actual Diagram Image */}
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

        {/* Live Percentage Pill While Dragging */}
        {isDragging && (
          <div className="no-print print:hidden absolute bottom-2 right-2 px-2 py-0.5 rounded-md bg-white/95 text-[#008689] border border-teal-200 text-[11px] font-bold tabular-nums shadow-sm pointer-events-none">
            {activeWidth}%
          </div>
        )}

        {/* Drag-to-Resize Edge Handles (Google Docs / Notion style) */}
        {canEdit && (align === 'right' || align === 'center') && (
          <div
            role="slider"
            aria-label="Kéo để thay đổi kích thước ảnh"
            aria-valuemin={20}
            aria-valuemax={100}
            aria-valuenow={activeWidth}
            onPointerDown={startResizeDrag('left')}
            title="Kéo cạnh trái để chỉnh cỡ ảnh"
            className="no-print print:hidden absolute inset-y-2 -left-1.5 w-3 flex items-center justify-center cursor-ew-resize opacity-0 group-hover/examimg:opacity-100 transition-opacity z-10"
          >
            <div className="w-1 h-8 rounded-full bg-[#008689] shadow-xs ring-2 ring-white" />
          </div>
        )}

        {canEdit && (align === 'left' || align === 'center') && (
          <div
            role="slider"
            aria-label="Kéo để thay đổi kích thước ảnh"
            aria-valuemin={20}
            aria-valuemax={100}
            aria-valuenow={activeWidth}
            onPointerDown={startResizeDrag('right')}
            title="Kéo cạnh phải để chỉnh cỡ ảnh"
            className="no-print print:hidden absolute inset-y-2 -right-1.5 w-3 flex items-center justify-center cursor-ew-resize opacity-0 group-hover/examimg:opacity-100 transition-opacity z-10"
          >
            <div className="w-1 h-8 rounded-full bg-[#008689] shadow-xs ring-2 ring-white" />
          </div>
        )}
      </div>

      {caption && (
        <span className="text-[11px] text-slate-500 italic mt-1.5 font-medium print:text-[10px] print:text-slate-600">
          {caption}
        </span>
      )}
    </div>
  );
};
