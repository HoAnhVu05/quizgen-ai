import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { realtimeClient } from '../../services/realtimeClient';
import type { FriendRequest, QGroup, QGroupMessage, UserProfile } from '../../types';
import {
  mapDirectContactToQGroup,
  mapRawStudyOrDmMessage,
  mapStudentFriendRequests,
  type StudentSocialContactRaw,
} from '../student/studentQGroupHelpers';
import { isGroupMuted } from '../../utils/notificationPrefs';

export interface LecturerStudentPeer {
  email: string;
  name: string;
  title?: string;
  dept?: string;
  role?: string;
}

export function useLecturerStudentSocial(
  myEmail: string,
  currentUser: UserProfile | null | undefined,
  enabled: boolean,
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void
) {
  const [contactsRaw, setContactsRaw] = useState<StudentSocialContactRaw[]>([]);
  const [studentPeers, setStudentPeers] = useState<LecturerStudentPeer[]>([]);
  const [incomingStudentReqs, setIncomingStudentReqs] = useState<FriendRequest[]>([]);
  const [sentStudentReqs, setSentStudentReqs] = useState<FriendRequest[]>([]);
  const [dmMessagesById, setDmMessagesById] = useState<Record<string, QGroupMessage[]>>({});

  const myName = currentUser?.fullName || myEmail.split('@')[0] || 'Giảng viên';

  const loadStudentSocial = useCallback(async () => {
    if (!enabled || !myEmail) return;
    try {
      const [ovRes, dirRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/social/overview`),
        apiClient.fetch(`${API_BASE}/student/social/directory`),
      ]);
      if (ovRes.ok) {
        const sData = await ovRes.json();
        setContactsRaw(Array.isArray(sData?.contacts) ? sData.contacts : []);
        const mapped = mapStudentFriendRequests(
          sData?.friendRequests || [],
          sData?.sentFriendRequests || [],
          myEmail
        );
        setIncomingStudentReqs(mapped.incomingList.map((r) => ({ ...r, _isStudentSocial: true } as any)));
        setSentStudentReqs(mapped.sentList.map((r) => ({ ...r, _isStudentSocial: true } as any)));
      }
      if (dirRes.ok) {
        setStudentPeers((await dirRes.json())?.peers || []);
      }
    } catch {}
  }, [enabled, myEmail]);

  const loadDmMessages = useCallback(
    async (partnerEmail: string) => {
      if (!enabled || !partnerEmail) return;
      const clean = partnerEmail.trim().toLowerCase();
      const gid = `sdm::${clean}`;
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/social/dm/${encodeURIComponent(clean)}/messages`);
        if (res.ok) {
          const rows = (await res.json())?.messages || [];
          const mapped = rows.map((m: any) => mapRawStudyOrDmMessage(m, gid, new Map()));
          setDmMessagesById((prev) => ({ ...prev, [gid]: mapped }));
          setContactsRaw((prev) =>
            prev.map((c) => (c.partnerEmail.toLowerCase() === clean ? { ...c, unreadCount: 0 } : c))
          );
        }
      } catch {}
    },
    [enabled]
  );

  useEffect(() => {
    if (!enabled) return;
    void loadStudentSocial();
    const unsub = realtimeClient.subscribe((evt) => {
      if (evt?.type === 'qgroup.updated') {
        void loadStudentSocial();
      }
    });
    return () => unsub();
  }, [enabled, loadStudentSocial]);

  const studentDmGroups: QGroup[] = useMemo(() => {
    if (!enabled) return [];
    return contactsRaw.map((c) => {
      const gid = `sdm::${c.partnerEmail.toLowerCase()}`;
      const g = mapDirectContactToQGroup(c, myEmail, dmMessagesById[gid] || []);
      g.muted = isGroupMuted(g.id, myEmail);
      return g;
    });
  }, [contactsRaw, dmMessagesById, enabled, myEmail]);

  const sendStudentFriendRequest = useCallback(
    async (targetEmail: string, targetMeta?: { fullName?: string; academicTitle?: string; avatarUrl?: string }) => {
      const clean = targetEmail.trim().toLowerCase();
      if (!clean) return false;
      const targetName = targetMeta?.fullName || clean.split('@')[0];
      const optId = `opt-${Date.now()}-${clean}`;
      const optEntry = {
        id: optId,
        senderEmail: myEmail,
        senderName: myName,
        targetEmail: clean,
        recipientEmail: clean,
        requestedAt: new Date().toISOString(),
        status: 'pending' as const,
        _isStudentSocial: true,
      } as any;
      setSentStudentReqs((prev) =>
        prev.some((r) => (r.recipientEmail || r.targetEmail || '').toLowerCase() === clean) ? prev : [optEntry, ...prev]
      );
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target_email: clean,
            target_name: targetName,
            target_title: targetMeta?.academicTitle || 'Sinh viên',
            target_avatar_url: targetMeta?.avatarUrl || '',
            sender_name: myName,
            sender_title: currentUser?.academicTitle || 'Giảng viên',
            sender_avatar_url: currentUser?.avatarUrl || '',
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          onShowToast?.(
            'success',
            data.status === 'accepted' ? 'Đã kết nối với Sinh viên' : 'Đã gửi lời mời kết nối',
            `Đã gửi kết nối tới ${clean}.`
          );
          await loadStudentSocial();
          return true;
        }
        setSentStudentReqs((prev) => prev.filter((r) => r.id !== optId));
        onShowToast?.('warning', 'Không thể kết nối', data?.detail || 'Vui lòng thử lại.');
        return false;
      } catch {
        setSentStudentReqs((prev) => prev.filter((r) => r.id !== optId));
        onShowToast?.('error', 'Không thể kết nối', 'Lỗi kết nối máy chủ.');
        return false;
      }
    },
    [currentUser?.academicTitle, currentUser?.avatarUrl, loadStudentSocial, myEmail, myName, onShowToast]
  );

  const respondStudentFriendRequest = useCallback(
    async (req: FriendRequest, action: 'accept' | 'reject') => {
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/respond`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id: req.id, action }),
      });
      if (res.ok) {
        onShowToast?.(
          action === 'accept' ? 'success' : 'info',
          action === 'accept' ? 'Đã chấp nhận kết nối Sinh viên' : 'Đã từ chối lời mời',
          req.senderName || req.senderEmail
        );
        await loadStudentSocial();
      }
    },
    [loadStudentSocial, onShowToast]
  );

  const cancelStudentFriendRequest = useCallback(
    async (reqId: string) => {
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request/${encodeURIComponent(reqId)}`, {
        method: 'DELETE',
      });
      if (res.ok) await loadStudentSocial();
    },
    [loadStudentSocial]
  );

  const unfriendStudent = useCallback(
    async (partnerEmail: string, partnerName?: string) => {
      const clean = partnerEmail.trim().toLowerCase();
      const res = await apiClient.fetch(`${API_BASE}/student/social/friends/${encodeURIComponent(clean)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        onShowToast?.('info', 'Đã hủy kết nối 1-1', `Đã hủy kết nối với ${partnerName || clean}.`);
        await loadStudentSocial();
      }
    },
    [loadStudentSocial, onShowToast]
  );

  const sendStudentDmMessage = useCallback(
    async (partnerEmail: string, text: string, replyTo?: any, attachment?: any) => {
      const clean = partnerEmail.trim().toLowerCase();
      const gid = `sdm::${clean}`;
      const res = await apiClient.fetch(`${API_BASE}/student/social/dm/${encodeURIComponent(clean)}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: text.trim(),
          sender_name: myName,
          sender_title: currentUser?.academicTitle || 'Giảng viên',
          sender_avatar_url: currentUser?.avatarUrl || '',
          attachment: attachment || null,
          reply_to: replyTo || null,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data?.message) {
          const mapped = mapRawStudyOrDmMessage(data.message, gid, new Map());
          setDmMessagesById((prev) => ({ ...prev, [gid]: [...(prev[gid] || []), mapped] }));
        }
      }
    },
    [currentUser?.academicTitle, currentUser?.avatarUrl, myName]
  );

  const mutateStudentDmMessage = useCallback(
    async (partnerEmail: string, kind: 'edit' | 'delete' | 'pin' | 'react', msgId: string, extra?: string) => {
      const clean = partnerEmail.trim().toLowerCase();
      const gid = `sdm::${clean}`;
      const base = `${API_BASE}/student/social/dm/${encodeURIComponent(clean)}/messages/${encodeURIComponent(msgId)}`;
      if (kind === 'delete') {
        const res = await apiClient.fetch(base, { method: 'DELETE' });
        if (res.ok) setDmMessagesById((p) => ({ ...p, [gid]: (p[gid] || []).filter((m) => m.id !== msgId) }));
      } else if (kind === 'edit' && extra !== undefined) {
        const res = await apiClient.fetch(base, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: extra }),
        });
        if (res.ok) {
          setDmMessagesById((p) => ({
            ...p,
            [gid]: (p[gid] || []).map((m) => (m.id === msgId ? { ...m, text: extra, isEdited: true } : m)),
          }));
        }
      } else if (kind === 'pin') {
        const res = await apiClient.fetch(`${base}/pin`, { method: 'POST' });
        if (res.ok) {
          const data = await res.json();
          setDmMessagesById((p) => ({
            ...p,
            [gid]: (p[gid] || []).map((m) => (m.id === msgId ? { ...m, isPinned: Boolean(data?.isPinned) } : m)),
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
          setDmMessagesById((p) => ({
            ...p,
            [gid]: (p[gid] || []).map((m) => (m.id === msgId ? { ...m, reactions: data?.reactions || {} } : m)),
          }));
        }
      }
    },
    []
  );

  return {
    studentDmGroups,
    studentPeers,
    incomingStudentReqs,
    sentStudentReqs,
    loadStudentSocial,
    loadDmMessages,
    sendStudentFriendRequest,
    respondStudentFriendRequest,
    cancelStudentFriendRequest,
    unfriendStudent,
    sendStudentDmMessage,
    mutateStudentDmMessage,
  };
}
