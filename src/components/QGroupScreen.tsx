/**
 * QGroupScreen – Complete Slack & Messenger Style Workspace
 * Refactored cleanly into modular sub-components and custom hooks in ./qgroup/
 */
import React, { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback } from 'react';
import { MessageCircle } from 'lucide-react';
import type { QGroup, QGroupMessage, ScreenId, UserProfile, UserSubscriptionInfo } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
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
import { getPendingRawFile } from './qgroup/qgroupDelivery';
import { openUserProfile } from '../utils/userProfileModalHelper';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import { saveUserAvatarSync } from '../utils/avatarHelper';

import { useQGroupSync } from './qgroup/useQGroupSync';
import { mapRawStudyOrDmMessage, mapStudyGroupToQGroup } from './student/studentQGroupHelpers';
import { StudyHistoryModal } from './qgroup/StudyHistoryModal';
import { CreateOrJoinStudyGroupModal } from './qgroup/CreateOrJoinStudyGroupModal';
import { StudyGroupSettingsModal } from './qgroup/StudyGroupSettingsModal';
import type { StudyGroupSummary, StudySortBy } from './qgroup/studyGroupTypes';
import { SebAttemptPayload, SebExamRunnerModal } from './student/SebExamRunnerModal';
import { AssignmentLiveMonitorModal } from './lecturer/AssignmentLiveMonitorModal';
import { useQGroupInvitations } from './qgroup/useQGroupInvitations';
import { useQGroupHuddle } from './qgroup/useQGroupHuddle';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../utils/huddleRoomId';
import { isQuantaReplayActive } from '../utils/quantaReplayState';
import { useVoiceRecorder } from './qgroup/useVoiceRecorder';
import { useQGroupAttachments } from './qgroup/useQGroupAttachments';
import { useQGroupMessages } from './qgroup/useQGroupMessages';
import { useQGroupLookup, SystemUserSummary } from './qgroup/useQGroupLookup';
import { useQGroupActions } from './qgroup/useQGroupActions';
import { useQGroupManagement } from './qgroup/useQGroupManagement';
import { useQGroupAdminActions } from './qgroup/useQGroupAdminActions';
import { useLecturerStudentSocial } from './qgroup/useLecturerStudentSocial';
import { useFriendsPresence } from '../hooks/usePresenceHeartbeat';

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
      return sessionStorage.getItem('quizgen_direct_open_chat') === 'true';
    } catch {
      return false;
    }
  });

  useEffect(() => {
    try {
      sessionStorage.removeItem('quizgen_direct_open_chat');
    } catch {}
  }, []);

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
  const [studyGroups, setStudyGroups] = useState<StudyGroupSummary[]>([]);
  const [publicStudyGroups, setPublicStudyGroups] = useState<StudyGroupSummary[]>([]);
  const [studyChannelMessagesByGroupId, setStudyChannelMessagesByGroupId] = useState<Record<string, QGroupMessage[]>>({});
  const [selectedStudyGroupId, setSelectedStudyGroupId] = useState<string>('');
  const [showArchivedStudyGroups, setShowArchivedStudyGroups] = useState(false);
  const [studyGroupSortBy, setStudyGroupSortBy] = useState<StudySortBy>('pinned_updated');
  const [openCreateStudyModal, setOpenCreateStudyModal] = useState(false);
  const [studySettingsTarget, setStudySettingsTarget] = useState<StudyGroupSummary | null>(null);
  const [studySettingsInitialTab, setStudySettingsInitialTab] = useState<'about' | 'members' | 'announcements'>('about');
  const [isStudyHistoryOpen, setIsStudyHistoryOpen] = useState(false);
  const [studyHistoryTargetAssignmentId, setStudyHistoryTargetAssignmentId] = useState<string | null>(null);
  const [studyHistoryTargetAttemptId, setStudyHistoryTargetAttemptId] = useState<string | null>(null);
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
    (sg: StudyGroupSummary) => {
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
        setQgroups((prev) =>
          prev.map((g) =>
            g.id === existing.id
              ? { ...g, name: sg.name, code: sg.joinCode || g.code, department: sg.subject || g.department, members: baseMembers, isStudyChannel: true }
              : g
          )
        );
        if (!isStudent) {
          void fetchQGroups();
        }
        return;
      }

      const mapped = mapStudyGroupToQGroup(
        { ...sg, myMemberRole: sg.myMemberRole ?? undefined },
        [],
        baseMembers
      );
      const nextGroup: QGroup & { isStudyChannel?: boolean } = {
        ...mapped,
        ownerEmail: lecturerEm || myEmail,
        ownerName: sg.lecturerName || myName,
        isStudyChannel: true,
      };

      setQgroups((prev) => {
        const idx = prev.findIndex((g) => g.id === nextGroup.id);
        return idx >= 0 ? prev.map((g, i) => (i === idx ? nextGroup : g)) : [nextGroup, ...prev];
      });

      if (!isStudent) {
        // Backend POST /documents/qgroups hiện đã hợp nhất không ghi đè & tự đồng bộ thành viên từ student-service
        void runCommand('qgroup.membership', {
          action: 'create_group',
          groupPayload: nextGroup,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        })
          .then((cmdRes) => {
            if (cmdRes.ok) {
              return fetchQGroups();
            }
            return undefined;
          })
          .catch(() => {});
      }
    },
    [myEmail, myName, isStudent, setQgroups, fetchQGroups]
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
          const list: StudyGroupSummary[] = Array.isArray(data?.groups) ? data.groups : [];
          setStudyGroups(list);
          list.forEach((sg) => {
            if (sg?.id && !qgroupsRef.current.some((g) => g.id === sg.id)) {
              ensureStudyGroupChatChannel(sg);
            }
          });
          if (list.length > 0 && !selectedStudyGroupIdRef.current && !selectedGroupIdRef.current) {
            ensureStudyGroupChatChannel(list[0]);
            setSelectedStudyGroupId(list[0].id);
            setSelectedGroupId(list[0].id);
          }
        }
        if (pubRes.ok) {
          const pubData = await pubRes.json();
          setPublicStudyGroups(Array.isArray(pubData?.groups) ? pubData.groups : []);
        }
      } else {
        const url = new URL(`${API_BASE}/student/groups/lecturer`, window.location.origin);
        url.searchParams.set('lecturer_email', myEmail);
        url.searchParams.set('archived', String(showArchivedStudyGroups));
        url.searchParams.set('sort', studyGroupSortBy);
        const res = await apiClient.fetch(url.toString());
        if (res.ok) {
          const data = await res.json();
          const list: StudyGroupSummary[] = Array.isArray(data?.groups) ? data.groups : [];
          setStudyGroups(list);
          list.forEach((sg) => {
            if (sg?.id && !qgroupsRef.current.some((g) => g.id === sg.id)) {
              ensureStudyGroupChatChannel(sg);
            }
          });
        }
      }
    } catch {}
  }, [myEmail, isStudent, showArchivedStudyGroups, studyGroupSortBy, ensureStudyGroupChatChannel]);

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
      if (detail?.deletedGroupId) {
        const delId = String(detail.deletedGroupId);
        setStudyGroups((prev) => prev.filter((sg) => sg.id !== delId));
        setQgroups((prev) => prev.filter((g) => g.id !== delId));
        if (selectedStudyGroupIdRef.current === delId) {
          setSelectedStudyGroupId('');
        }
        if (selectedGroupIdRef.current === delId) {
          setSelectedGroupId('');
        }
      }
      if (detail?.group?.id) {
        setStudyGroups((prev) => [detail.group, ...prev.filter((sg) => sg.id !== detail.group.id)]);
        setQgroups((prev) =>
          prev.map((g) =>
            g.id === detail.group.id
              ? {
                  ...g,
                  name: detail.group.name || g.name,
                  code: detail.group.joinCode || g.code,
                  department: detail.group.subject || g.department,
                  description: detail.group.description ?? g.description,
                  memberCount: detail.group.memberCount ?? g.memberCount,
                }
              : g
          )
        );
      }
      void fetchStudyGroups();
      if (activeGroup?.id && isStudyChannelActive) {
        void fetchStudyChannelMessages(activeGroup.id);
      }
      if (detail?.group?.id && detail?.membershipStatus !== 'pending' && detail?.select !== false) {
        ensureStudyGroupChatChannel(detail.group);
        setSelectedStudyGroupId(detail.group.id);
        setSelectedGroupId(detail.group.id);
        void fetchStudyChannelMessages(detail.group.id);
        setOpenCreateStudyModal(false);
      }
    };
    window.addEventListener('quanta:study-groups-sync', onStudyRefresh);
    return () => {
      window.removeEventListener('quanta:study-groups-sync', onStudyRefresh);
    };
  }, [fetchStudyGroups, fetchStudyChannelMessages, activeGroup?.id, isStudyChannelActive, setSelectedGroupId, setQgroups, ensureStudyGroupChatChannel]);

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

  useEffect(() => {
    const onMuteToggled = (ev: Event) => {
      const detail = (ev as CustomEvent<{ groupId?: string; isNowMuted?: boolean }>)?.detail;
      const gid = String(detail?.groupId || '').trim();
      if (!gid || typeof detail?.isNowMuted !== 'boolean') return;
      const nextMuted = detail.isNowMuted;
      updateGroups((prev) =>
        prev.map((g) => (g.id === gid ? { ...g, muted: nextMuted } : g))
      );
    };
    const onPinToggled = (ev: Event) => {
      const detail = (ev as CustomEvent<{ groupId?: string; isNowPinned?: boolean }>)?.detail;
      const gid = String(detail?.groupId || '').trim();
      if (!gid || typeof detail?.isNowPinned !== 'boolean') return;
      const nextPinned = detail.isNowPinned;
      const cleanMyEmail = myEmail.toLowerCase().trim();
      updateGroups((prev) =>
        prev.map((g) => {
          if (g.id !== gid) return g;
          const currentList = (g.pinnedBy || []).map((e) => e.toLowerCase());
          const nextPinnedBy = nextPinned
            ? Array.from(new Set([...currentList, ...(cleanMyEmail ? [cleanMyEmail] : [])]))
            : currentList.filter((e) => e !== cleanMyEmail);
          return { ...g, isPinned: nextPinned, pinnedBy: nextPinnedBy };
        })
      );
    };
    window.addEventListener('quizgen:mute-toggled', onMuteToggled);
    window.addEventListener('quizgen:pin-toggled', onPinToggled);
    return () => {
      window.removeEventListener('quizgen:mute-toggled', onMuteToggled);
      window.removeEventListener('quizgen:pin-toggled', onPinToggled);
    };
  }, [updateGroups, myEmail]);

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
    onShowToast,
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

  const handleClearChatMessages = useCallback(
    (group: QGroup) => {
      if (!group?.id) return;
      const info = resolveChatDisplayInfo(group, myEmail);
      setConfirmDialog({
        isOpen: true,
        title: 'Xóa toàn bộ tin nhắn đoạn chat',
        message: `Thầy/Cô có chắc muốn xóa toàn bộ tin nhắn trong cuộc trò chuyện với "${info.displayName || group.name}"? Thao tác này không thể hoàn tác.`,
        confirmText: 'Xóa toàn bộ tin nhắn',
        variant: 'danger',
        onConfirm: async () => {
          setConfirmDialog(null);
          try {
            const res = await apiClient.fetch(
              `${API_BASE}/documents/qgroups/${encodeURIComponent(group.id)}/messages`,
              {
                method: 'DELETE',
                headers: { 'X-User-Email': myEmail },
              }
            );
            if (!res.ok) {
              onShowToast('error', 'Không thể xóa tin nhắn', 'Máy chủ từ chối thao tác xóa lịch sử trò chuyện.');
              return;
            }
            updateGroups((prev) =>
              prev.map((g) => (isSameQGroup(g, group.id) ? { ...g, messages: [] } : g))
            );
            onShowToast('success', 'Đã xóa tin nhắn', 'Toàn bộ tin nhắn trong cuộc trò chuyện đã được xóa.');
          } catch {
            onShowToast('error', 'Lỗi kết nối', 'Không thể kết nối máy chủ để xóa tin nhắn.');
          }
        },
      });
    },
    [myEmail, setConfirmDialog, updateGroups, onShowToast]
  );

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

  const handleHideGroupRef = useRef(handleHideGroup);
  handleHideGroupRef.current = handleHideGroup;
  const handleUnhideGroupRef = useRef(handleUnhideGroup);
  handleUnhideGroupRef.current = handleUnhideGroup;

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
      void runCommand('qgroup.sendMessage', {
        action: 'mark_read',
        groupId,
        userEmail: myEmail,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      }).catch(() => {});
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

  // Chính sách riêng tư Q-Group: Không tải danh bạ người lạ về trình duyệt.
  useEffect(() => {
    setSystemUsersList([]);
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

    const handleSync = (ev?: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.domain === 'study_groups' || detail?.domain === 'studyGroup') {
        void fetchStudyGroups();
        return;
      }
      if (detail?.muted !== undefined && detail?.targetId) {
        updateGroups((prev) =>
          prev.map((g) => (isSameQGroup(g, detail.targetId) ? { ...g, muted: Boolean(detail.muted) } : g))
        );
        return;
      }
      if (detail?.createdGroup && detail.createdGroup.id) {
        const created = detail.createdGroup as QGroup;
        updateGroups((prev) => {
          const exists = prev.some((g) => isSameQGroup(g, created));
          return exists
            ? prev.map((g) => (isSameQGroup(g, created) ? { ...g, ...created } : g))
            : [created, ...prev];
        });
        if (detail?.select !== false) {
          setSelectedGroupId(created.id);
        }
        return;
      }
      if (detail?.action === 'clear_messages' && (detail?.groupId || detail?.targetId)) {
        const clrId = String(detail.groupId || detail.targetId);
        updateGroups((prev) =>
          prev.map((g) => (isSameQGroup(g, clrId) ? { ...g, messages: [] } : g))
        );
        return;
      }
      if (detail?.deletedGroupId) {
        const delId = String(detail.deletedGroupId);
        updateGroups((prev) => prev.filter((g) => !isSameQGroup(g, delId)));
        if (selectedGroupIdRef.current === delId) {
          setSelectedGroupId('');
        }
        return;
      }
      if (detail?.hiddenGroupId || (detail?.action === 'hide_chat' && (detail?.groupId || detail?.targetId))) {
        const targetHideId = String(detail.hiddenGroupId || detail.groupId || detail.targetId);
        if (detail?.hidden === false) {
          handleUnhideGroupRef.current(targetHideId);
        } else {
          handleHideGroupRef.current(targetHideId);
        }
        return;
      }
      if (
        (detail?.newMessage && detail?.targetId) ||
        (detail?.action === 'send_message' && (detail?.targetId || detail?.groupId))
      ) {
        const msgTargetId = String(detail.targetId || detail.groupId || '').trim();
        if (detail?.newMessage && qgroupsRef.current.some((g) => isSameQGroup(g, msgTargetId))) {
          updateGroups((prev) => upsertMessageInGroups(prev, msgTargetId, detail.newMessage));
        } else {
          scheduleGroupsSync();
        }
        if (detail?.select !== false && msgTargetId) {
          setOpenCreateStudyModal(false);
          setSelectedStudyGroupId('');
          setSelectedGroupId(msgTargetId);
          setShowMobileChat(true);
        }
        return;
      }
      scheduleGroupsSync();
      void fetchStudyGroups();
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
    updateGroups,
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
    if (isQuantaReplayActive()) return;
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

  useEffect(() => {
    const handleReplayReset = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.targetDomain && detail.targetDomain !== 'qgroup') return;
      let restoredText = '';
      if (activeDraftRoomKeyRef.current) {
        try {
          const saved = sessionStorage.getItem(activeDraftRoomKeyRef.current);
          if (saved) {
            const parsed = JSON.parse(saved);
            if (typeof parsed?.text === 'string') restoredText = parsed.text;
          }
        } catch {}
      }
      setChatInput(restoredText);
    };
    window.addEventListener('quanta:replay-reset', handleReplayReset);
    return () => window.removeEventListener('quanta:replay-reset', handleReplayReset);
  }, []);

  // Connected friends & full system colleague directory for search/suggestions
  const connectedFriends = useMemo(() => {
    const map = new Map<string, { email: string; name: string; title?: string; dept?: string }>();
    qgroups.forEach((g) => {
      if (!g.isDirect || g.isUnfriended) return;
      const info = resolveChatDisplayInfo(g, myEmail);
      const partnerEmail = (info.partnerEmail || '').trim().toLowerCase();
      if (partnerEmail && partnerEmail !== myEmail.toLowerCase() && !isExcludedAdminAccount(partnerEmail, info.displayName)) {
        map.set(partnerEmail, { email: partnerEmail, name: info.displayName, title: 'Giảng viên', dept: g.department || 'Khoa CNTT' });
      }
    });
    return Array.from(map.values());
  }, [qgroups, myEmail]);

  const activeFriendEmails = useMemo(
    () => connectedFriends.map((f) => f.email),
    [connectedFriends]
  );
  const presenceMap = useFriendsPresence(Boolean(myEmail && !isQuantaReplayActive()), activeFriendEmails);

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
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [connectedFriends, studentSocial.studentPeers]);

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
  // Chính sách riêng tư: không gợi ý danh bạ người lạ trong modal kết bạn
  const filteredColleaguesForFriend = useMemo(
    () => [] as { email: string; name: string; title?: string; dept?: string }[],
    []
  );
  // Chỉ chọn nhanh từ bạn bè đã kết bạn trong modal tạo nhóm
  const filteredColleaguesForNewGroup = useMemo(
    () =>
      filterColleagues(
        connectedFriends,
        lookup.createGroupMemberInput,
        new Set(lookup.createGroupSelectedMembers.map((m) => m.email.toLowerCase()))
      ),
    [filterColleagues, connectedFriends, lookup.createGroupMemberInput, lookup.createGroupSelectedMembers]
  );
  const suggestedFriendsDropdown = useMemo(
    () => [] as { email: string; name: string; title?: string; dept?: string }[],
    []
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

  const deliverMessageViaCommand = useCallback(
    async (targetGroupId: string, msg: QGroupMessage, rawFile?: File) => {
      const patchMsg = (patch: (curr: QGroupMessage) => QGroupMessage) => {
        updateGroups((prev) =>
          prev.map((g) => {
            if (!isSameQGroup(g, targetGroupId)) return g;
            return {
              ...g,
              messages: (g.messages || []).map((m) => (m.id === msg.id ? patch(m) : m)),
            };
          })
        );
      };

      const cmdRes = await runCommand('qgroup.sendMessage', {
        action: 'send_message',
        groupId: targetGroupId,
        targetId: targetGroupId,
        messagePayload: msg,
        rawFile,
        onUploadProgress: (pct: number, stage?: string) => {
          patchMsg((curr) => ({
            ...curr,
            deliveryStatus: 'uploading',
            uploadProgress: pct,
            uploadStage: stage,
          }));
        },
        onAttachmentUploaded: (updatedMsg: QGroupMessage) => {
          patchMsg(() => updatedMsg);
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (cmdRes.ok) {
        patchMsg((curr) => ({
          ...curr,
          deliveryStatus: 'sent',
          uploadProgress: undefined,
          uploadStage: undefined,
          deliveryError: undefined,
        }));
      } else {
        const errMsg = cmdRes.error || 'Không thể gửi tin nhắn. Bấm Thử lại.';
        patchMsg((curr) => ({
          ...curr,
          deliveryStatus: 'failed',
          uploadStage: undefined,
          deliveryError: errMsg,
        }));
        onShowToast('error', 'Gửi chưa thành công', errMsg);
      }
    },
    [updateGroups, onShowToast]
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
                  sender_title: isStudent ? 'Sinh viên' : currentUser?.academicTitle || 'Giảng viên',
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
      void deliverMessageViaCommand(targetId, item.msg, item.rawFile);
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
      void deliverMessageViaCommand(targetId, resetMsg, rawFile);
    },
    [activeGroup, updateGroups, deliverMessageViaCommand]
  );

  const activeStudyGroupMeta = useMemo<StudyGroupSummary | null>(() => {
    if (!activeGroup || !isStudyChannelActive) return null;
    return (
      studyGroups.find((sg) => sg.id === activeGroup.id) || {
        id: activeGroup.id,
        name: activeGroup.name,
        subject: activeGroup.department,
        description: activeGroup.description,
        joinCode: activeGroup.code,
        lecturerEmail: activeGroup.ownerEmail,
        lecturerName: activeGroup.ownerName,
        memberCount: activeGroup.memberCount,
      }
    );
  }, [activeGroup, isStudyChannelActive, studyGroups]);

  const handlePatchStudyGroup = useCallback(
    async (sg: StudyGroupSummary, patch: Record<string, any>, successMsg: string) => {
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(sg.id)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(patch),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data?.group) {
          onShowToast('error', 'Không thể cập nhật lớp', data?.detail || 'Vui lòng thử lại.');
          return;
        }
        setStudyGroups((prev) => [data.group, ...prev.filter((item) => item.id !== data.group.id)]);
        window.dispatchEvent(
          new CustomEvent('quanta:study-groups-sync', {
            detail: { action: 'update', group: data.group, select: false },
          })
        );
        onShowToast('success', 'Đã cập nhật lớp học tập', successMsg);
        setMenuGroupId(null);
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể cập nhật lớp học tập.');
      }
    },
    [onShowToast]
  );

  const handleDeleteStudyGroup = useCallback(
    (sg: StudyGroupSummary) => {
      setMenuGroupId(null);
      setConfirmDialog({
        isOpen: true,
        title: 'Xóa lớp học tập',
        message: `Thầy/Cô có chắc chắn muốn xóa lớp "${sg.name}"? Toàn bộ bài ôn tập, điểm số và tin nhắn trong lớp này sẽ bị xóa vĩnh viễn.`,
        confirmText: 'Xóa lớp học tập',
        variant: 'danger',
        onConfirm: async () => {
          setConfirmDialog(null);
          try {
            const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(sg.id)}`, {
              method: 'DELETE',
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
              onShowToast('error', 'Không thể xóa lớp', data?.detail || 'Chỉ Giảng viên tạo lớp mới được xóa.');
              return;
            }
            setStudyGroups((prev) => prev.filter((item) => item.id !== sg.id));
            setQgroups((prev) => prev.filter((g) => g.id !== sg.id));
            if (selectedStudyGroupIdRef.current === sg.id) setSelectedStudyGroupId('');
            if (selectedGroupIdRef.current === sg.id) {
              setSelectedGroupId('');
              setShowMobileChat(false);
            }
            window.dispatchEvent(
              new CustomEvent('quanta:study-groups-sync', {
                detail: { action: 'delete', deletedGroupId: sg.id },
              })
            );
            onShowToast('success', 'Đã xóa lớp học tập', sg.name);
          } catch {
            onShowToast('error', 'Lỗi kết nối', 'Không thể xóa lớp học tập.');
          }
        },
      });
    },
    [onShowToast, setQgroups]
  );

  const handleLeaveStudyGroup = useCallback(
    (sg: StudyGroupSummary) => {
      setMenuGroupId(null);
      setConfirmDialog({
        isOpen: true,
        title: 'Rời khỏi lớp học tập',
        message: `Bạn có chắc muốn rời khỏi lớp "${sg.name}"? Bạn có thể tham gia lại bằng mã lớp bất cứ lúc nào.`,
        confirmText: 'Rời khỏi lớp',
        variant: 'danger',
        onConfirm: async () => {
          setConfirmDialog(null);
          try {
            const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(sg.id)}/leave`, {
              method: 'POST',
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
              onShowToast('error', 'Không thể rời lớp', data?.detail || 'Vui lòng thử lại.');
              return;
            }
            setStudyGroups((prev) => prev.filter((item) => item.id !== sg.id));
            setQgroups((prev) => prev.filter((g) => g.id !== sg.id));
            if (selectedStudyGroupIdRef.current === sg.id) setSelectedStudyGroupId('');
            if (selectedGroupIdRef.current === sg.id) {
              setSelectedGroupId('');
              setShowMobileChat(false);
            }
            window.dispatchEvent(
              new CustomEvent('quanta:study-groups-sync', {
                detail: { action: 'leave_group', deletedGroupId: sg.id },
              })
            );
            onShowToast('info', 'Đã rời khỏi lớp', sg.name);
          } catch {
            onShowToast('error', 'Lỗi kết nối', 'Không thể rời lớp học tập.');
          }
        },
      });
    },
    [onShowToast, setQgroups]
  );

  const handlePinStudyGroupMessageOrConversation = useCallback(
    (sg: StudyGroupSummary) => {
      if (!isStudent) {
        void handlePatchStudyGroup(
          sg,
          { is_pinned: !sg.isPinned },
          sg.isPinned ? 'Đã bỏ ghim lớp.' : 'Đã ghim lớp lên đầu.'
        );
        return;
      }
      const qg = qgroupsRef.current.find((g) => g.id === sg.id);
      if (qg) {
        messagesHook.handleTogglePinConversation(qg);
      }
      setMenuGroupId(null);
    },
    [isStudent, handlePatchStudyGroup, messagesHook]
  );

  return (
    <div className="flex-1 flex h-full overflow-hidden bg-[#f7f9fb] select-none" onClick={() => setMenuGroupId(null)}>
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
          showArchivedStudyGroups={showArchivedStudyGroups}
          onToggleShowArchivedStudyGroups={() => setShowArchivedStudyGroups((prev) => !prev)}
          studySortBy={studyGroupSortBy}
          onChangeStudySortBy={setStudyGroupSortBy}
          onSelectStudyGroup={(sgId) => {
            setOpenCreateStudyModal(false);
            const targetSg = studyGroups.find((sg) => sg.id === sgId);
            if (targetSg && !qgroups.some((g) => g.id === sgId)) {
              ensureStudyGroupChatChannel(targetSg);
            }
            setSelectedStudyGroupId(sgId);
            setSelectedGroupId(sgId);
            setShowMobileChat(true);
            markGroupAsRead(sgId);
            setMenuGroupId(null);
          }}
          onOpenCreateStudyGroup={() => {
            setOpenCreateStudyModal(true);
          }}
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
            if (qg) adminActions.handleToggleMute(qg);
            setMenuGroupId(null);
          }}
          onToggleStudyArchive={(sg) =>
            void handlePatchStudyGroup(
              sg,
              { is_archived: !sg.isArchived },
              sg.isArchived ? 'Đã khôi phục lớp.' : 'Đã lưu trữ lớp.'
            )
          }
          onRegenerateStudyCode={(sg) =>
            void handlePatchStudyGroup(sg, { regenerate_code: true }, 'Đã tạo lại mã lớp mới.')
          }
          onDeleteStudyGroup={handleDeleteStudyGroup}
          onLeaveStudyGroup={handleLeaveStudyGroup}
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
              onToggleStarred={() => { setIsStarred(!isStarred); onShowToast('info', isStarred ? 'Bỏ đánh dấu sao' : 'Đã đánh dấu sao', activeGroup.name); }}
              onBackToMobileList={() => { setShowMobileChat(false); setSelectedGroupId(''); }}
              onOpenMobileMenu={onOpenMobileMenu}
              onOpenProfile={handleOpenUserProfile}
              onOpenDetails={(g, tab) => {
                if (isStudyChannelActive && activeStudyGroupMeta) {
                  setStudySettingsInitialTab(tab === 'members' ? 'members' : 'about');
                  setStudySettingsTarget(activeStudyGroupMeta);
                  return;
                }
                setDetailsGroup(g);
                if (tab) setChannelDetailsTab(tab);
                setIsChannelDetailsOpen(true);
              }}
              onOpenDirectAddMember={() => { lookup.setDirectAddMemberEmail(''); lookup.setLookedUpUser(null); lookup.setLookupStatus('idle'); actions.setIsDirectAddMemberOpen(true); }}
              onOpenHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeGroup)}
              onToggleMute={adminActions.handleToggleMute}
              onTogglePinConversation={(g) => {
                if (isStudyChannelActive && activeStudyGroupMeta) {
                  handlePinStudyGroupMessageOrConversation(activeStudyGroupMeta);
                  return;
                }
                messagesHook.handleTogglePinConversation(g);
              }}
              onOpenCanvas={() => onShowToast('info', 'Bảng ghi nhớ Canvas', 'Mở không gian làm việc ghi nhớ')}
              onOpenSummarize={() => setIsSummarizeModalOpen(true)}
              onOpenSharedMedia={() => setIsSharedMediaOpen(true)}
              onOpenChannelSettings={() => {
                if (isStudyChannelActive && activeStudyGroupMeta) {
                  setStudySettingsInitialTab('about');
                  setStudySettingsTarget(activeStudyGroupMeta);
                  return;
                }
                setIsChannelSettingsOpen(true);
              }}
              onOpenTransferOwnership={management.handleOpenTransferOwnership}
              onDeleteChat={handleClearChatMessages}
              onHideChat={(g) => handleHideGroup(g)}
              onUnfriend={(em, nm) => {
                if (activeGroup.id.startsWith('sdm::')) void studentSocial.unfriendStudent(em, nm);
                else management.handleUnfriend(em, nm);
              }}
              onDisbandGroup={(g) => {
                if (isStudyChannelActive && activeStudyGroupMeta) {
                  handleDeleteStudyGroup(activeStudyGroupMeta);
                  return;
                }
                management.handleDisbandGroup(g);
              }}
              onLeaveGroup={(g) => {
                if (isStudyChannelActive && activeStudyGroupMeta) {
                  handleLeaveStudyGroup(activeStudyGroupMeta);
                  return;
                }
                management.handleLeaveGroup(g);
              }}
              onOpenStudyHistory={
                isStudyChannelActive || selectedStudyGroupId || studyGroups.some((sg) => sg.id === activeGroup.id)
                  ? () => {
                      setStudyHistoryTargetAssignmentId(null);
                      setStudyHistoryTargetAttemptId(null);
                      setIsStudyHistoryOpen(true);
                    }
                  : undefined
              }
              onOpenStudyAnnouncements={
                isStudyChannelActive && activeStudyGroupMeta
                  ? () => {
                      setStudySettingsInitialTab('announcements');
                      setStudySettingsTarget(activeStudyGroupMeta);
                    }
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
                    onClick={() => {
                      const target = activeInfo.partnerEmail!.trim().toLowerCase();
                      if (activeGroup.id.startsWith('sdm::')) {
                        void studentSocial.sendStudentFriendRequest(target, { fullName: activeInfo.displayName });
                      } else {
                        void actions.handleSendFriendRequest(target, { keepModalOpen: true });
                      }
                    }}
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
                onSelectMentionCandidate={(c) => {
                  const cursorPos = textareaRef.current?.selectionStart ?? chatInput.length;
                  const before = chatInput.slice(0, cursorPos).replace(/@([a-zA-Z0-9_.\u00C0-\u1EF9]*)$/, `@${c.tag} `);
                  const after = chatInput.slice(cursorPos);
                  setChatInput(`${before}${after}`);
                  setIsMentionOpen(false);
                  setMentionSearch(null);
                }}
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
      {previewFile && <DocumentPreviewModal isOpen={Boolean(previewFile)} fileUrl={previewFile.url} fileName={previewFile.name} fileSize={previewFile.size} fileType={previewFile.type} allowDownload={previewFile.allowDownload ?? true} onClose={() => setPreviewFile(null)} onDownload={() => downloadFileSafely(previewFile.name, previewFile.url, onShowToast)} />}
      {previewMediaUrl && <MediaLightboxModal previewMedia={previewMediaUrl} onClose={() => setPreviewMediaUrl(null)} />}
      {activeGroup && <SharedMediaDrawer isOpen={isSharedMediaOpen} onClose={() => setIsSharedMediaOpen(false)} group={activeGroup} myEmail={myEmail} onSelectImage={(f) => setPreviewMediaUrl({ url: f.url, name: f.name })} onUseTextbookForExam={(n) => { try { localStorage.setItem('quizgen_selected_book_name', n); } catch {} onShowToast('success', 'Đã nạp giáo trình', `Đã chuyển ${n} vào sinh đề thi`); onNavigate('generate'); }} onShowToast={onShowToast} />}
      <TextbookPickerModal isOpen={isTextbookModalOpen} onClose={() => setIsTextbookModalOpen(false)} onSelectTextbook={(tb) => attachments.setSelectedAttachments((p) => [...p, { type: 'textbook', id: tb.id, name: tb.name, size: tb.size || '15.0 MB', totalPages: tb.totalPages, authorName: tb.authorName, fileUrl: tb.fileUrl, versionNumber: tb.versionNumber, lineageId: tb.lineageId, userId: tb.userId }])} currentUser={currentUser} onNavigateUpload={() => onNavigate('upload')} onShowToast={onShowToast} />

      {currentUser && (
        <CreateOrJoinStudyGroupModal
          isOpen={openCreateStudyModal}
          onClose={() => setOpenCreateStudyModal(false)}
          currentUser={currentUser}
          isStudent={isStudent}
          publicGroups={publicStudyGroups}
          onSuccess={(grp, meta) => {
            if (meta?.membershipStatus !== 'pending') {
              ensureStudyGroupChatChannel(grp);
              setSelectedStudyGroupId(grp.id);
              setSelectedGroupId(grp.id);
              setShowMobileChat(true);
            }
            void fetchStudyGroups();
          }}
          onShowToast={onShowToast}
        />
      )}

      {studySettingsTarget && currentUser && (
        <StudyGroupSettingsModal
          isOpen={Boolean(studySettingsTarget)}
          onClose={() => setStudySettingsTarget(null)}
          group={studySettingsTarget}
          currentUser={currentUser}
          isStudent={isStudent}
          initialTab={studySettingsInitialTab}
          onUpdated={(updated) => {
            setStudyGroups((prev) => [updated, ...prev.filter((item) => item.id !== updated.id)]);
            setStudySettingsTarget(updated);
            void fetchStudyGroups();
          }}
          onMembersChanged={() => void fetchStudyGroups()}
          onDeleteRequest={(grp) => handleDeleteStudyGroup(grp)}
          onLeaveRequest={(grp) => handleLeaveStudyGroup(grp)}
          onShowToast={onShowToast}
        />
      )}

      {currentUser && (selectedStudyGroupId || activeGroup) && (
        <StudyHistoryModal
          isOpen={isStudyHistoryOpen}
          onClose={() => {
            setIsStudyHistoryOpen(false);
            setStudyHistoryTargetAssignmentId(null);
            setStudyHistoryTargetAttemptId(null);
          }}
          groupId={selectedStudyGroupId || activeGroup?.id || ''}
          groupName={
            studyGroups.find((sg) => sg.id === (selectedStudyGroupId || activeGroup?.id))?.name ||
            activeGroup?.name ||
            'Lớp học tập'
          }
          currentUser={currentUser}
          isStudent={isStudent}
          initialAssignmentId={studyHistoryTargetAssignmentId}
          initialAttemptId={studyHistoryTargetAttemptId}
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
        mode="all"
        onClose={() => setLiveMonitorTarget(null)}
      />
    </div>
  );
};
export default QGroupScreen;
