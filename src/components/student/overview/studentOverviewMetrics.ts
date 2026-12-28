export interface WeeklyBarItem {
  key: string;
  label: string;
  count: number;
}

export interface ScorePointItem {
  idx: number;
  x: number;
  y: number;
  title: string;
  shortLabel: string;
  score: number;
  correctCount: number;
  totalQuestions: number;
  attemptNumber: number;
}

export const SCORE_CHART_GEOMETRY = {
  chartW: 640,
  chartH: 220,
  padL: 38,
  padR: 20,
  padT: 26,
  padB: 30,
};

export function computeStudentOverviewMetrics(
  groupAssignments: any[],
  myAttempts: any[],
  nowMs: number
) {
  const openTasks: any[] = [];
  const upcomingTasks: any[] = [];
  for (const a of groupAssignments) {
    const openTs = a.openAt ? new Date(a.openAt).getTime() : 0;
    const closeTs = a.closeAt ? new Date(a.closeAt).getTime() : 0;
    const isUpcoming = Boolean(openTs && nowMs < openTs) || a.windowStatus === 'upcoming';
    const isClosed = Boolean(closeTs && nowMs > closeTs) || a.windowStatus === 'closed';
    if (isUpcoming && openTs > nowMs) upcomingTasks.push(a);
    else if (!isClosed) openTasks.push(a);
  }
  upcomingTasks.sort((a, b) => new Date(a.openAt).getTime() - new Date(b.openAt).getTime());
  openTasks.sort((a, b) => {
    const aDone = Array.isArray(a.myAttempts) && a.myAttempts.length > 0 ? 1 : 0;
    const bDone = Array.isArray(b.myAttempts) && b.myAttempts.length > 0 ? 1 : 0;
    return aDone - bDone;
  });

  const scoredAttempts = myAttempts.filter(
    (a) => a.canViewScore !== false && a.score !== null && a.score !== undefined
  );
  const passCount = scoredAttempts.filter((a) => Number(a.score) >= 5).length;
  const passRatePct = scoredAttempts.length > 0 ? Math.round((passCount / scoredAttempts.length) * 100) : 0;
  const highestScore =
    scoredAttempts.length === 0
      ? '—'
      : Math.max(...scoredAttempts.map((a) => Number(a.score || 0))).toFixed(2);

  let totalCorrect = 0;
  let totalQs = 0;
  let practiceCount = 0;
  let mockCount = 0;
  for (const a of myAttempts) {
    if (a.mode === 'mock_exam') mockCount += 1;
    else practiceCount += 1;
    if (a.canViewScore !== false && a.correctCount !== null && a.correctCount !== undefined) {
      totalCorrect += Number(a.correctCount || 0);
      totalQs += Number(a.totalQuestions || 0);
    }
  }
  const accuracyPct = totalQs > 0 ? Math.round((totalCorrect / totalQs) * 100) : 0;

  const dayMap = new Map<string, number>();
  const weeklyBars: WeeklyBarItem[] = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(nowMs - i * 86400000);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const label = i === 0 ? 'Nay' : `${d.getDate()}/${d.getMonth() + 1}`;
    dayMap.set(key, 0);
    weeklyBars.push({ key, label, count: 0 });
  }
  for (const a of myAttempts) {
    if (!a.submittedAt) continue;
    const dt = new Date(a.submittedAt);
    if (Number.isNaN(dt.getTime())) continue;
    const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`;
    if (dayMap.has(key)) dayMap.set(key, (dayMap.get(key) || 0) + 1);
  }
  let weekTotal = 0;
  for (const d of weeklyBars) {
    d.count = dayMap.get(d.key) || 0;
    weekTotal += d.count;
  }

  const { chartW, chartH, padL, padR, padT, padB } = SCORE_CHART_GEOMETRY;
  const plotW = chartW - padL - padR;
  const plotH = chartH - padT - padB;
  const baseY = chartH - padB;

  const recent = [...scoredAttempts].slice(0, 8).reverse();
  const scorePoints: ScorePointItem[] = recent.map((a, idx) => {
    const score = Math.max(0, Math.min(10, Number(a.score || 0)));
    const x =
      recent.length > 1
        ? padL + (idx + 0.5) * (plotW / recent.length)
        : padL + plotW / 2;
    const y = baseY - (score / 10) * plotH;
    return {
      idx,
      x,
      y,
      title: String(a.title || `Bài ${idx + 1}`),
      shortLabel: String(a.title || `Bài ${idx + 1}`).slice(0, 12),
      score,
      correctCount: Number(a.correctCount || 0),
      totalQuestions: Number(a.totalQuestions || 0),
      attemptNumber: Number(a.attemptNumber || 1),
    };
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

  return {
    openTasks,
    upcomingTasks,
    scoredAttempts,
    passCount,
    passRatePct,
    highestScore,
    accuracyPct,
    totalCorrect,
    totalQs,
    practiceCount,
    mockCount,
    weeklyBars,
    weekTotal,
    scorePoints,
    splinePath,
    areaPath,
    plotW,
    plotH,
    baseY,
  };
}
