import { useCallback } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { FriendRequest, QGroupMessage, UserProfile } from '../../types';
import { isExcludedAdminAccount } from '../qgroup/chatUtils';
import type { PeerDirectoryItem } from './useStudentSocialWorkspace';

export function useStudentSocialFriends(params: {
  currentUser: UserProfile;
  myEmail: string;
  myName: string;
  peers: PeerDirectoryItem[];
  friendEmailInput: string;
  friendLookedUpUser: any;
  setFriendLookedUpUser: (u: any) => void;
  setFriendLookupStatus: (s: 'idle' | 'searching' | 'found' | 'not_found') => void;
  setSentFriendRequests: React.Dispatch<React.SetStateAction<FriendRequest[]>>;
  selectedTargetId: string;
  setSelectedKind: (k: 'study' | 'dm' | null) => void;
  setSelectedTargetId: (id: string) => void;
  setMessagesByKey: React.Dispatch<React.SetStateAction<Record<string, QGroupMessage[]>>>;
  loadOverview: () => Promise<void>;
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}) {
  const {
    currentUser,
    myEmail,
    myName,
    peers,
    friendEmailInput,
    friendLookedUpUser,
    setFriendLookedUpUser,
    setFriendLookupStatus,
    setSentFriendRequests,
    selectedTargetId,
    setSelectedKind,
    setSelectedTargetId,
    setMessagesByKey,
    loadOverview,
    onShowToast,
  } = params;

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
    [currentUser.id, loadOverview, myEmail, myName, onShowToast, setSelectedKind, setSelectedTargetId]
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
    [peers, setFriendLookedUpUser, setFriendLookupStatus]
  );

  const sendFriendRequest = useCallback(
    async (overrideEmail?: string, overrideInfo?: { fullName?: string; academicTitle?: string; avatarUrl?: string }) => {
      const target = (overrideEmail || friendEmailInput || friendLookedUpUser?.email || '').trim().toLowerCase();
      if (!target) return false;
      const meta =
        overrideInfo ||
        peers.find((p) => p.email.toLowerCase() === target) ||
        friendLookedUpUser ||
        {};
      const targetName = (meta as any).fullName || (meta as any).name || target.split('@')[0];
      const optId = `opt-${Date.now()}-${target}`;
      const optEntry: FriendRequest = {
        id: optId,
        senderEmail: myEmail,
        senderName: myName,
        targetEmail: target,
        recipientEmail: target,
        requestedAt: new Date().toISOString(),
        status: 'pending',
      };
      setSentFriendRequests((prev) =>
        prev.some((r) => (r.recipientEmail || r.targetEmail || '').toLowerCase() === target) ? prev : [optEntry, ...prev]
      );
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target_email: target,
            target_name: targetName,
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
          return true;
        }
        setSentFriendRequests((prev) => prev.filter((r) => r.id !== optId));
        onShowToast?.('warning', 'Không gửi được lời mời', data?.detail || 'Vui lòng thử lại.');
        return false;
      } catch {
        setSentFriendRequests((prev) => prev.filter((r) => r.id !== optId));
        onShowToast?.('error', 'Không gửi được lời mời', 'Lỗi kết nối máy chủ.');
        return false;
      }
    },
    [currentUser.avatarUrl, friendEmailInput, friendLookedUpUser, loadOverview, myEmail, myName, onShowToast, peers, setSentFriendRequests]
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
    [loadOverview, onShowToast, selectedTargetId, setSelectedKind, setSelectedTargetId]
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
    [loadOverview, onShowToast, selectedTargetId, setSelectedKind, setSelectedTargetId]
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
    [loadOverview, onShowToast, setMessagesByKey]
  );

  return {
    joinStudyGroupByCode,
    lookupUserForFriend,
    sendFriendRequest,
    respondFriendRequest,
    cancelSentRequest,
    unfriendPartner,
    leaveStudyGroup,
    clearDmHistory,
  };
}
