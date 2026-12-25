import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Brain,
  Columns2,
  RotateCcw,
  Maximize2,
  Minimize2,
  X,
  Trash2,
} from 'lucide-react';
import { Question } from '../../types';
import { QuantaDOMOperator } from '../../services/quantaDOMOperator';
import { useTheme } from '../../context/ThemeContext';

const RobotArmIcon: React.FC<{ className?: string }> = ({ className = 'w-3.5 h-3.5' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    {/* Đế xoay & khớp vai */}
    <path d="M4 20h10" />
    <path d="M6.5 20v-2.5a2.5 2.5 0 0 1 5 0V20" />
    {/* Cánh tay dưới -> khớp khuỷu -> cánh tay trên */}
    <path d="M9 15L5.5 9.5l5.5-5" />
    <circle cx="5.5" cy="9.5" r="1.5" />
    {/* Cổ tay & kẹp gắp robot */}
    <circle cx="12.5" cy="4.5" r="1.5" />
    <path d="M14 4.5h3" />
    <path d="M17 4.5l2.5-2" />
    <path d="M17 4.5l2.5 2" />
  </svg>
);

interface CopilotHeaderProps {
  screenLabel: string;
  isMinimized: boolean;
  isWide: boolean;
  showMemoryPanel: boolean;
  academicMemory: any;
  isDraggingFile: boolean;
  effectiveActiveQuestion: Question | null;
  onToggleMemoryPanel: () => void;
  onResetMemory: () => void;
  onToggleWide: () => void;
  onClearHistory: () => void;
  onToggleMinimize: () => void;
  onClose: () => void;
  onDismissQuestion: (id: string) => void;
}

export const CopilotHeader: React.FC<CopilotHeaderProps> = ({
  screenLabel,
  isMinimized,
  isWide,
  showMemoryPanel,
  academicMemory,
  isDraggingFile,
  effectiveActiveQuestion,
  onToggleMemoryPanel,
  onResetMemory,
  onToggleWide,
  onClearHistory,
  onToggleMinimize,
  onClose,
  onDismissQuestion,
}) => {
  const { quantaLogoUrl } = useTheme();
  const [isVisualMode, setIsVisualMode] = useState<boolean>(() => QuantaDOMOperator.isVisualMode());

  useEffect(() => {
    const handleSync = (e: Event) => {
      const customEvent = e as CustomEvent;
      if (customEvent.detail && typeof customEvent.detail.visualMode === 'boolean') {
        setIsVisualMode(customEvent.detail.visualMode);
      } else if (customEvent.detail && typeof customEvent.detail.turboMode === 'boolean') {
        setIsVisualMode(!customEvent.detail.turboMode);
      }
    };
    window.addEventListener('quanta:visual-mode-changed', handleSync);
    window.addEventListener('quanta:turbo-mode-changed', handleSync);
    return () => {
      window.removeEventListener('quanta:visual-mode-changed', handleSync);
      window.removeEventListener('quanta:turbo-mode-changed', handleSync);
    };
  }, []);

  const handleToggleVisualMode = () => {
    const next = !isVisualMode;
    setIsVisualMode(next);
    QuantaDOMOperator.setVisualMode(next);
  };

  return (
    <>
      <div className="bg-gradient-to-r from-[#008689] via-[#007678] to-[#006062] px-4 py-3 text-white flex items-center justify-between shadow-sm select-none">
        <div className="flex items-center gap-2.5 min-w-0">
          <div
            className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 overflow-hidden ${
              quantaLogoUrl ? 'bg-transparent' : 'bg-white/15 backdrop-blur-sm border border-white/20'
            }`}
          >
            {quantaLogoUrl ? (
              <img src={quantaLogoUrl} alt="Quanta AI" className="w-full h-full object-contain" />
            ) : (
              <Sparkles className="w-4 h-4 text-emerald-300" />
            )}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <h3 className="text-xs font-extrabold tracking-tight truncate">Quanta</h3>
              <span className="inline-flex items-center px-1.5 py-0.2 text-[9px] font-bold rounded-full bg-emerald-400/20 text-emerald-200 border border-emerald-400/30">
                AI Scholar
              </span>
            </div>
            <p className="text-[10px] text-white/80 truncate">
              Đang xem: <strong className="text-white font-medium">{screenLabel}</strong>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            data-testid="copilot-header-visual-mode-btn"
            onClick={handleToggleVisualMode}
            title={
              isVisualMode
                ? 'Bàn tay ảo: Đang hiển thị trực quan trên màn hình (Bấm để chuyển sang chạy ngầm tốc hành)'
                : 'Bàn tay ảo: Đang chạy ngầm tốc hành (Bấm để bật chế độ quan sát trực tiếp trên màn hình)'
            }
            className={`p-1.5 rounded-lg transition-all ${
              isVisualMode
                ? 'bg-emerald-400/25 text-emerald-200 ring-1 ring-emerald-300/50 shadow-[0_0_8px_rgba(52,211,153,0.4)]'
                : 'text-white/40 hover:text-white/80 hover:bg-white/10'
            }`}
          >
            <RobotArmIcon
              className={`w-3.5 h-3.5 transition-all ${
                isVisualMode
                  ? 'text-emerald-200 drop-shadow-[0_0_6px_rgba(110,231,183,0.8)]'
                  : 'text-white/40'
              }`}
            />
          </button>
          <button
            type="button"
            data-testid="copilot-header-memory-btn"
            onClick={onToggleMemoryPanel}
            title="Trí nhớ học thuật động của Quanta"
            className={`p-1.5 rounded-lg transition-colors ${
              showMemoryPanel ? 'bg-white/25 text-white' : 'hover:bg-white/10 text-white/80 hover:text-white'
            }`}
          >
            <Brain className="w-3.5 h-3.5" />
          </button>
          {!isMinimized && (
            <button
              type="button"
              data-testid="copilot-header-wide-btn"
              onClick={onToggleWide}
              title={isWide ? 'Thu gọn chiều ngang' : 'Mở rộng chiều ngang'}
              className="hidden sm:inline-flex p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors"
            >
              <Columns2 className="w-3.5 h-3.5" />
            </button>
          )}
          <button
            type="button"
            data-testid="copilot-header-clear-btn"
            onClick={onClearHistory}
            title="Xóa lịch sử chat (Bắt đầu phiên mới)"
            className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            data-testid="copilot-header-minimize-btn"
            onClick={onToggleMinimize}
            title={isMinimized ? 'Mở rộng' : 'Thu nhỏ'}
            className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors"
          >
            {isMinimized ? <Maximize2 className="w-3.5 h-3.5" /> : <Minimize2 className="w-3.5 h-3.5" />}
          </button>
          <button
            type="button"
            data-testid="copilot-header-close-btn"
            onClick={onClose}
            title="Đóng cửa sổ"
            className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {!isMinimized && showMemoryPanel && (
        <div className="px-3.5 py-2.5 bg-slate-50 border-b border-slate-200 text-[11px] text-slate-700 space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-bold text-slate-800 flex items-center gap-1.5">
              <Brain className="w-3.5 h-3.5 text-[#008689]" />
              Trí nhớ Học thuật Động ({academicMemory?.interaction_count || 0} lượt)
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                data-testid="copilot-memory-reset-btn"
                onClick={onResetMemory}
                className="text-[10px] text-rose-600 hover:text-rose-700 font-semibold flex items-center gap-0.5"
              >
                <Trash2 className="w-3 h-3" />
                Đặt lại
              </button>
              <button type="button" data-testid="copilot-memory-close-btn" onClick={onToggleMemoryPanel} className="p-0.5 rounded hover:bg-slate-200 text-slate-500">
                <X className="w-3 h-3" />
              </button>
            </div>
          </div>
          <div className="text-[10px] text-slate-600 space-y-1">
            <div>
              <span className="font-semibold">Môn/Giáo trình gần đây:</span>{' '}
              {academicMemory?.subject_areas?.length
                ? academicMemory.subject_areas.join(', ')
                : 'Chưa ghi nhận (sẽ tự học khi trò chuyện)'}
            </div>
            {academicMemory?.preferred_bloom_ratio &&
              typeof academicMemory.preferred_bloom_ratio === 'object' &&
              Object.keys(academicMemory.preferred_bloom_ratio).length > 0 && (
                <div>
                  <span className="font-semibold">Tỉ lệ Bloom ưa thích:</span>{' '}
                  {Object.entries(academicMemory.preferred_bloom_ratio)
                    .map(([k, v]) => `${k}: ${v}`)
                    .join(' · ')}
                </div>
              )}
            {academicMemory?.custom_notes?.length > 0 && (
              <div>
                <span className="font-semibold">Ghi chú đã học:</span>{' '}
                {academicMemory.custom_notes.slice(-3).join(' · ')}
              </div>
            )}
          </div>
        </div>
      )}

      {!isMinimized && isDraggingFile && (
        <div className="px-3 py-2 bg-teal-50 border-b border-teal-200 text-[11px] font-semibold text-teal-800 text-center">
          Thả ảnh, PDF hoặc tệp văn bản vào đây để đính kèm cho Quanta...
        </div>
      )}

      {!isMinimized && effectiveActiveQuestion && (
        <div className="px-3 py-1 bg-teal-50/90 border-b border-teal-100 flex items-center justify-between text-[11px] text-slate-700 animate-fade-in">
          <div className="flex items-center gap-1.5 truncate">
            <span className="w-1.5 h-1.5 rounded-full bg-teal-600 shrink-0 animate-pulse" />
            <span className="truncate">
              Gắn câu hỏi: <strong className="text-teal-800 font-mono">{effectiveActiveQuestion.id}</strong>{' '}
              <span className="text-[10px] text-teal-700 bg-teal-100/70 px-1.5 py-0.2 rounded-full font-semibold">
                {effectiveActiveQuestion.bloomLevel}
              </span>
            </span>
          </div>
          <button
            type="button"
            data-testid="copilot-header-dismiss-question-btn"
            onClick={() => onDismissQuestion(effectiveActiveQuestion.id)}
            className="p-0.5 hover:bg-teal-100 rounded text-slate-400 hover:text-slate-600 transition-colors shrink-0 cursor-pointer"
            title="Bỏ ghim câu hỏi này"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      )}
    </>
  );
};
