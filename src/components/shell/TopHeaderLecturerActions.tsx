import React from 'react';
import { Crown, EyeOff, LifeBuoy, LogOut, Sparkles } from 'lucide-react';
import { ScreenId, UserSubscriptionInfo } from '../../types';
import { SystemThemeId, ThemeConfig } from '../../types/theme';
import { runCommand } from '../../services/quantaCommandRegistry';

interface TopHeaderLecturerActionsProps {
  currentScreen: ScreenId;
  isStudent: boolean;
  subscriptionInfo?: UserSubscriptionInfo | null;
  activeThemeId: SystemThemeId;
  currentTheme: ThemeConfig;
  showParticles: boolean;
  onNavigate?: (screen: ScreenId) => void;
  onOpenPricingModal?: () => void;
  onLogout: () => void;
}

export const TopHeaderLecturerActions: React.FC<TopHeaderLecturerActionsProps> = ({
  currentScreen,
  isStudent,
  subscriptionInfo,
  activeThemeId,
  currentTheme,
  showParticles,
  onNavigate,
  onOpenPricingModal,
  onLogout,
}) => {
  const accentVars = {
    '--hdr-primary': activeThemeId === 'default' ? '#008689' : currentTheme.colors.primary,
    '--hdr-accent': activeThemeId === 'default' ? '#006d70' : currentTheme.colors.accent,
  } as React.CSSProperties;

  const rawCode = String(subscriptionInfo?.plan_code || 'FREE').toUpperCase();
  const isPaidPlan = Boolean(subscriptionInfo && !subscriptionInfo.is_free && rawCode !== 'FREE');
  const shortPlanName =
    rawCode === 'PRO_MONTH' || rawCode === 'PRO'
      ? 'PRO'
      : rawCode === 'PRO_YEAR'
      ? 'PRO VIP'
      : rawCode === 'ENTERPRISE'
      ? 'Enterprise'
      : (subscriptionInfo?.plan_name || rawCode).replace(/^Gói\s+/i, '').trim() || rawCode;

  return (
    <div className="flex items-center gap-1.5 sm:gap-2" style={accentVars}>
      <button
        type="button"
        data-testid="topheader-support-btn"
        onClick={() => onNavigate?.('support')}
        className={`flex items-center gap-1.5 h-8 px-2.5 rounded-xl border text-xs font-semibold transition-colors shadow-sm cursor-pointer ${
          currentScreen === 'support'
            ? 'border-emerald-500 bg-emerald-50 text-emerald-800'
            : 'border-slate-200 bg-white hover:border-[#008689] hover:bg-slate-50 text-slate-700'
        }`}
        title="Trung tâm Hỗ trợ Kỹ thuật & Cẩm nang Học thuật"
      >
        <LifeBuoy className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
        <span className="hidden sm:inline">Hỗ trợ</span>
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" title="Trực tuyến" />
      </button>

      {isStudent ? (
        <span className="hidden sm:inline-flex items-center gap-1 h-8 px-2.5 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
          <span>Miễn phí 100%</span>
        </span>
      ) : isPaidPlan ? (
        <button
          type="button"
          data-testid="topheader-pricing-active-btn"
          onClick={onOpenPricingModal}
          title={`${subscriptionInfo?.plan_name || shortPlanName}${
            subscriptionInfo?.expires_at ? ` (Hạn dùng: ${subscriptionInfo.expires_at.slice(0, 10)})` : ''
          } — Bấm để xem chi tiết gói & token còn lại`}
          className="flex items-center gap-1 h-8 px-2.5 rounded-xl text-xs font-bold shadow-sm cursor-pointer transition-colors bg-teal-50 text-[#006d70] border border-teal-200 hover:bg-teal-100"
        >
          <Crown className="w-3.5 h-3.5 shrink-0 text-[#008689]" />
          <span>{shortPlanName}</span>
        </button>
      ) : (
        <button
          type="button"
          data-testid="topheader-pricing-free-btn"
          onClick={onOpenPricingModal}
          title="Gói Trải Nghiệm Miễn Phí — Bấm để xem bảng giá và nâng cấp gói"
          className="flex items-center gap-1 h-8 px-2.5 rounded-xl text-xs font-semibold bg-slate-100 hover:bg-teal-50 hover:text-[#006d70] hover:border-teal-200 text-slate-700 border border-slate-200 transition-colors cursor-pointer shadow-sm"
        >
          <Crown className="w-3.5 h-3.5 text-amber-600 shrink-0" />
          <span>FREE</span>
        </button>
      )}

      {activeThemeId !== 'default' && (
        <button
          type="button"
          data-testid="topheader-particle-toggle-btn"
          onClick={() => {
            void runCommand('account.manage', {
              action: 'toggle_particles',
              enabled: !showParticles,
              skipVisual: true,
              skipNavigate: true,
            });
          }}
          style={
            showParticles
              ? {
                  borderColor: 'var(--hdr-primary)',
                  color: 'var(--hdr-primary)',
                  backgroundColor: 'color-mix(in srgb, var(--hdr-primary) 10%, white)',
                }
              : undefined
          }
          className={`flex items-center gap-1 h-8 px-2.5 rounded-xl border text-xs font-semibold transition-colors shadow-sm cursor-pointer ${
            showParticles ? '' : 'bg-slate-50 border-slate-200 text-slate-500 hover:text-slate-700'
          }`}
          title={showParticles ? 'Nhấn để tắt hiệu ứng hạt rơi' : 'Nhấn để bật hiệu ứng hạt rơi'}
          aria-label={showParticles ? 'Tắt hiệu ứng hạt rơi' : 'Bật hiệu ứng hạt rơi'}
        >
          {showParticles ? (
            <>
              <Sparkles className="w-3.5 h-3.5 shrink-0" />
              <span className="hidden sm:inline">Hạt bật</span>
            </>
          ) : (
            <>
              <EyeOff className="w-3.5 h-3.5 shrink-0" />
              <span className="hidden sm:inline">Hạt tắt</span>
            </>
          )}
        </button>
      )}

      <button
        type="button"
        data-testid="topheader-logout-btn"
        onClick={onLogout}
        className="w-8 h-8 rounded-xl border border-slate-200 hover:border-rose-200 hover:bg-rose-50 text-slate-500 hover:text-rose-600 transition-colors shadow-sm inline-flex items-center justify-center cursor-pointer"
        title="Đăng xuất khỏi hệ thống"
        aria-label="Đăng xuất khỏi hệ thống"
      >
        <LogOut className="w-4 h-4" />
      </button>
    </div>
  );
};
