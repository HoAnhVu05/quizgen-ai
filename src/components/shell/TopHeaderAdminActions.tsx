import React from 'react';
import { Activity, Cpu, Palette, Sparkles, User } from 'lucide-react';
import { ScreenId } from '../../types';

interface TopHeaderAdminActionsProps {
  currentScreen: ScreenId;
  themeName: string;
  onNavigate?: (screen: ScreenId) => void;
  onAdminTabChange?: (tab: string) => void;
  onOpenProfileModal?: () => void;
}

export const TopHeaderAdminActions: React.FC<TopHeaderAdminActionsProps> = ({
  currentScreen,
  themeName,
  onNavigate,
  onAdminTabChange,
  onOpenProfileModal,
}) => (
  <>
    <button
      type="button"
      data-testid="topheader-admin-chat-agent-btn"
      onClick={() => {
        onNavigate?.('admin_portal');
        onAdminTabChange?.('secret_command');
      }}
      className="flex items-center gap-1.5 py-1.5 px-2.5 rounded-full bg-zinc-900 hover:bg-zinc-800 text-zinc-100 border border-zinc-800 text-[11px] font-semibold shadow-sm transition-colors cursor-pointer"
      title="Mở giao diện chat trực tiếp với Antigravity Agent"
    >
      <Sparkles className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
      <span className="hidden sm:inline">Agent</span>
      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse shrink-0" />
    </button>

    <button
      type="button"
      data-testid="topheader-admin-tokens-btn"
      onClick={() => {
        onNavigate?.('admin_portal');
        onAdminTabChange?.('tokens');
      }}
      className="flex items-center gap-1.5 py-1.5 px-2.5 rounded-full bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200/90 text-[11px] font-semibold shadow-sm transition-colors cursor-pointer"
      title="Quản lý Token AI & định mức theo gói toàn hệ thống"
    >
      <Cpu className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
      <span className="hidden sm:inline">Token hệ thống</span>
      <span className="sm:hidden">Token</span>
    </button>

    <button
      type="button"
      data-testid="topheader-admin-health-btn"
      onClick={() => {
        onNavigate?.('admin_portal');
        onAdminTabChange?.('services');
      }}
      className="flex items-center gap-1.5 py-1.5 px-2.5 rounded-full bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-semibold shadow-sm transition-colors cursor-pointer"
      title="Kiểm tra trạng thái sức khỏe các dịch vụ hệ thống"
    >
      <Activity className="w-3.5 h-3.5 text-white shrink-0" />
      <span className="hidden sm:inline">Sức khỏe</span>
      <span className="w-1.5 h-1.5 rounded-full bg-emerald-300 animate-pulse shrink-0" />
    </button>

    <button
      type="button"
      data-testid="topheader-admin-themes-btn"
      onClick={() => {
        onNavigate?.('admin_portal');
        onAdminTabChange?.('themes');
      }}
      className="flex items-center gap-1.5 py-1.5 px-2.5 rounded-full bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-semibold shadow-sm transition-colors cursor-pointer"
      title={`Hiệu ứng & Giao diện hiện tại: ${themeName} — Nhấn để thay đổi`}
    >
      <Palette className="w-3.5 h-3.5 text-[#008689] shrink-0" />
      <span className="hidden md:inline">Hiệu ứng</span>
    </button>

    {onNavigate && currentScreen !== 'admin_portal' && (
      <button
        type="button"
        data-testid="topheader-admin-portal-back-btn"
        onClick={() => onNavigate('admin_portal')}
        className="hidden sm:inline-flex items-center py-1.5 px-2.5 rounded-full text-[11px] font-semibold bg-slate-800 text-white hover:bg-slate-900 transition-colors whitespace-nowrap shadow-sm cursor-pointer"
        title="Quay lại Cổng Quản trị Admin"
      >
        Cổng Admin
      </button>
    )}

    <div className="h-4 w-px bg-slate-200 mx-0.5 hidden sm:block" />

    <button
      type="button"
      data-testid="topheader-admin-profile-btn"
      onClick={onOpenProfileModal}
      className="w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-white border border-slate-200 hover:border-[#008689] hover:bg-teal-50/40 text-slate-600 hover:text-[#008689] transition-colors shadow-sm flex items-center justify-center cursor-pointer shrink-0"
      title="Hồ sơ tài khoản Quản trị viên"
      aria-label="Hồ sơ tài khoản Quản trị viên"
    >
      <User className="w-4 h-4 shrink-0" />
    </button>
  </>
);
