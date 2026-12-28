import React from 'react';
import {
  CheckCircle2,
  Copy,
  Globe,
  Lock,
  LogOut,
  Save,
  Settings,
  ShieldCheck,
  Trash2,
  UserMinus,
} from 'lucide-react';
import type { QGroup } from '../../../types';

interface ChannelDetailsAboutTabProps {
  group: QGroup;
  isDirect: boolean;
  isStudent: boolean;
  isPartnerStudent: boolean;
  isOwner: boolean;
  dmInfo: {
    displayName: string;
    partnerEmail?: string;
    avatarInitials: string;
  };
  joinPolicyLabel: string;
  editName: string;
  setEditName: (v: string) => void;
  editDept: string;
  setEditDept: (v: string) => void;
  editDesc: string;
  setEditDesc: (v: string) => void;
  editJoinPolicy: 'open' | 'approval_required' | 'invite_only';
  setEditJoinPolicy: (v: 'open' | 'approval_required' | 'invite_only') => void;
  isSaving: boolean;
  saveSuccess: boolean;
  onSaveChannelSettings: () => void;
  onDeleteChat?: () => void;
  onUnfriend?: (email: string, name?: string) => void;
  onDisbandGroup?: () => void;
  onLeaveGroup: () => void;
}

export const ChannelDetailsAboutTab: React.FC<ChannelDetailsAboutTabProps> = ({
  group,
  isDirect,
  isStudent,
  isPartnerStudent,
  isOwner,
  dmInfo,
  joinPolicyLabel,
  editName,
  setEditName,
  editDept,
  setEditDept,
  editDesc,
  setEditDesc,
  editJoinPolicy,
  setEditJoinPolicy,
  isSaving,
  saveSuccess,
  onSaveChannelSettings,
  onDeleteChat,
  onUnfriend,
  onDisbandGroup,
  onLeaveGroup,
}) => {
  if (isDirect) {
    return (
      <div className="space-y-4">
        <div className="p-4 rounded-2xl bg-gradient-to-br from-slate-50 to-teal-50/30 border border-slate-200 space-y-3">
          <div className="flex items-center gap-3.5">
            <div className="w-12 h-12 rounded-2xl bg-slate-900 text-white font-bold text-base flex items-center justify-center shrink-0 shadow-sm">
              {dmInfo.avatarInitials}
            </div>
            <div className="min-w-0">
              <h4 className="text-sm font-bold text-slate-900 truncate">{dmInfo.displayName}</h4>
              <p className="text-xs text-slate-500 truncate">{dmInfo.partnerEmail}</p>
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[10px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 mt-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 inline-block" />
                Đang kết nối bạn bè 1-1
              </span>
            </div>
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
          <span className="font-semibold text-slate-500 uppercase text-[10px] tracking-wide">Trạng thái hội thoại</span>
          <p className="text-slate-700 leading-relaxed font-normal">
            {isStudent || isPartnerStudent
              ? 'Toàn bộ tin nhắn và tệp đính kèm được bảo mật riêng tư bên trong luồng hội thoại học tập.'
              : 'Toàn bộ tin nhắn và tài liệu đính kèm giữa Thầy/Cô và đồng nghiệp được bảo mật và mã hóa hai chiều.'}
          </p>
        </div>

        <div className="space-y-2 pt-2 border-t border-slate-100">
          {onDeleteChat && (
            <button
              data-testid="qgroup-details-delete-dm-btn"
              type="button"
              onClick={onDeleteChat}
              className="w-full py-2.5 rounded-xl border border-slate-300 hover:bg-slate-100 text-slate-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <Trash2 className="w-4 h-4 text-slate-500" />
              <span>Xóa toàn bộ tin nhắn đoạn chat</span>
            </button>
          )}
          {onUnfriend && (
            <button
              data-testid="qgroup-details-unfriend-btn"
              type="button"
              onClick={() => onUnfriend(dmInfo.partnerEmail || '', dmInfo.displayName)}
              className="w-full py-2.5 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <UserMinus className="w-4 h-4 text-rose-600" />
              <span>{isStudent || isPartnerStudent ? 'Hủy kết bạn' : 'Hủy kết bạn với đồng nghiệp'}</span>
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 bg-slate-50/60 p-4 rounded-xl border border-slate-200">
        <div className="flex items-center justify-between border-b border-slate-200 pb-2">
          <span className="font-bold text-slate-800 flex items-center gap-1.5">
            <Settings className="w-3.5 h-3.5 text-slate-600" />
            <span>Thông tin kênh học thuật</span>
          </span>
          {!isOwner && <span className="text-[10px] text-slate-500 italic">Chế độ chỉ xem</span>}
        </div>

        <div>
          <label className="font-semibold text-slate-700 block mb-1">Tên kênh học thuật</label>
          <input
            data-testid="qgroup-details-name-input"
            type="text"
            value={editName}
            onChange={(e) => setEditName(e.target.value)}
            disabled={!isOwner}
            className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs disabled:opacity-60 font-medium text-slate-800"
          />
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Khoa / Bộ môn</label>
            <input
              data-testid="qgroup-details-dept-input"
              type="text"
              value={editDept}
              onChange={(e) => setEditDept(e.target.value)}
              disabled={!isOwner}
              className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs disabled:opacity-60 text-slate-800"
              placeholder="Chung"
            />
          </div>
          <div>
            <label className="font-semibold text-slate-700 block mb-1">Trưởng nhóm</label>
            <input
              data-testid="qgroup-details-owner-input"
              type="text"
              readOnly
              value={group.ownerName || group.ownerEmail || 'Hồ Anh Vũ'}
              className="w-full px-3 py-2 bg-slate-100 border border-slate-200 rounded-lg text-xs font-semibold text-slate-700"
            />
          </div>
        </div>

        <div>
          <label className="font-semibold text-slate-700 block mb-1">Mục đích & Nội dung hoạt động</label>
          <textarea
            data-testid="qgroup-details-desc-input"
            rows={2}
            value={editDesc}
            onChange={(e) => setEditDesc(e.target.value)}
            disabled={!isOwner}
            className="w-full p-2.5 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 resize-none text-xs disabled:opacity-60 leading-relaxed text-slate-800"
            placeholder="Trao đổi câu hỏi, chia sẻ giáo trình và ma trận đề thi..."
          />
        </div>

        <div>
          <label className="font-semibold text-slate-700 block mb-1">Chế độ tham gia</label>
          {isOwner ? (
            <select
              data-testid="qgroup-details-policy-select"
              value={editJoinPolicy}
              onChange={(e) => setEditJoinPolicy(e.target.value as any)}
              className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs text-slate-800 font-medium"
            >
              <option value="open">Công khai (Mọi giảng viên đều có thể tham gia)</option>
              <option value="approval_required">Cần phê duyệt (Yêu cầu Trưởng nhóm duyệt trước)</option>
              <option value="invite_only">Riêng tư (Chỉ khi được mời trực tiếp)</option>
            </select>
          ) : (
            <div className="p-2.5 bg-white rounded-lg border border-slate-200 flex items-center justify-between text-slate-800 font-medium">
              <span>{joinPolicyLabel}</span>
              {group.joinPolicy === 'invite_only' ? (
                <Lock className="w-4 h-4 text-slate-500" />
              ) : group.joinPolicy === 'approval_required' ? (
                <ShieldCheck className="w-4 h-4 text-slate-500" />
              ) : (
                <Globe className="w-4 h-4 text-slate-500" />
              )}
            </div>
          )}
        </div>

        {isOwner && (
          <div className="pt-1 flex items-center justify-between">
            {saveSuccess ? (
              <span className="text-[11px] font-semibold text-emerald-700 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Đã lưu thành công!</span>
              </span>
            ) : <span />}
            <button
              data-testid="qgroup-details-save-btn"
              type="button"
              onClick={onSaveChannelSettings}
              disabled={isSaving || !editName.trim()}
              className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs flex items-center gap-1.5 cursor-pointer shadow-sm transition-colors"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{isSaving ? 'Đang lưu...' : 'Lưu thay đổi'}</span>
            </button>
          </div>
        )}
      </div>

      <div className="p-3.5 rounded-xl border border-slate-200 space-y-2 bg-white">
        <span className="font-semibold text-slate-700 block">Mã liên kết phòng học thuật</span>
        <div className="flex items-center gap-2">
          <input
            data-testid="qgroup-details-code-input"
            type="text"
            readOnly
            value={group.code}
            className="flex-1 px-3 py-2 bg-slate-100 rounded-lg font-mono text-slate-800 font-bold outline-none border border-slate-200"
          />
          <button
            data-testid="qgroup-details-copy-code-btn"
            type="button"
            onClick={() => void navigator.clipboard.writeText(group.code).catch(() => {})}
            className="px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold cursor-pointer transition-colors flex items-center gap-1"
          >
            <Copy className="w-3.5 h-3.5" />
            <span>Sao chép</span>
          </button>
        </div>
      </div>

      <div className="pt-2 border-t border-slate-200 space-y-2">
        {isOwner ? (
          onDisbandGroup && (
            <button
              data-testid="qgroup-details-disband-btn"
              type="button"
              onClick={onDisbandGroup}
              className="w-full py-2.5 rounded-xl border border-rose-200 bg-rose-50/60 hover:bg-rose-100 text-rose-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <Trash2 className="w-4 h-4 text-rose-600" />
              <span>Giải tán nhóm vĩnh viễn</span>
            </button>
          )
        ) : (
          <button
            data-testid="qgroup-details-leave-btn"
            type="button"
            onClick={onLeaveGroup}
            className="w-full py-2.5 rounded-xl border border-slate-300 hover:bg-rose-50 hover:border-rose-300 text-slate-700 hover:text-rose-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
            <span>Rời khỏi kênh này</span>
          </button>
        )}
      </div>
    </div>
  );
};
