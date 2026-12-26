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
  isCollapsed: boolean;
  showDiorama: boolean;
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
  isCollapsed,
  showDiorama,
  activeThemeId,
  onCloseMobile,
  onOpenProfileModal,
  onOpenBillingModal,
  onLogout,
}) => {
  return (
    <div className="p-2.5 relative z-10 space-y-2">
      {showDiorama && !isCollapsed && <SidebarSeasonCard key={activeThemeId} themeId={activeThemeId} />}

      <div
        className={`rounded-2xl bg-white border border-slate-200 shadow-sm flex items-center hover:border-[#008689]/60 transition-all ${
          isCollapsed ? 'p-1.5 flex-col gap-1.5' : 'p-2.5 justify-between gap-2'
        }`}
      >
        <div
          onClick={() => {
            onCloseMobile?.();
            if (onOpenProfileModal) onOpenProfileModal();
            else onOpenBillingModal();
          }}
          className={`flex items-center min-w-0 cursor-pointer ${isCollapsed ? 'justify-center' : 'space-x-2.5 flex-1'}`}
          title="Nhấp để xem & cập nhật hồ sơ tài khoản"
        >
          <UserAvatar
            avatarUrl={currentUser?.avatarUrl}
            name={displayName}
            email={currentUser?.email}
            size="md"
            rounded="rounded-xl"
            className="w-9 h-9 border border-slate-200 bg-white shrink-0"
          />
          {!isCollapsed && (
            <div className="min-w-0 flex-1">
              <div className="text-xs font-bold text-slate-900 truncate leading-tight">{displayName}</div>
              <div className="text-xs text-slate-500 truncate mt-0.5">
                {currentUser?.department ||
                  (isSystemAdmin
                    ? 'Quản trị hệ thống'
                    : isStudent
                    ? currentUser?.university || 'Học sinh / Sinh viên'
                    : 'Giảng viên')}
              </div>
            </div>
          )}
        </div>

        <div className={`flex items-center shrink-0 ${isCollapsed ? 'flex-col gap-1' : 'space-x-0.5'}`}>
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
                  className="text-slate-500 hover:text-[#008689] transition-colors p-1.5 rounded-lg hover:bg-teal-50 cursor-pointer"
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
                className="text-slate-500 hover:text-[#008689] transition-colors p-1.5 rounded-lg hover:bg-teal-50 cursor-pointer"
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

      {!isSystemAdmin && !isCollapsed && (
        <div className="pt-1 flex items-center justify-center gap-4">
          <a
            data-testid="sidebar-social-tiktok-link"
            href="https://www.tiktok.com/@quizgen.ai.team?_r=1&_t=ZS-9C6MLt0Fjxl"
            target="_blank"
            rel="noopener noreferrer"
            title="TikTok QuizGen AI"
            aria-label="TikTok QuizGen AI"
            className="p-1 text-slate-400 hover:text-slate-900 transition-colors"
          >
            <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-2.88 2.5 2.89 2.89 0 0 1-2.89-2.89 2.89 2.89 0 0 1 2.89-2.89c.28 0 .54.04.79.1V9.01a6.33 6.33 0 0 0-.79-.05 6.34 6.34 0 0 0-6.34 6.34 6.34 6.34 0 0 0 6.34 6.34 6.34 6.34 0 0 0 6.33-6.34V8.69a8.18 8.18 0 0 0 4.78 1.52V6.76a4.85 4.85 0 0 1-1.01-.07z" />
            </svg>
          </a>
          <a
            data-testid="sidebar-social-facebook-link"
            href="https://www.facebook.com/share/1DiSUsCpWQ/?mibextid=wwXIfr"
            target="_blank"
            rel="noopener noreferrer"
            title="Facebook QuizGen AI"
            aria-label="Facebook QuizGen AI"
            className="p-1 text-slate-400 hover:text-[#1877F2] transition-colors"
          >
            <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M22 12c0-5.52-4.48-10-10-10S2 6.48 2 12c0 4.99 3.66 9.13 8.44 9.88v-6.99H7.9v-2.89h2.54V9.8c0-2.51 1.49-3.89 3.78-3.89 1.09 0 2.24.2 2.24.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56v1.87h2.78l-.44 2.89h-2.34v6.99C18.34 21.13 22 16.99 22 12z" />
            </svg>
          </a>
          <a
            data-testid="sidebar-social-youtube-link"
            href="https://www.youtube.com/@QuizGenAI-r5f"
            target="_blank"
            rel="noopener noreferrer"
            title="YouTube QuizGen AI"
            aria-label="YouTube QuizGen AI"
            className="p-1 text-slate-400 hover:text-[#FF0000] transition-colors"
          >
            <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M23.5 6.19a3.02 3.02 0 0 0-2.12-2.14C19.5 3.55 12 3.55 12 3.55s-7.5 0-9.38.5A3.02 3.02 0 0 0 .5 6.19C0 8.07 0 12 0 12s0 3.93.5 5.81a3.02 3.02 0 0 0 2.12 2.14c1.88.5 9.38.5 9.38.5s7.5 0 9.38-.5a3.02 3.02 0 0 0 2.12-2.14C24 15.93 24 12 24 12s0-3.93-.5-5.81zM9.55 15.57V8.43L15.82 12l-6.27 3.57z" />
            </svg>
          </a>
        </div>
      )}
    </div>
  );
};
