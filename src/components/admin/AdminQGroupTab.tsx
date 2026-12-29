import React, { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  BookOpen,
  Loader2,
  Plus,
  Power,
  RefreshCw,
  Search,
  Users,
  X,
} from 'lucide-react';
import { useAdminQGroupActions } from './qgroup/useAdminQGroupActions';
import { AdminStudyGroupWorkspace, StudyWarningBadge } from './qgroup/AdminStudyGroupWorkspace';
import { AdminQGroupDetailPanel } from './qgroup/AdminQGroupDetailPanel';
import { AdminQGroupCreateModal } from './qgroup/AdminQGroupCreateModal';

export interface AdminQGroupTabProps {
  actorEmail?: string;
  actorName?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  headerActionsSlot?: HTMLDivElement | null;
}

export const AdminQGroupTab: React.FC<AdminQGroupTabProps> = ({
  actorEmail = 'quizgen.ai.team@gmail.com',
  actorName = 'Ban Quản Trị QuizGen AI',
  onShowToast,
  headerActionsSlot,
}) => {
  const [search, setSearch] = useState('');
  const [workspaceTab, setWorkspaceTab] = useState<'messages' | 'members' | 'settings'>('messages');
  const qg = useAdminQGroupActions({ actorEmail, actorName, onShowToast });

  const filteredStudyGroups = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return qg.studyGroups;
    return qg.studyGroups.filter(
      (sg) =>
        String(sg.name || '').toLowerCase().includes(q) ||
        String(sg.joinCode || '').toLowerCase().includes(q) ||
        String(sg.lecturerName || '').toLowerCase().includes(q) ||
        String(sg.lecturerEmail || '').toLowerCase().includes(q) ||
        String(sg.subject || '').toLowerCase().includes(q)
    );
  }, [qg.studyGroups, search]);

  const filteredGroups = useMemo(() => {
    const q = search.trim().toLowerCase();
    return qg.groups.filter((g) => {
      if (qg.filter === 'groups' && g.isDirect) return false;
      if (qg.filter === 'direct' && !g.isDirect) return false;
      if (qg.filter === 'locked' && !g.isLocked) return false;
      if (!q) return true;
      return (
        String(g.name || '').toLowerCase().includes(q) ||
        String(g.code || '').toLowerCase().includes(q) ||
        String(g.ownerEmail || '').toLowerCase().includes(q) ||
        String(g.department || '').toLowerCase().includes(q)
      );
    });
  }, [qg.groups, search, qg.filter]);

  const actionButtons = (
    <>
      <button
        type="button"
        data-testid="admin-qgroup-feature-toggle-btn"
        disabled={qg.busyKey === 'toggle-qgroup-feature'}
        onClick={() => void qg.handleToggleFeature()}
        title={qg.qgroupEnabled ? 'Q-Group: Đang Mở (Bấm để tạm đóng)' : 'Q-Group: Đang Đóng (Bấm để mở lại)'}
        className={`w-9 h-9 rounded-xl border inline-flex items-center justify-center transition-colors cursor-pointer shadow-sm ${
          qg.qgroupEnabled
            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
            : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
        }`}
      >
        <Power className="w-4 h-4" />
      </button>

      <button type="button" data-testid="admin-qgroup-refresh-btn" onClick={() => void qg.loadData()} disabled={qg.loading} title="Làm mới" className="w-9 h-9 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 inline-flex items-center justify-center cursor-pointer shadow-sm">
        <RefreshCw className={`w-4 h-4 ${qg.loading ? 'animate-spin' : ''}`} />
      </button>

      <button type="button" data-testid="admin-qgroup-new-btn" onClick={() => qg.setShowCreateModal(true)} title="Tạo nhóm mới" className="w-9 h-9 rounded-xl bg-[#008689] hover:bg-[#006e70] text-white inline-flex items-center justify-center shadow-sm cursor-pointer">
        <Plus className="w-4 h-4" />
      </button>
    </>
  );

  return (
    <div className="space-y-2.5 animate-fade-in">
      {headerActionsSlot ? (
        createPortal(actionButtons, headerActionsSlot)
      ) : (
        <div className="bg-white border border-slate-200 rounded-2xl px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 shadow-sm">
          <h3 className="text-xs sm:text-sm font-extrabold text-slate-900 flex items-center gap-2 min-w-0">
            <Users className="w-4 h-4 text-[#008689] shrink-0" />
            <span className="truncate">Quản lý Q-Group &amp; Kênh học tập</span>
          </h3>
          <div className="flex items-center gap-1.5 shrink-0">{actionButtons}</div>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[620px]">
        <div className="lg:col-span-4 min-w-0 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/40">
          <div className="p-3 bg-white border-b border-slate-100 space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
              <input type="text" data-testid="admin-qgroup-search-input" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Tìm tên nhóm, mã QG, email..." className="w-full pl-9 pr-8 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]" />
              {search && (
                <button data-testid="admin-qgroup-search-clear-btn" type="button" onClick={() => setSearch('')} title="Xóa nhanh từ khóa tìm kiếm" className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"><X className="w-3.5 h-3.5" /></button>
              )}
            </div>
            <div className="flex flex-wrap gap-1 bg-slate-100 p-0.5 rounded-xl text-[11px]">
              {[
                { id: 'all' as const, label: `Tất cả (${qg.groups.length})` },
                { id: 'groups' as const, label: 'Nhóm' },
                { id: 'study' as const, label: `Học tập (${qg.studyGroups.length})` },
                { id: 'direct' as const, label: '1-1' },
                { id: 'locked' as const, label: 'Đã khóa' },
              ].map((t) => (
                <button key={t.id} type="button" data-testid={`admin-qgroup-filter-${t.id}-btn`} onClick={() => qg.setFilter(t.id)} className={`flex-1 min-w-[54px] py-1 px-1.5 rounded-lg font-bold transition-all cursor-pointer whitespace-nowrap ${qg.filter === t.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600'}`}>{t.label}</button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100 max-h-[560px]">
            {qg.loading && qg.groups.length === 0 ? (
              <div className="py-16 flex items-center justify-center gap-2 text-xs text-slate-500"><Loader2 className="w-4 h-4 animate-spin text-[#008689]" /><span>Đang tải Q-Group...</span></div>
            ) : qg.filter === 'study' ? (
              filteredStudyGroups.length === 0 ? (
                <p className="py-12 text-center text-xs text-slate-400">Chưa có kênh học tập HS/SV nào phù hợp.</p>
              ) : (
                filteredStudyGroups.map((sg) => {
                  const isSel = qg.selectedStudyId === sg.id;
                  return (
                    <div key={sg.id} data-group-id={sg.id} onClick={() => qg.setSelectedStudyId(sg.id)} className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'}`}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-900 truncate flex items-center gap-1.5"><BookOpen className="w-3.5 h-3.5 text-[#008689] shrink-0" /><span className="truncate">{sg.name}</span></span>
                        <span className="text-[10px] font-mono text-slate-500 shrink-0">{sg.joinCode}</span>
                      </div>
                      <p className="text-[11px] text-slate-500 truncate mt-0.5">GV: {sg.lecturerName || sg.lecturerEmail || '—'}</p>
                      <div className="flex items-center justify-between gap-2 mt-2 text-[10px]">
                        <div className="flex items-center gap-1">
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-bold">{sg.joinPolicy === 'auto' ? 'Tự động vào' : sg.joinPolicy === 'approval' ? 'Cần duyệt' : 'Đã đóng'}</span>
                          {Number(sg.warningCount || 0) > 0 && <StudyWarningBadge count={Number(sg.warningCount)} />}
                        </div>
                        <span className="text-slate-500">{sg.memberCount || 0} SV • {sg.assignmentCount || 0} đề</span>
                      </div>
                    </div>
                  );
                })
              )
            ) : filteredGroups.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-400">Không có nhóm Q-Group nào phù hợp.</p>
            ) : (
              filteredGroups.map((g) => {
                const isSel = qg.selectedId === g.id;
                const reqCnt = (g.pendingRequests || []).length;
                return (
                  <div key={g.id} data-group-id={g.id} onClick={() => qg.setSelectedId(g.id)} className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'}`}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 truncate">{g.name || g.directPartnerName || g.id}</span>
                      <span className="text-[10px] font-mono text-slate-400 shrink-0">{g.code || 'DM'}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate mt-0.5">Trưởng nhóm: {g.ownerEmail || '—'}</p>
                    <div className="flex items-center justify-between gap-2 mt-2 text-[10px]">
                      <div className="flex items-center gap-1">
                        {g.isLocked && <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-bold">Đã khóa</span>}
                        {reqCnt > 0 && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold">{reqCnt} chờ duyệt</span>}
                      </div>
                      <span className="text-slate-500">{(g.members || []).length} TV • {(g.messages || []).length} TN</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="lg:col-span-8 min-w-0 flex flex-col bg-white">
          {qg.filter === 'study' ? (
            <AdminStudyGroupWorkspace
              selectedStudyGroup={qg.selectedStudyGroup} studyAssignments={qg.studyAssignments} loadingStudyAssignments={qg.loadingStudyAssignments}
              confirmDeleteStudyId={qg.confirmDeleteStudyId} setConfirmDeleteStudyId={qg.setConfirmDeleteStudyId}
              confirmDeleteAssignmentId={qg.confirmDeleteAssignmentId} setConfirmDeleteAssignmentId={qg.setConfirmDeleteAssignmentId}
              inspectAssignment={qg.inspectAssignment} setInspectAssignment={qg.setInspectAssignment} busyKey={qg.busyKey}
              onPolicyChange={(id, p) => void qg.handleStudyGroupPolicy(id, p)}
              onDeleteStudyGroup={(id) => void qg.handleDeleteStudyGroup(id)}
              onToggleCloseAssignment={(id, closed) => void qg.handleToggleCloseStudyAssignment(id, closed)}
              onDeleteAssignment={(id) => void qg.handleDeleteStudyAssignment(id)}
              onShowToast={onShowToast}
            />
          ) : (
            <AdminQGroupDetailPanel
              selectedGroup={qg.selectedGroup} workspaceTab={workspaceTab} setWorkspaceTab={setWorkspaceTab}
              confirmDeleteId={qg.confirmDeleteId} setConfirmDeleteId={qg.setConfirmDeleteId} busyKey={qg.busyKey}
              msgText={qg.msgText} setMsgText={qg.setMsgText} pinNewMsg={qg.pinNewMsg} setPinNewMsg={qg.setPinNewMsg}
              addMemberEmail={qg.addMemberEmail} setAddMemberEmail={qg.setAddMemberEmail}
              editName={qg.editName} setEditName={qg.setEditName} editDept={qg.editDept} setEditDept={qg.setEditDept}
              editDesc={qg.editDesc} setEditDesc={qg.setEditDesc} editPolicy={qg.editPolicy} setEditPolicy={qg.setEditPolicy}
              editOwner={qg.editOwner} setEditOwner={qg.setEditOwner}
              onRunGroupAction={(id, act) => void qg.runGroupAction(id, act)}
              onSendAdminMessage={(e) => void qg.handleSendAdminMessage(e)}
              onRunMsgAction={(id, act) => void qg.runMsgAction(id, act)}
              onRunMemberAction={(act, email) => void qg.runMemberAction(act, email)}
              onSaveSettings={(e) => void qg.handleSaveSettings(e)}
            />
          )}
        </div>
      </div>

      <AdminQGroupCreateModal
        isOpen={qg.showCreateModal} newName={qg.newName} setNewName={qg.setNewName}
        newDept={qg.newDept} setNewDept={qg.setNewDept} newDesc={qg.newDesc} setNewDesc={qg.setNewDesc}
        newMembersRaw={qg.newMembersRaw} setNewMembersRaw={qg.setNewMembersRaw} busyKey={qg.busyKey}
        onClose={() => qg.setShowCreateModal(false)} onSubmit={(e) => void qg.handleCreateGroup(e)}
      />
    </div>
  );
};
