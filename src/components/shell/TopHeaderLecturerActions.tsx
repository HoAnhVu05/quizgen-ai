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

const SEASON_SUPPORT_CLS: Record<string, string> = {
  spring: 'border-[#E7B947] bg-[#FFF8E9] text-[#B82025] hover:bg-[#FFF1D6]',
  summer: 'border-[#26B9D5]/60 bg-[#EAFBFF] text-[#087EAD] hover:bg-[#D7F5FC]',
  autumn: 'border-[#E9B85D]/70 bg-[#FFF3DF] text-[#B85C38] hover:bg-[#FFE9C7]',
  winter: 'border-[#C8E8FA] bg-[#F3FAFF] text-[#2563A6] hover:bg-[#E5F4FF]',
  victory_30_4: 'border-[#E7B947] bg-[#FFF3D1] text-[#DA251D] hover:bg-[#FFE9B3]',
  national_day_2_9: 'border-[#E7B947] bg-[#FFF7E6] text-[#DA251D] hover:bg-[#FFEDC2]',
};

const SEASON_PARTICLE_CLS: Record<string, string> = {
  spring: 'bg-[#FFF8E9] border-[#E7B947] text-[#B82025]',
  summer: 'bg-[#EAFBFF] border-[#26B9D5]/60 text-[#087EAD]',
  autumn: 'bg-[#FFF3DF] border-[#E9B85D]/70 text-[#B85C38]',
  winter: 'bg-[#F3FAFF] border-[#C8E8FA] text-[#2563A6]',
  victory_30_4: 'bg-[#FFF3D1] border-[#E7B947] text-[#DA251D]',
  national_day_2_9: 'bg-[#FFF7E6] border-[#E7B947] text-[#DA251D]',
};

export const TopHeaderLecturerActions: React.FC<TopHeaderLecturerActionsProps> = ({
  currentScreen,
  isStudent,
  subscriptionInfo,
  activeThemeId,
  showParticles,
  onNavigate,
  onOpenPricingModal,
  onLogout,
}) => {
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

  const paidCls =
    rawCode === 'PRO_YEAR'
      ? 'bg-gradient-to-r from-amber-500 to-orange-500 text-white border-amber-400 hover:brightness-105'
      : rawCode === 'ENTERPRISE'
      ? 'bg-purple-50 text-purple-800 border-purple-200 hover:bg-purple-100'
      : 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100';

  return (
    <div className="flex items-center gap-1.5 sm:gap-2">
      <button
        type="button"
        data-testid="topheader-support-btn"
        onClick={() => onNavigate?.('support')}
        className={`group flex items-center gap-1.5 py-1.5 px-2.5 rounded-xl border text-[11px] font-semibold transition-all hover:scale-[1.02] active:scale-[0.98] shadow-sm cursor-pointer ${
          currentScreen === 'support'
            ? 'border-emerald-500 bg-emerald-50 text-emerald-800'
            : SEASON_SUPPORT_CLS[activeThemeId] || 'border-slate-200 bg-white hover:border-emerald-300 hover:bg-emerald-50/40 text-slate-700'
        }`}
        title="Trung tâm Hỗ trợ Kỹ thuật & Cẩm nang Học thuật"
      >
        <LifeBuoy className="w-3.5 h-3.5 text-emerald-600 shrink-0 transition-transform group-hover:rotate-45" />
        <span>Hỗ trợ</span>
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse shrink-0" title="Trực tuyến" />
      </button>

      {isStudent ? (
        <span className="hidden sm:inline-flex items-center gap-1 py-1 px-2.5 rounded-xl text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
          <span>Miễn phí 100%</span>
        </span>
      ) : isPaidPlan ? (
        <button
          type="button"
          data-testid="topheader-pricing-active-btn"
          onClick={onOpenPricingModal}
          title={`${subscriptionInfo?.plan_name || shortPlanName}${subscriptionInfo?.expires_at ? ` (Hạn dùng: ${subscriptionInfo.expires_at.slice(0, 10)})` : ''} — Bấm để xem chi tiết gói & token còn lại`}
          className={`flex items-center gap-1 py-1 px-2.5 rounded-xl border text-[11px] font-extrabold shadow-sm cursor-pointer transition-all ${paidCls}`}
        >
          <Crown className={`w-3.5 h-3.5 shrink-0 ${rawCode === 'PRO_YEAR' ? 'text-yellow-200 fill-yellow-200' : rawCode === 'ENTERPRISE' ? 'text-purple-600' : 'text-amber-600'}`} />
          <span>{shortPlanName}</span>
        </button>
      ) : (
        <button
          type="button"
          data-testid="topheader-pricing-free-btn"
          onClick={onOpenPricingModal}
          title="Gói Trải Nghiệm Miễn Phí — Bấm để xem bảng giá và nâng cấp gói"
          className="flex items-center gap-1 py-1 px-2.5 rounded-xl text-[11px] font-bold bg-slate-100 hover:bg-amber-50 hover:text-amber-800 hover:border-amber-300 text-slate-700 border border-slate-200 transition-all cursor-pointer shadow-sm active:scale-95"
        >
          <Crown className="w-3.5 h-3.5 text-amber-500 shrink-0" />
          <span>FREE</span>
        </button>
      )}

      {activeThemeId !== 'default' && (
        <button
          type="button"
          data-testid="topheader-particle-toggle-btn"
          onClick={() => {
            void runCommand('account.manage', { action: 'toggle_particles', enabled: !showParticles, skipVisual: true, skipNavigate: true });
          }}
          className={`hidden lg:flex items-center gap-1.5 py-1.5 px-2.5 rounded-xl border text-[11px] font-bold transition-all shadow-sm cursor-pointer ${
            showParticles
              ? SEASON_PARTICLE_CLS[activeThemeId] || 'bg-teal-50 border-teal-200 text-[#008689]'
              : 'bg-slate-50 border-slate-200 text-slate-500 hover:text-slate-700'
          }`}
          title={showParticles ? 'Nhấn để tắt hiệu ứng hạt rơi' : 'Nhấn để bật hiệu ứng hạt rơi'}
          aria-label={showParticles ? 'Tắt hiệu ứng hạt rơi' : 'Bật hiệu ứng hạt rơi'}
        >
          {showParticles ? (
            <>
              <Sparkles className="w-3.5 h-3.5 shrink-0" />
              <span>Bật</span>
            </>
          ) : (
            <>
              <EyeOff className="w-3.5 h-3.5 shrink-0" />
              <span>Tắt</span>
            </>
          )}
        </button>
      )}

      <button
        type="button"
        data-testid="topheader-logout-btn"
        onClick={onLogout}
        className="p-2 rounded-xl border border-slate-200 hover:border-rose-200 hover:bg-rose-50 text-slate-400 hover:text-rose-600 transition-colors shadow-sm inline-flex items-center justify-center cursor-pointer"
        title="Đăng xuất khỏi hệ thống"
        aria-label="Đăng xuất khỏi hệ thống"
      >
        <LogOut className="w-4 h-4" />
      </button>
    </div>
  );
};
