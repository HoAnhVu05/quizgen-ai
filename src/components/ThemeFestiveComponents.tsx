import React from 'react';
import { SystemThemeId } from '../types/theme';

interface ThemeComponentProps {
  themeId: SystemThemeId;
  className?: string;
}

/**
 * Cụm trang trí nhỏ ở góc dưới phải các thẻ KPI (chỉ hiện khi bật chủ đề mùa/lễ hội).
 */
export const ThemeKpiFlowerCorner: React.FC<ThemeComponentProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  return (
    <div className={`absolute bottom-0 right-0 pointer-events-none select-none overflow-hidden ${className}`} aria-hidden="true">
      {themeId === 'spring' && (
        <svg width="45" height="40" viewBox="0 0 45 40" fill="none">
          <path d="M45 40 C35 30 25 32 15 35" stroke="#78350F" strokeWidth="1.5" strokeLinecap="round" />
          <g transform="translate(30, 24) scale(0.65)">
            <circle cx="0" cy="-6" r="4.5" fill="#FDE047" />
            <circle cx="6" cy="-2" r="4.5" fill="#FDE047" />
            <circle cx="4" cy="5" r="4.5" fill="#FDE047" />
            <circle cx="-4" cy="5" r="4.5" fill="#FDE047" />
            <circle cx="-6" cy="-2" r="4.5" fill="#FDE047" />
            <circle cx="0" cy="0" r="2.5" fill="#DC2626" />
          </g>
          <g transform="translate(16, 28) scale(0.45)">
            <circle cx="0" cy="-6" r="4" fill="#FBBF24" />
            <circle cx="6" cy="-2" r="4" fill="#FBBF24" />
            <circle cx="4" cy="5" r="4.5" fill="#FBBF24" />
            <circle cx="-4" cy="5" r="4.5" fill="#FBBF24" />
            <circle cx="-6" cy="-2" r="4" fill="#FBBF24" />
            <circle cx="0" cy="0" r="2" fill="#B91C1C" />
          </g>
        </svg>
      )}

      {themeId === 'summer' && (
        <svg width="45" height="40" viewBox="0 0 45 40" fill="none">
          <path d="M45 35 C35 27 25 38 12 36" stroke="#26B9D5" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M45 39 C38 33 28 41 18 40" stroke="#087EAD" strokeWidth="1.2" strokeLinecap="round" opacity="0.6" />
          <g transform="translate(32, 22)">
            <circle cx="0" cy="0" r="5" fill="#FFD166" stroke="#087EAD" strokeWidth="0.8" />
            <line x1="0" y1="-8" x2="0" y2="-6" stroke="#FFD166" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="6" y1="-6" x2="4.5" y2="-4.5" stroke="#FFD166" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="8" y1="0" x2="6" y2="0" stroke="#FFD166" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="-8" y1="0" x2="-6" y2="0" stroke="#FFD166" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="-6" y1="-6" x2="-4.5" y2="-4.5" stroke="#FFD166" strokeWidth="1.2" strokeLinecap="round" />
          </g>
        </svg>
      )}

      {themeId === 'autumn' && (
        <svg width="45" height="40" viewBox="0 0 45 40" fill="none">
          <path d="M45 40 C36 32 28 35 18 36" stroke="#70452F" strokeWidth="1.5" strokeLinecap="round" />
          <g transform="translate(28, 22) rotate(-15) scale(0.85)">
            <path
              d="M0 -8 L3 -4 L7 -5 L5 -1 L8 2 L3 3 L4 7 L0 4 L-4 7 L-3 3 L-8 2 L-5 -1 L-7 -5 L-3 -4 Z"
              fill="#E9B85D"
              stroke="#B85C38"
              strokeWidth="0.8"
            />
            <line x1="0" y1="4" x2="0" y2="9" stroke="#70452F" strokeWidth="1" />
          </g>
        </svg>
      )}

      {themeId === 'winter' && (
        <svg width="45" height="40" viewBox="0 0 45 40" fill="none">
          <path d="M45 40 C38 32 28 38 18 38" stroke="#78BDE8" strokeWidth="1.5" strokeLinecap="round" />
          <g transform="translate(28, 22) scale(0.85)">
            <line x1="0" y1="-7" x2="0" y2="7" stroke="#2563A6" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="-7" y1="0" x2="7" y2="0" stroke="#2563A6" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="-5" y1="-5" x2="5" y2="5" stroke="#2563A6" strokeWidth="1.2" strokeLinecap="round" />
            <line x1="-5" y1="5" x2="5" y2="-5" stroke="#2563A6" strokeWidth="1.2" strokeLinecap="round" />
            <circle cx="0" cy="0" r="2" fill="#78BDE8" />
          </g>
        </svg>
      )}

      {(themeId === 'victory_30_4' || themeId === 'national_day_2_9') && (
        <svg width="45" height="40" viewBox="0 0 45 40" fill="none">
          <path
            d="M45 40 C35 32 26 36 15 37"
            stroke={themeId === 'victory_30_4' ? '#DA251D' : '#B91C1C'}
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <g transform="translate(28, 22) scale(0.8)">
            <polygon
              points="0,-7 2,-2 7,-2 3,1 5,6 0,3 -5,6 -3,1 -7,-2 -2,-2"
              fill="#FFCD00"
              stroke="#E7B947"
              strokeWidth="0.8"
            />
          </g>
        </svg>
      )}
    </div>
  );
};

export interface SpringGiftModalConfig {
  campaignId?: string;
  title?: string;
  message?: string;
  bonusTokens?: number;
  voucherCode?: string;
  isClaiming?: boolean;
}

/**
 * Popup lì xì khai xuân đầu năm (hiển thị quà thật từ backend).
 */
export const ThemeLuckyMoneyModal: React.FC<{
  isOpen: boolean;
  onClose: () => void;
  onClaim?: () => void | Promise<void>;
  giftConfig?: SpringGiftModalConfig | null;
}> = ({ isOpen, onClose, onClaim, giftConfig }) => {
  if (!isOpen) return null;

  const bonusTokens = Math.max(0, Number(giftConfig?.bonusTokens ?? 0));
  const voucherCode = (giftConfig?.voucherCode || '').trim();
  const isClaiming = Boolean(giftConfig?.isClaiming);

  return (
    <div className="fixed inset-0 z-[270] flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm select-none">
      <div className="w-full max-w-sm rounded-3xl bg-gradient-to-b from-[#B82025] to-[#8F171C] border-2 border-[#E7B947] p-6 text-center text-white shadow-2xl relative overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        <button
          type="button"
          data-testid="theme-luckymoney-close-btn"
          onClick={onClose}
          className="absolute top-3.5 right-3.5 text-white/80 hover:text-white p-1 rounded-full hover:bg-white/10 text-xs font-bold"
          title="Đóng lời chúc"
        >
          ✕
        </button>

        <div className="w-16 h-16 mx-auto mb-3 rounded-full bg-[#E7B947]/20 border border-[#E7B947] flex items-center justify-center text-3xl shadow-inner">
          🧧
        </div>

        <span className="text-[11px] font-extrabold uppercase tracking-widest text-[#E7B947] bg-[#B82025]/80 px-3 py-1 rounded-full border border-[#E7B947]/40">
          Xuân Đinh Mùi 2027
        </span>

        <h3 className="text-xl font-black text-amber-100 mt-2.5">
          {giftConfig?.title || 'Lì Xì Khai Xuân Như Ý'}
        </h3>

        <p className="text-xs text-rose-100 mt-2 leading-relaxed">
          {giftConfig?.message || 'Kính chúc Quý Thầy Cô năm mới Vạn Sự Khởi Sắc - Giảng Đường Hân Hoan - Thi Cử Thắng Lợi!'}
        </p>

        {(bonusTokens > 0 || voucherCode) && (
          <div className="mt-3 rounded-2xl bg-black/20 border border-[#E7B947]/40 px-3 py-2 text-xs space-y-1">
            {bonusTokens > 0 && (
              <p className="font-black text-amber-200">
                🎁 +{bonusTokens.toLocaleString('vi-VN')} Token AI
              </p>
            )}
            {voucherCode && (
              <p className="text-[11px] text-amber-100">
                Mã ưu đãi: <span className="font-mono font-bold tracking-wider">{voucherCode}</span>
              </p>
            )}
          </div>
        )}

        <div className="mt-5 flex gap-2">
          <button
            type="button"
            data-testid="theme-luckymoney-claim-btn"
            disabled={isClaiming}
            onClick={() => {
              void onClaim?.();
            }}
            className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-[#E7B947] to-[#F59E0B] text-[#8F171C] font-black text-xs shadow-md hover:brightness-105 active:scale-95 transition-all cursor-pointer disabled:opacity-60"
          >
            {isClaiming ? 'Đang nhận Lộc...' : '🌸 Nhận Lộc Đầu Xuân'}
          </button>
        </div>
      </div>
    </div>
  );
};
