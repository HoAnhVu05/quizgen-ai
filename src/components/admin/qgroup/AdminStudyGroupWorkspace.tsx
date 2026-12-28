import React from 'react';
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Clock,
  Loader2,
  Lock,
  Monitor,
  Trash2,
  Unlock,
} from 'lucide-react';
import { StudyAssignmentInspectPanel, StudyInspectTab } from '../../common/StudyAssignmentInspectPanel';

interface AdminStudyGroupWorkspaceProps {
  selectedStudyGroup: any;
  studyAssignments: any[];
  loadingStudyAssignments: boolean;
  confirmDeleteStudyId: string | null;
  setConfirmDeleteStudyId: (id: string | null) => void;
  confirmDeleteAssignmentId: string | null;
  setConfirmDeleteAssignmentId: (id: string | null) => void;
  inspectAssignment: { id: string; title: string; tab: StudyInspectTab } | null;
  setInspectAssignment: (v: { id: string; title: string; tab: StudyInspectTab } | null) => void;
  busyKey: string | null;
  onPolicyChange: (groupId: string, joinPolicy: string) => void;
  onDeleteStudyGroup: (groupId: string) => void;
  onToggleCloseAssignment: (assignmentId: string, isClosed: boolean) => void;
  onDeleteAssignment: (assignmentId: string) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminStudyGroupWorkspace: React.FC<AdminStudyGroupWorkspaceProps> = ({
  selectedStudyGroup,
  studyAssignments,
  loadingStudyAssignments,
  confirmDeleteStudyId,
  setConfirmDeleteStudyId,
  confirmDeleteAssignmentId,
  setConfirmDeleteAssignmentId,
  inspectAssignment,
  setInspectAssignment,
  busyKey,
  onPolicyChange,
  onDeleteStudyGroup,
  onToggleCloseAssignment,
  onDeleteAssignment,
  onShowToast,
}) => {
  if (!selectedStudyGroup) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
        <BookOpen className="w-8 h-8 mb-2 text-slate-300" />
        <p>Chọn một kênh học tập HS/SV bên trái để giám sát thi thử, cảnh báo vi phạm và cấu hình tham gia.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col flex-1">
      <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h4 className="text-sm font-extrabold text-slate-900 truncate">{selectedStudyGroup.name}</h4>
            <span className="px-2 py-0.5 rounded bg-teal-50 text-[#008689] text-[10px] font-mono font-bold">{selectedStudyGroup.joinCode}</span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Giảng viên: <strong>{selectedStudyGroup.lecturerName || selectedStudyGroup.lecturerEmail || '—'}</strong>
            {selectedStudyGroup.subject ? ` • Môn: ${selectedStudyGroup.subject}` : ''}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            data-testid="admin-study-group-policy-select"
            value={selectedStudyGroup.joinPolicy || 'auto'}
            disabled={busyKey === `study-policy-${selectedStudyGroup.id}`}
            onChange={(e) => onPolicyChange(selectedStudyGroup.id, e.target.value)}
            className="px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 bg-white cursor-pointer"
          >
            <option value="auto">Tự động vào (Auto)</option>
            <option value="approval">Cần duyệt</option>
            <option value="closed">Đóng tham gia</option>
          </select>
          {confirmDeleteStudyId === selectedStudyGroup.id ? (
            <div className="inline-flex items-center gap-1 bg-rose-50 px-2 py-1 rounded-xl border border-rose-200">
              <button type="button" data-testid="admin-study-group-delete-confirm-btn" disabled={busyKey === `study-delete-${selectedStudyGroup.id}`} onClick={() => onDeleteStudyGroup(selectedStudyGroup.id)} className="px-2 py-0.5 rounded-lg bg-rose-600 text-white text-[10px] font-bold cursor-pointer">Xác nhận xóa</button>
              <button type="button" data-testid="admin-study-group-delete-cancel-btn" onClick={() => setConfirmDeleteStudyId(null)} className="px-2 py-0.5 rounded-lg bg-white text-slate-600 text-[10px] font-bold border border-slate-200 cursor-pointer">Hủy</button>
            </div>
          ) : (
            <button type="button" data-testid="admin-study-group-delete-btn" onClick={() => setConfirmDeleteStudyId(selectedStudyGroup.id)} title="Xóa kênh học tập" className="p-2 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 cursor-pointer"><Trash2 className="w-3.5 h-3.5" /></button>
          )}
        </div>
      </div>

      <div className="p-5 space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70"><div className="text-[11px] font-semibold text-slate-500">Sinh viên tham gia</div><div className="text-xl font-black text-slate-900 mt-1">{selectedStudyGroup.memberCount || 0}</div></div>
          <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70"><div className="text-[11px] font-semibold text-slate-500">Đề ôn tập / thi thử</div><div className="text-xl font-black text-[#008689] mt-1">{selectedStudyGroup.assignmentCount || 0}</div></div>
          <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70"><div className="text-[11px] font-semibold text-slate-500">Lượt làm bài</div><div className="text-xl font-black text-indigo-700 mt-1">{selectedStudyGroup.attemptCount || 0}</div></div>
          <div className="p-3.5 rounded-2xl border border-rose-200 bg-rose-50/70"><div className="text-[11px] font-semibold text-rose-700">Cảnh báo vi phạm</div><div className="text-xl font-black text-rose-700 mt-1">{selectedStudyGroup.warningCount || 0}</div></div>
        </div>
        <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 text-xs text-slate-600 space-y-1">
          <div><strong>Mã phòng tham gia:</strong> <span className="font-mono">{selectedStudyGroup.joinCode}</span></div>
          <div><strong>Mô tả:</strong> {selectedStudyGroup.description || 'Chưa có mô tả cho kênh học tập này.'}</div>
          <div>
            <strong>Trạng thái giám sát phòng thi:</strong>{' '}
            {Number(selectedStudyGroup.warningCount || 0) > 0
              ? `Có ${selectedStudyGroup.warningCount} lượt thí sinh chuyển tab / thoát toàn màn hình trong lúc làm bài.`
              : 'Chưa ghi nhận vi phạm chuyển tab hoặc thoát toàn màn hình.'}
          </div>
        </div>

        <div className="border border-slate-200 rounded-2xl overflow-hidden bg-white">
          <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
            <div className="text-xs font-extrabold text-slate-900">Bài thi &amp; Ôn tập trong nhóm ({studyAssignments.length})</div>
          </div>

          {inspectAssignment ? (
            <StudyAssignmentInspectPanel
              assignmentId={inspectAssignment.id} assignmentTitle={inspectAssignment.title}
              initialTab={inspectAssignment.tab} mode={inspectAssignment.tab === 'overview' ? 'overview_only' : 'monitor_only'}
              isAdmin={true} onBack={() => setInspectAssignment(null)} onShowToast={onShowToast}
            />
          ) : loadingStudyAssignments ? (
            <div className="py-8 flex items-center justify-center gap-2 text-xs text-slate-500"><Loader2 className="w-4 h-4 animate-spin text-[#008689]" /><span>Đang tải danh sách bài thi...</span></div>
          ) : studyAssignments.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">Nhóm này chưa có bài ôn tập hoặc thi thử nào.</div>
          ) : (
            <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
              {studyAssignments.map((asg: any) => (
                <div key={asg.id} className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-slate-50/70">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${asg.mode === 'mock_exam' ? 'bg-indigo-100 text-indigo-700' : 'bg-teal-100 text-[#008689]'}`}>{asg.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${asg.windowStatus === 'open' ? 'bg-emerald-100 text-emerald-700' : asg.windowStatus === 'upcoming' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>{asg.windowStatus === 'open' ? 'Đang mở' : asg.windowStatus === 'upcoming' ? 'Sắp mở' : 'Đã đóng'}</span>
                      <span className="text-xs font-bold text-slate-900 truncate">{asg.title}</span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5 flex items-center gap-2">
                      <span>{asg.questionCount || 0} câu</span><span>•</span>
                      <span className="inline-flex items-center gap-1"><Clock className="w-3 h-3" /> {asg.durationMinutes || 30} phút</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button type="button" data-testid="admin-study-assignment-analytics-btn" onClick={() => setInspectAssignment({ id: asg.id, title: asg.title, tab: 'overview' })} title="Tổng quan & Thống kê chi tiết bài kiểm tra" className="w-8 h-8 rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 inline-flex items-center justify-center cursor-pointer"><BarChart3 className="w-3.5 h-3.5" /></button>
                    <button type="button" data-testid="admin-study-assignment-monitor-btn" onClick={() => setInspectAssignment({ id: asg.id, title: asg.title, tab: 'submissions' })} title="Theo dõi lượt nộp bài & cảnh báo vi phạm" className="w-8 h-8 rounded-lg border border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100 inline-flex items-center justify-center cursor-pointer"><Monitor className="w-3.5 h-3.5" /></button>
                    <button type="button" data-testid="admin-study-assignment-toggle-close-btn" onClick={() => onToggleCloseAssignment(asg.id, asg.windowStatus === 'closed')} title={asg.windowStatus === 'closed' ? 'Mở lại đề thi' : 'Đóng đề ngay'} className={`w-8 h-8 rounded-lg border inline-flex items-center justify-center cursor-pointer ${asg.windowStatus === 'closed' ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100' : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'}`}>{asg.windowStatus === 'closed' ? <Unlock className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}</button>
                    {confirmDeleteAssignmentId === asg.id ? (
                      <div className="inline-flex items-center gap-1 bg-rose-50 px-1.5 py-0.5 rounded-lg border border-rose-200">
                        <button type="button" data-testid="admin-study-assignment-delete-confirm-btn" onClick={() => onDeleteAssignment(asg.id)} className="px-2 py-0.5 rounded bg-rose-600 text-white text-[10px] font-bold cursor-pointer">Xóa</button>
                        <button type="button" data-testid="admin-study-assignment-delete-cancel-btn" onClick={() => setConfirmDeleteAssignmentId(null)} className="px-1.5 py-0.5 rounded bg-white text-slate-600 text-[10px] font-bold border border-slate-200 cursor-pointer">Hủy</button>
                      </div>
                    ) : (
                      <button type="button" data-testid="admin-study-assignment-delete-btn" onClick={() => setConfirmDeleteAssignmentId(asg.id)} title="Xóa bài thi khỏi nhóm" className="w-8 h-8 rounded-lg border border-rose-200 bg-rose-50 text-rose-600 hover:bg-rose-100 inline-flex items-center justify-center cursor-pointer"><Trash2 className="w-3.5 h-3.5" /></button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const StudyWarningBadge: React.FC<{ count: number }> = ({ count }) => (
  <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-bold inline-flex items-center gap-0.5">
    <AlertTriangle className="w-2.5 h-2.5" />{count} cảnh báo
  </span>
);
