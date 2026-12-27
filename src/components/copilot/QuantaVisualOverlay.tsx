import React, { useEffect, useState } from 'react';
import { QuantaVisualOverlayState, QuantaVisualPlayer } from '../../services/quantaVisualPlayer';

export const QuantaVisualOverlay: React.FC = () => {
  const [overlay, setOverlay] = useState<QuantaVisualOverlayState>(() => QuantaVisualPlayer.getState());

  useEffect(() => {
    return QuantaVisualPlayer.subscribe(setOverlay);
  }, []);

  if (!overlay.active) return null;

  const rect = overlay.targetRect;
  const viewportW = typeof window !== 'undefined' ? window.innerWidth : 1280;
  const viewportH = typeof window !== 'undefined' ? window.innerHeight : 720;

  const pad = 6;
  const ringTop = rect ? Math.max(4, rect.top - pad) : 0;
  const ringLeft = rect ? Math.max(4, rect.left - pad) : 0;
  const ringWidth = rect ? Math.max(24, rect.width + pad * 2) : 0;
  const ringHeight = rect ? Math.max(24, rect.height + pad * 2) : 0;
  const ringRadius = rect && rect.borderRadius !== '0px' ? rect.borderRadius : '12px';

  const pillTop = rect
    ? rect.top > 56
      ? rect.top - 42
      : Math.min(viewportH - 46, rect.top + rect.height + 12)
    : Math.max(16, Math.min(viewportH - 52, overlay.cursorY - 42));
  const pillLeft = rect
    ? Math.min(Math.max(12, rect.left), Math.max(12, viewportW - 290))
    : Math.min(Math.max(12, overlay.cursorX + 14), Math.max(12, viewportW - 290));

  const ghostRect = overlay.ghost?.targetRect || rect;
  const ghostWidth = ghostRect ? Math.min(Math.max(180, ghostRect.width), Math.max(180, viewportW - 24)) : 280;
  const ghostHeight = ghostRect ? Math.min(Math.max(38, ghostRect.height), 92) : 44;
  const ghostLeft = ghostRect
    ? Math.min(Math.max(12, ghostRect.left), Math.max(12, viewportW - ghostWidth - 12))
    : 12;
  const ghostTop = ghostRect
    ? Math.min(Math.max(12, ghostRect.top), Math.max(12, viewportH - ghostHeight - 12))
    : 12;

  return (
    <div
      data-quanta-visual-overlay="true"
      aria-hidden="true"
      className="fixed inset-0 z-[99997] pointer-events-none select-none overflow-hidden"
    >
      {overlay.ghost && ghostRect && ghostRect.width > 0 && ghostRect.height > 0 && (
        <div
          data-quanta-ghost-overlay="true"
          style={{
            top: `${ghostTop}px`,
            left: `${ghostLeft}px`,
            width: `${ghostWidth}px`,
            minHeight: `${ghostHeight}px`,
          }}
          className="fixed z-[99998] px-3 py-2 rounded-lg bg-slate-900/95 text-teal-100 border border-teal-400/90 shadow-[0_12px_28px_rgba(15,23,42,0.45)] flex items-center gap-1.5 text-xs font-medium pointer-events-none"
        >
          <span className="truncate">{overlay.ghost.text}</span>
          <span className="inline-block w-0.5 h-3.5 bg-teal-300 animate-pulse shrink-0" />
        </div>
      )}
      {rect && (
        <div
          style={{
            top: `${ringTop}px`,
            left: `${ringLeft}px`,
            width: `${ringWidth}px`,
            height: `${ringHeight}px`,
            borderRadius: ringRadius,
          }}
          className={`fixed transition-all duration-150 ease-out border-[2.5px] ${
            overlay.clicking
              ? 'border-emerald-300 bg-emerald-400/20 shadow-[0_0_0_8px_rgba(16,185,129,0.28),0_0_36px_rgba(45,212,191,0.75)] scale-[1.015]'
              : 'border-teal-400 bg-teal-400/10 shadow-[0_0_0_4px_rgba(20,184,166,0.32),0_0_28px_rgba(13,148,136,0.52)]'
          }`}
        >
          {overlay.clicking && (
            <span
              style={{ borderRadius: ringRadius }}
              className="absolute inset-0 border-2 border-emerald-300/80 animate-ping"
            />
          )}
        </div>
      )}

      {overlay.label && (
        <div
          style={{
            top: `${pillTop}px`,
            left: `${pillLeft}px`,
          }}
          className="fixed z-[99998] inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold tracking-wide text-white bg-gradient-to-r from-slate-900/95 via-teal-950/95 to-slate-900/95 border border-teal-400/80 backdrop-blur-xl shadow-[0_14px_34px_rgba(15,23,42,0.32),0_0_18px_rgba(20,184,166,0.45)] transition-all duration-150 ease-out max-w-[276px]"
        >
          <span className="inline-block w-2 h-2 rounded-full bg-teal-300 shadow-[0_0_10px_#5eead4] animate-pulse shrink-0" />
          <span className="truncate">Quanta · {overlay.label}</span>
        </div>
      )}

      {overlay.cursorVisible && (
        <div
          style={{
            left: `${overlay.cursorX}px`,
            top: `${overlay.cursorY}px`,
            transition:
              'left 240ms cubic-bezier(0.22, 1, 0.36, 1), top 240ms cubic-bezier(0.22, 1, 0.36, 1), transform 140ms ease-out',
          }}
          className={`fixed z-[99999] -translate-x-1 -translate-y-1 ${
            overlay.clicking ? 'scale-90' : 'scale-100'
          }`}
        >
          {overlay.clicking && (
            <span className="absolute left-1 top-1 -translate-x-1/2 -translate-y-1/2 w-9 h-9 rounded-full border-2 border-teal-300 bg-teal-400/20 animate-ping" />
          )}
          <svg
            width="28"
            height="28"
            viewBox="0 0 28 28"
            fill="none"
            className="drop-shadow-[0_6px_14px_rgba(13,148,136,0.55)]"
          >
            <defs>
              <linearGradient id="quantaCursorGrad" x1="3" y1="2" x2="23" y2="24" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stopColor="#2dd4bf" />
                <stop offset="100%" stopColor="#0f766e" />
              </linearGradient>
            </defs>
            <path
              d="M4.2 3.2L11.4 23.6L14.8 15.8L22.8 13.1L4.2 3.2Z"
              fill="url(#quantaCursorGrad)"
              stroke="#ffffff"
              strokeWidth="2"
              strokeLinejoin="round"
            />
          </svg>
        </div>
      )}
    </div>
  );
};
