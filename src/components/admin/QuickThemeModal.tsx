import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X, Palette, Sparkles, Check, Loader2, Wand2, Image as ImageIcon, Layers } from 'lucide-react';
import { SYSTEM_THEMES, SystemThemeId } from '../../types/theme';
import { useTheme } from '../../context/ThemeContext';
import { AdminBrandingLogosCard } from './AdminBrandingLogosCard';
import { AdminAuthShowcaseCard } from './AdminAuthShowcaseCard';
import { AdminSpringGiftSettingsCard } from './AdminSpringGiftSettingsCard';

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
  const { currentTheme, activeThemeId, setTheme, showParticles, toggleParticles } = useTheme();
  const [activatingId, setActivatingId] = useState<string | null>(null);
  const [activeSubTab, setActiveSubTab] = useState<'themes' | 'branding' | 'showcase'>('themes');

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || typeof document === 'undefined') return null;

  const handleSelectTheme = async (themeId: SystemThemeId) => {
    if (themeId === activeThemeId || activatingId) return;
    setActivatingId(themeId);
    try {
      await setTheme(themeId, currentUserEmail || 'quizgen.ai.team@gmail.com');
    } finally {
      setActivatingId(null);
    }
  };

  const themeList = Object.values(SYSTEM_THEMES);

  return createPortal(
    <div
      data-testid="admin-quick-theme-modal"
      onClick={onClose}
      className="fixed inset-0 z-[120] bg-slate-950/65 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-5 animate-in fade-in duration-150"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-t-3xl sm:rounded-3xl border border-slate-200/90 shadow-[0_24px_80px_rgba(15,23,42,0.45)] w-full max-w-4xl overflow-hidden animate-in zoom-in-95 duration-150 flex flex-col max-h-[92dvh] sm:max-h-[90vh]"
      >
        {/* Top Modal Header with active seasonal mini-banner tint */}
        <div
          className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 flex items-start sm:items-center justify-between gap-2.5 relative overflow-hidden shrink-0"
          style={{
            background: `linear-gradient(120deg, ${currentTheme.colors.primary}14, ${currentTheme.colors.accent}12 55%, #ffffff)`,
          }}
        >
          <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
            <div
              className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl sm:rounded-2xl flex items-center justify-center text-white shadow-sm shrink-0"
              style={{
                background: `linear-gradient(135deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent})`,
              }}
            >
              <Palette className="w-4 h-4 sm:w-5 sm:h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                <h3 className="text-sm sm:text-base font-extrabold text-slate-900 tracking-tight truncate">
                  Giao diện Hệ thống
                </h3>
                <span
                  className="px-2 py-0.5 rounded-full text-[10px] sm:text-[11px] font-bold border shadow-sm shrink-0"
                  style={{
                    backgroundColor: `${currentTheme.colors.primary}18`,
                    borderColor: `${currentTheme.colors.primary}45`,
                    color: currentTheme.colors.primary,
                  }}
                >
                  {currentTheme.seasonLabel}
                </span>
              </div>
              <p className="text-[11px] sm:text-xs text-slate-500 mt-0.5 line-clamp-1 sm:line-clamp-none">
                Chủ đề mùa, Logo thương hiệu &amp; Giới thiệu trang Đăng nhập — đồng bộ thời gian thực
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <button
              type="button"
              data-testid="admin-quick-theme-particles-btn"
              onClick={toggleParticles}
              className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl text-[11px] sm:text-xs font-bold border transition-all cursor-pointer ${
                showParticles
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100'
                  : 'bg-slate-100 border-slate-200 text-slate-500 hover:bg-slate-200'
              }`}
              title="Bật/Tắt hiệu ứng hạt chuyển động nhẹ nhàng trên màn hình"
            >
              <Sparkles className={`w-3.5 h-3.5 ${showParticles ? 'text-emerald-600' : 'text-slate-400'}`} />
              <span className="hidden xs:inline sm:inline">Hiệu ứng:</span>
              <span>{showParticles ? 'Bật' : 'Tắt'}</span>
            </button>

            <button
              type="button"
              data-testid="admin-quick-theme-close-btn"
              onClick={onClose}
              className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100/90 transition-colors cursor-pointer"
              title="Đóng cửa sổ"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Sub-tab Switcher: Responsive horizontal scroll on mobile */}
        <div className="px-4 sm:px-6 py-2.5 border-b border-slate-100 bg-white flex items-center gap-1.5 sm:gap-2 overflow-x-auto shrink-0">
          <button
            data-testid="admin-quick-theme-tab-themes-btn"
            type="button"
            onClick={() => setActiveSubTab('themes')}
            className={`inline-flex items-center gap-1.5 px-3 sm:px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer whitespace-nowrap shrink-0 ${
              activeSubTab === 'themes'
                ? 'bg-[#008689] text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <Palette className="w-3.5 h-3.5" />
            <span>Chủ đề &amp; Lễ hội</span>
          </button>
          <button
            data-testid="admin-quick-theme-tab-branding-btn"
            type="button"
            onClick={() => setActiveSubTab('branding')}
            className={`inline-flex items-center gap-1.5 px-3 sm:px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer whitespace-nowrap shrink-0 ${
              activeSubTab === 'branding'
                ? 'bg-[#008689] text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <ImageIcon className="w-3.5 h-3.5" />
            <span>Logo Web &amp; Quanta</span>
          </button>
          <button
            data-testid="admin-quick-theme-tab-showcase-btn"
            type="button"
            onClick={() => setActiveSubTab('showcase')}
            className={`inline-flex items-center gap-1.5 px-3 sm:px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer whitespace-nowrap shrink-0 ${
              activeSubTab === 'showcase'
                ? 'bg-[#008689] text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>Giới thiệu Đăng nhập</span>
          </button>
        </div>

        {activeSubTab === 'branding' ? (
          <div className="p-3.5 sm:p-5 overflow-y-auto flex-1 bg-slate-50/70">
            <AdminBrandingLogosCard />
          </div>
        ) : activeSubTab === 'showcase' ? (
          <div className="p-3.5 sm:p-5 overflow-y-auto flex-1 bg-slate-50/70">
            <AdminAuthShowcaseCard currentUserEmail={currentUserEmail} />
          </div>
        ) : (
        /* Visual Seasonal Cards Grid */
        <div className="p-3.5 sm:p-5 overflow-y-auto flex-1 bg-slate-50/70 space-y-3.5">
        {activeThemeId === 'spring' && <AdminSpringGiftSettingsCard />}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-3.5">
          {themeList.map((t) => {
            const isSelected = t.id === activeThemeId;
            const isActivating = activatingId === t.id;
            const displayTitle = t.name.replace(/\s*\([^)]*\)\s*$/, '');

            return (
              <button
                key={t.id}
                type="button"
                data-testid={`admin-quick-theme-card-${t.id}`}
                onClick={() => handleSelectTheme(t.id)}
                disabled={Boolean(activatingId)}
                className={`group relative rounded-2xl overflow-hidden text-left transition-all duration-300 cursor-pointer min-h-[156px] flex flex-col justify-between p-4 border-2 focus:outline-none ${
                  isSelected
                    ? 'shadow-lg scale-[1.01]'
                    : 'border-white/80 hover:border-slate-300 hover:shadow-md hover:-translate-y-0.5'
                }`}
                style={{
                  borderColor: isSelected ? t.colors.primary : undefined,
                  boxShadow: isSelected ? `0 12px 28px -8px ${t.colors.glowColor}` : undefined,
                  background: `linear-gradient(135deg, ${t.colors.primary}, ${t.colors.secondary})`,
                }}
              >
                {/* Seasonal Artwork Background Image */}
                <img
                  src={t.cardImage}
                  alt={displayTitle}
                  loading="lazy"
                  className="absolute inset-0 w-full h-full object-cover object-center transition-transform duration-500 group-hover:scale-105"
                />

                {/* Contrast Scrim Overlay so Vietnamese text stays ultra legible */}
                <div
                  className="absolute inset-0 transition-opacity duration-300"
                  style={{
                    background: isSelected
                      ? 'linear-gradient(180deg, rgba(15,23,42,0.22) 0%, rgba(15,23,42,0.58) 48%, rgba(15,23,42,0.88) 100%)'
                      : 'linear-gradient(180deg, rgba(15,23,42,0.28) 0%, rgba(15,23,42,0.62) 50%, rgba(15,23,42,0.90) 100%)',
                  }}
                />

                {/* Selected Gloss Rim */}
                {isSelected && (
                  <div
                    className="absolute inset-0 pointer-events-none rounded-2xl ring-2 ring-inset ring-white/50"
                  />
                )}

                {/* Top Badge Row */}
                <div className="relative z-10 flex items-center justify-between gap-2 w-full">
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold bg-white/90 backdrop-blur-md text-slate-900 shadow-sm">
                    <span>{t.seasonLabel}</span>
                  </span>

                  {isActivating ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white/90 text-slate-800 text-[10px] font-bold shadow-sm">
                      <Loader2 className="w-3 h-3 animate-spin" />
                      <span>Đang đổi...</span>
                    </span>
                  ) : isSelected ? (
                    <span
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-white text-[10px] font-extrabold shadow-sm"
                      style={{ backgroundColor: t.colors.primary }}
                    >
                      <Check className="w-3 h-3 stroke-[2.5]" />
                      <span>Đang áp dụng</span>
                    </span>
                  ) : (
                    <span className="opacity-0 group-hover:opacity-100 transition-opacity inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white/25 backdrop-blur-md border border-white/40 text-white text-[10px] font-bold">
                      <Wand2 className="w-3 h-3" />
                      <span>Áp dụng</span>
                    </span>
                  )}
                </div>

                {/* Bottom Content Block */}
                <div className="relative z-10 mt-5 space-y-1.5 w-full">
                  <h4 className="text-sm font-extrabold text-white tracking-tight drop-shadow-sm leading-snug">
                    {displayTitle}
                  </h4>
                  <p className="text-[11px] text-white/85 leading-relaxed line-clamp-2 drop-shadow-sm">
                    {t.tagline}
                  </p>

                  <div className="pt-2 border-t border-white/20 flex items-center justify-between text-[10px] text-white/80">
                    <span className="inline-flex items-center gap-1 font-medium">
                      <Sparkles className="w-3 h-3 text-amber-300" />
                      <span>{t.particleLabel}</span>
                    </span>
                    <div className="flex items-center gap-1">
                      <span
                        className="w-3 h-3 rounded-full border border-white/70 shadow-sm"
                        style={{ backgroundColor: t.colors.primary }}
                        title={`Màu chính: ${t.colors.primary}`}
                      />
                      <span
                        className="w-3 h-3 rounded-full border border-white/70 shadow-sm"
                        style={{ backgroundColor: t.colors.accent }}
                        title={`Màu nhấn: ${t.colors.accent}`}
                      />
                    </div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
        </div>
        )}

        {/* Footer */}
        <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-[11px] text-slate-500 shrink-0">
          <span className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse shrink-0" />
            <span>Áp dụng đồng bộ thời gian thực cho mọi tài khoản đang truy cập</span>
          </span>
          <button
            type="button"
            data-testid="admin-quick-theme-done-btn"
            onClick={onClose}
            className="w-full sm:w-auto px-4 py-2 sm:py-1.5 rounded-xl bg-slate-900 text-white font-bold text-xs hover:bg-slate-800 transition-colors cursor-pointer shadow-sm"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default QuickThemeModal;
