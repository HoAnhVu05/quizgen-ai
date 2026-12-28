import React from 'react';
import { MessageCircle } from 'lucide-react';
import type { QGroup, QGroupMessage, ScreenId, UserProfile } from '../../../types';
import { ChatHeader } from '../ChatHeader';
import { ActiveHuddleBanner } from '../ActiveHuddleBanner';
import { PinnedMessagesBar } from '../PinnedMessagesBar';
import { ChatMessageStream } from '../ChatMessageStream';
import { ChatComposer } from '../ChatComposer';
import type { StudyGroupSummary } from '../studyGroupTypes';

interface QGroupChatPaneProps {
  showMobileChat: boolean;
  activeGroup: QGroup | null;
  effectiveActiveGroup: QGroup | null;
  activeInfo: any;
  myEmail: string;
  myName: string;
  currentUser?: UserProfile | null;
  isStudent: boolean;
  isStarred: boolean;
  setIsStarred: (v: boolean) => void;
  isStudyChannelActive: boolean;
  activeStudyGroupMeta: StudyGroupSummary | null;
  studyGroups: StudyGroupSummary[];
  selectedStudyGroupId: string;
  isCurrentUserMember: boolean;
  activeHuddleForCurrentChat: any;
  activeHuddleRoomId?: string | null;
  isHuddleOpen: boolean;
  targetHuddleRoomId?: string | null;
  presenceMap: Record<string, any>;
  pinnedMessages: QGroupMessage[];
  activePinnedIdx: number;
  setActivePinnedIdx: React.Dispatch<React.SetStateAction<number>>;
  chatContainerRef: React.RefObject<HTMLDivElement>;
  chatEndRef: React.RefObject<HTMLDivElement>;
  isUserNearBottomRef: React.MutableRefObject<boolean>;
  textareaRef: React.RefObject<HTMLTextAreaElement>;
  viewportBottomOffset: number;
  chatInput: string;
  setChatInput: (v: string) => void;
  isMentionOpen: boolean;
  setIsMentionOpen: (v: boolean) => void;
  setMentionSearch: (v: string | null) => void;
  mentionCandidates: Array<{ id: string; tag: string; role: string }>;
  attachments: any;
  voice: any;
  messagesHook: any;
  onOpenMobileMenu?: () => void;
  onBackToMobileList: () => void;
  onOpenProfile: (email?: string | null, name?: string | null) => void;
  onOpenDetails: (g: QGroup, tab?: 'about' | 'members') => void;
  onOpenDirectAddMember: () => void;
  onOpenHuddle: () => void;
  onToggleMute: (g: QGroup) => any;
  onPinStudyGroup: (sg: StudyGroupSummary) => void;
  onOpenSummarize: () => void;
  onOpenSharedMedia: () => void;
  onOpenChannelSettings: () => void;
  onOpenStudySettingsTab: (sg: StudyGroupSummary, tab: 'about' | 'members' | 'announcements') => void;
  onOpenTransferOwnership: (g: QGroup) => void;
  onClearChatMessages: (g: QGroup) => void;
  onHideGroup: (g: QGroup) => void;
  onUnfriendStudent: (email: string, name: string) => Promise<void>;
  onUnfriend: (email: string, name: string) => void;
  onDeleteStudyGroup: (sg: StudyGroupSummary) => void;
  onLeaveStudyGroup: (sg: StudyGroupSummary) => void;
  onDisbandGroup: (g: QGroup) => any;
  onLeaveGroup: (g: QGroup) => any;
  onOpenStudyHistory: (resetTargets?: boolean) => void;
  onMutateStudentDmMessage: (partner: string, action: 'pin' | 'edit' | 'delete' | 'react', msgId: string, val?: string) => Promise<void>;
  onTogglePinStudyMessage: (groupId: string, msgId: string) => Promise<void>;
  onRespondJoinRequest: (g: QGroup, rid: string, em: string, act: 'approve' | 'reject') => any;
  onRetryMessage: (msg: QGroupMessage) => void;
  onRefriend: (targetEmail: string, displayName: string, isStudentDm: boolean) => void;
  onSend: () => void;
  onOpenTextbookModal: () => void;
  setPreviewMediaUrl: (v: { url: string; name: string } | null) => void;
  setPreviewFile: (v: { url: string; name: string; size?: string; type?: string; allowDownload?: boolean } | null) => void;
  onStartStudyAssignment: (assignmentId: string) => void;
  onOpenStudyMonitor: (id: string, title: string, tab?: 'submissions' | 'seb_warnings' | 'overview') => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const QGroupChatPane: React.FC<QGroupChatPaneProps> = (props) => {
  const {
    showMobileChat, activeGroup, effectiveActiveGroup, activeInfo, myEmail, myName,
    currentUser, isStudent, isStarred, setIsStarred, isStudyChannelActive, activeStudyGroupMeta,
    studyGroups, selectedStudyGroupId, isCurrentUserMember, activeHuddleForCurrentChat,
    activeHuddleRoomId, isHuddleOpen, targetHuddleRoomId, presenceMap, pinnedMessages,
    activePinnedIdx, setActivePinnedIdx, chatContainerRef, chatEndRef, isUserNearBottomRef,
    textareaRef, viewportBottomOffset, chatInput, setChatInput, isMentionOpen, setIsMentionOpen,
    setMentionSearch, mentionCandidates, attachments, voice, messagesHook,
    onOpenMobileMenu, onBackToMobileList, onOpenProfile, onOpenDetails, onOpenDirectAddMember,
    onOpenHuddle, onToggleMute, onPinStudyGroup, onOpenSummarize, onOpenSharedMedia,
    onOpenChannelSettings, onOpenStudySettingsTab, onOpenTransferOwnership, onClearChatMessages,
    onHideGroup, onUnfriendStudent, onUnfriend, onDeleteStudyGroup, onLeaveStudyGroup,
    onDisbandGroup, onLeaveGroup, onOpenStudyHistory, onMutateStudentDmMessage,
    onTogglePinStudyMessage, onRespondJoinRequest, onRetryMessage, onRefriend, onSend,
    onOpenTextbookModal, setPreviewMediaUrl, setPreviewFile, onStartStudyAssignment,
    onOpenStudyMonitor, onNavigate, onShowToast,
  } = props;

  const isStudentDm = Boolean(activeGroup?.id.startsWith('sdm::') && activeGroup.directPartnerEmail);
  const handlePinMsg = (msgId: string) => {
    if (!activeGroup) return;
    if (isStudentDm && activeGroup.directPartnerEmail) {
      void onMutateStudentDmMessage(activeGroup.directPartnerEmail, 'pin', msgId);
      return;
    }
    if (isStudyChannelActive) {
      void onTogglePinStudyMessage(activeGroup.id, msgId);
      return;
    }
    void messagesHook.handleTogglePinMessage(msgId);
  };

  return (
    <div className={`flex-1 flex-col h-full overflow-hidden bg-white ${showMobileChat ? 'flex' : 'hidden md:flex'}`}>
      {activeGroup && activeInfo ? (
        <>
          <ChatHeader
            activeGroup={activeGroup}
            activeInfo={activeInfo}
            myEmail={myEmail}
            isStudent={isStudent}
            isStarred={isStarred}
            isHuddleActive={Boolean(activeHuddleForCurrentChat && activeHuddleForCurrentChat.count > 0)}
            activeHuddleCount={activeHuddleForCurrentChat ? activeHuddleForCurrentChat.count : 0}
            presenceEntry={
              activeGroup.isDirect && activeInfo.partnerEmail
                ? presenceMap[activeInfo.partnerEmail.trim().toLowerCase()] ?? null
                : null
            }
            onToggleStarred={() => {
              setIsStarred(!isStarred);
              onShowToast('info', isStarred ? 'Bỏ đánh dấu sao' : 'Đã đánh dấu sao', activeGroup.name);
            }}
            onBackToMobileList={onBackToMobileList}
            onOpenMobileMenu={onOpenMobileMenu}
            onOpenProfile={onOpenProfile}
            onOpenDetails={onOpenDetails}
            onOpenDirectAddMember={onOpenDirectAddMember}
            onOpenHuddle={onOpenHuddle}
            onToggleMute={onToggleMute}
            onTogglePinConversation={(g) => {
              if (isStudyChannelActive && activeStudyGroupMeta) {
                onPinStudyGroup(activeStudyGroupMeta);
                return;
              }
              messagesHook.handleTogglePinConversation(g);
            }}
            onOpenCanvas={() => onShowToast('info', 'Bảng ghi nhớ Canvas', 'Mở không gian làm việc ghi nhớ')}
            onOpenSummarize={onOpenSummarize}
            onOpenSharedMedia={onOpenSharedMedia}
            onOpenChannelSettings={() => {
              if (isStudyChannelActive && activeStudyGroupMeta) {
                onOpenStudySettingsTab(activeStudyGroupMeta, 'about');
                return;
              }
              onOpenChannelSettings();
            }}
            onOpenTransferOwnership={onOpenTransferOwnership}
            onDeleteChat={onClearChatMessages}
            onHideChat={onHideGroup}
            onUnfriend={(em, nm) => {
              if (activeGroup.id.startsWith('sdm::')) void onUnfriendStudent(em, nm);
              else onUnfriend(em, nm);
            }}
            onDisbandGroup={(g) => {
              if (isStudyChannelActive && activeStudyGroupMeta) {
                onDeleteStudyGroup(activeStudyGroupMeta);
                return;
              }
              onDisbandGroup(g);
            }}
            onLeaveGroup={(g) => {
              if (isStudyChannelActive && activeStudyGroupMeta) {
                onLeaveStudyGroup(activeStudyGroupMeta);
                return;
              }
              onLeaveGroup(g);
            }}
            onOpenStudyHistory={
              isStudyChannelActive || selectedStudyGroupId || studyGroups.some((sg) => sg.id === activeGroup.id)
                ? () => onOpenStudyHistory(true)
                : undefined
            }
            onOpenStudyAnnouncements={
              isStudyChannelActive && activeStudyGroupMeta
                ? () => onOpenStudySettingsTab(activeStudyGroupMeta, 'announcements')
                : undefined
            }
            onShowToast={onShowToast}
          />
          <ActiveHuddleBanner
            activeHuddle={activeHuddleForCurrentChat}
            isCurrentUserInHuddle={Boolean(
              activeHuddleForCurrentChat &&
                (activeHuddleRoomId
                  ? activeHuddleRoomId === activeHuddleForCurrentChat.roomId
                  : isHuddleOpen && targetHuddleRoomId === activeHuddleForCurrentChat.roomId)
            )}
            onJoinHuddle={onOpenHuddle}
          />
          <PinnedMessagesBar
            pinnedMessages={pinnedMessages}
            activePinnedIdx={activePinnedIdx}
            onNextPinned={() => setActivePinnedIdx((p) => (p + 1) % pinnedMessages.length)}
            onUnpin={handlePinMsg}
            onScrollToMessage={messagesHook.handleJumpToMessage}
          />
          <ChatMessageStream
            key={activeGroup.id}
            activeGroup={effectiveActiveGroup || activeGroup}
            activeInfo={activeInfo}
            myEmail={myEmail}
            myName={myName}
            currentUser={currentUser}
            chatContainerRef={chatContainerRef}
            chatEndRef={chatEndRef}
            isUserNearBottomRef={isUserNearBottomRef}
            handleRespondJoinRequest={onRespondJoinRequest}
            highlightedMsgId={messagesHook.highlightedMsgId}
            editingMessageId={messagesHook.editingMessageId}
            editText={messagesHook.editText}
            setEditText={messagesHook.setEditText}
            setEditingMessageId={messagesHook.setEditingMessageId}
            handleSaveEditMessage={(msgId) => {
              if (isStudentDm && activeGroup.directPartnerEmail) {
                void onMutateStudentDmMessage(activeGroup.directPartnerEmail, 'edit', msgId, messagesHook.editText);
                messagesHook.setEditingMessageId(null);
                return;
              }
              void messagesHook.handleSaveEditMessage(msgId);
            }}
            handleJumpToMessage={messagesHook.handleJumpToMessage}
            handleOpenUserProfile={onOpenProfile}
            handleStartReply={messagesHook.handleStartReply}
            handleStartEditMessage={messagesHook.handleStartEditMessage}
            handleTogglePinMessage={handlePinMsg}
            handleRecallMessage={(msgId) => {
              if (isStudentDm && activeGroup.directPartnerEmail) {
                void onMutateStudentDmMessage(activeGroup.directPartnerEmail, 'delete', msgId);
                return;
              }
              messagesHook.handleRecallMessage(msgId);
            }}
            handleDeleteMessage={(msgId) => {
              if (isStudentDm && activeGroup.directPartnerEmail) {
                void onMutateStudentDmMessage(activeGroup.directPartnerEmail, 'delete', msgId);
                return;
              }
              messagesHook.handleDeleteMessage(msgId);
            }}
            handleToggleReaction={(msgId, emoji) => {
              if (isStudentDm && activeGroup.directPartnerEmail) {
                void onMutateStudentDmMessage(activeGroup.directPartnerEmail, 'react', msgId, emoji);
                return;
              }
              void messagesHook.handleToggleReaction(msgId, emoji);
            }}
            handleRetryMessage={onRetryMessage}
            setPreviewMediaUrl={setPreviewMediaUrl}
            setPreviewFile={setPreviewFile}
            isStudent={isStudent}
            onStartStudyAssignment={onStartStudyAssignment}
            onOpenStudyMonitor={onOpenStudyMonitor}
            onOpenStudyHistory={() => onOpenStudyHistory(false)}
            onNavigate={onNavigate}
            onShowToast={onShowToast}
          />
          <div
            className="p-3 sm:px-4 sm:py-3 border-t border-slate-200 bg-white space-y-2"
            style={{ paddingBottom: viewportBottomOffset > 0 ? `${Math.max(12, viewportBottomOffset + 8)}px` : undefined }}
          >
            {activeGroup.isDirect && Boolean((activeGroup as any)?.isUnfriended) && activeInfo.partnerEmail && (
              <div
                data-testid="qgroup-dm-unfriended-banner"
                className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-amber-50/90 border border-amber-200/80 text-xs text-amber-900"
              >
                <span className="leading-relaxed">
                  Hai bạn hiện chưa kết bạn — vẫn có thể nhắn tin trong hội thoại này, cần kết bạn lại để gọi Huddle.
                </span>
                <button
                  type="button"
                  data-testid="qgroup-dm-refriend-btn"
                  onClick={() =>
                    onRefriend(activeInfo.partnerEmail!.trim().toLowerCase(), activeInfo.displayName, activeGroup.id.startsWith('sdm::'))
                  }
                  className="px-3 py-1 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white font-semibold transition-colors cursor-pointer shrink-0"
                >
                  Kết bạn lại
                </button>
              </div>
            )}
            <ChatComposer
              key={activeGroup.id}
              isMemberOfChannel={Boolean(activeGroup.isDirect || isCurrentUserMember)}
              isDirectChat={Boolean(activeGroup.isDirect)}
              replyingToMessage={messagesHook.replyingToMessage}
              onCancelReply={() => messagesHook.setReplyingToMessage(null)}
              onJumpToReplyingMessage={messagesHook.handleJumpToMessage}
              selectedAttachments={attachments.selectedAttachments}
              selectedAttachment={attachments.selectedAttachment}
              onRemoveAttachment={(idx) => attachments.setSelectedAttachments((p: any[]) => p.filter((_, i) => i !== idx))}
              onClearAttachment={() => attachments.setSelectedAttachments([])}
              chatInput={chatInput}
              onChatInputChange={(val) => {
                setChatInput(val);
                if (activeGroup.isDirect) {
                  setIsMentionOpen(false);
                  setMentionSearch(null);
                  return;
                }
                const atMatch = val
                  .slice(0, textareaRef.current?.selectionStart || val.length)
                  .match(/@([a-zA-Z0-9_\.\u00C0-\u1EF9]*)$/);
                if (atMatch) {
                  setMentionSearch(atMatch[1]);
                  setIsMentionOpen(true);
                } else {
                  setIsMentionOpen(false);
                  setMentionSearch(null);
                }
              }}
              isMentionOpen={isMentionOpen}
              mentionCandidates={mentionCandidates}
              onSelectMentionCandidate={(c) => {
                const cursorPos = textareaRef.current?.selectionStart ?? chatInput.length;
                const before = chatInput.slice(0, cursorPos).replace(/@([a-zA-Z0-9_.\u00C0-\u1EF9]*)$/, `@${c.tag} `);
                const after = chatInput.slice(cursorPos);
                setChatInput(`${before}${after}`);
                setIsMentionOpen(false);
                setMentionSearch(null);
              }}
              onCloseMention={() => {
                setIsMentionOpen(false);
                setMentionSearch(null);
              }}
              onSend={onSend}
              onComposerPaste={attachments.handleComposerPaste}
              placeholder={
                activeGroup.isDirect
                  ? `Nhắn tin tới ${activeInfo?.displayName || activeGroup.name}...`
                  : `Nhắn tin trong #${activeGroup.name}...`
              }
              isRecording={voice.isRecording}
              recordingSeconds={voice.recordingSeconds}
              liveMicLevels={voice.liveMicLevels}
              activeMicLabel={voice.activeMicLabel}
              onCycleMic={voice.handleCycleMic}
              onCancelRecording={voice.cancelVoiceRecording}
              onStopAndSendRecording={voice.stopAndSendVoiceRecording}
              onStartRecording={voice.startVoiceRecording}
              onSelectFile={attachments.handleFileSelect}
              onSelectFiles={attachments.handleFilesSelect}
              isUploading={attachments.isUploadingAttachment}
              uploadProgressText={attachments.uploadProgressText}
              onOpenTextbookModal={onOpenTextbookModal}
              isStudent={isStudent}
            />
          </div>
        </>
      ) : (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-slate-400 space-y-3">
          <MessageCircle className="w-14 h-14 text-slate-200" />
          <p className="font-bold text-sm text-slate-600">Chưa chọn đoạn chat</p>
          <p className="text-xs max-w-xs">Chọn một người bạn hoặc nhóm từ danh sách bên trái để bắt đầu nhắn tin.</p>
        </div>
      )}
    </div>
  );
};
