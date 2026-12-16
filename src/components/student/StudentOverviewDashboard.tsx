import React, { useEffect, useMemo, useState } from 'react';
import {
  Award,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  Clock,
  Eye,
  GraduationCap,
  History,
  Layers,
  Play,
  Plus,
  Sparkles,
  Users,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import { formatOpenCountdown } from '../../utils/countdownUtils';
import { AreaTrendChartCard, SemiGaugeCard } from '../admin/AdminMiniCharts';

export interface StudentOverviewDashboardProps {
  currentUser: UserProfile;
  myGroups: any[];
  myAttempts: any[];
  avgScore: string;
  nowMs: number;
  joinCode: string;
  setJoinCode: (v: string) => void;
  joining: boolean;
  onJoinByCode: () => void;
  onOpenGroup: (groupId: string) => void;
  onStartAssignment: (assignmentId: string) => void;
  onOpenReview: (attemptId: string) => void;
  onGoToHistory: () => void;
  onGoToGroupsTab: () => void;
}

export const StudentOverviewDashboard: React.FC<StudentOverviewDashboardProps> = ({
  currentUser,
  myGroups,
  myAttempts,
  avgScore,
  nowMs,
  joinCode,
  setJoinCode,
  joining,
  onJoinByCode,
  onOpenGroup,
  onStartAssignment,
  onOpenReview,
  onGoToHistory,
  onGoToGroupsTab,
}) => {
  const [groupAssignments, setGroupAssignments] = useState<any[]>([]);
  const [loadingTasks, setLoadingTasks] = useState(false);

  const approvedGroups = useMemo(
    () => myGroups.filter((g) => g.myStatus !== 'pending'),
    [myGroups]
  );
  const pendingGroups = useMemo(
    () => myGroups.filter((g) => g.myStatus === 'pending'),
    [myGroups]
  );

  useEffect(() => {
    let active = true;
    const loadAllGroupAssignments = async () => {
      if (!currentUser?.email || approvedGroups.length === 0) {
        if (active) setGroupAssignments([]);
        return;
      }
      setLoadingTasks(true);
      try {
        const results = await Promise.all(
          approvedGroups.slice(0, 8).map(async (g) => {
            try {
              const res = await apiClient.fetch(
                `${API_BASE}/student/assignments/group/${encodeURIComponent(g.id)}?student_email=${encodeURIComponent(currentUser.email)}`
              );
              if (!res.ok) return [];
              const data = await res.json().catch(() => ({}));
              const list = Array.isArray(data?.assignments) ? data.assignments : [];
              return list.map((a: any) => ({
                ...a,
                groupName: g.name,
                groupSubject: g.subject,
                lecturerName: g.lecturerName,
              }));
            } catch {
              return [];
            }
          })
        );
        if (active) {
          setGroupAssignments(results.flat());
        }
      } finally {
        if (active) setLoadingTasks(false);
      }
    };
    void loadAllGroupAssignments();
    const onRefresh = () => void loadAllGroupAssignments();
    window.addEventListener('quizgen:study-groups-refresh', onRefresh);
    return () => {
      active = false;
      window.removeEventListener('quizgen:study-groups-refresh', onRefresh);
    };
  }, [approvedGroups, currentUser?.email]);

  const { openTasks, upcomingTasks } = useMemo(() => {
    const open: any[] = [];
    const upcoming: any[] = [];
    for (const a of groupAssignments) {
      const openTs = a.openAt ? new Date(a.openAt).getTime() : 0;
      const closeTs = a.closeAt ? new Date(a.closeAt).getTime() : 0;
      const isUpcoming = Boolean(openTs && nowMs < openTs) || a.windowStatus === 'upcoming';
      const isClosed = Boolean(closeTs && nowMs > closeTs) || a.windowStatus === 'closed';
      if (isUpcoming && openTs > nowMs) {
        upcoming.push(a);
      } else if (!isClosed) {
        open.push(a);
      }
    }
    upcoming.sort((a, b) => new Date(a.openAt).getTime() - new Date(b.openAt).getTime());
    open.sort((a, b) => {
      const aDone = Array.isArray(a.myAttempts) && a.myAttempts.length > 0 ? 1 : 0;
      const bDone = Array.isArray(b.myAttempts) && b.myAttempts.length > 0 ? 1 : 0;
      return aDone - bDone;
    });
    return { openTasks: open, upcomingTasks: upcoming };
  }, [groupAssignments, nowMs]);

  const scoredAttempts = useMemo(
    () => myAttempts.filter((a) => a.canViewScore !== false && a.score !== null && a.score !== undefined),
    [myAttempts]
  );

  const passCount = useMemo(
    () => scoredAttempts.filter((a) => Number(a.score) >= 5).length,
    [scoredAttempts]
  );

  const passRatePct = scoredAttempts.length > 0 ? Math.round((passCount / scoredAttempts.length) * 100) : 0;

  const highestScore = useMemo(() => {
    if (scoredAttempts.length === 0) return '—';
    return Math.max(...scoredAttempts.map((a) => Number(a.score || 0))).toFixed(2);
  }, [scoredAttempts]);

  const scoreTrendPoints = useMemo(() => {
    const recent = [...scoredAttempts].slice(0, 8).reverse();
    return recent.map((a, idx) => ({
      label: String(a.title || `Bài ${idx + 1}`).slice(0, 10),
      value: Number(a.score || 0),
    }));
  }, [scoredAttempts]);

  const hour = new Date(nowMs).getHours();
  const greeting = hour < 12 ? 'Chào buổi sáng' : hour < 18 ? 'Chào buổi chiều' : 'Chào buổi tối';

  return (
    <div className="space-y-5">
      {/* Hero Greeting Banner */}
      <div className="bg-gradient-to-r from-[#008689] via-[#007a7d] to-teal-700 rounded-2xl p-5 text-white shadow-sm flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/15 text-[11px] font-bold backdrop-blur-xs">
            <GraduationCap className="w-3.5 h-3.5" />
            <span>Cổng Học tập Học sinh / Sinh viên</span>
          </div>
          <h2 className="text-lg sm:text-xl font-black tracking-tight">
            {greeting}, {currentUser.fullName}!
          </h2>
          <p className="text-xs text-teal-50/90">
            {openTasks.length > 0
              ? `Bạn đang có ${openTasks.length} bài tập/đề thi đang mở cần hoàn thành${
                  upcomingTasks.length > 0 ? ` và ${upcomingTasks.length} lịch thi sắp mở` : ''
                }.`
              : upcomingTasks.length > 0
              ? `Bạn có ${upcomingTasks.length} bài kiểm tra sắp mở lịch. Hãy chuẩn bị sẵn sàng!`
              : 'Mọi bài kiểm tra hiện tại đã hoàn tất. Hãy ôn luyện thêm cùng Quanta AI hoặc tham gia nhóm mới.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            data-testid="student-overview-quick-groups-btn"
            onClick={onGoToGroupsTab}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white text-[#008689] text-xs font-extrabold shadow-xs hover:bg-teal-50 transition-colors cursor-pointer"
          >
            <Users className="w-3.5 h-3.5" />
            <span>Vào Kênh học tập</span>
          </button>
          <button
            type="button"
            data-testid="student-overview-quick-history-btn"
            onClick={onGoToHistory}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/15 hover:bg-white/25 text-white border border-white/25 text-xs font-bold transition-colors cursor-pointer"
          >
            <History className="w-3.5 h-3.5" />
            <span>Lịch sử điểm</span>
          </button>
          <button
            type="button"
            data-testid="student-overview-quick-ai-btn"
            onClick={() =>
              window.dispatchEvent(
                new CustomEvent('quizgen:student-ask-ai', {
                  detail: { prompt: 'Hãy gợi ý cho mình lộ trình ôn tập hiệu quả cho các bài kiểm tra sắp tới.' },
                })
              )
            }
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-extrabold transition-colors cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>Hỏi Quanta AI</span>
          </button>
        </div>
      </div>

      {/* 4 KPI Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Lớp đang tham gia</div>
            <div className="text-2xl font-black text-slate-900 mt-1 tabular-nums">{approvedGroups.length}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">
              {pendingGroups.length > 0 ? `+${pendingGroups.length} chờ duyệt` : 'Đã kích hoạt'}
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-sky-50 text-sky-600 flex items-center justify-center shrink-0">
            <BookOpen className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Bài cần làm / Sắp mở</div>
            <div className="text-2xl font-black text-amber-600 mt-1 tabular-nums">
              {openTasks.length + upcomingTasks.length}
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">
              {openTasks.length} đang mở · {upcomingTasks.length} sắp mở
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
            <CalendarClock className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Bài đã hoàn thành</div>
            <div className="text-2xl font-black text-[#008689] mt-1 tabular-nums">{myAttempts.length}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">{passCount} bài đạt từ 5.0 đ</div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Điểm trung bình</div>
            <div className="text-2xl font-black text-emerald-600 mt-1 tabular-nums">{avgScore}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">Cao nhất: {highestScore}</div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
            <Award className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Learning Analytics Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <AreaTrendChartCard
            title="Xu Hướng Điểm Số Gần Đây"
            subtitle="Theo dõi tiến độ điểm các bài đã công bố kết quả"
            color="#008689"
            primaryLabel="Điểm số"
            emptyText="Hoàn thành bài kiểm tra đầu tiên để xem biểu đồ xu hướng điểm."
            points={scoreTrendPoints}
          />
        </div>
        <div>
          <SemiGaugeCard
            title="Tỷ Lệ Đạt Chuẩn (≥ 5.0 đ)"
            subtitle="Tính trên các bài đã mở điểm"
            percent={passRatePct}
            displayValue={`${passRatePct}%`}
            displaySub={`${passCount}/${scoredAttempts.length} bài đạt`}
            color="#10b981"
            footerStats={[
              { label: 'Điểm TB', value: avgScore, tone: 'text-[#008689]' },
              { label: 'Cao nhất', value: highestScore, tone: 'text-emerald-600' },
            ]}
          />
        </div>
      </div>

      {/* Main Workspace: To-Do Feed + Quick Join / My Classes / Recent Scores */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left: To-Do & Upcoming Exam Feed (Canvas / Classroom style) */}
        <div className="lg:col-span-7 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-2xs space-y-3.5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#008689]" />
                <span>Việc Cần Làm &amp; Lịch Thi Sắp Mở</span>
              </h3>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Tổng hợp bài ôn tập và thi thử từ tất cả lớp bạn đang tham gia
              </p>
            </div>
            <span className="px-2.5 py-0.5 rounded-full bg-teal-50 text-[#008689] text-[10px] font-extrabold border border-teal-200">
              {openTasks.length + upcomingTasks.length} bài
            </span>
          </div>

          {loadingTasks ? (
            <div className="py-8 text-center text-xs text-slate-400">Đang đồng bộ danh sách bài tập từ các lớp...</div>
          ) : openTasks.length === 0 && upcomingTasks.length === 0 ? (
            <div className="py-8 text-center space-y-2 bg-slate-50/70 rounded-xl border border-dashed border-slate-200">
              <p className="text-xs font-semibold text-slate-600">Hiện chưa có bài tập đang mở hoặc sắp mở.</p>
              <p className="text-[11px] text-slate-400">Tham gia lớp học bằng mã lớp bên cạnh để nhận đề từ Giảng viên.</p>
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
              {openTasks.map((a) => {
                const doneCount = Array.isArray(a.myAttempts) ? a.myAttempts.length : 0;
                const isMock = a.mode === 'mock_exam';
                return (
                  <div
                    key={a.id}
                    className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/50 hover:bg-white hover:border-[#008689]/40 transition-all flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            isMock ? 'bg-rose-50 text-rose-700 border border-rose-200' : 'bg-teal-50 text-[#008689] border border-teal-200'
                          }`}
                        >
                          {isMock ? 'Thi thử' : 'Ôn tập'}
                        </span>
                        <span className="text-[10px] font-semibold text-slate-500 truncate">{a.groupName}</span>
                        {doneCount > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-bold">
                            Đã làm {doneCount} lượt
                          </span>
                        )}
                      </div>
                      <div className="text-xs font-extrabold text-slate-900 truncate">{a.title}</div>
                      <div className="text-[11px] text-slate-500">
                        {a.questionCount} câu · {a.durationMinutes} phút
                        {a.closeAt ? ` · Đóng lúc ${new Date(a.closeAt).toLocaleString('vi-VN')}` : ''}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        data-testid="student-overview-goto-group-btn"
                        onClick={() => onOpenGroup(a.groupId)}
                        className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-[11px] font-bold text-slate-700 cursor-pointer"
                      >
                        Vào nhóm
                      </button>
                      <button
                        type="button"
                        data-testid="student-overview-start-asg-btn"
                        onClick={() => onStartAssignment(a.id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-[11px] font-bold cursor-pointer shadow-2xs"
                      >
                        <Play className="w-3 h-3" />
                        <span>{doneCount > 0 ? 'Làm lại' : 'Làm bài'}</span>
                      </button>
                    </div>
                  </div>
                );
              })}

              {upcomingTasks.map((a) => {
                const cd = formatOpenCountdown(a.openAt, nowMs);
                const isMock = a.mode === 'mock_exam';
                return (
                  <div
                    key={a.id}
                    className="p-3.5 rounded-xl border border-amber-200 bg-amber-50/50 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-900">
                          {isMock ? 'Thi thử · Sắp mở' : 'Ôn tập · Sắp mở'}
                        </span>
                        <span className="text-[10px] font-semibold text-slate-600 truncate">{a.groupName}</span>
                      </div>
                      <div className="text-xs font-extrabold text-slate-900 truncate">{a.title}</div>
                      <div className="text-[11px] text-amber-900 flex items-center gap-1">
                        <Clock className="w-3 h-3 shrink-0" />
                        <span>Mở lúc {new Date(a.openAt).toLocaleString('vi-VN')}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="font-mono text-xs font-black text-amber-900 bg-white px-2.5 py-1 rounded-lg border border-amber-200">
                        {cd.countdownText}
                      </span>
                      <button
                        type="button"
                        data-testid="student-overview-upcoming-group-btn"
                        onClick={() => onOpenGroup(a.groupId)}
                        className="px-2.5 py-1.5 rounded-xl border border-amber-300 bg-white hover:bg-amber-100 text-[11px] font-bold text-amber-900 cursor-pointer"
                      >
                        Vào nhóm
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Right: Quick Join + My Classes + Recent Results */}
        <div className="lg:col-span-5 space-y-4">
          {/* Quick Join by Code */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs space-y-2.5">
            <h3 className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
              <Plus className="w-4 h-4 text-[#008689]" />
              <span>Tham gia nhanh Lớp học bằng Mã lớp</span>
            </h3>
            <div className="flex gap-2">
              <input
                data-testid="student-overview-join-code-input"
                type="text"
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') void onJoinByCode();
                }}
                placeholder="Mã 6 ký tự (VD: 9X79NP) hoặc link mời..."
                className="flex-1 min-w-0 px-3 py-2 rounded-xl border border-slate-200 text-xs font-mono outline-none focus:border-[#008689]"
              />
              <button
                type="button"
                data-testid="student-overview-join-btn"
                disabled={joining || !joinCode.trim()}
                onClick={() => void onJoinByCode()}
                className="px-3.5 py-2 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer disabled:opacity-50 shrink-0"
              >
                {joining ? 'Đang vào...' : 'Tham gia'}
              </button>
            </div>
          </div>

          {/* My Classes Quick List */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold text-slate-900">Lớp học đang tham gia ({approvedGroups.length})</h3>
              <button
                type="button"
                data-testid="student-overview-all-groups-btn"
                onClick={onGoToGroupsTab}
                className="text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
              >
                Xem tất cả
              </button>
            </div>
            {approvedGroups.length === 0 ? (
              <p className="text-xs text-slate-400">Bạn chưa tham gia lớp học nào.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-2">
                {approvedGroups.slice(0, 3).map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    data-testid="student-overview-group-card-btn"
                    onClick={() => onOpenGroup(g.id)}
                    className="w-full text-left p-2.5 rounded-xl border border-slate-200 hover:border-[#008689] hover:bg-teal-50/40 transition-all cursor-pointer flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-extrabold text-slate-900 truncate">{g.name}</div>
                      <div className="text-[10.5px] text-slate-500 truncate">
                        {g.subject || 'Học phần'} · GV: {g.lecturerName}
                      </div>
                    </div>
                    <span className="px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-mono font-bold text-slate-600 shrink-0">
                      {g.joinCode}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Recent Attempts */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold text-slate-900">Kết quả gần nhất</h3>
              <button
                type="button"
                data-testid="student-overview-all-history-btn"
                onClick={onGoToHistory}
                className="text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
              >
                Lịch sử đầy đủ
              </button>
            </div>
            {myAttempts.length === 0 ? (
              <p className="text-xs text-slate-400">Chưa có bài làm nào được nộp.</p>
            ) : (
              <div className="space-y-2">
                {myAttempts.slice(0, 3).map((att) => (
                  <div
                    key={att.attemptId}
                    className="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-slate-900 truncate">{att.title}</div>
                      <div className="text-[10.5px] text-slate-500">
                        Lần {att.attemptNumber} ·{' '}
                        {att.canViewScore === false || att.score === null || att.score === undefined
                          ? 'Điểm đang khóa'
                          : `${att.correctCount}/${att.totalQuestions} câu đúng`}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="font-black text-[#008689] text-xs tabular-nums">
                        {att.canViewScore === false || att.score === null || att.score === undefined
                          ? 'Khóa'
                          : `${att.score} đ`}
                      </span>
                      <button
                        type="button"
                        data-testid="student-overview-review-attempt-btn"
                        onClick={() => onOpenReview(att.attemptId)}
                        className="p-1.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-slate-600 cursor-pointer"
                        title="Xem chi tiết bài làm"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
