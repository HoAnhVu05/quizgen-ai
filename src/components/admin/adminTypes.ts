export interface MicroserviceStatus {
  name: string;
  port: number;
  role: string;
  technology: string;
  status: 'healthy' | 'checking' | 'down';
  latencyMs?: number;
  details?: string;
}

export interface VmHardwareMetricPoint {
  ts: number;
  timeLabel: string;
  cpuPercent: number;
  memoryPercent: number;
  diskPercent: number;
}

export interface VmCoreInfraStatus {
  postgres: { ok: boolean; latencyMs: number };
  redis: { ok: boolean; latencyMs: number };
  r2Storage: { configured: boolean; bucketName: string };
  latestBackup: { exists: boolean; fileName: string; updatedAt: string; sizeMb: number };
}

export interface VmHardwareMetrics {
  hostname: string;
  platform: string;
  architecture: string;
  cpuCores: number;
  cpuPercent: number;
  loadAvg: number[];
  memory: {
    totalMb: number;
    usedMb: number;
    availableMb: number;
    percent: number;
    swapTotalMb?: number;
    swapUsedMb?: number;
  };
  disk: {
    mountPath: string;
    totalGb: number;
    usedGb: number;
    freeGb: number;
    percent: number;
  };
  uptimeSeconds: number;
  uptimeFormatted: string;
  history: VmHardwareMetricPoint[];
  coreInfra?: VmCoreInfraStatus;
  collectedAt: string;
}

export interface RealOverviewKPIs {
  totalUsers: number;
  activeUsers: number;
  lockedUsers: number;
  deletedUsers?: number;
  adminsCount: number;
  hodCount: number;
  lecturerCount: number;
  totalDocuments: number;
  totalQuestionBank: number;
  totalApprovedExams: number;
  totalAudits: number;
  criticalAlerts: number;
  warningAlerts: number;
  tokenUsagePercent?: number;
  systemUptime?: string;
}

export interface AdminExamItem {
  examId: string;
  title?: string;
  courseName: string;
  faculty?: string;
  university?: string;
  userId?: string;
  lecturer: string;
  durationMinutes: number;
  questionCount?: number;
  variantsCount: number;
  examCodes?: string[];
  format?: string;
  approvedBy: string;
  status: string;
  createdAt: string;
}

export interface ExamComplianceData {
  institution: string;
  academicYear: string;
  complianceScore: string;
  totalExamsAudited: number;
  totalQuestionsAudited: number;
  bloomDistribution: {
    remember: number;
    understand: number;
    apply: number;
    analyze: number;
  };
  recentApprovals: AdminExamItem[];
}

export interface PlanItem {
  id: string;
  name: string;
  code: string;
  price_vnd: number;
  duration_days: number;
  max_documents: number;
  max_questions_month: number;
  max_exams_month: number;
  max_upload_mb?: number;
  upload_burst_2m?: number;
  upload_hourly?: number;
  token_limit?: number;
  allow_qti_export: boolean;
  allow_full_bloom: boolean;
  features: string[];
  is_popular: boolean;
  is_active: boolean;
  subscriber_count?: number;
}

export interface OrderItem {
  id: string;
  order_code: string;
  user_id: string;
  user_email: string;
  user_name: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  amount_vnd: number;
  payment_method: string;
  status: 'PENDING' | 'COMPLETED' | 'FAILED' | 'EXPIRED' | 'CANCELLED';
  qr_url?: string;
  transfer_content?: string;
  bank_name?: string;
  bank_account?: string;
  bank_account_name?: string;
  paid_at?: string;
  bank_reference?: string;
  cancel_reason?: string;
  created_at: string;
  expires_at: string;
}

export interface PaymentOverviewData {
  kpis: {
    totalRevenueVnd: number;
    totalOrders: number;
    completedOrders: number;
    pendingOrders: number;
    expiredOrders?: number;
    cancelledOrders?: number;
    activeSubscribers: number;
  };
  plans: PlanItem[];
  orders: OrderItem[];
  settlement_bank?: {
    bank_code?: string;
    bank_name?: string;
    account_number?: string;
    account_name?: string;
  } | null;
}

export interface RevenueBreakdownData {
  totalRevenueVnd: number;
  totalCompletedOrders: number;
  totalExpiredOrders: number;
  totalPendingOrders: number;
  totalCancelledOrders?: number;
  averageOrderValueVnd: number;
  byPlan: Array<{
    planCode: string;
    planName: string;
    orderCount: number;
    subtotalVnd: number;
  }>;
  dailyTrends: Array<{
    date: string;
    orders: number;
    revenueVnd: number;
  }>;
}
