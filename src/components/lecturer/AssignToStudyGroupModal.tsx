import React, { useEffect, useState } from 'react';
import { CalendarClock, Loader2, Send, Users, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { Question, UserProfile } from '../../types';

interface StudyGroupSummary {
  id: string;
  name: string;
  subject?: string;
  joinCode?: string;
  memberCount?: number;
}

interface AssignToStudyGroupModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser: UserProfile | null;
  questions: Question[];
  defaultTitle: string;
  onSuccess?: (groupName: string) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AssignToStudyGroupModal: React.FC<AssignToStudyGroupModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  questions,
  defaultTitle,
  onSuccess,
  onShowToast,
}) => {
  const [groups, setGroups] = useState<StudyGroupSummary[]>([]);
  const [loadingGroups, setLoadingGroups] = useState(false);
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const [title, setTitle] = useState(defaultTitle);
  const [mode, setMode] = useState<'practice' | 'mock_exam'>('mock_exam');
  const [openAt, setOpenAt] = useState('');
  const [closeAt, setCloseAt] = useState('');
  const [durationInput, setDurationInput] = useState('45');
  const durationMinutes = Math.max(1, Math.min(300, Number(durationInput) || 45));
  const [resultPolicy, setResultPolicy] = useState<'after_submit' | 'after_close' | 'score_only' | 'hidden'>('after_submit');
  const [essayGradingMode, setEssayGradingMode] = useState<'ai' | 'manual'>('ai');
  const [submitting, setSubmitting] = useState(false);

  const hasEssayQuestions = questions.some(
    (q: any) =>
      q?.questionType === 'ESSAY' ||
      q?.type === 'ESSAY' ||
      q?.answerMode === 'WRITTEN' ||
      Boolean(q?.sampleAnswer || (Array.isArray(q?.essayRubric) && q.essayRubric.length > 0)) ||
      !Array.isArray(q?.options) ||
      q.options.length === 0
  );

  useEffect(() => {
    if (!isOpen) return;
    setTitle(defaultTitle || 'Bài kiểm tra ôn tập');
  }, [isOpen, defaultTitle]);

  useEffect(() => {
    if (!isOpen || !currentUser?.email) return;
    let active = true;
    setLoadingGroups(true);
    apiClient
      .fetch(`${API_BASE}/student/groups/lecturer?lecturer_email=${encodeURIComponent(currentUser.email)}`)
      .then(async (res) => {
        if (!active || !res.ok) return;
        const data = await res.json();
        const list: StudyGroupSummary[] = data?.groups || [];
        setGroups(list);
        if (list.length > 0 && !selectedGroupId) {
          setSelectedGroupId(list[0].id);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoadingGroups(false);
      });
    return () => {
      active = false;
    };
  }, [isOpen, currentUser?.email, selectedGroupId]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId || !title.trim() || questions.length === 0) {
      onShowToast?.('warning', 'Thiếu thông tin', 'Vui lòng chọn nhóm lớp và nhập tiêu đề đề thi.');
      return;
    }

    setSubmitting(true);
    try {
      const openIso = openAt ? new Date(openAt).toISOString() : null;
      const closeIso = mode === 'mock_exam' ? null : closeAt ? new Date(closeAt).toISOString() : null;

      const res = await apiClient.fetch(`${API_BASE}/student/assignments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          group_ids: [selectedGroupId],
          lecturer_email: currentUser?.email || '',
          title: title.trim(),
          mode,
          questions,
          open_at: openIso,
          close_at: closeIso,
          duration_minutes: durationMinutes,
          max_attempts: mode === 'mock_exam' ? 1 : 0,
          result_policy: resultPolicy,
          essay_grading_mode: essayGradingMode,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const rawDetail = data?.detail;
        const errMsg = Array.isArray(rawDetail)
          ? rawDetail.map((item: any) => item?.msg || JSON.stringify(item)).join('; ')
          : typeof rawDetail === 'string'
            ? rawDetail
            : 'Vui lòng thử lại sau.';
        onShowToast?.('error', 'Không thể giao đề', errMsg);
        return;
      }

      const targetGroup = groups.find((g) => g.id === selectedGroupId);
      const createdAssignmentId = data?.assignments?.[0]?.id || data?.assignment?.id || '';
      const openText = openAt
        ? `Giờ mở đề: ${new Date(openAt).toLocaleString('vi-VN')}.`
        : 'Đề đã mở ngay để làm bài.';

      await Promise.allSettled([
        apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(selectedGroupId)}/announcements`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            author_email: currentUser?.email || '',
            author_name: currentUser?.fullName || 'Giảng viên',
            title: `Đề ${mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'} mới: ${title.trim()}`,
            content: `${questions.length} câu · Thời lượng ${durationMinutes} phút. ${openText}`,
          }),
        }),
        apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(selectedGroupId)}/messages`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            id: `msg-asg-${Date.now()}`,
            senderEmail: (currentUser?.email || '').toLowerCase(),
            senderName: currentUser?.fullName || 'Giảng viên',
            senderTitle: currentUser?.academicTitle || '',
            text: `Đã giao bài ${mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}: ${title.trim()} (${questions.length} câu · ${durationMinutes} phút). ${openText}`,
            timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
            studyAssignment: {
              assignmentId: createdAssignmentId,
              groupId: selectedGroupId,
              title: title.trim(),
              mode,
              questionCount: questions.length,
              durationMinutes,
              openAt: openIso,
              closeAt: closeIso,
            },
          }),
        }),
      ]);

      window.dispatchEvent(new CustomEvent('quanta:qgroup-sync'));
      onShowToast?.(
        'success',
        'Đã chuyển đề vào nhóm lớp',
        `Đã giao "${title.trim()}" (${questions.length} câu) vào ${targetGroup?.name || 'nhóm lớp'}.`
      );
      onSuccess?.(targetGroup?.name || '');
      onClose();
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể kết nối đến Student Service.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      data-testid="assign-study-group-modal"
      onClick={onClose}
      className="fixed inset-0 z-[120] bg-slate-950/55 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-slate-100 bg-teal-50/70 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Users className="w-5 h-5 text-[#008689]" />
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">Chuyển đề vào Nhóm Lớp Học tập</h3>
              <p className="text-[11px] text-slate-500">{questions.length} câu hỏi · Tự động báo &amp; đếm ngược giờ mở đề</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="assign-study-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-3.5 text-xs">
          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Chọn Nhóm lớp học tập (*)</label>
            {loadingGroups ? (
              <div className="flex items-center gap-2 text-slate-400 py-2">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Đang tải danh sách lớp...</span>
              </div>
            ) : groups.length === 0 ? (
              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-[11px]">
                Bạn chưa có lớp học tập nào. Hãy vào <strong>Q-Group → # Kênh học tập (+)</strong> để tạo lớp trước.
              </div>
            ) : (
              <select
                data-testid="assign-study-group-select"
                value={selectedGroupId}
                onChange={(e) => setSelectedGroupId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white font-semibold text-slate-800 focus:outline-none focus:border-[#008689]"
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} {g.subject ? `(${g.subject})` : ''} · Mã: {g.joinCode}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Tiêu đề bài kiểm tra / ôn tập (*)</label>
            <input
              type="text"
              data-testid="assign-study-title-input"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="VD: Kiểm tra giữa kỳ - Chương 1 & 2"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-slate-800 focus:outline-none focus:border-[#008689]"
            />
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Hình thức làm bài</label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                data-testid="assign-study-mode-practice-btn"
                onClick={() => setMode('practice')}
                className={`py-2 px-3 rounded-xl border font-bold cursor-pointer transition-colors ${
                  mode === 'practice'
                    ? 'bg-teal-50 border-[#008689] text-[#008689]'
                    : 'bg-white border-slate-200 text-slate-600'
                }`}
              >
                Ôn tập (Nhiều lần)
              </button>
              <button
                type="button"
                data-testid="assign-study-mode-mock-btn"
                onClick={() => setMode('mock_exam')}
                className={`py-2 px-3 rounded-xl border font-bold cursor-pointer transition-colors ${
                  mode === 'mock_exam'
                    ? 'bg-indigo-50 border-indigo-600 text-indigo-700'
                    : 'bg-white border-slate-200 text-slate-600'
                }`}
              >
                Thi thử (Tính giờ, 1 lần)
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1 flex items-center gap-1">
                <CalendarClock className="w-3.5 h-3.5 text-[#008689]" />
                <span>Giờ mở đề (đếm ngược)</span>
              </label>
              <input
                type="datetime-local"
                data-testid="assign-study-open-at-input"
                value={openAt}
                onChange={(e) => setOpenAt(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-slate-800 focus:outline-none focus:border-[#008689]"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">
                {mode === 'mock_exam' ? 'Giờ đóng đề (Tự động)' : 'Giờ đóng đề (tùy chọn)'}
              </label>
              {mode === 'mock_exam' ? (
                <div className="px-3 py-2 rounded-xl border border-indigo-200 bg-indigo-50/70 text-[11px] font-semibold text-indigo-800">
                  Tự động đóng sau <strong>{durationMinutes} phút</strong> kể từ lúc mở đề.
                </div>
              ) : (
                <>
                  <input
                    type="datetime-local"
                    data-testid="assign-study-close-at-input"
                    value={closeAt}
                    onChange={(e) => setCloseAt(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-slate-800 focus:outline-none focus:border-[#008689]"
                  />
                  <p className="text-[10px] text-slate-400 mt-1">
                    Để trống nếu muốn tự bấm Đóng đề thủ công bất kỳ lúc nào.
                  </p>
                </>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Thời lượng (phút)</label>
              <input
                type="number"
                min={1}
                max={300}
                data-testid="assign-study-duration-input"
                value={durationInput}
                onChange={(e) => {
                  const val = e.target.value;
                  if (val === '' || /^\d{0,3}$/.test(val)) {
                    setDurationInput(val);
                  }
                }}
                onBlur={() => {
                  const parsed = Number(durationInput);
                  if (!durationInput || Number.isNaN(parsed) || parsed < 1) {
                    setDurationInput('45');
                  } else if (parsed > 300) {
                    setDurationInput('300');
                  }
                }}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-slate-800 focus:outline-none focus:border-[#008689]"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Hiển thị điểm &amp; câu sai</label>
              <select
                data-testid="assign-study-result-policy-select"
                value={resultPolicy}
                onChange={(e) => setResultPolicy(e.target.value as any)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-800 focus:outline-none focus:border-[#008689]"
              >
                <option value="after_submit">Hiện điểm &amp; câu sai ngay</option>
                <option value="after_close">Chỉ hiện câu sai sau khi đóng đề</option>
                <option value="score_only">Chỉ hiện điểm số</option>
                <option value="hidden">Khóa xem điểm &amp; đáp án (Chỉ GV/Admin xem)</option>
              </select>
            </div>
          </div>

          {hasEssayQuestions && (
            <div className="p-3 rounded-xl bg-teal-50/60 border border-teal-200 space-y-1.5">
              <label className="block text-[11px] font-bold text-teal-900">
                Chế độ chấm câu Tự luận
              </label>
              <select
                data-testid="assign-study-essay-mode-select"
                value={essayGradingMode}
                onChange={(e) => setEssayGradingMode(e.target.value as 'ai' | 'manual')}
                className="w-full px-3 py-2 rounded-xl border border-teal-200 bg-white text-slate-800 focus:outline-none focus:border-[#008689]"
              >
                <option value="ai">AI chấm tự động theo tiêu chí (có điểm ngay)</option>
                <option value="manual">Giảng viên tự chấm (ẩn điểm cho đến khi GV chấm xong)</option>
              </select>
            </div>
          )}

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              data-testid="assign-study-cancel-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-600 font-semibold hover:bg-slate-50 cursor-pointer"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="assign-study-submit-btn"
              disabled={submitting || groups.length === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white font-bold shadow-xs cursor-pointer disabled:opacity-50"
            >
              {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              <span>Chuyển vào nhóm lớp</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
