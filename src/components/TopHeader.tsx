import React, { useState, useEffect, useMemo } from 'react';
import { Menu, RefreshCw, Search } from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { ScreenId, UserProfile, UserRole, UserSubscriptionInfo } from '../types';
import {
  buildSystemCommands,
  getHeaderScreenMeta,
  NavCommand,
  removeVietnameseTones,
} from './shell/spotlightCommands';
import { SpotlightCommandModal } from './shell/SpotlightCommandModal';
import { TopHeaderAdminActions } from './shell/TopHeaderAdminActions';
import { TopHeaderLecturerActions } from './shell/TopHeaderLecturerActions';

interface TopHeaderProps {
  currentScreen: ScreenId;
  currentUser: UserProfile | null;
  subscriptionInfo?: UserSubscriptionInfo | null;
  onOpenPricingModal?: () => void;
  onLogout: () => void;
  onNavigate?: (screen: ScreenId) => void;
  onAdminTabChange?: (tab: string) => void;
  onRoleSwitch?: (newRole: UserRole) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
  onToggleMobileMenu?: () => void;
  onOpenProfileModal?: () => void;
  unreadQGroupCount?: number;
  studentTab?: 'overview' | 'groups' | 'history' | 'support';
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  currentScreen,
  currentUser,
  subscriptionInfo,
  onOpenPricingModal,
  onLogout,
  onNavigate,
  onAdminTabChange,
  onToggleMobileMenu,
  onOpenProfileModal,
  onShowToast,
  unreadQGroupCount,
  studentTab = 'overview',
}) => {
  const { currentTheme, activeThemeId, showParticles } = useTheme();
  const isAdmin = currentUser?.role === 'admin';
  const isStudent = currentUser?.role === 'student';
  const showAdminHeader = isAdmin || currentScreen === 'admin_portal';
  const [searchValue, setSearchValue] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(0);

  const systemCommands = useMemo<NavCommand[]>(
    () => buildSystemCommands({ onOpenPricingModal, onOpenProfileModal }),
    [onOpenPricingModal, onOpenProfileModal]
  );

  const filteredCommands = useMemo(() => {
    if (!searchValue.trim()) return systemCommands;
    const q = removeVietnameseTones(searchValue);
    return systemCommands.filter((cmd) => {
      return (
        removeVietnameseTones(cmd.title).includes(q) ||
        removeVietnameseTones(cmd.description).includes(q) ||
        (cmd.stepTag && removeVietnameseTones(cmd.stepTag).includes(q)) ||
        cmd.keywords.some((k) => removeVietnameseTones(k).includes(q))
      );
    });
  }, [searchValue, systemCommands]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsSearchOpen(true);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleSelectCommand = (cmd: NavCommand) => {
    if (cmd.screenId && onNavigate) onNavigate(cmd.screenId);
    else if (cmd.action) cmd.action();
    setIsSearchOpen(false);
    setSearchValue('');
    onShowToast('info', 'Chuyển trang chức năng', cmd.title);
  };

  const screenMeta = getHeaderScreenMeta(currentScreen, isStudent, studentTab);
  const ScreenIcon = screenMeta.icon;

  return (
    <header
      style={
        activeThemeId !== 'default'
          ? {
              background: `linear-gradient(90deg, ${currentTheme.colors.primary}0d 0%, #ffffff 42%, #ffffff 78%, ${currentTheme.colors.accent}0f 100%)`,
              borderBottomColor: `${currentTheme.colors.primary}26`,
            }
          : undefined
      }
      className={`sticky top-0 ${
        showAdminHeader ? 'h-[72px]' : 'h-16'
      } bg-white border-b border-[#E5EDF5] px-2.5 sm:px-5 lg:px-6 flex items-center justify-between z-30 shrink-0 select-none gap-2 sm:gap-3 shadow-sm w-full max-w-full overflow-x-hidden`}
    >
      <div className="flex items-center space-x-2 sm:space-x-3 min-w-0 shrink">
        {onToggleMobileMenu && (
          <button
            type="button"
            data-testid="topheader-mobile-menu-btn"
            onClick={onToggleMobileMenu}
            className="relative p-1.5 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 md:hidden transition-colors shrink-0 cursor-pointer"
            title="Mở menu điều hướng"
            aria-label="Mở menu điều hướng"
          >
            <Menu className="w-5 h-5" />
            {Boolean(unreadQGroupCount && unreadQGroupCount > 0 && currentScreen !== 'qgroup') && (
              <span className="absolute top-1 right-1 w-2.5 h-2.5 rounded-full bg-rose-500 ring-2 ring-white animate-pulse" />
            )}
          </button>
        )}
        <div
          className={`w-8 h-8 sm:w-9 sm:h-9 rounded-xl flex items-center justify-center shrink-0 border ${
            showAdminHeader ? 'bg-[#E4F7F7] text-[#008F95] border-[#B2E5E7]' : screenMeta.iconStyle
          }`}
        >
          <ScreenIcon className="w-4 h-4" />
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className={`text-xs sm:text-sm font-bold truncate leading-snug ${showAdminHeader ? 'text-[#142B45]' : 'text-slate-800'}`}>
              <span className="hidden xl:inline">{screenMeta.label}</span>
              <span className="xl:hidden">{screenMeta.shortLabel}</span>
            </h2>
            {activeThemeId !== 'default' && (
              <span
                className="hidden xl:inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border shrink-0"
                style={{
                  backgroundColor: `${currentTheme.colors.primary}15`,
                  borderColor: `${currentTheme.colors.primary}40`,
                  color: currentTheme.colors.primary,
                }}
              >
                {currentTheme.seasonLabel}
              </span>
            )}
          </div>
          {showAdminHeader && (
            <p className="text-[11px] text-[#91A2B8] hidden lg:block leading-none mt-0.5">
              QuizGen AI — Admin Portal
            </p>
          )}
        </div>
      </div>

      {!showAdminHeader && !isStudent && (
        <div className="flex items-center gap-1.5 mx-1 lg:mx-3 shrink-0">
          <button
            type="button"
            data-testid="topheader-search-desktop-btn"
            onClick={() => setIsSearchOpen(true)}
            className="hidden xl:flex items-center gap-2 pl-3 pr-2 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200/70 border border-slate-200 text-xs text-slate-600 transition-colors cursor-pointer w-52 2xl:w-64 justify-between"
            title="Tìm kiếm chức năng hệ thống (Ctrl + K)"
          >
            <span className="flex items-center gap-2 min-w-0">
              <Search className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <span className="truncate">Tìm chức năng...</span>
            </span>
            <kbd className="px-1.5 py-0.5 text-[10px] font-mono font-bold bg-white border border-slate-200 text-slate-500 rounded shrink-0">
              Ctrl K
            </kbd>
          </button>

          <button
            type="button"
            data-testid="topheader-search-mobile-btn"
            onClick={() => setIsSearchOpen(true)}
            className="xl:hidden w-8 h-8 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center border border-slate-200 cursor-pointer"
            title="Tìm kiếm chức năng (Ctrl + K)"
            aria-label="Tìm kiếm chức năng"
          >
            <Search className="w-4 h-4" />
          </button>

          <button
            type="button"
            data-testid="topheader-mobile-refresh-btn"
            onClick={() => window.location.reload()}
            className="md:hidden w-8 h-8 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center border border-slate-200 cursor-pointer"
            title="Tải lại trang"
            aria-label="Tải lại trang"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#008689]" />
          </button>
        </div>
      )}

      <SpotlightCommandModal
        isOpen={isSearchOpen}
        searchValue={searchValue}
        selectedIndex={selectedIndex}
        commands={filteredCommands}
        currentScreen={currentScreen}
        onSearchChange={setSearchValue}
        onSelectedIndexChange={setSelectedIndex}
        onSelectCommand={handleSelectCommand}
        onClose={() => setIsSearchOpen(false)}
      />

      <div className="flex items-center gap-1.5 sm:gap-2 shrink-0 ml-auto">
        {showAdminHeader ? (
          <TopHeaderAdminActions
            currentScreen={currentScreen}
            themeName={currentTheme.name}
            onNavigate={onNavigate}
            onAdminTabChange={onAdminTabChange}
            onOpenProfileModal={onOpenProfileModal}
          />
        ) : (
          <TopHeaderLecturerActions
            currentScreen={currentScreen}
            isStudent={isStudent}
            subscriptionInfo={subscriptionInfo}
            activeThemeId={activeThemeId}
            currentTheme={currentTheme}
            showParticles={showParticles}
            onNavigate={onNavigate}
            onOpenPricingModal={onOpenPricingModal}
            onLogout={onLogout}
          />
        )}
      </div>
    </header>
  );
};

export default TopHeader;
