import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { realtimeClient } from '../../services/realtimeClient';
import type { FriendRequest, QGroup, QGroupMessage, UserProfile } from '../../types';
import { mergeServerAndLocalMessages } from '../qgroup/qgroupHelpers';
import { isGroupMuted, toggleGroupMute } from '../../utils/notificationPrefs';
import {
  buildStudentActiveChatInfo,
  mapDirectContactToQGroup,
  mapRawStudyOrDmMessage,
  mapStudentFriendRequests,
  mapStudyGroupToQGroup,
  type StudentSocialContactRaw,
  type StudentStudyGroupRaw,
} from './studentQGroupHelpers';
import { useStudentSocialMessaging } from './useStudentSocialMessaging';
import { useStudentSocialFriends } from './useStudentSocialFriends';

export interface PeerDirectoryItem {
  email: string;
  name: string;
  title?: string;
  dept?: string;
  groupName?: string;
  role?: string;
}

export function useStudentSocialWorkspace(
  currentUser: UserProfile,
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void
) {
  const myEmail = (currentUser.email || '').trim().toLowerCase();
  const myName = currentUser.fullName || myEmail.split('@')[0] || 'Sinh viên';

  const [loading, setLoading] = useState(true);
  const [studyGroupsRaw, setStudyGroupsRaw] = useState<StudentStudyGroupRaw[]>([]);
  const [publicGroupsRaw, setPublicGroupsRaw] = useState<StudentStudyGroupRaw[]>([]);
  const [contactsRaw, setContactsRaw] = useState<StudentSocialContactRaw[]>([]);
  const [peers, setPeers] = useState<PeerDirectoryItem[]>([]);
  const [friendRequests, setFriendRequests] = useState<FriendRequest[]>([]);
  const [sentFriendRequests, setSentFriendRequests] = useState<FriendRequest[]>([]);

  const [selectedKind, setSelectedKind] = useState<'study' | 'dm' | null>(() => {
    try {
      return (sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim() ? 'study' : null;
    } catch {
      return null;
    }
  });
  const [selectedTargetId, setSelectedTargetId] = useState<string>(() => {
    try {
      return (sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim();
    } catch {
      return '';
    }
  });
  const [messagesByKey, setMessagesByKey] = useState<Record<string, QGroupMessage[]>>({});
  const [membersByGroupId, setMembersByGroupId] = useState<Record<string, string[]>>({});
  const [memberProfilesByGroupId, setMemberProfilesByGroupId] = useState<Record<string, PeerDirectoryItem[]>>({});
  const [assignmentsByGroupId, setAssignmentsByGroupId] = useState<Record<string, any[]>>({});

  const [filterTab, setFilterTab] = useState<'all' | 'unread' | 'invitations' | 'groups' | 'friends'>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [starredIds, setStarredIds] = useState<string[]>([]);
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(() => {
    try {
      const raw = localStorage.getItem(`quizgen_student_hidden_${myEmail}`);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? new Set(parsed.map(String)) : new Set();
    } catch {
      return new Set();
    }
  });
  const [pinnedLocalIds, setPinnedLocalIds] = useState<string[]>([]);

  const [friendEmailInput, setFriendEmailInput] = useState('');
  const [friendLookupStatus, setFriendLookupStatus] = useState<'idle' | 'searching' | 'found' | 'not_found'>('idle');
  const [friendLookedUpUser, setFriendLookedUpUser] = useState<any>(null);
  const [selectedFriendsToInvite, setSelectedFriendsToInvite] = useState<
    Array<{ email: string; fullName: string; academicTitle?: string }>
  >([]);

  const [replyingToMessage, setReplyingToMessage] = useState<QGroupMessage | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');

  const selectedRef = useRef({ kind: selectedKind, id: selectedTargetId });
  selectedRef.current = { kind: selectedKind, id: selectedTargetId };

  const loadStudyMessages = useCallback(
    async (groupId: string) => {
      if (!groupId) return;
      try {
        const [msgRes, asgRes, memRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`),
          apiClient.fetch(
            `${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(myEmail)}`
          ),
          apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/members`),
        ]);
        const asgList = asgRes.ok ? (await asgRes.json())?.assignments || [] : [];
        setAssignmentsByGroupId((prev) => ({ ...prev, [groupId]: asgList }));
        const asgMap = new Map<string, any>(asgList.map((a: any) => [String(a.id), a]));

        if (msgRes.ok) {
          const rawMsgs = (await msgRes.json())?.messages || [];
          const mapped = rawMsgs.map((m: any) => mapRawStudyOrDmMessage(m, groupId, asgMap));
          setMessagesByKey((prev) => ({
            ...prev,
            [groupId]: mergeServerAndLocalMessages(mapped, prev[groupId] || [], Date.now(), groupId),
          }));
        }
        if (memRes.ok) {
          const memPayload = await memRes.json();
          const mRows = memPayload?.members || [];
          const lec = memPayload?.lecturer || null;
          const profileItems: PeerDirectoryItem[] = [];
          const emails: string[] = [];
          if (lec?.email) {
            const lecEm = String(lec.email).trim().toLowerCase();
            emails.push(lecEm);
            profileItems.push({
              email: lecEm,
              name: String(lec.name || lecEm.split('@')[0]),
              title: String(lec.title || 'Giảng viên'),
              dept: 'Giảng viên lớp học',
              role: 'lecturer',
            });
          }
          mRows
            .filter((m: any) => m.status === 'approved')
            .forEach((m: any) => {
              const em = String(m.studentEmail || '').trim().toLowerCase();
              if (!em || emails.includes(em)) return;
              emails.push(em);
              const isCoLec = m.memberRole === 'co_lecturer';
              profileItems.push({
                email: em,
                name: String(m.studentName || em.split('@')[0]),
                title: isCoLec ? 'Đồng Giảng viên' : m.studentCode ? `MSSV: ${m.studentCode}` : 'Sinh viên',
                dept: isCoLec ? 'Giảng viên' : 'Học viên lớp',
                role: isCoLec ? 'lecturer' : 'student',
              });
            });
          setMembersByGroupId((prev) => ({ ...prev, [groupId]: emails }));
          setMemberProfilesByGroupId((prev) => ({ ...prev, [groupId]: profileItems }));
        }
      } catch {}
    },
    [myEmail]
  );

  const loadOverview = useCallback(async () => {
    if (!myEmail) return;
    try {
      const [myRes, pubRes, socialRes, dirRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/groups/my?student_email=${encodeURIComponent(myEmail)}`),
        apiClient.fetch(`${API_BASE}/student/groups/public?student_email=${encodeURIComponent(myEmail)}`),
        apiClient.fetch(`${API_BASE}/student/social/overview`),
        apiClient.fetch(`${API_BASE}/student/social/directory`),
      ]);
      let nextStudy: StudentStudyGroupRaw[] = [];
      let nextContacts: StudentSocialContactRaw[] = [];
      if (myRes.ok) {
        nextStudy = (await myRes.json())?.groups || [];
        setStudyGroupsRaw(nextStudy);
      }
      if (pubRes.ok) {
        setPublicGroupsRaw((await pubRes.json())?.groups || []);
      }
      if (socialRes.ok) {
        const sData = await socialRes.json();
        nextContacts = Array.isArray(sData?.contacts) ? sData.contacts : [];
        setContactsRaw(nextContacts);
        const mapped = mapStudentFriendRequests(
          sData?.friendRequests || [],
          sData?.sentFriendRequests || [],
          myEmail
        );
        setFriendRequests(mapped.incomingList);
        setSentFriendRequests(mapped.sentList);
      }
      if (dirRes.ok) {
        setPeers((await dirRes.json())?.peers || []);
      }

      let pendingGid = '';
      try {
        pendingGid = (sessionStorage.getItem('quizgen_pending_study_group_id') || '').trim();
        if (pendingGid) sessionStorage.removeItem('quizgen_pending_study_group_id');
      } catch {}

      if (pendingGid) {
        setSelectedKind('study');
        setSelectedTargetId(pendingGid);
        void loadStudyMessages(pendingGid);
      } else if (!selectedRef.current.id) {
        const firstApproved = nextStudy.find((g) => g.myStatus !== 'pending') || nextStudy[0];
        if (firstApproved) {
          setSelectedKind('study');
          setSelectedTargetId(firstApproved.id);
        } else if (nextContacts[0]) {
          setSelectedKind('dm');
          setSelectedTargetId(`sdm::${nextContacts[0].partnerEmail}`);
        }
      }
    } catch {
    } finally {
      setLoading(false);
    }
  }, [myEmail, loadStudyMessages]);

  const loadDmMessages = useCallback(async (partnerEmail: string) => {
    const clean = partnerEmail.trim().toLowerCase();
    if (!clean) return;
    const key = `sdm::${clean}`;
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/social/dm/${encodeURIComponent(clean)}/messages`);
      if (res.ok) {
        const rawMsgs = (await res.json())?.messages || [];
        const mapped = rawMsgs.map((m: any) => mapRawStudyOrDmMessage(m, key, new Map()));
        setMessagesByKey((prev) => ({
          ...prev,
          [key]: mergeServerAndLocalMessages(mapped, prev[key] || [], Date.now(), key),
        }));
        setContactsRaw((prev) =>
          prev.map((c) => (c.partnerEmail.toLowerCase() === clean ? { ...c, unreadCount: 0 } : c))
        );
      }
    } catch {}
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (selectedKind === 'study' && selectedTargetId) {
      void loadStudyMessages(selectedTargetId);
    } else if (selectedKind === 'dm' && selectedTargetId.startsWith('sdm::')) {
      void loadDmMessages(selectedTargetId.slice(5));
    }
  }, [selectedKind, selectedTargetId, loadStudyMessages, loadDmMessages]);

  useEffect(() => {
    const onStudyRefresh = () => {
      void loadOverview();
      if (selectedRef.current.kind === 'study' && selectedRef.current.id) {
        void loadStudyMessages(selectedRef.current.id);
      } else if (selectedRef.current.kind === 'dm' && selectedRef.current.id.startsWith('sdm::')) {
        void loadDmMessages(selectedRef.current.id.slice(5));
      }
    };
    const onOpenDm = (ev: Event) => {
      const targetEmail = String((ev as CustomEvent)?.detail?.email || '').trim().toLowerCase();
      if (!targetEmail) return;
      setSelectedKind('dm');
      setSelectedTargetId(`sdm::${targetEmail}`);
      void loadOverview();
      void loadDmMessages(targetEmail);
    };
    const onOpenStudyGroup = (ev: Event) => {
      const gid = String((ev as CustomEvent)?.detail?.groupId || '').trim();
      if (!gid) return;
      setSelectedKind('study');
      setSelectedTargetId(gid);
      void loadOverview();
      void loadStudyMessages(gid);
    };
    const unsubRt = realtimeClient.subscribe((ev) => {
      if (ev?.type === 'qgroup.updated' || ev?.type === 'study.assignment.created') onStudyRefresh();
    });
    window.addEventListener('quanta:study-groups-sync', onStudyRefresh);
    window.addEventListener('quizgen:student-open-dm', onOpenDm);
    window.addEventListener('quizgen:student-open-study-group', onOpenStudyGroup);
    return () => {
      unsubRt();
      window.removeEventListener('quanta:study-groups-sync', onStudyRefresh);
      window.removeEventListener('quizgen:student-open-dm', onOpenDm);
      window.removeEventListener('quizgen:student-open-study-group', onOpenStudyGroup);
    };
  }, [loadDmMessages, loadOverview, loadStudyMessages]);

  const approvedStudyGroups = useMemo(
    () => studyGroupsRaw.filter((g) => g.myStatus !== 'pending'),
    [studyGroupsRaw]
  );

  const dmQGroups: QGroup[] = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return contactsRaw
      .filter((c) => !q || c.partnerName.toLowerCase().includes(q) || c.partnerEmail.toLowerCase().includes(q))
      .filter((c) => (filterTab === 'unread' ? Number(c.unreadCount || 0) > 0 : true))
      .map((c) => {
        const key = `sdm::${c.partnerEmail.toLowerCase()}`;
        const g = mapDirectContactToQGroup(c, myEmail, messagesByKey[key] || []);
        g.muted = isGroupMuted(g.id, myEmail);
        g.isPinned = pinnedLocalIds.includes(g.id);
        return g;
      });
  }, [contactsRaw, filterTab, messagesByKey, myEmail, pinnedLocalIds, searchQuery]);

  const filteredSidebarStudyGroups = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return approvedStudyGroups.filter(
      (sg) =>
        !hiddenIds.has(sg.id) &&
        (!q || sg.name.toLowerCase().includes(q) || (sg.subject || '').toLowerCase().includes(q) || (sg.joinCode || '').toLowerCase().includes(q))
    );
  }, [approvedStudyGroups, hiddenIds, searchQuery]);

  const activeGroup: QGroup | null = useMemo(() => {
    if (!selectedTargetId) return null;
    if (selectedKind === 'dm') return dmQGroups.find((g) => g.id === selectedTargetId) || null;
    const sg = studyGroupsRaw.find((g) => g.id === selectedTargetId);
    if (!sg) return null;
    const qg = mapStudyGroupToQGroup(sg, messagesByKey[sg.id] || [], membersByGroupId[sg.id] || []);
    qg.muted = isGroupMuted(qg.id, myEmail);
    qg.isPinned = pinnedLocalIds.includes(qg.id);
    return qg;
  }, [dmQGroups, membersByGroupId, messagesByKey, myEmail, pinnedLocalIds, selectedKind, selectedTargetId, studyGroupsRaw]);

  const activeInfo = useMemo(() => {
    if (!activeGroup) return null;
    const meta = activeGroup.isDirect ? null : studyGroupsRaw.find((g) => g.id === activeGroup.id);
    return buildStudentActiveChatInfo(activeGroup, meta, activeGroup.department);
  }, [activeGroup, studyGroupsRaw]);

  const messaging = useStudentSocialMessaging({
    activeGroup, assignmentsByGroupId, currentUser, myEmail, myName,
    replyingToMessage, setReplyingToMessage, setMessagesByKey, setEditingMessageId, onShowToast,
  });

  const friends = useStudentSocialFriends({
    currentUser, myEmail, myName, peers, friendEmailInput, friendLookedUpUser,
    setFriendLookedUpUser, setFriendLookupStatus, setSentFriendRequests, selectedTargetId, setSelectedKind,
    setSelectedTargetId, setMessagesByKey, loadOverview, onShowToast,
  });

  const toggleMute = useCallback((grp: QGroup) => {
    toggleGroupMute(grp.id, myEmail);
    setContactsRaw((prev) => [...prev]);
    setStudyGroupsRaw((prev) => [...prev]);
  }, [myEmail]);

  const toggleStar = useCallback((id: string) => {
    setStarredIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }, []);

  const togglePinConv = useCallback((grp: QGroup) => {
    setPinnedLocalIds((prev) => (prev.includes(grp.id) ? prev.filter((x) => x !== grp.id) : [...prev, grp.id]));
  }, []);

  const persistHiddenIds = useCallback((next: Set<string>) => {
    try {
      localStorage.setItem(`quizgen_student_hidden_${myEmail}`, JSON.stringify(Array.from(next)));
    } catch {}
  }, [myEmail]);

  return {
    myEmail, myName, loading, publicGroupsRaw, peers, memberProfilesByGroupId,
    dmQGroups, filteredSidebarStudyGroups, activeGroup, activeInfo,
    friendRequests, sentFriendRequests, selectedKind, selectedTargetId,
    setSelectedStudyGroup: (id: string) => { setSelectedKind('study'); setSelectedTargetId(id); },
    setSelectedDmGroup: (id: string) => { setSelectedKind('dm'); setSelectedTargetId(id); },
    filterTab, setFilterTab, searchQuery, setSearchQuery, starredIds, toggleStar, hiddenIds,
    hideGroup: (id: string) => setHiddenIds((prev) => { const n = new Set(prev).add(id); persistHiddenIds(n); return n; }),
    unhideGroup: (id: string) => setHiddenIds((prev) => { const n = new Set(prev); n.delete(id); persistHiddenIds(n); return n; }),
    toggleMute, togglePinConv, friendEmailInput, setFriendEmailInput, friendLookupStatus, friendLookedUpUser,
    clearLookedUpUser: () => { setFriendLookedUpUser(null); setFriendLookupStatus('idle'); },
    selectedFriendsToInvite, setSelectedFriendsToInvite,
    replyingToMessage, setReplyingToMessage, editingMessageId, setEditingMessageId, editText, setEditText,
    loadOverview, ...messaging, ...friends,
  };
}
