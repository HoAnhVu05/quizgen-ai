import React from 'react';
import { SystemThemeId } from '../types/theme';
import { MascotPartRig, RasterMascotId } from './theme/MascotPartRig';
import {
  VictoryDoveMascotSVG,
  NationalDayStarMascotSVG,
} from './theme/HeritageAnimatedMascots';
import './theme/seasonalMascot.css';

interface SidebarSeasonCardProps {
  themeId: SystemThemeId;
  className?: string;
}

const RASTER_IDS: ReadonlySet<SystemThemeId> = new Set<SystemThemeId>([
  'spring',
  'summer',
  'autumn',
  'winter',
]);

/**
 * Linh vật theo mùa nền trong suốt với chuyển động đa khớp chậm rãi (đầu, tay/cánh, chân, đuôi, phụ kiện)
 * di chuyển tuần tra nhẹ nhàng ngay phía trên card thông tin Giảng viên/Admin ở Sidebar.
 */
export const SidebarSeasonCard: React.FC<SidebarSeasonCardProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  const isFloat = themeId === 'victory_30_4';
  const patrolClass = isFloat ? 'mascot-gentle-float' : 'mascot-patrol-walk';

  return (
    <div
      className={`relative h-[104px] w-full flex items-end justify-center mb-1 pointer-events-none select-none overflow-visible ${className}`}
      aria-hidden="true"
    >
      <div className={`relative flex flex-col items-center ${patrolClass}`}>
        {RASTER_IDS.has(themeId) ? (
          <MascotPartRig mascotId={themeId as RasterMascotId} />
        ) : themeId === 'victory_30_4' ? (
          <VictoryDoveMascotSVG />
        ) : themeId === 'national_day_2_9' ? (
          <NationalDayStarMascotSVG />
        ) : null}
        {/* Subtle grounded shadow synced with walking/floating stride */}
        <div className="w-14 h-2 -mt-1 rounded-full bg-slate-900/15 blur-[3px] mascot-shadow-pulse" />
      </div>
    </div>
  );
};

export default SidebarSeasonCard;
