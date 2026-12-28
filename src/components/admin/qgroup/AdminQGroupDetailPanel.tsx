import React from 'react';
import {
  Check,
  Crown,
  Lock,
  MessageSquare,
  Pin,
  Send,
  Settings,
  Shield,
  Trash2,
  Unlock,
  UserPlus,
  Users,
} from 'lucide-react';

interface AdminQGroupDetailPanelProps {
  selectedGroup: any;
  workspaceTab: 'messages' | 'members' | 'settings';
  setWorkspaceTab: (tab: 'messages' | 'members' | 'settings') => void;
  confirmDeleteId: string | null;
  setConfirmDeleteId: (id: string | null) => void;
  busyKey: string | null;
  msgText: string;
  setMsgText: (v: string) => void;
  pinNewMsg: boolean;
  setPinNewMsg: (v: boolean) => void;
  addMemberEmail: string;
  setAddMemberEmail: (v: string) => void;
  editName: string;
  setEditName: (v: string) => void;
  editDept: string;
  setEditDept: (v: string) => void;
  editDesc: string;
  setEditDesc: (v: string) => void;
  editPolicy: string;
  setEditPolicy: (v: string) => void;
  editOwner: string;
  setEditOwner: (v: string) => void;
  onRunGroupAction: (groupId: string, action: string) => void;
  onSendAdminMessage: (e: React.FormEvent) => void;
  onRunMsgAction: (msgId: string, action: 'pin' | 'unpin' | 'delete') => void;
  onRunMemberAction: (action: string, email: string) => void;
  onSaveSettings: (e: React.FormEvent) => void;
}

export const AdminQGroupDetailPanel: React.FC<AdminQGroupDetailPanelProps> = ({
  selectedGroup,
  workspaceTab,
  setWorkspaceTab,
  confirmDeleteId,
  setConfirmDeleteId,
  busyKey,
  msgText,
  setMsgText,
  pinNewMsg,
  setPinNewMsg,
  addMemberEmail,
  setAddMemberEmail,
  editName,
  setEditName,
  editDept,
  setEditDept,
  editDesc,
  setEditDesc,
  editPolicy,
  setEditPolicy,
  editOwner,
  setEditOwner,
  onRunGroupAction,
  onSendAdminMessage,
  onRunMsgAction,
  onRunMemberAction,
  onSaveSettings,
}) => {
  if (!selectedGroup) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
        <Users className="w-8 h-8 mb-2 text-slate-300" />
        <p>Chọn một nhóm Q-Group bên trái để quản lý tin nhắn, thành viên và phân quyền.</p>
      </div>
    );
  }

  return (
    <>
      <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h4 className="text-sm font-extrabold text-slate-900 truncate">{selectedGroup.name}</h4>
            <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-mono">{selectedGroup.code || 'DM'}</span>
            {selectedGroup.isLocked && <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px] font-bold">Đang khóa chat</span>}
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5 truncate">
            Trưởng nhóm: <strong>{selectedGroup.ownerEmail}</strong> • {(selectedGroup.members || []).length} thành viên
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            data-testid="admin-qgroup-lock-btn"
            onClick={() => onRunGroupAction(selectedGroup.id, selectedGroup.isLocked ? 'unlock' : 'lock')}
            className="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
          >
            {selectedGroup.isLocked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
            <span>{selectedGroup.isLocked ? 'Mở khóa nhóm' : 'Khóa nhóm'}</span>
          </button>
          {confirmDeleteId === selectedGroup.id ? (
            <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-2 py-1">
              <button type="button" data-testid="admin-qgroup-confirm-del-btn" onClick={() => onRunGroupAction(selectedGroup.id, 'delete')} className="text-[11px] font-extrabold text-rose-700 hover:underline cursor-pointer">Xác nhận giải tán</button>
              <button type="button" data-testid="admin-qgroup-cancel-del-btn" onClick={() => setConfirmDeleteId(null)} className="text-[11px] text-slate-500 ml-1 cursor-pointer">Hủy</button>
            </div>
          ) : (
            <button type="button" data-testid="admin-qgroup-delete-btn" onClick={() => setConfirmDeleteId(selectedGroup.id)} className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer" title="Giải tán nhóm vĩnh viễn"><Trash2 className="w-3.5 h-3.5" /></button>
          )}
        </div>
      </div>

      <div className="px-5 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50/50 text-xs">
        {[
          { id: 'messages' as const, label: `Tin nhắn (${(selectedGroup.messages || []).length})`, icon: MessageSquare },
          { id: 'members' as const, label: `Thành viên (${(selectedGroup.members || []).length})`, icon: Users },
          { id: 'settings' as const, label: 'Cài đặt nhóm', icon: Settings },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button key={tab.id} type="button" data-testid={`admin-qgroup-tab-${tab.id}-btn`} onClick={() => setWorkspaceTab(tab.id)} className={`px-3 py-1.5 rounded-xl font-bold inline-flex items-center gap-1.5 transition-all cursor-pointer ${workspaceTab === tab.id ? 'bg-white text-[#008689] shadow-sm border border-slate-200/80' : 'text-slate-600 hover:text-slate-900'}`}>
              <Icon className="w-3.5 h-3.5" /><span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {workspaceTab === 'messages' && (
        <>
          <div className="flex-1 overflow-y-auto p-5 space-y-2.5 max-h-[400px]">
            {(selectedGroup.messages || []).length === 0 ? (
              <p className="text-center text-xs text-slate-400 py-10">Chưa có tin nhắn nào trong nhóm.</p>
            ) : (
              (selectedGroup.messages || []).map((m: any) => (
                <div key={m.id} className="p-3 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-[11px]">
                      <span className="font-bold text-slate-800">{m.senderName || m.senderEmail}</span>
                      {m.senderRole === 'ADMIN' && <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[9px] font-bold">Ban Quản Trị</span>}
                      {m.isPinned && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[9px] font-bold">Đã ghim</span>}
                      <span className="text-slate-400">• {m.timestamp || ''}</span>
                    </div>
                    <p className="text-xs text-slate-700 mt-1 whitespace-pre-line">{m.content || m.text || '(Tệp đính kèm)'}</p>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button type="button" data-testid="admin-qgroup-msg-pin-btn" onClick={() => onRunMsgAction(m.id, m.isPinned ? 'unpin' : 'pin')} className="p-1.5 rounded-lg hover:bg-amber-100 text-amber-700 cursor-pointer" title={m.isPinned ? 'Bỏ ghim tin nhắn' : 'Ghim tin nhắn'}><Pin className="w-3.5 h-3.5" /></button>
                    <button type="button" data-testid="admin-qgroup-msg-del-btn" onClick={() => onRunMsgAction(m.id, 'delete')} className="p-1.5 rounded-lg hover:bg-rose-100 text-rose-600 cursor-pointer" title="Xóa tin nhắn"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                </div>
              ))
            )}
          </div>

          <form onSubmit={onSendAdminMessage} className="p-3.5 border-t border-slate-100 space-y-2">
            <div className="flex items-center gap-2">
              <input type="text" data-testid="admin-qgroup-msg-input" value={msgText} onChange={(e) => setMsgText(e.target.value)} placeholder="Gửi tin nhắn hoặc thông báo chính thức vào nhóm..." className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]" />
              <button type="submit" data-testid="admin-qgroup-msg-send-btn" disabled={!msgText.trim() || busyKey === 'send-msg'} className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007072] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"><Send className="w-3.5 h-3.5" /><span>Gửi</span></button>
            </div>
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
              <input type="checkbox" data-testid="admin-qgroup-msg-pin-new-checkbox" checked={pinNewMsg} onChange={(e) => setPinNewMsg(e.target.checked)} />
              <span>Ghim thông báo này trong nhóm</span>
            </label>
          </form>
        </>
      )}

      {workspaceTab === 'members' && (
        <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[480px]">
          <div className="flex items-center gap-2">
            <input type="email" data-testid="admin-qgroup-add-member-input" value={addMemberEmail} onChange={(e) => setAddMemberEmail(e.target.value)} placeholder="Nhập email giảng viên để thêm trực tiếp vào nhóm..." className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#008689]" />
            <button type="button" data-testid="admin-qgroup-add-member-btn" disabled={!addMemberEmail.trim()} onClick={() => onRunMemberAction('add', addMemberEmail)} className="px-3.5 py-2 rounded-xl bg-[#008689] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"><UserPlus className="w-3.5 h-3.5" /><span>Thêm thành viên</span></button>
          </div>

          {(selectedGroup.pendingRequests || []).length > 0 && (
            <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2">
              <div className="text-[11px] font-extrabold text-amber-900">Yêu cầu chờ duyệt ({selectedGroup.pendingRequests.length})</div>
              {selectedGroup.pendingRequests.map((req: any, idx: number) => {
                const email = typeof req === 'string' ? req : req.email;
                return (
                  <div key={email || idx} className="flex items-center justify-between gap-2 text-xs bg-white px-3 py-2 rounded-lg border border-amber-100">
                    <span className="font-semibold text-slate-800">{email}</span>
                    <div className="flex items-center gap-1.5">
                      <button type="button" data-testid="admin-qgroup-req-approve-btn" onClick={() => onRunMemberAction('approve_request', email)} className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-bold cursor-pointer">Duyệt</button>
                      <button type="button" data-testid="admin-qgroup-req-reject-btn" onClick={() => onRunMemberAction('reject_request', email)} className="px-2.5 py-1 rounded-lg bg-slate-200 text-slate-700 text-[11px] font-bold cursor-pointer">Từ chối</button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl">
            {(selectedGroup.members || []).map((email: string) => {
              const clean = String(email).toLowerCase();
              const isOwner = clean === String(selectedGroup.ownerEmail || '').toLowerCase();
              const isAdm = (selectedGroup.admins || []).some((a: string) => a.toLowerCase() === clean);
              return (
                <div key={clean} className="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-semibold text-slate-800 truncate">{clean}</span>
                    {isOwner && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-bold">Trưởng nhóm</span>}
                    {!isOwner && isAdm && <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[10px] font-bold">Phó nhóm</span>}
                  </div>
                  {!isOwner && (
                    <div className="flex items-center gap-1">
                      <button type="button" data-testid="admin-qgroup-member-admin-btn" onClick={() => onRunMemberAction(isAdm ? 'remove_admin' : 'make_admin', clean)} className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-[10px] font-bold text-slate-700 inline-flex items-center gap-1 cursor-pointer"><Shield className="w-3 h-3" /><span>{isAdm ? 'Hạ phó' : 'Phó nhóm'}</span></button>
                      <button type="button" data-testid="admin-qgroup-member-owner-btn" onClick={() => onRunMemberAction('transfer_owner', clean)} className="px-2 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-[10px] font-bold text-amber-800 inline-flex items-center gap-1 cursor-pointer"><Crown className="w-3 h-3" /><span>Chuyển chủ</span></button>
                      <button type="button" data-testid="admin-qgroup-member-remove-btn" onClick={() => onRunMemberAction('remove', clean)} className="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-[10px] font-bold text-rose-700 cursor-pointer">Kích</button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {workspaceTab === 'settings' && (
        <form onSubmit={onSaveSettings} className="p-5 space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-bold text-slate-700 mb-1">Tên nhóm Q-Group</label>
              <input
                type="text"
                data-testid="admin-qgroup-edit-name-input"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200"
                required
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Khoa / Bộ môn</label>
              <input
                type="text"
                data-testid="admin-qgroup-edit-dept-input"
                value={editDept}
                onChange={(e) => setEditDept(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Chính sách gia nhập</label>
              <select
                data-testid="admin-qgroup-edit-policy-select"
                value={editPolicy}
                onChange={(e) => setEditPolicy(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white"
              >
                <option value="open">Tự do tham gia (Open)</option>
                <option value="approval">Cần duyệt yêu cầu (Approval)</option>
                <option value="invite_only">Chỉ theo lời mời (Invite Only)</option>
              </select>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Email Trưởng nhóm</label>
              <input
                type="email"
                data-testid="admin-qgroup-edit-owner-input"
                value={editOwner}
                onChange={(e) => setEditOwner(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200"
              />
            </div>
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Mô tả nhóm</label>
            <textarea
              data-testid="admin-qgroup-edit-desc-input"
              rows={3}
              value={editDesc}
              onChange={(e) => setEditDesc(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              data-testid="admin-qgroup-edit-save-btn"
              disabled={busyKey === 'save-settings'}
              className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Check className="w-3.5 h-3.5" />
              <span>Lưu cài đặt nhóm</span>
            </button>
          </div>
        </form>
      )}
    </>
  );
};
