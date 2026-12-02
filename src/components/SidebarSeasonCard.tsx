import React from 'react';
import { SYSTEM_THEMES, SystemThemeId } from '../types/theme';

interface SidebarSeasonCardProps {
  themeId: SystemThemeId;
  className?: string;
}

/**
 * Linh vật theo mùa nền trong suốt đặt gọn phía trên card thông tin Giảng viên/Admin ở Sidebar.
 * Tối giản, hòa mượt vào nền sidebar và không tạo khung chữ nhật rối mắt.
 */
export const SidebarSeasonCard: React.FC<SidebarSeasonCardProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  const theme = SYSTEM_THEMES[themeId];
  if (!theme?.mascotImage) return null;

  return (
    <div
      className={`flex items-center justify-center mb-1.5 pointer-events-none select-none ${className}`}
      aria-hidden="true"
    >
      <img
        src={theme.mascotImage}
        alt=""
        className="h-24 w-auto max-w-[140px] object-contain drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)] transition-transform duration-300"
      />
    </div>
  );
};

export default SidebarSeasonCard;
