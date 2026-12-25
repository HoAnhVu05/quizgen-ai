export interface ObservatoryOverviewData {
  windowDays: number;
  kpis: {
    totalTurns: number;
    passCount: number;
    suspectCount: number;
    failCount: number;
    passRatePct: number;
    incidentCount: number;
    dislikeCount: number;
    openIssuesCount: number;
    frozenCasesCount: number;
    avgLatencyMs: number;
    p95LatencyMs: number;
    avgPromptTokens: number;
  };
  dailyTrend: {
    date: string;
    total: number;
    pass: number;
    suspect: number;
    fail: number;
    passRatePct: number;
  }[];
  failureBreakdown: {
    category: string;
    label: string;
    count: number;
  }[];
  domainBreakdown: {
    domain: string;
    label: string;
    total: number;
    pass: number;
    fail: number;
    passRatePct: number | null;
  }[];
}

export interface QuantaTraceItem {
  id: string;
  userId: string;
  userEmail: string;
  screen: string;
  userQuery: string;
  assistantReply: string;
  routeMode: string;
  domains: string[];
  toolCount: number;
  calledTools: { name: string; ok: boolean; errorCode?: string; latencyMs?: number }[];
  toolErrors: string[];
  actionTypes: string[];
  latencyMs: number;
  promptTokens: number;
  completionTokens: number;
  modelName: string;
  verifierFlags: string[];
  incidentTriggered: boolean;
  autoScore: number;
  verdict: 'PASS' | 'SUSPECT' | 'FAIL' | string;
  failCategory: string;
  failCategoryLabel: string;
  diagnosisNote: string;
  userFeedback: string;
  feedbackReason: string;
  resolutionStatus: 'OPEN' | 'FROZEN_GATE' | 'FIXED' | 'IGNORED' | string;
  frozenInGate: boolean;
  fixedVersion: string;
  createdAt: string;
}

export interface ReleaseGateData {
  gateVersion: string;
  executedAt?: string;
  overallStatus: 'PASSED' | 'PASSED_WITH_STALE' | 'BLOCKED' | string;
  executedChecksCount?: number;
  staleChecksCount?: number;
  thresholds: Record<string, number>;
  checks: {
    id: string;
    name: string;
    status: string;
    value: string;
    target: string;
    staleReason?: string;
  }[];
  frozenCasesCount: number;
}

export interface EvolutionReleaseItem {
  id: string;
  version: string;
  title: string;
  summary: string;
  commitRef: string;
  jiraRefs: string[];
  metrics: Record<string, number>;
  fixedIssues: string[];
  gateStatus: string;
  createdAt: string;
}
