import React, { useEffect, useState } from 'react';
import {
  Archive,
  CheckCircle2,
  Copy,
  Hash,
  Link2,
  Loader2,
  LogOut,
  Megaphone,
  Pin,
  PinOff,
  RefreshCw,
  Save,
  Settings,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import type { StudyGroupSummary } from './studyGroupTypes';
import { StudyGroupMembersTab } from './StudyGroupMembersTab';
import { StudyGroupAnnouncementsTab } from './StudyGroupAnnouncementsTab';

interface StudyGroupSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  group: StudyGroupSummary;
  currentUser: UserProfile;
  isStudent?: boolean;
  initialTab?: 'about' | 'members' | 'announcements';
  onUpdated?: (updatedGroup: StudyGroupSummary) => void;
  onMembersChanged?: () => void;
  onDeleteRequest?: (group: StudyGroupSummary) => void;
  onLeaveRequest?: (group: StudyGroupSummary) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyGroupSettingsModal: React.FC<StudyGroupSettingsModalProps> = ({
  isOpen,
  onClose,
  group,
  currentUser,
  isStudent = false,
  initialTab = 'about',
  onUpdated,
  onMembersChanged,
  onDeleteRequest,
  onLeaveRequest,
  onShowToast,
}) => {
  const [activeTab, setActiveTab] = useState<'about' | 'members' | 'announcements'>(initialTab);
  const [name, setName] = useState(group.name || '');
  const [subject, setSubject] = useState(group.subject || '');
  const [semester, setSemester] = useState(group.semester || 'HK1 2026-2027');
  const [description, setDescription] = useState(group.description || '');
  const [joinPolicy, setJoinPolicy] = useState<'auto' | 'approval' | 'closed'>(
    (group.joinPolicy as 'auto' | 'approval' | 'closed') || 'auto'
  );
  const [isPublic, setIsPublic] = useState(Boolean(group.isPublic));
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [mutating, setMutating] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setActiveTab(initialTab);
      setName(group.name || '');
      setSubject(group.subject || '');
      setSemester(group.semester || 'HK1 2026-2027');
      setDescription(group.description || '');
      setJoinPolicy((group.joinPolicy as 'auto' | 'approval' | 'closed') || 'auto');
      setIsPublic(Boolean(group.isPublic));
      setSaveSuccess(false);
    }
  }, [isOpen, initialTab, group]);

  if (!isOpen) return null;

  const isCoLecturer = !isStudent && group.myMemberRole === 'co_lecturer';
  const isPrimaryOwner = !isStudent && !isCoLecturer;
  const canEdit = !isStudent;
  const pendingCount = Number(group.pendingCount || 0);

  const joinPolicyLabel =
    group.joinPolicy === 'approval'
      ? 'Cần duyệt'
      : group.joinPolicy === 'closed'
      ? 'Tạm khóa'
      : 'Công khai vào bằng mã';

  const patchGroup = async (payload: Record<string, any>, successMsg: string, closeAfter = false) => {
    setMutating(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(group.id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.group) {
        onShowToast?.('error', 'Không thể cập nhật', data?.detail || 'Vui lòng thử lại.');
        return false;
      }
      window.dispatchEvent(
        new CustomEvent('quanta:study-groups-sync', {
          detail: { action: 'update', group: data.group, select: false },
        })
      );
      onUpdated?.(data.group);
      onShowToast?.('success', 'Đã cập nhật lớp', successMsg);
      if (closeAfter) onClose();
      return true;
    } finally {
      setMutating(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canEdit || !name.trim() || saving) return;
    setSaving(true);
    try {
      const ok = await patchGroup(
        {
          name: name.trim(),
          subject: subject.trim() || 'Chung',
          semester: semester.trim() || 'HK1 2026-2027',
          description: description.trim(),
          join_policy: joinPolicy,
          is_public: isPublic,
        },
        'Đã lưu cấu hình lớp học tập.'
      );
      if (ok) {
        setSaveSuccess(true);
        setTimeout(() => setSaveSuccess(false), 2500);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleCopyInviteLink = () => {
    const inviteUrl = new URL(window.location.origin);
    inviteUrl.searchParams.set('joinStudyGroup', group.joinCode || group.id);
    void navigator.clipboard?.writeText(inviteUrl.toString()).catch(() => {});
    onShowToast?.('success', 'Đã sao chép link mời lớp', inviteUrl.toString());
  };

  const tabs: Array<{
    id: 'about' | 'members' | 'announcements';
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    badge?: number;
  }> = [
    {
      id: 'about',
      label: isStudent ? 'Thông tin lớp' : 'Thông tin & Cài đặt',
      icon: Settings,
    },
    {
      id: 'members',
      label: `Thành viên (${group.memberCount || 0})`,
      icon: Users,
      badge: !isStudent && pendingCount > 0 ? pendingCount : undefined,
    },
    {
      id: 'announcements',
      label: 'Thông báo lớp',
      icon: Megaphone,
    },
  ];

  return (
    <div
      data-testid="qgroup-study-settings-modal"
      className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/50 p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl max-w-lg w-full border border-slate-200 shadow-2xl overflow-hidden flex flex-col max-h-[88vh] animate-fade-in"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header matching ChannelDetailsModal */}
        <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-lg bg-slate-200 text-slate-700 flex items-center justify-center font-bold text-sm shrink-0">
              <Hash className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900 truncate">
                  {isStudent ? `Chi tiết lớp học #${group.name}` : `Chi tiết & Cài đặt lớp #${group.name}`}
                </h3>
                {!isStudent && (
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-semibold border shrink-0 ${
                      isCoLecturer
                        ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                        : 'bg-emerald-100 text-emerald-800 border-emerald-200'
                    }`}
                  >
                    {isCoLecturer ? 'Đồng GV' : 'Trưởng nhóm'}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-500 font-mono mt-0.5 truncate">
                Mã: <strong className="text-slate-800">{group.joinCode || group.id}</strong> • {joinPolicyLabel}
              </p>
            </div>
          </div>
          <button
            data-testid="qgroup-study-settings-close-btn"
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg bg-white hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center cursor-pointer border border-slate-200 transition-colors shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Underline Tab Bar matching ChannelDetailsModal */}
        <div className="flex items-center gap-4 px-5 pt-1 border-b border-slate-200 bg-white overflow-x-auto">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                data-testid={`qgroup-study-settings-tab-${tab.id}-btn`}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`pb-2.5 pt-2 text-xs font-semibold border-b-2 transition-all flex items-center gap-1.5 cursor-pointer whitespace-nowrap relative ${
                  activeTab === tab.id
                    ? 'border-slate-900 text-slate-900 font-bold'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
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

        {/* Tab Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {activeTab === 'about' && (
            <div className="space-y-4">
              <form
                onSubmit={handleSave}
                className="space-y-3 bg-slate-50/60 p-4 rounded-xl border border-slate-200"
              >
                <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                  <span className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Settings className="w-3.5 h-3.5 text-slate-600" />
                    <span>Thông tin lớp học tập</span>
                  </span>
                  {!canEdit && <span className="text-[10px] text-slate-500 italic">Chế độ chỉ xem</span>}
                </div>

                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Tên lớp học tập</label>
                  <input
                    data-testid="qgroup-study-settings-name-input"
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={!canEdit}
                    className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs disabled:opacity-60 font-medium text-slate-800"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="font-semibold text-slate-700 block mb-1">Môn học / Học phần</label>
                    <input
                      data-testid="qgroup-study-settings-subject-input"
                      type="text"
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                      disabled={!canEdit}
                      className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs disabled:opacity-60 text-slate-800"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-700 block mb-1">Học kỳ</label>
                    <input
                      data-testid="qgroup-study-settings-semester-input"
                      type="text"
                      value={semester}
                      onChange={(e) => setSemester(e.target.value)}
                      disabled={!canEdit}
                      className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs disabled:opacity-60 text-slate-800"
                    />
                  </div>
                </div>

                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Chế độ tham gia</label>
                  <select
                    data-testid="qgroup-study-settings-policy-select"
                    value={joinPolicy}
                    onChange={(e) => setJoinPolicy(e.target.value as 'auto' | 'approval' | 'closed')}
                    disabled={!canEdit}
                    className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 text-xs text-slate-800 font-medium disabled:opacity-60"
                  >
                    <option value="auto">Sinh viên nhập mã vào thẳng lớp (Tự động duyệt)</option>
                    <option value="approval">Sinh viên xin vào, Giảng viên duyệt thủ công</option>
                    <option value="closed">Tạm khóa nhận thêm sinh viên</option>
                  </select>
                </div>

                <div>
                  <label className="font-semibold text-slate-700 block mb-1">Mô tả lớp học</label>
                  <textarea
                    data-testid="qgroup-study-settings-desc-textarea"
                    rows={2}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    disabled={!canEdit}
                    placeholder="Nội dung ôn tập, lịch thi thử và ghi chú cho lớp..."
                    className="w-full p-2.5 bg-white border border-slate-300 rounded-lg outline-none focus:border-slate-900 resize-none text-xs disabled:opacity-60 leading-relaxed text-slate-800"
                  />
                </div>

                {canEdit && (
                  <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer pt-0.5">
                    <input
                      data-testid="qgroup-study-settings-public-checkbox"
                      type="checkbox"
                      checked={isPublic}
                      onChange={(e) => setIsPublic(e.target.checked)}
                    />
                    <span>Hiển thị trong danh sách lớp công khai để HS/SV tìm kiếm</span>
                  </label>
                )}

                {canEdit && (
                  <div className="pt-1 flex items-center justify-between">
                    {saveSuccess ? (
                      <span className="text-[11px] font-semibold text-emerald-700 flex items-center gap-1">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Đã lưu thành công!</span>
                      </span>
                    ) : (
                      <span />
                    )}
                    <button
                      data-testid="qgroup-study-settings-save-btn"
                      type="submit"
                      disabled={saving || !name.trim()}
                      className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs flex items-center gap-1.5 cursor-pointer shadow-sm transition-colors"
                    >
                      {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                      <span>{saving ? 'Đang lưu...' : 'Lưu thay đổi'}</span>
                    </button>
                  </div>
                )}
              </form>

              {/* Mã liên kết lớp học (style y hệt ChannelDetailsModal) */}
              <div className="p-3.5 rounded-xl border border-slate-200 space-y-2.5 bg-white">
                <span className="font-semibold text-slate-700 block">Mã tham gia lớp học tập</span>
                <div className="flex items-center gap-2">
                  <input
                    data-testid="qgroup-study-settings-code-input"
                    type="text"
                    readOnly
                    value={group.joinCode || group.id}
                    className="flex-1 px-3 py-2 bg-slate-100 rounded-lg font-mono text-slate-800 font-bold outline-none border border-slate-200"
                  />
                  <button
                    data-testid="qgroup-study-settings-copy-code-btn"
                    type="button"
                    onClick={() => {
                      const code = group.joinCode || group.id;
                      void navigator.clipboard?.writeText(code).catch(() => {});
                      onShowToast?.('info', 'Đã sao chép mã lớp', code);
                    }}
                    className="px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold cursor-pointer transition-colors flex items-center gap-1"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>Sao chép</span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    data-testid="qgroup-study-settings-copy-link-btn"
                    onClick={handleCopyInviteLink}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <Link2 className="w-3.5 h-3.5" />
                    <span>Sao chép link mời</span>
                  </button>
                  {canEdit && (
                    <>
                      <button
                        type="button"
                        data-testid="qgroup-study-settings-regen-code-btn"
                        disabled={mutating}
                        onClick={() => void patchGroup({ regenerate_code: true }, 'Đã tạo mã lớp mới.')}
                        className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${mutating ? 'animate-spin' : ''}`} />
                        <span>Tạo mã mới</span>
                      </button>
                      <button
                        type="button"
                        data-testid="qgroup-study-settings-pin-btn"
                        disabled={mutating}
                        onClick={() =>
                          void patchGroup(
                            { is_pinned: !group.isPinned },
                            group.isPinned ? 'Đã bỏ ghim lớp.' : 'Đã ghim lớp lên đầu.'
                          )
                        }
                        className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        {group.isPinned ? (
                          <PinOff className="w-3.5 h-3.5 text-amber-500" />
                        ) : (
                          <Pin className="w-3.5 h-3.5" />
                        )}
                        <span>{group.isPinned ? 'Bỏ ghim' : 'Ghim lớp'}</span>
                      </button>
                      <button
                        type="button"
                        data-testid="qgroup-study-settings-archive-btn"
                        disabled={mutating}
                        onClick={() =>
                          void patchGroup(
                            { is_archived: !group.isArchived },
                            group.isArchived ? 'Đã khôi phục lớp.' : 'Đã lưu trữ lớp.'
                          )
                        }
                        className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        <Archive className="w-3.5 h-3.5" />
                        <span>{group.isArchived ? 'Khôi phục' : 'Lưu trữ'}</span>
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Vùng nguy hiểm (y hệt tone ChannelDetailsModal) */}
              {((isPrimaryOwner && onDeleteRequest) || ((isStudent || isCoLecturer) && onLeaveRequest)) && (
                <div className="p-3.5 rounded-xl bg-rose-50/80 border border-rose-200 space-y-2">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-rose-700">
                    Vùng nguy hiểm
                  </div>
                  {isPrimaryOwner && onDeleteRequest ? (
                    <button
                      type="button"
                      data-testid="qgroup-study-settings-delete-btn"
                      onClick={() => {
                        onClose();
                        onDeleteRequest(group);
                      }}
                      className="w-full py-2 rounded-lg border border-rose-300 bg-white hover:bg-rose-100 text-rose-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-4 h-4 text-rose-600" />
                      <span>Xóa lớp học tập vĩnh viễn</span>
                    </button>
                  ) : (
                    onLeaveRequest && (
                      <button
                        type="button"
                        data-testid="qgroup-study-settings-leave-btn"
                        onClick={() => {
                          onClose();
                          onLeaveRequest(group);
                        }}
                        className="w-full py-2 rounded-lg border border-rose-300 bg-white hover:bg-rose-100 text-rose-700 font-semibold flex items-center justify-center gap-2 transition-colors cursor-pointer"
                      >
                        <LogOut className="w-4 h-4 text-rose-600" />
                        <span>Rời khỏi lớp học tập</span>
                      </button>
                    )
                  )}
                </div>
              )}
            </div>
          )}

          {activeTab === 'members' && (
            <StudyGroupMembersTab
              groupId={group.id}
              joinCode={group.joinCode}
              pendingCount={pendingCount}
              isStudent={isStudent}
              onMembersChanged={onMembersChanged}
              onShowToast={onShowToast}
            />
          )}

          {activeTab === 'announcements' && (
            <StudyGroupAnnouncementsTab
              groupId={group.id}
              currentUser={currentUser}
              isStudent={isStudent}
              onShowToast={onShowToast}
            />
          )}
        </div>
      </div>
    </div>
  );
};
