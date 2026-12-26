import React, { useState, useRef, useEffect } from 'react';
import {
  ArrowLeft,
  Hash,
  Star,
  Copy,
  Users,
  UserPlus,
  Headphones,
  ChevronDown,
  Bell,
  BellOff,
  MoreVertical,
  Pin,
  User,
  Info,
  ChevronRight,
  Sparkles,
  FileText,
  Settings,
  UserCheck,
  Trash2,
  UserMinus,
  EyeOff,
  LogOut,
  Menu,
  FolderArchive,
  History,
  Link2,
  Megaphone,
} from 'lucide-react';
import { QGroup } from '../../types';
import { isConversationPinned, isGroupMuted } from '../../utils/notificationPrefs';
import { UserAvatar } from '../common/UserAvatar';
import { formatLastActiveLabel, type FriendPresenceEntry } from '../../hooks/usePresenceHeartbeat';

export interface ActiveChatInfo {
  displayName: string;
  avatarInitials: string;
  partnerEmail?: string;
  avatarUrl?: string;
  displayRoleOrMembers: string;
}

interface ChatHeaderProps {
  activeGroup: QGroup;
  activeInfo: ActiveChatInfo;
  myEmail: string;
  isStarred: boolean;
  isHuddleActive?: boolean;
  activeHuddleCount?: number;
  presenceEntry?: FriendPresenceEntry | null;
  onToggleStarred: () => void;
  onBackToMobileList: () => void;
  onOpenMobileMenu?: () => void;
  onOpenProfile: (email: string | null, name: string) => void;
  onOpenDetails: (group: QGroup, tab?: 'about' | 'members') => void;
  onOpenDirectAddMember: () => void;
  onOpenHuddle: () => void;
  onToggleMute: (group: QGroup) => void;
  onTogglePinConversation: (group: QGroup) => void;
  onOpenCanvas: () => void;
  onOpenSummarize: () => void;
  onOpenChannelSettings: () => void;
  onOpenSharedMedia?: () => void;
  onOpenTransferOwnership: (group: QGroup) => void;
  onDeleteChat: (group: QGroup) => void;
  onHideChat?: (group: QGroup) => void;
  onUnfriend: (email: string, name: string) => void;
  onDisbandGroup: (group: QGroup) => void;
  onLeaveGroup: (group: QGroup) => void;
  onOpenStudyHistory?: () => void;
  onOpenStudyAnnouncements?: () => void;
  isStudent?: boolean;
  onShowToast: (type: 'info' | 'success' | 'warning' | 'error', title: string, message: string) => void;
}

export const ChatHeader: React.FC<ChatHeaderProps> = ({
  activeGroup,
  activeInfo,
  myEmail,
  isStarred,
  isHuddleActive = false,
  activeHuddleCount = 0,
  presenceEntry,
  onToggleStarred,
  onBackToMobileList,
  onOpenMobileMenu,
  onOpenProfile,
  onOpenDetails,
  onOpenDirectAddMember,
  onOpenHuddle,
  onToggleMute,
  onTogglePinConversation,
  onOpenCanvas,
  onOpenSummarize,
  onOpenSharedMedia,
  onOpenChannelSettings,
  onOpenTransferOwnership,
  onDeleteChat,
  onHideChat,
  onUnfriend,
  onDisbandGroup,
  onLeaveGroup,
  onOpenStudyHistory,
  onOpenStudyAnnouncements,
  isStudent = false,
  onShowToast,
}) => {
  const [isHeaderMenuOpen, setIsHeaderMenuOpen] = useState(false);
  const headerMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (headerMenuRef.current && !headerMenuRef.current.contains(e.target as Node)) {
        setIsHeaderMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const isDirectChat = Boolean(activeGroup.isDirect || activeGroup.type === 'direct');
  const isUnfriended = isDirectChat && Boolean((activeGroup as any)?.isUnfriended);
  const showPresence = isDirectChat && !isUnfriended && Boolean(presenceEntry && !presenceEntry.hidden);
  const isPartnerOnline = showPresence && Boolean(presenceEntry?.isOnline);
  const presenceLabel = showPresence ? formatLastActiveLabel(presenceEntry) : '';
  const isGroupOwner = (activeGroup.ownerEmail || '').toLowerCase() === myEmail.toLowerCase();
  const isActivePinned = isConversationPinned(activeGroup.id, myEmail, activeGroup.pinnedBy) || Boolean(activeGroup.isPinned);
  const isActiveMuted = isGroupMuted(activeGroup.id, myEmail) || Boolean(activeGroup.muted);

  return (
    <div
      data-testid="qgroup-chat-header"
      data-group-id={activeGroup.id}
      data-partner-email={activeInfo.partnerEmail || ''}
      className="px-3 sm:px-4 py-2 sm:py-2.5 border-b border-slate-200 flex items-center justify-between gap-2 bg-white shrink-0"
    >
      <div className="flex items-center gap-2 sm:gap-3 min-w-0">
        {/* Mobile Back Button */}
        <button
          data-testid="qgroup-header-mobile-back-btn"
          type="button"
          onClick={onBackToMobileList}
          className="md:hidden p-1.5 -ml-1 rounded-lg hover:bg-slate-100 text-slate-700 flex items-center justify-center shrink-0 cursor-pointer"
          title="Quay lại danh sách hội nhóm"
        >
          <ArrowLeft className="w-5 h-5 text-slate-700" />
        </button>

        <div
          onClick={() => {
            if (isDirectChat) {
              onOpenProfile(activeInfo.partnerEmail || null, activeInfo.displayName);
            } else {
              onOpenDetails(activeGroup);
            }
          }}
          className="shrink-0 cursor-pointer hover:opacity-90 transition-opacity"
        >
          {isDirectChat ? (
            <UserAvatar
              avatarUrl={activeInfo.avatarUrl}
              name={activeInfo.displayName}
              email={activeInfo.partnerEmail}
              size="md"
              rounded="rounded-lg"
              className="w-9 h-9"
              showOnlineIndicator={showPresence}
              isOnline={isPartnerOnline}
              title={`Xem hồ sơ của ${activeInfo.displayName}`}
            />
          ) : (
            <div className="w-9 h-9 rounded-lg bg-slate-200 text-slate-700 font-bold text-xs flex items-center justify-center">
              <Hash className="w-5 h-5 text-slate-700" />
            </div>
          )}
        </div>

        <div className="min-w-0">
          <div className="flex items-center gap-1.5 sm:gap-2">
            <h3
              data-testid="chat-header-title"
              onClick={() => {
                if (isDirectChat) {
                  onOpenProfile(activeInfo.partnerEmail || null, activeInfo.displayName);
                } else {
                  onOpenDetails(activeGroup);
                }
              }}
              className="text-sm font-bold text-slate-900 truncate cursor-pointer hover:underline flex items-center gap-1"
            >
              {!isDirectChat && (
                <Hash className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              )}
              <span className="truncate">{activeInfo.displayName}</span>
            </h3>

            {/* Star Button */}
            <button
              data-testid="qgroup-header-star-btn"
              type="button"
              onClick={onToggleStarred}
              className={`hidden sm:inline-flex p-1 rounded-md transition-colors ${
                isStarred ? 'text-amber-500 hover:text-amber-600' : 'text-slate-400 hover:text-slate-600'
              }`}
              title={isStarred ? 'Bỏ đánh dấu sao' : 'Đánh dấu sao'}
            >
              <Star className={`w-3.5 h-3.5 ${isStarred ? 'fill-current' : ''}`} />
            </button>

            {!isDirectChat && (
              <button
                data-testid="qgroup-header-copy-code-btn"
                type="button"
                onClick={() => {
                  void navigator.clipboard.writeText(activeGroup.code).catch(() => {});
                  onShowToast('info', 'Đã sao chép mã phòng', activeGroup.code);
                }}
                className="hidden sm:inline-flex px-2 py-0.5 rounded-md bg-slate-100 hover:bg-slate-200 text-[11px] font-mono text-slate-600 items-center gap-1 transition-colors"
                title="Sao chép mã phòng"
              >
                {activeGroup.code}
                <Copy className="w-2.5 h-2.5 text-slate-500" />
              </button>
            )}
          </div>

          <p className="text-[11px] text-slate-500 truncate flex items-center gap-1.5">
            {isDirectChat ? (
              isUnfriended ? (
                <span className="text-slate-400 truncate">{activeInfo.displayRoleOrMembers}</span>
              ) : showPresence ? (
                <span className={`flex items-center gap-1 font-medium truncate ${isPartnerOnline ? 'text-emerald-600' : 'text-slate-500'}`}>
                  <span className={`w-1.5 h-1.5 rounded-full inline-block shrink-0 ${isPartnerOnline ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                  <span className="shrink-0">{presenceLabel}</span>
                  <span className="text-slate-400 ml-1 truncate">• {activeInfo.displayRoleOrMembers}</span>
                </span>
              ) : (
                <span className="text-slate-500 truncate">{activeInfo.displayRoleOrMembers}</span>
              )
            ) : (
              <>
                <span
                  onClick={() => onOpenDetails(activeGroup, 'members')}
                  className="hover:underline cursor-pointer hover:text-slate-900 font-medium inline-flex items-center gap-1"
                >
                  <Users className="w-3.5 h-3.5 text-slate-400" />
                  <span>{activeGroup.memberCount ?? (activeGroup.members || []).length} thành viên</span>
                </span>
                {activeGroup.department && <span className="truncate hidden sm:inline">• {activeGroup.department}</span>}
              </>
            )}
          </p>
        </div>
      </div>

      {/* Slack Header Action Buttons */}
      <div className="flex items-center gap-1 sm:gap-1.5 shrink-0 relative">
        {/* Nút Lịch sử Ôn tập & Thi thử (chỉ hiện trong # Kênh học tập) */}
        {!isDirectChat && onOpenStudyHistory && (
          <button
            type="button"
            data-testid="qgroup-header-study-history-btn"
            onClick={onOpenStudyHistory}
            className="w-8 h-8 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 flex items-center justify-center transition-colors border border-indigo-200/70 cursor-pointer"
            title="Lịch sử Ôn tập & Thi thử của lớp"
            aria-label="Lịch sử Ôn tập & Thi thử"
          >
            <History className="w-4 h-4 text-indigo-600 shrink-0" />
          </button>
        )}

        {/* Nút thêm thành viên trực tiếp vào kênh (chỉ giảng viên/owner) */}
        {!isDirectChat && !isStudent && (
          <button
            type="button"
            data-testid="qgroup-header-add-member-btn"
            onClick={onOpenDirectAddMember}
            className="w-8 h-8 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] flex items-center justify-center transition-colors border border-teal-200/60 cursor-pointer"
            title="Thêm thành viên trực tiếp vào kênh"
            aria-label="Thêm thành viên"
          >
            <UserPlus className="w-4 h-4 text-[#008689] shrink-0" />
          </button>
        )}

        {/* Huddle Button - Icon only */}
        <button
          type="button"
          data-testid="qgroup-header-huddle-btn"
          disabled={isUnfriended}
          onClick={() => {
            if (isUnfriended) return;
            onOpenHuddle();
          }}
          className={`relative w-8 h-8 flex items-center justify-center rounded-lg shrink-0 transition-all shadow-xs ${
            isUnfriended
              ? 'bg-slate-200 text-slate-400 border border-slate-300 cursor-not-allowed opacity-70'
              : isHuddleActive
                ? 'bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white shadow-md ring-2 ring-emerald-400 animate-pulse cursor-pointer'
                : 'bg-teal-600 hover:bg-teal-700 text-white border border-teal-500 cursor-pointer'
          }`}
          title={
            isUnfriended
              ? 'Hai bạn hiện chưa kết bạn — cần kết bạn lại để gọi Huddle.'
              : isHuddleActive
                ? `Đang có ${activeHuddleCount} người đàm thoại. Bấm để tham gia ngay!`
                : 'Bắt đầu thảo luận nhanh (Huddle)'
          }
          aria-label="Huddle"
        >
          <Headphones className={`w-4 h-4 shrink-0 ${isUnfriended ? 'text-slate-400' : 'text-white'}`} />
          {isHuddleActive && (
            <span className="absolute -top-1 -right-1 min-w-[14px] h-3.5 px-0.5 rounded-full bg-emerald-400 text-[9px] font-bold text-slate-950 flex items-center justify-center">
              {activeHuddleCount > 0 ? activeHuddleCount : ''}
            </span>
          )}
        </button>

        {/* Notifications */}
        <button
          type="button"
          data-testid="qgroup-header-mute-btn"
          onClick={() => onToggleMute(activeGroup)}
          className="w-8 h-8 flex items-center justify-center rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
          title={isActiveMuted ? 'Bật thông báo' : 'Tắt thông báo'}
          aria-label={isActiveMuted ? 'Bật thông báo' : 'Tắt thông báo'}
        >
          {isActiveMuted ? <BellOff className="w-4 h-4 text-amber-500" /> : <Bell className="w-4 h-4" />}
        </button>

        {/* Three dots menu */}
        <div className="relative" ref={headerMenuRef} data-testid="qgroup-header-menu-wrapper">
          <button
            type="button"
            data-testid="chat-header-menu"
            onClick={() => setIsHeaderMenuOpen((prev) => !prev)}
            className={`w-8 h-8 flex items-center justify-center rounded-lg transition-colors cursor-pointer border ${
              isHeaderMenuOpen
                ? 'bg-slate-200 text-slate-900 border-slate-300'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100 border-slate-200/60'
            }`}
            title="Tùy chọn kênh"
            aria-label="Tùy chọn kênh"
          >
            <MoreVertical className="w-4 h-4" />
          </button>

          {isHeaderMenuOpen && (
            <div
              data-testid="qgroup-header-menu-dropdown"
              className="absolute right-0 top-full mt-1.5 w-60 bg-white rounded-xl shadow-2xl border border-slate-200 py-1.5 z-50 text-xs divide-y divide-slate-100 animate-fadeIn"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="py-1">
                <button
                  data-testid="qgroup-menu-huddle-btn"
                  type="button"
                  disabled={isUnfriended}
                  title={isUnfriended ? 'Cần kết bạn lại để gọi Huddle.' : 'Tham gia đàm thoại Huddle'}
                  onClick={() => {
                    if (isUnfriended) return;
                    setIsHeaderMenuOpen(false);
                    onOpenHuddle();
                  }}
                  className={`w-full px-3.5 py-2 text-left flex items-center gap-2.5 font-semibold ${
                    isUnfriended
                      ? 'text-slate-400 cursor-not-allowed opacity-70'
                      : 'hover:bg-emerald-50/60 text-emerald-800 cursor-pointer'
                  }`}
                >
                  <Headphones className={`w-3.5 h-3.5 ${isUnfriended ? 'text-slate-400' : 'text-emerald-600'}`} />
                  <span>{isUnfriended ? 'Gọi Huddle (cần kết bạn lại)' : 'Tham gia đàm thoại Huddle'}</span>
                </button>
                <button
                  data-testid="qgroup-menu-shared-media-btn"
                  type="button"
                  onClick={() => {
                    setIsHeaderMenuOpen(false);
                    if (onOpenSharedMedia) onOpenSharedMedia();
                  }}
                  className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between text-slate-800 font-semibold cursor-pointer"
                >
                  <span className="flex items-center gap-2.5">
                    <FolderArchive className="w-3.5 h-3.5 text-teal-600" />
                    <span>File, Link, Ảnh đã gửi</span>
                  </span>
                  <span className="text-[10px] text-teal-700 bg-teal-50 px-1.5 py-0.5 rounded font-bold border border-teal-200">
                    Kho tệp
                  </span>
                </button>

                <button
                  data-testid="qgroup-menu-pin-btn"
                  type="button"
                  onClick={() => {
                    setIsHeaderMenuOpen(false);
                    onTogglePinConversation(activeGroup);
                  }}
                  className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer"
                >
                  <Pin className={`w-3.5 h-3.5 ${isActivePinned ? 'fill-amber-500 text-amber-500' : 'text-slate-400'}`} />
                  <span>{isActivePinned ? 'Bỏ ghim hội thoại' : 'Ghim hội thoại lên đầu'}</span>
                </button>

                {!isDirectChat && onOpenStudyAnnouncements && (
                  <button
                    data-testid="qgroup-menu-study-announcements-btn"
                    type="button"
                    onClick={() => {
                      setIsHeaderMenuOpen(false);
                      onOpenStudyAnnouncements();
                    }}
                    className="w-full px-3.5 py-2 text-left hover:bg-amber-50/70 flex items-center gap-2.5 text-amber-800 font-semibold cursor-pointer"
                  >
                    <Megaphone className="w-3.5 h-3.5 text-amber-600" />
                    <span>Thông báo lớp học</span>
                  </button>
                )}

                {!isDirectChat && (
                  <button
                    data-testid="qgroup-menu-share-link-btn"
                    type="button"
                    onClick={() => {
                      setIsHeaderMenuOpen(false);
                      const inviteUrl = new URL(window.location.origin);
                      const isStudy = Boolean((activeGroup as any).isStudyChannel || onOpenStudyHistory);
                      inviteUrl.searchParams.set(
                        isStudy ? 'joinStudyGroup' : 'joinGroup',
                        activeGroup.code || activeGroup.id
                      );
                      void navigator.clipboard?.writeText(inviteUrl.toString()).catch(() => {});
                      onShowToast('success', 'Đã sao chép link mời nhóm', inviteUrl.toString());
                    }}
                    className="w-full px-3.5 py-2 text-left hover:bg-teal-50/60 flex items-center gap-2.5 text-[#008689] font-semibold cursor-pointer"
                  >
                    <Link2 className="w-3.5 h-3.5 text-[#008689]" />
                    <span>Chia sẻ link nhóm</span>
                  </button>
                )}

                <button
                  data-testid="qgroup-menu-details-btn"
                  type="button"
                  onClick={() => {
                    setIsHeaderMenuOpen(false);
                    onOpenDetails(activeGroup, 'about');
                  }}
                  className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between text-slate-700 font-medium cursor-pointer"
                >
                  <span className="flex items-center gap-2.5">
                    {isDirectChat ? <User className="w-3.5 h-3.5 text-slate-400" /> : <Settings className="w-3.5 h-3.5 text-slate-400" />}
                    <span>{isDirectChat ? 'Chi tiết đoạn chat' : 'Chi tiết & Cài đặt kênh'}</span>
                  </span>
                  <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                </button>

                {!isDirectChat && (
                  <button
                    data-testid="qgroup-menu-copy-code-btn"
                    type="button"
                    onClick={() => {
                      setIsHeaderMenuOpen(false);
                      void navigator.clipboard.writeText(activeGroup.code).catch(() => {});
                      onShowToast('info', 'Đã sao chép mã phòng', activeGroup.code);
                    }}
                    className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between text-slate-700 font-medium cursor-pointer"
                  >
                    <span className="flex items-center gap-2.5">
                      <Copy className="w-3.5 h-3.5 text-slate-400" />
                      <span>Sao chép mã phòng</span>
                    </span>
                    <span className="font-mono text-[10px] text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">{activeGroup.code}</span>
                  </button>
                )}

                <button
                  data-testid="qgroup-menu-mute-btn"
                  type="button"
                  onClick={() => {
                    setIsHeaderMenuOpen(false);
                    onToggleMute(activeGroup);
                  }}
                  className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer"
                >
                  {activeGroup.muted ? (
                    <>
                      <Bell className="w-3.5 h-3.5 text-slate-600" />
                      <span>Bật thông báo</span>
                    </>
                  ) : (
                    <>
                      <BellOff className="w-3.5 h-3.5 text-slate-400" />
                      <span>Tắt thông báo</span>
                    </>
                  )}
                </button>
              </div>

              {!isDirectChat && isGroupOwner && (
                <div className="py-1">
                  <button
                    data-testid="qgroup-menu-channel-settings-btn"
                    type="button"
                    onClick={() => {
                      setIsHeaderMenuOpen(false);
                      onOpenChannelSettings();
                    }}
                    className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer"
                  >
                    <Settings className="w-3.5 h-3.5 text-slate-600" />
                    <span>Cài đặt nhanh & Quyền tham gia</span>
                  </button>
                  <button
                    data-testid="qgroup-menu-transfer-owner-btn"
                    type="button"
                    onClick={() => {
                      setIsHeaderMenuOpen(false);
                      onOpenTransferOwnership(activeGroup);
                    }}
                    className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer"
                  >
                    <UserCheck className="w-3.5 h-3.5 text-slate-600" />
                    <span>Chuyển quyền Trưởng nhóm</span>
                  </button>
                </div>
              )}

              <div className="py-1">
                {isDirectChat ? (
                  <>
                    <button
                      data-testid="qgroup-menu-delete-dm-btn"
                      type="button"
                      onClick={() => {
                        setIsHeaderMenuOpen(false);
                        if (onHideChat) onHideChat(activeGroup);
                        else onDeleteChat(activeGroup);
                      }}
                      className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer text-xs"
                    >
                      <EyeOff className="w-3.5 h-3.5 text-slate-500" />
                      <span>Ẩn cuộc trò chuyện</span>
                    </button>
                    {activeInfo.partnerEmail && !isUnfriended && (
                      <button
                        type="button"
                        data-action="unfriend"
                        data-testid="chat-header-unfriend-btn"
                        onClick={() => {
                          setIsHeaderMenuOpen(false);
                          onUnfriend(activeInfo.partnerEmail!, activeInfo.displayName);
                        }}
                        className="w-full px-3.5 py-2 text-left hover:bg-rose-50 flex items-center gap-2.5 text-rose-600 font-semibold cursor-pointer text-xs"
                      >
                        <UserMinus className="w-3.5 h-3.5 text-rose-500" />
                        <span>Hủy kết bạn</span>
                      </button>
                    )}
                  </>
                ) : (
                  <>
                    <button
                      data-testid="qgroup-menu-hide-group-btn"
                      type="button"
                      onClick={() => {
                        setIsHeaderMenuOpen(false);
                        if (onHideChat) onHideChat(activeGroup);
                        else onDeleteChat(activeGroup);
                      }}
                      className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center gap-2.5 text-slate-700 font-medium cursor-pointer text-xs"
                    >
                      <EyeOff className="w-3.5 h-3.5 text-slate-500" />
                      <span>Ẩn nhóm trò chuyện</span>
                    </button>
                    {isGroupOwner ? (
                      <button
                        data-testid="qgroup-menu-disband-group-btn"
                        type="button"
                        onClick={() => {
                          setIsHeaderMenuOpen(false);
                          onDisbandGroup(activeGroup);
                        }}
                        className="w-full px-3.5 py-2 text-left hover:bg-rose-50 flex items-center gap-2.5 text-rose-600 font-semibold cursor-pointer text-xs"
                      >
                        <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                        <span>Giải tán nhóm</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        data-action="leave-group"
                        data-testid="chat-header-leave-btn"
                        onClick={() => {
                          setIsHeaderMenuOpen(false);
                          onLeaveGroup(activeGroup);
                        }}
                        className="w-full px-3.5 py-2 text-left hover:bg-rose-50 flex items-center gap-2.5 text-rose-600 font-semibold cursor-pointer text-xs"
                      >
                        <LogOut className="w-3.5 h-3.5 text-rose-500" />
                        <span>Rời khỏi kênh</span>
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
