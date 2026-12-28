import React from 'react';
import type { QGroup } from '../../../types';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { ChannelSidebar } from '../ChannelSidebar';
import { resolveChatDisplayInfo } from '../chatUtils';
import type { StudyGroupSummary, StudySortBy } from '../studyGroupTypes';

interface QGroupSidebarPaneProps {
  showMobileChat: boolean;
  mergedSortedGroups: QGroup[];
  mergedAllGroups: QGroup[];
  qgroups: QGroup[];
  qgroupsRef: React.MutableRefObject<QGroup[]>;
  selectedGroupId: string;
  myEmail: string;
  activeHuddleRoomIds: Set<string>;
  presenceMap: Record<string, any>;
  menuGroupId: string | null;
  filterTab: 'all' | 'unread' | 'groups' | 'friends' | 'invitations';
  setFilterTab: React.Dispatch<React.SetStateAction<'all' | 'unread' | 'groups' | 'friends' | 'invitations'>>;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  totalInvitations: number;
  mergedFriendRequests: any[];
  mergedSentFriendRequests: any[];
  acceptedFriendRequests: any[];
  groupInvitations: any[];
  studyGroups: StudyGroupSummary[];
  selectedStudyGroupId: string;
  isStudent: boolean;
  showArchivedStudyGroups: boolean;
  studyGroupSortBy: StudySortBy;
  hiddenGroupIds: Set<string>;
  setMenuGroupId: React.Dispatch<React.SetStateAction<string | null>>;
  setOpenCreateStudyModal: (open: boolean) => void;
  setSelectedStudyGroupId: (id: string) => void;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  setGroupModalTab: (tab: 'create' | 'join') => void;
  setIsCreateGroupOpen: (open: boolean) => void;
  setIsAddFriendOpen: (open: boolean) => void;
  setShowArchivedStudyGroups: React.Dispatch<React.SetStateAction<boolean>>;
  setStudyGroupSortBy: (sort: StudySortBy) => void;
  setStudySettingsInitialTab: (tab: 'about' | 'members' | 'announcements') => void;
  setStudySettingsTarget: (sg: StudyGroupSummary | null) => void;
  setStudyHistoryTargetAssignmentId: (id: string | null) => void;
  setStudyHistoryTargetAttemptId: (id: string | null) => void;
  setIsStudyHistoryOpen: (open: boolean) => void;
  setDetailsGroup: (g: QGroup | null) => void;
  setChannelDetailsTab: (tab: 'about' | 'members') => void;
  setIsChannelDetailsOpen: (open: boolean) => void;
  markGroupAsRead: (groupId: string) => void;
  ensureStudyGroupChatChannel: (sg: StudyGroupSummary) => void;
  handlePinStudyGroupMessageOrConversation: (sg: StudyGroupSummary) => void;
  handlePatchStudyGroup: (sg: StudyGroupSummary, patch: Record<string, any>, successMsg: string) => Promise<void>;
  handleDeleteStudyGroup: (sg: StudyGroupSummary) => void;
  handleLeaveStudyGroup: (sg: StudyGroupSummary) => void;
  handleOpenUserProfile: (email?: string | null, name?: string | null) => void;
  handleHideGroup: (groupOrId: QGroup | string) => void;
  handleUnhideGroup: (groupId: string) => void;
  onRespondStudentFriendRequest: (req: any, action: 'accept' | 'reject') => Promise<void>;
  onAcceptFriendRequest: (req: any) => Promise<void>;
  onRejectFriendRequest: (req: any) => Promise<void>;
  onCancelStudentFriendRequest: (reqId: string) => Promise<void>;
  onCancelFriendRequest: (reqId: string) => Promise<void>;
  onAcceptGroupInv: (inv: any) => any;
  onRejectGroupInv: (inv: any) => any;
  onToggleMute: (g: QGroup) => any;
  onTogglePinConversation: (g: QGroup) => void;
  onUnfriendStudent: (email: string, name: string) => Promise<void>;
  onUnfriend: (email: string, name: string) => void;
  onLeaveGroup: (g: QGroup) => any;
  onTransferOwner: (g: QGroup) => void;
  onDisbandGroup: (g: QGroup) => any;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  refreshGroups?: () => Promise<any>;
}

export const QGroupSidebarPane: React.FC<QGroupSidebarPaneProps> = (props) => {
  const {
    showMobileChat, mergedSortedGroups, mergedAllGroups, qgroups, qgroupsRef,
    selectedGroupId, myEmail, activeHuddleRoomIds, presenceMap, menuGroupId,
    filterTab, setFilterTab, searchQuery, setSearchQuery, totalInvitations,
    mergedFriendRequests, mergedSentFriendRequests, acceptedFriendRequests, groupInvitations,
    studyGroups, selectedStudyGroupId, isStudent, showArchivedStudyGroups, studyGroupSortBy,
    hiddenGroupIds, setMenuGroupId, setOpenCreateStudyModal, setSelectedStudyGroupId,
    setSelectedGroupId, setShowMobileChat, setGroupModalTab, setIsCreateGroupOpen,
    setIsAddFriendOpen, setShowArchivedStudyGroups, setStudyGroupSortBy,
    setStudySettingsInitialTab, setStudySettingsTarget, setStudyHistoryTargetAssignmentId,
    setStudyHistoryTargetAttemptId, setIsStudyHistoryOpen, setDetailsGroup,
    setChannelDetailsTab, setIsChannelDetailsOpen, markGroupAsRead,
    ensureStudyGroupChatChannel, handlePinStudyGroupMessageOrConversation,
    handlePatchStudyGroup, handleDeleteStudyGroup, handleLeaveStudyGroup,
    handleOpenUserProfile, handleHideGroup, handleUnhideGroup,
    onRespondStudentFriendRequest, onAcceptFriendRequest, onRejectFriendRequest,
    onCancelStudentFriendRequest, onCancelFriendRequest, onAcceptGroupInv, onRejectGroupInv,
    onToggleMute, onTogglePinConversation, onUnfriendStudent, onUnfriend,
    onLeaveGroup, onTransferOwner, onDisbandGroup, onShowToast, refreshGroups,
  } = props;

  return (
    <div className={`md:w-72 lg:w-80 ${showMobileChat ? 'hidden md:flex' : 'flex w-full'} border-r border-slate-200 flex-col shrink-0 h-full`}>
      <ChannelSidebar
        sortedGroups={mergedSortedGroups}
        selectedGroupId={selectedGroupId}
        myEmail={myEmail}
        activeHuddleRoomIds={activeHuddleRoomIds}
        presenceMap={presenceMap}
        menuGroupId={menuGroupId}
        filterTab={filterTab}
        setFilterTab={setFilterTab}
        searchQuery={searchQuery}
        setSearchQuery={setSearchQuery}
        totalInvitations={totalInvitations}
        friendRequests={mergedFriendRequests}
        sentFriendRequests={mergedSentFriendRequests}
        acceptedFriendRequests={acceptedFriendRequests}
        groupInvitations={groupInvitations}
        onAcceptFriend={(req) =>
          (req as any)._isStudentSocial ? void onRespondStudentFriendRequest(req, 'accept') : void onAcceptFriendRequest(req)
        }
        onRejectFriend={(req) =>
          (req as any)._isStudentSocial ? void onRespondStudentFriendRequest(req, 'reject') : void onRejectFriendRequest(req)
        }
        onCancelFriend={(reqId) =>
          mergedSentFriendRequests.some((r) => r.id === reqId && (r as any)._isStudentSocial)
            ? void onCancelStudentFriendRequest(reqId)
            : void onCancelFriendRequest(reqId)
        }
        onOpenAcceptedChat={async (partnerEmail) => {
          const cleanPartner = partnerEmail.trim().toLowerCase();
          const dm = mergedAllGroups.find((g) => {
            if (!g.isDirect || g.isUnfriended) return false;
            const info = resolveChatDisplayInfo(g, myEmail);
            return (info.partnerEmail || '').trim().toLowerCase() === cleanPartner;
          });
          const openRoom = (roomId: string) => {
            setFilterTab('all');
            setOpenCreateStudyModal(false);
            setSelectedStudyGroupId('');
            setSelectedGroupId(roomId);
            setShowMobileChat(true);
            markGroupAsRead(roomId);
          };
          if (dm) {
            openRoom(dm.id);
            return;
          }
          try {
            const res = await apiClient.fetch(`${API_BASE}/documents/friends/open-dm`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ targetEmail: cleanPartner }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data?.group?.id) {
              throw new Error(typeof data?.detail === 'string' ? data.detail : 'Không thể mở lại phòng nhắn tin.');
            }
            await refreshGroups?.();
            openRoom(String(data.group.id));
          } catch (err: any) {
            onShowToast('error', 'Không mở được hội thoại', err?.message || 'Vui lòng thử lại sau giây lát.');
          }
        }}
        onAcceptGroup={onAcceptGroupInv}
        onRejectGroup={onRejectGroupInv}
        onOpenAddFriend={() => setIsAddFriendOpen(true)}
        onOpenCreateGroup={() => {
          setOpenCreateStudyModal(false);
          setSelectedStudyGroupId('');
          setGroupModalTab('create');
          setIsCreateGroupOpen(true);
        }}
        onSelectGroup={(groupId) => {
          setOpenCreateStudyModal(false);
          setSelectedStudyGroupId('');
          setSelectedGroupId(groupId);
          setShowMobileChat(true);
          markGroupAsRead(groupId);
          setMenuGroupId(null);
        }}
        studyGroups={studyGroups}
        selectedStudyGroupId={selectedStudyGroupId}
        isStudent={isStudent}
        showArchivedStudyGroups={showArchivedStudyGroups}
        onToggleShowArchivedStudyGroups={() => setShowArchivedStudyGroups((prev) => !prev)}
        studySortBy={studyGroupSortBy}
        onChangeStudySortBy={setStudyGroupSortBy}
        onSelectStudyGroup={(sgId) => {
          setOpenCreateStudyModal(false);
          const targetSg = studyGroups.find((sg) => sg.id === sgId);
          if (targetSg && !qgroups.some((g) => g.id === sgId)) ensureStudyGroupChatChannel(targetSg);
          setSelectedStudyGroupId(sgId);
          setSelectedGroupId(sgId);
          setShowMobileChat(true);
          markGroupAsRead(sgId);
          setMenuGroupId(null);
        }}
        onOpenCreateStudyGroup={() => setOpenCreateStudyModal(true)}
        onViewStudyDetails={(sg) => {
          setMenuGroupId(null);
          setStudySettingsInitialTab('about');
          setStudySettingsTarget(sg);
        }}
        onOpenStudyHistoryForGroup={(sg) => {
          setMenuGroupId(null);
          ensureStudyGroupChatChannel(sg);
          setSelectedStudyGroupId(sg.id);
          setSelectedGroupId(sg.id);
          setStudyHistoryTargetAssignmentId(null);
          setStudyHistoryTargetAttemptId(null);
          setIsStudyHistoryOpen(true);
        }}
        onOpenStudyAnnouncementsForGroup={(sg) => {
          setMenuGroupId(null);
          setStudySettingsInitialTab('announcements');
          setStudySettingsTarget(sg);
        }}
        onToggleStudyPin={handlePinStudyGroupMessageOrConversation}
        onToggleStudyMute={(sg) => {
          const qg = qgroupsRef.current.find((g) => g.id === sg.id);
          if (qg) onToggleMute(qg);
          setMenuGroupId(null);
        }}
        onToggleStudyArchive={(sg) =>
          void handlePatchStudyGroup(sg, { is_archived: !sg.isArchived }, sg.isArchived ? 'Đã khôi phục lớp.' : 'Đã lưu trữ lớp.')
        }
        onRegenerateStudyCode={(sg) => void handlePatchStudyGroup(sg, { regenerate_code: true }, 'Đã tạo lại mã lớp mới.')}
        onDeleteStudyGroup={handleDeleteStudyGroup}
        onLeaveStudyGroup={handleLeaveStudyGroup}
        onToggleMenu={(groupId, e) => {
          e.stopPropagation();
          setMenuGroupId((p) => (p === groupId ? null : groupId));
        }}
        onViewProfile={(g) => {
          const info = resolveChatDisplayInfo(g, myEmail);
          handleOpenUserProfile(info.partnerEmail, info.displayName);
          setMenuGroupId(null);
        }}
        onViewDetails={(g) => {
          setDetailsGroup(g);
          setChannelDetailsTab('about');
          setIsChannelDetailsOpen(true);
          setMenuGroupId(null);
        }}
        onMute={onToggleMute}
        onTogglePin={(g) => {
          onTogglePinConversation(g);
          setMenuGroupId(null);
        }}
        onDeleteChat={(g) => handleHideGroup(g)}
        hiddenGroupIds={hiddenGroupIds}
        onUnhideGroup={handleUnhideGroup}
        onUnfriend={(g) => {
          const info = resolveChatDisplayInfo(g, myEmail);
          if (!info.partnerEmail) return;
          if (g.id.startsWith('sdm::')) void onUnfriendStudent(info.partnerEmail, info.displayName);
          else onUnfriend(info.partnerEmail, info.displayName);
        }}
        onLeaveGroup={onLeaveGroup}
        onTransferOwner={onTransferOwner}
        onDisbandGroup={onDisbandGroup}
        onCopyCode={(code) => {
          void navigator.clipboard.writeText(code).catch(() => {});
          onShowToast('info', 'Đã sao chép mã phòng', code);
          setMenuGroupId(null);
        }}
      />
    </div>
  );
};
