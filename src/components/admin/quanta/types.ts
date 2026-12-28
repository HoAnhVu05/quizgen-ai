export interface ObservatoryEngineHealth {
  version: string;
  toolsCount: number;
  uiZonesCount: number;
  uiElementsCount: number;
  defaultModel: string;
  fallbackModelsCount: number;
  activeEpisodesCount: number;
  episodeTotalReuses: number;
  userMemoryProfilesCount: number;
  userMemoryInteractions: number;
}

export interface ObservatoryModelBreakdownItem {
  model: string;
  turns: number;
  passCount: number;
  passRatePct: number;
  avgLatencyMs: number;
  p95LatencyMs: number;
  totalTokens: number;
}

export interface ObservatoryRouterBreakdownItem {
  mode: string;
  label: string;
  count: number;
  pct: number;
  avgTools: number;
}

export interface ObservatoryToolHealthItem {
  tool: string;
  labelVi: string;
  calls: number;
  errors: number;
  successRatePct: number;
}

export interface ObservatoryOverviewData {
  windowDays: number;
  includeBackfill?: boolean;
  kpis: {
    totalTurns: number;
    liveTurnsCount?: number;
    backfillTurnsCount?: number;
    passCount: number;
    suspectCount: number;
    failCount: number;
    passRatePct: number;
    incidentCount: number;
    dislikeCount: number;
    userUpvoteCount?: number;
    userDownvoteCount?: number;
    quota429Count?: number;
    openIssuesCount: number;
    frozenCasesCount: number;
    avgLatencyMs: number;
    p50LatencyMs?: number;
    p95LatencyMs: number;
    avgPromptTokens: number;
    totalTokens?: number;
    fallbackAllCount?: number;
    fallbackAllRatePct?: number;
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
  engineHealth?: ObservatoryEngineHealth;
  modelBreakdown?: ObservatoryModelBreakdownItem[];
  routerBreakdown?: ObservatoryRouterBreakdownItem[];
  toolHealth?: ObservatoryToolHealthItem[];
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
  calledTools: { name: string; ok: boolean; errorCode?: string; latencyMs?: number; argsSig?: string }[];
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
    staleFromVersion?: string;
    lastExecutedAt?: string;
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

export interface QuantaEpisodicItem {
  id: string;
  traceId: string;
  userQuery: string;
  domains: string[];
  routeMode: string;
  calledTools: ({ name?: string; ok?: boolean } | string)[];
  planSummary: string;
  correctionNote: string;
  status: 'ACTIVE' | 'REVOKED' | string;
  source: 'auto_verified' | 'admin_fixed' | 'manual' | string;
  qualityScore: number;
  usageCount: number;
  createdAt: string;
  updatedAt: string;
}
