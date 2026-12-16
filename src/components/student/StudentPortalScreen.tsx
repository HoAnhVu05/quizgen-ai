import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Headphones,
  History,
  LayoutDashboard,
  LogOut,
  Play,
  Plus,
  Search,
  Sparkles,
  Users,
  XCircle,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { realtimeClient } from '../../services/realtimeClient';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';
import { useTheme } from '../../context/ThemeContext';
import { UserProfile } from '../../types';
import { SupportCenterScreen } from '../SupportCenterScreen';
import { StudentCopilot } from './StudentCopilot';
import { formatOpenCountdown } from '../../utils/countdownUtils';
import { SebAttemptPayload, SebExamRunnerModal } from './SebExamRunnerModal';
import { StudyGroupChatPanel } from './StudyGroupChatPanel';
import { StudentQGroupWorkspace } from './StudentQGroupWorkspace';
import {
  IncomingAssignmentPopupData,
  StudentAssignmentPopupModal,
} from './StudentAssignmentPopupModal';

interface StudentPortalScreenProps {
  currentUser: UserProfile;
  activeTab?: 'overview' | 'groups' | 'history' | 'support';
  onTabChange?: (tab: 'overview' | 'groups' | 'history' | 'support') => void;
  onLogout?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudentPortalScreen: React.FC<StudentPortalScreenProps> = ({
  currentUser,
  activeTab: controlledTab,
  onTabChange,
  onShowToast,
}) => {
  const { currentTheme } = useTheme();
  const [internalTab, setInternalTab] = useState<'overview' | 'groups' | 'history' | 'support'>('overview');
  const activeTab = controlledTab ?? internalTab;
  const setActiveTab = (tab: 'overview' | 'groups' | 'history' | 'support') => {
    setInternalTab(tab);
    onTabChange?.(tab);
  };
  const [myGroups, setMyGroups] = useState<any[]>([]);
  const [publicGroups, setPublicGroups] = useState<any[]>([]);
  const [myAttempts, setMyAttempts] = useState<any[]>([]);
  const [joinCode, setJoinCode] = useState('');
  const [joining, setJoining] = useState(false);

  // Selected group & assignments
  const [selectedGroupId, setSelectedGroupId] = useState<string>('');
  const [groupInnerTab, setGroupInnerTab] = useState<'assignments' | 'chat'>('assignments');
  const [assignments, setAssignments] = useState<any[]>([]);
  const [announcements, setAnnouncements] = useState<any[]>([]);

  // Active exam runner (SEB locked modal)
  const [activeAttempt, setActiveAttempt] = useState<SebAttemptPayload | null>(null);

  // Review mode
  const [reviewData, setReviewData] = useState<any | null>(null);
  const [reviewFilter, setReviewFilter] = useState<'all' | 'wrong' | 'correct'>('all');
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [incomingAssignmentPopup, setIncomingAssignmentPopup] = useState<IncomingAssignmentPopupData | null>(null);
  const seenPopupAssignmentIdsRef = useRef<Set<string>>(new Set());

  const assignmentPopupEl = (
    <StudentAssignmentPopupModal
      data={incomingAssignmentPopup}
      nowMs={nowMs}
      onClose={() => setIncomingAssignmentPopup(null)}
      onGoToGroup={(gid) => {
        setIncomingAssignmentPopup(null);
        setActiveAttempt(null);
        setReviewData(null);
        setSelectedGroupId(gid);
        try {
          sessionStorage.setItem('quizgen_pending_study_group_id', gid);
        } catch {}
        setActiveTab('groups');
        window.setTimeout(() => {
          window.dispatchEvent(new CustomEvent('quizgen:student-open-study-group', { detail: { groupId: gid } }));
        }, 60);
      }}
    />
  );

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const unsub = realtimeClient.subscribe((ev) => {
      if (ev?.type === 'qgroup.updated') {
        window.dispatchEvent(new CustomEvent('quizgen:study-groups-refresh'));
        void loadStudentHome();
        if (selectedGroupId) void loadGroupDetails(selectedGroupId);
        return;
      }
      if (ev?.type !== 'study.assignment.created' || !ev?.payload) return;
      const p = ev.payload as IncomingAssignmentPopupData;
      const asgId = String(p.assignmentId || '');
      if (!asgId || seenPopupAssignmentIdsRef.current.has(asgId)) return;
      seenPopupAssignmentIdsRef.current.add(asgId);
      setIncomingAssignmentPopup(p);
      window.dispatchEvent(new CustomEvent('quizgen:study-groups-refresh'));
    });
    return () => unsub();
  }, [selectedGroupId]);

  useEffect(() => {
    if (!currentUser?.email) return;
    try {
      const url = new URL(window.location.href);
      const rawTargetGroup = (url.searchParams.get('openStudyGroup') || '').trim();
      const targetGroup = normalizeAllowlistedAscii(rawTargetGroup, 80);
      const targetAsg = normalizeAllowlistedAscii((url.searchParams.get('openAssignment') || '').trim(), 80);
      if (!targetGroup || !/^[A-Za-z0-9._-]{2,80}$/.test(targetGroup)) return;
      url.searchParams.delete('openStudyGroup');
      url.searchParams.delete('openAssignment');
      window.history.replaceState({}, '', url.toString());
      setActiveAttempt(null);
      setReviewData(null);
      setSelectedGroupId(targetGroup);
      try {
        sessionStorage.setItem('quizgen_pending_study_group_id', targetGroup);
      } catch {}
      setActiveTab('groups');
      window.setTimeout(() => {
        window.dispatchEvent(
          new CustomEvent('quizgen:student-open-study-group', {
            detail: { groupId: targetGroup, assignmentId: targetAsg },
          })
        );
      }, 120);
    } catch {}
  }, [currentUser?.email]);

  const loadStudentHome = useCallback(async () => {
    if (!currentUser?.email) return;
    try {
      const [gRes, pRes, aRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/groups/my?student_email=${encodeURIComponent(currentUser.email)}`),
        apiClient.fetch(`${API_BASE}/student/groups/public?student_email=${encodeURIComponent(currentUser.email)}`),
        apiClient.fetch(`${API_BASE}/student/attempts/my?student_email=${encodeURIComponent(currentUser.email)}`),
      ]);
      if (gRes.ok) {
        const list = (await gRes.json())?.groups || [];
        setMyGroups(list);
        if (list.length > 0 && !selectedGroupId) setSelectedGroupId(list[0].id);
      }
      if (pRes.ok) setPublicGroups((await pRes.json())?.groups || []);
      if (aRes.ok) setMyAttempts((await aRes.json())?.attempts || []);
    } catch {}
  }, [currentUser?.email, selectedGroupId]);

  useEffect(() => {
    void loadStudentHome();
  }, [loadStudentHome]);

  const loadGroupDetails = useCallback(
    async (gid: string) => {
      if (!gid) return;
      const [asgRes, annRes] = await Promise.all([
        apiClient.fetch(
          `${API_BASE}/student/assignments/group/${encodeURIComponent(gid)}?student_email=${encodeURIComponent(currentUser.email)}`
        ),
        apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(gid)}/announcements`),
      ]);
      if (asgRes.ok) setAssignments((await asgRes.json())?.assignments || []);
      if (annRes.ok) setAnnouncements((await annRes.json())?.announcements || []);
    },
    [currentUser?.email]
  );

  useEffect(() => {
    if (selectedGroupId) void loadGroupDetails(selectedGroupId);
  }, [selectedGroupId, loadGroupDetails]);

  const handleJoinByCode = async (codeOverride?: string) => {
    let raw = (codeOverride ?? joinCode).trim();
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
    const code = raw.replace(/^#+/, '').trim().toUpperCase();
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
        onShowToast?.('success', 'Tham gia nhóm', data?.message || 'Thành công!');
        await loadStudentHome();
        if (data?.group?.id) {
          setSelectedGroupId(data.group.id);
          setActiveTab('groups');
        }
      } else {
        onShowToast?.('error', 'Không thể tham gia', data?.detail || 'Mã lớp không hợp lệ.');
      }
    } finally {
      setJoining(false);
    }
  };

  const handleStartAssignment = async (assignmentId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_id: currentUser.id,
        student_email: currentUser.email,
        student_name: currentUser.fullName,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      onShowToast?.('warning', 'Chưa thể làm bài', data?.detail || 'Không thể mở bài làm.');
      return;
    }
    const att = data.attempt;
    setActiveAttempt(att);
    setReviewData(null);
  };

  const handleOpenReview = async (attemptId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/review`);
    if (res.ok) {
      const data = await res.json();
      setReviewData(data?.review || data);
      setReviewFilter('all');
    }
  };

  const avgScore =
    myAttempts.length > 0
      ? (myAttempts.reduce((acc, a) => acc + Number(a.score || 0), 0) / myAttempts.length).toFixed(2)
      : '0.00';

  const reviewItems = (reviewData?.items || []).filter((it: any) => {
    if (reviewFilter === 'wrong') return !it.isCorrect;
    if (reviewFilter === 'correct') return Boolean(it.isCorrect);
    return true;
  });

  if (!activeAttempt && !reviewData && activeTab === 'groups') {
    return (
      <div className="flex-1 flex flex-col h-full overflow-hidden relative">
        <StudentQGroupWorkspace
          currentUser={currentUser}
          onStartAttempt={(att) => {
            setActiveAttempt(att);
            setReviewData(null);
          }}
          onShowToast={onShowToast}
        />
        {assignmentPopupEl}

      <StudentCopilot currentUser={currentUser} />
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 sm:p-6">
      <div className="max-w-6xl w-full mx-auto space-y-6">
        {/* 1. Active Exam Runner (SEB Locked Mode) */}
        {activeAttempt ? (
          <SebExamRunnerModal
            attempt={activeAttempt}
            onShowToast={onShowToast}
            onExited={() => setActiveAttempt(null)}
            onSubmitted={async (attemptId) => {
              setActiveAttempt(null);
              await Promise.all([
                loadStudentHome(),
                selectedGroupId ? loadGroupDetails(selectedGroupId) : Promise.resolve(),
                handleOpenReview(attemptId),
              ]);
            }}
          />
        ) : reviewData ? (
          /* 2. Result & Wrong Question Review */
          <div className="space-y-4">
            <div className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4 shadow-xs">
              <div>
                <h2 className="text-base font-extrabold text-slate-900">Kết quả: {reviewData.title}</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {reviewData.canViewScore === false
                    ? 'Điểm số và đáp án đang được Giảng viên khóa'
                    : `Đúng ${reviewData.correctCount}/${reviewData.totalQuestions} câu`}
                </p>
              </div>
              <div className="flex items-center gap-3">
                {reviewData.canViewScore !== false && (
                  <div className="px-4 py-2 rounded-2xl bg-teal-50 border border-teal-200 text-center">
                    <div className="text-[10px] font-bold text-teal-700 uppercase">Điểm số</div>
                    <div className="text-2xl font-black text-[#008689]">{reviewData.score}</div>
                  </div>
                )}
                <button
                  type="button"
                  data-testid="student-review-back-btn"
                  onClick={() => setReviewData(null)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold cursor-pointer"
                >
                  Quay lại
                </button>
              </div>
            </div>

            {reviewData.canViewScore === false ? (
              <div className="bg-amber-50 border border-amber-200 rounded-2xl p-5 text-xs text-amber-900">
                Điểm số và đáp án chi tiết của bài kiểm tra này đang được Giảng viên khóa.
              </div>
            ) : !reviewData.canViewSolutions ? (
              <div className="bg-amber-50 border border-amber-200 rounded-2xl p-5 text-xs text-amber-900">
                Giảng viên đang ẩn đáp án chi tiết (chỉ hiện điểm hoặc mở sau khi đóng đề).
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  {[
                    { id: 'all', label: `Tất cả (${(reviewData.items || []).length})` },
                    { id: 'wrong', label: `Câu làm sai (${(reviewData.items || []).filter((i: any) => !i.isCorrect).length})` },
                    { id: 'correct', label: `Câu đúng (${(reviewData.items || []).filter((i: any) => i.isCorrect).length})` },
                  ].map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      data-testid={`student-review-filter-${f.id}-btn`}
                      onClick={() => setReviewFilter(f.id as any)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                        reviewFilter === f.id ? 'bg-[#008689] text-white' : 'bg-white border border-slate-200 text-slate-600'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                {reviewItems.map((it: any, idx: number) => (
                  <div
                    key={it.questionId || idx}
                    className={`p-4 rounded-2xl border bg-white space-y-2 text-xs ${
                      it.isCorrect ? 'border-emerald-200' : 'border-rose-200'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-bold text-slate-900">
                        Câu {idx + 1}: {it.content}
                      </span>
                      {it.isCorrect ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
                      )}
                    </div>
                    <div className="text-[11px] space-y-1">
                      <div>
                        Bạn chọn:{' '}
                        <strong className={it.isCorrect ? 'text-emerald-700' : 'text-rose-700'}>
                          {it.chosenAnswer || it.studentAnswer || '(Chưa chọn)'}
                        </strong>
                      </div>
                      {!it.isCorrect && (
                        <div>
                          Đáp án đúng: <strong className="text-emerald-700">{it.correctAnswer}</strong>
                        </div>
                      )}
                      {it.explanation && (
                        <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-slate-700 mt-1">
                          <strong>Giải thích:</strong> {it.explanation}
                        </div>
                      )}
                    </div>
                    {!it.isCorrect && (
                      <button
                        type="button"
                        data-testid="student-review-ask-ai-btn"
                        onClick={() =>
                          window.dispatchEvent(
                            new CustomEvent('quizgen:student-ask-ai', {
                              detail: {
                                questionId: it.questionId,
                                questionContext: `Câu hỏi: ${it.content}\nĐáp án HS chọn: ${it.chosenAnswer || it.studentAnswer || '(Chưa chọn)'}\nĐáp án đúng: ${it.correctAnswer}`,
                                prompt: `Giải thích giúp mình vì sao đáp án đúng của câu "${it.content.slice(0, 120)}" lại là "${it.correctAnswer}"?`,
                              },
                            })
                          )
                        }
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] text-[11px] font-bold cursor-pointer"
                      >
                        <Sparkles className="w-3 h-3" />
                        <span>Hỏi Quanta câu này</span>
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : activeTab === 'overview' ? (
          /* 3. Overview Tab */
          <div className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
                <div className="text-xs text-slate-500">Nhóm học tập đang tham gia</div>
                <div className="text-2xl font-black text-slate-900 mt-1">{myGroups.length}</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
                <div className="text-xs text-slate-500">Số bài đã hoàn thành</div>
                <div className="text-2xl font-black text-[#008689] mt-1">{myAttempts.length}</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
                <div className="text-xs text-slate-500">Điểm trung bình</div>
                <div className="text-2xl font-black text-emerald-600 mt-1 flex items-center gap-1.5">
                  <Award className="w-5 h-5" />
                  <span>{avgScore}</span>
                </div>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <h3 className="text-sm font-extrabold text-slate-900">Tham gia nhanh Lớp học tập bằng Mã lớp</h3>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  data-testid="student-overview-join-code-input"
                  type="text"
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void handleJoinByCode();
                  }}
                  placeholder="Nhập mã lớp 6 ký tự (VD: 9X79NP) hoặc dán link mời..."
                  className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs font-mono outline-none focus:border-[#008689]"
                />
                <button
                  type="button"
                  data-testid="student-overview-join-btn"
                  disabled={joining || !joinCode.trim()}
                  onClick={() => void handleJoinByCode()}
                  className="px-4 py-2.5 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {joining ? 'Đang tham gia...' : 'Tham gia nhóm'}
                </button>
              </div>
            </div>
          </div>
        ) : activeTab === 'groups' ? (
          /* 4. Groups Tab */
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-4 space-y-3">
              <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
                <div className="text-xs font-bold text-slate-800">Tham gia bằng mã lớp</div>
                <div className="flex gap-1.5">
                  <input
                    data-testid="student-groups-join-code-input"
                    type="text"
                    value={joinCode}
                    onChange={(e) => setJoinCode(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') void handleJoinByCode();
                    }}
                    placeholder="Mã lớp hoặc link mời..."
                    className="flex-1 min-w-0 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-mono outline-none focus:border-[#008689]"
                  />
                  <button
                    type="button"
                    data-testid="student-groups-join-btn"
                    disabled={joining || !joinCode.trim()}
                    onClick={() => void handleJoinByCode()}
                    className="px-3 py-1.5 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                  >
                    <Plus className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                {myGroups.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    data-testid="student-groups-select-btn"
                    onClick={() => setSelectedGroupId(g.id)}
                    className={`w-full text-left p-3.5 rounded-2xl border cursor-pointer ${
                      selectedGroupId === g.id ? 'bg-teal-50/70 border-[#008689]' : 'bg-white border-slate-200'
                    }`}
                  >
                    <div className="text-xs font-extrabold text-slate-900">{g.name}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      {g.subject} · GV: {g.lecturerName}
                    </div>
                    {g.myStatus === 'pending' && (
                      <span className="inline-block mt-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-bold">
                        Đang chờ Giảng viên duyệt
                      </span>
                    )}
                  </button>
                ))}
              </div>

              {publicGroups.length > 0 && (
                <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
                  <div className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <Search className="w-3.5 h-3.5" />
                    <span>Nhóm công khai</span>
                  </div>
                  {publicGroups.map((pg) => (
                    <div key={pg.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <div className="font-bold text-slate-800 truncate">{pg.name}</div>
                        <div className="text-[10px] text-slate-500 truncate">{pg.lecturerName}</div>
                      </div>
                      {!pg.myStatus && (
                        <button
                          type="button"
                          data-testid="student-groups-join-public-btn"
                          onClick={() => void handleJoinByCode(pg.joinCode)}
                          className="px-2.5 py-1 rounded-lg bg-[#008689] text-white text-[11px] font-bold shrink-0 cursor-pointer"
                        >
                          Vào lớp
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-8 space-y-3">
              {announcements.length > 0 && (
                <div className="bg-amber-50/70 border border-amber-200 rounded-2xl p-4 space-y-2">
                  <div className="text-xs font-extrabold text-amber-900">Thông báo từ Giảng viên</div>
                  {announcements.map((a) => (
                    <div key={a.id} className="text-xs text-slate-700">
                      <strong>{a.title}:</strong> {a.content}
                    </div>
                  ))}
                </div>
              )}

              <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      data-testid="student-groups-subtab-assignments-btn"
                      onClick={() => setGroupInnerTab('assignments')}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                        groupInnerTab === 'assignments' ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      Bài Ôn tập &amp; Thi thử ({assignments.length})
                    </button>
                    <button
                      type="button"
                      data-testid="student-groups-subtab-chat-btn"
                      onClick={() => setGroupInnerTab('chat')}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                        groupInnerTab === 'chat' ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      Thảo luận lớp
                    </button>
                  </div>
                </div>
                {groupInnerTab === 'chat' ? (
                  selectedGroupId ? (
                    <StudyGroupChatPanel
                      groupId={selectedGroupId}
                      groupName={myGroups.find((g) => g.id === selectedGroupId)?.name}
                      currentUser={currentUser}
                      onSelectAssignment={() => setGroupInnerTab('assignments')}
                      onShowToast={onShowToast}
                    />
                  ) : (
                    <p className="text-xs text-slate-400">Chọn một nhóm học tập bên trái để tham gia thảo luận.</p>
                  )
                ) : assignments.length === 0 ? (
                  <p className="text-xs text-slate-400">Chưa có bài giao nào trong nhóm này.</p>
                ) : (
                  assignments.map((a) => {
                    const lastAtt = (a.myAttempts || [])[0];
                    const countdown = formatOpenCountdown(a.openAt, nowMs);
                    const effectiveStatus =
                      a.windowStatus === 'closed'
                        ? 'closed'
                        : countdown.isUpcoming
                        ? 'upcoming'
                        : 'open';

                    return (
                      <div key={a.id} className="p-3.5 rounded-xl border border-slate-200 space-y-2.5">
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
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {a.questionCount} câu · {a.durationMinutes} phút
                              {lastAtt
                                ? lastAtt.canViewScore === false || lastAtt.score === null || lastAtt.score === undefined
                                  ? ' · Điểm đang khóa'
                                  : ` · Điểm gần nhất: ${lastAtt.score}`
                                : ''}
                            </div>
                          </div>

                          <div className="flex items-center gap-2 shrink-0">
                            {lastAtt && lastAtt.status !== 'in_progress' && (
                              <button
                                type="button"
                                data-testid="student-assignment-review-btn"
                                onClick={() => void handleOpenReview(lastAtt.id)}
                                className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer"
                              >
                                Xem điểm &amp; Câu sai
                              </button>
                            )}
                            {effectiveStatus === 'open' && (
                              <button
                                type="button"
                                data-testid="student-assignment-start-btn"
                                onClick={() => void handleStartAssignment(a.id)}
                                className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer"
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
                )}
              </div>
            </div>
          </div>
        ) : activeTab === 'history' ? (
          /* 5. History Tab */
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
            <h3 className="text-sm font-extrabold text-slate-900">Lịch sử làm bài &amp; Điểm số</h3>
            {myAttempts.length === 0 ? (
              <p className="text-xs text-slate-400">Bạn chưa hoàn thành bài ôn tập/thi thử nào.</p>
            ) : (
              <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden">
                {myAttempts.map((att) => (
                  <div key={att.attemptId} className="p-3.5 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <div className="font-bold text-slate-900">{att.title}</div>
                      <div className="text-[11px] text-slate-500">
                        Lần {att.attemptNumber} ·{' '}
                        {att.canViewScore === false || att.score === null || att.score === undefined
                          ? 'Điểm đang được Giảng viên khóa'
                          : `Đúng ${att.correctCount}/${att.totalQuestions} câu`}
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-black text-[#008689] text-sm">
                        {att.canViewScore === false || att.score === null || att.score === undefined
                          ? 'Đã khóa'
                          : `${att.score} đ`}
                      </span>
                      <button
                        type="button"
                        data-testid="student-history-review-btn"
                        onClick={() => void handleOpenReview(att.attemptId)}
                        className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
                      >
                        Xem lại
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          /* 6. Support Tab */
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
            <SupportCenterScreen currentUser={currentUser} onNavigateHome={() => setActiveTab('overview')} />
          </div>
        )}
      </div>

      {assignmentPopupEl}

      <StudentCopilot currentUser={currentUser} />
    </div>
  );
};
