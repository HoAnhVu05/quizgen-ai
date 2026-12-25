import React from 'react';
import {
  Archive,
  Bell,
  BellOff,
  BookOpen,
  Copy,
  Headphones,
  History,
  Info,
  LogOut,
  Megaphone,
  MoreVertical,
  Pin,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { MenuBtn } from './ConversationItem';
import type { StudyGroupSummary } from './studyGroupTypes';

export interface StudyGroupSidebarItemProps {
  group: StudyGroupSummary;
  isSelected: boolean;
  isMenuOpen: boolean;
  isStudent?: boolean;
  isPinned?: boolean;
  isMuted?: boolean;
  hasActiveHuddle?: boolean;
  isUnread?: boolean;
  onSelect: () => void;
  onMenuToggle: (e: React.MouseEvent) => void;
  onCopyCode?: () => void;
  onViewDetails?: () => void;
  onOpenHistory?: () => void;
  onOpenAnnouncements?: () => void;
  onTogglePin?: () => void;
  onToggleMute?: () => void;
  onToggleArchive?: () => void;
  onRegenerateCode?: () => void;
  onDelete?: () => void;
  onLeave?: () => void;
}

export const StudyGroupSidebarItem: React.FC<StudyGroupSidebarItemProps> = ({
  group,
  isSelected,
  isMenuOpen,
  isStudent = false,
  isPinned = false,
  isMuted = false,
  hasActiveHuddle = false,
  isUnread = false,
  onSelect,
  onMenuToggle,
  onCopyCode,
  onViewDetails,
  onOpenHistory,
  onOpenAnnouncements,
  onTogglePin,
  onToggleMute,
  onToggleArchive,
  onRegenerateCode,
  onDelete,
  onLeave,
}) => {
  const isCoLecturer = !isStudent && group.myMemberRole === 'co_lecturer';
  const isPrimaryOwner = !isStudent && !isCoLecturer;
  const pendingCount = Number(group.pendingCount || 0);
  const effectivePinned = Boolean(isPinned || group.isPinned);

  const hasAnyMenuAction = Boolean(
    onViewDetails ||
      onOpenHistory ||
      onOpenAnnouncements ||
      (group.joinCode && onCopyCode) ||
      onTogglePin ||
      onToggleMute ||
      (!isStudent && (onRegenerateCode || onToggleArchive || (isPrimaryOwner && onDelete))) ||
      ((isStudent || isCoLecturer) && onLeave)
  );

  return (
    <div
      role="button"
      tabIndex={0}
      data-testid="qgroup-sidebar-study-item-btn"
      data-conversation-item="true"
      data-group-id={group.id}
      data-study-group-id={group.id}
      data-study-channel="true"
      data-is-direct="false"
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelect();
        }
      }}
      className={`group relative flex items-center justify-between px-3 py-1.5 mx-1.5 rounded-lg cursor-pointer transition-all select-none ${
        isSelected
          ? 'bg-slate-200/90 text-slate-900 font-bold'
          : isUnread
          ? 'text-slate-900 font-bold bg-slate-50 hover:bg-slate-100'
          : 'text-slate-600 font-medium hover:bg-slate-100 hover:text-slate-900'
      }`}
    >
      <div className="flex items-center gap-2 min-w-0 flex-1 pr-4">
        <BookOpen
          className={`w-4 h-4 shrink-0 transition-colors ${
            isSelected ? 'text-[#008689]' : 'text-slate-400 group-hover:text-[#008689]'
          }`}
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 min-w-0">
            <span className="text-xs truncate">{group.name}</span>
            {hasActiveHuddle && (
              <span
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[9px] font-bold border border-emerald-300 animate-pulse shrink-0"
                title="Đang có đàm thoại Huddle"
              >
                <Headphones className="w-2.5 h-2.5 text-emerald-600" />
                <span>Huddle</span>
              </span>
            )}
            {effectivePinned && <Pin className="w-3 h-3 text-amber-500 fill-amber-500 shrink-0" />}
            {isCoLecturer && (
              <span className="px-1.5 py-0.2 rounded text-[9px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200 shrink-0">
                Đồng GV
              </span>
            )}
            {isStudent && group.myStatus === 'pending' && (
              <span className="px-1.5 py-0.2 rounded text-[9px] font-semibold bg-amber-50 text-amber-700 border border-amber-200 shrink-0">
                Chờ duyệt
              </span>
            )}
            {group.isArchived && (
              <span className="px-1.5 py-0.2 rounded text-[9px] font-semibold bg-slate-100 text-slate-500 border border-slate-200 shrink-0">
                Lưu trữ
              </span>
            )}
            {!isStudent && pendingCount > 0 && (
              <span
                className="px-1.5 py-0.5 rounded-full bg-rose-500 text-white text-[9px] font-bold shrink-0 animate-pulse shadow-2xs"
                title={`Có ${pendingCount} sinh viên chờ duyệt`}
              >
                {pendingCount}
              </span>
            )}
            {isMuted && <BellOff className="w-3 h-3 text-slate-400 shrink-0" />}
          </div>
          <div className="text-[10px] text-slate-400 truncate font-normal">
            {group.joinCode ? `Mã: ${group.joinCode}` : group.subject || 'Lớp HS/SV'} · {group.memberCount || 0} SV
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1 shrink-0">
        {isUnread && <span className="w-2 h-2 rounded-full bg-teal-600 shrink-0" />}
        {hasAnyMenuAction && (
          <button
            data-testid={`qgroup-conv-study-menu-btn-${group.id}`}
            type="button"
            onClick={onMenuToggle}
            className="opacity-0 group-hover:opacity-100 focus:opacity-100 w-6 h-6 rounded hover:bg-slate-300/60 text-slate-500 hover:text-slate-800 flex items-center justify-center transition-all cursor-pointer"
            title="Tùy chọn lớp học tập"
          >
            <MoreVertical className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {isMenuOpen && hasAnyMenuAction && (
        <div
          onClick={(e) => e.stopPropagation()}
          className="absolute right-6 top-8 z-40 w-56 bg-white border border-slate-200 rounded-xl shadow-xl py-1 text-xs animate-fade-in"
        >
          {onViewDetails && (
            <MenuBtn
              testId={`qgroup-conv-study-details-btn-${group.id}`}
              icon={<Info className="w-3.5 h-3.5 text-slate-600" />}
              label="Chi tiết & Quản lý lớp"
              onClick={onViewDetails}
            />
          )}
          {onOpenHistory && (
            <MenuBtn
              testId={`qgroup-conv-study-history-btn-${group.id}`}
              icon={<History className="w-3.5 h-3.5 text-indigo-600" />}
              label="Ôn tập, Thi thử & Giao đề"
              onClick={onOpenHistory}
            />
          )}
          {onOpenAnnouncements && (
            <MenuBtn
              testId={`qgroup-conv-study-announcements-btn-${group.id}`}
              icon={<Megaphone className="w-3.5 h-3.5 text-amber-600" />}
              label="Thông báo lớp"
              onClick={onOpenAnnouncements}
            />
          )}
          {group.joinCode && onCopyCode && (
            <MenuBtn
              testId={`qgroup-conv-study-copy-code-btn-${group.id}`}
              icon={<Copy className="w-3.5 h-3.5 text-slate-500" />}
              label={`Sao chép mã (${group.joinCode})`}
              onClick={onCopyCode}
            />
          )}
          {onTogglePin && (
            <MenuBtn
              testId={`qgroup-conv-study-pin-btn-${group.id}`}
              icon={<Pin className={`w-3.5 h-3.5 ${effectivePinned ? 'text-amber-500 fill-amber-500' : 'text-slate-500'}`} />}
              label={effectivePinned ? 'Bỏ ghim lớp' : 'Ghim lớp lên đầu'}
              onClick={onTogglePin}
            />
          )}
          {onToggleMute && (
            <MenuBtn
              testId={`qgroup-conv-study-mute-btn-${group.id}`}
              icon={isMuted ? <Bell className="w-3.5 h-3.5 text-slate-600" /> : <BellOff className="w-3.5 h-3.5 text-slate-400" />}
              label={isMuted ? 'Bật thông báo' : 'Tắt thông báo'}
              onClick={onToggleMute}
            />
          )}
          {!isStudent && onRegenerateCode && (
            <MenuBtn
              testId={`qgroup-conv-study-regen-code-btn-${group.id}`}
              icon={<RefreshCw className="w-3.5 h-3.5 text-[#008689]" />}
              label="Tạo lại mã lớp mới"
              onClick={onRegenerateCode}
            />
          )}
          {!isStudent && onToggleArchive && (
            <MenuBtn
              testId={`qgroup-conv-study-archive-btn-${group.id}`}
              icon={<Archive className="w-3.5 h-3.5 text-slate-500" />}
              label={group.isArchived ? 'Khôi phục lớp' : 'Lưu trữ lớp'}
              onClick={onToggleArchive}
            />
          )}
          {((!isStudent && isPrimaryOwner && onDelete) || ((isStudent || isCoLecturer) && onLeave)) && (
            <div className="border-t border-slate-100 my-1" />
          )}
          {!isStudent && isPrimaryOwner && onDelete && (
            <MenuBtn
              testId={`qgroup-conv-study-delete-btn-${group.id}`}
              icon={<Trash2 className="w-3.5 h-3.5 text-rose-600" />}
              label="Xóa lớp học tập"
              onClick={onDelete}
              danger
            />
          )}
          {(isStudent || isCoLecturer) && onLeave && (
            <MenuBtn
              testId={`qgroup-conv-study-leave-btn-${group.id}`}
              icon={<LogOut className="w-3.5 h-3.5 text-rose-500" />}
              label="Rời khỏi lớp học tập"
              onClick={onLeave}
              danger
            />
          )}
        </div>
      )}
    </div>
  );
};
