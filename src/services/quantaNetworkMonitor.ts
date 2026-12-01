/**
 * Quanta Network & DOM Watcher
 * - Sử dụng MutationObserver để phát hiện DOM mới ngay lập tức (0ms) thay vì delay mù.
 * - Theo dõi `navigator.onLine` + `apiClient.getPendingRequestCount()` để báo trạng thái mạng lag/tải dữ liệu
 *   theo thời gian thực lên Live Card, tuyệt đối không để màn hình đứng im mà AI cũng im lặng.
 */

import apiClient from './apiClient';

export interface SmartWaitOptions {
  timeoutMs?: number;
  slowThresholdMs?: number;
  label?: string;
  onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
}

export class QuantaNetworkMonitor {
  /**
   * Chờ một điều kiện DOM trả về HTMLElement khác null bằng MutationObserver + kiểm tra mạng lag định kỳ
   */
  public static waitForCondition(
    resolver: () => HTMLElement | null,
    options: SmartWaitOptions = {}
  ): Promise<{ element: HTMLElement | null; reason?: string }> {
    const timeoutMs = options.timeoutMs ?? 8000;
    const slowThresholdMs = options.slowThresholdMs ?? 2000;
    const label = options.label || 'phần tử giao diện';

    const immediate = resolver();
    if (immediate) {
      return Promise.resolve({ element: immediate });
    }

    return new Promise((resolve) => {
      const startTime = Date.now();
      let settled = false;
      let lastReportedBucket = -1;

      const cleanup = (observer?: MutationObserver, pollTimer?: any, timeoutTimer?: any) => {
        if (observer) observer.disconnect();
        if (pollTimer) clearInterval(pollTimer);
        if (timeoutTimer) clearTimeout(timeoutTimer);
      };

      const finish = (el: HTMLElement | null, reason?: string) => {
        if (settled) return;
        settled = true;
        cleanup(observer, pollTimer, timeoutTimer);
        resolve({ element: el, reason });
      };

      const checkNow = () => {
        if (settled) return;
        const found = resolver();
        if (found) {
          finish(found);
          return;
        }

        const elapsed = Date.now() - startTime;
        if (elapsed >= slowThresholdMs) {
          const sec = Math.floor(elapsed / 1000);
          const bucket = Math.floor(sec / 2);
          if (bucket !== lastReportedBucket) {
            lastReportedBucket = bucket;
            const isOnline = typeof navigator === 'undefined' ? true : navigator.onLine !== false;
            const pendingCount = apiClient.getPendingRequestCount();
            if (!isOnline) {
              options.onStatus?.(
                `📡 Mất kết nối mạng — đang chờ kết nối lại để tìm ${label} (${sec}s)...`,
                'offline'
              );
            } else if (pendingCount > 0) {
              options.onStatus?.(
                `⏳ Mạng/Server phản hồi chậm — đang chờ tải dữ liệu cho ${label} (${sec}s)...`,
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

      const observer =
        typeof MutationObserver !== 'undefined' && typeof document !== 'undefined' && document.body
          ? new MutationObserver(() => checkNow())
          : undefined;

      if (observer && document.body) {
        observer.observe(document.body, {
          childList: true,
          subtree: true,
          attributes: true,
          attributeFilter: ['class', 'style', 'data-group-id', 'data-post-id', 'disabled'],
        });
      }

      const pollTimer = setInterval(checkNow, 120);
      const timeoutTimer = setTimeout(() => {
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
    });
  }
}
