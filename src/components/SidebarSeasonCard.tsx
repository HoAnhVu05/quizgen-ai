import React from 'react';
import { SystemThemeId } from '../types/theme';
import { SpringLionMascotSVG, SummerDuckMascotSVG } from './theme/SpringSummerMascots';
import { AutumnSquirrelMascotSVG, WinterPenguinMascotSVG } from './theme/AutumnWinterMascots';
import {
  VictoryDoveMascotSVG,
  NationalDayStarMascotSVG,
} from './theme/HeritageAnimatedMascots';
import { SeasonalSceneBackdrop } from './theme/SeasonalSceneBackdrops';
import './theme/seasonalMascot.css';

interface SidebarSeasonCardProps {
  themeId: SystemThemeId;
  className?: string;
}

const SEASONAL_SVG_MAP: Partial<Record<SystemThemeId, React.FC>> = {
  spring: SpringLionMascotSVG,
  summer: SummerDuckMascotSVG,
  autumn: AutumnSquirrelMascotSVG,
  winter: WinterPenguinMascotSVG,
  victory_30_4: VictoryDoveMascotSVG,
  national_day_2_9: NationalDayStarMascotSVG,
};

/**
 * Khung cảnh thu nhỏ theo mùa (không đóng khung hộp chữ nhật) kết hợp linh vật SVG phân khớp
 * cùng bạn đồng hành và đạo cụ sinh động phía trên card thông tin Giảng viên/Admin.
 */
export const SidebarSeasonCard: React.FC<SidebarSeasonCardProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  const MascotComponent = SEASONAL_SVG_MAP[themeId];
  if (!MascotComponent) return null;

  const patrolClass = themeId === 'victory_30_4' ? 'mascot-gentle-float' : 'mascot-patrol-walk';

  return (
    <div
      className={`relative h-[116px] w-full flex items-end justify-center mb-1 pointer-events-none select-none overflow-x-clip overflow-y-visible ${className}`}
      aria-hidden="true"
    >
      {/* Layer 1: Soft-edged miniature seasonal landscape & animated companion */}
      <div className="absolute inset-0 overflow-hidden scene-soft-mask">
        <SeasonalSceneBackdrop themeId={themeId} />
      </div>

      {/* Layer 2: Primary articulated mascot patrolling slowly across the stage */}
      <div className={`relative z-10 flex flex-col items-center pb-0.5 ${patrolClass}`}>
        <MascotComponent />
        <div className="w-14 h-2 -mt-1 rounded-full bg-slate-900/15 blur-[3px] mascot-shadow-pulse" />
      </div>
    </div>
  );
};

export default SidebarSeasonCard;
