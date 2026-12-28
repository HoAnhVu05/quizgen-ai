export interface DashboardChartsData {
  range: string;
  department: string;
  departmentsList: string[];
  dailySeries: Array<{
    date: string;
    label: string;
    totalActions: number;
    aiTokens: number;
    aiJobs: number;
    questions: number;
    exams: number;
    documents: number;
    revenueVnd: number;
  }>;
  funnel: Array<{ stage: string; count: number; unit: string }>;
  heatmap: {
    timezone?: string;
    days: string[];
    matrix: number[][];
    totalCount?: number;
    peakDay: string;
    peakHour: number;
    peakActivityCount: number;
    monthly?: {
      year: number;
      month: number;
      daysInMonth: number;
      firstWeekday: number;
      days: Array<{
        day: number;
        date: string;
        label: string;
        weekday: number;
        weekdayLabel: string;
        count: number;
      }>;
      totalCount: number;
      peakDateLabel: string;
      peakCount: number;
    };
    yearly?: {
      year: number;
      availableYears: number[];
      months: Array<{
        month: number;
        label: string;
        daysInMonth: number;
        total: number;
        days: number[];
      }>;
      totalCount: number;
      peakDateLabel: string;
      peakCount: number;
    };
  };
  topUsers: Array<{
    userId: string;
    email: string;
    fullName: string;
    department: string;
    role?: string;
    planTier: string;
    avatarUrl?: string | null;
    documents: number;
    questions: number;
    exams: number;
    aiJobs?: number;
    aiTokens: number;
    sessions?: number;
    score: number;
  }>;
  topTextbooks?: Array<{
    id: string;
    name: string;
    pages: number;
    chapters: number;
    usage: number;
    questionsCount?: number;
    aiJobsCount?: number;
    retrievalsCount?: number;
    avgConfidence?: number | null;
    status: string;
  }>;
  departmentBreakdown?: Array<{
    department: string;
    users: number;
    documents: number;
    questions?: number;
    exams: number;
    plans?: Record<string, number>;
  }>;
  planBreakdown?: Record<string, number>;
  planConcentrations?: Array<{
    tier: string;
    total: number;
    percent: number;
    topDepartment: string;
    topDepartmentCount: number;
    byDepartment: Array<{ department: string; count: number }>;
  }>;
  bloomCounts: Record<string, number>;
  questionTypes: Record<string, number>;
  interactionSummary: Record<string, number>;
  recentAuditChanges: Array<{
    id: string;
    timestamp: string;
    actor: string;
    action: string;
    detail: string;
    severity: string;
  }>;
}

export interface AdminExecutiveChartsProps {
  chartsData: DashboardChartsData | null;
  onInspectUserEmailOrId?: (userIdOrEmail: string) => void;
  onNavigateTab?: (tab: string) => void;
  onChangeHeatPeriod?: (year: number, month: number) => void;
}

export const PLAN_LABELS: Record<string, string> = {
  FREE: 'FREE',
  PRO_MONTH: 'PRO Tháng',
  PRO_YEAR: 'PRO Năm',
  ENTERPRISE: 'Enterprise',
};

export const PLAN_COLORS: Record<string, string> = {
  FREE: '#94a3b8',
  PRO_MONTH: '#008689',
  PRO_YEAR: '#f59e0b',
  ENTERPRISE: '#6366f1',
};

export const RANGE_LABELS: Record<string, string> = {
  '7d': '7 ngày gần đây',
  '30d': '30 ngày gần đây',
  '12m': '12 tháng gần đây',
  all: 'toàn thời gian',
};

export function getHeatColorClass(val: number, maxVal: number): string {
  if (val <= 0 || maxVal <= 0) return 'bg-slate-100';
  const intensity = Math.ceil((val / maxVal) * 4);
  if (intensity <= 1) return 'bg-teal-100';
  if (intensity === 2) return 'bg-teal-300';
  if (intensity === 3) return 'bg-[#008689]';
  return 'bg-teal-900';
}
