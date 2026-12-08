/**
 * Quanta Semi-Supervised Recovery Bus ("Bán theo dõi & Thức giấc khi có sự cố")
 * - Không kiểm tra mù sau từng cú click gây tốn token/latency.
 * - Theo dõi phiên làm việc của Bàn tay ảo và các điểm lỗi API/DOM trọng yếu (tải/xử lý giáo trình, sinh đề).
 * - Khi có lỗi phát sinh: thu thập hiện trường (bước lỗi, các bước còn lại, lỗi DOM/API) và đánh thức Quanta xử lý.
 */

export type IncidentSource =
  | 'virtual_hands'
  | 'wait_for'
  | 'textbook_upload'
  | 'exam_generation'
  | 'api_error'
  | 'dom_error';

export interface QuantaIncidentReport {
  source: IncidentSource;
  operationLabel: string;
  errorMessage: string;
  screen?: string;
  failedStep?: string;
  remainingSteps?: string[];
  visibleErrors?: string[];
  httpStatus?: number;
  endpoint?: string;
  originalGoal?: string;
  recoverable?: boolean;
  timestamp?: number;
}

export interface ProactiveHelpNudge {
  source: 'api_error' | 'ui_toast';
  title: string;
  detail: string;
  endpoint?: string;
  httpStatus?: number;
  timestamp: number;
}

type IncidentListener = (incident: QuantaIncidentReport) => void;

const MAX_AUTO_RECOVERY_PER_TASK = 2;
const DEDUP_WINDOW_MS = 6000;
const NUDGE_COOLDOWN_MS = 45000;

export function collectVisibleErrorSignals(): string[] {
  if (typeof document === 'undefined') return [];
  const selectors = [
    '[role="alert"]',
    '[aria-live="assertive"]',
    '[data-toast-type="error"]',
    '.toast-error',
    '.text-red-500',
    '.text-rose-500',
    '.text-red-600',
    '.text-rose-600',
  ];
  const found: string[] = [];
  const seen = new Set<string>();

  for (const sel of selectors) {
    let nodes: NodeListOf<HTMLElement>;
    try {
      nodes = document.querySelectorAll<HTMLElement>(sel);
    } catch {
      continue;
    }
    for (let i = 0; i < nodes.length; i++) {
      const el = nodes[i];
      if (!el || el.closest('[data-quanta-copilot-panel="true"]') || el.closest('[data-quanta-workflow-card="true"]')) {
        continue;
      }
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      const text = (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
      if (text.length < 4 || text.length > 260) continue;
      if (sel.includes('text-red') || sel.includes('text-rose')) {
        // Chỉ lấy thông báo lỗi thực sự, tránh label bắt buộc dấu '*' hoặc nút Xóa màu đỏ
        if (
          !/^(lỗi|không thể|thất bại|vui lòng|quá hạn|hết|thiếu|sai|error|failed|cannot|invalid)/i.test(text) &&
          !el.closest('[role="alert"]')
        ) {
          continue;
        }
      }
      if (!seen.has(text)) {
        seen.add(text);
        found.push(text);
        if (found.length >= 5) return found;
      }
    }
  }
  return found;
}

export function classifyEndpointIncidentSource(endpoint: string, method: string = 'GET'): IncidentSource | null {
  const clean = (endpoint || '').toLowerCase().split('?')[0];
  const m = (method || 'GET').toUpperCase();
  if (
    !clean ||
    clean.includes('/ai/chat') ||
    clean.includes('/auth/') ||
    clean.includes('/health') ||
    clean.includes('/notifications') ||
    clean.includes('/workspace/sync')
  ) {
    return null;
  }
  if (
    !/\/documents\/(?:qgroups|friends|forum|support|billing|admin|notifications)\b/.test(clean) &&
    (/\/documents\/.*(upload|process|ocr|extract|parse)/.test(clean) ||
      (m !== 'GET' && /\/documents\/documents(\/|$)|^\/(?:api\/v1\/)?documents\/?$/.test(clean)))
  ) {
    return 'textbook_upload';
  }
  if (m !== 'GET' && /\/ai\/generate|\/exams\/.*(generate|export|publish)/.test(clean)) {
    return 'exam_generation';
  }
  if (m === 'GET') {
    return null;
  }
  return 'api_error';
}

export function buildRecoveryWakePrompt(
  incident: QuantaIncidentReport,
  attempt: number
): string {
  const lines: string[] = [
    `[QUANTA_INCIDENT_RECOVERY] (Lần thức giấc #${attempt})`,
    `• Nguồn phát hiện sự cố: ${incident.source}`,
    `• Tác vụ đang chạy: ${incident.operationLabel}`,
  ];
  if (incident.originalGoal) {
    lines.push(`• Mục tiêu ban đầu của giảng viên: ${incident.originalGoal}`);
  }
  if (incident.screen) {
    lines.push(`• Màn hình lúc gặp sự cố: ${incident.screen}`);
  }
  if (incident.failedStep) {
    lines.push(`• Bước bị dừng/lỗi: ${incident.failedStep}`);
  }
  if (incident.httpStatus || incident.endpoint) {
    lines.push(`• Chi tiết API: HTTP ${incident.httpStatus || 'NetworkError'} @ ${incident.endpoint || 'N/A'}`);
  }
  lines.push(`• Lý do lỗi: ${incident.errorMessage}`);
  if (incident.visibleErrors && incident.visibleErrors.length > 0) {
    lines.push(`• Thông báo lỗi hiển thị trên DOM: ${incident.visibleErrors.join(' | ')}`);
  }
  if (incident.remainingSteps && incident.remainingSteps.length > 0) {
    lines.push(`• Các bước còn lại chưa chạy: ${incident.remainingSteps.join(' -> ')}`);
  }
  lines.push(
    '• Yêu cầu cho Quanta: Hãy kiểm tra hiện trường/dữ liệu thực tế ngay; nếu có đường vòng/modal đúng hãy điều khiển `execute_virtual_hands` để xử lý và đi tiếp, còn nếu do thiếu dữ liệu/hết hạn mức/lỗi tệp hãy báo rõ nguyên nhân và hướng xử lý cho giảng viên.'
  );
  return lines.join('\n');
}

class QuantaRecoveryBus {
  private activeTask: { id: string; goal: string; startedAt: number } | null = null;
  private lastTaskEndedAt = 0;
  private lastTaskGoal = '';
  private recoveryAttempts = 0;
  private lastDedupKey = '';
  private lastDedupAt = 0;
  private lastNudgeKey = '';
  private lastNudgeAt = 0;
  private latestIncident: QuantaIncidentReport | null = null;
  private listeners = new Set<IncidentListener>();
  private aborted = false;

  public notifyProactiveNudge(raw: {
    source: 'api_error' | 'ui_toast';
    title: string;
    detail: string;
    endpoint?: string;
    httpStatus?: number;
  }): void {
    if (this.activeTask || typeof window === 'undefined') return;
    const cleanTitle = (raw.title || 'Sự cố thao tác').replace(/\s+/g, ' ').trim();
    const cleanDetail = (raw.detail || '').replace(/\s+/g, ' ').trim();
    const key = `${raw.source}:${raw.httpStatus || ''}:${raw.endpoint || ''}:${cleanTitle}:${cleanDetail.slice(0, 60)}`;
    const now = Date.now();
    if (key === this.lastNudgeKey && now - this.lastNudgeAt < NUDGE_COOLDOWN_MS) {
      return;
    }
    this.lastNudgeKey = key;
    this.lastNudgeAt = now;

    const nudge: ProactiveHelpNudge = {
      source: raw.source,
      title: cleanTitle,
      detail: cleanDetail,
      endpoint: raw.endpoint,
      httpStatus: raw.httpStatus,
      timestamp: now,
    };
    window.dispatchEvent(new CustomEvent('quanta:proactive-help-nudge', { detail: nudge }));
  }

  public beginTask(goal: string): string {
    const id = `qtask-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    this.activeTask = { id, goal, startedAt: Date.now() };
    this.aborted = false;
    return id;
  }

  public endTask(taskId?: string): void {
    if (!this.activeTask) return;
    if (taskId && this.activeTask.id !== taskId) return;
    this.lastTaskGoal = this.activeTask.goal;
    this.lastTaskEndedAt = Date.now();
    this.activeTask = null;
  }

  public requestAbort(): void {
    this.aborted = true;
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quanta:abort-workflow'));
    }
  }

  public isAborted(): boolean {
    return this.aborted;
  }

  public clearAbort(): void {
    this.aborted = false;
  }

  public isSupervising(): boolean {
    if (this.activeTask) return true;
    // Giữ vùng theo dõi hậu thao tác (ví dụ sau click Sinh đề / Tải giáo trình mất vài phút)
    return this.lastTaskEndedAt > 0 && Date.now() - this.lastTaskEndedAt < 10 * 60 * 1000;
  }

  public getCurrentGoal(): string {
    return this.activeTask?.goal || this.lastTaskGoal || '';
  }

  public resetRecoveryAttempts(): void {
    this.recoveryAttempts = 0;
    this.latestIncident = null;
    this.aborted = false;
  }

  public getLatestIncident(): QuantaIncidentReport | null {
    return this.latestIncident;
  }

  public subscribeIncident(listener: IncidentListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  public reportIncident(raw: QuantaIncidentReport): void {
    const visibleErrors =
      raw.visibleErrors && raw.visibleErrors.length > 0 ? raw.visibleErrors : collectVisibleErrorSignals();
    const incident: QuantaIncidentReport = {
      ...raw,
      originalGoal: raw.originalGoal || this.getCurrentGoal() || undefined,
      visibleErrors,
      timestamp: raw.timestamp || Date.now(),
    };
    this.latestIncident = incident;

    // 1. Đánh thức ngay các waiter (MutationObserver / waitForTarget) đang chờ trên UI
    this.listeners.forEach((cb) => {
      try {
        cb(incident);
      } catch {}
    });

    // 2. Quyết định có đánh thức Quanta AI lên phân tích & chỉ đường không:
    // CHỈ tự động mở & chạy recovery khi đang có activeTask của chính Quanta (hoặc direct driver failure),
    // KHÔNG tự mở Quanta / chạy lại quy trình khi người dùng tự thao tác tay ở màn khác.
    const isDirectDriverFailure = incident.source === 'virtual_hands' || incident.source === 'wait_for';
    const isCriticalDomainError =
      incident.source === 'textbook_upload' || incident.source === 'exam_generation';

    if (!this.activeTask && !isDirectDriverFailure) {
      if (isCriticalDomainError) {
        this.notifyProactiveNudge({
          source: 'api_error',
          title: incident.operationLabel || 'Thao tác gặp sự cố',
          detail: incident.errorMessage,
          endpoint: incident.endpoint,
          httpStatus: incident.httpStatus,
        });
      }
      return;
    }

    if (!isDirectDriverFailure && !isCriticalDomainError && incident.source === 'api_error') {
      return;
    }

    const dedupKey = `${incident.source}:${incident.endpoint || ''}:${incident.failedStep || ''}:${incident.errorMessage.slice(0, 90)}`;
    const now = Date.now();
    if (dedupKey === this.lastDedupKey && now - this.lastDedupAt < DEDUP_WINDOW_MS) {
      return;
    }
    this.lastDedupKey = dedupKey;
    this.lastDedupAt = now;

    if (this.recoveryAttempts >= MAX_AUTO_RECOVERY_PER_TASK) {
      return;
    }
    this.recoveryAttempts += 1;

    if (typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent('quanta:recovery-wake', {
          detail: {
            incident,
            attempt: this.recoveryAttempts,
            autoOpenCopilot: isDirectDriverFailure || isCriticalDomainError,
          },
        })
      );
    }
  }
}

export const quantaRecoveryBus = new QuantaRecoveryBus();
