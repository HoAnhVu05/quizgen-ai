/**
 * QGroupScreen – Complete Slack & Messenger Style Workspace
 * Refactored cleanly into modular sub-components and custom hooks in ./qgroup/
 */
import React, { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback } from 'react';
import { BookOpen, MessageCircle } from 'lucide-react';
import type { QGroup, QGroupMessage, ScreenId, UserProfile, UserSubscriptionInfo } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { realtimeClient, RealtimeEvent } from '../services/realtimeClient';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { ConfirmModal } from './qgroup/QGroupConfirmModal';
import { ChannelDetailsModal } from './qgroup/ChannelDetailsModal';
import { ChannelSettingsModal } from './qgroup/ChannelSettingsModal';
import { AiSummarizeModal, HuddleCallModal } from './qgroup/HuddleAndAiModals';
import { ActiveHuddleBanner } from './qgroup/ActiveHuddleBanner';
import { FriendModal } from './qgroup/FriendModal';
import { DirectAddMemberModal } from './qgroup/DirectAddMemberModal';
import { CreateOrJoinGroupModal } from './qgroup/CreateOrJoinGroupModal';
import { ChannelSidebar } from './qgroup/ChannelSidebar';
import { ChatHeader } from './qgroup/ChatHeader';
import { PinnedMessagesBar } from './qgroup/PinnedMessagesBar';
import { ChatComposer } from './qgroup/ChatComposer';
import { MediaLightboxModal } from './qgroup/MediaLightboxModal';
import { SharedMediaDrawer } from './qgroup/SharedMediaDrawer';
import { TextbookPickerModal } from './qgroup/TextbookPickerModal';
import { ChatMessageStream } from './qgroup/ChatMessageStream';
import { TransferOwnerModal } from './qgroup/TransferOwnerModal';
import { getGroupHideTokens, isExcludedAdminAccount, resolveChatDisplayInfo } from './qgroup/chatUtils';
import { initials, isSameQGroup, upsertMessageInGroups, sanitizeGroupMetadataForStorage } from './qgroup/qgroupHelpers';
import { deliverOptimisticQGroupMessage, getPendingRawFile } from './qgroup/qgroupDelivery';
import { openUserProfile } from '../utils/userProfileModalHelper';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import { saveUserAvatarSync } from '../utils/avatarHelper';

import { useQGroupSync } from './qgroup/useQGroupSync';
import { LecturerStudyGroupsScreen, StudyGroupItem } from './lecturer/LecturerStudyGroupsScreen';
import { StudentStudyGroupWorkspace, StudentStudyGroupItem } from './student/StudentStudyGroupWorkspace';
import { mapRawStudyOrDmMessage } from './student/studentQGroupHelpers';
import { StudyHistoryModal } from './qgroup/StudyHistoryModal';
import { SebAttemptPayload, SebExamRunnerModal } from './student/SebExamRunnerModal';
import { AssignmentLiveMonitorModal } from './lecturer/AssignmentLiveMonitorModal';
import { useQGroupInvitations } from './qgroup/useQGroupInvitations';
import { useQGroupHuddle } from './qgroup/useQGroupHuddle';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../utils/huddleRoomId';
import { useVoiceRecorder } from './qgroup/useVoiceRecorder';
import { useQGroupAttachments } from './qgroup/useQGroupAttachments';
import { useQGroupMessages } from './qgroup/useQGroupMessages';
import { useQGroupLookup, SystemUserSummary } from './qgroup/useQGroupLookup';
import { useQGroupActions } from './qgroup/useQGroupActions';
import { useQGroupManagement } from './qgroup/useQGroupManagement';
import { useQGroupAdminActions } from './qgroup/useQGroupAdminActions';
import { useLecturerStudentSocial } from './qgroup/useLecturerStudentSocial';

interface QGroupScreenProps {
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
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
      const isDirectOpen = sessionStorage.getItem('quizgen_direct_open_chat') === 'true';
      return isDirectOpen ? sessionStorage.getItem('qgroup_selected_group_id') || '' : '';
    } catch {
      return '';
    }
  });
  const [showMobileChat, setShowMobileChat] = useState<boolean>(() => {
    try {
      const isDirectOpen = sessionStorage.getItem('quizgen_direct_open_chat') === 'true';
      if (isDirectOpen) {
        sessionStorage.removeItem('quizgen_direct_open_chat');
        return true;
      }
      return false;
    } catch {
      return false;
    }
  });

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
  const [previewFile, setPreviewFile] = useState<{ url: string; name: string; size?: string; type?: string } | null>(null);
  const [isMentionOpen, setIsMentionOpen] = useState(false);
  const [mentionSearch, setMentionSearch] = useState<string | null>(null);
  const [viewportBottomOffset, setViewportBottomOffset] = useState<number>(0);

  const [hiddenGroupIds, setHiddenGroupIds] = useState<Set<string>>(() => {
    try {
      const saved = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`);
      return saved ? new Set(JSON.parse(saved)) : new Set();
    } catch {
      return new Set();
    }
  });

  useEffect(() => {
    if (!myEmail) return;
    try {
      const saved = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`);
      const guestSaved = localStorage.getItem('quizgen_hidden_qgroups_');
      const merged = new Set<string>([
        ...(saved ? JSON.parse(saved) : []),
        ...(guestSaved ? JSON.parse(guestSaved) : []),
      ]);
      setHiddenGroupIds(merged);
      if (guestSaved) {
        localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...merged]));
        localStorage.removeItem('quizgen_hidden_qgroups_');
      }
    } catch {}
  }, [myEmail]);

  const [confirmDialog, setConfirmDialog] = useState<{
    isOpen: boolean;
    title: string;
    message: string;
    confirmText?: string;
    cancelText?: string;
    variant?: 'danger' | 'warning' | 'info';
    onConfirm: () => void;
  } | null>(null);

  const chatEndRef = useRef<HTMLDivElement>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const prevGroupIdRef = useRef<string | null>(null);
  const isUserNearBottomRef = useRef<boolean>(true);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleOpenGroupFromToast = useCallback(
    (gid: string) => {
      setOpenCreateStudyModal(false);
      setSelectedStudyGroupId('');
      setSelectedGroupId(gid);
      setShowMobileChat(true);
    },
    [setSelectedGroupId, setShowMobileChat]
  );

  // Sync & storage hook
  const {
    qgroups,
    setQgroups,
    applyGroups,
    updateGroups,
    syncGroupsToBackend,
    syncSingleGroupToBackend,
    fetchQGroups,
    sortedGroups,
  } = useQGroupSync({
    myEmail,
    myName,
    selectedGroupId,
    setSelectedGroupId,
    setShowMobileChat,
    onOpenGroupFromToast: handleOpenGroupFromToast,
    hiddenGroupIds,
    filterTab,
    searchQuery,
    onShowToast,
  });

  const studentSocial = useLecturerStudentSocial(myEmail, currentUser, !isStudent, onShowToast);

  const studentDmPartnerSet = useMemo(
    () =>
      new Set(
        studentSocial.studentDmGroups
          .map((g) => (g.directPartnerEmail || '').trim().toLowerCase())
          .filter(Boolean)
      ),
    [studentSocial.studentDmGroups]
  );

  const isLegacyStudentDm = useCallback(
    (g: QGroup) => {
      if (!g.isDirect || g.id.startsWith('sdm::')) return false;
      const partner = (resolveChatDisplayInfo(g, myEmail).partnerEmail || '').trim().toLowerCase();
      return Boolean(partner && studentDmPartnerSet.has(partner));
    },
    [myEmail, studentDmPartnerSet]
  );

  const mergedAllGroups = useMemo(
    () => [...qgroups.filter((g) => !isLegacyStudentDm(g)), ...studentSocial.studentDmGroups],
    [isLegacyStudentDm, qgroups, studentSocial.studentDmGroups]
  );

  const mergedSortedGroups = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const extraStudentDms = studentSocial.studentDmGroups.filter((g) => {
      if (filterTab === 'unread' && Number(g.unreadCount || 0) === 0) return false;
      if (filterTab === 'groups') return false;
      if (!q) return true;
      return (
        g.name.toLowerCase().includes(q) ||
        (g.directPartnerEmail || '').toLowerCase().includes(q)
      );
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

  const activeGroup = useMemo(
    () => mergedAllGroups.find((g) => g.id === selectedGroupId) || null,
    [mergedAllGroups, selectedGroupId]
  );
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
      if (isStu) {
        return { ...info, displayRoleOrMembers: 'Sinh viên • Tin nhắn 1-1' };
      }
    }
    return info;
  }, [activeGroup, myEmail, studentSocial.studentDmGroups, studentSocial.studentPeers, systemUsersList]);

  // # Kênh học tập (Lớp HS/SV tích hợp trực tiếp trong Q-Group cho cả Giảng viên & HS/SV)
  const [studyGroups, setStudyGroups] = useState<Array<StudyGroupItem & StudentStudyGroupItem>>([]);
  const [publicStudyGroups, setPublicStudyGroups] = useState<StudentStudyGroupItem[]>([]);
  const [studyChannelMessagesByGroupId, setStudyChannelMessagesByGroupId] = useState<Record<string, QGroupMessage[]>>({});
  const [selectedStudyGroupId, setSelectedStudyGroupId] = useState<string>('');
  const [openCreateStudyModal, setOpenCreateStudyModal] = useState(false);
  const [isStudyHistoryOpen, setIsStudyHistoryOpen] = useState(false);
  const [sebAttempt, setSebAttempt] = useState<SebAttemptPayload | null>(null);
  const [liveMonitorTarget, setLiveMonitorTarget] = useState<{
    id: string;
    title: string;
    tab?: 'submissions' | 'seb_warnings' | 'overview';
  } | null>(null);

  const handleStartSebAssignment = useCallback(
    async (assignmentId: string) => {
      if (!currentUser?.email) return;
      try {
        const res = await apiClient.fetch(
          `${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/start`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              student_id: currentUser.id,
              student_email: currentUser.email,
              student_name: currentUser.fullName,
            }),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data?.attempt) {
          onShowToast('warning', 'Chưa thể làm bài', data?.detail || 'Vui lòng thử lại sau.');
          return;
        }
        setSebAttempt(data.attempt as SebAttemptPayload);
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể khởi tạo phiên làm bài thi.');
      }
    },
    [currentUser, onShowToast]
  );

  const selectedGroupIdRef = useRef(selectedGroupId);
  selectedGroupIdRef.current = selectedGroupId;
  const selectedStudyGroupIdRef = useRef(selectedStudyGroupId);
  selectedStudyGroupIdRef.current = selectedStudyGroupId;
  const activeDraftRoomKeyRef = useRef<string>('');
  const qgroupsRef = useRef(qgroups);
  qgroupsRef.current = qgroups;

  const ensureStudyGroupChatChannel = useCallback(
    (sg: StudyGroupItem & StudentStudyGroupItem) => {
      if (!sg?.id || !myEmail) return;
      const existing = qgroupsRef.current.find((g) => g.id === sg.id || (sg.joinCode && g.code === sg.joinCode));
      const lecturerEm = (sg.lecturerEmail || '').trim().toLowerCase();
      const baseMembers = Array.from(
        new Set([
          ...(existing?.members || []).map((m) => String(m).trim().toLowerCase()),
          myEmail.toLowerCase(),
          ...(lecturerEm ? [lecturerEm] : []),
        ].filter(Boolean))
      );

      if (existing && baseMembers.length === (existing.members || []).length) {
        return;
      }

      if (existing) {
        // Chỉ bổ sung thành viên thiếu ở client và kéo lại từ server, tuyệt đối không POST ghi đè toàn bộ nhóm
        setQgroups((prev) =>
          prev.map((g) => (g.id === existing.id ? { ...g, members: baseMembers, isStudyChannel: true } : g))
        );
        void fetchQGroups();
        return;
      }

      const nextGroup: QGroup & { isStudyChannel?: boolean } = {
        id: sg.id,
        code: sg.joinCode || sg.id,
        name: sg.name,
        department: sg.subject || 'Kênh học tập',
        description: sg.subject || 'Kênh thảo luận lớp học tập HS/SV',
        joinPolicy: 'open',
        memberCount: sg.memberCount || baseMembers.length,
        pendingRequests: [],
        isDirect: false,
        isStudyChannel: true,
        ownerEmail: lecturerEm || myEmail,
        ownerName: sg.lecturerName || myName,
        members: baseMembers,
        messages: [],
        updatedAt: Date.now(),
      };

      setQgroups((prev) => {
        const idx = prev.findIndex((g) => g.id === nextGroup.id);
        const updated = idx >= 0 ? prev.map((g, i) => (i === idx ? nextGroup : g)) : [nextGroup, ...prev];
        return updated;
      });
      // Backend POST /documents/qgroups hiện đã hợp nhất không ghi đè & tự đồng bộ thành viên từ student-service
      void apiClient
        .fetch(`${API_BASE}/documents/qgroups`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(nextGroup),
        })
        .then(() => fetchQGroups())
        .catch(() => {});
    },
    [myEmail, myName, setQgroups, fetchQGroups]
  );

  const fetchStudyGroups = useCallback(async () => {
    if (!myEmail) return;
    try {
      if (isStudent) {
        const [myRes, pubRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/student/groups/my?student_email=${encodeURIComponent(myEmail)}`),
          apiClient.fetch(`${API_BASE}/student/groups/public?student_email=${encodeURIComponent(myEmail)}`),
        ]);
        if (myRes.ok) {
          const data = await myRes.json();
          const list = Array.isArray(data?.groups) ? data.groups : [];
          setStudyGroups(list);
          if (list.length > 0 && !selectedStudyGroupIdRef.current && !selectedGroupIdRef.current) {
            setSelectedStudyGroupId(list[0].id);
          }
        }
        if (pubRes.ok) {
          const pubData = await pubRes.json();
          setPublicStudyGroups(Array.isArray(pubData?.groups) ? pubData.groups : []);
        }
      } else {
        const res = await apiClient.fetch(
          `${API_BASE}/student/groups/lecturer?lecturer_email=${encodeURIComponent(myEmail)}`
        );
        if (res.ok) {
          const data = await res.json();
          const list = Array.isArray(data?.groups) ? data.groups : [];
          setStudyGroups(list);
          list.forEach((sg: any) => {
            if (sg?.id && !qgroupsRef.current.some((g) => g.id === sg.id)) {
              ensureStudyGroupChatChannel(sg);
            }
          });
        }
      }
    } catch {}
  }, [myEmail, isStudent, ensureStudyGroupChatChannel]);

  useEffect(() => {
    void fetchStudyGroups();
  }, [fetchStudyGroups]);

  const fetchStudyChannelMessages = useCallback(
    async (groupId: string) => {
      if (!groupId || !myEmail) return;
      try {
        const [msgRes, asgRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`),
          apiClient.fetch(
            `${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(myEmail)}`
          ),
        ]);
        const asgList = asgRes.ok ? (await asgRes.json().catch(() => ({})))?.assignments || [] : [];
        const asgMap = new Map<string, any>(asgList.map((a: any) => [String(a.id), a]));
        if (msgRes.ok) {
          const rawMsgs = (await msgRes.json().catch(() => ({})))?.messages || [];
          const mapped = rawMsgs.map((m: any) => mapRawStudyOrDmMessage(m, groupId, asgMap));
          setStudyChannelMessagesByGroupId((prev) => ({ ...prev, [groupId]: mapped }));
        }
      } catch {
        // ignore transient network errors
      }
    },
    [myEmail]
  );

  const isStudyChannelActive = Boolean(
    activeGroup &&
      !activeGroup.isDirect &&
      ((activeGroup as any).isStudyChannel || studyGroups.some((sg) => sg.id === activeGroup.id))
  );

  useEffect(() => {
    if (!isStudyChannelActive || !activeGroup?.id) return;
    void fetchStudyChannelMessages(activeGroup.id);
    const timer = window.setInterval(() => {
      void fetchStudyChannelMessages(activeGroup.id);
    }, 4500);
    return () => window.clearInterval(timer);
  }, [isStudyChannelActive, activeGroup?.id, fetchStudyChannelMessages]);

  const effectiveActiveGroup = useMemo(() => {
    if (!activeGroup || !isStudyChannelActive) return activeGroup;
    if (!Object.prototype.hasOwnProperty.call(studyChannelMessagesByGroupId, activeGroup.id)) {
      return activeGroup;
    }
    return {
      ...activeGroup,
      messages: studyChannelMessagesByGroupId[activeGroup.id] || [],
    };
  }, [activeGroup, isStudyChannelActive, studyChannelMessagesByGroupId]);

  useEffect(() => {
    const onStudyRefresh = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.group?.id) {
        setStudyGroups((prev) => [detail.group, ...prev.filter((sg) => sg.id !== detail.group.id)]);
      }
      void fetchStudyGroups();
      if (activeGroup?.id && isStudyChannelActive) {
        void fetchStudyChannelMessages(activeGroup.id);
      }
      if (detail?.group?.id && detail?.membershipStatus !== 'pending') {
        if (!isStudent) {
          ensureStudyGroupChatChannel(detail.group);
          setSelectedStudyGroupId(detail.group.id);
          setSelectedGroupId(detail.group.id);
          void fetchStudyChannelMessages(detail.group.id);
        } else {
          setSelectedStudyGroupId(detail.group.id);
          setSelectedGroupId('');
        }
        setOpenCreateStudyModal(false);
      }
    };
    window.addEventListener('quizgen:study-groups-refresh', onStudyRefresh);
    return () => window.removeEventListener('quizgen:study-groups-refresh', onStudyRefresh);
  }, [fetchStudyGroups, fetchStudyChannelMessages, activeGroup?.id, isStudyChannelActive, setSelectedGroupId, isStudent, ensureStudyGroupChatChannel]);

  useEffect(() => {
    const onOpenGroup = (ev: Event) => {
      const gid = String((ev as CustomEvent)?.detail?.groupId || '').trim();
      if (!gid) return;
      setOpenCreateStudyModal(false);
      setSelectedStudyGroupId('');
      setSelectedGroupId(gid);
      setShowMobileChat(true);
    };
    window.addEventListener('quizgen:open-group', onOpenGroup);
    return () => window.removeEventListener('quizgen:open-group', onOpenGroup);
  }, [setSelectedGroupId, setShowMobileChat]);

  const isCurrentUserMember = useMemo(() => {
    if (!activeGroup) return false;
    const cleanMyEmail = myEmail.toLowerCase().trim();
    const members = (activeGroup.members || []).map((m: string) => m.toLowerCase().trim());
    const ownerEmail = (activeGroup.ownerEmail || '').toLowerCase().trim();
    return members.includes(cleanMyEmail) || ownerEmail === cleanMyEmail;
  }, [activeGroup, myEmail]);

  const pinnedMessages = useMemo(
    () => ((effectiveActiveGroup || activeGroup)?.messages || []).filter((m) => m.isPinned && !m.isRecalled),
    [effectiveActiveGroup, activeGroup]
  );

  const handleTogglePinStudyMessage = useCallback(
    async (groupId: string, msgId: string) => {
      try {
        const res = await apiClient.fetch(
          `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(msgId)}/pin`,
          { method: 'POST' }
        );
        if (res.ok) {
          const data = await res.json().catch(() => ({}));
          const nextPinned = Boolean(data?.isPinned);
          setStudyChannelMessagesByGroupId((prev) => ({
            ...prev,
            [groupId]: (prev[groupId] || []).map((m) =>
              m.id === msgId ? { ...m, isPinned: nextPinned } : m
            ),
          }));
          onShowToast('success', nextPinned ? 'Đã ghim tin nhắn' : 'Đã bỏ ghim', nextPinned ? 'Tin nhắn đã được ghim lên đầu kênh học tập.' : 'Đã gỡ ghim tin nhắn.');
        } else {
          const err = await res.json().catch(() => ({}));
          onShowToast('error', 'Không thể ghim', err?.detail || 'Lỗi ghim tin nhắn trong kênh học tập.');
        }
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể cập nhật trạng thái ghim.');
      }
    },
    [onShowToast]
  );

  // Invitations & friends hook
  const invitations = useQGroupInvitations({
    myEmail,
    myName,
    currentUser,
    fetchQGroups,
    setSelectedGroupId,
    setShowMobileChat,
    setFilterTab,
    onShowToast,
  });

  // Huddle hook
  const huddle = useQGroupHuddle({
    myEmail,
    qgroups: mergedAllGroups,
    selectedGroupId,
    setSelectedGroupId,
    setShowMobileChat,
    chatContainerRef,
    chatEndRef,
    setFilterTab,
    activeGlobalHuddleRoomId: activeHuddleRoomId,
    onStartGlobalHuddle: onStartHuddle,
  });

  useEffect(() => {
    if (selectedGroupId.startsWith('sdm::')) {
      void studentSocial.loadDmMessages(selectedGroupId.slice(5));
    }
  }, [selectedGroupId, studentSocial.loadDmMessages]);

  // Voice recording hook
  const voice = useVoiceRecorder({
    activeGroup,
    updateGroups,
    myEmail,
    myName,
    currentUser,
    chatEndRef,
    onSendStudentDmVoice: async (partnerEmail, audioFile, durationSecs, waveform, friendlyName) => {
      const fd = new FormData();
      fd.append('file', audioFile);
      const upRes = await apiClient.fetch(`${API_BASE}/student/social/upload`, { method: 'POST', body: fd });
      const upData = await upRes.json().catch(() => ({}));
      if (!upRes.ok || !upData?.fileUrl) {
        throw new Error(upData?.detail || 'Không thể tải đoạn ghi âm lên máy chủ.');
      }
      const m = Math.floor(durationSecs / 60);
      const s = Math.floor(durationSecs % 60);
      const durStr = `${m < 10 ? '0' : ''}${m}:${s < 10 ? '0' : ''}${s}`;
      const sizeStr =
        audioFile.size > 1024 * 1024
          ? `${(audioFile.size / (1024 * 1024)).toFixed(1)} MB`
          : `${Math.max(1, Math.round(audioFile.size / 1024))} KB`;
      await studentSocial.sendStudentDmMessage(partnerEmail, `🎙️ Tin nhắn thoại (${durStr})`, undefined, {
        type: 'audio',
        id: `att-${Date.now()}`,
        name: friendlyName,
        size: upData.size || sizeStr,
        fileUrl: upData.fileUrl,
        fileType: audioFile.type || 'audio/webm',
        duration: durationSecs,
        waveform,
      });
    },
    onShowToast,
  });

  // Attachments hook
  const attachments = useQGroupAttachments({ subscriptionInfo, onShowToast });

  // Messages hook
  const messagesHook = useQGroupMessages({
    activeGroup,
    qgroups,
    myEmail,
    applyGroups,
    syncGroupsToBackend,
    textareaRef,
    setConfirmDialog,
    onShowToast,
  });

  const mergedFriendRequests = useMemo(
    () => [...invitations.friendRequests, ...studentSocial.incomingStudentReqs],
    [invitations.friendRequests, studentSocial.incomingStudentReqs]
  );

  const mergedSentFriendRequests = useMemo(
    () => [...invitations.sentFriendRequests, ...studentSocial.sentStudentReqs],
    [invitations.sentFriendRequests, studentSocial.sentStudentReqs]
  );

  // Lookup hook
  const lookup = useQGroupLookup({
    myEmail,
    isStudent,
    qgroups: mergedAllGroups,
    activeGroup,
    systemUsersList,
    sentFriendRequests: mergedSentFriendRequests,
    friendRequests: mergedFriendRequests,
    onShowToast,
  });

  // Actions hook (Create, Join, Invite, Add Member)
  const actions = useQGroupActions({
    myEmail,
    myName,
    currentUser,
    qgroups,
    activeGroup,
    applyGroups,
    syncGroupsToBackend,
    syncSingleGroupToBackend,
    onAfterCreateGroup: () => {
      setOpenCreateStudyModal(false);
      setSelectedStudyGroupId('');
    },
    setSelectedGroupId,
    setShowMobileChat,
    fetchGroupInvitations: invitations.fetchGroupInvitations,
    fetchFriendRequests: invitations.fetchFriendRequests,
    sentGroupInvitations: invitations.sentGroupInvitations,
    setSentGroupInvitations: invitations.setSentGroupInvitations,
    locallyInvitedGroupMembers: invitations.locallyInvitedGroupMembers,
    setLocallyInvitedGroupMembers: invitations.setLocallyInvitedGroupMembers,
    setSentFriendRequests: invitations.setSentFriendRequests,
    lookup,
    onShowToast,
  });

  // Management & Admin hooks
  const management = useQGroupManagement({
    myEmail,
    myName,
    qgroups,
    activeGroup,
    selectedGroupId,
    setSelectedGroupId,
    setShowMobileChat,
    setIsChannelDetailsOpen,
    applyGroups,
    syncGroupsToBackend,
    fetchQGroups,
    fetchFriendRequests: invitations.fetchFriendRequests,
    setConfirmDialog,
    onShowToast,
  });

  const adminActions = useQGroupAdminActions({
    myEmail,
    myName,
    qgroups,
    setIsChannelDetailsOpen,
    setDetailsGroup,
    applyGroups,
    syncGroupsToBackend,
    setConfirmDialog,
    onShowToast,
  });

  const handleHideGroup = useCallback(
    (groupOrId: QGroup | string) => {
      const targetGroup =
        typeof groupOrId === 'string'
          ? qgroups.find((g) => g.id === groupOrId || g.code === groupOrId)
          : groupOrId;
      const targetId = typeof groupOrId === 'string' ? groupOrId : groupOrId.id;
      const tokens = targetGroup ? getGroupHideTokens(targetGroup, myEmail) : [targetId];

      setHiddenGroupIds((prev) => {
        const next = new Set(prev);
        tokens.forEach((t) => next.add(t));
        try {
          localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...next]));
        } catch {}
        return next;
      });
      if (selectedGroupId && tokens.includes(selectedGroupId)) {
        setSelectedGroupId('');
        setShowMobileChat(false);
      }
      setMenuGroupId(null);
      onShowToast('info', 'Đã ẩn đoạn chat', 'Bạn có thể mở lại bất cứ lúc nào từ mục Cuộc trò chuyện đã ẩn ở cột trái.');
    },
    [qgroups, myEmail, selectedGroupId, onShowToast]
  );

  const handleUnhideGroup = useCallback(
    (groupId: string) => {
      const targetGroup = qgroups.find((g) => g.id === groupId || g.code === groupId);
      const tokensToRemove = new Set<string>([
        groupId,
        ...(targetGroup ? getGroupHideTokens(targetGroup, myEmail) : []),
      ]);
      setHiddenGroupIds((prev) => {
        const next = new Set(prev);
        tokensToRemove.forEach((t) => next.delete(t));
        try {
          localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...next]));
        } catch {}
        return next;
      });
      onShowToast('success', 'Đã hiện lại đoạn chat', 'Đoạn chat đã xuất hiện trở lại trong danh sách.');
    },
    [qgroups, myEmail, onShowToast]
  );

  const markGroupAsRead = useCallback(
    (groupId: string) => {
      if (!groupId || !myEmail) return;
      setQgroups((prev) => {
        let changed = false;
        const next = prev.map((g) => {
          if (!isSameQGroup(g, groupId)) return g;
          const msgs = (g.messages || []).map((m) => {
            const readBy = m.readBy || [];
            if (!readBy.some((r) => r.toLowerCase() === myEmail)) {
              changed = true;
              return { ...m, readBy: [...readBy, myEmail] };
            }
            return m;
          });
          return changed ? { ...g, messages: msgs } : g;
        });
        if (changed) {
          try {
            localStorage.setItem(
              `quizgen_qgroups_${myEmail}`,
              JSON.stringify(next.map(sanitizeGroupMetadataForStorage))
            );
          } catch {}
        }
        return changed ? next : prev;
      });
      apiClient
        .fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(groupId)}/read`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Quanta-Silent': '1' },
          body: JSON.stringify({ userEmail: myEmail }),
        })
        .catch(() => {});
    },
    [myEmail, setQgroups]
  );

  const handleOpenUserProfile = useCallback(
    (email?: string | null, name?: string | null) => {
      if (!email && !name) return;
      const targetEmail = (email || '').trim().toLowerCase();
      const friendship = targetEmail ? lookup.getFriendshipState(targetEmail) : { type: 'none' };
      openUserProfile(
        email || undefined,
        name || undefined,
        friendship.type === 'friend',
        friendship.type === 'sent_pending'
      );
    },
    [lookup, actions]
  );

  // SelectedGroupId persistence
  useEffect(() => {
    try {
      if (selectedGroupId) {
        sessionStorage.setItem('qgroup_selected_group_id', selectedGroupId);
        localStorage.setItem('qgroup_selected_group_id', selectedGroupId);
      } else {
        sessionStorage.removeItem('qgroup_selected_group_id');
        localStorage.removeItem('qgroup_selected_group_id');
      }
    } catch {}
  }, [selectedGroupId]);

  // System users fetch (Giảng viên/TBM thấy cả GV & SV; SV chỉ thấy SV)
  useEffect(() => {
    let isMounted = true;
    const roleFilter = isStudent ? 'student' : 'all';
    apiClient
      .fetch(`${API_BASE}/auth/users/search?q=&role=${roleFilter}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((list) => {
        if (!Array.isArray(list) || !isMounted) return;
        const map = new Map<string, SystemUserSummary>();
        list.forEach((u: any) => {
          if (u.email && !isExcludedAdminAccount(u.email, u.fullName, u.academicTitle, u.role)) {
            const uRole = String(u.role || '').trim().toLowerCase();
            if (isStudent && uRole !== 'student') return;
            const avt = (u.avatarUrl || u.avatar_url || '').trim();
            if (avt) saveUserAvatarSync(u.email, avt);
            map.set(u.email.toLowerCase(), {
              email: u.email,
              fullName: u.fullName || u.email.split('@')[0],
              academicTitle: u.academicTitle || (uRole === 'student' ? 'Sinh viên' : 'ThS.'),
              department: u.department || (uRole === 'student' ? 'Sinh viên UTH' : 'Khoa Công nghệ Thông tin'),
              role: u.role || (isStudent ? 'student' : 'lecturer'),
              avatarUrl: avt || undefined,
            });
          }
        });
        setSystemUsersList(Array.from(map.values()));
      })
      .catch(() => {});
    return () => {
      isMounted = false;
    };
  }, [isStudent]);

  // Event-driven Slack/Discord WebSocket sync + lightweight disconnected fallback
  useEffect(() => {
    void fetchQGroups();
    void invitations.fetchGroupInvitations();
    void invitations.fetchFriendRequests();
    void huddle.fetchActiveHuddles();

    let lastSyncAt = Date.now();
    let groupTimer: number | null = null;
    let inviteTimer: number | null = null;
    let friendTimer: number | null = null;

    const scheduleGroupsSync = () => {
      if (groupTimer !== null) window.clearTimeout(groupTimer);
      groupTimer = window.setTimeout(() => {
        groupTimer = null;
        lastSyncAt = Date.now();
        void fetchQGroups();
      }, 150);
    };

    const scheduleInviteSync = () => {
      if (inviteTimer !== null) window.clearTimeout(inviteTimer);
      inviteTimer = window.setTimeout(() => {
        inviteTimer = null;
        void invitations.fetchGroupInvitations();
        void fetchQGroups();
      }, 150);
    };

    const scheduleFriendSync = () => {
      if (friendTimer !== null) window.clearTimeout(friendTimer);
      friendTimer = window.setTimeout(() => {
        friendTimer = null;
        void invitations.fetchFriendRequests();
        void fetchQGroups();
      }, 150);
    };

    const handleSync = () => {
      scheduleGroupsSync();
      void invitations.fetchGroupInvitations();
      void invitations.fetchFriendRequests();
    };

    const handleRealtimeEvent = (evt: RealtimeEvent) => {
      if (!evt?.type) return;
      if (evt.type === 'connected') {
        if (evt.payload?.rooms) {
          huddle.applyActiveHuddleRooms(evt.payload.rooms);
        }
        return;
      }
      if (evt.type === 'huddle.updated') {
        if (evt.payload?.rooms) {
          huddle.applyActiveHuddleRooms(evt.payload.rooms);
        } else {
          void huddle.fetchActiveHuddles();
        }
        return;
      }
      if (evt.type === 'qgroup.message' || evt.type === 'qgroup.read') {
        scheduleGroupsSync();
      } else if (evt.type === 'qgroup.updated') {
        scheduleGroupsSync();
        void fetchStudyGroups();
        const evtGid = String(evt.payload?.groupId || '').trim();
        if (evtGid && evtGid === activeGroup?.id && isStudyChannelActive) {
          void fetchStudyChannelMessages(evtGid);
        } else if (activeGroup?.id && isStudyChannelActive) {
          void fetchStudyChannelMessages(activeGroup.id);
        }
      } else if (evt.type === 'invitation.updated') {
        scheduleInviteSync();
      } else if (evt.type === 'friend_request.updated') {
        scheduleFriendSync();
      }
    };

    const handleVisibility = () => {
      if (document.visibilityState === 'visible' && Date.now() - lastSyncAt > 10000) {
        lastSyncAt = Date.now();
        void fetchQGroups();
        void invitations.fetchGroupInvitations();
        void invitations.fetchFriendRequests();
        void huddle.fetchActiveHuddles();
      }
    };

    realtimeClient.connect(myEmail, apiClient.getAccessToken());
    const unsubRealtime = realtimeClient.subscribe(handleRealtimeEvent);
    window.addEventListener('quanta:qgroup-sync', handleSync);
    document.addEventListener('visibilitychange', handleVisibility);

    // Fallback poll ONLY when WebSocket is disconnected and tab is visible
    const iv = setInterval(() => {
      if (realtimeClient.isConnected() || document.visibilityState !== 'visible') return;
      lastSyncAt = Date.now();
      void fetchQGroups();
      void invitations.fetchGroupInvitations();
      void invitations.fetchFriendRequests();
      void huddle.fetchActiveHuddles();
    }, 30000);

    return () => {
      unsubRealtime();
      window.removeEventListener('quanta:qgroup-sync', handleSync);
      document.removeEventListener('visibilitychange', handleVisibility);
      if (groupTimer !== null) window.clearTimeout(groupTimer);
      if (inviteTimer !== null) window.clearTimeout(inviteTimer);
      if (friendTimer !== null) window.clearTimeout(friendTimer);
      clearInterval(iv);
    };
  }, [
    myEmail,
    fetchQGroups,
    invitations.fetchGroupInvitations,
    invitations.fetchFriendRequests,
    huddle.applyActiveHuddleRooms,
    huddle.fetchActiveHuddles,
  ]);

  // Viewport resize listener for mobile keyboard
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const updateViewportOffset = () => {
      if (window.visualViewport) {
        const offset = Math.max(0, window.innerHeight - (window.visualViewport.height + window.visualViewport.offsetTop));
        setViewportBottomOffset(offset);
      }
    };
    window.visualViewport?.addEventListener('resize', updateViewportOffset);
    window.visualViewport?.addEventListener('scroll', updateViewportOffset);
    return () => {
      window.visualViewport?.removeEventListener('resize', updateViewportOffset);
      window.visualViewport?.removeEventListener('scroll', updateViewportOffset);
    };
  }, []);

  // Scroll to bottom on group switch
  useLayoutEffect(() => {
    if (selectedGroupId && prevGroupIdRef.current !== selectedGroupId) {
      prevGroupIdRef.current = selectedGroupId;
      isUserNearBottomRef.current = true;
      if (chatContainerRef.current) chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
      markGroupAsRead(selectedGroupId);
    }
  }, [selectedGroupId, markGroupAsRead]);

  // Draft restore/save (reset sạch trước khi khôi phục để không rò nội dung/file/reply khi đổi phòng nhanh)
  useEffect(() => {
    setChatInput('');
    attachments.setSelectedAttachments([]);
    messagesHook.setReplyingToMessage(null);
    if (!selectedGroupId) {
      activeDraftRoomKeyRef.current = '';
      return;
    }
    const key = `quizgen_draft_${myEmail}_${selectedGroupId}`;
    activeDraftRoomKeyRef.current = key;
    try {
      const saved = sessionStorage.getItem(key);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed.text) setChatInput(parsed.text);
        if (Array.isArray(parsed.attachments)) {
          const validSavedAtts = parsed.attachments.filter(
            (a: any) => a?.fileUrl && !String(a.fileUrl).startsWith('blob:')
          );
          if (validSavedAtts.length > 0) attachments.setSelectedAttachments(validSavedAtts);
        }
      }
    } catch {}
  }, [selectedGroupId, myEmail]);

  useEffect(() => {
    if (!selectedGroupId) return;
    const key = `quizgen_draft_${myEmail}_${selectedGroupId}`;
    if (activeDraftRoomKeyRef.current !== key) return;
    try {
      const persistableAtts = attachments.selectedAttachments
        .filter((a) => a.fileUrl && !a.fileUrl.startsWith('blob:'))
        .map(({ rawFile: _rf, localPreviewUrl: _lp, rawBytes: _rb, ...rest }) => rest);
      if (chatInput || persistableAtts.length > 0) {
        sessionStorage.setItem(key, JSON.stringify({ text: chatInput, attachments: persistableAtts }));
      } else {
        sessionStorage.removeItem(key);
      }
    } catch {}
  }, [selectedGroupId, myEmail, chatInput, attachments.selectedAttachments]);

  // Connected friends & full system colleague directory for search/suggestions
  const connectedFriends = useMemo(() => {
    const map = new Map<string, { email: string; name: string; title?: string; dept?: string }>();
    qgroups.forEach((g) => {
      if (!g.isDirect) return;
      const info = resolveChatDisplayInfo(g, myEmail);
      const partnerEmail = (info.partnerEmail || '').trim().toLowerCase();
      if (partnerEmail && partnerEmail !== myEmail.toLowerCase() && !isExcludedAdminAccount(partnerEmail, info.displayName)) {
        map.set(partnerEmail, { email: partnerEmail, name: info.displayName, title: 'Giảng viên', dept: g.department || 'Khoa CNTT' });
      }
    });
    return Array.from(map.values());
  }, [qgroups, myEmail]);

  const allColleagueDirectory = useMemo(() => {
    const map = new Map<string, { email: string; name: string; title?: string; dept?: string }>();
    connectedFriends.forEach((f) => {
      map.set(f.email.toLowerCase(), f);
    });
    studentSocial.studentPeers.forEach((sp) => {
      const em = (sp.email || '').trim().toLowerCase();
      if (!em || em === myEmail.toLowerCase() || isExcludedAdminAccount(em, sp.name, sp.title, sp.role)) return;
      if (!map.has(em)) {
        map.set(em, {
          email: em,
          name: sp.name || em.split('@')[0],
          title: sp.title || 'Sinh viên',
          dept: sp.dept || 'Lớp học tập',
        });
      }
    });
    systemUsersList.forEach((u) => {
      const em = (u.email || '').trim().toLowerCase();
      if (!em || em === myEmail.toLowerCase() || isExcludedAdminAccount(em, u.fullName, u.academicTitle, u.role)) return;
      if (!map.has(em)) {
        map.set(em, {
          email: em,
          name: u.fullName || em.split('@')[0],
          title: u.academicTitle || (String(u.role || '').toLowerCase() === 'student' ? 'Sinh viên' : 'Giảng viên'),
          dept: u.department || 'Khoa CNTT',
        });
      }
    });
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [connectedFriends, studentSocial.studentPeers, systemUsersList, myEmail]);

  const filterColleagues = useCallback(
    (
      sourceList: { email: string; name: string; title?: string; dept?: string }[],
      qRaw: string,
      excludeEmails?: Set<string>
    ) => {
      const normalizeText = (s: string) =>
        s
          .normalize('NFD')
          .replace(/[\u0300-\u036f]/g, '')
          .replace(/đ/g, 'd')
          .replace(/Đ/g, 'd')
          .toLowerCase()
          .trim();

      const cleanQ = qRaw.trim().toLowerCase().replace(/^@/, '');
      const normQ = normalizeText(cleanQ);
      const tokens = normQ.split(/\s+/).filter(Boolean);

      const candidates = sourceList.filter((f) => {
        if (excludeEmails?.has(f.email.toLowerCase())) return false;
        if (tokens.length === 0) return true;
        const haystack = normalizeText(`${f.name} ${f.email} ${f.dept || ''} ${f.title || ''}`);
        return tokens.every((tok) => haystack.includes(tok));
      });

      if (tokens.length === 0) return candidates;

      const scoreMatch = (f: { email: string; name: string }) => {
        const nameWords = normalizeText(f.name).split(/\s+/).filter(Boolean);
        const lastWord = nameWords[nameWords.length - 1] || '';
        let score = 0;
        if (tokens.some((t) => lastWord === t)) score += 100;
        else if (tokens.some((t) => nameWords.includes(t))) score += 70;
        else if (tokens.some((t) => nameWords.some((w) => w.startsWith(t)))) score += 40;
        if (f.email.toLowerCase().startsWith(cleanQ)) score += 30;
        return score;
      };

      return [...candidates].sort((a, b) => {
        const diff = scoreMatch(b) - scoreMatch(a);
        return diff !== 0 ? diff : a.name.localeCompare(b.name);
      });
    },
    []
  );

  const filteredFriends = useMemo(
    () => filterColleagues(connectedFriends, lookup.directAddMemberEmail),
    [filterColleagues, connectedFriends, lookup.directAddMemberEmail]
  );
  const filteredColleaguesForFriend = useMemo(
    () => filterColleagues(allColleagueDirectory, lookup.friendEmailInput),
    [filterColleagues, allColleagueDirectory, lookup.friendEmailInput]
  );
  const filteredColleaguesForNewGroup = useMemo(
    () =>
      filterColleagues(
        allColleagueDirectory,
        lookup.createGroupMemberInput,
        new Set(lookup.createGroupSelectedMembers.map((m) => m.email.toLowerCase()))
      ),
    [filterColleagues, allColleagueDirectory, lookup.createGroupMemberInput, lookup.createGroupSelectedMembers]
  );
  const suggestedFriendsDropdown = useMemo(
    () => (lookup.friendEmailInput.trim() ? filteredColleaguesForFriend.slice(0, 8) : []),
    [lookup.friendEmailInput, filteredColleaguesForFriend]
  );
  const suggestedDirectAddDropdown = useMemo(() => (lookup.directAddMemberEmail.trim() ? filteredFriends.slice(0, 6) : []), [lookup.directAddMemberEmail, filteredFriends]);
  const suggestedCreateGroupDropdown = useMemo(() => (lookup.createGroupMemberInput.trim() ? filteredColleaguesForNewGroup.slice(0, 6) : []), [lookup.createGroupMemberInput, filteredColleaguesForNewGroup]);

  const mentionCandidates = useMemo(() => {
    if (!activeGroup || activeGroup.isDirect) return [];
    const list = [{ id: 'all', tag: 'all', role: 'Thông báo cho tất cả thành viên (@all)' }];
    (activeGroup.members || []).forEach((email) => {
      const isOwner = email.toLowerCase() === (activeGroup.ownerEmail || '').toLowerCase();
      list.push({
        id: email,
        tag: isOwner && activeGroup.ownerName ? activeGroup.ownerName : email.split('@')[0],
        role: isOwner ? 'Trưởng nhóm' : email.toLowerCase() === myEmail.toLowerCase() ? 'Bạn' : 'Thành viên',
      });
    });
    if (!mentionSearch) return list;
    const q = mentionSearch.toLowerCase();
    return list.filter((c) => c.tag.toLowerCase().includes(q) || c.id.toLowerCase().includes(q));
  }, [activeGroup, myEmail, mentionSearch]);

  const activeHuddleForCurrentChat = useMemo(() => {
    if (!activeGroup) return null;
    const canonical = getCanonicalHuddleRoomId(activeGroup);
    return huddle.activeHuddleRooms[canonical] || (activeGroup.id && huddle.activeHuddleRooms[activeGroup.id.toLowerCase()]) || null;
  }, [activeGroup, huddle.activeHuddleRooms]);

  const activeHuddleRoomIds = useMemo(() => new Set(Object.keys(huddle.activeHuddleRooms)), [huddle.activeHuddleRooms]);
  const totalInvitations = mergedFriendRequests.length + invitations.groupInvitations.length;

  const isStudentTargetEmail = useCallback(
    (email: string) => {
      const clean = email.trim().toLowerCase();
      if (!clean) return false;
      if (studentSocial.studentDmGroups.some((g) => g.directPartnerEmail?.toLowerCase() === clean)) return true;
      if (studentSocial.studentPeers.some((p) => p.email.toLowerCase() === clean && p.role === 'student')) return true;
      const sysU = systemUsersList.find((u) => u.email.toLowerCase() === clean);
      if (sysU && String(sysU.role || '').toLowerCase() === 'student') return true;
      if (
        lookup.friendLookedUpUser?.email?.toLowerCase() === clean &&
        String(lookup.friendLookedUpUser?.role || '').toLowerCase() === 'student'
      ) {
        return true;
      }
      return false;
    },
    [lookup.friendLookedUpUser, studentSocial.studentDmGroups, studentSocial.studentPeers, systemUsersList]
  );

  const handleSend = () => {
    if ((!chatInput.trim() && attachments.selectedAttachments.length === 0) || !activeGroup) return;
    const dmPartner = (activeGroup.directPartnerEmail || activeInfo?.partnerEmail || '').trim().toLowerCase();
    if (
      dmPartner &&
      (activeGroup.id.startsWith('sdm::') || (activeGroup.isDirect && isStudentTargetEmail(dmPartner)))
    ) {
      const partner = dmPartner;
      const textVal = chatInput.trim();
      const replyVal = messagesHook.replyingToMessage
        ? { id: messagesHook.replyingToMessage.id, senderName: messagesHook.replyingToMessage.senderName, text: (messagesHook.replyingToMessage.text || '').slice(0, 80) }
        : undefined;
      if (textVal) {
        void studentSocial.sendStudentDmMessage(partner, textVal, replyVal);
      }
      if (attachments.selectedAttachments.length > 0) {
        attachments.selectedAttachments.forEach((att, idx) => {
          void (async () => {
            const rawF = (att as any).rawFile as File | undefined;
            if (rawF) {
              const fd = new FormData();
              fd.append('file', rawF);
              const upRes = await apiClient.fetch(`${API_BASE}/student/social/upload`, { method: 'POST', body: fd });
              const upData = await upRes.json().catch(() => ({}));
              if (upRes.ok && upData?.fileUrl) {
                const isVoiceAudio = att.type === 'audio' && !/^voice_\d+\./i.test(att.name || '');
                await studentSocial.sendStudentDmMessage(
                  partner,
                  '',
                  !textVal && idx === 0 ? replyVal : undefined,
                  {
                    type: att.type,
                    id: att.id,
                    name: isVoiceAudio ? att.name : upData.name || att.name,
                    size: att.size,
                    fileUrl: upData.fileUrl,
                    fileType: att.fileType,
                  }
                );
              }
            } else if (att.fileUrl) {
              await studentSocial.sendStudentDmMessage(partner, '', !textVal && idx === 0 ? replyVal : undefined, {
                type: att.type,
                id: att.id,
                name: att.name,
                size: att.size,
                fileUrl: att.fileUrl,
                fileType: att.fileType,
              });
            }
          })();
        });
      }
      setChatInput('');
      attachments.setSelectedAttachments([]);
      messagesHook.setReplyingToMessage(null);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
      return;
    }
    if (!activeGroup.isDirect && !isCurrentUserMember) {
      onShowToast('warning', 'Không thể gửi tin', 'Thầy/Cô không còn là thành viên của kênh này.');
      return;
    }
    const now = Date.now();
    const pendingItems: Array<{ msg: QGroupMessage; rawFile?: File }> = [];
    const timeStr = new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const replyPayload = messagesHook.replyingToMessage
      ? { id: messagesHook.replyingToMessage.id, senderName: messagesHook.replyingToMessage.senderName, text: (messagesHook.replyingToMessage.text || 'Tệp đính kèm').slice(0, 80) }
      : undefined;

    const groupId = activeGroup.id;
    if (chatInput.trim()) {
      pendingItems.push({
        msg: {
          id: `msg-${now}`,
          groupId,
          roomId: groupId,
          senderEmail: myEmail,
          senderName: myName,
          senderTitle: currentUser?.academicTitle || 'GV',
          senderAvatarUrl: currentUser?.avatarUrl || '',
          avatarColor: 'bg-slate-700',
          text: chatInput.trim(),
          replyTo: replyPayload,
          timestamp: timeStr,
          createdAt: new Date(now).toISOString(),
          readBy: [myEmail],
          deliveryStatus: 'sending',
          _clientSentAt: now,
        },
      });
    }
    attachments.selectedAttachments.forEach((att, idx) => {
      const { rawFile, rawBytes: _rb, ...cleanAtt } = att as any;
      const hasRawUpload = Boolean(rawFile);
      pendingItems.push({
        rawFile,
        msg: {
          id: `msg-${now + (chatInput.trim() ? idx + 1 : idx)}`,
          groupId,
          roomId: groupId,
          senderEmail: myEmail,
          senderName: myName,
          senderTitle: currentUser?.academicTitle || 'GV',
          senderAvatarUrl: currentUser?.avatarUrl || '',
          avatarColor: 'bg-slate-700',
          text: '',
          attachment: cleanAtt,
          attachments: [cleanAtt],
          replyTo: !chatInput.trim() && idx === 0 ? replyPayload : undefined,
          timestamp: timeStr,
          createdAt: new Date(now).toISOString(),
          readBy: [myEmail],
          deliveryStatus: hasRawUpload ? 'uploading' : 'sending',
          uploadProgress: hasRawUpload ? 0 : undefined,
          _clientSentAt: now,
        },
      });
    });

    const targetId = activeGroup.id;
    updateGroups((prev) => {
      let next = prev;
      for (const item of pendingItems) {
        next = upsertMessageInGroups(next, groupId, item.msg, now);
      }
      return next;
    });
    setChatInput('');
    attachments.setSelectedAttachments([]);
    messagesHook.setReplyingToMessage(null);
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);

    pendingItems.forEach((item) => {
      if (isStudyChannelActive) {
        void (async () => {
          try {
            const res = await apiClient.fetch(
              `${API_BASE}/student/groups/${encodeURIComponent(targetId)}/messages`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                  text: item.msg.text || '',
                  sender_name: myName,
                  sender_title: currentUser?.academicTitle || 'Giảng viên',
                  sender_avatar_url: currentUser?.avatarUrl || '',
                  attachment: item.msg.attachment || null,
                  reply_to: item.msg.replyTo || null,
                }),
              }
            );
            if (res.ok) {
              await fetchStudyChannelMessages(targetId);
            }
          } catch {}
        })();
        return;
      }
      void deliverOptimisticQGroupMessage({
        targetGroupId: targetId,
        msg: item.msg,
        rawFile: item.rawFile,
        updateGroups,
        onShowToast,
      });
    });
  };

  const handleRetryMessage = useCallback(
    (failedMsg: QGroupMessage) => {
      if (!activeGroup) return;
      const targetId = activeGroup.id;
      const rawFile = getPendingRawFile(failedMsg.id);
      const resetMsg: QGroupMessage = {
        ...failedMsg,
        groupId: targetId,
        roomId: targetId,
        deliveryStatus: rawFile ? 'uploading' : 'sending',
        uploadProgress: rawFile ? 0 : undefined,
        uploadStage: undefined,
        deliveryError: undefined,
        _clientSentAt: Date.now(),
      };
      updateGroups((prev) => upsertMessageInGroups(prev, activeGroup.id, resetMsg));
      void deliverOptimisticQGroupMessage({
        targetGroupId: targetId,
        msg: resetMsg,
        rawFile,
        updateGroups,
        onShowToast,
      });
    },
    [activeGroup, updateGroups, onShowToast]
  );

  return (
    <div className="flex-1 flex h-full overflow-hidden bg-[#f7f9fb] select-none" onClick={() => setMenuGroupId(null)}>
      <div className={`md:w-72 lg:w-80 ${showMobileChat ? 'hidden md:flex' : 'flex w-full'} border-r border-slate-200 flex-col shrink-0 h-full`}>
        <ChannelSidebar
          sortedGroups={mergedSortedGroups}
          selectedGroupId={selectedGroupId}
          myEmail={myEmail}
          activeHuddleRoomIds={activeHuddleRoomIds}
          menuGroupId={menuGroupId}
          filterTab={filterTab}
          setFilterTab={setFilterTab}
          searchQuery={searchQuery}
          setSearchQuery={setSearchQuery}
          totalInvitations={totalInvitations}
          friendRequests={mergedFriendRequests}
          sentFriendRequests={mergedSentFriendRequests}
          acceptedFriendRequests={invitations.acceptedFriendRequests}
          groupInvitations={invitations.groupInvitations}
          onAcceptFriend={(req) =>
            (req as any)._isStudentSocial
              ? void studentSocial.respondStudentFriendRequest(req, 'accept')
              : void invitations.handleAcceptFriendRequest(req)
          }
          onRejectFriend={(req) =>
            (req as any)._isStudentSocial
              ? void studentSocial.respondStudentFriendRequest(req, 'reject')
              : void invitations.handleRejectFriendRequest(req)
          }
          onCancelFriend={(reqId) =>
            mergedSentFriendRequests.some((r) => r.id === reqId && (r as any)._isStudentSocial)
              ? void studentSocial.cancelStudentFriendRequest(reqId)
              : void invitations.handleCancelFriendRequest(reqId)
          }
          onOpenAcceptedChat={(partnerEmail) => {
            const cleanPartner = partnerEmail.trim().toLowerCase();
            const dm = mergedAllGroups.find((g) => {
              if (!g.isDirect || g.isUnfriended) return false;
              const info = resolveChatDisplayInfo(g, myEmail);
              return (info.partnerEmail || '').trim().toLowerCase() === cleanPartner;
            });
            if (dm) {
              setFilterTab('all');
              setOpenCreateStudyModal(false);
              setSelectedStudyGroupId('');
              setSelectedGroupId(dm.id);
              setShowMobileChat(true);
              markGroupAsRead(dm.id);
            }
          }}
          onAcceptGroup={invitations.handleAcceptGroupInv}
          onRejectGroup={invitations.handleRejectGroupInv}
          onOpenAddFriend={() => lookup.setIsAddFriendOpen(true)}
          onOpenCreateGroup={() => { setOpenCreateStudyModal(false); setSelectedStudyGroupId(''); setGroupModalTab('create'); actions.setIsCreateGroupOpen(true); }}
          onSelectGroup={(groupId) => { setOpenCreateStudyModal(false); setSelectedStudyGroupId(''); setSelectedGroupId(groupId); setShowMobileChat(true); markGroupAsRead(groupId); setMenuGroupId(null); }}
          studyGroups={studyGroups}
          selectedStudyGroupId={selectedStudyGroupId}
          isStudent={isStudent}
          onSelectStudyGroup={(sgId) => {
            setOpenCreateStudyModal(false);
            if (!isStudent) {
              const targetSg = studyGroups.find((sg) => sg.id === sgId);
              if (targetSg && !qgroups.some((g) => g.id === sgId)) {
                ensureStudyGroupChatChannel(targetSg);
              }
              setSelectedStudyGroupId(sgId);
              setSelectedGroupId(sgId);
            } else {
              setSelectedGroupId('');
              setSelectedStudyGroupId(sgId);
            }
            setShowMobileChat(true);
            markGroupAsRead(sgId);
            setMenuGroupId(null);
          }}
          onOpenCreateStudyGroup={() => {
            setSelectedGroupId('');
            setOpenCreateStudyModal(true);
            setShowMobileChat(true);
          }}
          onToggleMenu={(groupId, e) => { e.stopPropagation(); setMenuGroupId((p) => (p === groupId ? null : groupId)); }}
          onViewProfile={(g) => { const info = resolveChatDisplayInfo(g, myEmail); handleOpenUserProfile(info.partnerEmail, info.displayName); setMenuGroupId(null); }}
          onViewDetails={(g) => { setDetailsGroup(g); setChannelDetailsTab('about'); setIsChannelDetailsOpen(true); setMenuGroupId(null); }}
          onMute={adminActions.handleToggleMute}
          onTogglePin={(g) => { messagesHook.handleTogglePinConversation(g); setMenuGroupId(null); }}
          onDeleteChat={(g) => handleHideGroup(g)}
          hiddenGroupIds={hiddenGroupIds}
          onUnhideGroup={handleUnhideGroup}
          onUnfriend={(g) => {
            const info = resolveChatDisplayInfo(g, myEmail);
            if (!info.partnerEmail) return;
            if (g.id.startsWith('sdm::')) void studentSocial.unfriendStudent(info.partnerEmail, info.displayName);
            else management.handleUnfriend(info.partnerEmail, info.displayName);
          }}
          onLeaveGroup={management.handleLeaveGroup}
          onTransferOwner={management.handleOpenTransferOwnership}
          onDisbandGroup={management.handleDisbandGroup}
          onCopyCode={(code) => { void navigator.clipboard.writeText(code).catch(() => {}); onShowToast('info', 'Đã sao chép mã phòng', code); setMenuGroupId(null); }}
        />
      </div>

      <div className={`flex-1 flex-col h-full overflow-hidden bg-white ${showMobileChat ? 'flex' : 'hidden md:flex'}`}>
        {(openCreateStudyModal || (Boolean(selectedStudyGroupId) && !selectedGroupId)) ? (
          isStudent ? (
            <StudentStudyGroupWorkspace
              currentUser={currentUser!}
              selectedGroup={studyGroups.find((sg) => sg.id === selectedStudyGroupId) || null}
              publicGroups={publicStudyGroups}
              openJoinModal={openCreateStudyModal}
              onCloseJoinModal={() => setOpenCreateStudyModal(false)}
              onGroupsUpdated={fetchStudyGroups}
              onSelectGroupId={(gid) => {
                setSelectedGroupId('');
                setSelectedStudyGroupId(gid);
              }}
              onShowToast={onShowToast}
            />
          ) : (
            <div className="flex-1 flex flex-col h-full overflow-hidden">
              <LecturerStudyGroupsScreen
                currentUser={currentUser!}
                embeddedGroupId={selectedStudyGroupId || studyGroups[0]?.id || '__new__'}
                externalOpenCreate={openCreateStudyModal}
                onExternalCreateClose={() => {
                  setOpenCreateStudyModal(false);
                  void fetchStudyGroups();
                }}
                onGroupsLoaded={(list) => setStudyGroups(list as any)}
                onShowToast={onShowToast}
              />
            </div>
          )
        ) : activeGroup && activeInfo ? (
          <>
            <ChatHeader
              activeGroup={activeGroup}
              activeInfo={activeInfo}
              myEmail={myEmail}
              isStarred={isStarred}
              isHuddleActive={Boolean(activeHuddleForCurrentChat && activeHuddleForCurrentChat.count > 0)}
              activeHuddleCount={activeHuddleForCurrentChat ? activeHuddleForCurrentChat.count : 0}
              onToggleStarred={() => { setIsStarred(!isStarred); onShowToast('info', isStarred ? 'Bỏ đánh dấu sao' : 'Đã đánh dấu sao', activeGroup.name); }}
              onBackToMobileList={() => { setShowMobileChat(false); setSelectedGroupId(''); }}
              onOpenMobileMenu={onOpenMobileMenu}
              onOpenProfile={handleOpenUserProfile}
              onOpenDetails={(g, tab) => { setDetailsGroup(g); if (tab) setChannelDetailsTab(tab); setIsChannelDetailsOpen(true); }}
              onOpenDirectAddMember={() => { lookup.setDirectAddMemberEmail(''); lookup.setLookedUpUser(null); lookup.setLookupStatus('idle'); actions.setIsDirectAddMemberOpen(true); }}
              onOpenHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
              onToggleMute={adminActions.handleToggleMute}
              onTogglePinConversation={messagesHook.handleTogglePinConversation}
              onOpenCanvas={() => onShowToast('info', 'Bảng ghi nhớ Canvas', 'Mở không gian làm việc ghi nhớ')}
              onOpenSummarize={() => setIsSummarizeModalOpen(true)}
              onOpenSharedMedia={() => setIsSharedMediaOpen(true)}
              onOpenChannelSettings={() => setIsChannelSettingsOpen(true)}
              onOpenTransferOwnership={management.handleOpenTransferOwnership}
              onDeleteChat={(g) => handleHideGroup(g)}
              onHideChat={(g) => handleHideGroup(g)}
              onUnfriend={(em, nm) => {
                if (activeGroup.id.startsWith('sdm::')) void studentSocial.unfriendStudent(em, nm);
                else management.handleUnfriend(em, nm);
              }}
              onDisbandGroup={management.handleDisbandGroup}
              onLeaveGroup={management.handleLeaveGroup}
              onOpenStudyHistory={
                selectedStudyGroupId || studyGroups.some((sg) => sg.id === activeGroup.id)
                  ? () => setIsStudyHistoryOpen(true)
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
                    : huddle.isHuddleOpen && huddle.targetSession?.roomId === activeHuddleForCurrentChat.roomId)
              )}
              onJoinHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
            />
            <PinnedMessagesBar
              pinnedMessages={pinnedMessages}
              activePinnedIdx={messagesHook.activePinnedIdx}
              onNextPinned={() => messagesHook.setActivePinnedIdx((p) => (p + 1) % pinnedMessages.length)}
              onUnpin={(msgId) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'pin', msgId);
                  return;
                }
                if (isStudyChannelActive) {
                  void handleTogglePinStudyMessage(activeGroup.id, msgId);
                  return;
                }
                void messagesHook.handleTogglePinMessage(msgId);
              }}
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
              handleRespondJoinRequest={adminActions.handleRespondJoinRequest}
              highlightedMsgId={messagesHook.highlightedMsgId}
              editingMessageId={messagesHook.editingMessageId}
              editText={messagesHook.editText}
              setEditText={messagesHook.setEditText}
              setEditingMessageId={messagesHook.setEditingMessageId}
              handleSaveEditMessage={(msgId) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'edit', msgId, messagesHook.editText);
                  messagesHook.setEditingMessageId(null);
                  return;
                }
                void messagesHook.handleSaveEditMessage(msgId);
              }}
              handleJumpToMessage={messagesHook.handleJumpToMessage}
              handleOpenUserProfile={handleOpenUserProfile}
              handleStartReply={messagesHook.handleStartReply}
              handleStartEditMessage={messagesHook.handleStartEditMessage}
              handleTogglePinMessage={(msgId) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'pin', msgId);
                  return;
                }
                if (isStudyChannelActive) {
                  void handleTogglePinStudyMessage(activeGroup.id, msgId);
                  return;
                }
                void messagesHook.handleTogglePinMessage(msgId);
              }}
              handleRecallMessage={(msgId) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'delete', msgId);
                  return;
                }
                messagesHook.handleRecallMessage(msgId);
              }}
              handleDeleteMessage={(msgId) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'delete', msgId);
                  return;
                }
                messagesHook.handleDeleteMessage(msgId);
              }}
              handleToggleReaction={(msgId, emoji) => {
                if (activeGroup.id.startsWith('sdm::') && activeGroup.directPartnerEmail) {
                  void studentSocial.mutateStudentDmMessage(activeGroup.directPartnerEmail, 'react', msgId, emoji);
                  return;
                }
                void messagesHook.handleToggleReaction(msgId, emoji);
              }}
              handleRetryMessage={handleRetryMessage}
              setPreviewMediaUrl={setPreviewMediaUrl}
              setPreviewFile={setPreviewFile}
              isStudent={isStudent}
              onStartStudyAssignment={handleStartSebAssignment}
              onOpenStudyMonitor={(id, title, tab) => setLiveMonitorTarget({ id, title, tab })}
              onOpenStudyHistory={() => setIsStudyHistoryOpen(true)}
              onNavigate={onNavigate}
              onShowToast={onShowToast}
            />
            <div className="p-3 sm:px-4 sm:py-3 border-t border-slate-200 bg-white space-y-2" style={{ paddingBottom: viewportBottomOffset > 0 ? `${Math.max(12, viewportBottomOffset + 8)}px` : undefined }}>
              <ChatComposer
                key={activeGroup.id}
                isMemberOfChannel={Boolean(activeGroup.isDirect || isCurrentUserMember)}
                isDirectChat={Boolean(activeGroup.isDirect)}
                replyingToMessage={messagesHook.replyingToMessage}
                onCancelReply={() => messagesHook.setReplyingToMessage(null)}
                onJumpToReplyingMessage={messagesHook.handleJumpToMessage}
                selectedAttachments={attachments.selectedAttachments}
                selectedAttachment={attachments.selectedAttachment}
                onRemoveAttachment={(idx) => attachments.setSelectedAttachments((p) => p.filter((_, i) => i !== idx))}
                onClearAttachment={() => attachments.setSelectedAttachments([])}
                chatInput={chatInput}
                onChatInputChange={(val) => {
                  setChatInput(val);
                  if (activeGroup.isDirect) { setIsMentionOpen(false); setMentionSearch(null); return; }
                  const atMatch = val.slice(0, textareaRef.current?.selectionStart || val.length).match(/@([a-zA-Z0-9_\.\u00C0-\u1EF9]*)$/);
                  if (atMatch) { setMentionSearch(atMatch[1]); setIsMentionOpen(true); } else { setIsMentionOpen(false); setMentionSearch(null); }
                }}
                isMentionOpen={isMentionOpen}
                mentionCandidates={mentionCandidates}
                onSelectMentionCandidate={(c) => { setChatInput((p) => `${p}@${c.tag} `); setIsMentionOpen(false); setMentionSearch(null); }}
                onCloseMention={() => { setIsMentionOpen(false); setMentionSearch(null); }}
                onSend={handleSend}
                onComposerPaste={attachments.handleComposerPaste}
                placeholder={activeGroup.isDirect ? `Nhắn tin tới ${activeInfo?.displayName || activeGroup.name}...` : `Nhắn tin trong #${activeGroup.name}...`}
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
                onOpenTextbookModal={() => setIsTextbookModalOpen(true)}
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

      {/* Modals */}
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
          onDeleteChat={() => { setIsChannelDetailsOpen(false); handleHideGroup(liveDetailsGroup); }}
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
                email: cleanTarget,
                fullName: nm || cleanTarget.split('@')[0],
                role: 'student',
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
              return {
                email: partnerEmail,
                name: info.displayName,
                title: 'Giảng viên',
                dept: g.department || 'Khoa Công nghệ Thông tin',
                avatarUrl: info.avatarUrl,
              };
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
          onClose={() => {
            huddle.closeHuddle();
            void huddle.fetchActiveHuddles();
          }}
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
              let meta =
                systemUsersList.find((u) => u.email.toLowerCase() === target) ||
                (lookup.friendLookedUpUser?.email?.toLowerCase() === target ? lookup.friendLookedUpUser : undefined);
              if (!isStu) {
                try {
                  const luRes = await apiClient.fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(target)}&for_profile=1`);
                  if (luRes.ok) {
                    const luData = await luRes.json().catch(() => null);
                    if (String(luData?.user?.role || '').toLowerCase() === 'student') {
                      isStu = true;
                      meta = luData.user;
                    }
                  }
                } catch {}
              }
              if (isStu) {
                await studentSocial.sendStudentFriendRequest(target, meta);
                return;
              }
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
            for (const s of stuTargets) {
              await studentSocial.sendStudentFriendRequest(s.email, s);
            }
            for (const l of lecturerTargets) {
              await actions.handleSendFriendRequest(l.email);
            }
            lookup.setSelectedFriendsToInvite([]);
            lookup.handleCloseAddFriendModal();
            if (lecturerTargets.length > 0) {
              onShowToast('success', 'Đã gửi lời mời', `Đã gửi lời mời kết bạn tới ${selected.length} người.`);
            }
          }}
          initials={initials}
        />
      )}
      {actions.isCreateGroupOpen && (
        <CreateOrJoinGroupModal
          isOpen={actions.isCreateGroupOpen}
          onClose={() => { actions.setIsCreateGroupOpen(false); lookup.setCreateGroupSelectedMembers([]); lookup.setCreateGroupMemberInput(''); }}
          groupModalTab={groupModalTab}
          setGroupModalTab={setGroupModalTab}
          newGroupName={actions.newGroupName}
          setNewGroupName={actions.setNewGroupName}
          newGroupDept={actions.newGroupDept}
          setNewGroupDept={actions.setNewGroupDept}
          newGroupDesc={actions.newGroupDesc}
          setNewGroupDesc={actions.setNewGroupDesc}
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
          joinCodeInput={joinCodeInput}
          setJoinCodeInput={setJoinCodeInput}
          onJoinByCode={actions.handleJoinByCode}
          isJoiningCode={isJoiningCode}
          initials={initials}
        />
      )}
      {confirmDialog && <ConfirmModal {...confirmDialog} onCancel={() => setConfirmDialog(null)} />}
      {previewFile && <DocumentPreviewModal isOpen={Boolean(previewFile)} fileUrl={previewFile.url} fileName={previewFile.name} fileSize={previewFile.size} fileType={previewFile.type} onClose={() => setPreviewFile(null)} onDownload={() => downloadFileSafely(previewFile.name, previewFile.url, onShowToast)} />}
      {previewMediaUrl && <MediaLightboxModal previewMedia={previewMediaUrl} onClose={() => setPreviewMediaUrl(null)} />}
      {activeGroup && <SharedMediaDrawer isOpen={isSharedMediaOpen} onClose={() => setIsSharedMediaOpen(false)} group={activeGroup} myEmail={myEmail} onSelectImage={(f) => setPreviewMediaUrl({ url: f.url, name: f.name })} onUseTextbookForExam={(n) => { onShowToast('success', 'Đã nạp giáo trình', `Đã chuyển ${n} vào sinh đề thi`); onNavigate('generate'); }} onShowToast={onShowToast} />}
      <TextbookPickerModal isOpen={isTextbookModalOpen} onClose={() => setIsTextbookModalOpen(false)} onSelectTextbook={(tb) => attachments.setSelectedAttachments((p) => [...p, { type: 'textbook', id: tb.id, name: tb.name, size: tb.size || '15.0 MB', totalPages: tb.totalPages, authorName: tb.authorName, fileUrl: tb.fileUrl }])} currentUser={currentUser} onNavigateUpload={() => onNavigate('upload')} onShowToast={onShowToast} />

      {currentUser && (selectedStudyGroupId || activeGroup) && (
        <StudyHistoryModal
          isOpen={isStudyHistoryOpen}
          onClose={() => setIsStudyHistoryOpen(false)}
          groupId={selectedStudyGroupId || activeGroup?.id || ''}
          groupName={
            studyGroups.find((sg) => sg.id === (selectedStudyGroupId || activeGroup?.id))?.name ||
            activeGroup?.name ||
            'Lớp học tập'
          }
          currentUser={currentUser}
          isStudent={isStudent}
          onStartAssignment={handleStartSebAssignment}
          onOpenMonitor={(id, title, tab) => setLiveMonitorTarget({ id, title, tab })}
          onShowToast={onShowToast}
        />
      )}

      {sebAttempt && (
        <SebExamRunnerModal
          attempt={sebAttempt}
          onSubmitted={() => {
            setSebAttempt(null);
            setIsStudyHistoryOpen(true);
          }}
          onShowToast={onShowToast}
        />
      )}

      <AssignmentLiveMonitorModal
        assignmentId={liveMonitorTarget?.id || null}
        assignmentTitle={liveMonitorTarget?.title}
        initialTab={liveMonitorTarget?.tab || 'submissions'}
        mode={liveMonitorTarget?.tab === 'overview' ? 'overview_only' : 'monitor_only'}
        onClose={() => setLiveMonitorTarget(null)}
      />
    </div>
  );
};
export default QGroupScreen;
