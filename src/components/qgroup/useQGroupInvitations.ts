import { useState, useCallback, useEffect } from 'react';
import type { QGroup, QGroupInvitation, FriendRequest, UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { removeFromBlacklist } from './qgroupHelpers';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';

interface UseQGroupInvitationsParams {
  myEmail: string;
  myName: string;
  currentUser?: UserProfile | null;
  fetchQGroups: () => Promise<void>;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  setFilterTab: (tab: any) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupInvitations({
  myEmail,
  myName,
  currentUser,
  fetchQGroups,
  setSelectedGroupId,
  setShowMobileChat,
  setFilterTab,
  onShowToast,
}: UseQGroupInvitationsParams) {
  const [groupInvitations, setGroupInvitations] = useState<QGroupInvitation[]>([]);
  const [sentGroupInvitations, setSentGroupInvitations] = useState<QGroupInvitation[]>([]);
  const [locallyInvitedGroupMembers, setLocallyInvitedGroupMembers] = useState<Set<string>>(new Set());
  const [friendRequests, setFriendRequests] = useState<FriendRequest[]>([]);
  const [sentFriendRequests, setSentFriendRequests] = useState<FriendRequest[]>([]);
  const [acceptedFriendRequests, setAcceptedFriendRequests] = useState<FriendRequest[]>([]);
  const [invitationsTab, setInvitationsTab] = useState<'received' | 'sent' | 'groups'>('received');
  const [isInvitationsOpen, setIsInvitationsOpen] = useState(false);

  const fetchGroupInvitations = useCallback(async () => {
    const cleanEmail = normalizeAllowlistedAscii(myEmail, 160);
    if (!cleanEmail) return;
    try {
      const receivedUrl = new URL(`${API_BASE}/documents/qgroups/invitations`, window.location.origin);
      receivedUrl.searchParams.set('email', cleanEmail);
      receivedUrl.searchParams.set('type', 'received');
      const res = await apiClient.fetch(receivedUrl.toString());
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data))
          setGroupInvitations(data.filter((i: QGroupInvitation) => i?.status === 'pending'));
      }

      const sentUrl = new URL(`${API_BASE}/documents/qgroups/invitations`, window.location.origin);
      sentUrl.searchParams.set('email', cleanEmail);
      sentUrl.searchParams.set('type', 'sent');
      const resSent = await apiClient.fetch(sentUrl.toString());
      if (resSent.ok) {
        const dataSent = await resSent.json();
        if (Array.isArray(dataSent))
          setSentGroupInvitations(dataSent.filter((i: QGroupInvitation) => i?.status === 'pending'));
      }
    } catch {}
  }, [myEmail]);

  const fetchFriendRequests = useCallback(async () => {
    const cleanEmail = normalizeAllowlistedAscii(myEmail, 160);
    if (!cleanEmail) return;
    try {
      const inUrl = new URL(`${API_BASE}/documents/friend-requests`, window.location.origin);
      inUrl.searchParams.set('email', cleanEmail);
      inUrl.searchParams.set('type', 'received');
      const outUrl = new URL(`${API_BASE}/documents/friend-requests`, window.location.origin);
      outUrl.searchParams.set('email', cleanEmail);
      outUrl.searchParams.set('type', 'sent');
      const [resIn, resOut] = await Promise.all([
        apiClient.fetch(inUrl.toString()),
        apiClient.fetch(outUrl.toString()),
      ]);
      const acceptedMap = new Map<string, FriendRequest>();
      if (resIn.ok) {
        const data = await resIn.json();
        if (Array.isArray(data)) {
          setFriendRequests(data.filter((r: FriendRequest) => !r?.status || r?.status === 'pending'));
          data
            .filter((r: FriendRequest) => r?.status === 'accepted')
            .forEach((r: FriendRequest) => {
              const partner = (r.senderEmail || '').trim().toLowerCase();
              if (partner && !acceptedMap.has(partner)) acceptedMap.set(partner, r);
            });
        }
      }
      if (resOut.ok) {
        const dataOut = await resOut.json();
        if (Array.isArray(dataOut)) {
          setSentFriendRequests(dataOut.filter((r: FriendRequest) => !r?.status || r?.status === 'pending'));
          dataOut
            .filter((r: FriendRequest) => r?.status === 'accepted')
            .forEach((r: FriendRequest) => {
              const partner = (r.targetEmail || r.recipientEmail || '').trim().toLowerCase();
              if (partner) acceptedMap.set(partner, r);
            });
        }
      }
      const acceptedList = Array.from(acceptedMap.values()).sort((a: any, b: any) => {
        const ta = String(b?.respondedAt || b?.requestedAt || '');
        const tb = String(a?.respondedAt || a?.requestedAt || '');
        return ta.localeCompare(tb);
      });
      setAcceptedFriendRequests(acceptedList);
    } catch {}
  }, [myEmail]);

  const handleCancelFriendRequest = useCallback(async (reqId: string) => {
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'cancel_friend_request',
        requestId: reqId,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) {
        onShowToast('error', 'Lỗi', 'Không thể thu hồi lời mời kết bạn.');
        return;
      }
      setSentFriendRequests((prev) => prev.filter((r) => r.id !== reqId));
      onShowToast('info', 'Đã thu hồi', 'Đã thu hồi lời mời kết bạn.');
    } catch {
      onShowToast('error', 'Lỗi', 'Không thể thu hồi lời mời kết bạn.');
    }
  }, [sentGroupInvitations, onShowToast]);

  const handleAcceptFriendRequest = useCallback(async (req: FriendRequest) => {
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'respond_friend',
        requestId: req.id,
        decision: 'accept',
        userEmail: myEmail,
        userName: myName,
        userAvatarUrl: currentUser?.avatarUrl || '',
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        setFriendRequests((prev) => prev.filter((r) => r.id !== req.id));
        await fetchQGroups();
        onShowToast('success', 'Đã kết bạn thành công', req.senderName || req.senderEmail);
      }
    } catch {}
  }, [myEmail, myName, currentUser, fetchQGroups, onShowToast]);

  const handleRejectFriendRequest = useCallback(async (req: FriendRequest) => {
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'respond_friend',
        requestId: req.id,
        decision: 'reject',
        userEmail: myEmail,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        setFriendRequests((prev) => prev.filter((r) => r.id !== req.id));
        onShowToast('info', 'Đã từ chối', req.senderName || req.senderEmail);
      }
    } catch {}
  }, [myEmail, onShowToast]);

  const handleAcceptGroupInv = useCallback(async (inv: QGroupInvitation) => {
    try {
      removeFromBlacklist(myEmail, inv.groupId, inv.groupCode);
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'respond_invitation',
        invitationId: inv.id,
        decision: 'accept',
        userEmail: myEmail,
        userName: myName,
        userAvatarUrl: currentUser?.avatarUrl || '',
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        setGroupInvitations((prev) => prev.filter((i) => i.id !== inv.id));
        await fetchQGroups();
        setSelectedGroupId(inv.groupId);
        setShowMobileChat(true);
        setFilterTab('all');
        setIsInvitationsOpen(false);
        onShowToast('success', 'Đã tham gia nhóm', inv.groupName);
      }
    } catch {}
  }, [myEmail, myName, currentUser, fetchQGroups, setSelectedGroupId, setShowMobileChat, setFilterTab, onShowToast]);

  const handleRejectGroupInv = useCallback(async (inv: QGroupInvitation) => {
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'respond_invitation',
        invitationId: inv.id,
        decision: 'reject',
        userEmail: myEmail,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        setGroupInvitations((prev) => prev.filter((i) => i.id !== inv.id));
        onShowToast('info', 'Đã từ chối', inv.groupName);
      }
    } catch {}
  }, [myEmail, onShowToast]);

  const handleCancelGroupInvitation = useCallback(async (invId: string) => {
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'cancel_invitation',
        invitationId: invId,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) {
        onShowToast('error', 'Lỗi', 'Không thể thu hồi lời mời nhóm.');
        return;
      }
      const removed = sentGroupInvitations.find((i) => i.id === invId);
      setSentGroupInvitations((prev) => prev.filter((i) => i.id !== invId));
      if (removed?.groupId && removed?.targetEmail) {
        const cleanTarget = removed.targetEmail.trim().toLowerCase();
        setLocallyInvitedGroupMembers((prev) => {
          const next = new Set(prev);
          next.delete(`${removed.groupId}:${cleanTarget}`);
          return next;
        });
      }
      onShowToast('info', 'Đã thu hồi', 'Đã thu hồi lời mời tham gia nhóm.');
    } catch {
      onShowToast('error', 'Lỗi', 'Không thể thu hồi lời mời nhóm.');
    }
  }, [sentGroupInvitations, onShowToast]);

  return {
    groupInvitations,
    setGroupInvitations,
    sentGroupInvitations,
    setSentGroupInvitations,
    locallyInvitedGroupMembers,
    setLocallyInvitedGroupMembers,
    friendRequests,
    setFriendRequests,
    sentFriendRequests,
    setSentFriendRequests,
    acceptedFriendRequests,
    invitationsTab,
    setInvitationsTab,
    isInvitationsOpen,
    setIsInvitationsOpen,
    fetchGroupInvitations,
    fetchFriendRequests,
    handleCancelFriendRequest,
    handleAcceptFriendRequest,
    handleRejectFriendRequest,
    handleAcceptGroupInv,
    handleRejectGroupInv,
    handleCancelGroupInvitation,
  };
}
