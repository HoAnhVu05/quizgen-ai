import React from 'react';
import { ChevronDown, ChevronRight, Layers, Sparkles } from 'lucide-react';
import { ScreenId } from '../../types';
import { SystemOperationalConfig } from '../../utils/systemConfig';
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
  isCollapsed: boolean;
  studentTab: 'overview' | 'groups' | 'history' | 'support';
  adminTab?: string;
  sysConfig: SystemOperationalConfig;
  unreadQGroupCount: number;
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
  isCollapsed,
  studentTab,
  adminTab,
  sysConfig,
  unreadQGroupCount,
  isWorkflowExpanded,
  onToggleWorkflowExpanded,
  lecturerWorkflowSteps,
  onNavigate,
  onAdminTabChange,
  onStudentTabChange,
  onCloseMobile,
}) => (
  <nav className={`flex-1 py-3 space-y-1 overflow-y-auto relative z-10 ${isCollapsed ? 'px-2' : 'px-3'}`}>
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
              className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                isCollapsed ? 'justify-center h-10' : 'gap-2.5 px-3 py-2.5 text-left'
              } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
            >
              <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
              {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
            </button>
          );
        })}
        {!isCollapsed && (
          <div className="mt-3 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 space-y-1">
            <div className="font-bold flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <span>Miễn phí 100%</span>
            </div>
            <p className="text-xs text-emerald-700 leading-snug">Tham gia lớp học, ôn tập &amp; thi thử cùng AI.</p>
          </div>
        )}
      </>
    ) : isSystemAdmin ? (
      ADMIN_NAV_ITEMS.map((item) => {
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
            className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
              isCollapsed ? 'justify-center h-10' : 'gap-2.5 px-3 py-2.5 text-left'
            } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
          >
            <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
            {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
          </button>
        );
      })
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
              className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                isCollapsed ? 'justify-center h-10 relative' : 'justify-between px-3 py-2.5 text-left'
              } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
            >
              <span className={`flex items-center min-w-0 ${isCollapsed ? '' : 'gap-2.5'}`}>
                <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                {!isCollapsed && <span className="text-xs truncate">{item.label}</span>}
              </span>
              {!isCollapsed && isClosed ? (
                <span className="px-1.5 py-0.5 text-xs font-semibold rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                  Bảo trì
                </span>
              ) : (
                item.id === 'qgroup' && unreadQGroupCount > 0 && currentScreen !== 'qgroup' && (
                  <span className={`${isCollapsed ? 'absolute top-1 right-1 px-1 text-[10px]' : 'px-1.5 text-xs'} py-0.5 font-bold rounded-full bg-rose-500 text-white`}>
                    {unreadQGroupCount > 99 ? '99+' : unreadQGroupCount}
                  </span>
                )
              )}
            </button>
          );
        })}

        <div className="pt-2">
          {!isCollapsed && (
            <button
              type="button"
              data-testid="sidebar-workflow-toggle-btn"
              onClick={onToggleWorkflowExpanded}
              className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-800 cursor-pointer"
            >
              <span className="flex items-center gap-2 min-w-0">
                <Layers className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                <span className="truncate">Quy trình Tạo Đề</span>
              </span>
              {isWorkflowExpanded ? <ChevronDown className="w-4 h-4 text-slate-500" /> : <ChevronRight className="w-4 h-4 text-slate-500" />}
            </button>
          )}

          {(isCollapsed || isWorkflowExpanded) && (
            <div className={isCollapsed ? 'space-y-1' : 'mt-1.5 pl-2.5 ml-2.5 border-l-2 border-teal-100 space-y-1'}>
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
                    className={`w-full flex items-center rounded-xl transition-colors cursor-pointer ${
                      isCollapsed ? 'justify-center h-10 relative' : 'justify-between px-2.5 py-2 text-left'
                    } ${isActive ? 'bg-teal-50 text-[#006d70] font-bold' : 'text-slate-600 hover:bg-slate-50 font-medium'}`}
                  >
                    <span className={`flex items-center min-w-0 ${isCollapsed ? '' : 'gap-2'}`}>
                      <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#008689]' : 'text-slate-500'}`} />
                      {!isCollapsed && (
                        <span className="min-w-0 block">
                          <span className="block text-[10px] font-bold uppercase text-slate-500 leading-none">{item.stepTag}</span>
                          <span className="text-xs truncate block mt-0.5">{item.label}</span>
                        </span>
                      )}
                    </span>
                    {item.badge !== undefined && (
                      <span className={`${isCollapsed ? 'absolute top-1 right-1 px-1 text-[10px]' : 'px-1.5 text-xs'} py-0.5 font-bold rounded-full bg-amber-100 text-amber-800`}>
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
  </nav>
);
