import React, { useState, useEffect, useMemo } from 'react';
import { X, Hash, User, Users, Settings } from 'lucide-react';
import { QGroup } from '../../types';
import { resolveChatDisplayInfo, isExcludedAdminAccount } from './chatUtils';
import { apiClient } from '../../services/apiClient';
import { ChannelDetailsAboutTab } from './details/ChannelDetailsAboutTab';
import { ChannelDetailsMembersTab } from './details/ChannelDetailsMembersTab';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export interface ChannelDetailsModalProps {
  group: QGroup;
  myEmail: string;
  activeTab: 'about' | 'members';
  onTabChange: (t: 'about' | 'members') => void;
  inviteEmail: string;
  onInviteEmailChange: (v: string) => void;
  onInvite: () => void;
  onClose: () => void;
  onLeaveGroup: () => void;
  onDeleteChat?: () => void;
  onUnfriend?: (email: string, name?: string) => void;
  onKickMember?: (email: string, name: string) => void;
  onRespondJoinRequest?: (requestId: string, email: string, action: 'approve' | 'reject') => void;
  onOpenProfile?: (email: string, name?: string) => void;
  getFriendshipState?: (email: string) => { type: string };
  onSendFriendRequestToMember?: (email: string, name?: string) => void;
  onTransferOwnershipToMember?: (email: string) => void;
  onSaveSettings?: (name: string, department: string, description: string, joinPolicy: 'open' | 'approval_required' | 'invite_only') => void;
  onDisbandGroup?: () => void;
  friendsList?: Array<{ email: string; name: string; title?: string; dept?: string; avatarUrl?: string }>;
  directoryUsers?: Array<{ email: string; fullName: string; academicTitle?: string; department?: string }>;
  onAddUserDirect?: (email: string, name?: string) => Promise<void>;
  isMemberInvited?: (email: string) => boolean;
  isAddingMember?: boolean;
  isStudent?: boolean;
}

export const ChannelDetailsModal: React.FC<ChannelDetailsModalProps> = ({
  group,
  myEmail,
  activeTab,
  onTabChange,
  inviteEmail,
  onInviteEmailChange,
  onInvite,
  onClose,
  onLeaveGroup,
  onDeleteChat,
  onUnfriend,
  onKickMember,
  onRespondJoinRequest,
  onOpenProfile,
  getFriendshipState,
  onSendFriendRequestToMember,
  onTransferOwnershipToMember,
  onSaveSettings,
  onDisbandGroup,
  friendsList = [],
  directoryUsers = [],
  onAddUserDirect,
  isMemberInvited,
  isAddingMember = false,
  isStudent = false,
}) => {
  const isDirect = Boolean(group.isDirect || group.type === 'direct');
  const dmInfo = resolveChatDisplayInfo(group, myEmail);
  const isPartnerStudent = dmInfo.displayRoleOrMembers?.toLowerCase().includes('sinh viên') || false;
  const isOwner = (group.ownerEmail || '').toLowerCase() === myEmail.toLowerCase();
  const pendingRequests = group.pendingRequests || [];

  const [membersList, setMembersList] = useState<string[]>(group.members || []);
  const [locallySentFriends, setLocallySentFriends] = useState<Set<string>>(new Set());
  useEffect(() => {
    setMembersList(group.members || []);
  }, [group.members]);

  const [editName, setEditName] = useState(group.name || '');
  const [editDept, setEditDept] = useState(group.department || '');
  const [editDesc, setEditDesc] = useState(group.description || '');
  const [editJoinPolicy, setEditJoinPolicy] = useState<'open' | 'approval_required' | 'invite_only'>(
    (group.joinPolicy as any) || 'open'
  );
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [modalLookupStatus, setModalLookupStatus] = useState<'idle' | 'searching' | 'found' | 'not_found'>('idle');
  const [modalLookedUpUser, setModalLookedUpUser] = useState<any>(null);

  const localRegistered: Record<string, { fullName: string; academicTitle: string; department: string }> = useMemo(() => ({
    'mr.av1222005@gmail.com': { fullName: 'Mr. AV', academicTitle: 'ThS.', department: 'Khoa Công nghệ Thông tin' },
    'avanimechannel@gmail.com': { fullName: 'Vũ Anh', academicTitle: 'ThS.', department: 'Khoa Công nghệ Thông tin' },
    'hieuhieu22112005@gmail.com': { fullName: 'Hieu Huynh', academicTitle: 'ThS.', department: 'Khoa Công nghệ Thông tin' },
    'daipqps37469@gmail.com': { fullName: 'Đại Phạm Quang', academicTitle: 'ThS.', department: 'Khoa Công nghệ Thông tin' },
    'vuha3608@ut.edu.vn': { fullName: 'Vũ Hồ Anh', academicTitle: 'ThS.', department: 'Khoa Công nghệ Thông tin' },
    'nguyentann0804@gmail.com': { fullName: 'Nguyễn Văn Tân', academicTitle: 'TS.', department: 'Khoa Công nghệ Thông tin' },
    'hod.cntt@uth.edu.vn': { fullName: 'PGS. TS. Trưởng Khoa CNTT', academicTitle: 'PGS. TS.', department: 'Khoa Công nghệ Thông tin' },
    'gv.kinhte@uth.edu.vn': { fullName: 'TS. Giảng viên Kinh tế', academicTitle: 'TS.', department: 'Khoa Kinh tế Vận tải' },
  }), []);

  useEffect(() => {
    const clean = inviteEmail.trim().toLowerCase();
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
    if (!clean || !emailRegex.test(clean) || isExcludedAdminAccount(clean)) {
      setModalLookupStatus('idle');
      setModalLookedUpUser(null);
      return;
    }
    const timer = setTimeout(async () => {
      setModalLookupStatus('searching');
      try {
        const res = await apiClient.fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(clean)}`);
        if (res.ok) {
          const data = await res.json();
          if (data.exists && data.user && !isExcludedAdminAccount(data.user.email, data.user.fullName, data.user.academicTitle, data.user.role)) {
            setModalLookedUpUser(data.user);
            setModalLookupStatus('found');
            return;
          }
        }
      } catch {}

      if (localRegistered[clean] && !isExcludedAdminAccount(clean, localRegistered[clean].fullName, localRegistered[clean].academicTitle)) {
        setModalLookedUpUser({ email: clean, ...localRegistered[clean] });
        setModalLookupStatus('found');
        return;
      }
      setModalLookedUpUser(null);
      setModalLookupStatus('not_found');
    }, 300);
    return () => clearTimeout(timer);
  }, [inviteEmail, localRegistered]);

  const handleSaveChannelSettings = async () => {
    if (!editName.trim() || !onSaveSettings) return;
    setIsSaving(true);
    try {
      await onSaveSettings(editName.trim(), editDept.trim(), editDesc.trim(), editJoinPolicy);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2500);
    } catch {
    } finally {
      setIsSaving(false);
    }
  };

  const handleKick = (memEmail: string, displayName: string) => {
    setMembersList((prev) => prev.filter((m) => m.toLowerCase() !== memEmail.toLowerCase()));
    onKickMember?.(memEmail, displayName);
  };

  const joinPolicyLabel = {
    open: 'Công khai (Mọi giảng viên đều có thể tham gia)',
    approval_required: 'Cần phê duyệt (Yêu cầu Trưởng nhóm duyệt trước)',
    invite_only: 'Riêng tư (Chỉ khi được mời trực tiếp)',
  }[group.joinPolicy as 'open' | 'approval_required' | 'invite_only'] || 'Công khai';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/50 p-4" onClick={onClose}>
      <div className="bg-white rounded-2xl max-w-lg w-full border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[88vh] animate-fade-in" onClick={(e) => e.stopPropagation()}>
        <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-slate-200 text-slate-700 flex items-center justify-center font-bold text-sm">
              {isDirect ? dmInfo.avatarInitials : <Hash className="w-5 h-5 text-slate-700" />}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1">
                  <span>
                    {isDirect
                      ? `Thông tin: ${dmInfo.displayName}`
                      : isStudent
                      ? `Chi tiết lớp học #${group.name}`
                      : `Chi tiết & Cài đặt kênh #${group.name}`}
                  </span>
                </h3>
                {isOwner && !isDirect && (
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200">
                    Trưởng nhóm
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-500 font-mono mt-0.5">
                {isDirect ? (
                  <span className="text-emerald-600 font-medium font-sans">
                    {dmInfo.displayRoleOrMembers || (isStudent ? 'Kết nối trực tiếp 1-1' : 'Đồng nghiệp • Tin nhắn trực tiếp 1-1')}
                  </span>
                ) : (
                  <>Mã: <strong className="text-slate-800">{group.code}</strong> • {joinPolicyLabel}</>
                )}
              </p>
            </div>
          </div>
          <button
            data-testid="qgroup-details-close-btn"
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg bg-white hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center cursor-pointer border border-slate-200 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-4 px-5 pt-1 border-b border-slate-200 bg-white">
          {(isDirect
            ? [{ id: 'about' as const, label: isStudent || isPartnerStudent ? 'Thông tin liên hệ' : 'Thông tin đồng nghiệp', icon: User }]
            : [
                { id: 'about' as const, label: isStudent ? 'Thông tin lớp' : 'Thông tin & Cài đặt', icon: Settings },
                {
                  id: 'members' as const,
                  label: `Thành viên (${membersList.length})`,
                  icon: Users,
                  badge: isOwner && pendingRequests.length > 0 ? pendingRequests.length : undefined,
                },
              ]
          ).map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                data-testid={`qgroup-details-tab-${tab.id}-btn`}
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`pb-2.5 pt-2 text-xs font-semibold border-b-2 transition-all flex items-center gap-1.5 cursor-pointer relative ${
                  activeTab === tab.id ? 'border-slate-900 text-slate-900 font-bold' : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
                {tab.badge && (
                  <span className="w-4 h-4 rounded-full bg-rose-500 text-white text-[9px] font-bold flex items-center justify-center">
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {activeTab === 'about' ? (
            <ChannelDetailsAboutTab
              group={group}
              isDirect={isDirect}
              isStudent={isStudent}
              isPartnerStudent={isPartnerStudent}
              isOwner={isOwner}
              dmInfo={dmInfo}
              joinPolicyLabel={joinPolicyLabel}
              editName={editName}
              setEditName={setEditName}
              editDept={editDept}
              setEditDept={setEditDept}
              editDesc={editDesc}
              setEditDesc={setEditDesc}
              editJoinPolicy={editJoinPolicy}
              setEditJoinPolicy={setEditJoinPolicy}
              isSaving={isSaving}
              saveSuccess={saveSuccess}
              onSaveChannelSettings={() => void handleSaveChannelSettings()}
              onDeleteChat={onDeleteChat}
              onUnfriend={onUnfriend}
              onDisbandGroup={onDisbandGroup}
              onLeaveGroup={onLeaveGroup}
            />
          ) : (
            <ChannelDetailsMembersTab
              group={group}
              myEmail={myEmail}
              isStudent={isStudent}
              isOwner={isOwner}
              inviteEmail={inviteEmail}
              onInviteEmailChange={onInviteEmailChange}
              onInvite={onInvite}
              modalLookupStatus={modalLookupStatus}
              modalLookedUpUser={modalLookedUpUser}
              isAddingMember={isAddingMember}
              onAddUserDirect={onAddUserDirect}
              friendsList={friendsList}
              directoryUsers={directoryUsers}
              localRegistered={localRegistered}
              membersList={membersList}
              locallySentFriends={locallySentFriends}
              setLocallySentFriends={setLocallySentFriends}
              isMemberInvited={isMemberInvited}
              pendingRequests={pendingRequests}
              onRespondJoinRequest={onRespondJoinRequest}
              onOpenProfile={onOpenProfile}
              getFriendshipState={getFriendshipState}
              onSendFriendRequestToMember={onSendFriendRequestToMember}
              onTransferOwnershipToMember={onTransferOwnershipToMember}
              onKickMember={onKickMember}
              onKick={handleKick}
            />
          )}
        </div>
      </div>
    </div>
  );
};
