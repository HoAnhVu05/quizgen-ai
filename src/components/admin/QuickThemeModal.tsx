import React, { useState } from 'react';
import { X, Palette, Sparkles, Check } from 'lucide-react';
import { SYSTEM_THEMES, SystemThemeId } from '../../types/theme';
import { useTheme } from '../../context/ThemeContext';

interface QuickThemeModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUserEmail?: string;
}

export const QuickThemeModal: React.FC<QuickThemeModalProps> = ({
  isOpen,
  onClose,
  currentUserEmail,
}) => {
  const { currentTheme, activeThemeId, setTheme, showParticles, toggleParticles, isLoadingTheme } = useTheme();
  const [activatingId, setActivatingId] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSelectTheme = async (themeId: SystemThemeId) => {
    if (themeId === activeThemeId) return;
    setActivatingId(themeId);
    try {
      await setTheme(themeId, currentUserEmail || 'admin@uth.edu.vn');
    } finally {
      setActivatingId(null);
    }
  };

  const themeList = Object.values(SYSTEM_THEMES);

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 animate-in fade-in duration-150">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-xl overflow-hidden animate-in zoom-in-95 duration-150 flex flex-col max-h-[85vh]">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/80">
          <div className="flex items-center gap-2.5">
            <div
              className="w-9 h-9 rounded-xl flex items-center justify-center text-white shadow-xs"
              style={{
                background: `linear-gradient(135deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
              }}
            >
              <Palette className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900">Giao diện Hệ thống</h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200">
                  {currentTheme.name}
                </span>
              </div>
              <p className="text-[11px] text-slate-500">Đổi chủ đề 4 mùa và ngày lễ cho toàn bộ giao diện trường</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleParticles}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-all cursor-pointer ${
                showParticles
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-slate-100 border-slate-200 text-slate-500 hover:bg-slate-200'
              }`}
              title="Bật/Tắt hiệu ứng hạt bay nhẹ"
            >
              <Sparkles className={`w-3.5 h-3.5 ${showParticles ? 'text-emerald-600' : 'text-slate-400'}`} />
              <span className="text-[11px]">{showParticles ? 'Hạt: Bật' : 'Hạt: Tắt'}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Theme Grid */}
        <div className="p-4 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1">
          {themeList.map((t) => {
            const isSelected = t.id === activeThemeId;
            const isActivating = activatingId === t.id;

            return (
              <div
                key={t.id}
                onClick={() => handleSelectTheme(t.id)}
                className={`p-3.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between space-y-2.5 ${
                  isSelected
                    ? 'border-[#008689] ring-2 ring-[#008689]/20 bg-teal-50/30 shadow-xs'
                    : 'border-slate-200 hover:border-slate-300 bg-white hover:bg-slate-50/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div
                      className="w-5 h-5 rounded-full shrink-0 shadow-2xs border border-white"
                      style={{
                        background: `linear-gradient(135deg, ${t.colors.primary}, ${t.colors.accent})`,
                      }}
                    />
                    <span className="font-bold text-xs text-slate-900 truncate">{t.name}</span>
                  </div>

                  {isSelected ? (
                    <span className="w-5 h-5 rounded-full bg-[#008689] text-white flex items-center justify-center shrink-0">
                      <Check className="w-3 h-3" />
                    </span>
                  ) : (
                    <span className="text-[10px] text-slate-400 font-semibold px-1.5 py-0.5 rounded bg-slate-100">
                      {t.seasonLabel}
                    </span>
                  )}
                </div>

                <p className="text-[11px] text-slate-500 leading-snug line-clamp-2">
                  {t.tagline}
                </p>

                <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[10px]">
                  <span className="text-slate-400">Hiệu ứng: {t.particleType !== 'none' ? t.particleType : 'Mặc định'}</span>
                  {isSelected && (
                    <span className="font-bold text-[#008689]">Đang áp dụng</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-slate-100 bg-slate-50 flex items-center justify-between text-[11px] text-slate-500">
          <span>Áp dụng đồng bộ thời gian thực cho mọi tài khoản đang truy cập</span>
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-1.5 rounded-xl bg-slate-900 text-white font-bold text-xs hover:bg-slate-800 transition-colors cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
};

export default QuickThemeModal;
