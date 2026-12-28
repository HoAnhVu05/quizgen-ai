import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, MessageCircle, Plus, UserPlus } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { QGroup, UserProfile } from '../../types';
import { openUserProfile } from '../../utils/userProfileModalHelper';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import { getCanonicalHuddleRoomId } from '../../utils/huddleRoomId';
import { ChannelSidebar } from '../qgroup/ChannelSidebar';
import { ChatHeader } from '../qgroup/ChatHeader';
import { PinnedMessagesBar } from '../qgroup/PinnedMessagesBar';
import { ChatMessageStream } from '../qgroup/ChatMessageStream';
import { ChatComposer, type MentionCandidate } from '../qgroup/ChatComposer';
import { FriendModal } from '../qgroup/FriendModal';
import { StudyHistoryModal } from '../qgroup/StudyHistoryModal';
import { ChannelDetailsModal } from '../qgroup/ChannelDetailsModal';
import { SharedMediaDrawer } from '../qgroup/SharedMediaDrawer';
import { MediaLightboxModal } from '../qgroup/MediaLightboxModal';
import { HuddleCallModal } from '../qgroup/HuddleAndAiModals';
import { ActiveHuddleBanner } from '../qgroup/ActiveHuddleBanner';
import { ConfirmModal } from '../qgroup/QGroupConfirmModal';
import { DocumentPreviewModal } from '../DocumentPreviewModal';
import { useQGroupHuddle } from '../qgroup/useQGroupHuddle';
import { initials } from '../qgroup/qgroupHelpers';
import { mapStudyGroupToQGroup } from './studentQGroupHelpers';
import { useStudentSocialWorkspace } from './useStudentSocialWorkspace';
import { useStudentChatMedia } from './useStudentChatMedia';
import { StudentJoinClassModal } from './StudentJoinClassModal';
import { UnfriendedDmBanner } from '../qgroup/UnfriendedDmBanner';
import { useFriendsPresence } from '../../hooks/usePresenceHeartbeat';

interface StudentQGroupWorkspaceProps {
  currentUser: UserProfile;
  onStartAttempt: (attempt: any) => void;
  onShowToast?: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export const StudentQGroupWorkspace: React.FC<StudentQGroupWorkspaceProps> = ({
  currentUser,
  onStartAttempt,
  onShowToast,
}) => {
  const safeToast = useCallback(
    (type: 'success' | 'info' | 'warning' | 'error', title: string, msg: string) => {
      onShowToast?.(type, title, msg);
    },
    [onShowToast]
  );

  const ws = useStudentSocialWorkspace(currentUser, safeToast);
  const [showMobileChat, setShowMobileChat] = useState(false);

  useEffect(() => {
    try {
      if (sessionStorage.getItem('quizgen_pending_study_group_id')) {
        setShowMobileChat(true);
      }
    } catch {}
    const onOpenStudyGroup = () => setShowMobileChat(true);
    window.addEventListener('quizgen:student-open-study-group', onOpenStudyGroup);
    return () => window.removeEventListener('quizgen:student-open-study-group', onOpenStudyGroup);
  }, []);
  const [menuGroupId, setMenuGroupId] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState('');
  const [isMentionOpen, setIsMentionOpen] = useState(false);
  const [highlightedMsgId, setHighlightedMsgId] = useState<string | null>(null);
  const [activePinnedIdx, setActivePinnedIdx] = useState(0);

  const [isJoinClassOpen, setIsJoinClassOpen] = useState(false);
  const [joiningClass, setJoiningClass] = useState(false);
  const [isAddFriendOpen, setIsAddFriendOpen] = useState(false);
  const [isStudyHistoryOpen, setIsStudyHistoryOpen] = useState(false);
  const [isSharedMediaOpen, setIsSharedMediaOpen] = useState(false);
  const [detailsTab, setDetailsTab] = useState<'about' | 'members'>('about');
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [previewMediaUrl, setPreviewMediaUrl] = useState<{ url: string; name: string } | null>(null);
  const [previewFile, setPreviewFile] = useState<{ url: string; name: string; size?: string; type?: string; allowDownload?: boolean } | null>(null);
  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean;
    title: string;
    message: string;
    confirmText?: string;
    variant?: 'danger' | 'warning' | 'info';
    onConfirm: () => void | Promise<void>;
  } | null>(null);

  const chatContainerRef = useRef<HTMLDivElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const isUserNearBottomRef = useRef(true);

  const media = useStudentChatMedia({
    onSendUploadedAttachment: async (att, fallbackText) => {
      await ws.sendMessage(fallbackText || '', [att]);
    },
    onSendOptimisticAttachment: async (opts) => {
      await ws.sendOptimisticAttachmentMessage({
        ...opts,
        onScrollBottom: () => {
          setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 40);
        },
      });
    },
    onShowToast: safeToast,
  });

  const allHuddleGroups: QGroup[] = useMemo(() => {
    const studyAsQGroups = ws.filteredSidebarStudyGroups.map((sg) => mapStudyGroupToQGroup(sg));
    return [...studyAsQGroups, ...ws.dmQGroups];
  }, [ws.dmQGroups, ws.filteredSidebarStudyGroups]);

  const huddle = useQGroupHuddle({
    myEmail: ws.myEmail,
    qgroups: allHuddleGroups,
    selectedGroupId: ws.selectedTargetId,
    setSelectedGroupId: (id) => {
      if (id.startsWith('sdm::')) ws.setSelectedDmGroup(id);
      else ws.setSelectedStudyGroup(id);
    },
    setShowMobileChat,
    chatContainerRef,
    chatEndRef,
    setFilterTab: ws.setFilterTab,
  });

  const activeGroup = ws.activeGroup;
  const activeInfo = ws.activeInfo;
  const studentFriendEmails = useMemo(
    () => ws.dmQGroups.map((g) => (g.directPartnerEmail || '').trim().toLowerCase()).filter(Boolean),
    [ws.dmQGroups]
  );
  const presenceMap = useFriendsPresence(Boolean(ws.myEmail), studentFriendEmails);
  const pinnedMessages = useMemo(
    () => (activeGroup?.messages || []).filter((m) => m.isPinned && !m.isRecalled),
    [activeGroup?.messages]
  );

  const mentionCandidates: MentionCandidate[] = useMemo(() => {
    if (!activeGroup || activeGroup.isDirect) return [];
    const q = chatInput.split('@').pop()?.toLowerCase() || '';
    const map = new Map<string, MentionCandidate>();
    if (activeGroup.ownerEmail && activeGroup.ownerEmail !== ws.myEmail) {
      map.set(activeGroup.ownerEmail, {
        id: activeGroup.ownerEmail,
        tag: activeGroup.ownerName || activeGroup.ownerEmail.split('@')[0],
        email: activeGroup.ownerEmail,
        role: 'Giảng viên',
      });
    }
    ws.peers.forEach((p) => {
      if (p.email !== ws.myEmail) {
        map.set(p.email, {
          id: p.email,
          tag: p.name || p.email.split('@')[0],
          email: p.email,
          role: p.title || 'Sinh viên',
        });
      }
    });
    return Array.from(map.values()).filter(
      (c) => !q || c.tag.toLowerCase().includes(q) || (c.email || '').toLowerCase().includes(q)
    );
  }, [activeGroup, chatInput, ws.myEmail, ws.peers]);

  const handleStartStudyAssignment = useCallback(
    async (assignmentId: string) => {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: currentUser.id,
          student_email: ws.myEmail,
          student_name: ws.myName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.attempt) {
        safeToast('warning', 'Chưa thể làm bài', data?.detail || 'Không thể mở bài thi lúc này.');
        return;
      }
      setIsStudyHistoryOpen(false);
      onStartAttempt(data.attempt);
    },
    [currentUser.id, onStartAttempt, safeToast, ws.myEmail, ws.myName]
  );

  const handleSendComposer = useCallback(async () => {
    const pendingItems = [...media.attachments.selectedAttachments];
    const text = chatInput;
    if (!text.trim() && pendingItems.length === 0) return;

    setChatInput('');
    setIsMentionOpen(false);
    media.clearAttachments();

    if (pendingItems.length === 0) {
      await ws.sendMessage(text, []);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
      return;
    }

    for (let idx = 0; idx < pendingItems.length; idx++) {
      const item = pendingItems[idx];
      const msgText = idx === 0 ? text.trim() : '';
      if (item.rawFile) {
        const localUrl = item.localPreviewUrl || item.fileUrl;
        const optimisticAtt = {
          type: item.type,
          id: item.id,
          name: item.name,
          size: item.size,
          fileUrl: localUrl,
          localPreviewUrl: localUrl,
          fileType: item.fileType,
          duration: item.duration,
        };
        void ws.sendOptimisticAttachmentMessage({
          text: msgText,
          optimisticAtt,
          uploadFn: async () => {
            const up = await media.uploadSingleFile(item.rawFile!);
            if (up && item.type === 'audio') {
              up.type = 'audio';
              up.duration = item.duration;
            }
            return up;
          },
          onScrollBottom: () => {
            setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 40);
          },
        });
      } else if (item.fileUrl) {
        await ws.sendMessage(msgText, [
          {
            type: item.type,
            id: item.id,
            name: item.name,
            size: item.size,
            fileUrl: item.fileUrl,
            fileType: item.fileType,
          },
        ]);
      }
    }
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
  }, [chatInput, media, ws]);

  const handleJumpToMessage = useCallback((msgId?: string) => {
    if (!msgId) return;
    const el = document.getElementById(`chat-msg-${msgId}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setHighlightedMsgId(msgId);
      setTimeout(() => setHighlightedMsgId(null), 1800);
    }
  }, []);

  const handleChatInputChange = useCallback((val: string) => {
    setChatInput(val);
    const hasAt = /(?:^|\s)@[^\s@]*$/.test(val);
    setIsMentionOpen(hasAt);
  }, []);

  const friendModalColleagues = useMemo(() => {
    const q = ws.friendEmailInput.trim().replace(/^@+/, '').toLowerCase();
    return ws.peers
      .filter((p) => !q || p.name.toLowerCase().includes(q) || p.email.toLowerCase().includes(q) || (p.dept || '').toLowerCase().includes(q))
      .map((p) => ({ email: p.email, name: p.name, title: p.title, dept: p.dept }));
  }, [ws.friendEmailInput, ws.peers]);

  const activeGroupDirectoryUsers = useMemo(() => {
    if (!activeGroup) return [];
    const list = ws.memberProfilesByGroupId[activeGroup.id] || [];
    const merged = new Map<string, { email: string; fullName: string; academicTitle?: string; department?: string }>();
    ws.peers.forEach((p) => {
      merged.set(p.email.toLowerCase(), {
        email: p.email,
        fullName: p.name,
        academicTitle: p.title,
        department: p.dept,
      });
    });
    list.forEach((m) => {
      merged.set(m.email.toLowerCase(), {
        email: m.email,
        fullName: m.name,
        academicTitle: m.title,
        department: m.dept,
      });
    });
    if (ws.myEmail) merged.set(ws.myEmail, { email: ws.myEmail, fullName: ws.myName, academicTitle: 'Sinh viên', department: 'Tài khoản của bạn' });
    return Array.from(merged.values());
  }, [activeGroup, ws.memberProfilesByGroupId, ws.myEmail, ws.myName, ws.peers]);

  const getFriendshipState = useCallback((email: string) => {
    const clean = email.trim().toLowerCase();
    if (clean && clean === ws.myEmail) return { type: 'self' as const };
    if (ws.dmQGroups.some((d) => d.directPartnerEmail?.toLowerCase() === clean)) return { type: 'friend' as const };
    const inc = ws.friendRequests.find((r) => r.senderEmail.toLowerCase() === clean);
    if (inc) return { type: 'received_pending' as const, req: inc };
    if (ws.sentFriendRequests.some((r) => (r.recipientEmail || r.targetEmail).toLowerCase() === clean)) return { type: 'sent_pending' as const };
    return { type: 'none' as const };
  }, [ws.dmQGroups, ws.friendRequests, ws.myEmail, ws.sentFriendRequests]);

  const activeFriendship = activeGroup?.isDirect && activeInfo?.partnerEmail ? getFriendshipState(activeInfo.partnerEmail) : { type: 'none' as const };
  const activeRefriendState = activeFriendship.type === 'sent_pending' || activeFriendship.type === 'received_pending' ? activeFriendship.type : 'none';
  const activeHuddleRoomId = activeGroup ? getCanonicalHuddleRoomId({ ...activeGroup, ownerEmail: ws.myEmail }) : '';
  const activeHuddleInfo = activeHuddleRoomId ? huddle.activeHuddleRooms[activeHuddleRoomId] || null : null;

  return (
    <div className="flex-1 flex h-full overflow-hidden bg-white select-none">
      {/* Left Sidebar matching QGroupScreen 100% */}
      <div
        className={`w-full md:w-72 lg:w-80 shrink-0 h-full border-r border-slate-200 bg-[#f8fafc] flex flex-col ${
          showMobileChat ? 'hidden md:flex' : 'flex'
        }`}
      >
        <ChannelSidebar
          isStudent={true}
          sortedGroups={ws.dmQGroups}
          selectedGroupId={ws.selectedKind === 'dm' ? ws.selectedTargetId : ''}
          myEmail={ws.myEmail}
          menuGroupId={menuGroupId}
          filterTab={ws.filterTab}
          setFilterTab={ws.setFilterTab}
          searchQuery={ws.searchQuery}
          setSearchQuery={ws.setSearchQuery}
          activeHuddleRoomIds={new Set(Object.keys(huddle.activeHuddleRooms))}
          presenceMap={presenceMap}
          hiddenGroupIds={ws.hiddenIds}
          onUnhideGroup={ws.unhideGroup}
          totalInvitations={ws.friendRequests.length}
          friendRequests={ws.friendRequests}
          sentFriendRequests={ws.sentFriendRequests}
          groupInvitations={[]}
          onAcceptFriend={(req) => void ws.respondFriendRequest(req, 'accept')}
          onRejectFriend={(req) => void ws.respondFriendRequest(req, 'reject')}
          onCancelFriend={(id) => void ws.cancelSentRequest(id)}
          onAcceptGroup={() => {}}
          onRejectGroup={() => {}}
          onOpenAddFriend={() => setIsAddFriendOpen(true)}
          onOpenCreateGroup={() => setIsJoinClassOpen(true)}
          onSelectGroup={(id) => {
            ws.setSelectedDmGroup(id);
            setShowMobileChat(true);
            setMenuGroupId(null);
          }}
          studyGroups={ws.filteredSidebarStudyGroups}
          selectedStudyGroupId={ws.selectedKind === 'study' ? ws.selectedTargetId : ''}
          onSelectStudyGroup={(sgId) => {
            ws.setSelectedStudyGroup(sgId);
            setShowMobileChat(true);
            setMenuGroupId(null);
          }}
          onOpenCreateStudyGroup={() => setIsJoinClassOpen(true)}
          onToggleMenu={(gid, e) => {
            e.stopPropagation();
            setMenuGroupId((p) => (p === gid ? null : gid));
          }}
          onViewProfile={(g) => {
            if (g.directPartnerEmail) {
              const st = getFriendshipState(g.directPartnerEmail);
              openUserProfile(g.directPartnerEmail, g.directPartnerName || g.name, st.type === 'friend', st.type === 'sent_pending');
            }
            setMenuGroupId(null);
          }}
          onViewDetails={() => {
            setDetailsTab('about');
            setIsDetailsOpen(true);
            setMenuGroupId(null);
          }}
          onMute={ws.toggleMute}
          onTogglePin={ws.togglePinConv}
          onDeleteChat={(g) => {
            ws.hideGroup(g.id);
            setMenuGroupId(null);
          }}
          onUnfriend={(g) => {
            if (g.directPartnerEmail) void ws.unfriendPartner(g.directPartnerEmail, g.directPartnerName || g.name);
            setMenuGroupId(null);
          }}
          onLeaveGroup={() => setMenuGroupId(null)}
          onTransferOwner={() => {}}
          onDisbandGroup={() => {}}
          onCopyCode={(code) => {
            void navigator.clipboard?.writeText(code).catch(() => {});
            safeToast('info', 'Đã sao chép mã lớp', code);
            setMenuGroupId(null);
          }}
        />
      </div>

      {/* Right Chat Stream Pane */}
      <div className={`flex-1 flex-col h-full overflow-hidden bg-white ${showMobileChat ? 'flex' : 'hidden md:flex'}`}>
        {activeGroup && activeInfo ? (
          <>
            <ChatHeader
              isStudent={true}
              activeGroup={activeGroup}
              activeInfo={activeInfo}
              myEmail={ws.myEmail}
              isStarred={ws.starredIds.includes(activeGroup.id)}
              isHuddleActive={Boolean(activeHuddleInfo && activeHuddleInfo.count > 0)}
              activeHuddleCount={activeHuddleInfo?.count || 0}
              presenceEntry={activeGroup.isDirect && activeInfo.partnerEmail ? presenceMap[activeInfo.partnerEmail.toLowerCase()] || null : null}
              onToggleStarred={() => ws.toggleStar(activeGroup.id)}
              onBackToMobileList={() => setShowMobileChat(false)}
              onOpenProfile={(email, name) => {
                if (email) {
                  const st = getFriendshipState(email);
                  openUserProfile(email, name, st.type === 'friend', st.type === 'sent_pending');
                }
              }}
              onOpenDetails={(_, tab = 'about') => {
                setDetailsTab(tab);
                setIsDetailsOpen(true);
              }}
              onOpenDirectAddMember={() => {}}
              onOpenHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
              onToggleMute={ws.toggleMute}
              onTogglePinConversation={ws.togglePinConv}
              onOpenCanvas={() => {}}
              onOpenSummarize={() => {}}
              onOpenSharedMedia={() => setIsSharedMediaOpen(true)}
              onOpenChannelSettings={() => {
                setDetailsTab('about');
                setIsDetailsOpen(true);
              }}
              onOpenTransferOwnership={() => {}}
              onDeleteChat={(g) => ws.hideGroup(g.id)}
              onHideChat={(g) => ws.hideGroup(g.id)}
              onUnfriend={(email, name) =>
                setConfirmDialog({
                  isOpen: true,
                  title: 'Hủy kết bạn',
                  message: `Bạn có chắc muốn hủy kết bạn với ${name || email}?`,
                  confirmText: 'Hủy kết bạn',
                  variant: 'danger',
                  onConfirm: async () => {
                    await ws.unfriendPartner(email, name);
                    setConfirmDialog(null);
                  },
                })
              }
              onDisbandGroup={() => {}}
              onLeaveGroup={(g) =>
                setConfirmDialog({
                  isOpen: true,
                  title: 'Rời khỏi Kênh học tập',
                  message: `Bạn có chắc muốn rời khỏi lớp "${g.name}"? Bạn vẫn có thể tham gia lại bằng mã lớp bất cứ lúc nào.`,
                  confirmText: 'Rời khỏi lớp',
                  variant: 'danger',
                  onConfirm: async () => {
                    setConfirmDialog(null);
                    await ws.leaveStudyGroup(g.id, g.name);
                  },
                })
              }
              onOpenStudyHistory={!activeGroup.isDirect ? () => setIsStudyHistoryOpen(true) : undefined}
              onShowToast={safeToast}
            />

            <ActiveHuddleBanner
              activeHuddle={activeHuddleInfo}
              isCurrentUserInHuddle={huddle.isHuddleOpen}
              onJoinHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
            />

            <PinnedMessagesBar
              pinnedMessages={pinnedMessages}
              activePinnedIdx={activePinnedIdx}
              onNextPinned={() => setActivePinnedIdx((i) => i + 1)}
              onUnpin={(msgId) => void ws.mutateActiveMessage('pin', msgId)}
              onScrollToMessage={handleJumpToMessage}
              canUnpin={Boolean(activeGroup.isDirect)}
            />

            <ChatMessageStream
              activeGroup={activeGroup}
              activeInfo={activeInfo}
              myEmail={ws.myEmail}
              myName={ws.myName}
              currentUser={currentUser}
              chatContainerRef={chatContainerRef}
              chatEndRef={chatEndRef}
              isUserNearBottomRef={isUserNearBottomRef}
              highlightedMsgId={highlightedMsgId}
              editingMessageId={ws.editingMessageId}
              editText={ws.editText}
              setEditText={ws.setEditText}
              setEditingMessageId={ws.setEditingMessageId}
              handleSaveEditMessage={(msgId) => void ws.mutateActiveMessage('edit', msgId, ws.editText)}
              handleJumpToMessage={handleJumpToMessage}
              handleOpenUserProfile={(em, nm) => {
                if (em) {
                  const st = getFriendshipState(em);
                  openUserProfile(em, nm || undefined, st.type === 'friend', st.type === 'sent_pending');
                }
              }}
              handleStartReply={(msg) => ws.setReplyingToMessage(msg)}
              handleStartEditMessage={(msg) => {
                ws.setEditingMessageId(msg.id);
                ws.setEditText(msg.text || '');
              }}
              handleTogglePinMessage={(msgId) => void ws.mutateActiveMessage('pin', msgId)}
              handleRecallMessage={(msgId) => void ws.mutateActiveMessage('delete', msgId)}
              handleDeleteMessage={(msgId) => void ws.mutateActiveMessage('delete', msgId)}
              handleToggleReaction={(msgId, emoji) => void ws.mutateActiveMessage('react', msgId, emoji)}
              setPreviewMediaUrl={setPreviewMediaUrl}
              setPreviewFile={setPreviewFile}
              isStudent={true}
              onStartStudyAssignment={(asgId) => void handleStartStudyAssignment(asgId)}
              onOpenStudyHistory={!activeGroup.isDirect ? () => setIsStudyHistoryOpen(true) : undefined}
              handleRespondJoinRequest={async () => {}}
              onNavigate={() => {}}
              onShowToast={safeToast}
            />

            {activeGroup.isDirect && Boolean((activeGroup as any)?.isUnfriended) && activeInfo.partnerEmail && (
              <div className="px-3 pt-2 bg-white border-t border-slate-100">
                <UnfriendedDmBanner activeGroupId={activeGroup.id} partnerEmail={activeInfo.partnerEmail} displayName={activeInfo.displayName} isStudentDm={true} refriendState={activeRefriendState} onRefriend={async (target, nm) => ws.sendFriendRequest(target, { fullName: nm })} onAcceptRefriend={activeFriendship.type === 'received_pending' ? async () => { await ws.respondFriendRequest(activeFriendship.req, 'accept'); } : undefined} />
              </div>
            )}
            <ChatComposer
              isMemberOfChannel={true}
              isDirectChat={Boolean(activeGroup.isDirect)}
              isStudent={true}
              replyingToMessage={ws.replyingToMessage}
              onCancelReply={() => ws.setReplyingToMessage(null)}
              onJumpToReplyingMessage={handleJumpToMessage}
              selectedAttachments={media.attachments.selectedAttachments}
              onRemoveAttachment={media.removeAttachment}
              onClearAttachment={media.clearAttachments}
              chatInput={chatInput}
              onChatInputChange={handleChatInputChange}
              isMentionOpen={isMentionOpen}
              mentionCandidates={mentionCandidates}
              onSelectMentionCandidate={(c) => {
                const updated = chatInput.replace(/@[^\s@]*$/, `@${c.tag} `);
                setChatInput(updated);
                setIsMentionOpen(false);
              }}
              onCloseMention={() => setIsMentionOpen(false)}
              onSend={() => void handleSendComposer()}
              onComposerPaste={(e) => {
                const files = Array.from(e.clipboardData?.files || []);
                if (files.length > 0) void media.attachments.handleFilesSelect(files);
              }}
              placeholder={
                activeGroup.isDirect
                  ? `Nhắn tin trực tiếp với ${activeInfo.displayName}...`
                  : `Nhắn tin trong #${activeGroup.name}...`
              }
              isRecording={media.isRecording}
              recordingSeconds={media.recordingSeconds}
              liveMicLevels={media.liveMicLevels}
              activeMicLabel={media.activeMicLabel}
              onCycleMic={() => void media.cycleMic()}
              onCancelRecording={media.cancelRecording}
              onStopAndSendRecording={() => void media.stopAndSendRecording()}
              onStartRecording={() => void media.startRecording()}
              onSelectFile={(f) => void media.attachments.handleFilesSelect([f])}
              onSelectFiles={(files) => void media.attachments.handleFilesSelect(files)}
              isUploading={false}
              uploadProgressText=""
              onOpenTextbookModal={() => {}}
            />
          </>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center bg-[#fcfdfe] space-y-4">
            <div className="w-16 h-16 rounded-2xl bg-teal-50 text-[#008689] flex items-center justify-center border border-teal-200/70">
              <MessageCircle className="w-8 h-8" />
            </div>
            <div className="max-w-md space-y-1.5">
              <h3 className="text-base font-extrabold text-slate-900">Không gian Học tập &amp; Trao đổi Sinh viên</h3>
              <p className="text-xs text-slate-500 leading-relaxed">
                Chọn một kênh học phần ở cột bên trái để làm bài ôn tập/thi thử, hoặc nhập mã lớp từ Giảng viên và kết nối nhắn tin 1-1 với bạn học.
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              <button
                type="button"
                data-testid="student-qgroup-empty-join-btn"
                onClick={() => setIsJoinClassOpen(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold cursor-pointer shadow-sm"
              >
                <Plus className="w-4 h-4" />
                <span>Tham gia Lớp bằng mã</span>
              </button>
              <button
                type="button"
                data-testid="student-qgroup-empty-friend-btn"
                onClick={() => setIsAddFriendOpen(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-bold cursor-pointer"
              >
                <UserPlus className="w-4 h-4 text-[#008689]" />
                <span>Kết bạn &amp; Nhắn tin 1-1</span>
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Modals */}
      <StudentJoinClassModal
        isOpen={isJoinClassOpen}
        publicGroups={ws.publicGroupsRaw}
        joining={joiningClass}
        onClose={() => setIsJoinClassOpen(false)}
        onJoinByCode={async (code) => {
          setJoiningClass(true);
          try {
            const ok = await ws.joinStudyGroupByCode(code);
            if (ok) {
              setIsJoinClassOpen(false);
              setShowMobileChat(true);
            }
          } finally {
            setJoiningClass(false);
          }
        }}
      />

      <FriendModal
        isOpen={isAddFriendOpen}
        isStudent={true}
        onClose={() => setIsAddFriendOpen(false)}
        friendEmailInput={ws.friendEmailInput}
        onFriendEmailInputChange={ws.setFriendEmailInput}
        onFriendLookup={ws.lookupUserForFriend}
        friendLookupStatus={ws.friendLookupStatus}
        friendLookedUpUser={ws.friendLookedUpUser}
        onClearLookedUpUser={ws.clearLookedUpUser}
        selectedFriendsToInvite={ws.selectedFriendsToInvite}
        setSelectedFriendsToInvite={ws.setSelectedFriendsToInvite}
        suggestedFriendsDropdown={friendModalColleagues}
        filteredColleaguesForFriend={friendModalColleagues}
        getFriendshipState={getFriendshipState}
        onQueueFriendInvite={(u) => {
          const email = String(u.email || '').toLowerCase();
          if (!email) return;
          ws.setSelectedFriendsToInvite((prev) =>
            prev.some((x) => x.email.toLowerCase() === email)
              ? prev
              : [...prev, { email, fullName: u.fullName || u.name || email, academicTitle: u.academicTitle || u.title }]
          );
        }}
        onSendFriendRequest={(em) => ws.sendFriendRequest(em)}
        onAcceptFriendRequest={(req) => ws.respondFriendRequest(req, 'accept')}
        onBatchSendFriendRequests={async () => {
          for (const f of ws.selectedFriendsToInvite) {
            await ws.sendFriendRequest(f.email, f);
          }
          ws.setSelectedFriendsToInvite([]);
          setIsAddFriendOpen(false);
        }}
        initials={initials}
      />

      {activeGroup && !activeGroup.isDirect && (
        <StudyHistoryModal
          isOpen={isStudyHistoryOpen}
          onClose={() => setIsStudyHistoryOpen(false)}
          groupId={activeGroup.id}
          groupName={activeGroup.name}
          currentUser={currentUser}
          isStudent={true}
          onStartAssignment={(asgId) => void handleStartStudyAssignment(asgId)}
          onShowToast={safeToast}
        />
      )}

      {isDetailsOpen && activeGroup && (
        <ChannelDetailsModal
          isStudent={true}
          group={activeGroup}
          myEmail={ws.myEmail}
          activeTab={detailsTab}
          onTabChange={setDetailsTab}
          directoryUsers={activeGroupDirectoryUsers}
          friendsList={friendModalColleagues}
          inviteEmail=""
          onInviteEmailChange={() => {}}
          onInvite={() => {}}
          onClose={() => setIsDetailsOpen(false)}
          onLeaveGroup={() => {
            setIsDetailsOpen(false);
            setConfirmDialog({
              isOpen: true,
              title: 'Rời khỏi Kênh học tập',
              message: `Bạn có chắc muốn rời khỏi lớp "${activeGroup.name}"?`,
              confirmText: 'Rời khỏi lớp',
              variant: 'danger',
              onConfirm: async () => {
                setConfirmDialog(null);
                await ws.leaveStudyGroup(activeGroup.id, activeGroup.name);
              },
            });
          }}
          onDeleteChat={() => {
            setIsDetailsOpen(false);
            if (activeGroup.isDirect && activeGroup.directPartnerEmail) {
              const partner = activeGroup.directPartnerEmail;
              setConfirmDialog({
                isOpen: true,
                title: 'Xóa lịch sử trò chuyện 1-1',
                message: `Bạn có chắc muốn xóa toàn bộ tin nhắn với ${activeGroup.directPartnerName || partner}?`,
                confirmText: 'Xóa tin nhắn',
                variant: 'danger',
                onConfirm: async () => {
                  setConfirmDialog(null);
                  await ws.clearDmHistory(partner);
                },
              });
            } else {
              ws.hideGroup(activeGroup.id);
            }
          }}
          onUnfriend={(em, nm) => {
            setIsDetailsOpen(false);
            void ws.unfriendPartner(em, nm);
          }}
          onOpenProfile={(em, nm) => {
            if (em) {
              const st = getFriendshipState(em);
              openUserProfile(em, nm, st.type === 'friend', st.type === 'sent_pending');
            }
          }}
        />
      )}

      {activeGroup && (
        <SharedMediaDrawer
          isOpen={isSharedMediaOpen}
          onClose={() => setIsSharedMediaOpen(false)}
          group={activeGroup}
          myEmail={ws.myEmail}
          onSelectImage={(f) => setPreviewMediaUrl({ url: f.url, name: f.name })}
          onUseTextbookForExam={() => {}}
          onShowToast={safeToast}
        />
      )}

      {huddle.isHuddleOpen && (huddle.targetSession || activeGroup) && (
        <HuddleCallModal
          group={activeGroup}
          session={huddle.targetSession}
          currentUser={currentUser}
          onClose={() => {
            huddle.closeHuddle();
            void huddle.fetchActiveHuddles();
          }}
        />
      )}

      {previewFile && (
        <DocumentPreviewModal
          isOpen={Boolean(previewFile)}
          fileUrl={previewFile.url}
          fileName={previewFile.name}
          fileSize={previewFile.size}
          fileType={previewFile.type} allowDownload={previewFile.allowDownload ?? true}
          onClose={() => setPreviewFile(null)}
          onDownload={() => downloadFileSafely(previewFile.name, previewFile.url, safeToast)}
        />
      )}

      <MediaLightboxModal previewMedia={previewMediaUrl} onClose={() => setPreviewMediaUrl(null)} />
      {confirmDialog && <ConfirmModal {...confirmDialog} onCancel={() => setConfirmDialog(null)} />}
    </div>
  );
};
