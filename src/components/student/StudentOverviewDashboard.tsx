import React, { useEffect, useId, useMemo, useState } from 'react';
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
  TrendingUp,
  Users,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import { formatOpenCountdown } from '../../utils/countdownUtils';
import { SemiGaugeCard } from '../admin/AdminMiniCharts';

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
    window.addEventListener('quanta:study-groups-sync', onRefresh);
    return () => {
      active = false;
      window.removeEventListener('quizgen:study-groups-refresh', onRefresh);
      window.removeEventListener('quanta:study-groups-sync', onRefresh);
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

  const { accuracyPct, totalCorrect, totalQs, practiceCount, mockCount, weeklyBars, weekTotal } = useMemo(() => {
    let corr = 0;
    let qs = 0;
    let prac = 0;
    let mock = 0;
    for (const a of myAttempts) {
      if (a.mode === 'mock_exam') mock += 1;
      else prac += 1;
      if (a.canViewScore !== false && a.correctCount !== null && a.correctCount !== undefined) {
        corr += Number(a.correctCount || 0);
        qs += Number(a.totalQuestions || 0);
      }
    }
    const acc = qs > 0 ? Math.round((corr / qs) * 100) : 0;

    const dayMap = new Map<string, number>();
    const days: { key: string; label: string; count: number }[] = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(nowMs - i * 86400000);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      const lbl = i === 0 ? 'Nay' : `${d.getDate()}/${d.getMonth() + 1}`;
      dayMap.set(key, 0);
      days.push({ key, label: lbl, count: 0 });
    }
    for (const a of myAttempts) {
      if (!a.submittedAt) continue;
      const dt = new Date(a.submittedAt);
      if (Number.isNaN(dt.getTime())) continue;
      const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`;
      if (dayMap.has(key)) {
        dayMap.set(key, (dayMap.get(key) || 0) + 1);
      }
    }
    let wSum = 0;
    for (const d of days) {
      d.count = dayMap.get(d.key) || 0;
      wSum += d.count;
    }
    return {
      accuracyPct: acc,
      totalCorrect: corr,
      totalQs: qs,
      practiceCount: prac,
      mockCount: mock,
      weeklyBars: days,
      weekTotal: wSum,
    };
  }, [myAttempts, nowMs]);

  const chartSeries = useMemo(() => {
    const recent = [...scoredAttempts].slice(0, 8).reverse();
    return recent.map((a, idx) => ({
      title: String(a.title || `Bài ${idx + 1}`),
      shortLabel: String(a.title || `Bài ${idx + 1}`).slice(0, 12),
      score: Math.max(0, Math.min(10, Number(a.score || 0))),
      correctCount: Number(a.correctCount || 0),
      totalQuestions: Number(a.totalQuestions || 0),
      attemptNumber: Number(a.attemptNumber || 1),
    }));
  }, [scoredAttempts]);

  const hour = new Date(nowMs).getHours();
  const greeting = hour < 12 ? 'Chào buổi sáng' : hour < 18 ? 'Chào buổi chiều' : 'Chào buổi tối';

  // Full-width SVG geometry for 10-point Student Score Chart
  const chartW = 640;
  const chartH = 220;
  const padL = 38;
  const padR = 20;
  const padT = 26;
  const padB = 30;
  const plotW = chartW - padL - padR;
  const plotH = chartH - padT - padB;
  const baseY = chartH - padB;
  const passLineY = baseY - (5 / 10) * plotH;

  const scorePoints = chartSeries.map((item, idx) => {
    const x =
      chartSeries.length > 1
        ? padL + (idx + 0.5) * (plotW / chartSeries.length)
        : padL + plotW / 2;
    const y = baseY - (item.score / 10) * plotH;
    return { ...item, idx, x, y };
  });

  let splinePath = '';
  let areaPath = '';
  if (scorePoints.length > 1) {
    splinePath = `M${scorePoints[0].x.toFixed(1)},${scorePoints[0].y.toFixed(1)}`;
    for (let i = 0; i < scorePoints.length - 1; i++) {
      const p0 = scorePoints[i];
      const p1 = scorePoints[i + 1];
      const cx = ((p0.x + p1.x) / 2).toFixed(1);
      splinePath += ` C${cx},${p0.y.toFixed(1)} ${cx},${p1.y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
    }
    areaPath = `${splinePath} L${scorePoints[scorePoints.length - 1].x.toFixed(1)},${baseY} L${scorePoints[0].x.toFixed(1)},${baseY} Z`;
  }

  return (
    <div className="space-y-5">
      {/* Rich Executive Hero Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#00686b] via-[#008689] to-teal-600 p-6 sm:p-7 text-white shadow-lg border border-teal-400/25">
        {/* Decorative ambient glow orbs & subtle pattern */}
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
                {openTasks.length > 0
                  ? `Bạn đang có ${openTasks.length} bài tập/đề thi đang mở cần hoàn thành${
                      upcomingTasks.length > 0 ? ` và ${upcomingTasks.length} lịch thi sắp mở` : ''
                    }. Hãy bắt đầu ngay để giữ vững phong độ!`
                  : upcomingTasks.length > 0
                  ? `Bạn có ${upcomingTasks.length} bài kiểm tra sắp mở lịch. Hãy chuẩn bị kết nối và ôn luyện sẵn sàng!`
                  : 'Mọi bài kiểm tra hiện tại đã hoàn tất. Bạn có thể ôn luyện thêm cùng Quanta AI hoặc tham gia lớp học mới.'}
              </p>
            </div>

            {/* Live Mini Metrics Strip inside Hero */}
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <div className="px-3 py-1.5 rounded-xl bg-white/12 border border-white/15 backdrop-blur-xs text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Điểm TB:</span>
                <strong className="text-white font-black text-xs tabular-nums">{avgScore} đ</strong>
              </div>
              <div className="px-3 py-1.5 rounded-xl bg-white/12 border border-white/15 backdrop-blur-xs text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Tỷ lệ đạt:</span>
                <strong className="text-emerald-200 font-black text-xs tabular-nums">{passRatePct}%</strong>
              </div>
              <div className="px-3 py-1.5 rounded-xl bg-white/12 border border-white/15 backdrop-blur-xs text-[11px] flex items-center gap-2">
                <span className="text-teal-100">Lớp tham gia:</span>
                <strong className="text-white font-black text-xs tabular-nums">{approvedGroups.length} lớp</strong>
              </div>
            </div>
          </div>

          {/* Right Quick Actions Panel */}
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
              className="flex-1 sm:flex-initial min-w-[136px] px-4 py-3 rounded-2xl bg-white/15 hover:bg-white/25 text-white border border-white/25 backdrop-blur-xs transition-all cursor-pointer flex flex-col items-start gap-1.5"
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
        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs hover:shadow-md transition-shadow flex items-center justify-between gap-3">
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

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs hover:shadow-md transition-shadow flex items-center justify-between gap-3">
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

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs hover:shadow-md transition-shadow flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold text-slate-500">Bài đã hoàn thành</div>
            <div className="text-2xl font-black text-[#008689] mt-1 tabular-nums">{myAttempts.length}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">{passCount} bài đạt từ 5.0 đ</div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs hover:shadow-md transition-shadow flex items-center justify-between gap-3">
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

      {/* Full-Width Interactive Learning Analytics Bento Row */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        {/* Left (6/12): Full-card 10-Point Hatched Column + Spline Score Chart */}
        <div className="lg:col-span-6 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-2xs hover:shadow-md transition-shadow flex flex-col justify-between min-h-[280px]">
          <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
            <div>
              <h4 className="text-[13px] font-extrabold text-slate-900 flex items-center gap-2">
                <TrendingUp className="w-4 h-4 text-[#008689]" />
                <span>Biểu Đồ Điểm Số &amp; Phong Độ Gần Đây (Thang 10)</span>
              </h4>
              <p className="text-[11px] text-slate-400 mt-0.5">
                {scoreHoverIdx !== null && scorePoints[scoreHoverIdx]
                  ? `${scorePoints[scoreHoverIdx].title}: ${scorePoints[scoreHoverIdx].score} đ (${scorePoints[scoreHoverIdx].correctCount}/${scorePoints[scoreHoverIdx].totalQuestions} câu đúng)`
                  : 'Đưa chuột vào từng cột bài làm để xem điểm số và số câu đúng chi tiết'}
              </p>
            </div>
            <div className="flex items-center gap-3 text-[10px] font-bold">
              <span className="inline-flex items-center gap-1 text-[#008689]">
                <span className="w-2.5 h-2.5 rounded-sm bg-[#008689]" />
                Điểm bài làm
              </span>
              <span className="inline-flex items-center gap-1 text-amber-600">
                <span className="w-3 h-0 border-t-2 border-dashed border-amber-500" />
                Ngưỡng đạt 5.0đ
              </span>
            </div>
          </div>

          {scorePoints.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center rounded-xl bg-slate-50/70 border border-dashed border-slate-200 py-10 text-center px-4">
              <TrendingUp className="w-7 h-7 text-slate-300 mb-2" />
              <div className="text-xs font-bold text-slate-600">Chưa có dữ liệu điểm để vẽ biểu đồ</div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                Hãy hoàn thành bài ôn tập hoặc thi thử đầu tiên bên dưới để theo dõi phong độ học tập.
              </div>
            </div>
          ) : (
            <div className="flex-1 w-full flex items-stretch">
              <svg viewBox={`0 0 ${chartW} ${chartH}`} className="w-full h-56 overflow-visible">
                <defs>
                  <pattern id={`stuHatch_${uid}`} width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                    <line x1="0" y1="0" x2="0" y2="6" stroke="#ffffff" strokeWidth="2.2" strokeOpacity="0.28" />
                  </pattern>
                  <linearGradient id={`stuArea_${uid}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#008689" stopOpacity="0.22" />
                    <stop offset="100%" stopColor="#008689" stopOpacity="0.01" />
                  </linearGradient>
                  <linearGradient id={`stuBarPass_${uid}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#008689" stopOpacity="1" />
                    <stop offset="100%" stopColor="#14b8a6" stopOpacity="0.45" />
                  </linearGradient>
                  <linearGradient id={`stuBarWarn_${uid}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#f59e0b" stopOpacity="1" />
                    <stop offset="100%" stopColor="#fbbf24" stopOpacity="0.45" />
                  </linearGradient>
                </defs>

                {/* Horizontal grid lines (0, 2.5, 5, 7.5, 10) */}
                {[0, 2.5, 5, 7.5, 10].map((val) => {
                  const gy = baseY - (val / 10) * plotH;
                  const isPassLine = val === 5;
                  return (
                    <g key={val}>
                      <line
                        x1={padL}
                        y1={gy}
                        x2={chartW - padR}
                        y2={gy}
                        stroke={isPassLine ? '#f59e0b' : val === 0 ? '#cbd5e1' : '#f1f5f9'}
                        strokeDasharray={isPassLine ? '5 4' : val === 0 ? undefined : '3 3'}
                        strokeWidth={isPassLine ? '1.3' : '1'}
                        strokeOpacity={isPassLine ? 0.65 : 1}
                      />
                      <text
                        x={padL - 8}
                        y={gy}
                        textAnchor="end"
                        dominantBaseline="middle"
                        fontSize="10"
                        fontWeight="700"
                        fill={isPassLine ? '#d97706' : '#64748b'}
                      >
                        {val}
                      </text>
                    </g>
                  );
                })}

                {areaPath && <path d={areaPath} fill={`url(#stuArea_${uid})`} />}

                {/* Hatched columns filling full horizontal plot */}
                {scorePoints.map((pt) => {
                  const isHovered = scoreHoverIdx === pt.idx;
                  const isDimmed = scoreHoverIdx !== null && !isHovered;
                  const slotW = plotW / Math.max(scorePoints.length, 1);
                  const barW = Math.min(44, Math.max(20, slotW * 0.45));
                  const barH = Math.max(6, baseY - pt.y);
                  const isPass = pt.score >= 5;
                  const badgeColor = isPass ? '#008689' : '#d97706';

                  return (
                    <g
                      key={pt.idx}
                      onMouseEnter={() => setScoreHoverIdx(pt.idx)}
                      onMouseLeave={() => setScoreHoverIdx(null)}
                      style={{ opacity: isDimmed ? 0.45 : 1 }}
                      className="transition-opacity duration-200"
                    >
                      {isHovered && (
                        <line
                          x1={pt.x}
                          y1={padT}
                          x2={pt.x}
                          y2={baseY}
                          stroke={badgeColor}
                          strokeOpacity="0.35"
                          strokeWidth="1.2"
                          strokeDasharray="3 3"
                        />
                      )}
                      <rect
                        x={pt.x - barW / 2}
                        y={pt.y}
                        width={barW}
                        height={barH}
                        rx="8"
                        fill={`url(#${isPass ? `stuBarPass_${uid}` : `stuBarWarn_${uid}`})`}
                        style={{
                          transformOrigin: `${pt.x}px ${baseY}px`,
                          transform: isHovered ? 'scaleY(1.03) scaleX(1.06)' : 'scale(1)',
                          filter: isHovered ? `drop-shadow(0 6px 12px ${badgeColor}44)` : 'none',
                        }}
                        className="transition-all duration-200"
                      />
                      <rect
                        x={pt.x - barW / 2}
                        y={pt.y}
                        width={barW}
                        height={barH}
                        rx="8"
                        fill={`url(#stuHatch_${uid})`}
                        className="pointer-events-none"
                      />

                      {/* Floating score pill above column */}
                      <g transform={`translate(${pt.x - 20}, ${Math.max(2, pt.y - 23)})`} className="pointer-events-none">
                        <rect
                          width="40"
                          height="17"
                          rx="8.5"
                          fill={isHovered ? badgeColor : '#f8fafc'}
                          stroke={isHovered ? badgeColor : '#e2e8f0'}
                          strokeWidth="1"
                        />
                        <text
                          x="20"
                          y="11.5"
                          textAnchor="middle"
                          fontSize="9"
                          fontWeight="800"
                          fill={isHovered ? '#ffffff' : '#0f172a'}
                        >
                          {pt.score.toFixed(1)}đ
                        </text>
                      </g>

                      {/* X-axis label */}
                      <text
                        x={pt.x}
                        y={chartH - 8}
                        textAnchor="middle"
                        fontSize="10"
                        fontWeight={isHovered ? '800' : '600'}
                        fill={isHovered ? '#0f172a' : '#64748b'}
                      >
                        {pt.shortLabel}
                      </text>

                      <rect x={pt.x - slotW / 2} y={padT} width={slotW} height={plotH} fill="transparent" />
                    </g>
                  );
                })}

                {splinePath && (
                  <path
                    d={splinePath}
                    fill="none"
                    stroke="#0f172a"
                    strokeOpacity="0.25"
                    strokeWidth="2"
                    strokeLinecap="round"
                    className="pointer-events-none"
                  />
                )}
                {scorePoints.map((pt) => {
                  const isHovered = scoreHoverIdx === pt.idx;
                  const dotColor = pt.score >= 5 ? '#008689' : '#f59e0b';
                  return (
                    <circle
                      key={`dot-${pt.idx}`}
                      cx={pt.x}
                      cy={pt.y}
                      r={isHovered ? 5 : 3}
                      fill="#ffffff"
                      stroke={dotColor}
                      strokeWidth={isHovered ? 2.6 : 2}
                      className="pointer-events-none transition-all duration-150"
                    />
                  );
                })}
              </svg>
            </div>
          )}
        </div>

        {/* Middle (3/12): Segmented Radial Gauge */}
        <div className="lg:col-span-3 h-full">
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

        {/* Right (3/12): 7-Day Activity Pulse + Accuracy & Mode Breakdown */}
        <div className="lg:col-span-3 bg-white border border-slate-200/80 rounded-2xl p-4 shadow-2xs hover:shadow-md hover:-translate-y-0.5 transition-all duration-300 flex flex-col justify-between min-h-[280px]">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h4 className="text-[13px] font-extrabold text-slate-900 tracking-tight">Nhịp Độ 7 Ngày Qua</h4>
              <p className="text-[11px] text-slate-400 mt-0.5">Số lượt nộp bài theo ngày</p>
            </div>
            <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[10px] font-extrabold text-[#008689] border border-teal-200/70 tabular-nums">
              {weekTotal} lượt
            </span>
          </div>

          {/* 7-day vertical mini hatched pillars */}
          <div className="flex items-end justify-between gap-1.5 h-24 px-1 pt-3">
            {weeklyBars.map((d) => {
              const maxDay = Math.max(...weeklyBars.map((x) => x.count), 1);
              const hPct = d.count > 0 ? Math.max(22, Math.round((d.count / maxDay) * 100)) : 10;
              return (
                <div key={d.key} className="flex-1 flex flex-col items-center gap-1 group h-full justify-end">
                  <span className="text-[9px] font-extrabold text-slate-600 opacity-0 group-hover:opacity-100 transition-opacity tabular-nums">
                    {d.count}
                  </span>
                  <div className="w-full flex-1 flex items-end justify-center">
                    <div
                      className="w-full max-w-[20px] rounded-t-md transition-all duration-300 group-hover:brightness-110"
                      style={{
                        height: `${hPct}%`,
                        backgroundImage:
                          d.count > 0
                            ? 'repeating-linear-gradient(-45deg, rgba(255,255,255,0.25) 0px, rgba(255,255,255,0.25) 3px, transparent 3px, transparent 6px), linear-gradient(180deg, #008689 0%, #14b8a6 100%)'
                            : 'linear-gradient(180deg, #e2e8f0 0%, #f1f5f9 100%)',
                      }}
                      title={`${d.label}: ${d.count} bài`}
                    />
                  </div>
                  <span className="text-[9px] font-semibold text-slate-400">{d.label}</span>
                </div>
              );
            })}
          </div>

          {/* Accuracy & Mode Breakdown */}
          <div className="space-y-2.5 pt-3 border-t border-slate-100">
            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-bold text-slate-700">Độ chính xác câu hỏi</span>
                <span className="font-extrabold text-[#008689] tabular-nums">
                  {accuracyPct}% ({totalCorrect}/{totalQs})
                </span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${Math.max(accuracyPct, totalQs > 0 ? 6 : 0)}%`,
                    backgroundImage:
                      'repeating-linear-gradient(-45deg, rgba(255,255,255,0.24) 0px, rgba(255,255,255,0.24) 4px, transparent 4px, transparent 8px), linear-gradient(90deg, #0ea5e9 0%, #008689 100%)',
                  }}
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[10.5px]">
              <div className="px-2.5 py-1.5 rounded-xl bg-teal-50/70 border border-teal-100 flex items-center justify-between">
                <span className="text-slate-600 font-semibold">Ôn tập</span>
                <strong className="text-[#008689] font-extrabold tabular-nums">{practiceCount}</strong>
              </div>
              <div className="px-2.5 py-1.5 rounded-xl bg-rose-50/70 border border-rose-100 flex items-center justify-between">
                <span className="text-slate-600 font-semibold">Thi thử</span>
                <strong className="text-rose-700 font-extrabold tabular-nums">{mockCount}</strong>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Workspace: To-Do Feed + Quick Join / My Classes / Recent Results */}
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
