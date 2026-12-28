import { useCallback } from 'react';
import type { QGroup, QGroupMessage, QGroupInvitation, FriendRequest, UserProfile } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';
import { isExcludedAdminAccount } from './chatUtils';
import type { SystemUserSummary } from './useQGroupLookup';

export function useQGroupMembershipActions(params: {
  myEmail: string;
  myName: string;
  currentUser?: UserProfile | null;
  qgroups: QGroup[];
  activeGroup: QGroup | null;
  applyGroups: (groups: QGroup[]) => void;
  fetchGroupInvitations: () => Promise<void>;
  fetchFriendRequests: () => Promise<void>;
  sentGroupInvitations: QGroupInvitation[];
  setSentGroupInvitations: React.Dispatch<React.SetStateAction<QGroupInvitation[]>>;
  locallyInvitedGroupMembers: Set<string>;
  setLocallyInvitedGroupMembers: React.Dispatch<React.SetStateAction<Set<string>>>;
  setSentFriendRequests: React.Dispatch<React.SetStateAction<FriendRequest[]>>;
  setIsDirectAddMemberOpen: (v: boolean) => void;
  setIsAddingMember: (v: boolean) => void;
  inviteEmailInput: string;
  setInviteEmailInput: (v: string) => void;
  lookup: {
    lookedUpUser: SystemUserSummary | null;
    setLookedUpUser: (u: SystemUserSummary | null) => void;
    setLookupStatus: (s: 'idle' | 'searching' | 'found' | 'not_found') => void;
    setDirectAddMemberEmail: (v: string) => void;
    directAddSelectedMembers: SystemUserSummary[];
    setDirectAddSelectedMembers: React.Dispatch<React.SetStateAction<SystemUserSummary[]>>;
    friendLookedUpUser: SystemUserSummary | null;
    setFriendLookedUpUser: (u: SystemUserSummary | null) => void;
    setFriendLookupStatus: (s: 'idle' | 'searching' | 'found' | 'not_found') => void;
    friendEmailInput: string;
    setFriendEmailInput: (v: string) => void;
    selectedFriendsToInvite: SystemUserSummary[];
    setSelectedFriendsToInvite: React.Dispatch<React.SetStateAction<SystemUserSummary[]>>;
    getFriendshipState: (email: string) => { type: string; req?: FriendRequest };
    handleCloseAddFriendModal: () => void;
  };
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}) {
  const {
    myEmail, myName, currentUser, qgroups, activeGroup, applyGroups,
    fetchGroupInvitations, fetchFriendRequests, sentGroupInvitations, setSentGroupInvitations,
    locallyInvitedGroupMembers, setLocallyInvitedGroupMembers, setSentFriendRequests,
    setIsDirectAddMemberOpen, setIsAddingMember, inviteEmailInput, setInviteEmailInput,
    lookup, onShowToast,
  } = params;

  const handleSendGroupInvitation = useCallback(
    async (targetEmail: string, targetName?: string) => {
      if (!activeGroup) return;
      const clean = targetEmail.trim().toLowerCase();
      const currentMembers = (activeGroup.members || []).map((m) => String(m).toLowerCase());
      if (currentMembers.includes(clean)) {
        onShowToast('info', 'Đã là thành viên', `${clean} đã có mặt trong kênh #${activeGroup.name}`);
        return;
      }
      const displayName = targetName || clean;
      const inv: QGroupInvitation = {
        id: `inv-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        groupId: activeGroup.id,
        groupCode: activeGroup.code,
        groupName: activeGroup.name,
        department: activeGroup.department || 'Khoa Công nghệ Thông tin',
        inviterEmail: myEmail,
        inviterName: myName,
        targetEmail: clean,
        targetName: displayName,
        status: 'pending',
        invitedAt: new Date().toISOString(),
      };

      setLocallyInvitedGroupMembers((prev) => new Set(prev).add(`${activeGroup.id}:${clean}`));
      setSentGroupInvitations((prev) => [
        inv,
        ...prev.filter((x) => !(x.groupId === activeGroup.id && x.targetEmail.toLowerCase() === clean)),
      ]);

      try {
        const cmdRes = await runCommand('qgroup.membership', {
          action: 'send_invitation',
          invitationPayload: inv,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) {
          onShowToast('error', 'Lỗi kết nối', 'Không thể gửi lời mời nhóm.');
          return;
        }
        onShowToast(
          'success',
          'Đã gửi lời mời tham gia',
          `Đã gửi lời mời tới ${displayName} (${clean}). Đồng nghiệp sẽ nhận được thông báo để chấp nhận.`
        );
        setInviteEmailInput('');
        void fetchGroupInvitations();
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể gửi lời mời nhóm.');
      }
    },
    [activeGroup, myEmail, myName, onShowToast, fetchGroupInvitations, setLocallyInvitedGroupMembers, setSentGroupInvitations, setInviteEmailInput]
  );

  const isMemberInvitedToActiveChannel = useCallback(
    (targetEmail: string) => {
      if (!activeGroup) return false;
      const clean = targetEmail.trim().toLowerCase();
      const groupKey = `${activeGroup.id}:${clean}`;
      if (locallyInvitedGroupMembers.has(groupKey)) return true;
      return sentGroupInvitations.some(
        (inv) => inv.groupId === activeGroup.id && inv.targetEmail?.trim().toLowerCase() === clean && inv.status === 'pending'
      );
    },
    [activeGroup, locallyInvitedGroupMembers, sentGroupInvitations]
  );

  const handleAddUserToActiveChannel = useCallback(
    async (emailToAdd: string, displayName?: string) => {
      if (!activeGroup) return;
      const clean = emailToAdd.trim().toLowerCase();
      const currentMembers = (activeGroup.members || []).map((m) => String(m).toLowerCase());

      if (currentMembers.includes(clean)) {
        onShowToast('info', 'Đã là thành viên', `${clean} đã có mặt trong kênh #${activeGroup.name}`);
        return;
      }

      const friendship = lookup.getFriendshipState(clean);
      if (friendship.type !== 'friend') {
        await handleSendGroupInvitation(clean, displayName || lookup.lookedUpUser?.fullName);
        setIsAddingMember(false);
        setIsDirectAddMemberOpen(false);
        lookup.setDirectAddMemberEmail('');
        lookup.setLookedUpUser(null);
        lookup.setLookupStatus('idle');
        return;
      }

      setIsAddingMember(true);
      const updatedMembers = [...(activeGroup.members || []), clean];
      const memberName = displayName || lookup.lookedUpUser?.fullName || clean;
      const nowMs = Date.now();
      const timeStr = new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
      const announcementMsg: QGroupMessage = {
        id: `msg-${nowMs}`,
        senderEmail: 'system',
        senderName: 'Hệ Thống Q-Group',
        isSystem: true,
        timestamp: timeStr,
        text: `🎉 ${myName} đã thêm bạn bè ${memberName} (${clean}) vào kênh #${activeGroup.name}.`,
        readBy: [myEmail, clean],
      };
      const updatedGroup = {
        ...activeGroup,
        members: updatedMembers,
        memberCount: updatedMembers.length,
        messages: [...(activeGroup.messages || []), announcementMsg],
        updatedAt: nowMs,
      };

      applyGroups(qgroups.map((g) => (g.id === activeGroup.id ? updatedGroup : g)));

      try {
        const { messages: _msgs, ...groupMetaOnly } = updatedGroup as any;
        const cmdRes = await runCommand('qgroup.membership', {
          action: 'add_member',
          groupId: activeGroup.id,
          email: clean,
          name: memberName,
          inviterName: myName,
          group: groupMetaOnly,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) {
          await runCommand('qgroup.membership', {
            action: 'update_group',
            groupId: activeGroup.id,
            patch: { members: updatedMembers, memberCount: updatedMembers.length },
            skipVisual: true,
            skipNavigate: true,
            silentSync: true,
          });
        }
      } catch {
        try {
          await runCommand('qgroup.membership', {
            action: 'update_group',
            groupId: activeGroup.id,
            patch: { members: updatedMembers, memberCount: updatedMembers.length },
            skipVisual: true,
            skipNavigate: true,
            silentSync: true,
          });
        } catch {}
      }

      setIsAddingMember(false);
      setIsDirectAddMemberOpen(false);
      lookup.setDirectAddMemberEmail('');
      lookup.setLookedUpUser(null);
      lookup.setLookupStatus('idle');
      onShowToast('success', 'Đã thêm thành viên', `${memberName} đã gia nhập kênh #${activeGroup.name}`);
    },
    [activeGroup, myEmail, myName, qgroups, applyGroups, lookup, handleSendGroupInvitation, onShowToast, setIsAddingMember, setIsDirectAddMemberOpen]
  );

  const handleBatchAddUsersToActiveChannel = useCallback(async () => {
    if (!activeGroup || lookup.directAddSelectedMembers.length === 0) return;
    setIsAddingMember(true);
    const count = lookup.directAddSelectedMembers.length;
    for (const m of lookup.directAddSelectedMembers) {
      await handleAddUserToActiveChannel(m.email, m.fullName);
    }
    lookup.setDirectAddSelectedMembers([]);
    setIsAddingMember(false);
    setIsDirectAddMemberOpen(false);
    onShowToast('success', 'Hoàn tất xử lý', `Đã thêm/mời ${count} đồng nghiệp vào kênh #${activeGroup.name}`);
  }, [activeGroup, lookup, handleAddUserToActiveChannel, onShowToast, setIsAddingMember, setIsDirectAddMemberOpen]);

  const handleBatchSendGroupInvitations = useCallback(async () => {
    if (!activeGroup || lookup.directAddSelectedMembers.length === 0) return;
    setIsAddingMember(true);
    for (const m of lookup.directAddSelectedMembers) {
      await handleSendGroupInvitation(m.email, m.fullName);
    }
    lookup.setDirectAddSelectedMembers([]);
    setIsAddingMember(false);
    setIsDirectAddMemberOpen(false);
  }, [activeGroup, lookup, handleSendGroupInvitation, setIsAddingMember, setIsDirectAddMemberOpen]);

  const handleSendFriendRequest = async (overrideEmail?: string, options?: { keepModalOpen?: boolean }): Promise<boolean> => {
    const email = (overrideEmail || lookup.friendLookedUpUser?.email || lookup.friendEmailInput).trim().toLowerCase();
    const shouldKeepOpen = Boolean(overrideEmail) || Boolean(options?.keepModalOpen);
    const isValidEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    if (!email || !isValidEmail || email === myEmail.toLowerCase()) {
      onShowToast(
        'warning',
        'Không hợp lệ',
        email === myEmail.toLowerCase()
          ? 'Vui lòng nhập email giảng viên khác.'
          : 'Vui lòng chọn đồng nghiệp từ danh sách gợi ý hoặc nhập đúng địa chỉ email.'
      );
      return false;
    }
    if (isExcludedAdminAccount(email, lookup.friendLookedUpUser?.fullName, lookup.friendLookedUpUser?.academicTitle)) {
      onShowToast('warning', 'Không hợp lệ', 'Tài khoản Quản trị viên hệ thống được bảo mật và không kết bạn.');
      return false;
    }

    const reqId = `fr-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const newReq: FriendRequest = {
      id: reqId,
      senderEmail: myEmail,
      senderName: myName,
      senderTitle: currentUser?.academicTitle || 'GV',
      targetEmail: email,
      status: 'pending',
      requestedAt: new Date().toISOString(),
    };
    setSentFriendRequests((prev) => [...prev, newReq]);

    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'add_friend',
        targetEmail: email,
        skipLookup: true,
        requestPayload: { ...newReq, recipientEmail: email },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        const resData = cmdRes.data?.response || cmdRes.data;
        if (resData?.status === 'already_friend') {
          setSentFriendRequests((prev) => prev.filter((r) => r.id !== reqId));
          onShowToast('info', 'Đã là bạn bè', resData.message || `${email} đã kết nối bạn bè trước đó.`);
          return true;
        }
        onShowToast('success', 'Đã gửi lời mời kết bạn', email);
        if (!overrideEmail) {
          lookup.setFriendEmailInput('');
          lookup.setFriendLookedUpUser(null);
          lookup.setFriendLookupStatus('idle');
        }
        if (!shouldKeepOpen) lookup.handleCloseAddFriendModal();
        void fetchFriendRequests();
        return true;
      }
      setSentFriendRequests((prev) => prev.filter((r) => r.id !== reqId));
      if (cmdRes.status === 'error') {
        onShowToast('error', 'Lỗi', 'Không thể gửi lời mời.');
      }
      return false;
    } catch {
      setSentFriendRequests((prev) => prev.filter((r) => r.id !== reqId));
      onShowToast('error', 'Lỗi', 'Không thể gửi lời mời.');
      return false;
    }
  };

  const handleBatchSendFriendRequests = async () => {
    if (lookup.selectedFriendsToInvite.length === 0) return;
    const count = lookup.selectedFriendsToInvite.length;
    for (const m of lookup.selectedFriendsToInvite) {
      await handleSendFriendRequest(m.email);
    }
    lookup.setSelectedFriendsToInvite([]);
    lookup.handleCloseAddFriendModal();
    onShowToast('success', 'Đã gửi lời mời', `Đã gửi lời mời kết bạn tới ${count} đồng nghiệp.`);
  };

  const handleInviteToGroup = async (group: QGroup) => {
    const email = inviteEmailInput.trim().toLowerCase();
    if (!email || !group) return;
    const inv: QGroupInvitation = {
      id: `inv-${Date.now()}`,
      groupId: group.id,
      groupCode: group.code,
      groupName: group.name,
      department: group.department || 'Khoa Công nghệ Thông tin',
      inviterEmail: myEmail,
      inviterName: myName,
      targetEmail: email,
      status: 'pending',
      invitedAt: new Date().toISOString(),
    };
    setLocallyInvitedGroupMembers((prev) => new Set(prev).add(`${group.id}:${email}`));
    setSentGroupInvitations((prev) => [inv, ...prev.filter((x) => !(x.groupId === group.id && x.targetEmail.toLowerCase() === email))]);
    try {
      const cmdRes = await runCommand('qgroup.membership', {
        action: 'send_invitation',
        invitationPayload: inv,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        onShowToast('success', 'Đã gửi lời mời', `Đã mời ${email} vào nhóm.`);
        setInviteEmailInput('');
        void fetchGroupInvitations();
      }
    } catch {}
  };

  return {
    handleSendGroupInvitation,
    isMemberInvitedToActiveChannel,
    handleAddUserToActiveChannel,
    handleBatchAddUsersToActiveChannel,
    handleBatchSendGroupInvitations,
    handleSendFriendRequest,
    handleBatchSendFriendRequests,
    handleInviteToGroup,
  };
}
