import React from 'react';
import { SYSTEM_THEMES, SystemThemeId } from '../types/theme';

interface SidebarSeasonCardProps {
  themeId: SystemThemeId;
  className?: string;
}

/**
 * Thẻ không gian mùa tối giản đặt gọn phía trên card thông tin Giảng viên/Admin ở Sidebar.
 * Đồng bộ trực tiếp với ảnh nền minh họa của popup Giao diện Hệ thống, giữ bố cục thoáng và không rối mắt.
 */
export const SidebarSeasonCard: React.FC<SidebarSeasonCardProps> = ({ themeId, className = '' }) => {
  if (themeId === 'default') return null;

  const theme = SYSTEM_THEMES[themeId];
  if (!theme) return null;

  const shortTitle = theme.name.replace(/\s*\([^)]*\)\s*$/, '');

  return (
    <div
      className={`relative h-14 rounded-2xl overflow-hidden mb-2 border shadow-2xs pointer-events-none select-none ${className}`}
      style={{
        borderColor: `${theme.colors.primary}38`,
        background: `linear-gradient(135deg, ${theme.colors.primary}, ${theme.colors.secondary})`,
      }}
      aria-hidden="true"
    >
      <img
        src={theme.cardImage}
        alt=""
        className="absolute inset-0 w-full h-full object-cover object-center"
      />
      <div
        className="absolute inset-0"
        style={{
          background: 'linear-gradient(105deg, rgba(15,23,42,0.74) 0%, rgba(15,23,42,0.42) 60%, rgba(15,23,42,0.18) 100%)',
        }}
      />
      <div className="relative z-10 h-full px-3 flex flex-col justify-center">
        <span className="text-[10px] font-bold text-white/85 leading-none tracking-wide truncate">
          {theme.seasonLabel}
        </span>
        <span className="text-xs font-extrabold text-white truncate mt-1 drop-shadow-2xs leading-tight">
          {shortTitle}
        </span>
      </div>
    </div>
  );
};

export default SidebarSeasonCard;
