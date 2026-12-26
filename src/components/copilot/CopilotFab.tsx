import React from 'react';
import { Sparkles, Wrench } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';

interface CopilotFabProps {
  fabElementRef: React.RefObject<HTMLDivElement>;
  fabStyle: React.CSSProperties;
  snapSide: 'left' | 'right';
  isCurrentlyDragging: boolean;
  isOpen: boolean;
  activeThemeId: string;
  isMaintenanceMode?: boolean;
  onPointerDown: (e: React.PointerEvent) => void;
}

export const CopilotFab: React.FC<CopilotFabProps> = ({
  fabElementRef,
  fabStyle,
  snapSide,
  isCurrentlyDragging,
  isOpen,
  activeThemeId,
  isMaintenanceMode = false,
  onPointerDown,
}) => {
  const { quantaLogoUrl, quantaLogoSize } = useTheme();
  const customFabStyle: React.CSSProperties =
    quantaLogoUrl && !isMaintenanceMode
      ? { ...fabStyle, width: `${quantaLogoSize}px`, height: `${quantaLogoSize}px` }
      : fabStyle;
  return (
    <div
      ref={fabElementRef}
      onPointerDown={onPointerDown}
      style={customFabStyle}
      className={`fixed z-[255] w-12 h-12 sm:w-14 sm:h-14 select-none group transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] ${
        isCurrentlyDragging ? 'cursor-grabbing scale-105' : 'cursor-grab'
      } ${isOpen ? 'scale-0 opacity-0 pointer-events-none' : 'scale-100 opacity-100 pointer-events-auto'}`}
      title="Nhấp để mở Quanta AI — kéo ra đâu cũng được, khi buông tay sẽ tự hút về mép trái/phải"
    >
      {!isCurrentlyDragging && (
        <div
          className={`hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold shadow-md pointer-events-none opacity-0 group-hover:opacity-100 transition-all duration-200 shrink-0 absolute top-1/2 -translate-y-1/2 whitespace-nowrap ${
            snapSide === 'left' ? 'left-full ml-3' : 'right-full mr-3'
          } ${
            activeThemeId === 'spring'
              ? 'bg-[#FFF8E9] text-[#8F171C] border border-[#E7B947]'
              : 'bg-white/95 text-slate-700 border border-slate-200'
          }`}
        >
          {quantaLogoUrl ? (
            <img src={quantaLogoUrl} alt="Quanta AI" className="w-4 h-4 object-contain shrink-0" />
          ) : (
            <Sparkles className={`w-3.5 h-3.5 ${activeThemeId === 'spring' ? 'text-[#E7B947]' : 'text-[#008689]'}`} />
          )}
          <span>{isMaintenanceMode ? 'Quanta AI (Đang bảo trì)' : 'Hỏi Quanta AI'}</span>
        </div>
      )}

      <button
        type="button"
        data-testid="copilot-fab-open-btn"
        aria-label="Mở Trợ lý Khảo thí AI"
        className={`w-full h-full rounded-full text-white transition-all duration-300 flex items-center justify-center relative ${
          isCurrentlyDragging ? 'ring-4 ring-teal-400/60 scale-105 shadow-2xl' : 'hover:scale-105 active:scale-95'
        } ${
          isMaintenanceMode
            ? 'bg-gradient-to-tr from-amber-500 to-amber-600 shadow-xl hover:shadow-2xl'
            : quantaLogoUrl
            ? 'bg-transparent drop-shadow-[0_6px_14px_rgba(15,23,42,0.22)]'
            : activeThemeId === 'spring'
            ? 'bg-gradient-to-tr from-[#087E79] to-[#00a3a8] ring-2 ring-[#E7B947] ring-offset-2 tet-gold-glow shadow-xl hover:shadow-2xl'
            : 'bg-gradient-to-tr from-[#008689] to-[#00b4b8] shadow-xl hover:shadow-2xl'
        }`}
      >
        {!isCurrentlyDragging && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div
              className={`rounded-full opacity-25 animate-ping ${
                quantaLogoUrl && !isMaintenanceMode
                  ? 'w-12 h-12 sm:w-14 sm:h-14'
                  : 'w-full h-full'
              } ${isMaintenanceMode ? 'bg-amber-500' : 'bg-[#008689]'}`}
            />
          </div>
        )}
        {isMaintenanceMode ? (
          <Wrench className="w-5 h-5 sm:w-6 sm:h-6 text-white relative z-10 pointer-events-none" />
        ) : quantaLogoUrl ? (
          <img
            src={quantaLogoUrl}
            alt="Quanta AI"
            className="w-full h-full object-contain relative z-10 pointer-events-none"
          />
        ) : (
          <Sparkles className="w-5 h-5 sm:w-6 sm:h-6 text-white group-hover:rotate-12 transition-transform duration-300 relative z-10 pointer-events-none" />
        )}
        <span
          className={`absolute top-0 right-0 w-3 h-3 sm:w-3.5 sm:h-3.5 border-2 border-white rounded-full pointer-events-none ${
            isMaintenanceMode ? 'bg-amber-300' : 'bg-emerald-400'
          }`}
        />
      </button>
    </div>
  );
};
