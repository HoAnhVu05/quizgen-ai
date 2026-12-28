export const ACTIVE_DOMAIN_OPTIONS: { value: string; label: string }[] = [
  { value: 'docs_generate', label: 'Giáo trình & Sinh đề' },
  { value: 'review_bank_export', label: 'Review & Ngân hàng đề' },
  { value: 'qgroup', label: 'Hội nhóm Q-Group' },
  { value: 'forum', label: 'Diễn đàn học thuật' },
  { value: 'study_groups', label: 'Lớp học tập SV' },
  { value: 'billing_support', label: 'Gói cước & Hỗ trợ' },
  { value: 'general', label: 'Chung & Điều hướng' },
];

export const DOMAIN_LABELS_VI: Record<string, string> = {
  docs_generate: 'Giáo trình & Sinh đề',
  review_bank_export: 'Review & Ngân hàng đề',
  qgroup: 'Hội nhóm Q-Group',
  forum: 'Diễn đàn học thuật',
  study_groups: 'Lớp học tập SV',
  billing_support: 'Gói cước & Hỗ trợ',
  general: 'Chung & Điều hướng',
  qgroup_forum: 'Hội nhóm & Diễn đàn',
  general_admin: 'Chung & Điều hướng',
};

export const RESOLUTION_STATUS_VI: Record<string, string> = {
  OPEN: 'Chờ xử lý',
  FROZEN_GATE: 'Đã đưa vào bộ kiểm thử',
  FIXED: 'Đã khắc phục',
  IGNORED: 'Bỏ qua',
};

export const VERDICT_LABELS_VI: Record<string, string> = {
  PASS: 'Đạt',
  SUSPECT: 'Nghi ngờ',
  FAIL: 'Lỗi',
};

export const FAIL_CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: 'frontend_incident', label: 'Sự cố thao tác giao diện' },
  { value: 'tool_error', label: 'Lỗi công cụ / Dữ liệu' },
  { value: 'user_rejected', label: 'Người dùng phản hồi chưa đạt' },
  { value: 'routing_miss', label: 'Định tuyến sai miền / lặp công cụ' },
  { value: 'verifier_sanitized', label: 'Bộ kiểm duyệt chặn nội dung' },
  { value: 'empty_tool_miss', label: 'Bỏ qua công cụ tra cứu' },
  { value: 'ui_lookup_miss', label: 'Không tìm thấy phần tử UI' },
  { value: 'quota_429', label: 'Chạm giới hạn Quota AI (429)' },
];

export const ROUTER_MODE_VI: Record<string, string> = {
  onnx_v3: 'Định tuyến ngữ nghĩa',
  onnx_router_int8: 'Định tuyến ngữ nghĩa',
  semantic_e5: 'Định tuyến ngữ nghĩa',
  lexical_fallback: 'Dự phòng từ khóa',
  fallback_all: 'Tải toàn bộ công cụ',
  casual_bypass: 'Hội thoại xã giao',
  lexical_backfill: 'Lịch sử cũ',
};

export const GATE_STATUS_VI: Record<string, string> = {
  BASELINE: 'Bản nền',
  PASSED: 'Đạt chuẩn',
  PASSED_WITH_STALE: 'Đạt kiểm tra nhanh',
  BLOCKED: 'Bị chặn',
};

export const METRIC_LABELS_VI: Record<string, string> = {
  overallPassRatePct: 'Tỉ lệ đạt toàn bài (%)',
  routerModeAccPct: 'Độ chính xác Router (%)',
  postEscalationToolRecallPct: 'Độ phủ công cụ (%)',
  actionMisclassifiedPct: 'Nhầm lẫn hành động (%)',
  avgRoutedToolCount: 'Số công cụ TB/lượt',
  toolCount: 'Tổng số công cụ',
  avgRoutedSystemPromptChars: 'Prompt TB/lượt (ký tự)',
  baseSystemPromptChars: 'Prompt gốc (ký tự)',
  toolSchemaReductionPct: 'Giảm schema công cụ (%)',
  ragHybridR5Pct: 'Độ phủ RAG Recall@5 (%)',
  ragCrossLingualR5Pct: 'RAG xuyên ngữ R@5 (%)',
  latencyP50Ms: 'Độ trễ P50 (ms)',
  latencyP95Ms: 'Độ trễ P95 (ms)',
  ramPeak300ChunksMb: 'Đỉnh RAM (MB)',
  uiMapZones: 'Số vùng UI',
  uiMapElements: 'Số phần tử UI',
  a1VerifiedElements: 'Phần tử A1 xác nhận',
  contractTestsPassed: 'Bài kiểm thử hợp đồng đạt',
  frozenCasesCount: 'Số ca đóng băng',
  frozenCasesPassed: 'Số ca đóng băng đạt',
  onnxTrainingRows: 'Số mẫu huấn luyện Router',
  dotTestsPassed: 'Bài kiểm thử đợt đạt',
};

export function formatDomainLabel(domain: string): string {
  return DOMAIN_LABELS_VI[domain] || 'Chung & Điều hướng';
}

export function formatRouterMode(mode: string): string {
  if (ROUTER_MODE_VI[mode]) return ROUTER_MODE_VI[mode];
  const low = (mode || '').toLowerCase();
  if (low.includes('onnx') || low.includes('semantic') || low.includes('e5')) return 'Định tuyến ngữ nghĩa';
  if (low.includes('lexical')) return 'Dự phòng từ khóa';
  if (low.includes('fallback')) return 'Tải toàn bộ công cụ';
  if (low.includes('casual')) return 'Hội thoại xã giao';
  return 'Định tuyến khác';
}

export function formatCompactTokens(tokens?: number): string {
  const n = Number(tokens || 0);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(Math.round(n));
}

export function formatLatencySec(ms?: number): string {
  const n = Number(ms || 0);
  if (n <= 0) return '0s';
  if (n < 1000) return `${Math.round(n)} ms`;
  return `${(n / 1000).toFixed(2)}s`;
}

export function formatReleaseDate(iso?: string): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

export function getVerdictBadgeClass(verdict: string): string {
  if (verdict === 'PASS') return 'bg-teal-50 text-[#008689] border-teal-200';
  if (verdict === 'SUSPECT') return 'bg-amber-50 text-amber-700 border-amber-200';
  return 'bg-rose-50 text-rose-700 border-rose-200';
}

export function getResolutionBadgeClass(status: string): string {
  if (status === 'FIXED') return 'bg-teal-50 text-[#008689] border-teal-200';
  if (status === 'FROZEN_GATE') return 'bg-amber-50 text-amber-700 border-amber-200';
  if (status === 'IGNORED') return 'bg-slate-100 text-slate-500 border-slate-200';
  return 'bg-rose-50 text-rose-700 border-rose-200';
}
