import React from 'react';
import { ChevronDown, ChevronRight, Layers, Sparkles } from 'lucide-react';
import { ScreenId } from '../../types';
import { SystemOperationalConfig } from '../../utils/systemConfig';
import { useTheme } from '../../context/ThemeContext';
import {
  ADMIN_GROUP_TABS,
  ADMIN_NAV_ITEMS,
  LECTURER_PRIMARY_ITEMS,
  SidebarNavItem,
  STUDENT_NAV_ITEMS,
} from './SidebarNavConfig';

interface SidebarNavListProps {
  currentScreen: ScreenId;
  isStudent: boolean;
  isSystemAdmin: boolean;
  studentTab: 'overview' | 'groups' | 'history' | 'support';
  adminTab?: string;
  sysConfig: SystemOperationalConfig;
  unreadQGroupCount: number;
  pendingReviewCount: number;
  isWorkflowExpanded: boolean;
  onToggleWorkflowExpanded: () => void;
  lecturerWorkflowSteps: SidebarNavItem[];
  onNavigate: (screen: ScreenId) => void;
  onAdminTabChange?: (tab: string) => void;
  onStudentTabChange?: (tab: 'overview' | 'groups' | 'history' | 'support') => void;
  onCloseMobile?: () => void;
}

export const SidebarNavList: React.FC<SidebarNavListProps> = ({
  currentScreen,
  isStudent,
  isSystemAdmin,
  studentTab,
  adminTab,
  sysConfig,
  unreadQGroupCount,
  pendingReviewCount,
  isWorkflowExpanded,
  onToggleWorkflowExpanded,
  lecturerWorkflowSteps,
  onNavigate,
  onAdminTabChange,
  onStudentTabChange,
  onCloseMobile,
}) => {
  const { activeThemeId, currentTheme } = useTheme();
  const isWorkflowActive = ['upload', 'generate', 'review', 'bank'].includes(currentScreen);
  const activeStyle =
    activeThemeId !== 'default'
      ? { backgroundColor: `${currentTheme.colors.primary}15`, color: currentTheme.colors.primary }
      : undefined;

  return (
    <nav className="flex-1 py-3 px-3 space-y-1.5 overflow-y-auto relative z-10">
        {isStudent ? (
          <>
            {STUDENT_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = (currentScreen === 'support' ? 'support' : studentTab) === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`nav-student-${item.id}-btn`}
                  title={item.label}
                  onClick={() => {
                    onStudentTabChange?.(item.id);
                    onNavigate(item.id === 'support' ? 'support' : 'dashboard');
                    onCloseMobile?.();
                  }}
                  style={isActive ? activeStyle : undefined}
                  className={`w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-2xl text-left transition-colors cursor-pointer ${
                    isActive
                      ? activeThemeId === 'default'
                        ? 'bg-[#dff5f4] text-[#007d80] font-bold'
                        : 'font-bold'
                      : 'text-slate-600 hover:bg-slate-50 font-medium'
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${isActive && activeThemeId === 'default' ? 'text-[#008689]' : isActive ? '' : 'text-slate-500'}`} />
                  <span className="text-xs truncate">{item.label}</span>
                </button>
              );
            })}
            <div className="mt-3 p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 space-y-1">
              <div className="font-bold flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                <span>Gói Học tập Miễn phí 100%</span>
              </div>
              <p className="text-xs text-emerald-700 leading-snug">Tham gia lớp học, ôn tập &amp; thi thử cùng AI.</p>
            </div>
          </>
        ) : isSystemAdmin ? (
          <>
            <div className="px-3 pb-1.5 text-[10px] font-extrabold uppercase tracking-wider text-slate-400">
              Phân Hệ Quản Trị
            </div>
            {ADMIN_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const matched = item.adminSubTab ? ADMIN_GROUP_TABS[item.adminSubTab] || [item.adminSubTab] : [];
              const isActive = currentScreen === 'admin_portal' && Boolean(adminTab && matched.includes(adminTab));
              return (
                <button
                  key={item.adminSubTab || item.id}
                  type="button"
                  data-testid={`nav-admin-${item.adminSubTab || item.id}-btn`}
                  title={item.label}
                  onClick={() => {
                    onNavigate('admin_portal');
                    if (item.adminSubTab && onAdminTabChange) onAdminTabChange(item.adminSubTab);
                  }}
                  style={isActive ? activeStyle : undefined}
                  className={`relative w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-2xl text-left transition-colors cursor-pointer ${
                    isActive
                      ? activeThemeId === 'default'
                        ? 'bg-[#E4F7F7] text-[#007F85] font-bold'
                        : 'font-bold'
                      : 'text-slate-600 hover:bg-slate-50 font-medium'
                  }`}
                >
                  {isActive && (
                    <span
                      className="absolute -left-3 top-2 bottom-2 w-1 rounded-r-full"
                      style={{ backgroundColor: activeThemeId === 'default' ? '#008F95' : currentTheme.colors.primary }}
                    />
                  )}
                  <Icon className={`w-4 h-4 shrink-0 ${isActive && activeThemeId === 'default' ? 'text-[#008F95]' : isActive ? '' : 'text-slate-500'}`} />
                  <span className="text-xs truncate">{item.label}</span>
                </button>
              );
            })}
          </>
        ) : (
          <>
            {LECTURER_PRIMARY_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = currentScreen === item.id;
              const isClosed =
                (item.id === 'forum' && sysConfig.feature_flags.forum_enabled === false) ||
                (item.id === 'qgroup' && sysConfig.feature_flags.qgroup_enabled === false);
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`nav-${item.id}-btn`}
                  title={item.label}
                  onClick={() => onNavigate(item.id)}
                  style={isActive ? activeStyle : undefined}
                  className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-left transition-colors cursor-pointer ${
                    isActive
                      ? activeThemeId === 'default'
                        ? 'bg-[#dff5f4] text-[#007d80] font-bold'
                        : 'font-bold'
                      : 'text-slate-600 hover:bg-slate-50 font-medium'
                  }`}
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    <Icon className={`w-4 h-4 shrink-0 ${isActive && activeThemeId === 'default' ? 'text-[#008689]' : isActive ? '' : 'text-slate-500'}`} />
                    <span className="text-xs truncate">{item.label}</span>
                  </span>
                  {isClosed ? (
                    <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                      Bảo trì
                    </span>
                  ) : (
                    item.id === 'qgroup' && unreadQGroupCount > 0 && currentScreen !== 'qgroup' && (
                      <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-500 text-white shadow-sm animate-pulse shrink-0">
                        {unreadQGroupCount > 99 ? '99+' : unreadQGroupCount}
                      </span>
                    )
                  )}
                </button>
              );
            })}

            <div className="pt-2">
              <button
                type="button"
                data-testid="sidebar-workflow-toggle-btn"
                onClick={onToggleWorkflowExpanded}
                className="w-full flex items-center justify-between px-3 py-2 rounded-2xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-800 cursor-pointer"
              >
                <span className="flex items-center gap-2 min-w-0">
                  <span className={`w-5 h-5 rounded-md flex items-center justify-center shrink-0 ${isWorkflowActive ? 'bg-[#008689] text-white' : 'bg-teal-50 text-[#008689]'}`}>
                    <Layers className="w-3 h-3" />
                  </span>
                  <span className="truncate">Quy trình Tạo Đề</span>
                  <span className="text-[10px] font-black px-1.5 py-0.5 bg-teal-100 text-teal-800 rounded-md shrink-0">
                    4 bước
                  </span>
                </span>
                <span className="flex items-center gap-1 shrink-0">
                  {pendingReviewCount > 0 && (
                    <span className="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                      {pendingReviewCount}
                    </span>
                  )}
                  {isWorkflowExpanded ? <ChevronDown className="w-3.5 h-3.5 text-slate-500" /> : <ChevronRight className="w-3.5 h-3.5 text-slate-500" />}
                </span>
              </button>

              {isWorkflowExpanded && (
                <div className="mt-1.5 pl-2.5 ml-2.5 border-l-2 border-teal-100 space-y-1">
                  {lecturerWorkflowSteps.map((item) => {
                    const Icon = item.icon;
                    const isActive = currentScreen === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        data-testid={`nav-${item.id}-btn`}
                        title={item.stepTag ? `${item.stepTag}: ${item.label}` : item.label}
                        onClick={() => onNavigate(item.id)}
                        style={isActive ? activeStyle : undefined}
                        className={`group w-full flex items-center justify-between px-3 py-2 rounded-2xl text-left transition-colors cursor-pointer ${
                          isActive
                            ? activeThemeId === 'default'
                              ? 'bg-[#dff5f4] text-[#007d80] font-bold'
                              : 'font-bold'
                            : 'text-slate-600 hover:bg-slate-50 font-medium'
                        }`}
                      >
                        <span className="flex items-center gap-2 min-w-0">
                          <Icon className={`w-3.5 h-3.5 shrink-0 ${isActive && activeThemeId === 'default' ? 'text-[#008689]' : isActive ? '' : 'text-slate-500'}`} />
                          <span className="min-w-0 block">
                            <span className={`block text-[9px] font-black uppercase tracking-wider leading-none ${isActive ? 'text-[#008F95]' : 'text-slate-400'}`}>
                              {item.stepTag}
                            </span>
                            <span className={`text-[11px] truncate block leading-tight mt-0.5 ${isActive ? 'text-[#007d80] font-bold' : 'text-slate-700 group-hover:text-slate-900 font-medium'}`}>
                              {item.label}
                            </span>
                          </span>
                        </span>
                        {item.badge !== undefined && (
                          <span className="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                            {item.badge}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}

      {!isSystemAdmin && (
        <div className="pt-2.5 mt-2 border-t border-slate-100/90 flex items-center justify-center gap-4">
          <a
            data-testid="sidebar-social-tiktok-link"
            href="https://www.tiktok.com/@quizgen.ai.team?_r=1&_t=ZS-9C6MLt0Fjxl"
            target="_blank"
            rel="noopener noreferrer"
            title="TikTok QuizGen AI"
            aria-label="TikTok QuizGen AI"
            className="p-1 text-slate-400 hover:text-slate-900 transition-colors"
          >
            <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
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
            <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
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
            <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M23.5 6.19a3.02 3.02 0 0 0-2.12-2.14C19.5 3.55 12 3.55 12 3.55s-7.5 0-9.38.5A3.02 3.02 0 0 0 .5 6.19C0 8.07 0 12 0 12s0 3.93.5 5.81a3.02 3.02 0 0 0 2.12 2.14c1.88.5 9.38.5 9.38.5s7.5 0 9.38-.5a3.02 3.02 0 0 0 2.12-2.14C24 15.93 24 12 24 12s0-3.93-.5-5.81zM9.55 15.57V8.43L15.82 12l-6.27 3.57z" />
            </svg>
          </a>
        </div>
      )}
    </nav>
  );
};
