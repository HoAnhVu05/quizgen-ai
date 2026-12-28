/**
 * QGroupScreen – Complete Slack & Messenger Style Workspace
 * Modularized into sub-components and custom hooks in ./qgroup/ and ./qgroup/screen/
 */
import React, { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback } from 'react';
import type { QGroup, ScreenId, UserProfile, UserSubscriptionInfo } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { resolveChatDisplayInfo } from './qgroup/chatUtils';
import { openUserProfile } from '../utils/userProfileModalHelper';
import { useQGroupSync } from './qgroup/useQGroupSync';
import { useQGroupInvitations } from './qgroup/useQGroupInvitations';
import { useQGroupHuddle } from './qgroup/useQGroupHuddle';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../utils/huddleRoomId';
import { isQuantaReplayActive } from '../utils/quantaReplayState';
import { useVoiceRecorder } from './qgroup/useVoiceRecorder';
import { useQGroupAttachments } from './qgroup/useQGroupAttachments';
import { useQGroupMessages } from './qgroup/useQGroupMessages';
import { useQGroupLookup, type SystemUserSummary } from './qgroup/useQGroupLookup';
import { useQGroupActions } from './qgroup/useQGroupActions';
import { useQGroupManagement } from './qgroup/useQGroupManagement';
import { useQGroupAdminActions } from './qgroup/useQGroupAdminActions';
import { useLecturerStudentSocial } from './qgroup/useLecturerStudentSocial';
import { useFriendsPresence } from '../hooks/usePresenceHeartbeat';
import {
  buildConnectedFriends,
  buildMentionCandidates,
  filterColleagues,
  useHiddenGroupIds,
  useViewportBottomOffset,
  type ColleagueEntry,
} from './qgroup/screen/qgroupColleagueHelpers';
import { useQGroupStudyGroups, type ConfirmDialogState } from './qgroup/screen/useQGroupStudyGroups';
import { useQGroupRealtimeSync } from './qgroup/screen/useQGroupRealtimeSync';
import { useQGroupDraftAndSend } from './qgroup/screen/useQGroupDraftAndSend';
import { QGroupSidebarPane } from './qgroup/screen/QGroupSidebarPane';
import { QGroupChatPane } from './qgroup/screen/QGroupChatPane';
import { QGroupModalsHost } from './qgroup/screen/QGroupModalsHost';

interface QGroupScreenProps {
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string, onClick?: () => void) => void;
  currentUser?: UserProfile | null;
  subscriptionInfo?: UserSubscriptionInfo | null;
  onOpenMobileMenu?: () => void;
  activeHuddleRoomId?: string | null;
  onStartHuddle?: (session: TargetHuddleSession, group?: QGroup | null) => void;
}

export const QGroupScreen: React.FC<QGroupScreenProps> = ({
  onNavigate,
  onShowToast,
  currentUser,
  subscriptionInfo,
  onOpenMobileMenu,
  activeHuddleRoomId,
  onStartHuddle,
}) => {
  const myEmail = useMemo(() => (currentUser?.email || '').trim().toLowerCase(), [currentUser?.email]);
  const isStudent = currentUser?.role === 'student';
  const myName = currentUser?.fullName || (isStudent ? 'Học sinh / Sinh viên' : 'Giảng viên');

  const [systemUsersList, setSystemUsersList] = useState<SystemUserSummary[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState<string>(() => {
    try {
      return sessionStorage.getItem('quizgen_direct_open_chat') === 'true'
        ? sessionStorage.getItem('qgroup_selected_group_id') || ''
        : '';
    } catch { return ''; }
  });
  const [showMobileChat, setShowMobileChat] = useState<boolean>(() => {
    try { return sessionStorage.getItem('quizgen_direct_open_chat') === 'true'; } catch { return false; }
  });
  useEffect(() => { try { sessionStorage.removeItem('quizgen_direct_open_chat'); } catch {} }, []);
  useEffect(() => { setSystemUsersList([]); }, [isStudent]);

  const [searchQuery, setSearchQuery] = useState('');
  const [chatInput, setChatInput] = useState('');
  const [filterTab, setFilterTab] = useState<'all' | 'unread' | 'groups' | 'friends' | 'invitations'>('all');
  const [menuGroupId, setMenuGroupId] = useState<string | null>(null);
  const [detailsGroup, setDetailsGroup] = useState<QGroup | null>(null);
  const [isChannelDetailsOpen, setIsChannelDetailsOpen] = useState(false);
  const [isChannelSettingsOpen, setIsChannelSettingsOpen] = useState(false);
  const [channelDetailsTab, setChannelDetailsTab] = useState<'about' | 'members'>('about');
  const [isSummarizeModalOpen, setIsSummarizeModalOpen] = useState(false);
  const [isStarred, setIsStarred] = useState(false);
  const [isSharedMediaOpen, setIsSharedMediaOpen] = useState(false);
  const [groupModalTab, setGroupModalTab] = useState<'create' | 'join'>('create');
  const [joinCodeInput, setJoinCodeInput] = useState('');
  const [isJoiningCode] = useState(false);
  const [isTextbookModalOpen, setIsTextbookModalOpen] = useState(false);
  const [previewMediaUrl, setPreviewMediaUrl] = useState<{ url: string; name: string } | null>(null);
  const [previewFile, setPreviewFile] = useState<{ url: string; name: string; size?: string; type?: string; allowDownload?: boolean } | null>(null);
  const [isMentionOpen, setIsMentionOpen] = useState(false);
  const [mentionSearch, setMentionSearch] = useState<string | null>(null);
  const [confirmDialog, setConfirmDialog] = useState<ConfirmDialogState | null>(null);
  const viewportBottomOffset = useViewportBottomOffset();

  const { hiddenGroupIds, setHiddenGroupIds } = useHiddenGroupIds(myEmail);

  const chatEndRef = useRef<HTMLDivElement>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const prevGroupIdRef = useRef<string | null>(null);
  const isUserNearBottomRef = useRef<boolean>(true);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const selectedGroupIdRef = useRef(selectedGroupId);
  selectedGroupIdRef.current = selectedGroupId;
  const resetStudySelectionRef = useRef<() => void>(() => {});

  const handleOpenGroupFromToast = useCallback((gid: string) => {
    resetStudySelectionRef.current();
    setSelectedGroupId(gid);
    setShowMobileChat(true);
  }, []);

  const {
    qgroups, setQgroups, applyGroups, updateGroups, syncGroupsToBackend, syncSingleGroupToBackend, fetchQGroups, sortedGroups,
  } = useQGroupSync({
    myEmail, myName, selectedGroupId, setSelectedGroupId, setShowMobileChat,
    onOpenGroupFromToast: handleOpenGroupFromToast, hiddenGroupIds, filterTab, searchQuery, onShowToast,
  });
  const qgroupsRef = useRef(qgroups);
  qgroupsRef.current = qgroups;

  const studentSocial = useLecturerStudentSocial(myEmail, currentUser, !isStudent, onShowToast);
  const studentDmPartnerSet = useMemo(
    () => new Set(studentSocial.studentDmGroups.map((g) => (g.directPartnerEmail || '').trim().toLowerCase()).filter(Boolean)),
    [studentSocial.studentDmGroups]
  );
  const isLegacyStudentDm = useCallback((g: QGroup) => {
    if (!g.isDirect || g.id.startsWith('sdm::')) return false;
    const partner = (resolveChatDisplayInfo(g, myEmail).partnerEmail || '').trim().toLowerCase();
    return Boolean(partner && studentDmPartnerSet.has(partner));
  }, [myEmail, studentDmPartnerSet]);

  const mergedAllGroups = useMemo(() => [...qgroups.filter((g) => !isLegacyStudentDm(g)), ...studentSocial.studentDmGroups], [isLegacyStudentDm, qgroups, studentSocial.studentDmGroups]);
  const mergedSortedGroups = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const extraStudentDms = studentSocial.studentDmGroups.filter((g) => {
      if (filterTab === 'unread' && Number(g.unreadCount || 0) === 0) return false;
      if (filterTab === 'groups') return false;
      return !q || g.name.toLowerCase().includes(q) || (g.directPartnerEmail || '').toLowerCase().includes(q);
    });
    return [...sortedGroups.filter((g) => !isLegacyStudentDm(g)), ...extraStudentDms];
  }, [filterTab, isLegacyStudentDm, searchQuery, sortedGroups, studentSocial.studentDmGroups]);

  useEffect(() => {
    if (!selectedGroupId || selectedGroupId.startsWith('sdm::')) return;
    const raw = qgroups.find((g) => g.id === selectedGroupId);
    if (raw && isLegacyStudentDm(raw)) {
      const partner = (resolveChatDisplayInfo(raw, myEmail).partnerEmail || '').trim().toLowerCase();
      if (partner) setSelectedGroupId(`sdm::${partner}`);
    }
  }, [isLegacyStudentDm, myEmail, qgroups, selectedGroupId]);

  const activeGroup = useMemo(() => mergedAllGroups.find((g) => g.id === selectedGroupId) || null, [mergedAllGroups, selectedGroupId]);
  const activeInfo = useMemo(() => {
    if (!activeGroup) return null;
    const info = resolveChatDisplayInfo(activeGroup, myEmail);
    if (info.isDirect && info.partnerEmail) {
      const cleanPartner = info.partnerEmail.trim().toLowerCase();
      const sysU = systemUsersList.find((u) => u.email.toLowerCase() === cleanPartner);
      const isStu =
        studentSocial.studentDmGroups.some((g) => g.directPartnerEmail?.toLowerCase() === cleanPartner) ||
        studentSocial.studentPeers.some((p) => p.email.toLowerCase() === cleanPartner && p.role === 'student') ||
        (sysU ? String(sysU.role || '').toLowerCase() === 'student' : false);
      if (isStu) return { ...info, displayRoleOrMembers: 'Sinh viên • Tin nhắn 1-1' };
    }
    return info;
  }, [activeGroup, myEmail, studentSocial.studentDmGroups, studentSocial.studentPeers, systemUsersList]);

  const isCurrentUserMember = useMemo(() => {
    if (!activeGroup) return false;
    const cleanMyEmail = myEmail.toLowerCase().trim();
    return (activeGroup.members || []).map((m) => m.toLowerCase().trim()).includes(cleanMyEmail) || (activeGroup.ownerEmail || '').toLowerCase().trim() === cleanMyEmail;
  }, [activeGroup, myEmail]);

  const invitations = useQGroupInvitations({ myEmail, myName, currentUser, fetchQGroups, setSelectedGroupId, setShowMobileChat, setFilterTab, onShowToast });
  const huddle = useQGroupHuddle({ myEmail, qgroups: mergedAllGroups, selectedGroupId, setSelectedGroupId, setShowMobileChat, chatContainerRef, chatEndRef, setFilterTab, activeGlobalHuddleRoomId: activeHuddleRoomId, onStartGlobalHuddle: onStartHuddle, onShowToast });
  useEffect(() => { if (selectedGroupId.startsWith('sdm::')) void studentSocial.loadDmMessages(selectedGroupId.slice(5)); }, [selectedGroupId, studentSocial.loadDmMessages]);

  const voice = useVoiceRecorder({
    activeGroup, updateGroups, myEmail, myName, currentUser, chatEndRef, onShowToast,
    onSendStudentDmVoice: async (partnerEmail, audioFile, durationSecs, waveform, friendlyName) => {
      const fd = new FormData();
      fd.append('file', audioFile);
      const upRes = await apiClient.fetch(`${API_BASE}/student/social/upload`, { method: 'POST', body: fd });
      const upData = await upRes.json().catch(() => ({}));
      if (!upRes.ok || !upData?.fileUrl) throw new Error(upData?.detail || 'Không thể tải đoạn ghi âm lên máy chủ.');
      const durStr = `${String(Math.floor(durationSecs / 60)).padStart(2, '0')}:${String(Math.floor(durationSecs % 60)).padStart(2, '0')}`;
      const sizeStr = audioFile.size > 1048576 ? `${(audioFile.size / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(audioFile.size / 1024))} KB`;
      await studentSocial.sendStudentDmMessage(partnerEmail, `🎙️ Tin nhắn thoại (${durStr})`, undefined, { type: 'audio', id: `att-${Date.now()}`, name: friendlyName, size: upData.size || sizeStr, fileUrl: upData.fileUrl, fileType: audioFile.type || 'audio/webm', duration: durationSecs, waveform });
    },
  });
  const attachments = useQGroupAttachments({ subscriptionInfo, onShowToast });
  const messagesHook = useQGroupMessages({ activeGroup, qgroups, myEmail, applyGroups, syncGroupsToBackend, textareaRef, setConfirmDialog, onShowToast });

  const study = useQGroupStudyGroups({
    myEmail, myName, isStudent, currentUser, activeGroup, selectedGroupId, selectedGroupIdRef, qgroupsRef,
    setQgroups, fetchQGroups, setSelectedGroupId, setShowMobileChat, setMenuGroupId, setConfirmDialog,
    onTogglePinConversation: messagesHook.handleTogglePinConversation, onShowToast,
  });
  resetStudySelectionRef.current = () => { study.setOpenCreateStudyModal(false); study.setSelectedStudyGroupId(''); };

  const mergedFriendRequests = useMemo(() => [...invitations.friendRequests, ...studentSocial.incomingStudentReqs], [invitations.friendRequests, studentSocial.incomingStudentReqs]);
  const mergedSentFriendRequests = useMemo(() => [...invitations.sentFriendRequests, ...studentSocial.sentStudentReqs], [invitations.sentFriendRequests, studentSocial.sentStudentReqs]);
  const lookup = useQGroupLookup({ myEmail, isStudent, qgroups: mergedAllGroups, activeGroup, systemUsersList, sentFriendRequests: mergedSentFriendRequests, friendRequests: mergedFriendRequests, onShowToast });
  const actions = useQGroupActions({
    myEmail, myName, currentUser, qgroups, activeGroup, applyGroups, syncGroupsToBackend, syncSingleGroupToBackend,
    onAfterCreateGroup: () => { study.setOpenCreateStudyModal(false); study.setSelectedStudyGroupId(''); },
    setSelectedGroupId, setShowMobileChat, fetchGroupInvitations: invitations.fetchGroupInvitations, fetchFriendRequests: invitations.fetchFriendRequests,
    sentGroupInvitations: invitations.sentGroupInvitations, setSentGroupInvitations: invitations.setSentGroupInvitations,
    locallyInvitedGroupMembers: invitations.locallyInvitedGroupMembers, setLocallyInvitedGroupMembers: invitations.setLocallyInvitedGroupMembers,
    setSentFriendRequests: invitations.setSentFriendRequests, lookup, onShowToast,
  });
  const management = useQGroupManagement({ myEmail, myName, qgroups, activeGroup, selectedGroupId, setSelectedGroupId, setShowMobileChat, setIsChannelDetailsOpen, applyGroups, syncGroupsToBackend, fetchQGroups, fetchFriendRequests: invitations.fetchFriendRequests, setConfirmDialog, onShowToast });
  const adminActions = useQGroupAdminActions({ myEmail, myName, qgroups, setIsChannelDetailsOpen, setDetailsGroup, applyGroups, syncGroupsToBackend, setConfirmDialog, onShowToast });

  const { handleClearChatMessages, handleHideGroup, handleUnhideGroup, markGroupAsRead } = useQGroupRealtimeSync({
    myEmail, qgroups, qgroupsRef, selectedGroupId, selectedGroupIdRef, activeGroupId: activeGroup?.id,
    isStudyChannelActive: study.isStudyChannelActive, setQgroups, updateGroups, fetchQGroups,
    fetchStudyGroups: study.fetchStudyGroups, fetchStudyChannelMessages: study.fetchStudyChannelMessages,
    fetchGroupInvitations: invitations.fetchGroupInvitations, fetchFriendRequests: invitations.fetchFriendRequests,
    applyActiveHuddleRooms: huddle.applyActiveHuddleRooms, fetchActiveHuddles: huddle.fetchActiveHuddles,
    setSelectedGroupId, setSelectedStudyGroupId: study.setSelectedStudyGroupId,
    setOpenCreateStudyModal: study.setOpenCreateStudyModal, setShowMobileChat, setMenuGroupId, setHiddenGroupIds, setConfirmDialog, onShowToast,
  });

  useLayoutEffect(() => {
    if (selectedGroupId && prevGroupIdRef.current !== selectedGroupId) {
      prevGroupIdRef.current = selectedGroupId;
      isUserNearBottomRef.current = true;
      if (chatContainerRef.current) chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
      markGroupAsRead(selectedGroupId);
    }
  }, [selectedGroupId, markGroupAsRead]);

  const { isStudentTargetEmail, handleSend, handleRetryMessage } = useQGroupDraftAndSend({
    myEmail, myName, isStudent, currentUser, selectedGroupId, activeGroup, activeInfo,
    isCurrentUserMember, isStudyChannelActive: study.isStudyChannelActive, chatInput, setChatInput,
    selectedAttachments: attachments.selectedAttachments, setSelectedAttachments: attachments.setSelectedAttachments,
    replyingToMessage: messagesHook.replyingToMessage, setReplyingToMessage: messagesHook.setReplyingToMessage,
    chatEndRef, systemUsersList, studentDmGroups: studentSocial.studentDmGroups, studentPeers: studentSocial.studentPeers,
    friendLookedUpUser: lookup.friendLookedUpUser, sendStudentDmMessage: studentSocial.sendStudentDmMessage,
    updateGroups, fetchStudyChannelMessages: study.fetchStudyChannelMessages, onShowToast,
  });

  const handleOpenUserProfile = useCallback((email?: string | null, name?: string | null) => {
    if (!email && !name) return;
    const targetEmail = (email || '').trim().toLowerCase();
    const friendship = targetEmail ? lookup.getFriendshipState(targetEmail) : { type: 'none' };
    openUserProfile(email || undefined, name || undefined, friendship.type === 'friend', friendship.type === 'sent_pending');
  }, [lookup, actions]);

  const pinnedMessages = useMemo(() => ((study.effectiveActiveGroup || activeGroup)?.messages || []).filter((m) => m.isPinned && !m.isRecalled), [study.effectiveActiveGroup, activeGroup]);
  const connectedFriends = useMemo(() => buildConnectedFriends(mergedAllGroups, myEmail), [mergedAllGroups, myEmail]);
  const activeFriendEmails = useMemo(() => connectedFriends.map((f) => f.email), [connectedFriends]);
  const presenceMap = useFriendsPresence(Boolean(myEmail && !isQuantaReplayActive()), activeFriendEmails);
  const filteredFriends = useMemo(() => filterColleagues(connectedFriends, lookup.directAddMemberEmail), [connectedFriends, lookup.directAddMemberEmail]);
  const filteredColleaguesForFriend = useMemo(() => [] as ColleagueEntry[], []);
  const filteredColleaguesForNewGroup = useMemo(() => filterColleagues(connectedFriends, lookup.createGroupMemberInput, new Set(lookup.createGroupSelectedMembers.map((m) => m.email.toLowerCase()))), [connectedFriends, lookup.createGroupMemberInput, lookup.createGroupSelectedMembers]);
  const suggestedFriendsDropdown = useMemo(() => [] as ColleagueEntry[], []);
  const suggestedDirectAddDropdown = useMemo(() => (lookup.directAddMemberEmail.trim() ? filteredFriends.slice(0, 6) : []), [lookup.directAddMemberEmail, filteredFriends]);
  const suggestedCreateGroupDropdown = useMemo(() => (lookup.createGroupMemberInput.trim() ? filteredColleaguesForNewGroup.slice(0, 6) : []), [lookup.createGroupMemberInput, filteredColleaguesForNewGroup]);
  const mentionCandidates = useMemo(() => buildMentionCandidates(activeGroup, myEmail, mentionSearch), [activeGroup, myEmail, mentionSearch]);

  const activeHuddleForCurrentChat = useMemo(() => {
    if (!activeGroup) return null;
    const canonical = getCanonicalHuddleRoomId(activeGroup);
    return huddle.activeHuddleRooms[canonical] || (activeGroup.id && huddle.activeHuddleRooms[activeGroup.id.toLowerCase()]) || null;
  }, [activeGroup, huddle.activeHuddleRooms]);
  const activeHuddleRoomIds = useMemo(() => new Set(Object.keys(huddle.activeHuddleRooms)), [huddle.activeHuddleRooms]);
  const totalInvitations = mergedFriendRequests.length + invitations.groupInvitations.length;
  const activeFriendship = useMemo(() => (activeGroup?.isDirect && activeInfo?.partnerEmail ? lookup.getFriendshipState(activeInfo.partnerEmail) : { type: 'none' as const }), [activeGroup?.isDirect, activeInfo?.partnerEmail, lookup.getFriendshipState]);
  const activeRefriendState: 'none' | 'sent_pending' | 'received_pending' = activeFriendship.type === 'sent_pending' || activeFriendship.type === 'received_pending' ? activeFriendship.type : 'none';
  const activeIncomingFriendReq = activeFriendship.type === 'received_pending' ? activeFriendship.req : undefined;

  return (
    <div className="flex-1 flex h-full overflow-hidden bg-[#f7f9fb] select-none" onClick={() => setMenuGroupId(null)}>
      <QGroupSidebarPane
        showMobileChat={showMobileChat} mergedSortedGroups={mergedSortedGroups} mergedAllGroups={mergedAllGroups}
        qgroups={qgroups} qgroupsRef={qgroupsRef} selectedGroupId={selectedGroupId} myEmail={myEmail}
        activeHuddleRoomIds={activeHuddleRoomIds} presenceMap={presenceMap} menuGroupId={menuGroupId}
        filterTab={filterTab} setFilterTab={setFilterTab} searchQuery={searchQuery} setSearchQuery={setSearchQuery}
        totalInvitations={totalInvitations} mergedFriendRequests={mergedFriendRequests}
        mergedSentFriendRequests={mergedSentFriendRequests} acceptedFriendRequests={invitations.acceptedFriendRequests}
        groupInvitations={invitations.groupInvitations} studyGroups={study.studyGroups}
        selectedStudyGroupId={study.selectedStudyGroupId} isStudent={isStudent}
        showArchivedStudyGroups={study.showArchivedStudyGroups} studyGroupSortBy={study.studyGroupSortBy}
        hiddenGroupIds={hiddenGroupIds} setMenuGroupId={setMenuGroupId}
        setOpenCreateStudyModal={study.setOpenCreateStudyModal} setSelectedStudyGroupId={study.setSelectedStudyGroupId}
        setSelectedGroupId={setSelectedGroupId} setShowMobileChat={setShowMobileChat}
        setGroupModalTab={setGroupModalTab} setIsCreateGroupOpen={actions.setIsCreateGroupOpen}
        setIsAddFriendOpen={lookup.setIsAddFriendOpen} setShowArchivedStudyGroups={study.setShowArchivedStudyGroups}
        setStudyGroupSortBy={study.setStudyGroupSortBy} setStudySettingsInitialTab={study.setStudySettingsInitialTab}
        setStudySettingsTarget={study.setStudySettingsTarget}
        setStudyHistoryTargetAssignmentId={study.setStudyHistoryTargetAssignmentId}
        setStudyHistoryTargetAttemptId={study.setStudyHistoryTargetAttemptId}
        setIsStudyHistoryOpen={study.setIsStudyHistoryOpen} setDetailsGroup={setDetailsGroup}
        setChannelDetailsTab={setChannelDetailsTab} setIsChannelDetailsOpen={setIsChannelDetailsOpen}
        markGroupAsRead={markGroupAsRead} ensureStudyGroupChatChannel={study.ensureStudyGroupChatChannel}
        handlePinStudyGroupMessageOrConversation={study.handlePinStudyGroupMessageOrConversation}
        handlePatchStudyGroup={study.handlePatchStudyGroup} handleDeleteStudyGroup={study.handleDeleteStudyGroup}
        handleLeaveStudyGroup={study.handleLeaveStudyGroup} handleOpenUserProfile={handleOpenUserProfile}
        handleHideGroup={handleHideGroup} handleUnhideGroup={handleUnhideGroup}
        onRespondStudentFriendRequest={studentSocial.respondStudentFriendRequest}
        onAcceptFriendRequest={invitations.handleAcceptFriendRequest} onRejectFriendRequest={invitations.handleRejectFriendRequest}
        onCancelStudentFriendRequest={studentSocial.cancelStudentFriendRequest} onCancelFriendRequest={invitations.handleCancelFriendRequest}
        onAcceptGroupInv={invitations.handleAcceptGroupInv} onRejectGroupInv={invitations.handleRejectGroupInv}
        onToggleMute={adminActions.handleToggleMute} onTogglePinConversation={messagesHook.handleTogglePinConversation}
        onUnfriendStudent={studentSocial.unfriendStudent} onUnfriend={management.handleUnfriend}
        onLeaveGroup={management.handleLeaveGroup} onTransferOwner={management.handleOpenTransferOwnership}
        onDisbandGroup={management.handleDisbandGroup} onShowToast={onShowToast}
        refreshGroups={fetchQGroups}
      />
      <QGroupChatPane
        showMobileChat={showMobileChat} activeGroup={activeGroup} effectiveActiveGroup={study.effectiveActiveGroup}
        activeInfo={activeInfo} myEmail={myEmail} myName={myName} currentUser={currentUser} isStudent={isStudent}
        isStarred={isStarred} setIsStarred={setIsStarred} isStudyChannelActive={study.isStudyChannelActive}
        activeStudyGroupMeta={study.activeStudyGroupMeta} studyGroups={study.studyGroups}
        selectedStudyGroupId={study.selectedStudyGroupId} isCurrentUserMember={isCurrentUserMember}
        activeHuddleForCurrentChat={activeHuddleForCurrentChat} activeHuddleRoomId={activeHuddleRoomId}
        isHuddleOpen={huddle.isHuddleOpen} targetHuddleRoomId={huddle.targetSession?.roomId}
        presenceMap={presenceMap} pinnedMessages={pinnedMessages}
        activePinnedIdx={messagesHook.activePinnedIdx} setActivePinnedIdx={messagesHook.setActivePinnedIdx}
        chatContainerRef={chatContainerRef} chatEndRef={chatEndRef} isUserNearBottomRef={isUserNearBottomRef}
        textareaRef={textareaRef} viewportBottomOffset={viewportBottomOffset} chatInput={chatInput} setChatInput={setChatInput}
        isMentionOpen={isMentionOpen} setIsMentionOpen={setIsMentionOpen} setMentionSearch={setMentionSearch}
        mentionCandidates={mentionCandidates} attachments={attachments} voice={voice} messagesHook={messagesHook}
        onOpenMobileMenu={onOpenMobileMenu}
        onBackToMobileList={() => { setShowMobileChat(false); setSelectedGroupId(''); }}
        onOpenProfile={handleOpenUserProfile}
        onOpenDetails={(g, tab) => {
          if (study.isStudyChannelActive && study.activeStudyGroupMeta) {
            study.setStudySettingsInitialTab(tab === 'members' ? 'members' : 'about');
            study.setStudySettingsTarget(study.activeStudyGroupMeta);
            return;
          }
          setDetailsGroup(g); if (tab) setChannelDetailsTab(tab); setIsChannelDetailsOpen(true);
        }}
        onOpenDirectAddMember={() => { lookup.setDirectAddMemberEmail(''); lookup.setLookedUpUser(null); lookup.setLookupStatus('idle'); actions.setIsDirectAddMemberOpen(true); }}
        onOpenHuddle={() => activeGroup && huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
        onToggleMute={adminActions.handleToggleMute} onPinStudyGroup={study.handlePinStudyGroupMessageOrConversation}
        onOpenSummarize={() => setIsSummarizeModalOpen(true)} onOpenSharedMedia={() => setIsSharedMediaOpen(true)}
        onOpenChannelSettings={() => setIsChannelSettingsOpen(true)}
        onOpenStudySettingsTab={(sg, tab) => { study.setStudySettingsInitialTab(tab); study.setStudySettingsTarget(sg); }}
        onOpenTransferOwnership={management.handleOpenTransferOwnership} onClearChatMessages={handleClearChatMessages}
        onHideGroup={handleHideGroup} onUnfriendStudent={studentSocial.unfriendStudent} onUnfriend={management.handleUnfriend}
        onDeleteStudyGroup={study.handleDeleteStudyGroup} onLeaveStudyGroup={study.handleLeaveStudyGroup}
        onDisbandGroup={management.handleDisbandGroup} onLeaveGroup={management.handleLeaveGroup}
        onOpenStudyHistory={(resetTargets) => {
          if (resetTargets) { study.setStudyHistoryTargetAssignmentId(null); study.setStudyHistoryTargetAttemptId(null); }
          study.setIsStudyHistoryOpen(true);
        }}
        onMutateStudentDmMessage={studentSocial.mutateStudentDmMessage}
        onTogglePinStudyMessage={study.handleTogglePinStudyMessage}
        onRespondJoinRequest={adminActions.handleRespondJoinRequest} onRetryMessage={handleRetryMessage}
        refriendState={activeRefriendState}
        onRefriend={async (target, displayName, isStuDm) => {
          const isStuTarget = isStuDm || isStudentTargetEmail(target);
          return isStuTarget ? await studentSocial.sendStudentFriendRequest(target, { fullName: displayName }) : await actions.handleSendFriendRequest(target, { keepModalOpen: true });
        }}
        onAcceptRefriend={activeIncomingFriendReq ? async () => { await ((activeIncomingFriendReq as any)?._isStudentSocial ? studentSocial.respondStudentFriendRequest(activeIncomingFriendReq, 'accept') : invitations.handleAcceptFriendRequest(activeIncomingFriendReq)); } : undefined}
        onSend={handleSend} onOpenTextbookModal={() => setIsTextbookModalOpen(true)}
        setPreviewMediaUrl={setPreviewMediaUrl} setPreviewFile={setPreviewFile}
        onStartStudyAssignment={study.handleStartSebAssignment}
        onOpenStudyMonitor={(id, title, tab) => study.setLiveMonitorTarget({ id, title, tab })}
        onNavigate={onNavigate} onShowToast={onShowToast}
      />
      <QGroupModalsHost
        myEmail={myEmail} isStudent={isStudent} currentUser={currentUser} qgroups={qgroups}
        mergedAllGroups={mergedAllGroups} activeGroup={activeGroup} detailsGroup={detailsGroup}
        setDetailsGroup={setDetailsGroup} isChannelDetailsOpen={isChannelDetailsOpen}
        setIsChannelDetailsOpen={setIsChannelDetailsOpen} channelDetailsTab={channelDetailsTab}
        setChannelDetailsTab={setChannelDetailsTab} isChannelSettingsOpen={isChannelSettingsOpen}
        setIsChannelSettingsOpen={setIsChannelSettingsOpen} isSummarizeModalOpen={isSummarizeModalOpen}
        setIsSummarizeModalOpen={setIsSummarizeModalOpen} isSharedMediaOpen={isSharedMediaOpen}
        setIsSharedMediaOpen={setIsSharedMediaOpen} isTextbookModalOpen={isTextbookModalOpen}
        setIsTextbookModalOpen={setIsTextbookModalOpen} groupModalTab={groupModalTab} setGroupModalTab={setGroupModalTab}
        joinCodeInput={joinCodeInput} setJoinCodeInput={setJoinCodeInput} isJoiningCode={isJoiningCode}
        previewMediaUrl={previewMediaUrl} setPreviewMediaUrl={setPreviewMediaUrl}
        previewFile={previewFile} setPreviewFile={setPreviewFile} confirmDialog={confirmDialog}
        setConfirmDialog={setConfirmDialog} systemUsersList={systemUsersList}
        filteredFriends={filteredFriends} filteredColleaguesForFriend={filteredColleaguesForFriend}
        filteredColleaguesForNewGroup={filteredColleaguesForNewGroup}
        suggestedFriendsDropdown={suggestedFriendsDropdown} suggestedDirectAddDropdown={suggestedDirectAddDropdown}
        suggestedCreateGroupDropdown={suggestedCreateGroupDropdown} onStartHuddle={onStartHuddle}
        huddle={huddle} lookup={lookup} actions={actions} management={management} adminActions={adminActions}
        invitations={invitations} studentSocial={studentSocial} attachments={attachments} study={study}
        isStudentTargetEmail={isStudentTargetEmail} handleClearChatMessages={handleClearChatMessages}
        handleOpenUserProfile={handleOpenUserProfile} setSelectedGroupId={setSelectedGroupId}
        setShowMobileChat={setShowMobileChat} onNavigate={onNavigate} onShowToast={onShowToast}
      />
    </div>
  );
};
export default QGroupScreen;
