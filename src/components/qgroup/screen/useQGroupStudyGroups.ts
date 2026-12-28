import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import type { QGroup, QGroupMessage, UserProfile } from '../../../types';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { runCommand } from '../../../services/quantaCommandRegistry';
import { mapRawStudyOrDmMessage, mapStudyGroupToQGroup } from '../../student/studentQGroupHelpers';
import type { StudyGroupSummary, StudySortBy } from '../studyGroupTypes';
import type { SebAttemptPayload } from '../../student/SebExamRunnerModal';
import { useQGroupStudyActions } from './useQGroupStudyActions';

export interface ConfirmDialogState {
  isOpen: boolean;
  title: string;
  message: string;
  confirmText?: string;
  cancelText?: string;
  variant?: 'danger' | 'warning' | 'info';
  onConfirm: () => void;
}

interface UseQGroupStudyGroupsArgs {
  myEmail: string;
  myName: string;
  isStudent: boolean;
  currentUser?: UserProfile | null;
  activeGroup: QGroup | null;
  selectedGroupId: string;
  selectedGroupIdRef: React.MutableRefObject<string>;
  qgroupsRef: React.MutableRefObject<QGroup[]>;
  setQgroups: React.Dispatch<React.SetStateAction<QGroup[]>>;
  fetchQGroups: () => Promise<void> | void;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  setMenuGroupId: (id: string | null) => void;
  setConfirmDialog: React.Dispatch<React.SetStateAction<ConfirmDialogState | null>>;
  onTogglePinConversation: (g: QGroup) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupStudyGroups({
  myEmail, myName, isStudent, currentUser, activeGroup, selectedGroupIdRef, qgroupsRef,
  setQgroups, fetchQGroups, setSelectedGroupId, setShowMobileChat, setMenuGroupId,
  setConfirmDialog, onTogglePinConversation, onShowToast,
}: UseQGroupStudyGroupsArgs) {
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
    id: string; title: string; tab?: 'submissions' | 'seb_warnings' | 'overview';
  } | null>(null);

  const selectedStudyGroupIdRef = useRef(selectedStudyGroupId);
  selectedStudyGroupIdRef.current = selectedStudyGroupId;

  const ensureStudyGroupChatChannel = useCallback(
    (sg: StudyGroupSummary) => {
      if (!sg?.id || !myEmail) return;
      const existing = qgroupsRef.current.find((g) => g.id === sg.id || (sg.joinCode && g.code === sg.joinCode));
      const lecturerEm = (sg.lecturerEmail || '').trim().toLowerCase();
      const baseMembers = Array.from(
        new Set([...(existing?.members || []).map((m) => String(m).trim().toLowerCase()), myEmail.toLowerCase(), ...(lecturerEm ? [lecturerEm] : [])].filter(Boolean))
      );
      if (existing && baseMembers.length === (existing.members || []).length) return;
      if (existing) {
        setQgroups((prev) =>
          prev.map((g) =>
            g.id === existing.id
              ? { ...g, name: sg.name, code: sg.joinCode || g.code, department: sg.subject || g.department, members: baseMembers, isStudyChannel: true }
              : g
          )
        );
        if (!isStudent) void fetchQGroups();
        return;
      }
      const mapped = mapStudyGroupToQGroup({ ...sg, myMemberRole: sg.myMemberRole ?? undefined }, [], baseMembers);
      const nextGroup: QGroup & { isStudyChannel?: boolean } = {
        ...mapped, ownerEmail: lecturerEm || myEmail, ownerName: sg.lecturerName || myName, isStudyChannel: true,
      };
      setQgroups((prev) => {
        const idx = prev.findIndex((g) => g.id === nextGroup.id);
        return idx >= 0 ? prev.map((g, i) => (i === idx ? nextGroup : g)) : [nextGroup, ...prev];
      });
      if (!isStudent) {
        void runCommand('qgroup.membership', { action: 'create_group', groupPayload: nextGroup, skipVisual: true, skipNavigate: true, silentSync: true })
          .then((cmdRes) => (cmdRes.ok ? fetchQGroups() : undefined))
          .catch(() => {});
      }
    },
    [myEmail, myName, isStudent, qgroupsRef, setQgroups, fetchQGroups]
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
          list.forEach((sg) => { if (sg?.id && !qgroupsRef.current.some((g) => g.id === sg.id)) ensureStudyGroupChatChannel(sg); });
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
          list.forEach((sg) => { if (sg?.id && !qgroupsRef.current.some((g) => g.id === sg.id)) ensureStudyGroupChatChannel(sg); });
        }
      }
    } catch {}
  }, [myEmail, isStudent, showArchivedStudyGroups, studyGroupSortBy, ensureStudyGroupChatChannel, qgroupsRef, selectedGroupIdRef, setSelectedGroupId]);

  useEffect(() => { void fetchStudyGroups(); }, [fetchStudyGroups]);

  const fetchStudyChannelMessages = useCallback(async (groupId: string) => {
    if (!groupId || !myEmail) return;
    try {
      const [msgRes, asgRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`),
        apiClient.fetch(`${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(myEmail)}`),
      ]);
      const asgList = asgRes.ok ? (await asgRes.json().catch(() => ({})))?.assignments || [] : [];
      const asgMap = new Map<string, any>(asgList.map((a: any) => [String(a.id), a]));
      if (msgRes.ok) {
        const rawMsgs = (await msgRes.json().catch(() => ({})))?.messages || [];
        const mapped = rawMsgs.map((m: any) => mapRawStudyOrDmMessage(m, groupId, asgMap));
        setStudyChannelMessagesByGroupId((prev) => ({ ...prev, [groupId]: mapped }));
      }
    } catch {}
  }, [myEmail]);

  const isStudyChannelActive = Boolean(
    activeGroup && !activeGroup.isDirect && ((activeGroup as any).isStudyChannel || studyGroups.some((sg) => sg.id === activeGroup.id))
  );

  useEffect(() => {
    if (!isStudyChannelActive || !activeGroup?.id) return;
    void fetchStudyChannelMessages(activeGroup.id);
    const timer = window.setInterval(() => void fetchStudyChannelMessages(activeGroup.id), 4500);
    return () => window.clearInterval(timer);
  }, [isStudyChannelActive, activeGroup?.id, fetchStudyChannelMessages]);

  const effectiveActiveGroup = useMemo(() => {
    if (!activeGroup || !isStudyChannelActive) return activeGroup;
    if (!Object.prototype.hasOwnProperty.call(studyChannelMessagesByGroupId, activeGroup.id)) return activeGroup;
    return { ...activeGroup, messages: studyChannelMessagesByGroupId[activeGroup.id] || [] };
  }, [activeGroup, isStudyChannelActive, studyChannelMessagesByGroupId]);

  useEffect(() => {
    const onStudyRefresh = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.deletedGroupId) {
        const delId = String(detail.deletedGroupId);
        setStudyGroups((prev) => prev.filter((sg) => sg.id !== delId));
        setQgroups((prev) => prev.filter((g) => g.id !== delId));
        if (selectedStudyGroupIdRef.current === delId) setSelectedStudyGroupId('');
        if (selectedGroupIdRef.current === delId) setSelectedGroupId('');
      }
      if (detail?.group?.id) {
        setStudyGroups((prev) => [detail.group, ...prev.filter((sg) => sg.id !== detail.group.id)]);
        setQgroups((prev) =>
          prev.map((g) =>
            g.id === detail.group.id
              ? { ...g, name: detail.group.name || g.name, code: detail.group.joinCode || g.code, department: detail.group.subject || g.department, description: detail.group.description ?? g.description, memberCount: detail.group.memberCount ?? g.memberCount }
              : g
          )
        );
      }
      void fetchStudyGroups();
      if (activeGroup?.id && isStudyChannelActive) void fetchStudyChannelMessages(activeGroup.id);
      if (detail?.group?.id && detail?.membershipStatus !== 'pending' && detail?.select !== false) {
        ensureStudyGroupChatChannel(detail.group);
        setSelectedStudyGroupId(detail.group.id);
        setSelectedGroupId(detail.group.id);
        void fetchStudyChannelMessages(detail.group.id);
        setOpenCreateStudyModal(false);
      }
    };
    window.addEventListener('quanta:study-groups-sync', onStudyRefresh);
    return () => window.removeEventListener('quanta:study-groups-sync', onStudyRefresh);
  }, [fetchStudyGroups, fetchStudyChannelMessages, activeGroup?.id, isStudyChannelActive, selectedGroupIdRef, setSelectedGroupId, setQgroups, ensureStudyGroupChatChannel]);

  const activeStudyGroupMeta = useMemo<StudyGroupSummary | null>(() => {
    if (!activeGroup || !isStudyChannelActive) return null;
    return (
      studyGroups.find((sg) => sg.id === activeGroup.id) || {
        id: activeGroup.id, name: activeGroup.name, subject: activeGroup.department,
        description: activeGroup.description, joinCode: activeGroup.code,
        lecturerEmail: activeGroup.ownerEmail, lecturerName: activeGroup.ownerName, memberCount: activeGroup.memberCount,
      }
    );
  }, [activeGroup, isStudyChannelActive, studyGroups]);

  const studyActions = useQGroupStudyActions({
    isStudent, currentUser, selectedGroupIdRef, selectedStudyGroupIdRef, qgroupsRef,
    setStudyGroups, setStudyChannelMessagesByGroupId, setQgroups, setSelectedStudyGroupId,
    setSelectedGroupId, setShowMobileChat, setMenuGroupId, setConfirmDialog, setSebAttempt,
    onTogglePinConversation, onShowToast,
  });

  return {
    studyGroups, setStudyGroups, publicStudyGroups,
    selectedStudyGroupId, setSelectedStudyGroupId,
    showArchivedStudyGroups, setShowArchivedStudyGroups,
    studyGroupSortBy, setStudyGroupSortBy,
    openCreateStudyModal, setOpenCreateStudyModal,
    studySettingsTarget, setStudySettingsTarget,
    studySettingsInitialTab, setStudySettingsInitialTab,
    isStudyHistoryOpen, setIsStudyHistoryOpen,
    studyHistoryTargetAssignmentId, setStudyHistoryTargetAssignmentId,
    studyHistoryTargetAttemptId, setStudyHistoryTargetAttemptId,
    sebAttempt, setSebAttempt, liveMonitorTarget, setLiveMonitorTarget,
    isStudyChannelActive, effectiveActiveGroup, activeStudyGroupMeta,
    ensureStudyGroupChatChannel, fetchStudyGroups, fetchStudyChannelMessages,
    ...studyActions,
  };
}
