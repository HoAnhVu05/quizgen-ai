import React from 'react';
import type { QGroup, ScreenId, UserProfile } from '../../../types';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { DocumentPreviewModal } from '../../DocumentPreviewModal';
import { ConfirmModal } from '../QGroupConfirmModal';
import { ChannelDetailsModal } from '../ChannelDetailsModal';
import { ChannelSettingsModal } from '../ChannelSettingsModal';
import { AiSummarizeModal, HuddleCallModal } from '../HuddleAndAiModals';
import { FriendModal } from '../FriendModal';
import { DirectAddMemberModal } from '../DirectAddMemberModal';
import { CreateOrJoinGroupModal } from '../CreateOrJoinGroupModal';
import { MediaLightboxModal } from '../MediaLightboxModal';
import { SharedMediaDrawer } from '../SharedMediaDrawer';
import { TextbookPickerModal } from '../TextbookPickerModal';
import { TransferOwnerModal } from '../TransferOwnerModal';
import { StudyHistoryModal } from '../StudyHistoryModal';
import { CreateOrJoinStudyGroupModal } from '../CreateOrJoinStudyGroupModal';
import { StudyGroupSettingsModal } from '../StudyGroupSettingsModal';
import { SebAttemptPayload, SebExamRunnerModal } from '../../student/SebExamRunnerModal';
import { AssignmentLiveMonitorModal } from '../../lecturer/AssignmentLiveMonitorModal';
import { resolveChatDisplayInfo } from '../chatUtils';
import { initials } from '../qgroupHelpers';
import { downloadFileSafely } from '../../../utils/fileDownloadHelper';
import type { SystemUserSummary } from '../useQGroupLookup';
import type { StudyGroupSummary } from '../studyGroupTypes';
import type { ColleagueEntry } from './qgroupColleagueHelpers';
import type { ConfirmDialogState } from './useQGroupStudyGroups';

interface QGroupModalsHostProps {
  myEmail: string;
  isStudent: boolean;
  currentUser?: UserProfile | null;
  qgroups: QGroup[];
  mergedAllGroups: QGroup[];
  activeGroup: QGroup | null;
  detailsGroup: QGroup | null;
  setDetailsGroup: (g: QGroup | null) => void;
  isChannelDetailsOpen: boolean;
  setIsChannelDetailsOpen: (v: boolean) => void;
  channelDetailsTab: 'about' | 'members';
  setChannelDetailsTab: (tab: 'about' | 'members') => void;
  isChannelSettingsOpen: boolean;
  setIsChannelSettingsOpen: (v: boolean) => void;
  isSummarizeModalOpen: boolean;
  setIsSummarizeModalOpen: (v: boolean) => void;
  isSharedMediaOpen: boolean;
  setIsSharedMediaOpen: (v: boolean) => void;
  isTextbookModalOpen: boolean;
  setIsTextbookModalOpen: (v: boolean) => void;
  groupModalTab: 'create' | 'join';
  setGroupModalTab: (tab: 'create' | 'join') => void;
  joinCodeInput: string;
  setJoinCodeInput: (v: string) => void;
  isJoiningCode: boolean;
  previewMediaUrl: { url: string; name: string } | null;
  setPreviewMediaUrl: (v: { url: string; name: string } | null) => void;
  previewFile: { url: string; name: string; size?: string; type?: string; allowDownload?: boolean } | null;
  setPreviewFile: (v: { url: string; name: string; size?: string; type?: string; allowDownload?: boolean } | null) => void;
  confirmDialog: ConfirmDialogState | null;
  setConfirmDialog: React.Dispatch<React.SetStateAction<ConfirmDialogState | null>>;
  systemUsersList: SystemUserSummary[];
  filteredFriends: ColleagueEntry[];
  filteredColleaguesForFriend: ColleagueEntry[];
  filteredColleaguesForNewGroup: ColleagueEntry[];
  suggestedFriendsDropdown: ColleagueEntry[];
  suggestedDirectAddDropdown: ColleagueEntry[];
  suggestedCreateGroupDropdown: ColleagueEntry[];
  onStartHuddle?: any;
  huddle: any;
  lookup: any;
  actions: any;
  management: any;
  adminActions: any;
  invitations: any;
  studentSocial: any;
  attachments: any;
  study: any;
  isStudentTargetEmail: (email: string) => boolean;
  handleClearChatMessages: (g: QGroup) => void;
  handleOpenUserProfile: (email?: string | null, name?: string | null) => void;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (v: boolean) => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const QGroupModalsHost: React.FC<QGroupModalsHostProps> = (p) => {
  const {
    myEmail, isStudent, currentUser, qgroups, mergedAllGroups, activeGroup,
    detailsGroup, setDetailsGroup, isChannelDetailsOpen, setIsChannelDetailsOpen,
    channelDetailsTab, setChannelDetailsTab, isChannelSettingsOpen, setIsChannelSettingsOpen,
    isSummarizeModalOpen, setIsSummarizeModalOpen, isSharedMediaOpen, setIsSharedMediaOpen,
    isTextbookModalOpen, setIsTextbookModalOpen, groupModalTab, setGroupModalTab,
    joinCodeInput, setJoinCodeInput, isJoiningCode, previewMediaUrl, setPreviewMediaUrl,
    previewFile, setPreviewFile, confirmDialog, setConfirmDialog, systemUsersList,
    filteredFriends, filteredColleaguesForFriend, filteredColleaguesForNewGroup,
    suggestedFriendsDropdown, suggestedDirectAddDropdown, suggestedCreateGroupDropdown,
    onStartHuddle, huddle, lookup, actions, management, adminActions, invitations,
    studentSocial, attachments, study, isStudentTargetEmail, handleClearChatMessages,
    handleOpenUserProfile, setSelectedGroupId, setShowMobileChat, onNavigate, onShowToast,
  } = p;

  return (
    <>
      {actions.isDirectAddMemberOpen && activeGroup && (
        <DirectAddMemberModal
          isOpen={actions.isDirectAddMemberOpen}
          onClose={() => { actions.setIsDirectAddMemberOpen(false); lookup.setDirectAddSelectedMembers([]); lookup.setDirectAddMemberEmail(''); }}
          activeGroup={activeGroup}
          directAddMemberEmail={lookup.directAddMemberEmail}
          onDirectAddMemberEmailChange={lookup.setDirectAddMemberEmail}
          onLookupUser={lookup.handleLookupUser}
          lookupStatus={lookup.lookupStatus}
          lookedUpUser={lookup.lookedUpUser}
          onClearLookedUpUser={() => { lookup.setDirectAddMemberEmail(''); lookup.setLookedUpUser(null); lookup.setLookupStatus('idle'); }}
          directAddSelectedMembers={lookup.directAddSelectedMembers}
          setDirectAddSelectedMembers={lookup.setDirectAddSelectedMembers}
          onQueueDirectAddMember={lookup.handleQueueDirectAddMember}
          suggestedDirectAddDropdown={suggestedDirectAddDropdown}
          filteredFriends={filteredFriends}
          getFriendshipState={lookup.getFriendshipState}
          isMemberInvitedToActiveChannel={actions.isMemberInvitedToActiveChannel}
          onAddUserToActiveChannel={actions.handleAddUserToActiveChannel}
          onSendGroupInvitation={actions.handleSendGroupInvitation}
          onBatchAddUsersToActiveChannel={actions.handleBatchAddUsersToActiveChannel}
          onBatchSendGroupInvitations={actions.handleBatchSendGroupInvitations}
          isAddingMember={actions.isAddingMember}
          initials={initials}
        />
      )}
      {isChannelDetailsOpen && (detailsGroup || activeGroup) && (() => {
        const liveDetailsGroup = detailsGroup
          ? mergedAllGroups.find((g) => g.id === detailsGroup.id) || detailsGroup
          : activeGroup!;
        return (
          <ChannelDetailsModal
            group={liveDetailsGroup}
            myEmail={myEmail}
            activeTab={channelDetailsTab}
            onTabChange={setChannelDetailsTab}
            inviteEmail={actions.inviteEmailInput}
            onInviteEmailChange={actions.setInviteEmailInput}
            onInvite={() => void actions.handleInviteToGroup(liveDetailsGroup)}
            onClose={() => { setIsChannelDetailsOpen(false); setDetailsGroup(null); }}
            onLeaveGroup={() => { setIsChannelDetailsOpen(false); void management.handleLeaveGroup(liveDetailsGroup); }}
            onDeleteChat={() => { setIsChannelDetailsOpen(false); handleClearChatMessages(liveDetailsGroup); }}
            onUnfriend={(em, nm) => {
              setIsChannelDetailsOpen(false);
              if (liveDetailsGroup.id.startsWith('sdm::')) void studentSocial.unfriendStudent(em, nm);
              else management.handleUnfriend(em, nm);
            }}
            onKickMember={(em, nm) => void adminActions.handleKickMember(liveDetailsGroup, em, nm)}
            onRespondJoinRequest={(rid, em, act) => void adminActions.handleRespondJoinRequest(liveDetailsGroup, rid, em, act)}
            onOpenProfile={handleOpenUserProfile}
            getFriendshipState={lookup.getFriendshipState}
            onSendFriendRequestToMember={(em, nm) => {
              const cleanTarget = em.trim().toLowerCase();
              if (isStudentTargetEmail(cleanTarget)) {
                const meta = systemUsersList.find((u) => u.email.toLowerCase() === cleanTarget) || {
                  email: cleanTarget, fullName: nm || cleanTarget.split('@')[0], role: 'student',
                };
                void studentSocial.sendStudentFriendRequest(cleanTarget, meta as any);
                return;
              }
              void actions.handleSendFriendRequest(cleanTarget, { keepModalOpen: true });
            }}
            onTransferOwnershipToMember={(em) => management.handleOpenTransferOwnership(liveDetailsGroup, em)}
            onSaveSettings={(n, d, ds, jp) => void adminActions.handleSaveGroupSettings(liveDetailsGroup, n, d, ds, jp)}
            onDisbandGroup={() => { setIsChannelDetailsOpen(false); void management.handleDisbandGroup(liveDetailsGroup); }}
            onAddUserDirect={actions.handleAddUserToActiveChannel}
            isMemberInvited={actions.isMemberInvitedToActiveChannel}
            isAddingMember={actions.isAddingMember}
            directoryUsers={systemUsersList}
            friendsList={qgroups
              .filter((g) => g.isDirect && !g.isUnfriended)
              .map((g) => {
                const info = resolveChatDisplayInfo(g, myEmail);
                const partnerEmail =
                  (g.directPartnerEmail || '').toLowerCase() === myEmail.toLowerCase()
                    ? g.ownerEmail || ''
                    : g.directPartnerEmail || '';
                return { email: partnerEmail, name: info.displayName, title: 'Giảng viên', dept: g.department || 'Khoa Công nghệ Thông tin', avatarUrl: info.avatarUrl };
              })
              .filter((f) => Boolean(f.email))}
          />
        );
      })()}
      {isChannelSettingsOpen && activeGroup && (
        <ChannelSettingsModal
          group={activeGroup}
          myEmail={myEmail}
          onClose={() => setIsChannelSettingsOpen(false)}
          onSaveSettings={(n, d, ds, jp) => { void adminActions.handleSaveGroupSettings(activeGroup, n, d, ds, jp); setIsChannelSettingsOpen(false); }}
          onTransferOwner={() => { setIsChannelSettingsOpen(false); management.handleOpenTransferOwnership(activeGroup); }}
          onDisband={() => { setIsChannelSettingsOpen(false); void management.handleDisbandGroup(activeGroup); }}
        />
      )}
      <TransferOwnerModal
        isOpen={management.isTransferOwnerModalOpen}
        onClose={() => management.setIsTransferOwnerModalOpen(false)}
        transferGroup={management.transferGroup}
        myEmail={myEmail}
        selectedNewOwner={management.selectedNewOwner}
        onSelectNewOwner={management.setSelectedNewOwner}
        transferAlsoLeave={management.transferAlsoLeave}
        onToggleTransferAlsoLeave={management.setTransferAlsoLeave}
        isTransferringOwner={management.isTransferringOwner}
        onConfirmTransfer={management.handleTransferOwnerAndLeave}
        onDisbandGroup={management.handleDisbandGroup}
      />
      {isSummarizeModalOpen && activeGroup && <AiSummarizeModal group={activeGroup} onClose={() => setIsSummarizeModalOpen(false)} />}
      {!onStartHuddle && huddle.isHuddleOpen && (huddle.targetSession || activeGroup) && (
        <HuddleCallModal
          group={activeGroup}
          session={huddle.targetSession}
          currentUser={currentUser}
          onClose={() => { huddle.closeHuddle(); void huddle.fetchActiveHuddles(); }}
        />
      )}
      {lookup.isAddFriendOpen && (
        <FriendModal
          isOpen={lookup.isAddFriendOpen}
          onClose={lookup.handleCloseAddFriendModal}
          friendEmailInput={lookup.friendEmailInput}
          onFriendEmailInputChange={lookup.setFriendEmailInput}
          onFriendLookup={lookup.handleFriendLookup}
          friendLookupStatus={lookup.friendLookupStatus}
          friendLookedUpUser={lookup.friendLookedUpUser}
          onClearLookedUpUser={() => { lookup.setFriendEmailInput(''); lookup.setFriendLookedUpUser(null); lookup.setFriendLookupStatus('idle'); }}
          selectedFriendsToInvite={lookup.selectedFriendsToInvite}
          setSelectedFriendsToInvite={lookup.setSelectedFriendsToInvite}
          suggestedFriendsDropdown={suggestedFriendsDropdown}
          filteredColleaguesForFriend={filteredColleaguesForFriend}
          getFriendshipState={lookup.getFriendshipState}
          onQueueFriendInvite={lookup.handleQueueFriendInvite}
          onSendFriendRequest={async (em) => {
            const target = (em || lookup.friendEmailInput || lookup.friendLookedUpUser?.email || '').trim().toLowerCase();
            if (target) {
              let isStu = isStudentTargetEmail(target);
              let meta = systemUsersList.find((u) => u.email.toLowerCase() === target) || (lookup.friendLookedUpUser?.email?.toLowerCase() === target ? lookup.friendLookedUpUser : undefined);
              if (!isStu) {
                try {
                  const luRes = await apiClient.fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(target)}&for_profile=1`);
                  if (luRes.ok) {
                    const luData = await luRes.json().catch(() => null);
                    if (String(luData?.user?.role || '').toLowerCase() === 'student') { isStu = true; meta = luData.user; }
                  }
                } catch {}
              }
              if (isStu) { await studentSocial.sendStudentFriendRequest(target, meta); return; }
            }
            await actions.handleSendFriendRequest(em);
          }}
          onAcceptFriendRequest={async (req) => {
            if ((req as any)?._isStudentSocial) await studentSocial.respondStudentFriendRequest(req, 'accept');
            else await invitations.handleAcceptFriendRequest(req);
          }}
          onBatchSendFriendRequests={async () => {
            const selected = [...lookup.selectedFriendsToInvite];
            const stuTargets = selected.filter((s) => isStudentTargetEmail(s.email));
            const lecturerTargets = selected.filter((s) => !isStudentTargetEmail(s.email));
            for (const s of stuTargets) await studentSocial.sendStudentFriendRequest(s.email, s);
            for (const l of lecturerTargets) await actions.handleSendFriendRequest(l.email);
            lookup.setSelectedFriendsToInvite([]);
            lookup.handleCloseAddFriendModal();
            if (lecturerTargets.length > 0) onShowToast('success', 'Đã gửi lời mời', `Đã gửi lời mời kết bạn tới ${selected.length} người.`);
          }}
          initials={initials}
        />
      )}
      {actions.isCreateGroupOpen && (
        <CreateOrJoinGroupModal
          isOpen={actions.isCreateGroupOpen}
          onClose={() => { actions.setIsCreateGroupOpen(false); lookup.setCreateGroupSelectedMembers([]); lookup.setCreateGroupMemberInput(''); }}
          groupModalTab={groupModalTab} setGroupModalTab={setGroupModalTab}
          newGroupName={actions.newGroupName} setNewGroupName={actions.setNewGroupName}
          newGroupDept={actions.newGroupDept} setNewGroupDept={actions.setNewGroupDept}
          newGroupDesc={actions.newGroupDesc} setNewGroupDesc={actions.setNewGroupDesc}
          createGroupSelectedMembers={lookup.createGroupSelectedMembers}
          setCreateGroupSelectedMembers={lookup.setCreateGroupSelectedMembers}
          createGroupMemberInput={lookup.createGroupMemberInput}
          setCreateGroupMemberInput={lookup.setCreateGroupMemberInput}
          onLookupMember={lookup.handleCreateGroupMemberLookup}
          createGroupLookupStatus={lookup.createGroupLookupStatus}
          createGroupLookedUpUser={lookup.createGroupLookedUpUser}
          onClearLookedUpUser={() => { lookup.setCreateGroupMemberInput(''); lookup.setCreateGroupLookedUpUser(null); lookup.setCreateGroupLookupStatus('idle'); }}
          suggestedCreateGroupDropdown={suggestedCreateGroupDropdown}
          filteredColleaguesForNewGroup={filteredColleaguesForNewGroup}
          getFriendshipState={lookup.getFriendshipState}
          onAddMemberToNewGroup={lookup.handleAddMemberToNewGroup}
          onCreateGroup={actions.handleCreateGroup}
          isCreatingGroup={actions.isCreatingGroup}
          joinCodeInput={joinCodeInput} setJoinCodeInput={setJoinCodeInput}
          onJoinByCode={actions.handleJoinByCode} isJoiningCode={isJoiningCode} initials={initials}
        />
      )}
      {confirmDialog && <ConfirmModal {...confirmDialog} onCancel={() => setConfirmDialog(null)} />}
      {previewFile && (
        <DocumentPreviewModal
          isOpen={Boolean(previewFile)} fileUrl={previewFile.url} fileName={previewFile.name}
          fileSize={previewFile.size} fileType={previewFile.type} allowDownload={previewFile.allowDownload ?? true}
          onClose={() => setPreviewFile(null)}
          onDownload={() => downloadFileSafely(previewFile.name, previewFile.url, onShowToast)}
        />
      )}
      {previewMediaUrl && <MediaLightboxModal previewMedia={previewMediaUrl} onClose={() => setPreviewMediaUrl(null)} />}
      {activeGroup && (
        <SharedMediaDrawer
          isOpen={isSharedMediaOpen} onClose={() => setIsSharedMediaOpen(false)}
          group={activeGroup} myEmail={myEmail}
          onSelectImage={(f) => setPreviewMediaUrl({ url: f.url, name: f.name })}
          onUseTextbookForExam={(n) => {
            try { localStorage.setItem('quizgen_selected_book_name', n); } catch {}
            onShowToast('success', 'Đã nạp giáo trình', `Đã chuyển ${n} vào sinh đề thi`);
            onNavigate('generate');
          }}
          onShowToast={onShowToast}
        />
      )}
      <TextbookPickerModal
        isOpen={isTextbookModalOpen} onClose={() => setIsTextbookModalOpen(false)}
        onSelectTextbook={(tb) => attachments.setSelectedAttachments((prev: any[]) => [...prev, { type: 'textbook', id: tb.id, name: tb.name, size: tb.size || '15.0 MB', totalPages: tb.totalPages, authorName: tb.authorName, fileUrl: tb.fileUrl, versionNumber: tb.versionNumber, lineageId: tb.lineageId, userId: tb.userId }])}
        currentUser={currentUser} onNavigateUpload={() => onNavigate('upload')} onShowToast={onShowToast}
      />
      {currentUser && (
        <CreateOrJoinStudyGroupModal
          isOpen={study.openCreateStudyModal} onClose={() => study.setOpenCreateStudyModal(false)}
          currentUser={currentUser} isStudent={isStudent} publicGroups={study.publicStudyGroups}
          onSuccess={(grp, meta) => {
            if (meta?.membershipStatus !== 'pending') {
              study.ensureStudyGroupChatChannel(grp);
              study.setSelectedStudyGroupId(grp.id);
              setSelectedGroupId(grp.id);
              setShowMobileChat(true);
            }
            void study.fetchStudyGroups();
          }}
          onShowToast={onShowToast}
        />
      )}
      {study.studySettingsTarget && currentUser && (
        <StudyGroupSettingsModal
          isOpen={Boolean(study.studySettingsTarget)} onClose={() => study.setStudySettingsTarget(null)}
          group={study.studySettingsTarget} currentUser={currentUser} isStudent={isStudent}
          initialTab={study.studySettingsInitialTab}
          onUpdated={(updated: StudyGroupSummary) => {
            study.setStudyGroups((prev: StudyGroupSummary[]) => [updated, ...prev.filter((item) => item.id !== updated.id)]);
            study.setStudySettingsTarget(updated);
            void study.fetchStudyGroups();
          }}
          onMembersChanged={() => void study.fetchStudyGroups()}
          onDeleteRequest={(grp) => study.handleDeleteStudyGroup(grp)}
          onLeaveRequest={(grp) => study.handleLeaveStudyGroup(grp)}
          onShowToast={onShowToast}
        />
      )}
      {currentUser && (study.selectedStudyGroupId || activeGroup) && (
        <StudyHistoryModal
          isOpen={study.isStudyHistoryOpen}
          onClose={() => { study.setIsStudyHistoryOpen(false); study.setStudyHistoryTargetAssignmentId(null); study.setStudyHistoryTargetAttemptId(null); }}
          groupId={study.selectedStudyGroupId || activeGroup?.id || ''}
          groupName={study.studyGroups.find((sg: StudyGroupSummary) => sg.id === (study.selectedStudyGroupId || activeGroup?.id))?.name || activeGroup?.name || 'Lớp học tập'}
          currentUser={currentUser} isStudent={isStudent}
          initialAssignmentId={study.studyHistoryTargetAssignmentId} initialAttemptId={study.studyHistoryTargetAttemptId}
          onStartAssignment={study.handleStartSebAssignment}
          onOpenMonitor={(id, title, tab) => study.setLiveMonitorTarget({ id, title, tab })}
          onShowToast={onShowToast}
        />
      )}
      {study.sebAttempt && (
        <SebExamRunnerModal
          attempt={study.sebAttempt as SebAttemptPayload}
          onSubmitted={() => { study.setSebAttempt(null); study.setIsStudyHistoryOpen(true); }}
          onShowToast={onShowToast}
        />
      )}
      <AssignmentLiveMonitorModal
        assignmentId={study.liveMonitorTarget?.id || null}
        assignmentTitle={study.liveMonitorTarget?.title}
        initialTab={study.liveMonitorTarget?.tab || 'submissions'}
        mode="all"
        onClose={() => study.setLiveMonitorTarget(null)}
      />
    </>
  );
};
