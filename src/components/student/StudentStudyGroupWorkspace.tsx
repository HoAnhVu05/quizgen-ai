import React, { useCallback, useEffect, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Clock,
  Megaphone,
  Play,
  Plus,
  Search,
  Users,
  X,
  XCircle,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { formatOpenCountdown } from '../../utils/countdownUtils';

export interface StudentStudyGroupItem {
  id: string;
  name: string;
  subject?: string;
  semester?: string;
  lecturerName?: string;
  lecturerEmail?: string;
  joinCode?: string;
  memberCount?: number;
  myStatus?: string;
}

interface StudentStudyGroupWorkspaceProps {
  currentUser: UserProfile;
  selectedGroup: StudentStudyGroupItem | null;
  publicGroups: StudentStudyGroupItem[];
  openJoinModal: boolean;
  onCloseJoinModal: () => void;
  onGroupsUpdated: () => Promise<void> | void;
  onSelectGroupId: (gid: string) => void;
  onBackMobile?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudentStudyGroupWorkspace: React.FC<StudentStudyGroupWorkspaceProps> = ({
  currentUser,
  selectedGroup,
  publicGroups,
  openJoinModal,
  onCloseJoinModal,
  onGroupsUpdated,
  onSelectGroupId,
  onBackMobile,
  onShowToast,
}) => {
  const [innerTab, setInnerTab] = useState<'assignments' | 'announcements'>('assignments');
  const [assignments, setAssignments] = useState<any[]>([]);
  const [announcements, setAnnouncements] = useState<any[]>([]);
  const [joinCode, setJoinCode] = useState('');
  const [joining, setJoining] = useState(false);

  // Active exam runner
  const [activeAttempt, setActiveAttempt] = useState<any | null>(null);
  const [answersMap, setAnswersMap] = useState<Record<string, string>>({});
  const [secondsLeft, setSecondsLeft] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);

  // Review mode
  const [reviewData, setReviewData] = useState<any | null>(null);
  const [reviewFilter, setReviewFilter] = useState<'all' | 'wrong' | 'correct'>('all');
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const loadGroupDetails = useCallback(
    async (gid: string) => {
      if (!gid || gid === '__join__') return;
      try {
        const [asgRes, annRes] = await Promise.all([
          apiClient.fetch(
            `${API_BASE}/student/assignments/group/${encodeURIComponent(gid)}?student_email=${encodeURIComponent(
              currentUser.email
            )}`
          ),
          apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(gid)}/announcements`),
        ]);
        if (asgRes.ok) setAssignments((await asgRes.json())?.assignments || []);
        if (annRes.ok) setAnnouncements((await annRes.json())?.announcements || []);
      } catch {}
    },
    [currentUser.email]
  );

  useEffect(() => {
    setActiveAttempt(null);
    setReviewData(null);
    if (selectedGroup?.id) {
      void loadGroupDetails(selectedGroup.id);
    }
  }, [selectedGroup?.id, loadGroupDetails]);

  const handleJoinByCode = async (codeOverride?: string) => {
    const code = (codeOverride ?? joinCode).trim().toUpperCase();
    if (!code) return;
    setJoining(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          join_code: code,
          student_id: currentUser.id,
          student_email: currentUser.email,
          student_name: currentUser.fullName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setJoinCode('');
        onCloseJoinModal();
        onShowToast?.('success', 'Tham gia lớp thành công', data?.message || 'Bạn đã vào lớp học tập.');
        await onGroupsUpdated();
        if (data?.group?.id) onSelectGroupId(data.group.id);
      } else {
        onShowToast?.('error', 'Không thể vào lớp', data?.detail || 'Mã lớp không hợp lệ.');
      }
    } finally {
      setJoining(false);
    }
  };

  const handleStartAssignment = async (assignmentId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/attempts/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        assignment_id: assignmentId,
        student_id: currentUser.id,
        student_email: currentUser.email,
        student_name: currentUser.fullName,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      onShowToast?.('warning', 'Chưa thể làm bài', data?.detail || 'Vui lòng thử lại.');
      return;
    }
    const initAnswers: Record<string, string> = {};
    if (Array.isArray(data.savedAnswers)) {
      data.savedAnswers.forEach((a: any) => {
        if (a?.questionId && a?.selectedAnswer) initAnswers[a.questionId] = a.selectedAnswer;
      });
    }
    setAnswersMap(initAnswers);
    setActiveAttempt(data);
    setSecondsLeft(Math.max(60, (data.durationMinutes || 45) * 60));
    setReviewData(null);
  };

  const handleSelectOption = (questionId: string, selectedAnswer: string) => {
    setAnswersMap((prev) => ({ ...prev, [questionId]: selectedAnswer }));
    if (activeAttempt?.attemptId) {
      void apiClient
        .fetch(`${API_BASE}/student/attempts/${encodeURIComponent(activeAttempt.attemptId)}/save`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ answers: [{ questionId, selectedAnswer }] }),
        })
        .catch(() => {});
    }
  };

  const handleOpenReview = useCallback(async (attemptId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/review`);
    if (res.ok) {
      setReviewData(await res.json());
      setReviewFilter('all');
    } else {
      onShowToast?.('warning', 'Không thể xem chi tiết', 'Chưa có dữ liệu bài làm.');
    }
  }, [onShowToast]);

  const handleSubmitAttempt = useCallback(
    async (autoSubmitted = false) => {
      if (!activeAttempt?.attemptId || submitting) return;
      setSubmitting(true);
      try {
        const answers = Object.entries(answersMap).map(([questionId, selectedAnswer]) => ({
          questionId,
          selectedAnswer,
        }));
        const res = await apiClient.fetch(
          `${API_BASE}/student/attempts/${encodeURIComponent(activeAttempt.attemptId)}/submit`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ answers, auto_submitted: autoSubmitted }),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          const attId = activeAttempt.attemptId;
          setActiveAttempt(null);
          onShowToast?.('success', 'Đã nộp bài', `Điểm của bạn: ${data.score}/10`);
          if (selectedGroup?.id) void loadGroupDetails(selectedGroup.id);
          await handleOpenReview(attId);
        }
      } finally {
        setSubmitting(false);
      }
    },
    [activeAttempt, answersMap, submitting, selectedGroup?.id, loadGroupDetails, handleOpenReview, onShowToast]
  );

  useEffect(() => {
    if (!activeAttempt || secondsLeft <= 0) return;
    const t = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          void handleSubmitAttempt(true);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(t);
  }, [activeAttempt, secondsLeft, handleSubmitAttempt]);

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  return (
    <div className="flex-1 overflow-y-auto p-4 sm:p-6 bg-[#f7f9fb] space-y-4">
      {onBackMobile && (
        <div className="md:hidden pb-2 border-b border-slate-200 flex items-center justify-between">
          <button
            type="button"
            data-testid="qgroup-student-mobile-back-btn"
            onClick={onBackMobile}
            className="text-xs font-bold text-[#008689] cursor-pointer"
          >
            ← Danh sách kênh
          </button>
          <span className="text-xs font-bold text-slate-700 truncate"># Kênh học tập</span>
        </div>
      )}

      {activeAttempt ? (
        <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 bg-slate-50 flex flex-wrap items-center justify-between gap-3 sticky top-0">
            <div>
              <h2 className="text-base font-extrabold text-slate-900">{activeAttempt.title}</h2>
              <p className="text-xs text-slate-500">
                {activeAttempt.mode === 'mock_exam' ? 'Chế độ Thi thử' : 'Chế độ Ôn tập'} · Đã chọn{' '}
                {Object.keys(answersMap).length}/{activeAttempt.questions?.length || 0} câu
              </p>
            </div>
            <div className="flex items-center gap-3">
              <div className="px-3 py-1.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 font-mono text-sm font-extrabold flex items-center gap-1.5">
                <Clock className="w-4 h-4" />
                <span>{formatTimer(secondsLeft)}</span>
              </div>
              <button
                type="button"
                data-testid="student-sg-exam-submit-btn"
                disabled={submitting}
                onClick={() => void handleSubmitAttempt(false)}
                className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-50"
              >
                {submitting ? 'Đang nộp...' : 'Nộp bài'}
              </button>
            </div>
          </div>

          <div className="p-5 space-y-5">
            {(activeAttempt.questions || []).map((q: any, idx: number) => (
              <div key={q.id} className="p-4 rounded-2xl border border-slate-200 bg-slate-50/40 space-y-2.5">
                <div className="text-xs font-bold text-slate-900">
                  Câu {idx + 1}: {q.content}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {(q.options || []).map((opt: string, oIdx: number) => {
                    const chosen = answersMap[q.id] === opt;
                    return (
                      <button
                        key={oIdx}
                        type="button"
                        data-testid="student-sg-exam-option-btn"
                        onClick={() => handleSelectOption(q.id, opt)}
                        className={`p-3 rounded-xl border text-left text-xs transition-all cursor-pointer ${
                          chosen
                            ? 'border-[#008689] bg-teal-50 font-bold text-teal-900'
                            : 'border-slate-200 bg-white hover:border-slate-300 text-slate-700'
                        }`}
                      >
                        {opt}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : reviewData ? (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4 shadow-xs">
            <div>
              <h2 className="text-base font-extrabold text-slate-900">Kết quả: {reviewData.title}</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Đúng {reviewData.correctCount}/{reviewData.totalQuestions} câu
              </p>
            </div>
            <div className="flex items-center gap-3">
              <div className="px-4 py-2 rounded-2xl bg-teal-50 border border-teal-200 text-center">
                <div className="text-[10px] font-bold text-teal-700 uppercase">Điểm số</div>
                <div className="text-2xl font-black text-[#008689]">{reviewData.score}</div>
              </div>
              <button
                type="button"
                data-testid="student-sg-review-back-btn"
                onClick={() => setReviewData(null)}
                className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold cursor-pointer"
              >
                Quay lại
              </button>
            </div>
          </div>

          {!reviewData.canViewSolutions ? (
            <div className="bg-amber-50 border border-amber-200 rounded-2xl p-5 text-xs text-amber-900">
              Giảng viên đang ẩn đáp án chi tiết (chỉ hiện điểm hoặc mở sau khi đóng đề).
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                {[
                  { id: 'all', label: `Tất cả (${reviewData.items?.length || 0})` },
                  { id: 'wrong', label: `Câu sai (${(reviewData.items || []).filter((i: any) => !i.isCorrect).length})` },
                  { id: 'correct', label: `Câu đúng (${(reviewData.items || []).filter((i: any) => i.isCorrect).length})` },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    data-testid={`student-sg-review-filter-${f.id}-btn`}
                    onClick={() => setReviewFilter(f.id as any)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                      reviewFilter === f.id ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              <div className="space-y-3">
                {(reviewData.items || [])
                  .filter((it: any) =>
                    reviewFilter === 'all' ? true : reviewFilter === 'wrong' ? !it.isCorrect : it.isCorrect
                  )
                  .map((it: any, idx: number) => (
                    <div
                      key={it.questionId || idx}
                      className={`p-4 rounded-2xl border text-xs space-y-1.5 ${
                        it.isCorrect ? 'bg-emerald-50/40 border-emerald-200' : 'bg-rose-50/50 border-rose-200'
                      }`}
                    >
                      <div className="flex items-start gap-2 font-bold text-slate-900">
                        {it.isCorrect ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                        ) : (
                          <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        )}
                        <span>{it.content}</span>
                      </div>
                      <div className="pl-6 space-y-1 text-[11px]">
                        <div>
                          <span className="text-slate-500">Bạn chọn: </span>
                          <strong className={it.isCorrect ? 'text-emerald-700' : 'text-rose-700'}>
                            {it.studentAnswer || '(Bỏ trống)'}
                          </strong>
                        </div>
                        {!it.isCorrect && (
                          <div>
                            <span className="text-slate-500">Đáp án đúng: </span>
                            <strong className="text-emerald-700">{it.correctAnswer}</strong>
                          </div>
                        )}
                        {it.explanation && <div className="text-slate-600 pt-1">Giải thích: {it.explanation}</div>}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          )}
        </div>
      ) : selectedGroup ? (
        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs">
          {/* Group Header identical style to LecturerStudyGroupsScreen */}
          <div className="p-4 sm:p-5 border-b border-slate-100 bg-slate-50/70 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-extrabold text-slate-900">{selectedGroup.name}</h3>
                {selectedGroup.joinCode && (
                  <span className="px-2.5 py-0.5 rounded-lg bg-[#008689]/10 text-[#008689] font-mono text-xs font-extrabold">
                    Mã lớp: {selectedGroup.joinCode}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                {selectedGroup.subject || 'Học phần'} · Giảng viên: <strong>{selectedGroup.lecturerName || 'Giảng viên'}</strong>
              </p>
            </div>
          </div>

          <div className="px-4 sm:px-5 py-2.5 border-b border-slate-100 flex items-center gap-2 overflow-x-auto">
            <button
              type="button"
              data-testid="student-sg-tab-assignments-btn"
              onClick={() => setInnerTab('assignments')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                innerTab === 'assignments' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Bài Ôn tập &amp; Thi thử ({assignments.length})
            </button>
            <button
              type="button"
              data-testid="student-sg-tab-announcements-btn"
              onClick={() => setInnerTab('announcements')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                innerTab === 'announcements' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Thông báo lớp ({announcements.length})
            </button>
          </div>

          <div className="p-4 sm:p-5 space-y-3">
            {innerTab === 'assignments' ? (
              assignments.length === 0 ? (
                <div className="p-8 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400">
                  Chưa có bài ôn tập hoặc thi thử nào trong lớp này.
                </div>
              ) : (
                assignments.map((a) => {
                  const lastAtt = (a.myAttempts || [])[0];
                  const countdown = formatOpenCountdown(a.openAt, nowMs);
                  const effectiveStatus =
                    a.windowStatus === 'closed' ? 'closed' : countdown.isUpcoming ? 'upcoming' : 'open';
                  return (
                    <div key={a.id} className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2.5">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-extrabold text-slate-900">{a.title}</span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                effectiveStatus === 'open'
                                  ? 'bg-emerald-100 text-emerald-700'
                                  : effectiveStatus === 'upcoming'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-slate-200 text-slate-600'
                              }`}
                            >
                              {effectiveStatus === 'open'
                                ? 'Đang mở'
                                : effectiveStatus === 'upcoming'
                                ? 'Sắp mở'
                                : 'Đã đóng'}
                            </span>
                            <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] text-[10px] font-bold">
                              {a.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {a.questionCount} câu · {a.durationMinutes} phút
                            {lastAtt?.score !== undefined && lastAtt?.score !== null
                              ? ` · Điểm gần nhất: ${lastAtt.score}`
                              : ''}
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          {lastAtt && lastAtt.status !== 'in_progress' && (
                            <button
                              type="button"
                              data-testid="student-sg-assignment-review-btn"
                              onClick={() => void handleOpenReview(lastAtt.id)}
                              className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer"
                            >
                              Xem điểm &amp; Câu sai
                            </button>
                          )}
                          {effectiveStatus === 'open' && (
                            <button
                              type="button"
                              data-testid="student-sg-assignment-start-btn"
                              onClick={() => void handleStartAssignment(a.id)}
                              className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold cursor-pointer"
                            >
                              <Play className="w-3.5 h-3.5" />
                              <span>Làm bài</span>
                            </button>
                          )}
                        </div>
                      </div>

                      {effectiveStatus === 'upcoming' && a.openAt && (
                        <div className="px-3 py-2 rounded-xl bg-amber-50 border border-amber-200/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-amber-900">
                          <div className="flex items-center gap-1.5 font-semibold">
                            <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                            <span>Thông báo: Đề kiểm tra sắp mở lúc {new Date(a.openAt).toLocaleString('vi-VN')}</span>
                          </div>
                          <span className="font-mono font-black text-amber-800 bg-white px-2.5 py-0.5 rounded-lg border border-amber-200">
                            Đếm ngược: {countdown.countdownText}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })
              )
            ) : announcements.length === 0 ? (
              <div className="p-8 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400">
                Chưa có thông báo nào từ Giảng viên.
              </div>
            ) : (
              announcements.map((ann) => (
                <div key={ann.id} className="p-3.5 rounded-xl border border-amber-200/80 bg-amber-50/50 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-extrabold text-amber-900">
                    <Megaphone className="w-3.5 h-3.5 text-amber-600" />
                    <span>{ann.title}</span>
                  </div>
                  <p className="text-xs text-slate-700 whitespace-pre-wrap">{ann.content}</p>
                </div>
              ))
            )}
          </div>
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center text-xs text-slate-500 space-y-2">
          <BookOpen className="w-10 h-10 text-slate-300 mx-auto" />
          <p className="font-bold text-slate-700">Chưa chọn lớp học tập</p>
          <p>Chọn một lớp ở mục # Kênh học tập bên trái hoặc bấm dấu + để tham gia lớp bằng mã mời.</p>
        </div>
      )}

      {/* Join Study Group Modal */}
      {openJoinModal && (
        <div
          data-testid="student-sg-join-modal"
          onClick={onCloseJoinModal}
          className="fixed inset-0 z-[120] bg-slate-950/55 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md overflow-hidden"
          >
            <div className="px-5 py-4 border-b border-slate-100 bg-teal-50/70 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Users className="w-4 h-4 text-[#008689]" />
                <h3 className="text-sm font-extrabold text-slate-900">Tham gia Lớp Học tập</h3>
              </div>
              <button
                type="button"
                data-testid="student-sg-join-close-btn"
                onClick={onCloseJoinModal}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-4 text-xs">
              <div className="flex gap-2">
                <input
                  type="text"
                  data-testid="student-sg-join-code-input"
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value)}
                  placeholder="Nhập mã lớp (VD: QG-8X2K)"
                  className="flex-1 px-3 py-2 rounded-xl border border-slate-200 uppercase font-mono outline-none focus:border-[#008689]"
                />
                <button
                  type="button"
                  data-testid="student-sg-join-submit-btn"
                  disabled={joining || !joinCode.trim()}
                  onClick={() => void handleJoinByCode()}
                  className="inline-flex items-center gap-1 px-4 py-2 rounded-xl bg-[#008689] text-white font-bold cursor-pointer disabled:opacity-50"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{joining ? 'Đang vào...' : 'Tham gia'}</span>
                </button>
              </div>

              {publicGroups.length > 0 && (
                <div className="space-y-2">
                  <div className="text-[11px] font-bold text-slate-600 flex items-center gap-1.5">
                    <Search className="w-3.5 h-3.5" />
                    <span>Lớp công khai</span>
                  </div>
                  <div className="max-h-52 overflow-y-auto space-y-1.5">
                    {publicGroups.map((pg) => (
                      <div
                        key={pg.id}
                        className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="font-bold text-slate-800 truncate">{pg.name}</div>
                          <div className="text-[10px] text-slate-500 truncate">{pg.lecturerName}</div>
                        </div>
                        {!pg.myStatus && (
                          <button
                            type="button"
                            data-testid="student-sg-join-public-btn"
                            onClick={() => void handleJoinByCode(pg.joinCode)}
                            className="px-2.5 py-1 rounded-lg bg-[#008689] text-white text-[11px] font-bold shrink-0 cursor-pointer"
                          >
                            Vào lớp
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
