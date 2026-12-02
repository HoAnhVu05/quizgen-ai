import React from 'react';
import { SystemThemeId } from '../types/theme';
import { SpringLionMascotSVG, SummerDuckMascotSVG } from './theme/SpringSummerMascots';
import { AutumnSquirrelMascotSVG, WinterPenguinMascotSVG } from './theme/AutumnWinterMascots';
import {
  VictoryDoveMascotSVG,
  NationalDayStarMascotSVG,
} from './theme/HeritageAnimatedMascots';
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
 * Linh vật theo mùa Vector SVG phân khớp khép kín (100% không rách khớp)
 * chuyển động nhiều động tác chậm rãi tự nhiên ngay phía trên card thông tin Giảng viên/Admin.
 */
export const SidebarSeasonCard: React.FC<SidebarSeasonCardProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  const MascotComponent = SEASONAL_SVG_MAP[themeId];
  if (!MascotComponent) return null;

  const patrolClass = themeId === 'victory_30_4' ? 'mascot-gentle-float' : 'mascot-patrol-walk';

  return (
    <div
      className={`relative h-[104px] w-full flex items-end justify-center mb-1 pointer-events-none select-none overflow-visible ${className}`}
      aria-hidden="true"
    >
      <div className={`relative flex flex-col items-center ${patrolClass}`}>
        <MascotComponent />
        {/* Subtle grounded shadow synced with walking/floating stride */}
        <div className="w-14 h-2 -mt-1 rounded-full bg-slate-900/15 blur-[3px] mascot-shadow-pulse" />
      </div>
    </div>
  );
};

export default SidebarSeasonCard;
