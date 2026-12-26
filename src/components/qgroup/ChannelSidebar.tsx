import React, { useState, useMemo } from 'react';
import {
  UserPlus,
  Plus,
  Search,
  MessageCircle,
  Hash,
  ChevronDown,
  ChevronRight,
  Users,
  EyeOff,
  RotateCcw,
  BookOpen,
  FolderArchive,
} from 'lucide-react';
import type { QGroup, FriendRequest, QGroupInvitation } from '../../types';
import { getCanonicalHuddleRoomId } from '../../utils/huddleRoomId';
import { isConversationPinned, isGroupMuted } from '../../utils/notificationPrefs';
import { ConversationItem } from './ConversationItem';
import { InvitationsPanel } from './InvitationsPanel';
import { StudyGroupSidebarItem } from './StudyGroupSidebarItem';
import type { StudyGroupSummary, StudySortBy } from './studyGroupTypes';
import { deduplicateDMsAndChannels, isGroupHidden, resolveChatDisplayInfo } from './chatUtils';
import { UserAvatar } from '../common/UserAvatar';
import type { PresenceMap } from '../../hooks/usePresenceHeartbeat';

export interface ChannelSidebarProps {
  sortedGroups: QGroup[];
  selectedGroupId: string;
  myEmail: string;
  menuGroupId: string | null;
  filterTab: 'all' | 'unread' | 'invitations' | 'groups' | 'friends';
  setFilterTab: (tab: 'all' | 'unread' | 'invitations' | 'groups' | 'friends') => void;
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  activeHuddleRoomIds?: Set<string>;
  presenceMap?: PresenceMap;
  hiddenGroupIds?: Set<string>;
  onUnhideGroup?: (groupId: string) => void;
  totalInvitations: number;
  friendRequests: FriendRequest[];
  sentFriendRequests: FriendRequest[];
  acceptedFriendRequests?: FriendRequest[];
  groupInvitations: QGroupInvitation[];
  onAcceptFriend: (req: FriendRequest) => void;
  onRejectFriend: (req: FriendRequest) => void;
  onCancelFriend: (reqId: string) => void;
  onOpenAcceptedChat?: (partnerEmail: string) => void;
  onAcceptGroup: (inv: QGroupInvitation) => void;
  onRejectGroup: (inv: QGroupInvitation) => void;
  onOpenAddFriend: () => void;
  onOpenCreateGroup: () => void;
  onSelectGroup: (groupId: string) => void;
  onToggleMenu: (groupId: string, e: React.MouseEvent) => void;
  onViewProfile: (group: QGroup) => void;
  onViewDetails: (group: QGroup) => void;
  onMute: (group: QGroup) => void;
  onTogglePin: (group: QGroup) => void;
  onDeleteChat: (group: QGroup) => void;
  onUnfriend: (group: QGroup) => void;
  onLeaveGroup: (group: QGroup) => void;
  onTransferOwner: (group: QGroup) => void;
  onDisbandGroup: (group: QGroup) => void;
  onCopyCode: (code: string) => void;
  studyGroups?: StudyGroupSummary[];
  selectedStudyGroupId?: string;
  onSelectStudyGroup?: (groupId: string) => void;
  onOpenCreateStudyGroup?: () => void;
  onViewStudyDetails?: (sg: StudyGroupSummary) => void;
  onOpenStudyHistoryForGroup?: (sg: StudyGroupSummary) => void;
  onOpenStudyAnnouncementsForGroup?: (sg: StudyGroupSummary) => void;
  onToggleStudyPin?: (sg: StudyGroupSummary) => void;
  onToggleStudyMute?: (sg: StudyGroupSummary) => void;
  onToggleStudyArchive?: (sg: StudyGroupSummary) => void;
  onRegenerateStudyCode?: (sg: StudyGroupSummary) => void;
  onDeleteStudyGroup?: (sg: StudyGroupSummary) => void;
  onLeaveStudyGroup?: (sg: StudyGroupSummary) => void;
  showArchivedStudyGroups?: boolean;
  onToggleShowArchivedStudyGroups?: () => void;
  studySortBy?: StudySortBy;
  onChangeStudySortBy?: (sort: StudySortBy) => void;
  isStudent?: boolean;
}

export const ChannelSidebar: React.FC<ChannelSidebarProps> = ({
  sortedGroups,
  selectedGroupId,
  myEmail,
  menuGroupId,
  filterTab,
  setFilterTab,
  searchQuery,
  setSearchQuery,
  activeHuddleRoomIds,
  presenceMap,
  totalInvitations,
  friendRequests,
  sentFriendRequests,
  acceptedFriendRequests,
  groupInvitations,
  onAcceptFriend,
  onRejectFriend,
  onCancelFriend,
  onOpenAcceptedChat,
  onAcceptGroup,
  onRejectGroup,
  onOpenAddFriend,
  onOpenCreateGroup,
  onSelectGroup,
  onToggleMenu,
  onViewProfile,
  onViewDetails,
  onMute,
  onTogglePin,
  onDeleteChat,
  onUnfriend,
  onLeaveGroup,
  onTransferOwner,
  onDisbandGroup,
  onCopyCode,
  hiddenGroupIds,
  onUnhideGroup,
  studyGroups = [],
  selectedStudyGroupId = '',
  onSelectStudyGroup,
  onOpenCreateStudyGroup,
  onViewStudyDetails,
  onOpenStudyHistoryForGroup,
  onOpenStudyAnnouncementsForGroup,
  onToggleStudyPin,
  onToggleStudyMute,
  onToggleStudyArchive,
  onRegenerateStudyCode,
  onDeleteStudyGroup,
  onLeaveStudyGroup,
  showArchivedStudyGroups = false,
  onToggleShowArchivedStudyGroups,
  studySortBy = 'pinned_updated',
  onChangeStudySortBy,
  isStudent = false,
}) => {
  const [isChannelsOpen, setIsChannelsOpen] = useState(true);
  const [isStudyGroupsOpen, setIsStudyGroupsOpen] = useState(true);
  const [isDmsOpen, setIsDmsOpen] = useState(true);
  const [isHiddenOpen, setIsHiddenOpen] = useState(false);

  // Chuẩn hóa & Gộp trùng lặp cho tin nhắn trực tiếp 1-1
  const cleanGroups = useMemo(() => {
    return deduplicateDMsAndChannels(sortedGroups);
  }, [sortedGroups]);

  // Nhóm hiển thị bình thường (chưa bị ẩn)
  const visibleGroups = useMemo(() => {
    if (!hiddenGroupIds || hiddenGroupIds.size === 0) return cleanGroups;
    return cleanGroups.filter((g) => !isGroupHidden(g, myEmail, hiddenGroupIds));
  }, [cleanGroups, hiddenGroupIds, myEmail]);

  // Nhóm đang bị ẩn vào thư mục riêng (giữ trạng thái thu gọn mặc định, người dùng tự mở khi cần)
  const hiddenGroups = useMemo(() => {
    if (!hiddenGroupIds || hiddenGroupIds.size === 0) return [];
    return cleanGroups.filter((g) => isGroupHidden(g, myEmail, hiddenGroupIds));
  }, [cleanGroups, hiddenGroupIds, myEmail]);

  const studyGroupIds = useMemo(
    () => new Set((studyGroups || []).map((sg) => sg.id)),
    [studyGroups]
  );

  const filteredStudyGroups = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = (studyGroups || []).filter((sg) => {
      if (!q) return true;
      return (
        sg.name.toLowerCase().includes(q) ||
        (sg.subject || '').toLowerCase().includes(q) ||
        (sg.joinCode || '').toLowerCase().includes(q)
      );
    });
    if (isStudent) return list;
    return [...list].sort((a, b) => {
      if (studySortBy === 'name_asc') {
        return a.name.localeCompare(b.name);
      }
      if (studySortBy === 'member_count') {
        const pinDiff = Number(Boolean(b.isPinned)) - Number(Boolean(a.isPinned));
        if (pinDiff !== 0) return pinDiff;
        return Number(b.memberCount || 0) - Number(a.memberCount || 0) || a.name.localeCompare(b.name);
      }
      if (studySortBy === 'pending_first') {
        const pendDiff = Number(b.pendingCount || 0) - Number(a.pendingCount || 0);
        if (pendDiff !== 0) return pendDiff;
        const pinDiff = Number(Boolean(b.isPinned)) - Number(Boolean(a.isPinned));
        return pinDiff !== 0 ? pinDiff : a.name.localeCompare(b.name);
      }
      const pinDiff = Number(Boolean(b.isPinned)) - Number(Boolean(a.isPinned));
      if (pinDiff !== 0) return pinDiff;
      return Number(Boolean(a.isArchived)) - Number(Boolean(b.isArchived));
    });
  }, [studyGroups, searchQuery, isStudent, studySortBy]);

  const channelGroups = useMemo(
    () => visibleGroups.filter((g) => !g.isDirect && !studyGroupIds.has(g.id) && !(g as any).isStudyChannel),
    [visibleGroups, studyGroupIds]
  );

  const directGroups = useMemo(
    () => visibleGroups.filter((g) => Boolean(g.isDirect)),
    [visibleGroups]
  );

  const renderConversationItem = (group: QGroup) => {
    const roomKey = getCanonicalHuddleRoomId(group);
    const hasActiveHuddle = Boolean(
      activeHuddleRoomIds?.has(roomKey) || (group.id && activeHuddleRoomIds?.has(group.id.toLowerCase()))
    );

    const info = resolveChatDisplayInfo(group, myEmail);
    const partnerEmail = (info.partnerEmail || group.directPartnerEmail || '').trim().toLowerCase();
    const presenceEntry = group.isDirect && partnerEmail ? presenceMap?.[partnerEmail] ?? null : null;

    return (
      <ConversationItem
        key={group.id}
        group={group}
        isSelected={group.id === selectedGroupId}
        myEmail={myEmail}
        isMenuOpen={menuGroupId === group.id}
        hasActiveHuddle={hasActiveHuddle}
        presenceEntry={presenceEntry}
        onSelect={() => onSelectGroup(group.id)}
        onMenuToggle={(e) => onToggleMenu(group.id, e)}
        onViewProfile={() => onViewProfile(group)}
        onViewDetails={() => onViewDetails(group)}
        onMute={() => onMute(group)}
        onTogglePin={() => onTogglePin(group)}
        onDelete={() => onDeleteChat(group)}
        onUnfriend={() => onUnfriend(group)}
        onLeave={() => onLeaveGroup(group)}
        onTransferOwner={() => onTransferOwner(group)}
        onDisband={() => onDisbandGroup(group)}
        onCopyCode={() => onCopyCode(group.code)}
      />
    );
  };

  return (
    <div data-testid="qgroup-sidebar" className="h-full flex flex-col bg-slate-50/80 select-none">
      {/* Sidebar Header */}
      <div className="p-3 border-b border-slate-200/80 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-teal-500 animate-pulse" />
            <h2 className="text-sm font-bold text-slate-800 tracking-tight">Kênh học thuật</h2>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              data-testid="qgroup-add-friend-btn"
              onClick={onOpenAddFriend}
              className="w-7 h-7 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 flex items-center justify-center transition-colors cursor-pointer"
              title={isStudent ? 'Tìm & kết nối bạn học cùng hệ thống' : 'Thêm đồng nghiệp mới'}
            >
              <UserPlus className="w-3.5 h-3.5" />
            </button>
            {!isStudent && onOpenCreateStudyGroup && (
              <button
                type="button"
                data-testid="qgroup-header-create-study-btn"
                onClick={onOpenCreateStudyGroup}
                className="w-7 h-7 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200/80 flex items-center justify-center transition-colors cursor-pointer"
                title="Tạo hoặc tham gia Nhóm học tập HS/SV"
              >
                <BookOpen className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              data-testid="qgroup-create-group-btn"
              onClick={isStudent && onOpenCreateStudyGroup ? onOpenCreateStudyGroup : onOpenCreateGroup}
              className="w-7 h-7 rounded-lg bg-slate-900 hover:bg-slate-800 text-white flex items-center justify-center transition-colors shadow-xs cursor-pointer"
              title={isStudent ? 'Tham gia Lớp học tập mới' : 'Tạo kênh mới hoặc Nhập mã'}
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Search */}
        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            data-testid="qgroup-search-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={isStudent ? 'Tìm kiếm lớp học hoặc bạn bè...' : 'Tìm kiếm kênh hoặc đồng nghiệp...'}
            className="w-full pl-8 pr-3 py-1.5 bg-slate-100 hover:bg-slate-200/70 focus:bg-white border border-transparent focus:border-slate-400 rounded-lg text-xs text-slate-800 placeholder-slate-400 outline-none transition-all"
          />
        </div>

        {/* Filter tabs */}
        <div className="flex items-center gap-1">
          <button
            type="button"
            data-testid="qgroup-filter-all-btn"
            onClick={(e) => {
              e.stopPropagation();
              setFilterTab('all');
            }}
            className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
              filterTab === 'all'
                ? 'bg-slate-900 text-white shadow-2xs'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            Tất cả
          </button>
          <button
            type="button"
            data-testid="qgroup-filter-unread-btn"
            onClick={(e) => {
              e.stopPropagation();
              setFilterTab('unread');
            }}
            className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
              filterTab === 'unread'
                ? 'bg-slate-900 text-white shadow-2xs'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            Chưa đọc
          </button>
          <button
            type="button"
            data-testid="qgroup-filter-invitations-btn"
            onClick={(e) => {
              e.stopPropagation();
              setFilterTab('invitations');
            }}
            className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              filterTab === 'invitations'
                ? 'bg-slate-900 text-white shadow-2xs'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            <span>Lời mời</span>
            {totalInvitations > 0 && (
              <span className="px-1.5 rounded-full text-[10px] font-bold bg-rose-500 text-white">
                {totalInvitations}
              </span>
            )}
          </button>
        </div>
      </div>

      {/* Main Conversation List / Invitations */}
      {filterTab === 'invitations' ? (
        <InvitationsPanel
          myEmail={myEmail}
          friendRequests={friendRequests}
          sentFriendRequests={sentFriendRequests}
          acceptedFriendRequests={acceptedFriendRequests}
          groupInvitations={groupInvitations}
          onAcceptFriend={onAcceptFriend}
          onRejectFriend={onRejectFriend}
          onCancelFriend={onCancelFriend}
          onOpenAcceptedChat={onOpenAcceptedChat}
          onAcceptGroup={onAcceptGroup}
          onRejectGroup={onRejectGroup}
          onBack={() => setFilterTab('all')}
        />
      ) : (
        <div className="flex-1 overflow-y-auto py-2">
          {/* Lời mời kết bạn nổi bật cho tài khoản nhận */}
          {friendRequests.length > 0 && (
            <div
              onClick={() => setFilterTab('invitations')}
              className="mx-2 mb-2 p-2.5 rounded-lg bg-slate-900 text-white flex items-center justify-between gap-2.5 cursor-pointer hover:bg-slate-800 transition-all shadow-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <UserPlus className="w-4 h-4 text-teal-400 shrink-0" />
                <div className="min-w-0">
                  <p className="text-xs font-semibold truncate flex items-center gap-1.5">
                    <span>{friendRequests.length} lời mời kết bạn mới</span>
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 inline-block" />
                  </p>
                  <p className="text-[10px] text-slate-300 truncate">
                    Từ: {friendRequests[0]?.senderName || friendRequests[0]?.senderEmail}
                  </p>
                </div>
              </div>
              <span className="px-2 py-0.5 rounded bg-white/20 text-white text-[10px] font-semibold shrink-0">
                Xem
              </span>
            </div>
          )}

          {filterTab === 'unread' ? (
            cleanGroups.length === 0 ? (
              <div className="p-8 text-center text-slate-400 space-y-2">
                <MessageCircle className="w-8 h-8 mx-auto text-slate-300" />
                <p className="text-xs font-semibold text-slate-600">Không có tin nhắn chưa đọc</p>
              </div>
            ) : (
              <div className="space-y-0.5">
                <div className="px-3 py-1 text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                  Tin nhắn chưa đọc ({cleanGroups.length})
                </div>
                {cleanGroups.map(renderConversationItem)}
              </div>
            )
          ) : (
            <div className="space-y-3">
              {/* SECTION 1: KÊNH CHUYÊN MÔN (Hiển thị với GV hoặc với HS/SV nếu đã tham gia ít nhất 1 kênh) */}
              {(!isStudent || channelGroups.length > 0) && (
              <div>
                <div className="flex items-center justify-between px-3 py-1 text-slate-500 hover:text-slate-800 select-none">
                  <button
                    data-testid="qgroup-sidebar-toggle-channels-btn"
                    type="button"
                    onClick={() => setIsChannelsOpen((prev) => !prev)}
                    className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                  >
                    {isChannelsOpen ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-500" />
                    )}
                    <Hash className="w-3.5 h-3.5" />
                    <span>Kênh chuyên môn ({channelGroups.length})</span>
                  </button>
                  <button
                    data-testid="qgroup-sidebar-create-channel-btn"
                    type="button"
                    onClick={onOpenCreateGroup}
                    className="w-5 h-5 rounded hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center cursor-pointer transition-colors"
                    title="Tạo kênh mới hoặc Nhập mã"
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </button>
                </div>

                {isChannelsOpen && (
                  <div className="space-y-0.5 mt-0.5">
                    {channelGroups.map(renderConversationItem)}
                    {channelGroups.length === 0 && (
                      <p className="px-3 py-1 text-[11px] text-slate-400 italic">Chưa có kênh chuyên môn nào</p>
                    )}
                  </div>
                )}
              </div>
              )}

              {/* SECTION 1.5: # KÊNH HỌC TẬP (Lớp học tập HS/SV, đặt phía trên Tin nhắn trực tiếp) */}
              {onSelectStudyGroup && (
                <div className={isStudent ? '' : 'pt-2 border-t border-slate-200/60'}>
                  <div className="flex items-center justify-between px-3 py-1 text-slate-500 hover:text-slate-800 select-none">
                    <button
                      data-testid="qgroup-sidebar-toggle-study-btn"
                      type="button"
                      onClick={() => setIsStudyGroupsOpen((prev) => !prev)}
                      className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                    >
                      {isStudyGroupsOpen ? (
                        <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5 text-slate-500" />
                      )}
                      <Hash className="w-3.5 h-3.5 text-[#008689]" />
                      <span>Kênh học tập ({filteredStudyGroups.length})</span>
                    </button>
                    {onOpenCreateStudyGroup && (
                      <button
                        data-testid="qgroup-sidebar-create-study-btn"
                        type="button"
                        onClick={onOpenCreateStudyGroup}
                        className="w-5 h-5 rounded hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center cursor-pointer transition-colors"
                        title={isStudent ? 'Tham gia lớp học tập bằng mã' : 'Tạo lớp học tập HS/SV mới'}
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>

                  {isStudyGroupsOpen && (
                    <div className="space-y-1 mt-0.5">
                      {!isStudent && (onToggleShowArchivedStudyGroups || onChangeStudySortBy) && (
                        <div className="px-2.5 pb-1 flex items-center gap-1.5">
                          {onToggleShowArchivedStudyGroups && (
                            <button
                              type="button"
                              data-testid="qgroup-sidebar-study-archive-toggle-btn"
                              onClick={onToggleShowArchivedStudyGroups}
                              className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-semibold border cursor-pointer shrink-0 transition-colors ${
                                showArchivedStudyGroups
                                  ? 'bg-amber-50 border-amber-200 text-amber-800'
                                  : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                              }`}
                              title="Chuyển xem lớp đang dạy hoặc đã lưu trữ"
                            >
                              <FolderArchive className="w-3 h-3" />
                              <span>{showArchivedStudyGroups ? 'Đã lưu trữ' : 'Đang dạy'}</span>
                            </button>
                          )}
                          {onChangeStudySortBy && (
                            <select
                              data-testid="qgroup-sidebar-study-sort-select"
                              value={studySortBy}
                              onChange={(e) => onChangeStudySortBy(e.target.value as StudySortBy)}
                              className="flex-1 min-w-0 px-2 py-1 rounded-md border border-slate-200 bg-white text-[10px] font-semibold text-slate-600 outline-none cursor-pointer"
                            >
                              <option value="pinned_updated">Ghim &amp; Mới nhất</option>
                              <option value="pending_first">Chờ duyệt trước</option>
                              <option value="member_count">Đông SV nhất</option>
                              <option value="name_asc">Tên lớp A → Z</option>
                            </select>
                          )}
                        </div>
                      )}

                      {filteredStudyGroups.map((sg) => {
                        const matchedQGroup = cleanGroups.find((g) => g.id === sg.id);
                        const roomKey = matchedQGroup ? getCanonicalHuddleRoomId(matchedQGroup) : sg.id.toLowerCase();
                        const hasActiveHuddle = Boolean(
                          activeHuddleRoomIds?.has(roomKey) || activeHuddleRoomIds?.has(sg.id.toLowerCase())
                        );
                        const isPinned =
                          Boolean(sg.isPinned) ||
                          isConversationPinned(sg.id, myEmail, matchedQGroup?.pinnedBy) ||
                          Boolean(matchedQGroup?.isPinned);
                        const isMuted =
                          Boolean(sg.muted) || isGroupMuted(sg.id, myEmail) || Boolean(matchedQGroup?.muted);
                        return (
                          <StudyGroupSidebarItem
                            key={sg.id}
                            group={sg}
                            isSelected={selectedStudyGroupId === sg.id}
                            isMenuOpen={menuGroupId === sg.id}
                            isStudent={isStudent}
                            isPinned={isPinned}
                            isMuted={isMuted}
                            hasActiveHuddle={hasActiveHuddle}
                            onSelect={() => onSelectStudyGroup(sg.id)}
                            onMenuToggle={(e) => onToggleMenu(sg.id, e)}
                            onCopyCode={sg.joinCode ? () => onCopyCode(sg.joinCode!) : undefined}
                            onViewDetails={
                              onViewStudyDetails
                                ? () => onViewStudyDetails(sg)
                                : matchedQGroup
                                ? () => onViewDetails(matchedQGroup)
                                : undefined
                            }
                            onOpenHistory={onOpenStudyHistoryForGroup ? () => onOpenStudyHistoryForGroup(sg) : undefined}
                            onOpenAnnouncements={
                              onOpenStudyAnnouncementsForGroup ? () => onOpenStudyAnnouncementsForGroup(sg) : undefined
                            }
                            onTogglePin={
                              onToggleStudyPin
                                ? () => onToggleStudyPin(sg)
                                : matchedQGroup
                                ? () => onTogglePin(matchedQGroup)
                                : undefined
                            }
                            onToggleMute={
                              onToggleStudyMute
                                ? () => onToggleStudyMute(sg)
                                : matchedQGroup
                                ? () => onMute(matchedQGroup)
                                : undefined
                            }
                            onToggleArchive={onToggleStudyArchive ? () => onToggleStudyArchive(sg) : undefined}
                            onRegenerateCode={onRegenerateStudyCode ? () => onRegenerateStudyCode(sg) : undefined}
                            onDelete={onDeleteStudyGroup ? () => onDeleteStudyGroup(sg) : undefined}
                            onLeave={onLeaveStudyGroup ? () => onLeaveStudyGroup(sg) : undefined}
                          />
                        );
                      })}
                      {filteredStudyGroups.length === 0 && (
                        <p className="px-3 py-1 text-[11px] text-slate-400 italic">
                          {showArchivedStudyGroups ? 'Không có lớp đã lưu trữ' : 'Chưa có lớp học tập nào'}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* SECTION 2: TIN NHẮN TRỰC TIẾP */}
              <div className="pt-2 border-t border-slate-200/60">
                <div className="flex items-center justify-between px-3 py-1 text-slate-500 hover:text-slate-800 select-none">
                  <button
                    data-testid="qgroup-sidebar-toggle-dms-btn"
                    type="button"
                    onClick={() => setIsDmsOpen((prev) => !prev)}
                    className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                  >
                    {isDmsOpen ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-500" />
                    )}
                    <Users className="w-3.5 h-3.5" />
                    <span>Tin nhắn trực tiếp ({directGroups.length})</span>
                  </button>
                  <button
                    data-testid="qgroup-sidebar-add-dm-btn"
                    type="button"
                    onClick={onOpenAddFriend}
                    className="w-5 h-5 rounded hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center cursor-pointer transition-colors"
                    title={isStudent ? 'Tìm & kết bạn (Bạn học / Giảng viên)' : 'Thêm đồng nghiệp mới'}
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </button>
                </div>

                {isDmsOpen && (
                  <div className="space-y-0.5 mt-0.5">
                    {directGroups.map(renderConversationItem)}
                    {directGroups.length === 0 && (
                      <p className="px-3 py-1 text-[11px] text-slate-400 italic">Chưa có tin nhắn 1-1 nào</p>
                    )}
                  </div>
                )}
              </div>

              {/* SECTION 3: CUỘC TRÒ CHUYỆN ĐÃ ẨN (Chỉ hiện khi có mục ẩn, thu gọn mặc định & hiển thị phẳng đồng nhất) */}
              {hiddenGroups.length > 0 && (
                <div className="pt-2 border-t border-slate-200/60">
                  <div className="flex items-center justify-between px-3 py-1 text-slate-500 hover:text-slate-800 select-none">
                    <button
                      data-testid="qgroup-sidebar-toggle-hidden-btn"
                      type="button"
                      onClick={() => setIsHiddenOpen((prev) => !prev)}
                      className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                    >
                      {isHiddenOpen ? (
                        <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5 text-slate-500" />
                      )}
                      <EyeOff className="w-3.5 h-3.5" />
                      <span>Cuộc trò chuyện đã ẩn ({hiddenGroups.length})</span>
                    </button>
                  </div>

                  {isHiddenOpen && (
                    <div className="space-y-0.5 mt-0.5">
                      {hiddenGroups.map((g) => {
                        const info = resolveChatDisplayInfo(g, myEmail);
                        const isSelected = g.id === selectedGroupId;
                        return (
                          <div
                            key={g.id}
                            data-group-id={g.id}
                            onClick={() => onSelectGroup(g.id)}
                            className={`group relative flex items-center justify-between px-3 py-1.5 mx-1.5 rounded-lg cursor-pointer transition-all select-none ${
                              isSelected
                                ? 'bg-slate-200/90 text-slate-900 font-bold'
                                : 'text-slate-600 font-medium hover:bg-slate-100 hover:text-slate-900'
                            }`}
                          >
                            <div className="flex items-center gap-2.5 min-w-0 flex-1 pr-2">
                              {g.isDirect ? (
                                <UserAvatar
                                  avatarUrl={info.avatarUrl}
                                  name={info.displayName}
                                  email={info.partnerEmail}
                                  size="xs"
                                  rounded="rounded-md"
                                  className="w-5 h-5 text-[9px] shrink-0 opacity-85"
                                />
                              ) : (
                                <Hash className="w-4 h-4 shrink-0 text-slate-400" />
                              )}
                              <span className="text-xs truncate">{info.displayName}</span>
                            </div>
                            <button
                              data-testid={`qgroup-unhide-group-btn-${g.id}`}
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                if (onUnhideGroup) onUnhideGroup(g.id);
                              }}
                              className="w-6 h-6 rounded hover:bg-slate-200/80 text-slate-400 hover:text-[#008689] flex items-center justify-center transition-colors cursor-pointer shrink-0"
                              title="Hiện lại cuộc trò chuyện"
                            >
                              <RotateCcw className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
