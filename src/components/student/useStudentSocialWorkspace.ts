import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { realtimeClient } from '../../services/realtimeClient';
import type { FriendRequest, QGroup, QGroupAttachment, QGroupMessage, UserProfile } from '../../types';
import { isExcludedAdminAccount } from '../qgroup/chatUtils';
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

  // Lookup / Friend modal states
  const [friendEmailInput, setFriendEmailInput] = useState('');
  const [friendLookupStatus, setFriendLookupStatus] = useState<'idle' | 'searching' | 'found' | 'not_found'>('idle');
  const [friendLookedUpUser, setFriendLookedUpUser] = useState<any>(null);
  const [selectedFriendsToInvite, setSelectedFriendsToInvite] = useState<
    Array<{ email: string; fullName: string; academicTitle?: string }>
  >([]);

  // Composer message state
  const [replyingToMessage, setReplyingToMessage] = useState<QGroupMessage | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');

  const selectedRef = useRef({ kind: selectedKind, id: selectedTargetId });
  selectedRef.current = { kind: selectedKind, id: selectedTargetId };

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
  }, [myEmail]);

  const loadStudyMessages = useCallback(
    async (groupId: string) => {
      if (!groupId) return;
      try {
        const [msgRes, asgRes, memRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`),
          apiClient.fetch(
            `${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(
              myEmail
            )}`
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
    window.addEventListener('quizgen:study-groups-refresh', onStudyRefresh);
    window.addEventListener('quizgen:student-open-dm', onOpenDm);
    window.addEventListener('quizgen:student-open-study-group', onOpenStudyGroup);
    return () => {
      unsubRt();
      window.removeEventListener('quizgen:study-groups-refresh', onStudyRefresh);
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
    if (selectedKind === 'dm') {
      return dmQGroups.find((g) => g.id === selectedTargetId) || null;
    }
    const sg = studyGroupsRaw.find((g) => g.id === selectedTargetId);
    if (!sg) return null;
    const msgs = messagesByKey[sg.id] || [];
    const mems = membersByGroupId[sg.id] || [];
    const qg = mapStudyGroupToQGroup(sg, msgs, mems);
    qg.muted = isGroupMuted(qg.id, myEmail);
    qg.isPinned = pinnedLocalIds.includes(qg.id);
    return qg;
  }, [dmQGroups, membersByGroupId, messagesByKey, myEmail, pinnedLocalIds, selectedKind, selectedTargetId, studyGroupsRaw]);

  const activeInfo = useMemo(() => {
    if (!activeGroup) return null;
    const meta = activeGroup.isDirect ? null : studyGroupsRaw.find((g) => g.id === activeGroup.id);
    return buildStudentActiveChatInfo(activeGroup, meta, activeGroup.department);
  }, [activeGroup, studyGroupsRaw]);

  const joinStudyGroupByCode = useCallback(
    async (rawInput: string) => {
      let raw = rawInput.trim();
      if (/^https?:\/\//i.test(raw)) {
        try {
          const parsed = new URL(raw);
          for (const [k, v] of parsed.searchParams.entries()) {
            if (k.toLowerCase() === 'joinstudygroup' || k.toLowerCase() === 'joingroup') {
              raw = v;
              break;
            }
          }
        } catch {}
      }
      const cleanCode = raw.replace(/^#+/, '').trim().toUpperCase();
      if (!cleanCode) return false;
      const res = await apiClient.fetch(`${API_BASE}/student/groups/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          join_code: cleanCode,
          student_id: currentUser.id,
          student_email: myEmail,
          student_name: myName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        onShowToast?.('error', 'Không tham gia được lớp', data?.detail || 'Mã lớp không hợp lệ.');
        return false;
      }
      onShowToast?.(
        'success',
        'Đã vào lớp học tập',
        data.status === 'pending' ? 'Đã gửi yêu cầu chờ Giảng viên duyệt.' : `Chào mừng bạn tham gia ${data.group?.name || cleanCode}.`
      );
      await loadOverview();
      if (data.group?.id && data.status !== 'pending') {
        setSelectedKind('study');
        setSelectedTargetId(data.group.id);
      }
      return true;
    },
    [currentUser.id, loadOverview, myEmail, myName, onShowToast]
  );

  const sendMessage = useCallback(
    async (text: string, sentAttachments: QGroupAttachment[] = []) => {
      if (!activeGroup) return;
      const cleanText = text.trim();
      if (!cleanText && sentAttachments.length === 0) return;

      const replyPayload = replyingToMessage
        ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: replyingToMessage.text || '' }
        : undefined;

      const itemsToSend: Array<{ text: string; att?: QGroupAttachment }> =
        sentAttachments.length > 0
          ? sentAttachments.map((att, idx) => ({ text: idx === 0 ? cleanText : '', att }))
          : [{ text: cleanText }];

      const targetGroupId = activeGroup.id;
      const isDirectChat = Boolean(activeGroup.isDirect && activeGroup.directPartnerEmail);
      const partnerEmail = isDirectChat ? String(activeGroup.directPartnerEmail || '').toLowerCase() : '';
      const partnerName = activeGroup.directPartnerName || activeGroup.name;
      const partnerTitle = activeGroup.department || 'Sinh viên';
      const partnerAvatarUrl = activeGroup.directPartnerAvatarUrl || '';
      setReplyingToMessage(null);

      for (const item of itemsToSend) {
        const clientMsgId = `opt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
        const optimisticMsg: QGroupMessage = {
          id: clientMsgId,
          groupId: targetGroupId,
          roomId: targetGroupId,
          senderEmail: myEmail,
          senderName: myName,
          senderTitle: 'Sinh viên',
          senderAvatarUrl: currentUser.avatarUrl || '',
          text: item.text,
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          attachment: item.att,
          attachments: item.att ? [item.att] : undefined,
          replyTo: replyPayload,
          deliveryStatus: 'sending',
          _clientSentAt: Date.now(),
        };
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: [...(prev[targetGroupId] || []), optimisticMsg],
        }));

        try {
          const url = isDirectChat
            ? `${API_BASE}/student/social/dm/${encodeURIComponent(partnerEmail)}/messages`
            : `${API_BASE}/student/groups/${encodeURIComponent(targetGroupId)}/messages`;
          const payload = isDirectChat
            ? {
                text: item.text,
                sender_name: myName,
                sender_title: 'Sinh viên',
                sender_avatar_url: currentUser.avatarUrl || '',
                partner_name: partnerName,
                partner_title: partnerTitle,
                partner_avatar_url: partnerAvatarUrl,
                attachment: item.att || null,
                reply_to: replyPayload || null,
              }
            : {
                text: item.text,
                sender_name: myName,
                sender_title: 'Sinh viên',
                sender_avatar_url: currentUser.avatarUrl || '',
                attachment: item.att || null,
                reply_to: replyPayload || null,
              };

          const res = await apiClient.fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          if (res.ok) {
            const data = await res.json();
            if (data?.message) {
              const asgMap = isDirectChat
                ? new Map<string, any>()
                : new Map<string, any>((assignmentsByGroupId[targetGroupId] || []).map((a: any) => [String(a.id), a]));
              const mapped: QGroupMessage = {
                ...mapRawStudyOrDmMessage(data.message, targetGroupId, asgMap),
                deliveryStatus: 'sent',
                _clientSentAt: Date.now(),
              };
              setMessagesByKey((prev) => {
                const cur = prev[targetGroupId] || [];
                const alreadyExists = cur.some((m) => m.id === mapped.id && m.id !== clientMsgId);
                const nextList = alreadyExists
                  ? cur
                      .filter((m) => m.id !== clientMsgId)
                      .map((m) => (m.id === mapped.id ? { ...m, deliveryStatus: 'sent' as const } : m))
                  : cur.map((m) => (m.id === clientMsgId ? mapped : m));
                return { ...prev, [targetGroupId]: nextList };
              });
            }
          } else {
            const err = await res.json().catch(() => ({}));
            const errMsg = err?.detail || 'Không gửi được tin nhắn.';
            setMessagesByKey((prev) => ({
              ...prev,
              [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
                m.id === clientMsgId ? { ...m, deliveryStatus: 'failed' as const, deliveryError: errMsg } : m
              ),
            }));
            onShowToast?.('error', 'Không gửi được tin nhắn', errMsg);
          }
        } catch {
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId
                ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Lỗi kết nối mạng' }
                : m
            ),
          }));
          onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi tin nhắn.');
        }
      }
    },
    [activeGroup, assignmentsByGroupId, currentUser.avatarUrl, myEmail, myName, onShowToast, replyingToMessage]
  );

  const sendOptimisticAttachmentMessage = useCallback(
    async (opts: {
      text: string;
      optimisticAtt: QGroupAttachment;
      uploadFn: () => Promise<QGroupAttachment | null>;
      onScrollBottom?: () => void;
    }) => {
      if (!activeGroup) return;
      const targetGroupId = activeGroup.id;
      const isDirectChat = Boolean(activeGroup.isDirect && activeGroup.directPartnerEmail);
      const partnerEmail = isDirectChat ? String(activeGroup.directPartnerEmail || '').toLowerCase() : '';
      const partnerName = activeGroup.directPartnerName || activeGroup.name;
      const partnerTitle = activeGroup.department || 'Sinh viên';
      const partnerAvatarUrl = activeGroup.directPartnerAvatarUrl || '';
      const replyPayload = replyingToMessage
        ? { id: replyingToMessage.id, senderName: replyingToMessage.senderName, text: replyingToMessage.text || '' }
        : undefined;
      setReplyingToMessage(null);

      const clientMsgId = `opt-att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const localPreview = opts.optimisticAtt.localPreviewUrl || opts.optimisticAtt.fileUrl;
      const optimisticMsg: QGroupMessage = {
        id: clientMsgId,
        groupId: targetGroupId,
        roomId: targetGroupId,
        senderEmail: myEmail,
        senderName: myName,
        senderTitle: 'Sinh viên',
        senderAvatarUrl: currentUser.avatarUrl || '',
        text: opts.text,
        timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
        attachment: opts.optimisticAtt,
        attachments: [opts.optimisticAtt],
        replyTo: replyPayload,
        deliveryStatus: 'uploading',
        uploadStage: opts.optimisticAtt.type === 'audio' ? 'Đang gửi tin nhắn thoại...' : 'Đang tải tệp...',
        _clientSentAt: Date.now(),
      };

      setMessagesByKey((prev) => ({
        ...prev,
        [targetGroupId]: [...(prev[targetGroupId] || []), optimisticMsg],
      }));
      opts.onScrollBottom?.();

      try {
        const uploadedAtt = await opts.uploadFn();
        if (!uploadedAtt) {
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId
                ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Không tải được tệp lên máy chủ.' }
                : m
            ),
          }));
          return;
        }

        const finalAtt: QGroupAttachment = {
          ...uploadedAtt,
          localPreviewUrl: localPreview,
        };
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
            m.id === clientMsgId
              ? { ...m, deliveryStatus: 'sending' as const, uploadStage: 'Đang gửi...' }
              : m
          ),
        }));

        const url = isDirectChat
          ? `${API_BASE}/student/social/dm/${encodeURIComponent(partnerEmail)}/messages`
          : `${API_BASE}/student/groups/${encodeURIComponent(targetGroupId)}/messages`;
        const payload = isDirectChat
          ? {
              text: opts.text,
              sender_name: myName,
              sender_title: 'Sinh viên',
              sender_avatar_url: currentUser.avatarUrl || '',
              partner_name: partnerName,
              partner_title: partnerTitle,
              partner_avatar_url: partnerAvatarUrl,
              attachment: uploadedAtt,
              reply_to: replyPayload || null,
            }
          : {
              text: opts.text,
              sender_name: myName,
              sender_title: 'Sinh viên',
              sender_avatar_url: currentUser.avatarUrl || '',
              attachment: uploadedAtt,
              reply_to: replyPayload || null,
            };

        const res = await apiClient.fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (res.ok) {
          const data = await res.json();
          if (data?.message) {
            const asgMap = isDirectChat
              ? new Map<string, any>()
              : new Map<string, any>((assignmentsByGroupId[targetGroupId] || []).map((a: any) => [String(a.id), a]));
            const baseMapped = mapRawStudyOrDmMessage(data.message, targetGroupId, asgMap);
            const mapped: QGroupMessage = {
              ...baseMapped,
              attachment: baseMapped.attachment ? { ...baseMapped.attachment, localPreviewUrl: localPreview } : finalAtt,
              deliveryStatus: 'sent',
              _clientSentAt: Date.now(),
            };
            setMessagesByKey((prev) => {
              const cur = prev[targetGroupId] || [];
              const alreadyExists = cur.some((m) => m.id === mapped.id && m.id !== clientMsgId);
              const nextList = alreadyExists
                ? cur
                    .filter((m) => m.id !== clientMsgId)
                    .map((m) => (m.id === mapped.id ? { ...m, deliveryStatus: 'sent' as const } : m))
                : cur.map((m) => (m.id === clientMsgId ? mapped : m));
              return { ...prev, [targetGroupId]: nextList };
            });
          }
        } else {
          const err = await res.json().catch(() => ({}));
          const errMsg = err?.detail || 'Không gửi được tin nhắn.';
          setMessagesByKey((prev) => ({
            ...prev,
            [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
              m.id === clientMsgId ? { ...m, deliveryStatus: 'failed' as const, deliveryError: errMsg } : m
            ),
          }));
          onShowToast?.('error', 'Không gửi được tin nhắn', errMsg);
        }
      } catch {
        setMessagesByKey((prev) => ({
          ...prev,
          [targetGroupId]: (prev[targetGroupId] || []).map((m) =>
            m.id === clientMsgId
              ? { ...m, deliveryStatus: 'failed' as const, deliveryError: 'Lỗi kết nối mạng' }
              : m
          ),
        }));
        onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi tin nhắn.');
      }
    },
    [activeGroup, assignmentsByGroupId, currentUser.avatarUrl, myEmail, myName, onShowToast, replyingToMessage]
  );

  const lookupUserForFriend = useCallback(
    async (rawVal: string) => {
      const clean = rawVal.trim().toLowerCase().replace(/^@/, '');
      if (!clean || isExcludedAdminAccount(clean)) {
        setFriendLookedUpUser(null);
        setFriendLookupStatus('idle');
        return;
      }
      setFriendLookupStatus('searching');
      const peerMatch = peers.find(
        (p) => p.email.toLowerCase() === clean || p.email.split('@')[0] === clean || p.name.toLowerCase() === clean
      );
      if (peerMatch) {
        setFriendLookedUpUser({
          email: peerMatch.email,
          fullName: peerMatch.name,
          academicTitle: peerMatch.title || 'Sinh viên',
          department: peerMatch.dept || 'Lớp học tập',
          role: peerMatch.role || 'student',
        });
        setFriendLookupStatus('found');
        return;
      }
      try {
        // Học sinh/Sinh viên chỉ tìm kiếm bạn học toàn hệ thống (role=student);
        // Giảng viên trong lớp đã nằm sẵn trong `peers` ở trên.
        const endpoint =
          clean.includes('@') && clean.includes('.')
            ? `${API_BASE}/auth/users/lookup?email=${encodeURIComponent(clean)}&role=student`
            : `${API_BASE}/auth/users/search?q=${encodeURIComponent(clean)}&role=student`;
        const res = await apiClient.fetch(endpoint);
        if (res.ok) {
          const data = await res.json();
          const candidate = data?.exists && data?.user ? data.user : Array.isArray(data) ? data[0] : null;
          if (
            candidate &&
            String(candidate.role || '').toLowerCase() === 'student' &&
            !isExcludedAdminAccount(candidate.email, candidate.fullName, candidate.academicTitle, candidate.role)
          ) {
            setFriendLookedUpUser(candidate);
            setFriendLookupStatus('found');
            return;
          }
        }
      } catch {}
      setFriendLookedUpUser(null);
      setFriendLookupStatus('not_found');
    },
    [peers]
  );

  const sendFriendRequest = useCallback(
    async (overrideEmail?: string, overrideInfo?: { fullName?: string; academicTitle?: string; avatarUrl?: string }) => {
      const target = (overrideEmail || friendEmailInput || friendLookedUpUser?.email || '').trim().toLowerCase();
      if (!target) return;
      const meta =
        overrideInfo ||
        peers.find((p) => p.email.toLowerCase() === target) ||
        friendLookedUpUser ||
        {};
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target_email: target,
          target_name: (meta as any).fullName || (meta as any).name || target.split('@')[0],
          target_title: (meta as any).academicTitle || (meta as any).title || 'Sinh viên',
          target_avatar_url: (meta as any).avatarUrl || '',
          sender_name: myName,
          sender_title: 'Sinh viên',
          sender_avatar_url: currentUser.avatarUrl || '',
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        onShowToast?.(
          'success',
          data.status === 'accepted' ? 'Đã kết nối' : 'Đã gửi lời mời kết bạn',
          data.status === 'accepted' ? `Bạn và ${target} đã có thể nhắn tin 1-1.` : `Đã gửi lời mời tới ${target}.`
        );
        await loadOverview();
      } else {
        onShowToast?.('warning', 'Không gửi được lời mời', data?.detail || 'Vui lòng thử lại.');
      }
    },
    [currentUser.avatarUrl, friendEmailInput, friendLookedUpUser, loadOverview, myName, onShowToast, peers]
  );

  const respondFriendRequest = useCallback(
    async (req: FriendRequest, action: 'accept' | 'reject') => {
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/respond`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id: req.id, action }),
      });
      if (res.ok) {
        onShowToast?.(
          action === 'accept' ? 'success' : 'info',
          action === 'accept' ? 'Đã chấp nhận kết bạn' : 'Đã từ chối lời mời',
          req.senderName || req.senderEmail
        );
        await loadOverview();
      }
    },
    [loadOverview, onShowToast]
  );

  const cancelSentRequest = useCallback(
    async (reqId: string) => {
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request/${encodeURIComponent(reqId)}`, {
        method: 'DELETE',
      });
      if (res.ok) await loadOverview();
    },
    [loadOverview]
  );

  const unfriendPartner = useCallback(
    async (partnerEmail: string, partnerName?: string) => {
      const clean = partnerEmail.trim().toLowerCase();
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/${encodeURIComponent(clean)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        onShowToast?.('info', 'Đã hủy kết bạn', `Đã xóa kết nối với ${partnerName || clean}.`);
        if (selectedTargetId === `sdm::${clean}`) {
          setSelectedKind(null);
          setSelectedTargetId('');
        }
        await loadOverview();
      }
    },
    [loadOverview, onShowToast, selectedTargetId]
  );

  const mutateActiveMessage = useCallback(
    async (kind: 'edit' | 'delete' | 'pin' | 'react', msgId: string, extra?: string) => {
      if (!activeGroup) return;
      const base = activeGroup.isDirect && activeGroup.directPartnerEmail
        ? `${API_BASE}/student/social/dm/${encodeURIComponent(activeGroup.directPartnerEmail)}/messages/${encodeURIComponent(msgId)}`
        : `${API_BASE}/student/groups/${encodeURIComponent(activeGroup.id)}/messages/${encodeURIComponent(msgId)}`;

      if (kind === 'delete') {
        const res = await apiClient.fetch(base, { method: 'DELETE' });
        if (res.ok) {
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).filter((m) => m.id !== msgId),
          }));
        }
      } else if (kind === 'edit' && extra !== undefined) {
        const res = await apiClient.fetch(base, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: extra }),
        });
        if (res.ok) {
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, text: extra, isEdited: true } : m
            ),
          }));
          setEditingMessageId(null);
        }
      } else if (kind === 'pin') {
        if (!activeGroup.isDirect) {
          onShowToast?.('info', 'Quyền hạn lớp học', 'Chỉ Giảng viên mới có quyền ghim tin nhắn chung của lớp.');
          return;
        }
        const res = await apiClient.fetch(`${base}/pin`, { method: 'POST' });
        if (res.ok) {
          const data = await res.json();
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, isPinned: Boolean(data?.isPinned) } : m
            ),
          }));
        }
      } else if (kind === 'react' && extra) {
        const res = await apiClient.fetch(`${base}/react`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ emoji: extra }),
        });
        if (res.ok) {
          const data = await res.json();
          setMessagesByKey((prev) => ({
            ...prev,
            [activeGroup.id]: (prev[activeGroup.id] || []).map((m) =>
              m.id === msgId ? { ...m, reactions: data?.reactions || {} } : m
            ),
          }));
        }
      }
    },
    [activeGroup, onShowToast]
  );

  const toggleMute = useCallback(
    (grp: QGroup) => {
      toggleGroupMute(grp.id, myEmail);
      setContactsRaw((prev) => [...prev]);
      setStudyGroupsRaw((prev) => [...prev]);
    },
    [myEmail]
  );

  const toggleStar = useCallback((id: string) => {
    setStarredIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }, []);

  const togglePinConv = useCallback((grp: QGroup) => {
    setPinnedLocalIds((prev) => (prev.includes(grp.id) ? prev.filter((x) => x !== grp.id) : [...prev, grp.id]));
  }, []);

  const persistHiddenIds = useCallback(
    (next: Set<string>) => {
      try {
        localStorage.setItem(`quizgen_student_hidden_${myEmail}`, JSON.stringify(Array.from(next)));
      } catch {}
    },
    [myEmail]
  );

  const leaveStudyGroup = useCallback(
    async (groupId: string, groupName?: string) => {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/leave`, {
        method: 'POST',
      });
      if (res.ok) {
        onShowToast?.('info', 'Đã rời khỏi lớp học', `Bạn đã rời khỏi ${groupName || 'kênh học tập'}.`);
        if (selectedTargetId === groupId) {
          setSelectedKind(null);
          setSelectedTargetId('');
        }
        await loadOverview();
      } else {
        const data = await res.json().catch(() => ({}));
        onShowToast?.('warning', 'Không thể rời lớp', data?.detail || 'Vui lòng thử lại.');
      }
    },
    [loadOverview, onShowToast, selectedTargetId]
  );

  const clearDmHistory = useCallback(
    async (partnerEmail: string) => {
      const clean = partnerEmail.trim().toLowerCase();
      const res = await apiClient.fetch(`${API_BASE}/student/social/dm/${encodeURIComponent(clean)}/clear`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setMessagesByKey((prev) => ({ ...prev, [`sdm::${clean}`]: [] }));
        onShowToast?.('info', 'Đã xóa lịch sử trò chuyện', `Đã dọn sạch tin nhắn 1-1 với ${clean}.`);
        await loadOverview();
      }
    },
    [loadOverview, onShowToast]
  );

  return {
    myEmail,
    myName,
    loading,
    publicGroupsRaw,
    peers,
    memberProfilesByGroupId,
    dmQGroups,
    filteredSidebarStudyGroups,
    activeGroup,
    activeInfo,
    friendRequests,
    sentFriendRequests,
    selectedKind,
    selectedTargetId,
    setSelectedStudyGroup: (id: string) => {
      setSelectedKind('study');
      setSelectedTargetId(id);
    },
    setSelectedDmGroup: (id: string) => {
      setSelectedKind('dm');
      setSelectedTargetId(id);
    },
    filterTab,
    setFilterTab,
    searchQuery,
    setSearchQuery,
    starredIds,
    toggleStar,
    hiddenIds,
    hideGroup: (id: string) =>
      setHiddenIds((prev) => {
        const next = new Set(prev).add(id);
        persistHiddenIds(next);
        return next;
      }),
    unhideGroup: (id: string) =>
      setHiddenIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        persistHiddenIds(next);
        return next;
      }),
    leaveStudyGroup,
    clearDmHistory,
    toggleMute,
    togglePinConv,
    friendEmailInput,
    setFriendEmailInput,
    friendLookupStatus,
    friendLookedUpUser,
    clearLookedUpUser: () => {
      setFriendLookedUpUser(null);
      setFriendLookupStatus('idle');
    },
    selectedFriendsToInvite,
    setSelectedFriendsToInvite,
    lookupUserForFriend,
    sendFriendRequest,
    respondFriendRequest,
    cancelSentRequest,
    unfriendPartner,
    joinStudyGroupByCode,
    sendMessage,
    sendOptimisticAttachmentMessage,
    mutateActiveMessage,
    replyingToMessage,
    setReplyingToMessage,
    editingMessageId,
    setEditingMessageId,
    editText,
    setEditText,
    loadOverview,
  };
}
