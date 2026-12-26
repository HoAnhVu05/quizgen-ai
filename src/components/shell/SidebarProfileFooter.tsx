import React from 'react';
import { Crown, LogOut, UserCog } from 'lucide-react';
import { UserProfile } from '../../types';
import { SystemThemeId } from '../../types/theme';
import { UserAvatar } from '../common/UserAvatar';
import { SidebarSeasonCard } from '../SidebarSeasonCard';

interface SidebarProfileFooterProps {
  currentUser?: UserProfile | null;
  displayName: string;
  isSystemAdmin: boolean;
  isStudent: boolean;
  activeThemeId: SystemThemeId;
  onCloseMobile?: () => void;
  onOpenProfileModal?: () => void;
  onOpenBillingModal: () => void;
  onLogout: () => void;
}

export const SidebarProfileFooter: React.FC<SidebarProfileFooterProps> = ({
  currentUser,
  displayName,
  isSystemAdmin,
  isStudent,
  activeThemeId,
  onCloseMobile,
  onOpenProfileModal,
  onOpenBillingModal,
  onLogout,
}) => {
  return (
    <div className="p-3 relative z-10 space-y-2">
      <SidebarSeasonCard key={activeThemeId} themeId={activeThemeId} />

      <div className="p-2.5 rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center justify-between gap-2 hover:border-[#008689]/60 transition-all">
        <div
          onClick={() => {
            onCloseMobile?.();
            if (onOpenProfileModal) onOpenProfileModal();
            else onOpenBillingModal();
          }}
          className="flex items-center space-x-2.5 min-w-0 cursor-pointer group/prof flex-1"
          title="Nhấp để xem & cập nhật hồ sơ tài khoản (Học vị, Họ tên, Đơn vị)"
        >
          <UserAvatar
            avatarUrl={currentUser?.avatarUrl}
            name={displayName}
            email={currentUser?.email}
            size="md"
            rounded="rounded-xl"
            className="w-9 h-9 border border-slate-200 bg-white shrink-0 transition-transform duration-200 group-hover/prof:scale-105"
          />
          <div className="min-w-0 flex-1">
            <div className="text-xs font-bold text-slate-900 truncate leading-tight">{displayName}</div>
            <div className="text-[10px] text-slate-400 truncate mt-0.5">
              {currentUser?.department ||
                (isSystemAdmin
                  ? 'Quản trị hệ thống'
                  : isStudent
                  ? currentUser?.university || 'Học sinh / Sinh viên'
                  : 'Khoa Công nghệ thông tin')}
            </div>
          </div>
        </div>

        <div className="flex items-center space-x-0.5 shrink-0">
          {currentUser && !isSystemAdmin && (
            <>
              {!isStudent && (
                <button
                  type="button"
                  data-testid="sidebar-billing-btn"
                  onClick={() => {
                    onCloseMobile?.();
                    onOpenBillingModal();
                  }}
                  title="Xem gói cước & lịch sử mua"
                  aria-label="Xem gói cước & lịch sử mua"
                  className="text-slate-500 hover:text-amber-600 transition-colors p-1.5 rounded-lg hover:bg-amber-50 cursor-pointer"
                >
                  <Crown className="w-3.5 h-3.5" />
                </button>
              )}
              <button
                type="button"
                data-testid="sidebar-profile-btn"
                onClick={() => {
                  onCloseMobile?.();
                  onOpenProfileModal?.();
                }}
                title="Chỉnh sửa hồ sơ tài khoản"
                aria-label="Chỉnh sửa hồ sơ tài khoản"
                className="text-slate-500 hover:text-[#008689] transition-colors p-1.5 rounded-lg hover:bg-[#e0f7fa] cursor-pointer"
              >
                <UserCog className="w-3.5 h-3.5" />
              </button>
            </>
          )}
          <button
            type="button"
            id="sidebar-logout-btn"
            data-testid="sidebar-logout-btn"
            onClick={onLogout}
            title="Đăng xuất khỏi hệ thống"
            aria-label="Đăng xuất khỏi hệ thống"
            className="text-slate-500 hover:text-[#da1c2d] transition-colors p-1.5 rounded-lg hover:bg-rose-50 shrink-0 cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
