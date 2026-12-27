import { useState } from 'react';
import type { QGroup, QGroupInvitation, FriendRequest, UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import type { SystemUserSummary } from './useQGroupLookup';
import { useQGroupMembershipActions } from './useQGroupMembershipActions';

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

  const membershipActions = useQGroupMembershipActions({
    myEmail,
    myName,
    currentUser,
    qgroups,
    activeGroup,
    applyGroups,
    fetchGroupInvitations,
    fetchFriendRequests,
    sentGroupInvitations,
    setSentGroupInvitations,
    locallyInvitedGroupMembers,
    setLocallyInvitedGroupMembers,
    setSentFriendRequests,
    setIsDirectAddMemberOpen,
    setIsAddingMember,
    inviteEmailInput,
    setInviteEmailInput,
    lookup,
    onShowToast,
  });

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
    ...membershipActions,
    handleCreateGroup,
    handleJoinByCode,
  };
}
