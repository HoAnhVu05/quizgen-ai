import { useState, useCallback } from 'react';
import type { QGroup, QGroupMessage, QGroupInvitation, FriendRequest, UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { isExcludedAdminAccount } from './chatUtils';
import type { SystemUserSummary } from './useQGroupLookup';

interface UseQGroupActionsParams {
  myEmail: string;
  myName: string;
  currentUser?: UserProfile | null;
  qgroups: QGroup[];
  activeGroup: QGroup | null;
  applyGroups: (groups: QGroup[]) => void;
  syncGroupsToBackend: (groups: QGroup[]) => Promise<boolean | void>;
  syncSingleGroupToBackend?: (group: QGroup) => Promise<{ ok: boolean; group?: QGroup; error?: string }>;
  onAfterCreateGroup?: (group: QGroup) => void;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  fetchGroupInvitations: () => Promise<void>;
  fetchFriendRequests: () => Promise<void>;
  sentGroupInvitations: QGroupInvitation[];
  setSentGroupInvitations: React.Dispatch<React.SetStateAction<QGroupInvitation[]>>;
  locallyInvitedGroupMembers: Set<string>;
  setLocallyInvitedGroupMembers: React.Dispatch<React.SetStateAction<Set<string>>>;
  setSentFriendRequests: React.Dispatch<React.SetStateAction<FriendRequest[]>>;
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
    createGroupSelectedMembers: SystemUserSummary[];
    setCreateGroupSelectedMembers: React.Dispatch<React.SetStateAction<SystemUserSummary[]>>;
    setCreateGroupMemberInput: (v: string) => void;
    setCreateGroupLookedUpUser: (u: SystemUserSummary | null) => void;
    setCreateGroupLookupStatus: (s: 'idle' | 'searching' | 'found' | 'not_found') => void;
    getFriendshipState: (email: string) => { type: string; req?: FriendRequest };
    handleCloseAddFriendModal: () => void;
  };
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupActions({
  myEmail,
  myName,
  currentUser,
  qgroups,
  activeGroup,
  applyGroups,
  syncGroupsToBackend,
  syncSingleGroupToBackend,
  onAfterCreateGroup,
  setSelectedGroupId,
  setShowMobileChat,
  fetchGroupInvitations,
  fetchFriendRequests,
  sentGroupInvitations,
  setSentGroupInvitations,
  locallyInvitedGroupMembers,
  setLocallyInvitedGroupMembers,
  setSentFriendRequests,
  lookup,
  onShowToast,
}: UseQGroupActionsParams) {
  const [isDirectAddMemberOpen, setIsDirectAddMemberOpen] = useState(false);
  const [isAddingMember, setIsAddingMember] = useState(false);
  const [inviteEmailInput, setInviteEmailInput] = useState('');
  const [isCreateGroupOpen, setIsCreateGroupOpen] = useState(false);
  const [isCreatingGroup, setIsCreatingGroup] = useState(false);
  const [newGroupName, setNewGroupName] = useState('');
  const [newGroupDept, setNewGroupDept] = useState('');
  const [newGroupDesc, setNewGroupDesc] = useState('');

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
    [activeGroup, myEmail, myName, onShowToast, fetchGroupInvitations, setLocallyInvitedGroupMembers, setSentGroupInvitations]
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
      const updatedMessages = [...(activeGroup.messages || []), announcementMsg];
      const updatedGroup = {
        ...activeGroup,
        members: updatedMembers,
        memberCount: updatedMembers.length,
        messages: updatedMessages,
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
    [activeGroup, myEmail, myName, qgroups, applyGroups, lookup, handleSendGroupInvitation, onShowToast]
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
  }, [activeGroup, lookup, handleAddUserToActiveChannel, onShowToast]);

  const handleBatchSendGroupInvitations = useCallback(async () => {
    if (!activeGroup || lookup.directAddSelectedMembers.length === 0) return;
    setIsAddingMember(true);
    for (const m of lookup.directAddSelectedMembers) {
      await handleSendGroupInvitation(m.email, m.fullName);
    }
    lookup.setDirectAddSelectedMembers([]);
    setIsAddingMember(false);
    setIsDirectAddMemberOpen(false);
  }, [activeGroup, lookup, handleSendGroupInvitation]);

  const handleSendFriendRequest = async (overrideEmail?: string, options?: { keepModalOpen?: boolean }) => {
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
      return;
    }
    if (isExcludedAdminAccount(email, lookup.friendLookedUpUser?.fullName, lookup.friendLookedUpUser?.academicTitle)) {
      onShowToast('warning', 'Không hợp lệ', 'Tài khoản Quản trị viên hệ thống được bảo mật và không kết bạn.');
      return;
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
        requestPayload: {
          ...newReq,
          recipientEmail: email,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok) {
        const resData = cmdRes.data?.response || cmdRes.data;
        if (resData?.status === 'already_friend') {
          setSentFriendRequests((prev) => prev.filter((r) => r.id !== reqId));
          onShowToast('info', 'Đã là bạn bè', resData.message || `${email} đã kết nối bạn bè trước đó.`);
          return;
        }
        onShowToast('success', 'Đã gửi lời mời kết bạn', email);
        if (!overrideEmail) {
          lookup.setFriendEmailInput('');
          lookup.setFriendLookedUpUser(null);
          lookup.setFriendLookupStatus('idle');
        }
        if (!shouldKeepOpen) {
          lookup.handleCloseAddFriendModal();
        }
        void fetchFriendRequests();
      } else if (cmdRes.status === 'error') {
        onShowToast('error', 'Lỗi', 'Không thể gửi lời mời.');
      }
    } catch {
      onShowToast('error', 'Lỗi', 'Không thể gửi lời mời.');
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

  const handleCreateGroup = async () => {
    if (!newGroupName.trim() || isCreatingGroup) return;
    setIsCreatingGroup(true);
    const now = Date.now();
    const code = `QGRP-${Math.random().toString(36).slice(2, 7).toUpperCase()}`;

    const confirmedFriends: SystemUserSummary[] = [];
    const unconfirmedMembers: SystemUserSummary[] = [];

    lookup.createGroupSelectedMembers.forEach((m) => {
      const state = lookup.getFriendshipState(m.email);
      if (state.type === 'friend') confirmedFriends.push(m);
      else unconfirmedMembers.push(m);
    });

    const friendEmails = confirmedFriends.map((m) => m.email.trim().toLowerCase());
    const initialMembers = Array.from(new Set([myEmail.toLowerCase(), ...friendEmails]));

    let systemNotice = `🎉 Nhóm "${newGroupName.trim()}" đã được khởi tạo bởi ${myName}. Mã phòng: ${code}`;
    if (confirmedFriends.length > 0) systemNotice += ` • Thành viên kết nối: ${confirmedFriends.map((m) => m.fullName).join(', ')}.`;
    if (unconfirmedMembers.length > 0) systemNotice += ` • Đã gửi lời mời tham gia tới: ${unconfirmedMembers.map((m) => m.fullName).join(', ')}.`;

    const optimisticGroup: QGroup & { _localCreatedAt?: number } = {
      id: `qg-${now}`,
      code,
      name: newGroupName.trim(),
      department: newGroupDept.trim() || 'Khoa Chuyên Ngành',
      description: newGroupDesc.trim() || 'Không gian làm việc chung: trao đổi câu hỏi, chia sẻ giáo trình và thống nhất ma trận đề thi.',
      ownerEmail: myEmail,
      ownerName: myName,
      joinPolicy: 'approval_required',
      memberCount: initialMembers.length,
      members: initialMembers,
      pendingRequests: [],
      isDirect: false,
      updatedAt: now,
      _localCreatedAt: now,
      messages: [
        {
          id: `msg-${now}`,
          senderEmail: 'system',
          senderName: 'Hệ Thống QuizGen',
          isSystem: true,
          timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
          text: systemNotice,
        },
      ],
    };

    const next = [optimisticGroup, ...qgroups];
    applyGroups(next);
    setSelectedGroupId(optimisticGroup.id);
    setShowMobileChat(true);
    onAfterCreateGroup?.(optimisticGroup);

    try {
      let persistedGroup: QGroup = optimisticGroup;
      if (syncSingleGroupToBackend) {
        const res = await syncSingleGroupToBackend(optimisticGroup);
        if (!res.ok) {
          onShowToast('error', 'Không thể lưu nhóm lên máy chủ', res.error || 'Vui lòng kiểm tra kết nối và thử lại.');
          return;
        }
        if (res.group) {
          persistedGroup = { ...res.group, _localCreatedAt: now } as QGroup;
        }
      } else {
        const ok = await syncGroupsToBackend([optimisticGroup]);
        if (ok === false) {
          onShowToast('error', 'Không thể lưu nhóm lên máy chủ', 'Vui lòng kiểm tra kết nối và thử lại.');
          return;
        }
      }

      applyGroups([persistedGroup, ...qgroups.filter((g) => g.id !== persistedGroup.id)]);
      setSelectedGroupId(persistedGroup.id);

      unconfirmedMembers.forEach((m) => {
        const cleanTarget = m.email.trim().toLowerCase();
        const inv: QGroupInvitation = {
          id: `inv-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          groupId: persistedGroup.id,
          groupCode: persistedGroup.code,
          groupName: persistedGroup.name,
          department: persistedGroup.department || 'Khoa Chuyên Ngành',
          inviterEmail: myEmail,
          inviterName: myName,
          targetEmail: cleanTarget,
          targetName: m.fullName,
          status: 'pending',
          invitedAt: new Date().toISOString(),
        };
        setSentGroupInvitations((prev) => [inv, ...prev]);
        setLocallyInvitedGroupMembers((prev) => new Set(prev).add(`${persistedGroup.id}:${cleanTarget}`));
        void runCommand('qgroup.membership', {
          action: 'send_invitation',
          invitationPayload: inv,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
      });

      setIsCreateGroupOpen(false);
      setNewGroupName('');
      setNewGroupDept('');
      setNewGroupDesc('');
      lookup.setCreateGroupSelectedMembers([]);
      lookup.setCreateGroupMemberInput('');
      lookup.setCreateGroupLookedUpUser(null);
      lookup.setCreateGroupLookupStatus('idle');
      onShowToast('success', 'Đã tạo nhóm thành công', `Mã phòng: ${persistedGroup.code}`);
    } finally {
      setIsCreatingGroup(false);
    }
  };

  const handleJoinByCode = async (code: string) => {
    let raw = code.trim();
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
    const c = raw.replace(/^#+/, '').trim().toUpperCase();
    if (!c) {
      onShowToast('warning', 'Chưa nhập mã', 'Vui lòng nhập mã phòng học thuật hoặc mã lớp học tập.');
      return;
    }
    const isStudentRole = currentUser?.role === 'student';
    try {
      // Tách rõ luồng: Sinh viên chỉ tham gia Lớp học tập (Study Group); Giảng viên/HoD chỉ tham gia Kênh học thuật Q-Group
      if (isStudentRole) {
        const sgRes = await apiClient.fetch(`${API_BASE}/student/groups/join`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            join_code: c,
            student_id: currentUser?.id || '',
            student_email: myEmail,
            student_name: myName,
          }),
        });
        const sgData = await sgRes.json().catch(() => ({}));
        if (sgRes.ok && sgData?.group) {
          setIsCreateGroupOpen(false);
          setShowMobileChat(true);
          window.dispatchEvent(
            new CustomEvent('quanta:study-groups-sync', {
              detail: { group: sgData.group, membershipStatus: sgData.membershipStatus },
            })
          );
          onShowToast('success', 'Tham gia lớp học tập', sgData.message || `Đã vào lớp ${sgData.group.name}!`);
          return;
        }
        onShowToast('warning', 'Không tìm thấy lớp', sgData?.detail || `Không tìm thấy Lớp học tập dành cho Sinh viên với mã ${c}.`);
        return;
      }

      const cmdRes = await runCommand('qgroup.membership', {
        action: 'join_by_code',
        code: c,
        userEmail: myEmail,
        userName: myName,
        userTitle: currentUser?.academicTitle || 'ThS.',
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.status === 'error') {
        onShowToast('error', 'Lỗi kết nối', 'Không thể gửi yêu cầu tham gia nhóm.');
        return;
      }
      const res =
        cmdRes.data?.httpStatus === 404 || cmdRes.status === 'not_found'
          ? { status: 'not_found', message: `Không tìm thấy kênh học thuật Giảng viên với mã ${c}.` }
          : cmdRes.data?.response || cmdRes.data || {};

      if (res.status === 'not_found') {
        onShowToast(
          'warning',
          'Không tìm thấy kênh học thuật',
          `Không tìm thấy kênh Giảng viên với mã ${c}. Lưu ý: Mã Lớp học tập (Study Group) chỉ dành cho tài khoản Học sinh / Sinh viên tham gia.`
        );
        return;
      }

      if (res.status === 'joined') {
        setIsCreateGroupOpen(false);
        const joinedGroup = res.group;
        const filtered = qgroups.filter((g) => g.id !== joinedGroup.id);
        applyGroups([joinedGroup, ...filtered]);
        setSelectedGroupId(joinedGroup.id);
        setShowMobileChat(true);
        onShowToast('success', 'Tham gia nhóm thành công', res.message || `Chào mừng bạn đến với ${joinedGroup.name}`);
      } else if (res.status === 'already_member') {
        setIsCreateGroupOpen(false);
        setSelectedGroupId(res.group?.id || '');
        if (res.group?.id) setShowMobileChat(true);
        onShowToast('info', 'Bạn đã là thành viên', res.message || 'Bạn đã tham gia nhóm này trước đó.');
      } else if (res.status === 'pending_approval') {
        setIsCreateGroupOpen(false);
        onShowToast('info', 'Yêu cầu tham gia đã gửi', res.message);
      } else {
        onShowToast('warning', 'Không thể tham gia', res.message || `Mã ${c} không hợp lệ.`);
      }
    } catch {
      onShowToast('error', 'Lỗi kết nối', 'Không thể gửi yêu cầu tham gia nhóm.');
    }
  };

  return {
    isDirectAddMemberOpen,
    setIsDirectAddMemberOpen,
    isAddingMember,
    inviteEmailInput,
    setInviteEmailInput,
    isCreateGroupOpen,
    setIsCreateGroupOpen,
    isCreatingGroup,
    newGroupName,
    setNewGroupName,
    newGroupDept,
    setNewGroupDept,
    newGroupDesc,
    setNewGroupDesc,
    handleSendGroupInvitation,
    isMemberInvitedToActiveChannel,
    handleAddUserToActiveChannel,
    handleBatchAddUsersToActiveChannel,
    handleBatchSendGroupInvitations,
    handleSendFriendRequest,
    handleBatchSendFriendRequests,
    handleInviteToGroup,
    handleCreateGroup,
    handleJoinByCode,
  };
}
