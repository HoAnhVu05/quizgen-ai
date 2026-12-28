import React, { useEffect, useId, useMemo, useState } from 'react';
import {
  Award,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  GraduationCap,
  History,
  Sparkles,
  Users,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import { computeStudentOverviewMetrics } from './overview/studentOverviewMetrics';
import { StudentScoreAnalyticsRow } from './overview/StudentScoreAnalyticsRow';
import { StudentTasksAndSidebar } from './overview/StudentTasksAndSidebar';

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
  const uid = useId().replace(/:/g, '');
  const [groupAssignments, setGroupAssignments] = useState<any[]>([]);
  const [loadingTasks, setLoadingTasks] = useState(false);
  const [scoreHoverIdx, setScoreHoverIdx] = useState<number | null>(null);

  const approvedGroups = useMemo(() => myGroups.filter((g) => g.myStatus !== 'pending'), [myGroups]);
  const pendingGroups = useMemo(() => myGroups.filter((g) => g.myStatus === 'pending'), [myGroups]);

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
        if (active) setGroupAssignments(results.flat());
      } finally {
        if (active) setLoadingTasks(false);
      }
    };
    void loadAllGroupAssignments();
    const onRefresh = () => void loadAllGroupAssignments();
    window.addEventListener('quizgen:study-groups-refresh', onRefresh);
    window.addEventListener('quanta:study-groups-sync', onRefresh);
    return () => {
      active = false;
      window.removeEventListener('quizgen:study-groups-refresh', onRefresh);
      window.removeEventListener('quanta:study-groups-sync', onRefresh);
    };
  }, [approvedGroups, currentUser?.email]);

  const metrics = useMemo(
    () => computeStudentOverviewMetrics(groupAssignments, myAttempts, nowMs),
    [groupAssignments, myAttempts, nowMs]
  );

  const hour = new Date(nowMs).getHours();
  const greeting = hour < 12 ? 'Chào buổi sáng' : hour < 18 ? 'Chào buổi chiều' : 'Chào buổi tối';

  return (
    <div className="space-y-5">
      {/* Rich Executive Hero Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#00686b] via-[#008689] to-teal-600 p-6 sm:p-7 text-white shadow-lg border border-teal-400/25">
        <div className="absolute -right-12 -top-12 w-56 h-56 rounded-full bg-white/10 blur-2xl pointer-events-none" />
        <div className="absolute left-1/3 -bottom-16 w-64 h-64 rounded-full bg-emerald-300/15 blur-3xl pointer-events-none" />
        <div
          className="absolute inset-0 opacity-10 pointer-events-none"
          style={{
            backgroundImage: 'radial-gradient(circle at 1px 1px, #ffffff 1px, transparent 0)',
            backgroundSize: '20px 20px',
          }}
        />

        <div className="relative z-10 flex flex-col xl:flex-row xl:items-center xl:justify-between gap-6">
          <div className="space-y-3 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 border border-white/20 text-[11px] font-bold backdrop-blur-sm">
                <GraduationCap className="w-3.5 h-3.5" />
                <span>Cổng Học tập Học sinh / Sinh viên</span>
              </span>
              {currentUser.department && (
                <span className="inline-flex items-center px-2.5 py-1 rounded-full bg-black/15 text-[11px] font-semibold text-teal-50">
                  {currentUser.department}
                </span>
              )}
            </div>

            <div>
              <h2 className="text-xl sm:text-2xl font-black tracking-tight leading-snug">
                {greeting}, {currentUser.fullName}!
              </h2>
              <p className="text-xs sm:text-[13px] text-teal-50/90 mt-1 leading-relaxed">
                {metrics.openTasks.length > 0
                  ? `Bạn đang có ${metrics.openTasks.length} bài tập/đề thi đang mở cần hoàn thành${
                      metrics.upcomingTasks.length > 0 ? ` và ${metrics.upcomingTasks.length} lịch thi sắp mở` : ''
                    }. Hãy bắt đầu ngay để giữ vững phong độ!`
                  : metrics.upcomingTasks.length > 0
                  ? `Bạn có ${metrics.upcomingTasks.length} bài kiểm tra sắp mở lịch. Hãy chuẩn bị kết nối và ôn luyện sẵn sàng!`
                  : 'Mọi bài kiểm tra hiện tại đã hoàn tất. Bạn có thể ôn luyện thêm cùng Quanta AI hoặc tham gia lớp học mới.'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <div className="px-3 py-1.5 rounded-xl bg-white/15 border border-white/15 backdrop-blur-sm text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Điểm TB:</span>
                <strong className="text-white font-black text-xs tabular-nums">{avgScore} đ</strong>
              </div>
              <div className="px-3 py-1.5 rounded-xl bg-white/15 border border-white/15 backdrop-blur-sm text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Tỷ lệ đạt:</span>
                <strong className="text-emerald-200 font-black text-xs tabular-nums">{metrics.passRatePct}%</strong>
              </div>
              <div className="px-3 py-1.5 rounded-xl bg-white/15 border border-white/15 backdrop-blur-sm text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Lớp tham gia:</span>
                <strong className="text-white font-black text-xs tabular-nums">{approvedGroups.length} lớp</strong>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap sm:flex-nowrap items-stretch gap-2.5 shrink-0">
            <button
              type="button"
              data-testid="student-overview-quick-groups-btn"
              onClick={onGoToGroupsTab}
              className="flex-1 sm:flex-initial min-w-[136px] px-4 py-3 rounded-2xl bg-white text-[#007a7d] hover:bg-teal-50 shadow-md transition-all cursor-pointer flex flex-col items-start gap-1.5"
            >
              <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center">
                <Users className="w-4 h-4" />
              </div>
              <div className="text-xs font-extrabold">Kênh học tập</div>
              <div className="text-[10px] font-semibold text-slate-500">{approvedGroups.length} lớp đang mở</div>
            </button>

            <button
              type="button"
              data-testid="student-overview-quick-history-btn"
              onClick={onGoToHistory}
              className="flex-1 sm:flex-initial min-w-[136px] px-4 py-3 rounded-2xl bg-white/15 hover:bg-white/25 text-white border border-white/25 backdrop-blur-sm transition-all cursor-pointer flex flex-col items-start gap-1.5"
            >
              <div className="w-8 h-8 rounded-xl bg-white/15 flex items-center justify-center">
                <History className="w-4 h-4" />
              </div>
              <div className="text-xs font-extrabold">Lịch sử điểm</div>
              <div className="text-[10px] font-medium text-teal-100">{myAttempts.length} bài đã nộp</div>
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
              className="flex-1 sm:flex-initial min-w-[136px] px-4 py-3 rounded-2xl bg-amber-400 hover:bg-amber-300 text-slate-950 shadow-md transition-all cursor-pointer flex flex-col items-start gap-1.5"
            >
              <div className="w-8 h-8 rounded-xl bg-slate-950/10 flex items-center justify-center">
                <Sparkles className="w-4 h-4" />
              </div>
              <div className="text-xs font-black">Hỏi Quanta AI</div>
              <div className="text-[10px] font-bold text-slate-800">Gia sư ôn thi 24/7</div>
            </button>
          </div>
        </div>
      </div>

      {/* 4 KPI Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-sm hover:shadow-md transition-shadow flex items-center justify-between gap-3">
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

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-sm hover:shadow-md transition-shadow flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Bài cần làm / Sắp mở</div>
            <div className="text-2xl font-black text-amber-600 mt-1 tabular-nums">
              {metrics.openTasks.length + metrics.upcomingTasks.length}
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">
              {metrics.openTasks.length} đang mở · {metrics.upcomingTasks.length} sắp mở
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
            <CalendarClock className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-sm hover:shadow-md transition-shadow flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Bài đã hoàn thành</div>
            <div className="text-2xl font-black text-[#008689] mt-1 tabular-nums">{myAttempts.length}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">{metrics.passCount} bài đạt từ 5.0 đ</div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-sm hover:shadow-md transition-shadow flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Điểm trung bình</div>
            <div className="text-2xl font-black text-emerald-600 mt-1 tabular-nums">{avgScore}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">Cao nhất: {metrics.highestScore}</div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
            <Award className="w-5 h-5" />
          </div>
        </div>
      </div>

      <StudentScoreAnalyticsRow
        uid={uid}
        scoreHoverIdx={scoreHoverIdx}
        setScoreHoverIdx={setScoreHoverIdx}
        scorePoints={metrics.scorePoints}
        splinePath={metrics.splinePath}
        areaPath={metrics.areaPath}
        plotW={metrics.plotW}
        plotH={metrics.plotH}
        baseY={metrics.baseY}
        passRatePct={metrics.passRatePct}
        passCount={metrics.passCount}
        scoredAttemptsCount={metrics.scoredAttempts.length}
        avgScore={avgScore}
        highestScore={metrics.highestScore}
        weeklyBars={metrics.weeklyBars}
        weekTotal={metrics.weekTotal}
        accuracyPct={metrics.accuracyPct}
        totalCorrect={metrics.totalCorrect}
        totalQs={metrics.totalQs}
        practiceCount={metrics.practiceCount}
        mockCount={metrics.mockCount}
      />

      <StudentTasksAndSidebar
        loadingTasks={loadingTasks}
        openTasks={metrics.openTasks}
        upcomingTasks={metrics.upcomingTasks}
        nowMs={nowMs}
        joinCode={joinCode}
        setJoinCode={setJoinCode}
        joining={joining}
        onJoinByCode={onJoinByCode}
        approvedGroups={approvedGroups}
        myAttempts={myAttempts}
        onOpenGroup={onOpenGroup}
        onStartAssignment={onStartAssignment}
        onOpenReview={onOpenReview}
        onGoToHistory={onGoToHistory}
        onGoToGroupsTab={onGoToGroupsTab}
      />
    </div>
  );
};
