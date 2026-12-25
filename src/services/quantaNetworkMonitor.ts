/**
 * Quanta Network & DOM Watcher
 * - Sử dụng MutationObserver để phát hiện DOM mới ngay lập tức (0ms) thay vì delay mù.
 * - Theo dõi `navigator.onLine` + `apiClient.getPendingRequestCount()` để chạy thoải mái khi tác vụ dài còn tiến triển,
 *   chỉ kết thúc khi đạt mục tiêu, bị đứng hình thực sự (stallTimeoutMs), hoặc phát sinh lỗi (abortOnIncident).
 */

import apiClient from './apiClient';
import { IncidentSource, quantaRecoveryBus } from './quantaRecoveryBus';

export interface SmartWaitOptions {
  /** 0 = chạy không giới hạn tổng thời gian miễn DOM/API vẫn đang tiến triển */
  timeoutMs?: number;
  maxHardTimeoutMs?: number;
  slowThresholdMs?: number;
  /** Ngưỡng coi là treo thực sự khi không có request đang chạy và DOM không thay đổi */
  stallTimeoutMs?: number;
  abortOnIncident?: boolean;
  abortIncidentSources?: IncidentSource[];
  /** Hàm kiểm tra tác vụ nền còn đang hoạt động (vd AI đang sinh đề) để không bị stall timeout */
  isActiveWork?: () => boolean;
  shouldAbort?: () => string | null;
  label?: string;
  onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
}

export class QuantaNetworkMonitor {
  /**
   * Chờ một điều kiện DOM trả về HTMLElement khác null bằng MutationObserver + cảm biến tiến độ & sự cố
   */
  public static waitForCondition(
    resolver: () => HTMLElement | null,
    options: SmartWaitOptions = {}
  ): Promise<{ element: HTMLElement | null; reason?: string; incidentTriggered?: boolean }> {
    const rawTimeout = options.timeoutMs;
    const isUncapped = rawTimeout === 0;
    const timeoutMs = isUncapped ? 0 : (rawTimeout ?? 8000);
    const maxHardTimeoutMs = options.maxHardTimeoutMs ?? 180000;
    const stallTimeoutMs = options.stallTimeoutMs ?? (isUncapped ? 90000 : timeoutMs);
    const slowThresholdMs = options.slowThresholdMs ?? 2000;
    const abortOnIncident = options.abortOnIncident ?? isUncapped;
    const allowedIncidentSources: IncidentSource[] = options.abortIncidentSources ?? [
      'textbook_upload',
      'exam_generation',
      'virtual_hands',
      'wait_for',
    ];
    const label = options.label || 'phần tử giao diện';

    const immediate = resolver();
    if (immediate) {
      return Promise.resolve({ element: immediate });
    }

    return new Promise((resolve) => {
      const startTime = Date.now();
      let lastActivityAt = startTime;
      let offlineSince: number | null = null;
      let settled = false;
      let lastReportedBucket = -1;

      let observer: MutationObserver | undefined;
      let pollTimer: any;
      let timeoutTimer: any;
      let unsubIncident: (() => void) | undefined;

      const finish = (el: HTMLElement | null, reason?: string, incidentTriggered = false) => {
        if (settled) return;
        settled = true;
        if (observer) observer.disconnect();
        if (pollTimer) clearInterval(pollTimer);
        if (timeoutTimer) clearTimeout(timeoutTimer);
        if (unsubIncident) unsubIncident();
        if (typeof window !== 'undefined') {
          window.removeEventListener('quanta:abort-workflow', handleAbort);
        }
        resolve({ element: el, reason, incidentTriggered });
      };

      const handleAbort = () => {
        finish(null, `Đã dừng tác vụ chờ "${label}" theo yêu cầu.`);
      };

      if (typeof window !== 'undefined') {
        window.addEventListener('quanta:abort-workflow', handleAbort);
      }

      if (abortOnIncident) {
        unsubIncident = quantaRecoveryBus.subscribeIncident((inc) => {
          if (settled) return;
          if (allowedIncidentSources.includes(inc.source)) {
            finish(null, `Phát hiện lỗi hệ thống khi đang chờ ${label}: ${inc.errorMessage}`, true);
          }
        });
      }

      const checkNow = (hadDomMutation = false) => {
        if (settled) return;
        if (quantaRecoveryBus.isAborted()) {
          handleAbort();
          return;
        }
        const customAbort = options.shouldAbort?.();
        if (customAbort) {
          finish(null, customAbort, false);
          return;
        }
        const found = resolver();
        if (found) {
          finish(found);
          return;
        }

        const now = Date.now();
        const isOnline = typeof navigator === 'undefined' ? true : navigator.onLine !== false;
        const pendingCount = apiClient.getPendingRequestCount();

        if (!isOnline) {
          if (offlineSince === null) offlineSince = now;
        } else {
          offlineSince = null;
        }

        if (hadDomMutation || pendingCount > 0 || options.isActiveWork?.()) {
          lastActivityAt = now;
        }

        const elapsed = now - startTime;
        const idleElapsed = now - lastActivityAt;

        if (offlineSince !== null && now - offlineSince >= 45000) {
          finish(null, `Mất kết nối mạng quá 45s khi đang chờ tải ${label}.`);
          return;
        }

        if (isUncapped && (idleElapsed >= stallTimeoutMs || elapsed >= maxHardTimeoutMs)) {
          finish(
            null,
            elapsed >= maxHardTimeoutMs
              ? `Tác vụ chờ "${label}" vượt quá giới hạn an toàn ${Math.round(maxHardTimeoutMs / 1000)}s.`
              : `Quá trình xử lý "${label}" có dấu hiệu đứng hình (không có phản hồi mới sau ${Math.round(
                  stallTimeoutMs / 1000
                )}s).`
          );
          return;
        }

        if (elapsed >= slowThresholdMs) {
          const sec = Math.floor(elapsed / 1000);
          const bucket = Math.floor(sec / 2);
          if (bucket !== lastReportedBucket) {
            lastReportedBucket = bucket;
            if (!isOnline) {
              options.onStatus?.(
                `📡 Mất kết nối mạng — đang chờ kết nối lại để tìm ${label} (${sec}s)...`,
                'offline'
              );
            } else if (pendingCount > 0) {
              options.onStatus?.(
                `⏳ Máy chủ vẫn đang xử lý ${label} (${sec}s)...`,
                'slow'
              );
            } else {
              options.onStatus?.(
                `⏳ Giao diện đang cập nhật ${label} (${sec}s)...`,
                'slow'
              );
            }
          }
        }
      };

      const isQuantaOverlayMutation = (target: Node | null): boolean => {
        const el = target instanceof HTMLElement ? target : target?.parentElement;
        if (!el) return false;
        return Boolean(
          el.closest(
            '[data-quanta-copilot-panel="true"], .quanta-hud-banner, [data-quanta-spotlight-ring="true"], [data-quanta-spotlight-pill="true"]'
          )
        );
      };

      observer =
        typeof MutationObserver !== 'undefined' && typeof document !== 'undefined' && document.body
          ? new MutationObserver((mutations) => {
              const hasRelevant = mutations.some((m) => !isQuantaOverlayMutation(m.target));
              checkNow(hasRelevant);
            })
          : undefined;

      if (observer && document.body) {
        observer.observe(document.body, {
          childList: true,
          subtree: true,
          attributes: true,
          attributeFilter: ['class', 'style', 'data-group-id', 'data-post-id', 'disabled', 'aria-valuenow'],
        });
      }

      pollTimer = setInterval(() => checkNow(false), 180);

      if (!isUncapped && timeoutMs > 0) {
        timeoutTimer = setTimeout(() => {
          const isOnline = typeof navigator === 'undefined' ? true : navigator.onLine !== false;
          const pendingCount = apiClient.getPendingRequestCount();
          let reason = `Không tìm thấy "${label}" trên màn hình sau ${Math.round(timeoutMs / 1000)}s.`;
          if (!isOnline) {
            reason = `Mất kết nối mạng khi đang chờ tải ${label}.`;
          } else if (pendingCount > 0) {
            reason = `Mạng hoặc máy chủ phản hồi quá chậm (> ${Math.round(timeoutMs / 1000)}s) nên chưa tải xong ${label}.`;
          }
          finish(null, reason);
        }, timeoutMs);
      }
    });
  }
}
