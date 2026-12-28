import React from 'react';
import { Check, Clock, ShieldCheck, UserMinus, UserPlus, X } from 'lucide-react';
import type { QGroup } from '../../../types';
import { UserAvatar } from '../../common/UserAvatar';
import { isExcludedAdminAccount } from '../chatUtils';

interface ChannelDetailsMembersTabProps {
  group: QGroup;
  myEmail: string;
  isStudent: boolean;
  isOwner: boolean;
  inviteEmail: string;
  onInviteEmailChange: (v: string) => void;
  onInvite: () => void;
  modalLookupStatus: 'idle' | 'searching' | 'found' | 'not_found';
  modalLookedUpUser: any;
  isAddingMember: boolean;
  onAddUserDirect?: (email: string, name?: string) => Promise<void>;
  friendsList: Array<{ email: string; name: string; title?: string; dept?: string; avatarUrl?: string }>;
  directoryUsers: Array<{ email: string; fullName: string; academicTitle?: string; department?: string }>;
  localRegistered: Record<string, { fullName: string; academicTitle: string; department: string }>;
  membersList: string[];
  locallySentFriends: Set<string>;
  setLocallySentFriends: React.Dispatch<React.SetStateAction<Set<string>>>;
  isMemberInvited?: (email: string) => boolean;
  pendingRequests: any[];
  onRespondJoinRequest?: (requestId: string, email: string, action: 'approve' | 'reject') => void;
  onOpenProfile?: (email: string, name?: string) => void;
  getFriendshipState?: (email: string) => { type: string };
  onSendFriendRequestToMember?: (email: string, name?: string) => void;
  onTransferOwnershipToMember?: (email: string) => void;
  onKickMember?: (email: string, name: string) => void;
  onKick: (memEmail: string, displayName: string) => void;
}

export const ChannelDetailsMembersTab: React.FC<ChannelDetailsMembersTabProps> = ({
  group,
  myEmail,
  isStudent,
  isOwner,
  inviteEmail,
  onInviteEmailChange,
  onInvite,
  modalLookupStatus,
  modalLookedUpUser,
  isAddingMember,
  onAddUserDirect,
  friendsList,
  directoryUsers,
  localRegistered,
  membersList,
  locallySentFriends,
  setLocallySentFriends,
  isMemberInvited,
  pendingRequests,
  onRespondJoinRequest,
  onOpenProfile,
  getFriendshipState,
  onSendFriendRequestToMember,
  onTransferOwnershipToMember,
  onKickMember,
  onKick,
}) => {
  const memberSet = new Set(membersList.map((m) => m.toLowerCase().trim()));
  const queryClean = inviteEmail.trim().replace(/^@+/, '').toLowerCase();
  const filteredFriends = friendsList.filter((f) => {
    if (!f.email || isExcludedAdminAccount(f.email, f.name, f.title)) return false;
    if (!queryClean) return true;
    return (
      f.name.toLowerCase().includes(queryClean) ||
      f.email.toLowerCase().includes(queryClean) ||
      (f.dept || '').toLowerCase().includes(queryClean)
    );
  });

  return (
    <div className="space-y-4">
      {!isStudent && (
        <div className="p-3.5 bg-slate-50/90 border border-slate-200 rounded-xl space-y-3">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-xs text-slate-800">Tìm kiếm đồng nghiệp hoặc nhập email:</span>
            <span className="text-[10px] text-slate-400">Gõ @ hoặc tên để lọc nhanh</span>
          </div>
          <div className="flex items-center gap-2">
            <input
              data-testid="qgroup-details-invite-email-input"
              type="text"
              value={inviteEmail}
              onChange={(e) => onInviteEmailChange(e.target.value)}
              placeholder="Gõ tên đồng nghiệp hoặc nhập email (@gmail.com, @ut.edu.vn)..."
              className="flex-1 px-3 py-2 bg-white border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs font-medium"
            />
            <button
              data-testid="qgroup-details-invite-btn"
              type="button"
              onClick={onInvite}
              disabled={!inviteEmail.trim() || !inviteEmail.includes('@')}
              className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>Mời</span>
            </button>
          </div>

          {modalLookupStatus === 'found' && modalLookedUpUser && (
            <div className="p-2.5 rounded-xl bg-emerald-50/70 border border-emerald-200 flex items-center justify-between gap-2.5">
              <div className="flex items-center gap-2.5 min-w-0">
                <UserAvatar email={modalLookedUpUser.email} name={modalLookedUpUser.fullName} size="sm" rounded="rounded-lg" className="w-8 h-8 text-xs shrink-0" />
                <div className="min-w-0">
                  <p className="font-bold text-xs text-slate-900 truncate">
                    {modalLookedUpUser.fullName}{' '}
                    <span className="text-[10px] font-semibold text-emerald-700">({modalLookedUpUser.academicTitle || 'GV'})</span>
                  </p>
                  <p className="text-[11px] text-slate-500 truncate">{modalLookedUpUser.email}</p>
                </div>
              </div>
              <button
                data-testid="qgroup-details-add-lookedup-btn"
                type="button"
                disabled={isAddingMember}
                onClick={() => {
                  if (onAddUserDirect) void onAddUserDirect(modalLookedUpUser.email, modalLookedUpUser.fullName);
                  else onInvite();
                }}
                className="px-2.5 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-semibold text-[11px] flex items-center gap-1 shrink-0 cursor-pointer"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Thêm ngay</span>
              </button>
            </div>
          )}

          {filteredFriends.length > 0 && (
            <div className="pt-2 border-t border-slate-200/80 space-y-2">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-bold text-slate-500 uppercase tracking-wider">
                  Bạn bè &amp; Đồng nghiệp ({filteredFriends.length})
                </span>
                <span className="text-slate-400">Bấm thêm trực tiếp vào kênh</span>
              </div>
              <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                {filteredFriends.map((f) => {
                  const emClean = f.email.toLowerCase().trim();
                  const isAlreadyInChannel = memberSet.has(emClean);
                  const hasSentInvite = Boolean(isMemberInvited?.(f.email));
                  return (
                    <div key={f.email} className="p-2.5 rounded-xl border border-slate-200/90 bg-white hover:border-teal-200 flex items-center justify-between gap-2.5 transition-colors">
                      <div className="flex items-center gap-2.5 min-w-0 flex-1">
                        <UserAvatar email={f.email} name={f.name} avatarUrl={f.avatarUrl} size="sm" rounded="rounded-lg" className="w-8 h-8 text-xs shrink-0" />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="font-bold text-xs text-slate-800 truncate">{f.name}</span>
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-slate-50 text-slate-600 border border-slate-200 shrink-0">
                              {f.title || 'Giảng viên'}
                            </span>
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0">
                              Bạn bè
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-400 truncate" title={f.email}>{f.email}</p>
                        </div>
                      </div>
                      <div className="shrink-0">
                        {isAlreadyInChannel ? (
                          <span className="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 font-semibold text-[10px] inline-flex items-center gap-1 border border-emerald-200">
                            <Check className="w-3 h-3 text-emerald-600" />
                            <span>Đã tham gia</span>
                          </span>
                        ) : hasSentInvite ? (
                          <span className="px-2.5 py-1 rounded-lg bg-teal-50 text-[#008689] font-semibold text-[10px] inline-flex items-center gap-1 border border-teal-200">
                            <Check className="w-3 h-3" />
                            <span>Đã mời</span>
                          </span>
                        ) : (
                          <button
                            data-testid="qgroup-details-quick-invite-btn"
                            data-partner-email={f.email}
                            type="button"
                            disabled={isAddingMember}
                            onClick={() => {
                              if (onAddUserDirect) void onAddUserDirect(f.email, f.name);
                              else onInviteEmailChange(f.email);
                            }}
                            className="px-2.5 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] font-semibold text-xs border border-teal-200 inline-flex items-center gap-1 cursor-pointer transition-colors"
                            title={`Thêm ngay ${f.name} vào kênh`}
                          >
                            <UserPlus className="w-3.5 h-3.5" />
                            <span>Thêm ngay</span>
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {isOwner && pendingRequests.length > 0 && (
        <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-300 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-amber-900 uppercase tracking-wide flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5 text-amber-700" />
              <span>Yêu cầu xin gia nhập ({pendingRequests.length})</span>
            </span>
            <span className="text-[10px] text-amber-800 font-semibold">Chờ duyệt</span>
          </div>
          <div className="space-y-1.5">
            {pendingRequests.map((req) => (
              <div key={req.id} className="flex items-center justify-between p-2 rounded-lg bg-white border border-amber-200 gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900 truncate">{req.name || req.email}</p>
                  <p className="text-[10px] text-slate-500 truncate">{req.email} • {req.requestedAt}</p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    data-testid={`qgroup-details-approve-req-btn-${req.id}`}
                    type="button"
                    onClick={() => onRespondJoinRequest?.(req.id, req.email, 'approve')}
                    className="px-2.5 py-1 rounded-md bg-slate-900 hover:bg-slate-800 text-white font-semibold text-[11px] flex items-center gap-1 cursor-pointer"
                  >
                    <Check className="w-3 h-3" />
                    <span>Duyệt</span>
                  </button>
                  <button
                    data-testid={`qgroup-details-reject-req-btn-${req.id}`}
                    type="button"
                    onClick={() => onRespondJoinRequest?.(req.id, req.email, 'reject')}
                    className="px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-[11px] flex items-center gap-1 cursor-pointer border border-slate-200"
                  >
                    <X className="w-3 h-3" />
                    <span>Từ chối</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-700 text-xs">Danh sách thành viên ({membersList.length})</span>
          <span className="text-[10.5px] text-slate-400">Bấm vào tên để xem hồ sơ cá nhân</span>
        </div>

        <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
          {membersList.map((memEmail, idx) => {
            const lowerMem = memEmail.toLowerCase();
            const isMemOwner = (group.ownerEmail || '').toLowerCase() === lowerMem;
            const isSelf = lowerMem === myEmail.toLowerCase();
            const dirUser = directoryUsers.find((u) => u.email.toLowerCase() === lowerMem);
            const frUser = friendsList.find((f) => f.email.toLowerCase() === lowerMem);
            const info = localRegistered[lowerMem];
            const displayName = dirUser?.fullName || frUser?.name || info?.fullName || memEmail.split('@')[0];
            const rawTitle = dirUser?.academicTitle || frUser?.title || info?.academicTitle || '';
            const rawDept = dirUser?.department || frUser?.dept || info?.department || '';
            const subtitle = rawTitle || rawDept ? `${[rawTitle, rawDept].filter(Boolean).join(' • ')} (${memEmail})` : memEmail;

            return (
              <div key={idx} className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200 hover:border-slate-300 transition-all gap-2 group">
                <div
                  className="flex items-center gap-2.5 min-w-0 flex-1 cursor-pointer"
                  onClick={() => onOpenProfile?.(memEmail, displayName)}
                  title="Bấm để xem thông tin cá nhân của giảng viên"
                >
                  <UserAvatar email={memEmail} name={displayName} size="sm" rounded="rounded-lg" className="shrink-0 group-hover:ring-2 group-hover:ring-teal-500/30 transition-all" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <p className="font-semibold text-slate-900 truncate group-hover:text-teal-700 transition-colors">{displayName}</p>
                      {isMemOwner && (
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-100 text-amber-800 border border-amber-200 shrink-0">
                          Trưởng nhóm
                        </span>
                      )}
                      {isSelf && (
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 shrink-0">
                          Bạn
                        </span>
                      )}
                    </div>
                    <p className="text-[10px] text-slate-500 truncate">{subtitle}</p>
                  </div>
                </div>

                {!isSelf && (
                  <div className="flex items-center gap-1.5 shrink-0">
                    {!isExcludedAdminAccount(memEmail, displayName, rawTitle) && (() => {
                      const fType = locallySentFriends.has(lowerMem)
                        ? 'sent_pending'
                        : getFriendshipState
                        ? getFriendshipState(memEmail)?.type
                        : frUser
                        ? 'friend'
                        : 'none';
                      if (fType === 'friend') {
                        return (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 inline-flex items-center gap-1">
                            <Check className="w-2.5 h-2.5" />
                            <span>Bạn bè</span>
                          </span>
                        );
                      }
                      if (fType === 'sent_pending' || fType === 'received_pending') {
                        return (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 inline-flex items-center gap-1">
                            <Clock className="w-2.5 h-2.5" />
                            <span>{fType === 'received_pending' ? 'Chờ phản hồi' : 'Đã gửi'}</span>
                          </span>
                        );
                      }
                      if (onSendFriendRequestToMember) {
                        return (
                          <button
                            data-testid={`qgroup-details-add-friend-member-btn-${idx}`}
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setLocallySentFriends((prev) => new Set(prev).add(lowerMem));
                              onSendFriendRequestToMember(memEmail, displayName);
                            }}
                            className="px-2 py-1 rounded-md text-[10.5px] font-semibold text-[#008689] bg-teal-50 hover:bg-teal-100 border border-teal-200 flex items-center gap-1 transition-colors cursor-pointer"
                            title={`Gửi lời mời kết bạn tới ${displayName}`}
                          >
                            <UserPlus className="w-3 h-3" />
                            <span>Kết bạn</span>
                          </button>
                        );
                      }
                      return null;
                    })()}

                    {isOwner && !isMemOwner && onTransferOwnershipToMember && (
                      <button
                        data-testid={`qgroup-details-transfer-member-btn-${idx}`}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onTransferOwnershipToMember(memEmail);
                        }}
                        className="px-2 py-1 rounded-md text-[10.5px] font-medium text-amber-800 bg-amber-50 hover:bg-amber-100 border border-amber-200 flex items-center gap-1 transition-colors cursor-pointer"
                        title="Chỉ định thành viên này làm Trưởng nhóm mới"
                      >
                        <ShieldCheck className="w-3 h-3 text-amber-600" />
                        <span>Chuyển quyền</span>
                      </button>
                    )}

                    {isOwner && !isMemOwner && onKickMember && (
                      <button
                        data-testid={`qgroup-details-kick-member-btn-${idx}`}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onKick(memEmail, displayName);
                        }}
                        className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                        title="Mời thành viên ra khỏi nhóm"
                      >
                        <UserMinus className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
